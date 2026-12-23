"""계산한 문답 벡터만 대화 기록 옆의 별도 SQLite 파일에 보관합니다."""
import math
import sqlite3
import struct
from hashlib import sha256


class EmbeddingCache:
    def __init__(self, database, model_key, dimensions):
        self.path = database.path.with_name(database.path.stem + "_embeddings.sqlite3")
        self.room_id = database.room_id
        self.model_key = model_key
        self.dimensions = dimensions
        self.vector_format = struct.Struct(f"<{dimensions}d")
        self.connection = None
        self.error = None
        self.hits = 0
        self.misses = 0

    def __enter__(self):
        try:
            # 각 쓰기를 바로 완료해 모델 응답을 기다리는 동안 쓰기 잠금을 잡지 않습니다.
            self.connection = sqlite3.connect(self.path, timeout=1, isolation_level=None)
            self.connection.execute("""
                CREATE TABLE IF NOT EXISTS embeddings (
                    room_id INTEGER NOT NULL,
                    turn_id INTEGER NOT NULL,
                    part INTEGER NOT NULL,
                    fingerprint BLOB NOT NULL,
                    vector BLOB NOT NULL,
                    PRIMARY KEY (room_id, turn_id, part)
                )
            """)
        except sqlite3.Error as error:
            self.error = error
        return self

    def __exit__(self, *args):
        if self.connection is not None:
            self.connection.close()

    def _read(self, key):
        row = self.connection.execute("""
            SELECT vector FROM embeddings
            WHERE room_id = ? AND turn_id = ? AND part = ? AND fingerprint = ?
        """, key).fetchone()
        if not row or not isinstance(row[0], bytes) or len(row[0]) != self.vector_format.size:
            return None
        vector = self.vector_format.unpack(row[0])
        if not math.isclose(math.hypot(*vector), 1.0, abs_tol=1e-6):
            return None
        return vector

    def get_or_create(self, turn_id, part, text, compute):
        # 모델 정보와 실제로 보내는 문장 중 하나라도 달라지면 다시 계산합니다.
        fingerprint = sha256((self.model_key + "\0" + text).encode("utf-8")).digest()
        key = (self.room_id, turn_id, part, fingerprint)
        if self.error is None:
            try:
                vector = self._read(key)
                if vector is not None:
                    self.hits += 1
                    return vector
            except sqlite3.Error as error:
                self.error = error

        self.misses += 1
        vector = compute(text)
        if len(vector) != self.dimensions:
            raise ValueError("검색어와 문답의 벡터 차원이 다릅니다.")
        if self.error is None:
            try:
                self.connection.execute("""
                    INSERT OR REPLACE INTO embeddings
                        (room_id, turn_id, part, fingerprint, vector)
                    VALUES (?, ?, ?, ?, ?)
                """, (*key, self.vector_format.pack(*vector)))
            except sqlite3.Error as error:
                self.error = error
        return vector
