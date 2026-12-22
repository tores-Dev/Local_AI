## ======== ##
## Local AI ##
## ======== ##
import json
import urllib.request

from pathlib import Path
from urllib.error import HTTPError, URLError
from http.client import HTTPException


## 파일 경로 설정
BASE_DIRECTORY = Path(__file__).resolve().parent
PROMPT_PATH = BASE_DIRECTORY / "prompts" / "coding_assistant.txt"
HISTORY_PATH = BASE_DIRECTORY / "conversation_history" / "chat_history.json"

## 설정 파일 불러오기
def load_settings():
    folder = BASE_DIRECTORY / "configuration"
    default_path = folder / "default_settings.json"
    user_path = folder / "user_settings.json"

    # 기본 설정 불러오기
    settings = json.loads(
        default_path.read_text(encoding="utf-8-sig")
    )

    if not isinstance(settings, dict):
        raise ValueError("기본 설정은 JSON 객체여야 합니다.")

    # 개인 설정 불러오기
    try:
        user_settings = json.loads(
            user_path.read_text(encoding="utf-8-sig")
        )
    except FileNotFoundError:
        user_settings = {}

    if not isinstance(user_settings, dict):
        raise ValueError("사용자 설정은 JSON 객체여야 합니다.")

    # 잘못된 설정 이름 검사
    unknown_keys = user_settings.keys() - settings.keys()

    if unknown_keys:
        raise ValueError(
            f"알 수 없는 설정: {', '.join(sorted(unknown_keys))}"
        )

    # 기본 설정에 개인 설정 적용
    settings.update(user_settings)

    # 설정값 유효성 검사
    port = settings.get("server_port")
    model = settings.get("model_name")
    temperature = settings.get("temperature")
    timeout = settings.get("timeout_seconds")

    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("server_port는 1~65535 사이의 정수여야 합니다.")

    if not isinstance(model, str) or not model.strip():
        raise ValueError("model_name에 모델 ID를 입력하세요.")

    if type(temperature) not in (int, float) or not 0 <= temperature <= 2:
        raise ValueError("temperature는 0~2 사이의 숫자여야 합니다.")

    if type(timeout) is not int or not 1 <= timeout <= 3600:
        raise ValueError("timeout_seconds는 1~3600 사이의 정수여야 합니다.")

    return settings


## 시스템 프롬프트 불러오기
def load_system_prompt():

    try:
        prompt = PROMPT_PATH.read_text(
            encoding="utf-8"
        ).strip()

        if prompt:
            return prompt

        print("[안내] 프롬프트 파일이 비어 있습니다.")

    except (OSError, UnicodeError) as error:
        print(f"[안내] 프롬프트를 읽지 못했습니다. {error}")

    print("기본 프롬프트로 시작합니다.")

    return "프로그래밍과 컴퓨터공학 질문에만 한국어 존댓말로 답하세요."

## 대화 기록 불러오기
def load_history():

    try:
        text = HISTORY_PATH.read_text(encoding="utf-8")

    except FileNotFoundError:
        return []

    # JSON 문자열을 Python 리스트로 변환
    history = json.loads(text)

    # 대화 기록 구조 확인
    if not isinstance(history, list) or len(history) % 2 != 0:
        raise ValueError("질문과 답변의 개수가 맞지 않습니다.")

    # 메시지 유효성 검사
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

    # 저장 폴더 생성
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)

    # 임시 파일 경로 생성
    temporary_path = HISTORY_PATH.with_suffix(".tmp")

    # JSON 문자열로 변환
    text = json.dumps(
        history,
        ensure_ascii=False,
        indent=2
    )

    # 임시 파일에 저장
    temporary_path.write_text(text, encoding="utf-8")

    # 기존 파일 교체
    temporary_path.replace(HISTORY_PATH)

