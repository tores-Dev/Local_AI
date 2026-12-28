import json
import urllib.request


## AI 응답 요청 함수
def ask_ai(messages, settings, instance_id, response_limit, *, timing=None, on_text=None):
    """답변을 실시간으로 표시하고 본문과 길이 제한 여부를 함께 반환합니다."""
    port = settings["server_port"]
    server_url = f"http://127.0.0.1:{port}/v1/chat/completions"
    request_data = {
        "model": instance_id,
        "max_tokens": response_limit,
        "messages": messages,
        "temperature": settings["temperature"],
        "stream": True
    }

    json_data = json.dumps(request_data).encode("utf-8")
    request = urllib.request.Request(
        server_url,
        data=json_data,
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    answer_parts = []
    truncated = False

    with urllib.request.urlopen(
        request,
        timeout=settings["timeout_seconds"]
    ) as response:
        for raw_line in response:
            line = raw_line.decode("utf-8").strip()
            if not line.startswith("data:"):
                continue
            data = line.removeprefix("data:").strip()

            # 종료 신호를 받은 경우에만 답변을 반환합니다.
            if data == "[DONE]":
                answer = "".join(answer_parts)
                if not answer.strip():
                    raise RuntimeError("빈 답변을 받았습니다.")
                if timing is not None:
                    timing.finish()
                return answer, truncated

            chunk = json.loads(data)
            if "error" in chunk:
                raise RuntimeError(chunk["error"])
            if not chunk.get("choices"):
                continue

            choice = chunk["choices"][0]
            # 토큰 제한으로 답변이 중단된 경우
            if choice.get("finish_reason") == "length":
                truncated = True

            content = (choice.get("delta") or {}).get("content")
            if content:
                if on_text is None:
                    print(content, end="", flush=True)
                else:
                    on_text(content)
                if timing is not None and timing.first_text is None and content.strip():
                    timing.mark_first_text()
                answer_parts.append(content)

    raise RuntimeError("답변을 받던 중 연결이 끊겼습니다.")
