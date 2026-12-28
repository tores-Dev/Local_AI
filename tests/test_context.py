"""Local_AI 회귀 테스트. 실제 서버와 개인 대화 기록을 사용하지 않습니다."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import URLError

import main
from source import context_manager, project_paths
from source.conversation_database import ConversationDatabase


SYSTEM = {"role": "system", "content": "한국어로 답하세요."}
QUESTION = {"role": "user", "content": "최근 질문입니다."}


def make_history(pairs):
    history = []
    for index in range(pairs):
        history.append({"role": "user", "content": f"질문 {index}"})
        history.append({"role": "assistant", "content": f"답변 {index}"})
    return history


def event(text, finish=None):
    choice = {"delta": {"content": text}, "finish_reason": finish}
    return ("data: " + json.dumps({"choices": [choice]}) + "\n\n").encode()


SUCCESS = event("정상") + event(" 응답", "stop") + b"data: [DONE]\n\n"


class WindowTests(unittest.TestCase):
    def test_every_pair_boundary(self):
        # 메시지 하나를 1토큰으로 가정해서 홀수 및 짝수 한도를 확인합니다.
        for pairs in range(34):
            history = make_history(pairs)
            for limit in range(2, 2 * pairs + 5):
                messages, used = context_manager.select_recent_messages(
                    SYSTEM, history, QUESTION, limit, len
                )
                keep = min(pairs, (limit - 2) // 2)
                expected = history[2 * (pairs - keep):]
                self.assertEqual(messages, [SYSTEM, *expected, QUESTION])
                self.assertEqual(used, len(expected) + 2)
            self.assertEqual(history, make_history(pairs))

    def test_current_question_too_long(self):
        with self.assertRaises(ValueError):
            context_manager.select_recent_messages(SYSTEM, [], QUESTION, 1, len)

    def test_do_not_skip_a_large_recent_pair(self):
        history = make_history(4)
        history[-1]["content"] = "큰 답변" * 100

        def count(messages):
            return sum(len(m["content"]) for m in messages)

        messages, _ = context_manager.select_recent_messages(
            SYSTEM, history, QUESTION, 100, count
        )
        self.assertEqual(messages, [SYSTEM, QUESTION])

    def test_large_history(self):
        counts = []

        def count(messages):
            counts.append(len(messages))
            return len(messages)

        messages, _ = context_manager.select_recent_messages(
            SYSTEM, make_history(10000), QUESTION, 14, count
        )
        self.assertEqual(len(messages), 14)
        self.assertLessEqual(max(counts), 18)


class ProgramTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        folder = root / "configuration"
        folder.mkdir()
        settings = dict(server_port=1357, model_name="test-model",
                        temperature=0.7, timeout_seconds=120, semantic_min_score=0.365, rag_enabled=False)
        (folder / "default_settings.json").write_text(
            json.dumps(settings), encoding="utf-8"
        )
        prompt = root / "test_prompt.txt"
        prompt.write_text(SYSTEM["content"], encoding="utf-8")
        paths = patch.multiple(
            project_paths,
            BASE_DIRECTORY=root,
            PROMPT_PATH=prompt,
            HISTORY_PATH=root / "test_history.json"
        )
        paths.start()
        self.addCleanup(paths.stop)
        self.original = make_history(8)
        project_paths.HISTORY_PATH.write_text(json.dumps(self.original), encoding="utf-8")
        self.database = ConversationDatabase(project_paths.HISTORY_PATH.with_suffix(".sqlite3"))

    def run_chat(self, streams, lengths, offline_first=False, prompts=None):
        # 실제 SDK의 Chat 변환을 사용하되 서버 응답은 제어합니다.
        # 메시지당 500토큰을 가정합니다. 실제 토큰 수는 모델마다 다릅니다.
        client = MagicMock()
        model = MagicMock(spec=context_manager.lms.LLM)
        model.identifier = "test-model"

        def fake_count(model, messages):
            model.apply_prompt_template.return_value = "a" * len(messages)
            model.tokenize.side_effect = lambda text: range(500 * len(text))
            return real_count(model, messages)

        real_count = context_manager.count_prompt_tokens
        model.get_context_length.side_effect = lengths
        client.__enter__.return_value.llm.list_loaded.return_value = [model]
        if prompts is None:
            prompts = [f"입력 {i}" for i in range(len(lengths))]

        inputs = prompts + ["exit0"]
        clients = [client] * len(lengths)
        if offline_first:
            clients[0] = context_manager.lms.LMStudioClientError("offline")
        replies = [URLError("offline")] + [io.BytesIO(s) for s in streams]
        output = io.StringIO()

        with (
            patch.object(context_manager, "count_prompt_tokens", fake_count),
            patch.object(context_manager.lms, "Client", side_effect=clients) as sdk,
            patch("urllib.request.urlopen", side_effect=replies) as http,
            patch("builtins.input", side_effect=inputs),
            redirect_stdout(output),
        ):
            main.main()

        if sdk.called:
            sdk.assert_called_with("127.0.0.1:1357")
        return [json.loads(call.args[0].data) for call in http.call_args_list[1:]]

    def test_load_requested_model_and_use_instance_id(self):
        config = main.load_settings()
        with patch.object(context_manager.lms, "Client") as client:
            llm = client.return_value.__enter__.return_value.llm
            llm.list_loaded.return_value = []
            model = llm.model.return_value
            model.identifier = "test-model-instance"
            model.get_context_length.return_value = 8192
            model.apply_prompt_template.return_value = "formatted"
            model.tokenize.return_value = [1, 2, 3]
            with redirect_stdout(io.StringIO()):
                _, instance_id, limit = context_manager.prepare_request(config, SYSTEM, [], QUESTION)
            llm.model.assert_called_once_with("test-model")
            model.tokenize.assert_called_once_with("formatted")
            self.assertEqual(instance_id, "test-model-instance")
            self.assertEqual(limit, 4096)

    def test_context_change_and_complete_history(self):
        requests = self.run_chat([SUCCESS, SUCCESS], [8192, 4096])
        self.assertEqual([r["max_tokens"] for r in requests], [2064, 1968])
        self.assertEqual(requests[0]["messages"][1:-1], self.original[-10:])
        saved = self.database.load_history()
        self.assertEqual(requests[1]["messages"][1:-1], saved[-4:-2])
        self.assertEqual(saved[:16], self.original)
        self.assertEqual(len(saved), 20)
        self.assertEqual(saved[-1]["content"], "정상 응답")

    def test_failed_streams_are_not_saved(self):
        broken = [event("부분"), event("잘림", "length"), b"data: [DONE]\n"]
        self.assertEqual(len(self.run_chat(broken, [8192] * 3)), 3)
        self.assertEqual(self.database.load_history(), self.original)

    def test_dynamic_response_limit(self):
        config = main.load_settings()

        with patch.object(context_manager.lms, "Client") as client:
            model = MagicMock()
            model.identifier = config["model_name"]
            model.get_context_length.return_value = 8192

            client.return_value.__enter__.return_value.llm.list_loaded.return_value = [model]

            # 입력 토큰 수에 따른 예상 답변 한도
            for used, expected in [
                (1000, 4096),
                (5323, 2741),
                (6016, 2048)
            ]:
                with self.subTest(used=used):
                    model.tokenize.return_value = range(used)

                    with redirect_stdout(io.StringIO()):
                        _, _, limit = context_manager.prepare_request(
                            config, SYSTEM, [], QUESTION
                        )

                    self.assertEqual(limit, expected)

    # 프로그램 재실행 이후 이어쓰기
    def test_continue_after_restart(self):
        cut = event("앞") + event("부분", "length") + b"data: [DONE]\n\n"

        self.run_chat([cut], [8192])
        saved = self.database.load_history()

        self.assertTrue(saved[-1]["truncated"])
        self.assertEqual(saved[-1]["content"], "앞부분")

        requests = self.run_chat(
            [SUCCESS], [8192], prompts=["more0"]
        )

        self.assertNotIn("truncated", requests[0]["messages"][-2])

        saved = self.database.load_history()

        self.assertEqual(len(saved), len(self.original) + 2)
        self.assertEqual(saved[-1]["content"], "앞부분정상 응답")
        self.assertNotIn("truncated", saved[-1])

    def test_repeated_continuation_keeps_history(self):
        cut = event("첫 문장", "length") + b"data: [DONE]\n\n"
        self.run_chat([cut], [8192])
        before = self.database.load_history()
        self.assertTrue(before[-1]["truncated"])

        for reason in ("stop", "length"):
            with self.subTest(reason=reason):
                repeated = event("  첫 문장\n", reason) + b"data: [DONE]\n\n"
                requests = self.run_chat([repeated], [8192], prompts=["more0"])
                self.assertEqual(len(requests), 1)
                self.assertEqual(self.database.load_history(), before)

        self.run_chat([SUCCESS], [8192], prompts=["more0"])
        last = self.database.load_history()[-1]
        self.assertEqual(last["content"], "첫 문장정상 응답")
        self.assertNotIn("truncated", last)

    # 이어쓰기 도중 연결이 끊긴 경우
    def test_continue_interrupted(self):
        cut = event("앞부분", "length") + b"data: [DONE]\n\n"

        self.run_chat([cut], [8192])
        before = self.database.load_history()

        self.run_chat(
            [event("미완성")], [8192], prompts=["more0"]
        )

        self.assertEqual(self.database.load_history(), before)

    # 이전 답변이 컨텍스트에 들어가지 않는 경우
    def test_continue_without_room(self):
        cut = event("앞부분", "length") + b"data: [DONE]\n\n"

        self.run_chat([cut], [8192])
        before = self.database.load_history()

        requests = self.run_chat(
            [], [2048], prompts=["more0"]
        )

        self.assertEqual(requests, [])
        self.assertEqual(self.database.load_history(), before)

    def test_reconnect(self):
        requests = self.run_chat([SUCCESS], [8192, 8192], offline_first=True)
        self.assertEqual(len(requests), 1)
        self.assertEqual(self.database.load_history()[-2]["content"], "입력 1")

    def test_oversized_input_no_post(self):
        self.assertEqual(self.run_chat([], [1024]), [])
        self.assertEqual(self.database.load_history(), self.original)

    def test_corrupt_file_protected(self):
        project_paths.HISTORY_PATH.write_text("[", encoding="utf-8")
        self.assertEqual(self.run_chat([], []), [])
        self.assertEqual(project_paths.HISTORY_PATH.read_text(encoding="utf-8"), "[")


if __name__ == "__main__":
    unittest.main()
