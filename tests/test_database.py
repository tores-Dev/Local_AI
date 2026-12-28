"""v1.1 SQLite 테스트. 임시 DB를 사용하며 LM Studio를 실행할 필요가 없습니다."""
import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import main
from source import project_paths
from source.conversation_database import ConversationDatabase


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "conversation_history" / "chat_history.sqlite3"
        self.database = ConversationDatabase(self.path)
        self.assertEqual(self.database.load_history(), [])

    def test_reopen_in_order(self):
        self.database.save_turn("O'Brien의 'SQL'?", "첫 줄\n두 번째 줄", False)
        self.database.save_turn("질문 2", "답변 2", True)
        self.assertEqual(ConversationDatabase(self.path).load_history(), [
            {"role": "user", "content": "O'Brien의 'SQL'?"},
            {"role": "assistant", "content": "첫 줄\n두 번째 줄"},
            {"role": "user", "content": "질문 2"},
            {"role": "assistant", "content": "답변 2", "truncated": True},
        ])

    def test_update_only_last_row(self):
        self.database.save_turn("처음", "유지", False)
        self.database.save_turn("두 번째", "앞", True)
        self.database.save_turn(None, "부분", True, continuing=True)
        self.database.save_turn(None, " 끝", False, continuing=True)
        with closing(sqlite3.connect(self.path)) as connection:
            rows = connection.execute(
                "SELECT id, question, answer, truncated FROM turns ORDER BY id"
            ).fetchall()
        self.assertEqual(rows, [(1, "처음", "유지", 0), (2, "두 번째", "앞부분 끝", 0)])

    def test_invalid_input(self):
        for values in [("", "답", False), ("질문", "  ", False), ("질문", "답", "0")]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.database.save_turn(*values)
        self.assertEqual(self.database.load_history(), [])

    def test_no_unfinished_answer(self):
        self.database.save_turn("질문", "완료", False)
        with self.assertRaises(ValueError):
            self.database.save_turn(None, "추가", False, continuing=True)
        self.assertEqual(self.database.load_history()[-1]["content"], "완료")

    def test_stale_continuation(self):
        self.database.save_turn("질문", "앞", True)
        other = ConversationDatabase(self.path)
        other.load_history()
        self.database.save_turn(None, " 중간", True, continuing=True)
        with self.assertRaises(ValueError):
            other.save_turn(None, " 잘못된 이어쓰기", False, continuing=True)
        self.assertEqual(other.load_history()[-1]["content"], "앞 중간")

    def test_failed_insert_rolls_back(self):
        self.database.save_turn("첫 질문", "첫 답변", False)
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("""
                CREATE TRIGGER stop_save AFTER INSERT ON turns
                BEGIN SELECT RAISE(ABORT, 'test'); END
            """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.database.save_turn("실패", "실패", False)
        self.assertEqual(len(self.database.load_history()), 2)

    def run_chat(self, prompts, answers):
        output = io.StringIO()
        with (
            patch.object(project_paths, "HISTORY_PATH", self.path.with_suffix(".json")),
            patch.object(main, "load_settings", return_value={"model_name": "test"}),
            patch.object(main, "load_system_prompt", return_value="테스트"),
            patch.object(main, "get_context_length", return_value=4096),
            patch("source.chat_session.prepare_request", return_value=([{}] * 4, "test", 256)),
            patch.object(main, "ask_ai", side_effect=answers),
            patch("builtins.input", side_effect=[*prompts, "exit0"]),
            redirect_stdout(output),
        ):
            main.main()
        return output.getvalue()

    def test_restart_more0_and_json_isolation(self):
        json_path = self.path.with_suffix(".json")
        json_path.write_bytes(b"[]")
        self.run_chat(["질문"], [("부분", True)])
        self.run_chat(["more0"], [("부분", False)])
        self.assertTrue(self.database.load_history()[-1]["truncated"])
        self.run_chat(["more0"], [(" 답변", False)])
        self.assertEqual(self.database.load_history(), [
            {"role": "user", "content": "질문"},
            {"role": "assistant", "content": "부분 답변"},
        ])
        self.assertEqual(json_path.read_bytes(), b"[]")

    def write_legacy(self):
        history = [
            {"role": "user", "content": "예전 질문"},
            {"role": "assistant", "content": "예전 답변"},
        ]
        self.path.with_suffix(".json").write_text(json.dumps(history), encoding="utf-8")
        return history

    def test_first_start_without_json(self):
        self.path.unlink()
        self.run_chat(["첫 질문"], [("답변", False)])
        self.assertFalse(self.path.with_suffix(".json").exists())
        self.assertEqual(self.database.load_history()[-1]["content"], "답변")

    def test_legacy_only_is_imported_once(self):
        self.path.unlink()
        old = self.write_legacy()
        source = self.path.with_suffix(".json")
        original = source.read_bytes()
        self.run_chat(["새 질문"], [("답변", False)])
        self.run_chat([], [])
        saved = self.database.load_history()
        self.assertEqual(saved[:2], old)
        self.assertEqual(len(saved), 4)
        self.assertEqual(source.read_bytes(), original)

    def test_unmigrated_mixed_history_keeps_latest_turn(self):
        old = self.write_legacy()
        self.database.save_turn("최근 질문", "부분", True)
        self.run_chat(["more0"], [(" 답변", False)])
        self.run_chat([], [])
        saved = self.database.load_history()
        self.assertEqual(saved[:2], old)
        self.assertEqual(len(saved), 4)
        self.assertEqual(saved[-1]["content"], "부분 답변")
        self.assertEqual(len(list(self.path.parent.glob("before_import_*.sqlite3"))), 1)

    def test_completed_import_never_reopens_old_json(self):
        self.write_legacy()
        self.run_chat([], [])
        self.path.with_suffix(".json").write_bytes(b"invalid legacy file")
        with patch("source.migrate_history.read_turns", side_effect=AssertionError):
            self.run_chat(["추가"], [("새 답변", False)])
        self.assertEqual(self.database.load_history()[-1]["content"], "새 답변")

    def test_failed_import_stops_before_chat(self):
        self.write_legacy()
        self.database.save_turn("기존", "기존", False)
        before = self.database.load_history()
        with patch("source.migrate_history.backup_database", side_effect=OSError):
            output = self.run_chat(["저장 금지"], [])
        self.assertIn("[불러오기 오류]", output)
        self.assertEqual(self.database.load_history(), before)

    def test_interrupted_reply(self):
        self.run_chat(["질문"], [RuntimeError("연결 끊김")])
        self.assertEqual(self.database.load_history(), [])

    def test_corrupt_database_protected(self):
        self.path.write_bytes(b"not a database")
        self.assertIn("[불러오기 오류]", self.run_chat([], []))
        self.assertEqual(self.path.read_bytes(), b"not a database")

    def test_save_failure_does_not_enable_more0(self):
        with patch.object(ConversationDatabase, "save_turn", side_effect=sqlite3.Error):
            output = self.run_chat(["질문", "more0"], [("부분", True)])
        self.assertIn("[저장 오류]", output)
        self.assertIn("이어 쓸 답변이 없습니다.", output)
        self.assertEqual(self.database.load_history(), [])

        # 이어쓰기에 실패해도 이전의 중단 상태와 본문으로 다시 시도합니다.
        self.run_chat(["질문"], [("처음", True)])
        original = ConversationDatabase.save_turn

        def fail_once(store, *args, **kwargs):
            if args[1] == "실패":
                raise sqlite3.OperationalError("저장 실패")
            return original(store, *args, **kwargs)

        with patch.object(ConversationDatabase, "save_turn", fail_once):
            self.run_chat(["more0", "more0"], [("실패", False), ("성공", False)])
        self.assertEqual(self.database.load_history()[-1]["content"], "처음성공")


if __name__ == "__main__":
    unittest.main()
