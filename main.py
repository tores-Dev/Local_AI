## ======== ##
## Local AI ##
## ======== ##
import json
import urllib.request
from pathlib import Path


## 서버 및 모델 설정
SERVER_URL = "http://127.0.0.1:1234/v1/chat/completions"
MODEL_NAME = "qwen3-4b-instruct-2507"

## 파일 경로 설정
BASE_DIRECTORY = Path(__file__).resolve().parent
PROMPT_PATH = BASE_DIRECTORY / "prompts" / "coding_assistant.txt"

## 시스템 프롬프트 불러오기
def load_system_prompt():
    with open(PROMPT_PATH, "r", encoding="utf-8") as file:
        return file.read().strip()

## AI 응답 요청 함수
def ask_ai(messages):

    # 요청 데이터 구성
    request_data = {
        "model": MODEL_NAME,
        "messages": messages,
        "temperature": 0.7,
        "stream": True
    }

    # JSON 데이터 변환
    json_data = json.dumps(request_data).encode("utf-8")

    # HTTP 요청 생성
    request = urllib.request.Request(
        SERVER_URL,
        data=json_data,
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    # 답변 조각을 저장할 리스트
    answer_parts = []

    # 서버 통신
    with urllib.request.urlopen(request, timeout=120) as response:

        # 서버에서 전송되는 데이터를 한 줄씩 읽기
        for raw_line in response:

            # 바이트 데이터를 문자열로 변환
            line = raw_line.decode("utf-8").strip()

            # 유효한 데이터인지 확인
            if not line.startswith("data:"):
                continue

            # data: 접두어 제거
            data = line.removeprefix("data:").strip()

            # 답변 생성 완료
            if data == "[DONE]":
                return "".join(answer_parts)

            # JSON 문자열을 딕셔너리로 변환
            chunk = json.loads(data)

            # 서버 오류 확인
            if "error" in chunk:
                raise RuntimeError(chunk["error"])

            # 비어 있는 응답 건너뛰기
            if not chunk.get("choices"):
                continue

            # 생성된 답변 조각 추출
            content = chunk["choices"][0]["delta"].get("content")

            # 답변 실시간 출력 및 저장
            if content:
                print(content, end="", flush=True)
                answer_parts.append(content)

    raise RuntimeError("답변을 받던 중 연결이 끊겼습니다.")


## 시스템 프롬프트 로딩
system_prompt = load_system_prompt()

## 대화 기록 저장 리스트
messages = [
    {
        "role": "system",
        "content": system_prompt
    }
]


## 메인 프로그램
while True:

    # 사용자 질문 입력
    user_input = input("사용자: ").strip()

    # 프로그램 종료
    if user_input == "exit0":
        break

    # 빈 입력 방지
    if not user_input:
        continue

    # 사용자 질문 저장
    messages.append({
        "role": "user",
        "content": user_input
    })

    # AI 출력 시작
    print("\nAI: ", end="", flush=True)

    # AI 답변 요청
    answer = ask_ai(messages)

    # AI 답변 저장
    messages.append({
        "role": "assistant",
        "content": answer
    })

    # 출력 후 줄바꿈
    print("\n")
