import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from . import project_paths


## 설정 파일 불러오기
def _read_settings():
    """기본 설정에 사용자 설정을 덮어쓴 뒤 항목별 범위를 확인합니다."""
    folder = project_paths.BASE_DIRECTORY / "configuration"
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

    return validate_settings(settings), user_settings, user_path


def load_settings():
    return _read_settings()[0]


def save_preferences(changes):
    """기본값 파일을 유지하고 변경된 개인 설정만 원자적으로 교체합니다."""
    settings, personal, path = _read_settings()
    if changes.keys() - settings.keys():
        raise ValueError("알 수 없는 설정입니다.")
    updated = validate_settings(settings | changes)
    personal.update({k: v for k, v in changes.items() if v != settings[k]})
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temp = Path(temporary.name)
    try:
        temp.write_text(json.dumps(personal, ensure_ascii=False, indent=4), encoding="utf-8")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
    return updated


def validate_settings(settings):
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

    if type(settings.get("rag_enabled")) is not bool:
        raise ValueError("rag_enabled는 true 또는 false여야 합니다.")

    minimum_score = settings.get("semantic_min_score")
    if type(minimum_score) not in (int, float) or not -1 <= minimum_score <= 1:
        raise ValueError("semantic_min_score는 -1~1 사이의 숫자여야 합니다.")

    return settings


## 시스템 프롬프트 불러오기
def load_system_prompt():
    """시스템 프롬프트가 비었거나 읽을 수 없으면 기본 지침을 반환합니다."""
    try:
        prompt = project_paths.PROMPT_PATH.read_text(encoding="utf-8").strip()

        if prompt:
            return prompt

        print("[안내] 프롬프트 파일이 비어 있습니다.")

    except (OSError, UnicodeError) as error:
        print(f"[안내] 프롬프트를 읽지 못했습니다. {error}")

    print("기본 프롬프트로 시작합니다.")

    return "프로그래밍과 컴퓨터공학 질문에만 한국어 존댓말로 답하세요."