from pathlib import Path


## 프로젝트 기본 경로
BASE_DIRECTORY = Path(__file__).resolve().parent.parent
## 시스템 프롬프트 경로
PROMPT_PATH = BASE_DIRECTORY / "prompts" / "coding_assistant.txt"
## 대화 기록 경로
HISTORY_PATH = BASE_DIRECTORY / "conversation_history" / "chat_history.json"