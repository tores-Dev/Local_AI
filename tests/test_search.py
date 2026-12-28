"""대화방 검색 회귀 테스트. 실제 대화나 모델을 사용하지 않습니다."""
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from source.conversation_database import ConversationDatabase
from source.room_commands import handle_room_command


class SearchTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database = ConversationDatabase(Path(folder.name) / "test.sqlite3")
        self.database.load_history()

    def test_matches_question_or_answer_most_recent_first(self):
        self.database.save_turn("PYTHON", "코딩 공부", False)
        self.database.save_turn("언어", "Python", False)
        self.database.save_turn("질문", "다른 내용", False)
        rows = self.database.search_turns("python")
        self.assertEqual([row[0] for row in rows], [2, 1])
        self.assertEqual(self.database.search_turns("코딩 공부")[0][0], 1)

    def test_room_filter_applies_to_both_fields(self):
        self.database.save_turn("공통", "답변", False)
        self.database.save_turn("예전 질문", "공통", False)
        self.database.open_room(new_title="두 번째 방")
        self.assertEqual(self.database.search_turns("공통"), [])
        self.database.save_turn("공통", "현재 방", False)
        self.assertEqual(self.database.search_turns("공통"), [(3, "공통", "현재 방")])

    def test_three_results_and_literal_characters(self):
        for _ in range(5):
            self.database.save_turn("Alpha_Project 100%", "답변", False)
        self.database.save_turn("AlphaXProject 1000", "답변", False)
        rows = self.database.search_turns("Alpha_Project 100%")
        self.assertEqual([row[0] for row in rows], [5, 4, 3])
        self.assertEqual(self.database.search_turns("' OR 1=1 --"), [])

    def test_search_does_not_change_history_or_continuation(self):
        self.database.save_turn("프로젝트 이름", "Alpha_Project", True)
        original = self.database.load_history()
        with redirect_stdout(io.StringIO()) as output:
            result = handle_room_command("search0 프로젝트 이름", self.database, original)
        self.assertIs(result, original)
        self.assertIn("Alpha_Project", output.getvalue())
        self.assertEqual(self.database.load_history(), original)
        self.database.save_turn(None, "입니다.", False, continuing=True)
        self.assertEqual(self.database.load_history()[-1]["content"], "Alpha_Project입니다.")

    def test_invalid_or_missing_term_stays_local(self):
        with redirect_stdout(io.StringIO()) as output:
            for text in ("search0", "search0 없는 단어"):
                self.assertEqual(handle_room_command(text, self.database, []), [])
        self.assertIn("사용법", output.getvalue())
        self.assertIn("찾지 못했습니다", output.getvalue())


if __name__ == "__main__":
    unittest.main()
