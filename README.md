# Local_AI

LM Studio에서 실행하는 언어 모델과 터미널로 대화하는 Python 코딩 도우미입니다. 한국어로 프로그래밍 질문을 하고, 이전 답변에 대해 다시 물어보거나 길이 제한으로 끊긴 답변을 이어 받을 수 있습니다.

```text
사용자: Python에서 모듈과 패키지의 차이를 예제로 설명해 줘.
[컨텍스트 8,192] 이전 대화 3/7쌍 포함 | 입력 5,323/6,016토큰 | 답변 최대 2,741토큰
```

위 예시에서 프로그램은 저장된 대화 7쌍 중 최근 3쌍을 모델에 전달합니다. 나머지 4쌍은 디스크에 남습니다. 입력에 쓰지 않은 공간은 답변 생성에 활용합니다.

## 빠른 시작

Windows와 Python 3.11을 기준으로 설명합니다. Python 패키지와 별도로 [LM Studio](https://lmstudio.ai/)와 로컬에서 실행할 대화 모델이 필요합니다. 이 저장소에는 모델 파일이 포함되지 않습니다.

### 1. 로컬 서버 준비

1. LM Studio에서 사용할 모델을 내려받습니다. 기본 설정은 `qwen3-4b-instruct-2507`입니다.
2. **Model Server** 또는 **Developer** 화면에서 로컬 서버를 시작합니다. 기본 연결 주소는 `127.0.0.1:1234`입니다.
3. 브라우저에서 [모델 목록](http://127.0.0.1:1234/api/v1/models)을 열어 대화 모델의 `key`와 설정값을 비교합니다. 서버 포트를 바꿨다면 주소도 함께 바꿉니다.

모델이 메모리에 올라와 있지 않으면 첫 질문에서 로딩을 시도합니다. 다른 모델이나 포트를 쓴다면 아래 개인 설정을 먼저 적용하세요. 현재 클라이언트는 로컬 서버 인증 토큰을 보내지 않습니다.

### 2. Python 환경 준비

저장소를 복제하거나 ZIP을 풀고, `main.py`가 있는 폴더에서 실행합니다. 아래 명령은 Windows CMD와 PowerShell 모두에서 가상환경의 Python을 직접 호출합니다.

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

### 3. 실행

```powershell
.\.venv\Scripts\python.exe main.py
```

`사용자:`가 표시되면 한 줄로 질문을 입력합니다. 답변은 생성되는 대로 표시됩니다.

| 입력 | 동작 |
| --- | --- |
| 일반 질문 | 현재 방의 최근 대화와 함께 모델에 보냅니다. |
| `new0 파이썬 공부` | 새 방을 만들고 바로 엽니다. 이름을 생략하면 ‘새 대화’가 됩니다. |
| `list0` | 대화방 번호와 이름, 대화 수를 표시합니다. 현재 방에는 별표가 붙습니다. |
| `semantic0 수정 기록 남기기` | 현재 방에서 의미가 가까운 문답을 최대 3쌍 표시합니다. 아래의 검색 모델이 필요합니다. |
| `open0 1` | 1번 방을 엽니다. 재실행하면 마지막으로 열었던 방으로 돌아옵니다. |
| `rename0 자료구조` | 현재 방의 이름을 바꿉니다. |
| `history0 5` | 현재 방의 최근 5쌍을 표시합니다. 개수 생략 시 3쌍, 최대 50쌍입니다. |
| `search0 Python` | 현재 방에서 질문 또는 답변에 검색어가 포함된 최근 문답을 최대 3쌍 표시합니다. 검색 결과는 모델에 보내지 않습니다. |
| `help0` | 명령어를 확인합니다. |
| `more0` | 마지막 답변이 길이 제한으로 중단됐을 때 이어서 생성하고 기존 답변 뒤에 붙입니다. |
| `exit0` | 프로그램을 종료합니다. |

처음 실행하면 기존 대화는 1번 ‘기본 대화’에 유지됩니다. 이전 버전의 DB는 구조를 변경하기 전에 자동으로 백업합니다.
[대화방과 백업 안내](docs/sqlite.md)를 참고하세요.

## 의미 검색 (선택)

LM Studio에서 [EmbeddingGemma 300M](https://lmstudio.ai/models/google/embedding-gemma-300m)을 다운로드하고 로컬 서버를 켭니다. 자동 로드가 꺼져 있다면 모델을 직접 로드하세요. 대화용 `model_name`은 변경하지 않습니다.

`semantic0` 뒤에 1~400자의 검색어를 입력합니다. 검색어와 현재 방의 문답을 로컬 임베딩 모델에 보내고, 코사인 유사도가 높은 순으로 문답 일부를 표시합니다. 점수는 정답 확률이 아닙니다. 관련성이 낮아도 상대적으로 가장 가까운 결과가 표시됩니다. 대화 기록에 검색어를 저장하거나 검색 결과를 답변 생성에 자동으로 사용하지 않습니다.

긴 문답은 400자씩 50자를 겹쳐서 나눕니다. 첫 검색에는 시간이 걸릴 수 있습니다. 다음 검색부터는 저장해 둔 문답 벡터를 재사용합니다. 검색어 벡터는 매번 계산합니다. 임베딩 모델 없이 검색하려면 `search0`을 사용하세요.

### 검색 캐시

- 문답 벡터는 첫 의미 검색 때부터 `conversation_history/chat_history_embeddings.sqlite3`에 저장합니다. 원본 대화 기록과 마찬가지로 이 파일도 비공개로 관리하세요.
- 재사용 수와 새로 계산한 수는 문답 조각 기준입니다. 검색 시간에는 검색어 처리와 모델 로드 시간도 포함됩니다.
- 대화방, 문답 번호, 조각 번호, 모델 정보, 내용과 벡터 차원을 확인합니다. 같은 모델 키와 용량, 양자화 정보로 모델 파일을 교체한 경우 변경을 감지하지 못할 수 있습니다.
- 캐시 초기화가 필요하면 모든 Local_AI를 종료한 뒤 `chat_history_embeddings.sqlite3`만 삭제하세요. 다음 검색에서 다시 만듭니다. `chat_history.sqlite3`은 원본이므로 보존하세요.

## 개인 설정

공통 기본값은 [configuration/default_settings.json](configuration/default_settings.json)에 있습니다. 바꾸고 싶은 항목만 `configuration/user_settings.json`에 작성하고 프로그램을 다시 실행하세요. 이 파일이 없거나 내용이 `{}`이면 기본값을 사용합니다.

```json
{
    "temperature": 0.5,
    "timeout_seconds": 180
}
```

| 설정 | 기본값 | 설명 |
| --- | --- | --- |
| `model_name` | `qwen3-4b-instruct-2507` | 로컬 모델 키 또는 실행 중인 인스턴스 ID |
| `server_port` | `1234` | LM Studio 서버 포트 |
| `temperature` | `0.7` | 답변의 무작위성. 프로그램에서 허용하는 범위는 0~2입니다. |
| `timeout_seconds` | `120` | 스트리밍 HTTP 요청의 통신 대기 제한(초) |

[시스템 프롬프트](prompts/coding_assistant.txt)에서 답변 언어와 코딩 도우미의 역할을 지정합니다. 이 파일은 저장소에서 공유되므로 개인 정보와 비밀 키를 넣지 마세요.

## 대화가 길어지면

- **저장** — `python main.py`로 실행하면 `conversation_history/chat_history.sqlite3`에 대화를 저장합니다. 기존 JSON 기록은 첫 실행 시 한 번 가져옵니다. [이전과 백업 안내](docs/migration.md)
- **입력 선택** — 매 질문마다 모델의 컨텍스트 길이를 확인합니다. 시스템 프롬프트와 현재 질문을 유지한 채, 모델의 대화 템플릿과 토크나이저를 이용해 포함할 수 있는 최근 대화 쌍을 계산합니다. 지수 탐색으로 범위를 좁힌 뒤 이진 탐색으로 경계를 찾습니다.
- **답변 한도** — 입력을 고를 때 컨텍스트의 25%(최대 2,048토큰)를 답변용으로 확보하고 128토큰을 더 비워 둡니다. 실제 답변 상한은 전체 길이에서 입력량과 128을 뺀 값이며 최대 4,096토큰입니다.
- **이어쓰기** — 서버가 길이 제한과 정상 스트림 종료를 알리면 부분 답변에 중단 상태를 표시합니다. 마지막 답변에 이 표시가 남아 있으면 재실행 후에도 `more0`을 사용할 수 있습니다. 연결이 끊겨 스트림이 끝나지 않으면 그 요청의 미완성 출력은 저장하지 않습니다.

## 테스트

```powershell
.\.venv\Scripts\python.exe -m unittest -v test_context test_database test_migration test_rooms test_search
```

자동 테스트는 임시 폴더와 모의 서버 응답을 사용합니다. LM Studio를 켜지 않아도 토큰 한도, 대화 선택, 재연결, 이어쓰기, 손상된 기록 보호 등을 검사할 수 있습니다. 실제 서버 연결은 프로그램을 실행해 간단한 질문을 보내 확인하세요.

## 코드 안내

| 파일 | 역할 |
| --- | --- |
| [main.py](main.py) | 터미널 입력, 명령어, 대화 흐름과 오류 처리 |
| [source/context_manager.py](source/context_manager.py) | 토큰 계산, 대화 선택, 답변 한도 계산 |
| [source/ai_client.py](source/ai_client.py) | 답변 요청 및 스트리밍 처리 |
| [source/conversation_database.py](source/conversation_database.py) | SQLite 대화 저장과 복원, 이어쓰기 |
| [source/history_manager.py](source/history_manager.py) | 이전 버전의 JSON 기록 읽기와 검증 |
| [source/migrate_history.py](source/migrate_history.py) | JSON 기록 이전과 백업 |
| [source/model_manager.py](source/model_manager.py) | 시작 시 모델 로딩 상태 조회 |
| [source/settings_manager.py](source/settings_manager.py) | 환경 설정과 시스템 프롬프트 로딩 |
| [source/project_paths.py](source/project_paths.py) | 프로젝트 루트와 파일 경로 관리 |
| [test_context.py](test_context.py) | 자동 회귀 테스트 |

## 사용 시 유의사항

- 대화 DB와 백업에는 **평문**이 저장됩니다. 비밀번호, API 키, 민감한 소스 코드는 입력하지 마세요. 같은 기록을 여러 창에서 동시에 편집하지 마세요.
- 모델에 전달되는 대화량은 제한되지만 기록 파일은 계속 커집니다. 이전 대화가 입력에서 빠지면 모델이 그 내용을 기억하지 못할 수 있습니다.
- 이어쓰기는 모델에 후속 생성을 요청하는 방식이라 문장이 반복될 수 있습니다. 직전 질문과 답변을 함께 보낼 공간이 부족하면 이어쓰기를 중단합니다.
- 모델이 생성한 설명과 코드는 실행 전에 검토하세요. 이 프로그램은 답변에 포함된 코드를 자동으로 실행하지 않습니다.

## 개발 계획

**v1.0** 터미널 채팅과 대화 관리 → **v1.2** SQLite 대화 저장 → **v1.3** 다중 대화방 → **v2.0** RAG 기반 과거 대화 검색 → **v3.0** 데스크탑 GUI와 실행 파일 배포
