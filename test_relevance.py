"""이전 검색 점수와 경계값으로 의미 검색 필터를 검사합니다."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from source import project_paths, semantic_search
from source.conversation_database import ConversationDatabase
from source.room_commands import handle_room_command
from source.settings_manager import load_settings


class RelevanceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        folder = root / "configuration"
        folder.mkdir()
        defaults = project_paths.BASE_DIRECTORY / "configuration" / "default_settings.json"
        (folder / defaults.name).write_bytes(defaults.read_bytes())
        self.preferences = folder / "user_settings.json"
        self.enterContext(patch.object(project_paths, "BASE_DIRECTORY", root))
        self.settings = load_settings()
        self.db = ConversationDatabase(root / "history.sqlite3")
        self.db.load_history()
        self.enterContext(patch.object(semantic_search, "select_embedding_model",
                                       return_value=("test", "test")))
        self.embed = self.enterContext(patch.object(semantic_search, "embed", return_value=(1.0, 0.0)))

    def search(self, scores):
        # 호출 순서와 같은 순서로 점수를 준비합니다. DB에서는 최신 문답부터 읽습니다.
        with patch.object(semantic_search, "cosine_similarity", side_effect=scores):
            return semantic_search.semantic_search(self.db, "검색어", self.settings)

    def test_previous_scores_keep_only_relevant_turn(self):
        self.assertEqual(self.settings["semantic_min_score"], 0.365)
        for question in ("튜플", "프로젝트명", "버전"):
            self.db.save_turn(question, "답변", False)
        for scores in ([0.289, 0.291, 0.454], [0.298, 0.314, 0.416], [0.314, 0.298, 0.551]):
            with self.subTest(scores=scores):
                self.assertEqual([row[2] for row in self.search(scores)], ["튜플"])

    def test_threshold_is_inclusive_before_display_rounding(self):
        self.db.save_turn("질문", "답변", False)
        self.assertEqual(len(self.search([0.365])), 1)
        self.assertEqual(self.search([0.36499]), [])

    def test_all_filtered_no_content_or_history_change(self):
        self.db.save_turn("프로젝트", "숨겨야 할 답변", True)
        original = self.db.load_history()
        with (patch.object(semantic_search, "cosine_similarity", return_value=0.295),
              redirect_stdout(io.StringIO()) as output):
            result = handle_room_command("semantic0 튜플", self.db, original, self.settings)
        self.assertIn("최고 0.295", output.getvalue())
        self.assertIn("기준을 충족하는 대화가 없습니다.", output.getvalue())
        self.assertNotIn("숨겨야 할 답변", output.getvalue())
        self.assertIs(result, original)
        self.assertEqual(self.db.load_history(), original)

    def test_empty_room_skips_embedding(self):
        with redirect_stdout(io.StringIO()) as output:
            handle_room_command("semantic0 튜플", self.db, [], self.settings)
        self.assertIn("저장된 대화가 없습니다", output.getvalue())
        self.assertNotIn("최고", output.getvalue())
        self.embed.assert_not_called()

    def test_filter_uses_best_fragment_and_limits_turns(self):
        for i in range(4):
            self.db.save_turn(str(i), "짧은 답변", False)
        self.db.save_turn("긴 답변", "가" * 450 + "끝", False)
        rows = self.search([0.2, 0.91, 0.6, 0.6, 0.5, 0.4])
        self.assertEqual([row[1] for row in rows], [5, 4, 3])
        self.assertTrue(rows[0][3].endswith("끝"))

    def test_adjusting_threshold_reuses_document_vector(self):
        self.db.save_turn("질문", "답변", False)
        self.assertEqual(self.search([0.32]), [])
        self.preferences.write_text('{"semantic_min_score": 0.3}', encoding="utf-8")
        self.settings = load_settings()
        self.embed.reset_mock()
        self.assertEqual(len(self.search([0.32])), 1)
        self.embed.assert_called_once()

    def test_invalid_user_threshold_rejected(self):
        for value in (True, None, "0.5", -1.1, 1.1, float("nan"), float("inf")):
            self.preferences.write_text(json.dumps({"semantic_min_score": value}), encoding="utf-8")
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "semantic_min_score"):
                load_settings()
