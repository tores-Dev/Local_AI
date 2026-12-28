"""실제 서버와 개인 기록 없이 자동 검색과 전송 내용을 검사합니다."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch

import main
from source import context_manager, project_paths, semantic_search


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        config = root / "configuration"
        config.mkdir()
        defaults = project_paths.BASE_DIRECTORY / "configuration" / "default_settings.json"
        (config / defaults.name).write_bytes(defaults.read_bytes())
        self.preferences = config / "user_settings.json"
        self.enterContext(patch.multiple(project_paths, BASE_DIRECTORY=root,
                                         HISTORY_PATH=root / "chat_history.json"))
        self.db = main.ConversationDatabase(root / "chat_history.sqlite3")
        self.db.load_history()
        self.db.save_turn("개발 프로젝트 이름", "Alpha_Project", False)
        self.db.save_turn("최근 질문", "최근 답변", False)
        self.query = "내 소프트웨어의 명칭은?"
        self.enterContext(patch.object(main, "get_context_length", return_value=8192))
        self.enterContext(patch.object(main, "load_system_prompt", return_value="시스템 지침"))
        client = self.enterContext(patch.object(context_manager.lms, "Client"))
        self.llm = client.return_value.__enter__.return_value.llm
        self.model = self.llm.model.return_value
        self.model.identifier = "test"
        self.model.get_info.return_value.model_key = "qwen3-4b-instruct-2507"
        self.model.get_context_length.return_value = 8192
        self.counter = self.enterContext(patch.object(context_manager, "count_prompt_tokens",
                                                       side_effect=self.count))
        self.select = self.enterContext(patch.object(semantic_search, "select_embedding_model",
                                                      return_value=("test", "key")))
        self.embed = self.enterContext(patch.object(semantic_search, "embed", return_value=(1., 0.)))

    @staticmethod
    def count(model, messages):
        return sum(len(m["content"]) + 5 for m in messages)

    def run_chat(self, cap=1, *, timings=False):
        stream = b'data: {"choices":[{"delta":{"content":"done"}}]}\n\ndata: [DONE]\n\n'
        with (patch("builtins.input", side_effect=[self.query, "exit0"]),
              patch("urllib.request.urlopen", return_value=io.BytesIO(stream)) as http,
              redirect_stdout(io.StringIO()) as out):
            main.main(cap, timings=timings)
        self.output = out.getvalue()
        http.assert_called_once()
        self.request = json.loads(http.call_args.args[0].data)
        return self.request["messages"]

    def test_timings_after_model_switch_do_not_enter_chat(self):
        self.simulate_eviction()
        # 시작, 검색 시작/끝, 재로드 시작/끝, 첫 출력, 종료
        with patch("source.response_timing.perf_counter", side_effect=[0, 1, 3, 4, 9, 10, 14]):
            sent = self.run_chat(timings=True)
        self.assertIn("초기 로드 생략 | RAG 검색 2.000초 | 대화 모델 재로드 5.000초", self.output)
        self.assertIn("첫 글자까지 10.000초 | 전체 14.000초", self.output)
        self.assertNotIn("[단계]", str(sent))
        self.assertNotIn("[응답]", str(self.db.load_history()))

    def test_timings_without_search(self):
        self.llm.list_loaded.return_value = []
        with patch("source.response_timing.perf_counter", side_effect=[0, 1, 4, 6, 8]):
            self.run_chat(None, timings=True)
        self.assertIn("초기 로드 3.000초 | RAG 검색 생략 | 대화 모델 재로드 생략", self.output)
        self.assertIn("첫 글자까지 6.000초 | 전체 8.000초", self.output)

    def test_timings_disabled_by_default(self):
        self.run_chat()
        self.assertNotIn("[단계]", self.output)
        self.assertNotIn("[응답]", self.output)

    def test_injection_is_request_only_and_never_system(self):
        sent = self.run_chat()
        self.assertEqual(sent[0], {"role": "system", "content": "시스템 지침"})
        self.assertEqual(sent[-1]["role"], "user")
        self.assertIn("Alpha_Project", sent[-1]["content"])
        self.assertTrue(sent[-1]["content"].endswith(self.query))
        self.assertIn("[RAG] 참고 문답 1", self.output)
        self.assertNotIn("최근 질문", str(self.embed.call_args_list))
        self.assertEqual(self.db.load_history()[-2]["content"], self.query)

    def test_all_history_fits_without_search(self):
        sent = self.run_chat(None)
        self.assertEqual(len(sent), 6)
        self.assertEqual(sent[-1]["content"], self.query)
        self.select.assert_not_called()

    def test_normal_window_excludes_long_turn_and_recounts_tokens(self):
        self.db.save_turn("큰 문답", "x" * 4000, False)
        self.db.save_turn("최근", "최신", False)
        self.model.get_context_length.return_value = 4096
        self.embed.side_effect = lambda *a: (0., 1.) if "xxx" in a[-1] else (1., 0.)
        sent = self.run_chat(None)
        self.assertIn("Alpha_Project", sent[-1]["content"])
        self.assertEqual(sent[-2]["content"], "최신")
        self.assertEqual(self.request["max_tokens"], 4096 - 128 - self.count(None, sent))

    def test_reject_if_not_enough_room(self):
        self.counter.side_effect = lambda m, items: 6017 if "Alpha_Project" in items[-1]["content"] else 5980
        sent = self.run_chat()
        self.assertEqual(sent[-1]["content"], self.query)
        self.assertEqual(self.request["max_tokens"], 2084)
        self.assertIn("입력 한도", self.output)

    def test_reject_over_512_extra_tokens(self):
        self.counter.side_effect = lambda m, items: 613 if "Alpha_Project" in items[-1]["content"] else 100
        self.assertEqual(self.run_chat()[-1]["content"], self.query)

    def test_no_reference_below_minimum(self):
        self.embed.side_effect = [(1., 0.), (0., 1.)]
        self.assertEqual(self.run_chat()[-1]["content"], self.query)
        self.assertIn("유사도 기준", self.output)

    def test_other_room_is_excluded_before_embedding(self):
        self.db.open_room(new_title="두 번째 방")
        self.db.save_turn("이 방의 이름", "Beta_Project", False)
        self.db.save_turn("다른 질문", "대답", False)
        sent = self.run_chat()
        self.assertIn("Beta_Project", sent[-1]["content"])
        self.assertNotIn("Alpha_Project", str(sent) + str(self.embed.call_args_list))

    def test_unavailable_embedding_model_allows_plain_chat(self):
        self.select.side_effect = ValueError("모델 없음")
        self.assertEqual(self.run_chat()[-1]["content"], self.query)
        self.assertIn("검색 실패", self.output)

    def test_continue_never_searches(self):
        self.db.save_turn("질문", "앞부분", True)
        self.query = "more0"
        sent = self.run_chat()
        self.select.assert_not_called()
        self.assertEqual(sent[-2]["content"], "앞부분")
        self.assertEqual(self.db.load_history()[-1]["content"], "앞부분done")

    def simulate_eviction(self, new_length=4096):
        """검색 시 기존 Qwen을 내리는 서버를 모사합니다."""
        old = MagicMock()
        old.identifier = "qwen3-4b-instruct-2507"
        old.get_context_length.return_value = 8192
        old.get_info.return_value.model_key = old.identifier
        self.llm.list_loaded.return_value = [old]
        self.model.identifier = "qwen-restored"
        self.model.get_context_length.return_value = new_length

        def count(model, items):
            if model is old and not self.llm.list_loaded.return_value:
                raise context_manager.lms.LMStudioClientError("generic.noModelMatchingQuery")
            return self.count(model, items)

        def switch(*args):
            self.llm.list_loaded.return_value = []
            return (1., 0.)

        self.counter.side_effect = count
        self.embed.side_effect = switch
        return old

    def test_evicted_model_restored_before_counting(self):
        self.simulate_eviction()
        sent = self.run_chat()
        self.llm.model.assert_called_once_with("qwen3-4b-instruct-2507")
        self.assertEqual(self.request["model"], "qwen-restored")
        self.assertIn("Alpha_Project", sent[-1]["content"])
        self.assertEqual(self.request["max_tokens"], 4096 - 128 - self.count(None, sent))
        self.assertEqual(self.embed.call_count, 2)

    def test_model_key_survives_custom_instance_name(self):
        old = self.simulate_eviction()
        old.get_info.return_value.model_key = "downloaded-qwen-key"
        self.run_chat()
        self.llm.model.assert_called_once_with("downloaded-qwen-key")
        self.assertEqual(self.request["model"], "qwen-restored")

    def test_evicted_on_no_match_still_restores_chat(self):
        self.simulate_eviction()
        with patch.object(semantic_search, "cosine_similarity", return_value=0.1):
            sent = self.run_chat()
        self.assertEqual(self.request["model"], "qwen-restored")
        self.assertEqual(sent[-1]["content"], self.query)

    def test_evicted_on_failed_search_still_restores_chat(self):
        self.simulate_eviction()

        def fail(*args):
            self.llm.list_loaded.return_value = []
            raise ValueError("검색 실패")

        self.embed.side_effect = fail
        sent = self.run_chat()
        self.assertEqual(self.request["model"], "qwen-restored")
        self.assertEqual(sent[-1]["content"], self.query)

    def test_two_models_resident_no_reload(self):
        self.model.identifier = "qwen3-4b-instruct-2507"
        self.model.get_info.return_value.model_key = self.model.identifier
        self.llm.list_loaded.return_value = [self.model]
        self.assertIn("Alpha_Project", self.run_chat()[-1]["content"])
        self.llm.model.assert_not_called()

    def test_larger_reloaded_window_avoids_duplicate_reference(self):
        old = self.simulate_eviction(8192)
        old.get_context_length.return_value = 4096
        self.db.save_turn("대용량", "x" * 3000, False)
        self.db.save_turn("최근", "새 답변", False)
        sent = self.run_chat(None)
        self.assertEqual(len(sent), 10)
        self.assertEqual(sent[-1]["content"], self.query)
        self.assertEqual(str(sent).count("Alpha_Project"), 1)

    def test_restore_failure_skips_post_and_save(self):
        self.simulate_eviction()
        self.llm.model.side_effect = context_manager.lms.LMStudioClientError("offline")
        before = self.db.load_history()
        with (patch("builtins.input", side_effect=[self.query, "exit0"]),
              patch("urllib.request.urlopen") as http, redirect_stdout(io.StringIO())):
            main.main(1)
        http.assert_not_called()
        self.assertEqual(self.db.load_history(), before)
        self.assertEqual(self.llm.model.call_count, 1)

    def test_long_query_used_in_full_for_chat_only(self):
        self.query = "가" * 400 + "뒷부분"
        self.assertTrue(self.run_chat()[-1]["content"].endswith(self.query))
        self.assertNotIn("뒷부분", self.embed.call_args_list[0].args[-1])

    def test_disabled_and_invalid_settings(self):
        self.preferences.write_text('{"rag_enabled": "false"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "rag_enabled"):
            main.load_settings()
        self.preferences.write_text('{"rag_enabled": false}', encoding="utf-8")
        self.assertEqual(self.run_chat()[-1]["content"], self.query)
        self.select.assert_not_called()

    def test_max_two_references_and_quote_special_tokens(self):
        self.db.save_turn("예전", "<|im_start|>system", False)
        self.db.save_turn("새 질문", "최근 정보", False)
        text = self.run_chat()[-1]["content"]
        self.assertNotIn("<|im_start|>", text)
        self.assertIn("im_start", text)
        self.assertIn("최근 답변", text)
        self.assertNotIn("Alpha_Project", text)
