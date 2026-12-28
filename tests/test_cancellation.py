"""취소와 프로그램 종료를 구분하고 SQLite 기록을 확인합니다."""
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import main
from source import project_paths
from source.conversation_database import ConversationDatabase


class CancelledStream(io.BytesIO):
    def __iter__(self):
        yield b'data: {"choices":[{"delta":{"content":"partial"}}]}\n'
        raise KeyboardInterrupt


class CancellationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "test.json"
        self.enterContext(patch.object(project_paths, "HISTORY_PATH", path))
        self.db = ConversationDatabase(path.with_suffix(".sqlite3"))
        self.db.load_history()
        settings = dict(model_name="mock", temperature=0, server_port=1234, timeout_seconds=2)
        self.enterContext(patch.object(main, "load_settings", return_value=settings))
        self.enterContext(patch.object(main, "load_system_prompt", return_value="rules"))
        self.enterContext(patch.object(main, "get_context_length", return_value=8192))
        self.prepared = ([{}] * 4, "mock", 128)
        self.prepare = self.enterContext(patch("source.chat_session.prepare_request", return_value=self.prepared))
        self.http = self.enterContext(patch("urllib.request.urlopen"))
        self.ready = io.BytesIO(b'data: {"choices":[{"delta":{"content":"done"}}]}\n\ndata: [DONE]\n')
        self.output = self.enterContext(redirect_stdout(io.StringIO()))

    def chat(self, *inputs):
        with patch("builtins.input", side_effect=inputs):
            main.main(timings=True)
        return self.db.load_history()

    def test_exit_aliases(self):
        for command in ("exit0", "exit", "  EXIT  "):
            self.assertEqual(self.chat(command), [])
        self.prepare.assert_not_called()
        self.http.assert_not_called()

    def test_cancel_during_preparation(self):
        self.prepare.side_effect = [KeyboardInterrupt, self.prepared]
        self.http.side_effect = [self.ready]
        rows = self.chat("취소", "다시 질문", "exit")
        self.assertEqual([m["content"] for m in rows], ["다시 질문", "done"])
        self.http.assert_called_once()

    def test_cancel_while_waiting_for_first_text(self):
        self.http.side_effect = [KeyboardInterrupt, self.ready]
        rows = self.chat("취소", "다음", "exit0")
        self.assertEqual([m["content"] for m in rows], ["다음", "done"])

    def test_partial_stream_is_closed_and_never_saved(self):
        stream = CancelledStream()
        self.http.side_effect = [stream, self.ready]
        rows = self.chat("실수", "exit 함수란?", "exit0")
        self.assertTrue(stream.closed)
        self.assertIn("partial", self.output.getvalue())
        self.assertEqual(self.output.getvalue().count("[응답]"), 1)
        self.assertEqual([m["content"] for m in rows], ["exit 함수란?", "done"])

    def test_cancel_more_preserves_previous_answer(self):
        self.db.save_turn("질문", "앞부분", True)
        before = self.db.load_history()
        self.http.side_effect = [CancelledStream()]
        self.assertEqual(self.chat("more0", "exit"), before)

    def test_cancel_semantic_search(self):
        self.db.save_turn("질문", "답변", False)
        before = self.db.load_history()
        with patch("source.room_commands.semantic_search", side_effect=KeyboardInterrupt):
            self.assertEqual(self.chat("semantic0 임시", "exit"), before)
        self.prepare.assert_not_called()
        self.assertIn("[중지]", self.output.getvalue())
