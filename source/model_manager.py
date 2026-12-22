import json
import urllib.request


## 현재 로딩된 AI 모델의 컨텍스트 길이 조회
def get_context_length(settings):
    """설정한 ID와 일치하는 실행 인스턴스의 컨텍스트 길이를 찾고 없으면 None을 반환합니다."""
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
