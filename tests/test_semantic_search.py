"""실제 대화와 모델에 접근하지 않고 검색 흐름을 검사합니다."""
import io
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import main
from source import embedding_client, project_paths
from source.conversation_database import ConversationDatabase
from source.room_commands import handle_room_command
from source.semantic_search import semantic_search


# 기존 순위와 캐시 테스트에서는 모든 후보를 비교합니다.
SETTINGS = {"server_port": 1234, "timeout_seconds": 5, "model_name": "qwen",
            "semantic_min_score": -1}
GEMMA = {"type": "embedding", "key": "google/embedding-gemma-300m",
         "loaded_instances": [{"id": "local-gemma"}]}


class SemanticTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.sqlite3"
        self.db = ConversationDatabase(self.path)
        self.db.load_history()
        self.models = [{"type": "embedding", "key": "nomic"}, GEMMA]
        self.sent = []
        self.enterContext(patch.object(embedding_client, "request_json", self.server))

    def server(self, port, timeout, path, payload=None):
        self.assertEqual((port, timeout), (1234, 5))
        if path == "/api/v1/models":
            return {"models": self.models}
        self.assertEqual(path, "/v1/embeddings")
        self.assertEqual(payload["model"], "local-gemma")
        text = payload["input"]
        self.sent.append(text)
        if text.startswith("task: search result | query: "):
            vector = [1, 0]
        else:
            self.assertTrue(text.startswith("title: none | text: "))
            vector = [2, 0] if "commit" in text else [10, 40]
        return {"data": [{"embedding": vector}]}

    def search(self):
        return semantic_search(self.db, "변경 내역 저장", SETTINGS)

    def test_cosine_ranks_old_match_above_large_vectors_and_breaks_ties(self):
        for word in ("commit", "문자열", "정수", "리스트"):
            self.db.save_turn(word, "설명", False)
        results = self.search()
        self.assertEqual([row[1] for row in results], [1, 4, 3])
        self.assertAlmostEqual(results[0][0], 1.0)

    def test_other_room_never_sent(self):
        self.db.save_turn("개인 기록", "commit", False)
        self.db.open_room(new_title="다른 방")
        self.db.save_turn("자료형", "정수", False)
        self.assertEqual([row[1] for row in self.search()], [2])
        self.assertNotIn("개인 기록", "".join(self.sent))

    def test_long_answer_end_and_only_one_result_per_turn(self):
        self.db.save_turn("질문", "가" * 900 + "commit", False)
        rows = self.search()
        self.assertEqual(len(rows), 1)
        self.assertIn("commit", rows[0][3])
        self.assertLessEqual(len(rows[0][3]), 400)

    def test_cache_reuse_and_continuation(self):
        self.db.save_turn("Git", "명령", True)
        self.search()
        self.sent.clear()
        self.search()
        self.assertEqual(self.sent, ["task: search result | query: 변경 내역 저장"])
        self.db.save_turn(None, " commit", False, continuing=True)
        self.assertAlmostEqual(self.search()[0][0], 1.0)

    def test_reopen_reuses_documents_for_another_query(self):
        self.db.save_turn("Python", "튜플", False)
        self.db.save_turn("Git", "commit", False)
        self.search()
        self.sent.clear()
        reopened = ConversationDatabase(self.path)
        reopened.load_history()
        report = []
        semantic_search(reopened, "다른 검색어", SETTINGS, report=report.append)
        self.assertEqual(self.sent, ["task: search result | query: 다른 검색어"])
        self.assertIn("재사용 2개 | 새로 계산 0개", report[-1])

    def test_only_changed_tail_is_recomputed(self):
        self.db.save_turn("Git", "가" * 500, True)
        self.search()
        self.db.save_turn(None, "commit", False, continuing=True)
        report = []
        rows = semantic_search(self.db, "저장", SETTINGS, report=report.append)
        self.assertIn("재사용 1개 | 새로 계산 1개", report[-1])
        self.assertIn("commit", rows[0][3])

    def test_model_change_recomputes_same_text(self):
        self.db.save_turn("Git", "commit", False)
        self.search()
        self.sent.clear()
        self.models = [dict(GEMMA, quantization={"name": "Q8_0"})]
        self.search()
        self.assertEqual(len(self.sent), 2)

    def test_no_plain_text_and_broken_vector_rebuilt(self):
        self.db.save_turn("private question", "private answer", False)
        semantic_search(self.db, "private query", SETTINGS)
        path = self.path.with_name("test_embeddings.sqlite3")
        self.assertNotIn(b"private", path.read_bytes())
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE embeddings SET vector = X'00'")
        self.sent.clear()
        self.search()
        self.assertEqual(len(self.sent), 2)
        self.sent.clear()
        self.search()
        self.assertEqual(len(self.sent), 1)

    def test_damaged_cache_is_optional_and_history_is_untouched(self):
        self.db.save_turn("Git", "commit", False)
        original = self.db.load_history()
        path = self.path.with_name("test_embeddings.sqlite3")
        path.write_bytes(b"damaged cache")
        report = []
        results = semantic_search(self.db, "Git", SETTINGS, report=report.append)
        self.assertIn("캐시 경고", report[0])
        self.assertEqual(len(results), 1)
        self.assertEqual(self.db.load_history(), original)
        self.assertEqual(path.read_bytes(), b"damaged cache")

    def test_legacy_negative_id_and_room_switch(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO turns(id, question, answer, truncated) VALUES(-1,'A','B',0)")
        self.assertEqual(self.search()[0][1], -1)
        self.db.open_room(new_title="두 번째")
        self.db.save_turn("A", "B", False)
        self.sent.clear()
        self.search()
        self.assertEqual(len(self.sent), 2)
        self.db.open_room(1)
        self.sent.clear()
        self.assertEqual(self.search()[0][1], -1)
        self.assertEqual(len(self.sent), 1)

    def test_empty_room_and_invalid_queries_skip_server(self):
        with patch.object(embedding_client, "request_json") as request:
            self.assertEqual(self.search(), [])
            for query in ("  ", "가" * 401):
                with self.assertRaises(ValueError):
                    semantic_search(self.db, query, SETTINGS)
            request.assert_not_called()

    def test_downloaded_model_key_when_not_loaded(self):
        self.models = [dict(GEMMA, loaded_instances=[])]
        self.assertEqual(embedding_client.find_embedding_model(1234, 5), GEMMA["key"])

    def test_missing_model_and_keyword_fallback(self):
        self.models = self.models[:1]
        self.db.save_turn("Git", "commit", True)
        history = self.db.load_history()
        with redirect_stdout(io.StringIO()) as output:
            for command in ("semantic0 Git", "search0 Git"):
                self.assertIs(handle_room_command(command, self.db, history, SETTINGS), history)
        self.assertIn("EmbeddingGemma", output.getvalue())
        self.assertIn("commit", output.getvalue())
        self.assertEqual(self.sent, [])
        self.assertEqual(history, self.db.load_history())

    def test_bad_vectors_fail_without_partial_results(self):
        self.db.save_turn("질문", "답변", False)
        for vector in ([], [0, 0], [1, 2, 3], [None], [float("nan")], [True]):
            responses = [{"models": self.models}, {"data": [{"embedding": [1, 0]}]},
                         {"data": [{"embedding": vector}]}]
            with self.subTest(vector=vector), patch.object(
                embedding_client, "request_json", side_effect=responses
            ), self.assertRaises(ValueError):
                self.search()

    def test_command_bypasses_chat_and_preserves_more(self):
        self.db.save_turn("Git", "commit", True)
        original = self.db.load_history()
        with (
            patch.object(project_paths, "HISTORY_PATH", self.path.with_suffix(".json")),
            patch.object(main, "load_settings", return_value=SETTINGS),
            patch.object(main, "get_context_length", return_value=None),
            patch.object(main, "load_system_prompt", return_value="test"),
            patch("source.chat_session.prepare_request") as prepare,
            patch.object(main, "ask_ai") as chat,
            patch("builtins.input", side_effect=["semantic0 변경 내역 저장", "exit0"]),
            redirect_stdout(io.StringIO()) as output,
        ):
            main.main()
        self.assertIn("유사도 1.000", output.getvalue())
        prepare.assert_not_called()
        chat.assert_not_called()
        self.assertEqual(self.db.load_history(), original)


if __name__ == "__main__":
    unittest.main()
