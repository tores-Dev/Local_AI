"""창과 모델 사이의 통신. 작업 프로세스는 대화 기록을 저장하지 않습니다."""
from contextlib import redirect_stdout

from .history_manager import CONTINUE_PROMPT
from .ai_client import ask_ai
from .context_manager import prepare_request
from .response_timing import ResponseTiming
from .semantic_search import semantic_search
from .settings_manager import load_system_prompt


class Progress:
    """기존 컨텍스트 관리자가 출력하는 진행 정보를 상태 표시줄로 보냅니다."""
    def __init__(self, pipe):
        self.pipe = pipe

    def write(self, text):
        if text.strip():
            self.pipe.send(("status", text.strip()))
        return len(text)

    def flush(self):
        pass


def run_job(pipe, mode, db, history, question, settings):
    try:
        with redirect_stdout(Progress(pipe)):
            if mode == "keyword":
                matches = db.search_turns(question)
                pipe.send(("results", [(f"문답 {n}", q, a) for n, q, a in matches]))
                return
            if mode == "semantic":
                matches = semantic_search(db, question, settings, full_answer=True)
                pipe.send(("results", [(f"문답 {n}   ·   유사도 {score:.3f}", q, a)
                                       for score, n, q, a in matches]))
                return

            continuing = mode == "continue"
            if continuing:
                if not history or not history[-1].get("truncated"):
                    raise ValueError("이어 쓸 답변이 없습니다.")
                question = CONTINUE_PROMPT
            timing = ResponseTiming()
            messages, model, limit = prepare_request(
                settings, {"role": "system", "content": load_system_prompt()},
                history, {"role": "user", "content": question},
                database=None if continuing else db, timing=timing)
            if continuing and len(messages) < 4:
                raise ValueError("직전 문답이 컨텍스트에 들어가지 않습니다.")
            pipe.send(("status", "답변을 기다리고 있습니다…"))
            answer, truncated = ask_ai(
                messages, settings, model, limit, timing=timing,
                on_text=lambda part: pipe.send(("text", part)))
            pipe.send(("done", answer, truncated, timing.summary()))
    except Exception as error:
        pipe.send(("error", str(error) or type(error).__name__))
    finally:
        pipe.close()
