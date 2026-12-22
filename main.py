## ======== ##
## Local AI ##
## ======== ##
import json
import urllib.request

from pathlib import Path
from urllib.error import HTTPError, URLError
from http.client import HTTPException

import lmstudio as lms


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


## 현재 로딩된 AI 모델의 컨텍스트 길이 조회
def get_context_length(settings):
    port = settings["server_port"]
    url = f"http://127.0.0.1:{port}/api/v1/models"

    # LM Studio 서버에 모델 정보 요청
    with urllib.request.urlopen(url, timeout=5) as response:
        data = json.load(response)

    # 서버에 등록된 모델 탐색
    for model in data["models"]:
        if model["type"] != "llm":
            continue

        for instance in model["loaded_instances"]:
            if instance["id"] == settings["model_name"]:
                length = instance["config"]["context_length"]

                if type(length) is not int or length <= 0:
                    raise ValueError("컨텍스트 길이가 올바르지 않습니다.")

                return length

    return None


## 시스템 프롬프트 불러오기
def load_system_prompt():
    try:
        prompt = PROMPT_PATH.read_text(encoding="utf-8").strip()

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
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = HISTORY_PATH.with_suffix(".tmp")

    text = json.dumps(history, ensure_ascii=False, indent=2)
    temporary_path.write_text(text, encoding="utf-8")
    temporary_path.replace(HISTORY_PATH)


## 모델의 대화 형식을 적용한 뒤 토큰 수 계산
def count_prompt_tokens(model, messages):
    chat = lms.Chat.from_history({"messages": messages})
    formatted = model.apply_prompt_template(chat)
    return len(model.tokenize(formatted))


## 최근 대화를 질문과 답변 한 쌍씩 선택
def select_recent_messages(system_message, history, user_message, input_limit, count_tokens):
    """전체 기록은 그대로 두고 이번 요청에 보낼 메시지와 입력 토큰 수를 반환합니다."""
    total_pairs = len(history) // 2

    def make_request(pair_count):
        # history[-0:]은 전체 리스트이므로 시작 위치를 직접 계산합니다.
        start = len(history) - 2 * pair_count
        return [system_message, *history[start:], user_message]

    # 시스템 프롬프트와 현재 질문은 항상 포함합니다.
    selected = make_request(0)
    used = count_tokens(selected)
    if used > input_limit:
        raise ValueError(
            f"시스템 프롬프트와 질문이 {used:,}토큰으로 입력 한도 "
            f"{input_limit:,}토큰을 넘습니다. 질문이나 프롬프트를 줄여 주세요."
        )

    # 1, 2, 4, 8쌍 순서로 늘리며 입력 한도를 처음 넘는 구간을 찾습니다.
    fits = 0
    trial = 1
    while fits < total_pairs:
        trial = min(trial, total_pairs)
        candidate = make_request(trial)
        tokens = count_tokens(candidate)
        if tokens > input_limit:
            break
        selected, used = candidate, tokens
        fits = trial
        trial *= 2

    # 예를 들어 4쌍은 들어가고 8쌍은 넘치면 5~7쌍 사이를 이진 탐색합니다.
    too_many = min(trial, total_pairs + 1)
    while fits + 1 < too_many:
        middle = (fits + too_many) // 2
        candidate = make_request(middle)
        tokens = count_tokens(candidate)
        if tokens <= input_limit:
            selected, used = candidate, tokens
            fits = middle
        else:
            too_many = middle

    return selected, used


