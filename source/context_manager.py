from contextlib import nullcontext

import lmstudio as lms

from .retrieval import add_references, find_references


## 모델의 대화 형식을 적용한 뒤 토큰 수 계산
def count_prompt_tokens(model, messages):
    """대화 템플릿을 적용한 입력의 토큰 수를 반환합니다."""
    chat = lms.Chat.from_history({"messages": messages})
    formatted = model.apply_prompt_template(chat)
    return len(model.tokenize(formatted))


## 최근 대화를 질문과 답변 한 쌍씩 선택
def select_recent_messages(system_message, history, user_message, input_limit, count_tokens):
    """전체 기록은 그대로 두고 이번 요청에 보낼 메시지와 입력 토큰 수를 반환합니다."""
    total_pairs = len(history) // 2

    def make_request(pair_count):
        start = len(history) - 2 * pair_count

        # AI에게 필요한 정보만 추출
        recent = [
            {"role": item["role"], "content": item["content"]}
            for item in history[start:]
        ]

        return [system_message, *recent, user_message]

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


SAFETY_MARGIN = 128


def chat_model(client, identifier, model_key, *, after_search=False, timing=None):
    """현재 인스턴스를 찾고, 내려간 경우에만 모델 키로 한 번 로드합니다."""
    for loaded in client.llm.list_loaded():
        if loaded.identifier == identifier:
            return loaded
    if after_search:
        print(f"[RAG] 대화 모델을 다시 로드합니다. {model_key}", flush=True)
    phase = "대화 모델 재로드" if after_search else "초기 로드"
    with timing.measure(phase) if timing else nullcontext():
        return client.llm.model(model_key)


def prepare_window(model, system_message, window, user_message):
    """현재 로드된 모델의 한도와 토크나이저로 최근 문답을 고릅니다."""
    context_length = model.get_context_length()
    if type(context_length) is not int or context_length <= 0:
        raise ValueError("모델의 컨텍스트 길이를 확인하지 못했습니다.")

    reserved_tokens = min(2048, context_length // 4)
    input_limit = context_length - reserved_tokens - SAFETY_MARGIN
    if input_limit <= 0 or reserved_tokens <= 0:
        raise ValueError("컨텍스트가 너무 작습니다. 모델 로딩 설정을 확인해 주세요.")

    def count_tokens(messages):
        return count_prompt_tokens(model, messages)

    messages, used = select_recent_messages(
        system_message, window, user_message, input_limit, count_tokens
    )
    return messages, used, input_limit, context_length


## 매 질문마다 현재 모델과 컨텍스트 길이를 다시 확인
def prepare_request(settings, system_message, history, user_message, *,
                    database=None, recent_pairs=None, timing=None):
    """현재 모델의 한도에 맞춰 전송할 메시지, 인스턴스 ID, 출력 상한을 정합니다."""
    host = f"127.0.0.1:{settings['server_port']}"
    model_name = settings["model_name"]
    window = history if recent_pairs is None else history[-2 * recent_pairs:]

    with lms.Client(host) as client:
        model = chat_model(client, model_name, model_name, timing=timing)
        messages, used, input_limit, context_length = prepare_window(
            model, system_message, window, user_message
        )

        if database is not None and settings["rag_enabled"]:
            if len(messages) - 2 == len(history):
                if history:
                    print("[RAG] 모든 문답이 이미 포함되어 검색을 생략합니다.")
            elif used >= input_limit:
                print("[RAG] 입력 여유가 없어 검색을 생략합니다.")
            else:
                # 임베딩 모델이 대화 모델을 대체할 수 있어 검색 전에 식별 정보를 보관합니다.
                identifier = model.identifier
                model_key = model.get_info().model_key
                previous_count = len(messages)
                with timing.measure("RAG 검색") if timing else nullcontext():
                    matches = find_references(database, settings, messages)

                # 검색 실패나 빈 결과도 모델 전환을 일으킬 수 있습니다.
                model = chat_model(client, identifier, model_key, after_search=True, timing=timing)
                messages, used, input_limit, context_length = prepare_window(
                    model, system_message, window, user_message
                )

                # 한도가 커져 최근 대화에 다시 들어온 문답은 참조에서 제외합니다.
                if matches and len(messages) > previous_count:
                    added = messages[1:1 + len(messages) - previous_count]
                    for question, answer in zip(added[::2], added[1::2]):
                        text = question["content"] + "\n" + answer["content"]
                        matches = [
                            item for item in matches
                            if not (item[2] == question["content"] and item[3] in text)
                        ]

                if matches:
                    messages, used = add_references(
                        matches, messages, used, input_limit,
                        lambda items: count_prompt_tokens(model, items)
                    )

        response_limit = min(4096, context_length - used - SAFETY_MARGIN)
        instance_id = model.identifier

    print(
        f"[컨텍스트 {context_length:,}] 이전 대화 "
        f"{(len(messages) - 2) // 2}/{len(history) // 2}쌍 포함 | "
        f"입력 {used:,}/{input_limit:,}토큰 | 답변 최대 {response_limit:,}토큰"
    )
    return messages, instance_id, response_limit
