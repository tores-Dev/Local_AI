"""기존 JSON 대화를 이 컴퓨터의 SQLite 기록 앞에 한 번만 가져옵니다."""
import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import project_paths
from .conversation_database import ConversationDatabase
from .history_manager import load_history


def read_turns():
    """v1.0의 검증을 재사용하고, 이어쓰기 상태도 검사합니다."""
    history = load_history()
    turns = []
    for i in range(0, len(history), 2):
        question, response = history[i:i + 2]
        truncated = response.get("truncated", False)
        if type(truncated) is not bool:
            raise ValueError(f"JSON의 {i // 2 + 1}번째 답변 중단 표시가 잘못됐습니다.")
        turns.append((question["content"], response["content"], int(truncated)))
    return turns


def check_database(connection, fingerprint):
    """기존 기록과 이전 이력을 확인합니다. 본문은 화면에 출력하지 않습니다."""
    if connection.execute("PRAGMA quick_check").fetchone() != ("ok",):
        raise ValueError("SQLite 무결성 검사에 실패했습니다.")
    count, first_id = connection.execute("SELECT COUNT(*), MIN(id) FROM turns").fetchone()
    marker = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='json_import'"
    ).fetchone()
    if marker:
        row = connection.execute("SELECT fingerprint FROM json_import WHERE id=1").fetchone()
        if row != (fingerprint,):
            raise ValueError("이미 이전한 DB입니다. JSON이 바뀌어 자동 병합을 중단했습니다.")
        return count, first_id, True
    return count, first_id, False


def backup_database(path):
    """쓰기 잠금을 확보한 동안 다른 읽기 연결에서 기존 DB를 백업합니다."""
    with NamedTemporaryFile(dir=path.parent, prefix="before_import_", suffix=".sqlite3",
                            delete=False) as file:
        backup = Path(file.name)
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as source:
            with closing(sqlite3.connect(backup)) as target:
                source.backup(target)
                if target.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                    raise ValueError("백업 파일을 확인할 수 없습니다.")
    except BaseException:
        backup.unlink(missing_ok=True)
        raise
    return backup


def import_on_startup():
    """최초 실행에서만 이전합니다. 완료된 DB는 남겨 둔 JSON을 읽지 않습니다."""
    source = project_paths.HISTORY_PATH
    if not source.exists():
        return

    path = source.with_suffix(".sqlite3").resolve()
    if path.exists():
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            if db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='json_import'"
            ).fetchone():
                if not db.execute("SELECT 1 FROM json_import WHERE id=1").fetchone():
                    raise ValueError("이전 완료 기록이 손상되었습니다. 백업을 확인하세요.")
                return

    # 이전 여부를 쓰기 트랜잭션 안에서 다시 검사합니다.
    migrate(apply=True)


def migrate(*, apply=False):
    path = project_paths.HISTORY_PATH.with_suffix(".sqlite3").resolve()
    turns = read_turns()
    if not turns:
        print("[건너뜀] JSON 파일이 없거나 대화가 0쌍입니다. 변경하지 않았습니다.")
        return 0

    # 들여쓰기나 줄바꿈 형식만 바뀐 JSON도 같은 기록으로 인식합니다.
    fingerprint = hashlib.sha256(json.dumps(turns).encode("ascii")).hexdigest()
    existed = path.exists()
    if not existed and not apply:
        print(f"[미리보기] JSON {len(turns)}쌍 | 새 SQLite DB 생성 예정")
        return 0
    if not existed:
        ConversationDatabase(path).load_history()

    mode = "rw" if apply else "ro"
    with closing(sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True)) as db, db:
        db.execute("BEGIN IMMEDIATE" if apply else "BEGIN")
        count, first_id, done = check_database(db, fingerprint)
        if done:
            print(f"[건너뜀] 이미 이전한 JSON입니다. SQLite {count}쌍 | 추가 0쌍")
            return 0
        total = count + len(turns)
        if not apply:
            print(f"[미리보기] JSON {len(turns)}쌍 + 기존 SQLite {count}쌍 = 총 {total}쌍")
            return 0

        if existed:
            print(f"[백업] {backup_database(path)}")

        # v1.1은 id 순서로 읽습니다. 기존 번호와 마지막 답변을 유지합니다.
        start = 1 if first_id is None else min(first_id, 0) - len(turns)
        db.executemany(
            "INSERT INTO turns (id, question, answer, truncated) VALUES (?, ?, ?, ?)",
            ((start + i, *turn) for i, turn in enumerate(turns)),
        )
        saved = db.execute(
            "SELECT question, answer, truncated FROM turns WHERE id >= ? AND id < ? ORDER BY id",
            (start, start + len(turns)),
        )
        if any(saved.fetchone() != turn for turn in turns):
            raise ValueError("이전한 대화의 내용이 원본과 일치하지 않습니다.")
        if db.execute("SELECT COUNT(*) FROM turns").fetchone()[0] != total:
            raise ValueError("이전 후 대화 개수가 예상과 다릅니다.")

        # 대화와 이전 완료 표시를 한 번에 확정합니다.
        db.execute("""
            CREATE TABLE json_import (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                fingerprint TEXT NOT NULL,
                pair_count INTEGER NOT NULL,
                imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        db.execute("INSERT INTO json_import (id, fingerprint, pair_count) VALUES (1, ?, ?)",
                   (fingerprint, len(turns)))

    print(f"[이전 완료] 추가 {len(turns)}쌍 | 기존 {count}쌍 | 총 {total}쌍")
    return len(turns)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="미리보기 대신 실제 이전을 실행합니다.")
    args = parser.parse_args()
    try:
        migrate(apply=args.apply)
    except (OSError, ValueError, sqlite3.Error, OverflowError) as error:
        print(f"[이전 중단] {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
