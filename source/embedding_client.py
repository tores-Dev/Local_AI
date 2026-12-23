"""검색 전용 모델에 텍스트를 보내 정규화한 벡터를 받습니다."""
import json
import math
from http.client import HTTPConnection, HTTPException


def request_json(port, timeout, path, payload=None):
    # 로컬 서버로만 요청하며 다른 주소로의 리다이렉트는 따르지 않습니다.
    connection = HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        if payload is None:
            connection.request("GET", path)
        else:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            connection.request("POST", path, body, {"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"HTTP {response.status} · LM Studio 서버와 모델 로드 상태를 확인하세요.")
        return json.load(response)
    except (OSError, HTTPException) as error:
        raise ValueError(f"LM Studio 연결 실패 (포트 {port}) · {error}") from error
    except (UnicodeError, json.JSONDecodeError) as error:
        raise ValueError("LM Studio 응답을 읽을 수 없습니다.") from error
    finally:
        connection.close()


def select_embedding_model(port, timeout):
    """로드된 인스턴스를 우선하고, 없으면 자동 로드용 모델 키를 씁니다."""
    data = request_json(port, timeout, "/api/v1/models")
    if not isinstance(data, dict) or not isinstance(data.get("models"), list):
        raise ValueError("LM Studio 모델 목록 형식을 확인하세요.")
    available = None
    for model in data["models"]:
        if not isinstance(model, dict) or model.get("type") != "embedding":
            continue
        name = f"{model.get('key', '')} {model.get('display_name', '')}"
        normalized = "".join(c for c in name.lower() if c.isalnum())
        if "embeddinggemma" not in normalized or "300m" not in normalized:
            continue
        # 로드할 때 바뀔 수 있는 인스턴스 ID와 캐시에 쓸 모델 정보를 구분합니다.
        key = model.get("key")
        identity = json.dumps([key, model.get("quantization"), model.get("size_bytes")],
                              sort_keys=True)
        instances = model.get("loaded_instances")
        if isinstance(instances, list):
            for instance in instances:
                if isinstance(instance, dict) and isinstance(instance.get("id"), str) and instance["id"]:
                    model_key = identity if key else instance["id"]
                    return instance["id"], model_key
        if isinstance(key, str) and key:
            available = key, identity
    if available is None:
        raise ValueError("LM Studio에서 EmbeddingGemma 300M을 다운로드하고 로드해 주세요.")
    return available


def find_embedding_model(port, timeout):
    return select_embedding_model(port, timeout)[0]


def embed(port, timeout, model, text):
    data = request_json(port, timeout, "/v1/embeddings", {"model": model, "input": text})
    try:
        vector = data["data"][0]["embedding"]
        if not isinstance(vector, list) or not all(type(x) in (float, int) for x in vector):
            raise ValueError("임베딩은 숫자 목록이어야 합니다.")
        length = math.hypot(*vector)
    except (KeyError, TypeError, IndexError, OverflowError) as error:
        raise ValueError("임베딩 응답 형식이 올바르지 않습니다.") from error
    if not math.isfinite(length) or length == 0:
        raise ValueError("임베딩 벡터의 길이가 올바르지 않습니다.")
    return tuple(x / length for x in vector)
