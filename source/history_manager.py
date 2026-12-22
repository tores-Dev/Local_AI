import json
from . import project_paths


## 대화 기록 불러오기
def load_history():
    """기록이 없으면 빈 목록을 반환하고, 기존 기록의 순서와 내용을 검증합니다."""
    try:
        text = project_paths.HISTORY_PATH.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []

    history = json.loads(text)

    if not isinstance(history, list) or len(history) % 2 != 0:
        raise ValueError("질문과 답변의 개수가 맞지 않습니다.")

    for index, message in enumerate(history):
        expected_role = "user" if index % 2 == 0 else "assistant"

        if not isinstance(message, dict) or message.get("role") != expected_role:
            raise ValueError("대화 순서가 올바르지 않습니다.")

        content = message.get("content")

        if not isinstance(content, str) or not content.strip():
            raise ValueError("메시지 내용이 올바르지 않습니다.")

    return history


## 대화 기록 저장하기
def save_history(history):
    """전체 기록을 임시 파일에 쓴 뒤 기존 파일을 교체합니다."""
    project_paths.HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = project_paths.HISTORY_PATH.with_suffix(".tmp")

    text = json.dumps(history, ensure_ascii=False, indent=2)
    temporary_path.write_text(text, encoding="utf-8")
    temporary_path.replace(project_paths.HISTORY_PATH)