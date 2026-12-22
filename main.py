## ======== ##
## Local AI ##
## ======== ##
import json
import urllib.request


## 서버 및 모델 설정
SERVER_URL = "http://127.0.0.1:1234/v1/chat/completions"
MODEL_NAME = "qwen3-4b-instruct-2507"


## AI 응답 요청 함수
def ask_ai(messages):

    # 요청 데이터 구성
    request_data = {
        "model": MODEL_NAME,
        "messages": messages,
        "temperature": 0.7,
        "stream": False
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

    # 서버 통신
    with urllib.request.urlopen(request, timeout=120) as response:
        response_data = json.load(response)

    # AI 답변 반환
    return response_data["choices"][0]["message"]["content"]


## 대화 기록 저장 리스트
messages = []


## 메인 프로그램
while True:

    # 사용자 질문 입력
    user_input = input("사용자: ").strip()

    # 프로그램 종료
    if user_input == "/exit":
        break

    # 빈 입력 방지
    if not user_input:
        continue

    # 사용자 질문 저장
    messages.append({
        "role": "user",
        "content": user_input
    })

    # AI 답변 요청
    answer = ask_ai(messages)

    # AI 답변 저장
    messages.append({
        "role": "assistant",
        "content": answer
    })

    # 답변 출력
    print("\nAI:", answer, "\n")
