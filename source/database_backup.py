"""개인 대화 DB를 변경하기 전 같은 폴더에 독립된 복사본을 만듭니다."""
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile


def backup_database(path, prefix="before_import_"):
    """쓰기 잠금을 확보한 동안 다른 읽기 연결에서 기존 DB를 백업합니다."""
    with NamedTemporaryFile(dir=path.parent, prefix=prefix, suffix=".sqlite3",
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
