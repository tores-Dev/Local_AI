"""SQLite 대화 기록. 한 행에 질문과 답변 한 쌍을 저장합니다."""
import sqlite3
from contextlib import closing
from pathlib import Path


class ConversationDatabase:
    def __init__(self, path: Path):
        self.path = path
        self._last_turn = None

    def load_history(self):
        """처음 실행할 때 표를 만들고 기존 대화를 시간순으로 복원합니다."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        history = []
        last_turn = None

        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS turns (
                    id INTEGER PRIMARY KEY,
                    question TEXT NOT NULL CHECK (length(trim(question)) > 0),
                    answer TEXT NOT NULL CHECK (length(trim(answer)) > 0),
                    truncated INTEGER NOT NULL CHECK (truncated IN (0, 1)),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            rows = connection.execute("""
                SELECT id, question, answer, truncated FROM turns ORDER BY id
            """)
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

        self._last_turn = last_turn
        return history

    def save_turn(self, question, answer, truncated, *, continuing=False):
        """일반 답변은 추가하고, 이어쓰기는 직전 답변에 새 조각만 붙입니다."""
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("빈 답변은 저장할 수 없습니다.")
        if type(truncated) is not bool:
            raise ValueError("답변 중단 상태는 True 또는 False여야 합니다.")
        if not continuing and (not isinstance(question, str) or not question.strip()):
            raise ValueError("빈 질문은 저장할 수 없습니다.")

        # with connection은 성공 시 커밋하고, 실패 시 롤백합니다.
        # closing은 Windows에서도 파일을 사용한 뒤 연결을 닫습니다.
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            current = connection.execute("""
                SELECT id, question, answer, truncated
                FROM turns ORDER BY id DESC LIMIT 1
            """).fetchone()
            if current != self._last_turn:
                raise ValueError("다른 실행 창에서 기록이 변경됐습니다. 다시 실행하세요.")

            if continuing:
                if current is None or not current[3]:
                    raise ValueError("이어 쓸 답변이 없습니다.")
                turn_id, question, previous_answer, _ = current
                connection.execute("""
                    UPDATE turns SET answer = answer || ?, truncated = ?
                    WHERE id = ?
                """, (answer, truncated, turn_id))
                answer = previous_answer + answer
            else:
                cursor = connection.execute("""
                    INSERT INTO turns (question, answer, truncated)
                    VALUES (?, ?, ?)
                """, (question, answer, truncated))
                turn_id = cursor.lastrowid

        # 실제로 커밋이 완료된 뒤에만 마지막 대화 정보를 갱신합니다.
        self._last_turn = (turn_id, question, answer, int(truncated))
