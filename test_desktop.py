"""화면과 서버 없이 실행하는 GUI의 스트리밍 및 저장 테스트."""
import io
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from source import desktop_engine as engine, settings_manager as settings
from source.history_manager import store_reply
from source.conversation_database import ConversationDatabase


class DesktopTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.db = ConversationDatabase(self.path / "chat.sqlite3")
        self.history = self.db.load_history()
        self.settings = settings.load_settings()

    def stream(self, end):
        events = []
        pipe = Mock()
        pipe.send.side_effect = events.append
        response = io.BytesIO(('data: {"choices":[{"delta":{"content":"답변"}}]}\n'
                               + end).encode())
        with patch.object(engine, "prepare_request", return_value=([], "model", 40)), \
                patch("urllib.request.urlopen", return_value=response):
            engine.run_job(pipe, "chat", self.db, self.history, "질문", self.settings)
        self.assertIn(("text", "답변"), events)
        self.assertEqual(self.db.room_turns(), [])
        return events[-1]

    def test_finished_stream_waits_for_window(self):
        event = self.stream("data: [DONE]\n")
        self.assertEqual(event[:3], ("done", "답변", False))

    def test_interrupted_stream_is_not_saved(self):
        self.assertEqual(self.stream("")[0], "error")

    def test_continue_in_same_row(self):
        store_reply(self.db, self.history, "질문", "앞", True, False)
        store_reply(self.db, self.history, "", "뒤", False, True)
        self.assertEqual(self.history, self.db.load_history())
        self.assertEqual(self.history[-1]["content"], "앞뒤")
        self.assertEqual(len(self.history), 2)

    def test_repeated_answer(self):
        store_reply(self.db, self.history, "질문", "앞", True, False)
        with self.assertRaises(ValueError):
            store_reply(self.db, self.history, "", "앞", False, True)
        self.assertEqual(self.history, self.db.load_history())

    def test_settings_checked_before_replacement(self):
        folder = self.path / "configuration"
        folder.mkdir()
        (folder / "default_settings.json").write_text(json.dumps(self.settings), encoding="utf-8")
        path = folder / "user_settings.json"
        path.write_text('{"timeout_seconds":400}', encoding="utf-8")
        with patch.object(settings.project_paths, "BASE_DIRECTORY", self.path):
            settings.save_preferences({"temperature": 0.31})
            previous = path.read_bytes()
            with self.assertRaises(ValueError):
                settings.save_preferences({"server_port": 0})
            self.assertEqual(path.read_bytes(), previous)
            self.assertEqual(settings.load_settings()["timeout_seconds"], 400)
            self.assertEqual(settings.load_settings()["temperature"], 0.31)

    def test_invalid_continue_does_not_write(self):
        with self.assertRaises(ValueError):
            store_reply(self.db, [], "", "잘못된 이어쓰기", False, True)
        self.assertEqual(self.db.room_turns(), [])

    @unittest.skipUnless(sys.platform == "win32", "Windows Rich Edit 전용")
    def test_windows_title(self):
        import tkinter as tk
        from source.windows_title import TitleField, send

        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        dialog = tk.Toplevel(root)
        dialog.withdraw()
        accept = Mock()
        field = TitleField(dialog, "데이터베이스 프로그래밍", accept)
        self.assertEqual(field.value(), "데이터베이스 프로그래밍")
        send(field.handle, 0x0102, 13, 0)
        send(field.handle, 0x0102, 13, 1 << 30)
        accept.assert_not_called()
        root.after(100, root.quit)
        root.mainloop()
        accept.assert_called_once()
        # 저장 버튼이나 닫기가 먼저 실행돼도 예약된 Enter가 나중에 실행되지 않습니다.
        send(field.handle, 0x0102, 13, 0)
        dialog.destroy()
        root.after(80, root.quit)
        root.mainloop()
        accept.assert_called_once()

    @unittest.skipUnless(sys.platform == "win32", "Windows 메시지 큐 전용")
    def test_windows_enter_renames_and_closes_only_dialog(self):
        import tkinter as tk
        from source.windows_title import TitleField, api, user, w, uint

        post = api(user, "PostMessageW", w.BOOL, w.HWND, uint, w.WPARAM, w.LPARAM)
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        dialog = tk.Toplevel(root)
        dialog.withdraw()
        errors = []
        root.report_callback_exception = lambda *args: errors.append(args)

        def save():
            self.db.rename_room(field.value())
            dialog.destroy()

        field = TitleField(dialog, "한글 이름 변경", save)
        field.pack()
        # 실제 메시지 큐를 거쳐 Enter가 전달되고 저장 함수가 입력창까지 닫습니다.
        self.assertTrue(post(field.handle, 0x0102, 13, 1))
        root.after(250, root.quit)
        root.mainloop()
        self.assertEqual(errors, [])
        self.assertFalse(dialog.winfo_exists())
        self.assertTrue(root.winfo_exists())
        self.db.load_history()
        self.assertEqual(self.db.room_title, "한글 이름 변경")
