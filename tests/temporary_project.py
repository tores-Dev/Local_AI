"""실제 개인 설정이나 대화 기록에 의존하지 않는 테스트 환경입니다."""

from contextlib import contextmanager
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from unittest.mock import patch

from source import project_paths


@contextmanager
def temporary_project():
    """공통 기본 설정만 복사하고 각 테스트에 별도의 기록 경로를 제공합니다."""
    with TemporaryDirectory() as folder:
        root = Path(folder)
        defaults = Path("configuration") / "default_settings.json"
        (root / defaults.parent).mkdir()
        copyfile(project_paths.BASE_DIRECTORY / defaults, root / defaults)
        prompt = root / "test_prompt.txt"
        prompt.write_text("테스트 지침", encoding="utf-8")
        with patch.multiple(
            project_paths,
            BASE_DIRECTORY=root,
            PROMPT_PATH=prompt,
            HISTORY_PATH=root / "chat_history.json",
        ):
            yield root