## AI 응답 요청 함수
def ask_ai(messages, settings):
    port = settings["server_port"]
    server_url = f"http://127.0.0.1:{port}/v1/chat/completions"

    request_data = {
        "model": settings["model_name"],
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

    with urllib.request.urlopen(
        request,
        timeout=settings["timeout_seconds"]
    ) as response:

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
                answer = "".join(answer_parts)

                if not answer.strip():
                    raise RuntimeError("빈 답변을 받았습니다.")

                return answer

            # JSON 문자열을 딕셔너리로 변환
            chunk = json.loads(data)

            # 서버 오류 확인
            if "error" in chunk:
                raise RuntimeError(chunk["error"])

            # 비어 있는 응답 건너뛰기
            if not chunk.get("choices"):
                continue

            # 생성된 답변 조각 추출
            choice = chunk["choices"][0]

            if choice.get("finish_reason") == "length":
                raise RuntimeError("토큰 제한으로 답변이 중단됐습니다.")

            content = choice["delta"].get("content")

            # 답변 실시간 출력 및 저장
            if content:
                print(content, end="", flush=True)
                answer_parts.append(content)

    raise RuntimeError("답변을 받던 중 연결이 끊겼습니다.")


## 메인 프로그램
def main():
    # 환경 설정 불러오기
    try:
        settings = load_settings()
    except (OSError, ValueError) as error:
        print(f"[설정 오류] {error}")
        return

    # 기존 대화 기록 불러오기
    try:
        history = load_history()

    except (OSError, ValueError) as error:
        print(f"[불러오기 오류] {error}")
        print("기존 기록을 보호하기 위해 종료합니다.")
        return

    # 시스템 프롬프트 초기화
    messages = [
        {
            "role": "system",
            "content": load_system_prompt()
        }
    ]

    # 기존 대화 기록 추가
    messages.extend(history)

    print(f"이전 대화 {len(history) // 2}쌍을 불러왔습니다.")


    while True:

        # 사용자 질문 입력
        user_input = input("사용자: ").strip()

        # 프로그램 종료
        if user_input == "exit0":
            break

        # 빈 입력 방지
        if not user_input:
            continue

        # 사용자 메시지 생성
        user_message = {
            "role": "user",
            "content": user_input
        }

        print("\nAI: ", end="", flush=True)

        try:
            # AI 답변 요청
            answer = ask_ai(messages + [user_message], settings)

        except HTTPError as error:
            print(f"\n[HTTP {error.code}] {error.reason}")
            print("서버 주소와 모델 ID를 확인해 주세요.")

        except URLError as error:

            if isinstance(error.reason, TimeoutError):
                print("\n[시간 초과] 서버 연결이 지연됐습니다.")

            else:
                print(f"\n[연결 오류] {error.reason}")
                print("LM Studio 서버 상태와 포트를 확인해 주세요.")

        except TimeoutError:
            print("\n[시간 초과] 서버 응답이 지연됐습니다.")

        except (OSError, HTTPException) as error:
            print(f"\n[통신 오류] {error}")

        except (ValueError, KeyError, TypeError, AttributeError) as error:
            print(f"\n[응답 형식 오류] {error}")

        except RuntimeError as error:
            print(f"\n[응답 중단] {error}")

        else:
            # 정상적으로 답변을 받았을 때만 대화 기록 추가
            messages.append(user_message)

            messages.append({
                "role": "assistant",
                "content": answer
            })

            print("\n")

            # 대화 기록 파일 저장
            try:
                save_history(messages[1:])

            except (OSError, ValueError) as error:
                print(f"[저장 오류] {error}")
                print("현재 대화는 메모리에만 남아 있습니다.")

            continue

        # 오류가 발생한 경우
        print("이번 대화는 저장하지 않았습니다. 다시 입력해 주세요.\n")


## 프로그램 실행
if __name__ == "__main__":

    try:
        main()

    except (KeyboardInterrupt, EOFError):
        print("\n프로그램을 종료합니다.")
