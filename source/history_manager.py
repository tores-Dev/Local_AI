"""이전 JSON 기록 검증과 답변 저장을 담당합니다."""

import json

from . import project_paths


def can_continue(history):
    return bool(history) and history[-1].get("truncated") is True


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


def store_reply(db, history, question, answer, truncated, continuing):
    """저장에 성공한 문답만 메모리에 반영합니다."""
    if continuing and not can_continue(history):
        raise ValueError("이어 쓸 답변이 없습니다.")
    if continuing and answer.strip() == history[-1]["content"].strip():
        raise ValueError("직전 답변과 같아 추가하지 않았습니다.")
    db.save_turn(question, answer, truncated, continuing=continuing)
    if continuing:
        history[-1]["content"] += answer
    else:
        history.extend([{"role": "user", "content": question},
                        {"role": "assistant", "content": answer}])
    if truncated:
        history[-1]["truncated"] = True
    else:
        history[-1].pop("truncated", None)
