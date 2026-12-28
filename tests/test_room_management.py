import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from source import desktop_engine
from source.conversation_database import ConversationDatabase
from source.embedding_cache import EmbeddingCache


class RoomManagementTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = ConversationDatabase(Path(temp.name) / "chat.sqlite3")
        self.db.load_history()
        self.db.save_turn("질문", "원래 답변", False)

    def test_hide_last_and_restore_after_restart(self):
        self.assertEqual(self.db.remove_current_room(), [])
        other = ConversationDatabase(self.db.path)
        self.assertEqual(other.load_history(), [])
        self.assertEqual(len(other.list_rooms()), 1)
        self.assertEqual(other.list_rooms(hidden=True), [(1, "기본 대화", 1)])
        self.assertEqual(other.open_room(1)[1]["content"], "원래 답변")
        self.assertEqual(other.list_rooms(hidden=True), [])

    def test_delete_only_target_and_its_cache(self):
        for number in (1, 2):
            if number == 2:
                self.db.open_room(new_title="두 번째")
                self.db.save_turn("두 번째 질문", "답변", False)
            with EmbeddingCache(self.db, "model", 1) as cache:
                cache.get_or_create(number, 0, "예제", lambda text: [1.0])
                self.assertIsNone(cache.error)
        history = self.db.remove_current_room(delete_history=True)
        self.assertEqual(history[1]["content"], "원래 답변")
        self.assertEqual(self.db.list_rooms(), [(1, "기본 대화", 1)])
        with closing(sqlite3.connect(cache.path)) as conn:
            self.assertEqual(conn.execute("SELECT room_id FROM embeddings").fetchall(), [(1,)])
        with closing(sqlite3.connect(self.db.path)) as conn:
            self.assertEqual(conn.execute("SELECT room_id FROM turns").fetchall(), [(1,)])

    def test_delete_last_room(self):
        self.db.remove_current_room(delete_history=True)
        self.assertEqual(self.db.load_history(), [])
        self.assertEqual(len(self.db.list_rooms()), 1)
        self.assertFalse(self.db.list_rooms(hidden=True))
        self.assertNotEqual(self.db.room_id, 1)

    def test_rollback_if_cache_cannot_be_read(self):
        self.db.path.with_name("chat_embeddings.sqlite3").write_bytes(b"invalid database")
        with self.assertRaises(sqlite3.DatabaseError):
            self.db.remove_current_room(delete_history=True)
        self.assertEqual(self.db.list_rooms(), [(1, "기본 대화", 1)])
        self.assertEqual(self.db.load_history()[1]["content"], "원래 답변")

    def test_prevent_stale_window_deletion(self):
        other = ConversationDatabase(self.db.path)
        other.load_history()
        other.save_turn("추가", "다른 창", False)
        with self.assertRaises(ValueError):
            self.db.remove_current_room(delete_history=True)
        self.assertEqual(len(other.room_turns()), 2)

    def test_semantic_rows_use_original_answer(self):
        pipe = Mock()
        with patch("source.semantic_search.select_embedding_model", return_value=("model", "key")), \
                patch("source.semantic_search.embed", return_value=[1.0]), \
                patch.object(self.db, "room_turns", wraps=self.db.room_turns) as read:
            desktop_engine.run_job(pipe, "semantic", self.db, [], "검색어",
                                   {"server_port": 1234, "timeout_seconds": 5, "semantic_min_score": 0})
        read.assert_called_once()
        pipe.send.assert_called_once_with(("results", [
            ("문답 1   ·   유사도 1.000", "질문", "원래 답변")]))