## 매 질문마다 현재 모델과 컨텍스트 길이를 다시 확인
def prepare_request(settings, system_message, history, user_message):
    host = f"127.0.0.1:{settings['server_port']}"
    model_name = settings["model_name"]

    with lms.Client(host) as client:
        # 같은 ID로 로딩된 모델을 우선 사용하고 없으면 지정된 모델만 로드합니다.
        for model in client.llm.list_loaded():
            if model.identifier == model_name:
                break
        else:
            model = client.llm.model(model_name)

        context_length = model.get_context_length()
        if type(context_length) is not int or context_length <= 0:
            raise ValueError("모델의 컨텍스트 길이를 확인하지 못했습니다.")

        # v0.8의 기본 정책. 답변에 전체의 1/4(최대 2,048), 추가 여유 128토큰.
        response_limit = min(2048, context_length // 4)
        input_limit = context_length - response_limit - 128
        if input_limit <= 0 or response_limit <= 0:
            raise ValueError("컨텍스트가 너무 작습니다. 모델 로딩 설정을 확인해 주세요.")

        def count_tokens(messages):
            return count_prompt_tokens(model, messages)

        messages, used = select_recent_messages(
            system_message, history, user_message, input_limit, count_tokens
        )
        # 모델 키와 실행 중인 인스턴스의 ID가 다를 수 있습니다.
        instance_id = model.identifier

    print(
        f"[컨텍스트 {context_length:,}] 이전 대화 "
        f"{(len(messages) - 2) // 2}/{len(history) // 2}쌍 포함 | "
        f"입력 {used:,}/{input_limit:,}토큰 | 답변 최대 {response_limit:,}토큰"
    )
    return messages, instance_id, response_limit


## AI 응답 요청 함수
def ask_ai(messages, settings, instance_id, response_limit):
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

    with urllib.request.urlopen(
        request,
        timeout=settings["timeout_seconds"]
    ) as response:
        for raw_line in response:
            line = raw_line.decode("utf-8").strip()
            if not line.startswith("data:"):
                continue
            data = line.removeprefix("data:").strip()

            # 정상적으로 끝난 답변만 반환합니다.
            if data == "[DONE]":
                answer = "".join(answer_parts)
                if not answer.strip():
                    raise RuntimeError("빈 답변을 받았습니다.")
                return answer

            chunk = json.loads(data)
            if "error" in chunk:
                raise RuntimeError(chunk["error"])
            if not chunk.get("choices"):
                continue

            choice = chunk["choices"][0]
            if choice.get("finish_reason") == "length":
                raise RuntimeError("토큰 제한으로 답변이 중단됐습니다.")

            content = choice["delta"].get("content")
            if content:
                print(content, end="", flush=True)
                answer_parts.append(content)

    raise RuntimeError("답변을 받던 중 연결이 끊겼습니다.")


## 메인 프로그램
def main():
    try:
        settings = load_settings()
    except (OSError, ValueError) as error:
        print(f"[설정 오류] {error}")
        return

    # 시작할 때 표시하는 값입니다. 실제 요청 전에는 다시 확인합니다.
    try:
        context_length = get_context_length(settings)
        if context_length is None:
            print(f"Model: {settings['model_name']}")
            print("[모델 정보] 첫 질문 입력 시 모델 로딩을 시도합니다.")
        else:
            print(f"Model: {settings['model_name']}")
            print(f"Context Length: {context_length:,} tokens")
    except HTTPError as error:
        print(f"[서버 오류] HTTP {error.code}")
    except (URLError, OSError, HTTPException) as error:
        print(f"[연결 오류] {error}")
    except (ValueError, KeyError, TypeError) as error:
        print(f"[모델 정보 오류] {error}")

    try:
        history = load_history()
    except (OSError, ValueError) as error:
        print(f"[불러오기 오류] {error}")
        print("기존 기록을 보호하기 위해 종료합니다.")
        return

    system_message = {"role": "system", "content": load_system_prompt()}
    print(f"이전 대화 {len(history) // 2}쌍을 불러왔습니다.")

    while True:
        user_input = input("사용자: ").strip()
        if user_input == "exit0":
            break

        if not user_input:
            continue

        user_message = {"role": "user", "content": user_input}

        # 요청 준비에 실패한 경우 전체 대화를 보내지 않고 다음 입력을 기다립니다.
        try:
            messages, instance_id, response_limit = prepare_request(
                settings, system_message, history, user_message
            )
        except (lms.LMStudioError, OSError, ImportError) as error:
            print(f"[모델 연결 오류] {error}")
            print("LM Studio 서버, 포트와 모델 ID를 확인해 주세요.")
            continue
        except (ValueError, KeyError, TypeError, RuntimeError) as error:
            print(f"[요청 준비 오류] {error}")
            continue

        print("\nAI: ", end="", flush=True)

        try:
            answer = ask_ai(messages, settings, instance_id, response_limit)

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
            # 성공한 대화 한 쌍을 전체 기록에 추가합니다.
            history.append(user_message)
            history.append({"role": "assistant", "content": answer})
            print("\n")
            try:
                save_history(history)
            except (OSError, ValueError) as error:
                print(f"[저장 오류] {error}")
                print("현재 대화는 메모리에만 남아 있습니다.")
            continue
        print("이번 대화는 저장하지 않았습니다. 다시 입력해 주세요.\n")


## 프로그램 실행
if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\n프로그램을 종료합니다.")

