"""SQLite 대화 기록. 각 창은 자신이 연 방의 대화만 읽고 씁니다."""
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from .database_backup import backup_database


def validate_title(title):
    title = title.strip()
    if not 1 <= len(title) <= 80 or not title.isprintable():
        raise ValueError("대화방 이름은 표시 가능한 문자 1~80자로 입력하세요.")
    return title


class ConversationDatabase:
    def __init__(self, path: Path):
        self.path = path
        self.room_id = None
        self.room_title = None
        self._last_turn = None

    @contextmanager
    def _transaction(self, *, setup=False):
        with closing(sqlite3.connect(self.path)) as db, db:
            # 기존 행에 기본 외래 키를 추가할 때만 검사를 미루고 커밋 전에 확인합니다.
            db.execute("PRAGMA foreign_keys = OFF" if setup else "PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE")
            yield db

    def _prepare_tables(self, db):
        columns = {row[1] for row in db.execute("PRAGMA table_info(turns)")}
        if "room_id" in columns:
            return

        if columns:
            if not {"id", "question", "answer", "truncated", "created_at"} <= columns:
                raise ValueError("지원하지 않는 대화 테이블 구조입니다.")
            backup = backup_database(self.path.resolve(), prefix="before_rooms_")
            print(f"[대화방 전환 전 백업] {backup}")

        db.execute("""
            CREATE TABLE rooms (
                id INTEGER PRIMARY KEY,
                title TEXT NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 80),
                active INTEGER NOT NULL DEFAULT 0 CHECK (active IN (0, 1))
            )
        """)
        db.execute("CREATE UNIQUE INDEX one_active_room ON rooms(active) WHERE active = 1")
        db.execute("INSERT INTO rooms (id, title, active) VALUES (1, '기본 대화', 1)")

        if columns:
            # 기존 id(이전 도구가 사용한 음수 포함), 본문과 중단 상태는 유지합니다.
            db.execute("""
                ALTER TABLE turns ADD COLUMN room_id INTEGER NOT NULL DEFAULT 1
                REFERENCES rooms(id)
            """)
        else:
            db.execute("""
                CREATE TABLE turns (
                    id INTEGER PRIMARY KEY,
                    question TEXT NOT NULL CHECK (length(trim(question)) > 0),
                    answer TEXT NOT NULL CHECK (length(trim(answer)) > 0),
                    truncated INTEGER NOT NULL CHECK (truncated IN (0, 1)),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    room_id INTEGER NOT NULL DEFAULT 1 REFERENCES rooms(id)
                )
            """)
        db.execute("CREATE INDEX turns_by_room ON turns(room_id, id)")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("대화방 연결을 확인하지 못했습니다.")

    def load_history(self):
        """앱을 시작할 때 마지막으로 선택한 대화방을 복원합니다."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._transaction(setup=True) as db:
            self._prepare_tables(db)
            db.execute("""CREATE TABLE IF NOT EXISTS hidden_rooms (
                room_id INTEGER PRIMARY KEY REFERENCES rooms(id) ON DELETE CASCADE
            )""")
            room = db.execute("SELECT id, title FROM rooms WHERE active = 1").fetchone()
            if room is None:
                raise ValueError("마지막 대화방을 찾을 수 없습니다.")
            history, last_turn = self._read_room(db, room[0])
        self.room_id, self.room_title = room
        self._last_turn = last_turn
        return history

    @staticmethod
    def _read_room(db, room_id):
        history = []
        last_turn = None
        rows = db.execute("""
            SELECT id, question, answer, truncated FROM turns WHERE room_id = ? ORDER BY id
        """, (room_id,))
        for turn in rows:
            _, question, answer, truncated = turn
            if not all(isinstance(text, str) and text.strip()
                       for text in (question, answer)) or truncated not in (0, 1):
                raise ValueError("저장된 대화 형식이 올바르지 않습니다.")
            history.append({"role": "user", "content": question})
            response = {"role": "assistant", "content": answer}
            if truncated:
                response["truncated"] = True
            history.append(response)
            last_turn = turn
        return history, last_turn

    def room_turns(self):
        """의미 검색에 사용할 현재 방의 문답을 최신순으로 읽습니다."""
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("""
                SELECT id, question, answer FROM turns
                WHERE room_id = ? ORDER BY id DESC
            """, (self.room_id,)).fetchall()

    def list_rooms(self, *, hidden=False):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("""
                SELECT rooms.id, rooms.title, COUNT(turns.id)
                FROM rooms LEFT JOIN turns ON turns.room_id = rooms.id
                WHERE (rooms.id IN (SELECT room_id FROM hidden_rooms)) = ?
                GROUP BY rooms.id ORDER BY rooms.id
            """, (int(hidden),)).fetchall()

    def open_room(self, room_id=None, *, new_title=None):
        """방을 만들거나 선택합니다. 실패하면 화면과 DB 모두 원래 방을 유지합니다."""
        with self._transaction() as db:
            if new_title is not None:
                title = validate_title(new_title)
                room_id = db.execute("INSERT INTO rooms (title) VALUES (?)", (title,)).lastrowid
            room = db.execute("SELECT id, title FROM rooms WHERE id = ?", (room_id,)).fetchone()
            if room is None:
                raise ValueError("대화방이 없습니다. list0으로 번호를 확인하세요.")
            history, last_turn = self._read_room(db, room[0])
            db.execute("DELETE FROM hidden_rooms WHERE room_id = ?", (room[0],))
            db.execute("UPDATE rooms SET active = 0 WHERE active = 1")
            db.execute("UPDATE rooms SET active = 1 WHERE id = ?", (room[0],))
        self.room_id, self.room_title = room
        self._last_turn = last_turn
        return history

    def search_turns(self, keyword):
        """현재 방에서 검색어가 있는 최근 문답을 최대 3쌍 찾습니다."""
        keyword = keyword.strip()

        if not keyword:
            raise ValueError("사용법: search0 검색어")

        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("""
                SELECT id, question, answer
                FROM turns
                WHERE room_id = ?
                  AND (instr(lower(question), lower(?)) > 0
                       OR instr(lower(answer), lower(?)) > 0)
                ORDER BY id DESC
                LIMIT 3
            """, (self.room_id, keyword, keyword)).fetchall()

    def remove_current_room(self, *, delete_history=False):
        """기본은 숨기기입니다. 다음 방 선택과 삭제를 한 트랜잭션으로 묶습니다."""
        if type(delete_history) is not bool:
            raise ValueError("삭제 여부는 True 또는 False여야 합니다.")
        old = self.room_id
        cache = self.path.with_name(self.path.stem + "_embeddings.sqlite3")
        with self._transaction() as db:
            current = db.execute("SELECT id, title FROM rooms WHERE active=1").fetchone()
            if current != (old, self.room_title) or self._read_room(db, old)[1] != self._last_turn:
                raise ValueError("다른 창에서 대화방이 변경됐습니다. 다시 실행하세요.")
            next_room = db.execute("""
                SELECT id, title FROM rooms WHERE id <> ?
                AND id NOT IN (SELECT room_id FROM hidden_rooms)
                ORDER BY id DESC LIMIT 1
            """, (old,)).fetchone()
            if next_room is None:
                new_id = db.execute("INSERT INTO rooms(title) VALUES ('새 대화')").lastrowid
                next_room = (new_id, "새 대화")
            history, last_turn = self._read_room(db, next_room[0])
            db.execute("UPDATE rooms SET active=0 WHERE id=?", (old,))
            db.execute("UPDATE rooms SET active=1 WHERE id=?", (next_room[0],))
            if delete_history:
                if cache.exists():
                    db.execute("ATTACH DATABASE ? AS vectors", (str(cache),))
                    if db.execute("SELECT 1 FROM vectors.sqlite_master "
                                  "WHERE type='table' AND name='embeddings'").fetchone():
                        db.execute("DELETE FROM vectors.embeddings WHERE room_id=?", (old,))
                db.execute("DELETE FROM turns WHERE room_id=?", (old,))
                db.execute("DELETE FROM rooms WHERE id=?", (old,))
            else:
                db.execute("INSERT INTO hidden_rooms(room_id) VALUES (?)", (old,))
        self.room_id, self.room_title = next_room
        self._last_turn = last_turn
        return history

    def rename_room(self, title):
        title = validate_title(title)
        with self._transaction() as db:
            row = db.execute("UPDATE rooms SET title = ? WHERE id = ?", (title, self.room_id))
            if row.rowcount != 1:
                raise ValueError("현재 대화방을 찾을 수 없습니다.")
        self.room_title = title

    def save_turn(self, question, answer, truncated, *, continuing=False):
        """일반 답변은 추가하고, 이어쓰기는 직전 답변에 새 조각만 붙입니다."""
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("빈 답변은 저장할 수 없습니다.")
        if type(truncated) is not bool:
            raise ValueError("답변 중단 상태는 True 또는 False여야 합니다.")
        if not continuing and (not isinstance(question, str) or not question.strip()):
            raise ValueError("빈 질문은 저장할 수 없습니다.")

        with self._transaction() as connection:
            current = connection.execute("""
                SELECT id, question, answer, truncated
                FROM turns WHERE room_id = ? ORDER BY id DESC LIMIT 1
            """, (self.room_id,)).fetchone()
            if current != self._last_turn:
                raise ValueError("다른 실행 창에서 기록이 변경됐습니다. 다시 실행하세요.")

            if continuing:
                if current is None or not current[3]:
                    raise ValueError("이어 쓸 답변이 없습니다.")
                turn_id, question, previous_answer, _ = current
                connection.execute("""
                    UPDATE turns SET answer = answer || ?, truncated = ?
                    WHERE id = ? AND room_id = ?
                """, (answer, truncated, turn_id, self.room_id))
                answer = previous_answer + answer
            else:
                cursor = connection.execute("""
                    INSERT INTO turns (room_id, question, answer, truncated)
                    VALUES (?, ?, ?, ?)
                """, (self.room_id, question, answer, truncated))
                turn_id = cursor.lastrowid

        # 실제로 커밋이 완료된 뒤에만 마지막 대화 정보를 갱신합니다.
        self._last_turn = (turn_id, question, answer, int(truncated))
