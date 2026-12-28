"""실제 대화 기록이나 LM Studio를 사용하지 않는 JSON 이전 테스트."""
import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from source import project_paths
from source.conversation_database import ConversationDatabase
from source.migrate_history import migrate


def save_history(history):
    """테스트 전용으로 임시 폴더에 v1.0 형식의 입력 파일을 만듭니다."""
    path = project_paths.HISTORY_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(history, ensure_ascii=False), encoding="utf-8")


class MigrationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name) / "한글 경로 #1"
        self.json_path = self.folder / "chat_history.json"
        self.db_path = self.json_path.with_suffix(".sqlite3")
        self.database = ConversationDatabase(self.db_path)
        self.enterContext(patch.object(project_paths, "HISTORY_PATH", self.json_path))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))
        self.history = [
            {"role": "user", "content": "SQL의 '조회'란?"},
            {"role": "assistant", "content": "첫 답변\n둘째 줄"},
            {"role": "user", "content": "다음 질문"},
            {"role": "assistant", "content": "이어", "truncated": True},
        ]

    def backups(self):
        return list(self.folder.glob("before_import_*.sqlite3"))

    def seed_sqlite(self):
        self.database.load_history()
        self.database.save_turn("기존 질문", "기존 답변", True)
        return self.database.load_history()

    def test_missing_and_empty_json(self):
        self.assertEqual(migrate(apply=True), 0)
        self.assertFalse(self.folder.exists())
        save_history([])
        self.assertEqual(migrate(apply=True), 0)
        self.assertFalse(self.db_path.exists())

    def test_preview_without_new_files(self):
        save_history(self.history)
        self.assertEqual(migrate(), 0)
        self.assertFalse(self.db_path.exists())
        self.seed_sqlite()
        before = self.db_path.read_bytes()
        self.assertEqual(migrate(), 0)
        self.assertEqual(self.db_path.read_bytes(), before)
        self.assertEqual(self.backups(), [])
        self.assertNotIn("첫 답변", self.output.getvalue())

    def test_new_database_and_continuation(self):
        save_history(self.history)
        before = self.json_path.read_bytes()
        self.assertEqual(migrate(apply=True), 2)
        self.assertEqual(self.database.load_history(), self.history)
        self.database.save_turn(None, "쓰기", False, continuing=True)
        self.assertEqual(self.database.load_history()[-1]["content"], "이어쓰기")
        self.assertEqual(self.json_path.read_bytes(), before)
        self.assertEqual(self.backups(), [])

    def test_preserve_existing_rows_order_and_backup(self):
        existing = self.seed_sqlite()
        save_history(self.history)
        self.assertEqual(migrate(apply=True), 2)
        self.assertEqual(self.database.load_history(), self.history + existing)
        backup, = self.backups()
        self.assertEqual(ConversationDatabase(backup).load_history(), existing)
        self.database.save_turn(None, " 완료", False, continuing=True)
        self.database.save_turn("추가", "새 답변", False)
        history = self.database.load_history()
        self.assertEqual(history[-3]["content"], "기존 답변 완료")
        self.assertEqual(history[-1]["content"], "새 답변")
        with closing(sqlite3.connect(self.db_path)) as db:
            self.assertEqual(db.execute("SELECT question FROM turns WHERE id=1").fetchone(),
                             ("기존 질문",))

    def test_repeat_keeps_original_repetitions(self):
        save_history(self.history * 2)
        self.assertEqual(migrate(apply=True), 4)
        self.assertEqual(migrate(apply=True), 0)
        self.assertEqual(self.database.load_history(), self.history * 2)
        self.assertEqual(self.backups(), [])

    def test_changed_json_is_not_reimported(self):
        save_history(self.history)
        migrate(apply=True)
        save_history(self.history + self.history[:2])
        with self.assertRaises(ValueError):
            migrate(apply=True)
        self.assertEqual(self.database.load_history(), self.history)

    def test_invalid_input_does_not_change_database(self):
        existing = self.seed_sqlite()
        self.json_path.write_bytes(b"[")
        with self.assertRaises(ValueError):
            migrate(apply=True)
        self.history[-1]["truncated"] = "false"
        save_history(self.history)
        with self.assertRaises(ValueError):
            migrate(apply=True)
        self.assertEqual(self.database.load_history(), existing)
        self.assertEqual(self.backups(), [])

    def test_corrupt_database_protected(self):
        save_history(self.history)
        self.db_path.write_bytes(b"invalid SQLite")
        with self.assertRaises(sqlite3.DatabaseError):
            migrate(apply=True)
        self.assertEqual(self.db_path.read_bytes(), b"invalid SQLite")

    def test_backup_failure_blocks_import(self):
        existing = self.seed_sqlite()
        save_history(self.history)
        with patch("source.migrate_history.backup_database", side_effect=OSError):
            with self.assertRaises(OSError):
                migrate(apply=True)
        self.assertEqual(self.database.load_history(), existing)

    def test_second_row_failure_rolls_back_and_can_retry(self):
        existing = self.seed_sqlite()
        save_history(self.history)
        with closing(sqlite3.connect(self.db_path)) as db:
            db.execute("""
                CREATE TRIGGER fail_second BEFORE INSERT ON turns
                WHEN NEW.question = '다음 질문'
                BEGIN SELECT RAISE(ABORT, 'test'); END
            """)
        with self.assertRaises(sqlite3.IntegrityError):
            migrate(apply=True)
        self.assertEqual(self.database.load_history(), existing)
        with closing(sqlite3.connect(self.db_path)) as db:
            db.execute("DROP TRIGGER fail_second")
        self.assertEqual(migrate(apply=True), 2)
        self.assertEqual(self.database.load_history(), self.history + existing)


if __name__ == "__main__":
    unittest.main()
