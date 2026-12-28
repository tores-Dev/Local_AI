"""터미널과 데스크톱의 공통 요청 준비 규칙을 검사합니다."""

import unittest
from unittest.mock import patch

from source.chat_session import CONTINUE_PROMPT, ContinuationError, open_session, prepare_turn
from source.history_manager import store_reply
from tests.temporary_project import temporary_project


class ChatSessionTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(temporary_project())
        self.db, self.history = open_session()
        self.prepare = self.enterContext(patch("source.chat_session.prepare_request"))
        self.prepare.return_value = ([{}] * 4, "model", 100)

    def test_question_keeps_search_and_recent_limit(self):
        prepare_turn({}, "지침", self.db, self.history, "질문", recent_pairs=2)
        args, options = self.prepare.call_args
        self.assertEqual(args[1], {"role": "system", "content": "지침"})
        self.assertEqual(args[3], {"role": "user", "content": "질문"})
        self.assertIs(options["database"], self.db)
        self.assertEqual(options["recent_pairs"], 2)

    def test_continue_ignores_draft_and_disables_search_and_recent_limit(self):
        store_reply(self.db, self.history, "질문", "앞부분", True, False)
        prepare_turn({}, "지침", self.db, self.history, "미전송 초안",
                     continuing=True, recent_pairs=1)
        args, options = self.prepare.call_args
        self.assertEqual(args[3], {"role": "user", "content": CONTINUE_PROMPT})
        self.assertIsNone(options["database"])
        self.assertIsNone(options["recent_pairs"])
        self.assertEqual(self.history, self.db.load_history())

    def test_completed_answer_cannot_be_extended(self):
        store_reply(self.db, self.history, "질문", "답변", False, False)
        with self.assertRaises(ContinuationError):
            prepare_turn({}, "지침", self.db, self.history, "", continuing=True)
        self.prepare.assert_not_called()

    def test_continue_requires_previous_turn_in_model_input(self):
        store_reply(self.db, self.history, "질문", "앞부분", True, False)
        self.prepare.return_value = ([{}, {}], "model", 100)
        with self.assertRaisesRegex(ContinuationError, "입력 한도"):
            prepare_turn({}, "지침", self.db, self.history, "", continuing=True)
        self.assertEqual(self.history, self.db.load_history())
