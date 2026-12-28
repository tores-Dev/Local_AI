"""v1.3 대화방 전환, 요청 분리 및 이전 버전 업그레이드 검사."""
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


class RoomTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "대화 기록 #1" / "chat_history.sqlite3"
        self.database = ConversationDatabase(self.path)
        self.enterContext(patch.object(project_paths, "HISTORY_PATH", self.path.with_suffix(".json")))
        self.enterContext(redirect_stdout(io.StringIO()))

    def make_v12(self):
        self.path.parent.mkdir()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""
                CREATE TABLE turns (id INTEGER PRIMARY KEY, question TEXT NOT NULL,
                    answer TEXT NOT NULL, truncated INTEGER NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)
            """)
            db.executemany("INSERT INTO turns VALUES (?, ?, ?, ?, ?)", [
                (-1, "이전 JSON", "가져온 답변", 0, "2026-01-01"),
                (1, "최근 질문", "앞", 1, "2026-01-02"),
            ])
            db.execute("CREATE TABLE json_import(id INTEGER PRIMARY KEY)")
            db.execute("INSERT INTO json_import VALUES (1)")

    def run_chat(self, prompts, answers=()):
        output = io.StringIO()
        sent = []

        def prepare(settings, system, history, question, **kwargs):
            messages = [system, *[m.copy() for m in history], question]
            sent.append(messages)
            return messages, "test", 100

        with (
            patch.object(main, "load_settings", return_value={"model_name": "test"}),
            patch.object(main, "load_system_prompt", return_value="system"),
            patch.object(main, "get_context_length", return_value=4096),
            patch("source.chat_session.prepare_request", side_effect=prepare),
            patch.object(main, "ask_ai", side_effect=answers),
            patch("builtins.input", side_effect=[*prompts, "exit0"]),
            redirect_stdout(output),
        ):
            main.main()
        return output.getvalue(), sent

    def test_upgrade_keeps_original_rows_and_backup(self):
        self.make_v12()
        self.path.with_suffix(".json").write_bytes(b"already imported")
        self.run_chat(["new0 다른 방", "open0 1"])
        self.run_chat(["list0"])
        backup, = self.path.parent.glob("before_rooms_*.sqlite3")
        with closing(sqlite3.connect(backup)) as old, closing(sqlite3.connect(self.path)) as new:
            original = old.execute("SELECT * FROM turns ORDER BY id").fetchall()
            self.assertEqual(len(original[0]), 5)
            self.assertEqual(new.execute("SELECT * FROM turns ORDER BY id").fetchall(),
                             [row + (1,) for row in original])
            self.assertEqual(new.execute("SELECT id FROM json_import").fetchall(), [(1,)])
            self.assertEqual(new.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertTrue(self.database.load_history()[-1]["truncated"])

    def test_backup_failure_stops_schema_change(self):
        self.make_v12()
        before = self.path.read_bytes()
        with patch("source.conversation_database.backup_database", side_effect=OSError):
            with self.assertRaises(OSError):
                self.database.load_history()
        self.assertEqual(self.path.read_bytes(), before)

    def test_new_rename_restart_and_empty_room(self):
        db = self.database
        self.assertEqual(db.load_history(), [])
        db.save_turn("첫 방", "답", False)
        self.assertEqual(db.open_room(new_title="파이썬"), [])
        db.rename_room("Python's 연습")
        other = ConversationDatabase(self.path)
        self.assertEqual(other.load_history(), [])
        self.assertEqual(other.room_id, 2)
        self.assertEqual(other.list_rooms(), [(1, "기본 대화", 1), (2, "Python's 연습", 0)])
        self.assertEqual(other.open_room(1)[0]["content"], "첫 방")

    def test_invalid_selection_does_not_change_room(self):
        db = self.database
        db.load_history()
        db.open_room(new_title="기존 방")
        for invalid in ("", " ", "a" * 81, "잘못된\n제목"):
            with self.assertRaises(ValueError):
                db.open_room(new_title=invalid)
        with self.assertRaises(ValueError):
            db.open_room(999)
        self.assertEqual(db.room_id, 2)
        db.load_history()
        self.assertEqual(db.room_title, "기존 방")

    def test_request_context_is_local(self):
        _, sent = self.run_chat(
            ["질문 A", "new0 별도 방", "질문 B", "open0 1", "다시 A"],
            [("A 기록", False), ("B 기록", False), ("답", False)]
        )
        self.assertEqual([[m["content"] for m in req] for req in sent], [
            ["system", "질문 A"],
            ["system", "질문 B"],
            ["system", "질문 A", "A 기록", "다시 A"],
        ])

    def test_more0_per_room_after_restart(self):
        self.run_chat(["질문 A", "new0 다른 방", "more0", "질문 B"],
                      [("앞 A", True), ("앞 B", True)])
        _, sent = self.run_chat(["more0", "open0 1", "more0"],
                                [(" 뒤 B", False), (" 뒤 A", False)])
        self.assertEqual([m[-2]["content"] for m in sent], ["앞 B", "앞 A"])
        self.assertEqual(self.database.load_history()[-1]["content"], "앞 A 뒤 A")
        self.assertEqual(self.database.open_room(2)[-1]["content"], "앞 B 뒤 B")

    def test_commands_are_never_sent(self):
        text, sent = self.run_chat(["help0", "list0", "new0", "history0", "rename0 연습",
                                    "open0 -1", "open0 999", "open0 " + "9" * 30,
                                    "list0 extra", "history0 0", "rename0", "list0"])
        self.assertEqual(sent, [])
        self.assertIn("* 2 | 연습 | 0쌍", text)
        self.assertEqual(text.count("[대화방 오류]"), 6)

    def test_history_reads_only_requested_room_and_count(self):
        db = self.database
        db.load_history()
        db.save_turn("숨긴 질문", "숨긴 답", False)
        db.open_room(new_title="다른 방")
        db.save_turn("오래된 질문", "오래된 답", False)
        db.save_turn("최신 질문", "최신 답", False)
        text, sent = self.run_chat(["history0 1"])
        self.assertNotIn("숨긴", text)
        self.assertNotIn("오래된", text)
        self.assertIn("최신 답", text)
        self.assertEqual(sent, [])

    def test_other_room_activity_does_not_change_local_target(self):
        a = self.database
        a.load_history()
        a.save_turn("질문 A", "A", True)
        b = ConversationDatabase(self.path)
        b.load_history()
        b.open_room(new_title="두 번째")
        b.save_turn("질문 B", "B", True)
        a.save_turn(None, " 추가", False, continuing=True)
        self.assertEqual(b.load_history()[-1]["content"], "B")
        self.assertEqual(a.open_room(1)[-1]["content"], "A 추가")

    def test_late_json_import_goes_only_to_first_room(self):
        self.run_chat(["new0 다른 방", "질문"], [("답", False)])
        self.path.with_suffix(".json").write_text(json.dumps([
            {"role": "user", "content": "예전 질문"},
            {"role": "assistant", "content": "예전 답변"},
        ]), encoding="utf-8")
        self.run_chat([])
        self.assertEqual(self.database.load_history()[0]["content"], "질문")
        self.assertEqual(self.database.list_rooms(), [(1, "기본 대화", 1), (2, "다른 방", 1)])
        self.assertEqual(self.database.open_room(1)[0]["content"], "예전 질문")


if __name__ == "__main__":
    unittest.main()
