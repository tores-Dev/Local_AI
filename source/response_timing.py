"""한 번의 질문에 걸린 시간만 측정합니다. 질문이나 답변은 보관하지 않습니다."""
from contextlib import contextmanager
from time import perf_counter


class ResponseTiming:
    def __init__(self):
        self.started = perf_counter()
        self.phases = {}
        self.first_text = None
        self.total = None

    @contextmanager
    def measure(self, phase):
        start = perf_counter()
        try:
            yield
        finally:
            self.phases[phase] = perf_counter() - start

    def mark_first_text(self):
        if self.first_text is None:
            self.first_text = perf_counter() - self.started

    def finish(self):
        self.total = perf_counter() - self.started

    def summary(self):
        def seconds(duration):
            return "생략" if duration is None else f"{duration:.3f}초"

        parts = [f"{name} {seconds(self.phases.get(name))}"
                 for name in ("초기 로드", "RAG 검색", "대화 모델 재로드")]
        return ("[단계] " + " | ".join(parts) + "\n"
                f"[응답] 첫 글자까지 {seconds(self.first_text)} | 전체 {seconds(self.total)}")
