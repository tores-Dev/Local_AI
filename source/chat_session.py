"""터미널과 데스크톱에서 같은 대화방을 열고 모델 요청을 준비합니다."""

from . import project_paths
from .context_manager import prepare_request
from .conversation_database import ConversationDatabase
from .history_manager import can_continue
from .migrate_history import import_on_startup

CONTINUE_PROMPT = "직전 답변이 끊긴 지점부터 반복 없이 이어서 작성하세요."


class ContinuationError(ValueError):
    """직전 답변을 이어 쓸 수 없을 때 표시할 안내입니다."""


def open_session():
    """필요한 경우에만 이전 JSON을 가져온 뒤 마지막 대화방을 엽니다."""
    import_on_startup()
    database = ConversationDatabase(project_paths.HISTORY_PATH.with_suffix(".sqlite3"))
    return database, database.load_history()


def prepare_turn(settings, system_prompt, database, history, question, *,
                 continuing=False, recent_pairs=None, timing=None):
    """일반 질문에만 과거 문답 검색과 최근 대화 수 제한을 적용합니다."""
    if continuing:
        if not can_continue(history):
            raise ContinuationError("이어 쓸 답변이 없습니다.")
        question = CONTINUE_PROMPT
        database = None
        recent_pairs = None

    messages, model, limit = prepare_request(
        settings,
        {"role": "system", "content": system_prompt},
        history,
        {"role": "user", "content": question},
        database=database,
        recent_pairs=recent_pairs,
        timing=timing,
    )
    # 시스템 지침과 이어쓰기 요청 사이에 직전 질문과 답변이 모두 필요합니다.
    if continuing and len(messages) < 4:
        raise ContinuationError("이전 답변이 입력 한도를 넘습니다. 필요한 부분을 복사해 질문해 주세요.")
    return messages, model, limit
