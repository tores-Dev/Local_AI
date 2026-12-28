"""스트리밍 응답에서 첫 글자와 정상 종료를 구분합니다."""
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from source.ai_client import ask_ai
from source.response_timing import ResponseTiming


class TimingTests(unittest.TestCase):
    def stream(self, chunks, timing, *, done=True):
        lines = []
        for text in chunks:
            data = {"choices": [{"delta": {"content": text}}]}
            lines.append("data: " + json.dumps(data) + "\n\n")
        if done:
            lines.append("data: [DONE]\n\n")
        response = io.BytesIO("".join(lines).encode())
        settings = {"server_port": 1234, "temperature": 0.7, "timeout_seconds": 2}
        with patch("urllib.request.urlopen", return_value=response), redirect_stdout(io.StringIO()):
            return ask_ai([], settings, "test", 256, timing=timing)

    def test_first_visible_chunk_only(self):
        with patch("source.response_timing.perf_counter", side_effect=[10, 12, 17]):
            timing = ResponseTiming()
            text, truncated = self.stream([None, "", " \n", "첫", " 글자"], timing)
        self.assertFalse(truncated)
        self.assertEqual(text, " \n첫 글자")
        self.assertEqual((timing.first_text, timing.total), (2, 7))

    def test_disconnect_does_not_count_as_completion(self):
        timing = ResponseTiming()
        with self.assertRaises(RuntimeError):
            self.stream(["답변 일부"], timing, done=False)
        self.assertIsNotNone(timing.first_text)
        self.assertIsNone(timing.total)

    def test_clock_is_per_request(self):
        with patch("source.response_timing.perf_counter", side_effect=[1, 2, 2, 4, 5, 10]):
            previous = ResponseTiming()
            with previous.measure("RAG 검색"):
                pass
            self.stream(["OK"], previous)
            current = ResponseTiming()
        self.assertIn("RAG 검색 0.000초", previous.summary())
        self.assertEqual(current.phases, {})
        self.assertIsNone(current.first_text)
        self.assertIsNone(current.total)
