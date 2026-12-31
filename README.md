# Local_AI

**v3.0.0** · Windows 데스크톱과 터미널에서 사용하는 한국어 코딩 도우미입니다.
LM Studio에서 답변을 생성하고 이 컴퓨터의 SQLite에 대화방별 기록을 저장합니다. 긴 대화에서는 최근 문답을 우선 사용하고, 필요할 때 같은 방의 과거 문답을 의미로 검색합니다.

![Local_AI의 대화방 목록, 검색 창과 질문 입력 영역](docs/images/v3.0.0.png)

**처음 시작할 때** 아래 순서로 설치하고 Local_AI.pyw를 실행하세요. 기존 사용자는 같은 프로젝트 폴더에서 v2.0 대화방과 검색 캐시를 이어서 사용할 수 있습니다.

## 버전별 구조도

[v3.0.0 GUI 구조도](docs/architecture/v3.0.0.md) · [v3.0.0 변경 사항과 사용 방법](docs/releases/v3.0.0.md)

[v2.0.0 구조도 크게 보기](docs/architecture/v2.0.0.svg) · [v2.0.0 변경 사항과 사용 방법](docs/releases/v2.0.0.md)

## 빠른 시작

Windows와 Python 3.11을 기준으로 설명합니다. Python 패키지와 별도로 [LM Studio](https://lmstudio.ai/)와 로컬에서 실행할 대화 모델이 필요합니다. 이 저장소에는 모델 파일이 포함되지 않습니다.

### 1. 로컬 서버 준비

1. LM Studio를 설치합니다.
2. LM Studio에서 다음 모델을 다운로드합니다.

| 모델 | 용도 | 필수 여부 |
| --- | --- | --- |
| Qwen3-4B-Instruct-2507 (Q4_K_M) | AI 답변 생성 | 필수 또는 다른 대화 모델로 대체 |
| EmbeddingGemma 300M | 의미 검색 및 자동 검색(RAG) | 선택 |

3. Model Server 또는 Developer 화면에서 로컬 서버를 시작합니다.
4. 기본 연결 주소는 127.0.0.1:1234입니다.
5. 다운로드한 대화 모델의 ID와 설정 파일의 model_name이 일치하는지 확인합니다.

EmbeddingGemma가 없어도 일반 대화와 키워드 검색은 사용할 수 있습니다.
모든 검색 기능을 사용하려면 두 모델을 모두 다운로드하세요.

### 2. Python 환경 준비

저장소를 복제하거나 ZIP을 풀고, `main.py`가 있는 폴더에서 실행합니다. 아래 명령은 Windows CMD와 PowerShell 모두에서 가상환경의 Python을 직접 호출합니다.

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

### 3. 데스크톱 창 실행

LM Studio 서버를 켠 후 프로젝트 폴더에서 **Local_AI.pyw**를 더블 클릭하세요. Windows에서 파일 연결이 되어 있지 않으면 다음 명령으로 실행할 수 있습니다.

~~~powershell
.\.venv\Scripts\python.exe Local_AI.pyw
~~~

Enter로 전송하고 Shift+Enter로 줄을 바꿉니다. 모델을 기다리거나 답변을 받는 중에는 Esc 또는 중지 버튼을 사용하세요. 길이 제한으로 끊긴 답변은 이어쓰기로 연장할 수 있습니다. 창과 터미널은 같은 기록을 사용하므로 하나씩 실행하세요.

**숨기기 / 삭제**에서 목록만 정리하거나 현재 방의 문답과 검색 캐시를 삭제할 수 있습니다. 숨긴 방은 **숨긴 대화방**에서 다시 엽니다. 삭제는 앱에서 되돌릴 수 없으며 이전 JSON과 백업 파일은 별도로 남습니다.

### 터미널로 실행하기 (선택)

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
| `exit0` 또는 `exit` | 한 줄에 단독으로 입력하면 프로그램을 종료합니다. 대소문자를 구분하지 않습니다. |
| Ctrl+C | 질문 준비, 의미 검색 또는 답변 출력 중에는 해당 요청을 취소하고 입력창으로 돌아옵니다. 입력 대기 중에는 프로그램을 종료합니다. |

취소한 질문과 일부만 출력된 답변은 대화에 저장되지 않습니다. `more0`을 취소하면 이어쓰기 전의 기록이 유지됩니다. 이미 계산된 검색 캐시는 남을 수 있습니다. 모델 로드나 통신 대기 중에는 키 입력 처리가 늦을 수 있으며 서버에서 진행 중인 연산이 바로 끝난다는 보장은 없습니다.

처음 실행하면 기존 대화는 1번 ‘기본 대화’에 유지됩니다. 이전 버전의 DB는 구조를 변경하기 전에 자동으로 백업합니다.
[대화방과 백업 안내](docs/sqlite.md)를 참고하세요.

## 의미 검색 (선택)

LM Studio에서 [EmbeddingGemma 300M](https://lmstudio.ai/models/google/embedding-gemma-300m)을 다운로드하고 로컬 서버를 켭니다. 자동 로드가 꺼져 있다면 모델을 직접 로드하세요. 대화용 `model_name`은 변경하지 않습니다.

`semantic0` 뒤에 1~400자의 검색어를 입력합니다. 검색어와 현재 방의 문답을 로컬 임베딩 모델에 보내고, 코사인 유사도가 높은 순으로 문답 일부를 표시합니다. 점수는 정답 확률이 아닙니다. 각 문답에서 가장 높은 조각 점수가 `semantic_min_score` 이상인 문답만 최대 3쌍 표시합니다. 통과한 문답이 없으면 최고점과 안내 문구만 표시합니다. 이 명령은 검색 결과만 표시하고 검색어와 결과를 대화에 저장하지 않습니다.

긴 문답은 400자씩 50자를 겹쳐서 나눕니다. 첫 검색에는 시간이 걸릴 수 있습니다. 다음 검색부터는 저장해 둔 문답 벡터를 재사용합니다. 검색어 벡터는 매번 계산합니다. 임베딩 모델 없이 검색하려면 `search0`을 사용하세요.

기본 기준 0.365는 소규모 한국어 검색 예시에서 정한 초기값입니다. 통과 여부는 반올림 전 점수로 판단합니다. 화면의 최고점과 통과 개수를 참고해 개인 설정에서 조정할 수 있습니다. 예를 들어 관련 없는 결과가 많으면 기준을 높이고 필요한 결과가 누락되면 낮춥니다. 기준을 바꿔도 기존 임베딩을 재사용합니다.

### 검색 캐시

- 문답 벡터는 첫 의미 검색 때부터 `conversation_history/chat_history_embeddings.sqlite3`에 저장합니다. 원본 대화 기록과 마찬가지로 이 파일도 비공개로 관리하세요.
- 재사용 수와 새로 계산한 수는 문답 조각 기준입니다. 검색 시간에는 검색어 처리와 모델 로드 시간도 포함됩니다.
- 대화방, 문답 번호, 조각 번호, 모델 정보, 내용과 벡터 차원을 확인합니다. 같은 모델 키와 용량, 양자화 정보로 모델 파일을 교체한 경우 변경을 감지하지 못할 수 있습니다.
- 캐시 초기화가 필요하면 모든 Local_AI를 종료한 뒤 `chat_history_embeddings.sqlite3`만 삭제하세요. 다음 검색에서 다시 만듭니다. `chat_history.sqlite3`은 원본이므로 보존하세요.

## 일반 질문의 자동 검색 (RAG)

최근 문답이 전부 입력에 들어가면 검색을 건너뜁니다. 빠진 문답이 있으면 현재 방에서 해당 문답만 검색합니다. 긴 질문은 검색에 앞 400자를 쓰며 대화 모델에는 원문을 보냅니다. 검색 기준을 통과한 상위 3개 중 최대 2개를 참고 자료로 넣습니다. 모델의 실제 입력 한도 안에서 최대 512토큰을 추가합니다.

터미널의 [RAG] 줄에서 참고한 문답 번호와 유사도를 확인할 수 있습니다. 검색에 실패하거나 적합한 자료가 없으면 기존 대화로 답변합니다. 참고 자료는 이번 요청의 사용자 메시지에만 붙이고 저장할 때는 원래 질문과 생성한 답변만 기록합니다. 이어쓰기 명령 `more0`은 자동 검색을 하지 않습니다. 과거 답변에는 오류가 있을 수 있으므로 중요한 정보는 다시 확인하세요.

짧은 대화방에서 시험하려면 `python main.py --recent-pairs 1`로 실행하세요. 일반 질문에 직접 넣을 최근 대화를 최대 1쌍으로 제한합니다. 이전 문답은 여전히 검색할 수 있습니다. 종료하고 `python main.py`로 실행하면 원래 방식으로 돌아옵니다.

### 응답 시간 확인

`python main.py --timings`로 실행하면 응답마다 두 줄의 측정 결과가 나옵니다. 자동 검색을 시험하려면 `python main.py --timings --recent-pairs 1`로 실행합니다. 두 옵션은 이번 실행에만 적용됩니다.

- 초기 로드와 대화 모델 재로드는 각각 질문을 준비할 때와 검색 후에 대화 모델을 새로 불러온 시간입니다. 이미 로드되어 있으면 생략으로 표시합니다.
- RAG 검색에는 문답 조회, 임베딩 모델 준비, 벡터 계산과 캐시 사용, 유사도 비교가 포함됩니다. 검색이 실패한 경우에는 시도한 시간입니다.
- 첫 글자까지는 질문을 입력한 직후부터 공백 이외의 첫 답변이 터미널에 출력되기까지입니다. 전체는 같은 시점부터 응답 완료 신호까지입니다. 두 값 모두 준비 시간을 포함하므로 단계별 시간과 더하지 않습니다.
- 대화 저장 시간은 제외합니다. GUI에서는 작업 프로세스가 준비된 후부터 측정한 첫 글자 시간과 전체 시간을 표시합니다. 중간에 연결이 끊긴 요청에는 완료 시간이 표시되지 않습니다.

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
| `rag_enabled` | `true` | 일반 질문의 자동 검색을 켭니다. 꺼도 수동 검색은 사용할 수 있습니다. |
| `semantic_min_score` | `0.365` | 의미 검색 최소 유사도(-1~1). -1은 기존처럼 점수에 관계없이 최대 3쌍을 표시합니다. |
| `timeout_seconds` | `120` | 스트리밍 HTTP 요청의 통신 대기 제한(초) |

[시스템 프롬프트](prompts/coding_assistant.txt)에서 답변 언어와 코딩 도우미의 역할을 지정합니다. 이 파일은 저장소에서 공유되므로 개인 정보와 비밀 키를 넣지 마세요.

## 대화가 길어지면

- **저장** — 두 실행 방식 모두 `conversation_history/chat_history.sqlite3`에 대화를 저장합니다. 기존 JSON 기록은 첫 실행 시 한 번 가져옵니다. [이전과 백업 안내](docs/migration.md)
- **입력 선택** — 매 질문마다 모델의 컨텍스트 길이를 확인합니다. 시스템 프롬프트와 현재 질문을 유지한 채, 모델의 대화 템플릿과 토크나이저를 이용해 포함할 수 있는 최근 대화 쌍을 계산합니다. 지수 탐색으로 범위를 좁힌 뒤 이진 탐색으로 경계를 찾습니다.
- **답변 한도** — 입력을 고를 때 컨텍스트의 25%(최대 2,048토큰)를 답변용으로 확보하고 128토큰을 더 비워 둡니다. 실제 답변 상한은 전체 길이에서 입력량과 128을 뺀 값이며 최대 4,096토큰입니다.
- **이어쓰기** — 서버가 길이 제한과 정상 스트림 종료를 알리면 부분 답변에 중단 상태를 표시합니다. 마지막 답변에 이 표시가 남아 있으면 재실행 후에도 `more0`을 사용할 수 있습니다. 연결이 끊겨 스트림이 끝나지 않으면 그 요청의 미완성 출력은 저장하지 않습니다.

## 테스트

프로젝트 루트에서 실행하면 [tests/](tests/) 아래의 테스트를 자동으로 찾습니다.

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

특정 기능만 검사하려면 모듈 이름을 붙입니다. 예를 들어 `python -m unittest -v tests.test_chat_session tests.test_desktop`으로 대화 요청과 데스크톱 동작을 검사할 수 있습니다.

자동 테스트는 임시 폴더와 모의 서버 응답을 사용합니다. Windows에서는 대화방 이름 입력 컨트롤도 검사합니다. 한글 조합 중의 모양은 새 대화와 이름 변경에서 직접 입력해 확인하세요. LM Studio를 켜지 않아도 토큰 한도, 대화 선택, 재연결, 이어쓰기, 손상된 기록 보호 등을 검사할 수 있습니다. 실제 서버 연결은 프로그램을 실행해 간단한 질문을 보내 확인하세요.

## 코드 안내

| 파일 | 역할 |
| --- | --- |
| [Local_AI.pyw](Local_AI.pyw) | 데스크톱 시작과 가상환경 선택 |
| [source/desktop.py](source/desktop.py) | 메인 창, 대화방 상태, 실시간 답변 표시와 중지 |
| [source/desktop_widgets.py](source/desktop_widgets.py) | 공통 색상과 버튼, 입력창, 대화 표시 영역 |
| [source/desktop_dialogs.py](source/desktop_dialogs.py) | 대화방 관리, 검색 결과, 개인 설정 팝업 |
| [source/windows_title.py](source/windows_title.py) | Windows 대화방 이름 입력 |
| [source/desktop_engine.py](source/desktop_engine.py) | 작업 프로세스와 화면 간 메시지 전달 |
| [main.py](main.py) | 터미널 입력, 명령어, 대화 흐름과 오류 처리 |
| [source/chat_session.py](source/chat_session.py) | 터미널과 GUI의 공통 대화방 복원, 질문과 이어쓰기 준비 |
| [source/context_manager.py](source/context_manager.py) | 토큰 계산, 대화 선택, 답변 한도 계산 |
| [source/ai_client.py](source/ai_client.py) | 답변 요청 및 스트리밍 처리 |
| [source/conversation_database.py](source/conversation_database.py) | SQLite 대화 저장과 복원, 이어쓰기 |
| [source/history_manager.py](source/history_manager.py) | 터미널과 GUI의 공통 답변 저장 및 이전 JSON 검증 |
| [source/migrate_history.py](source/migrate_history.py) | JSON 기록 이전과 백업 |
| [source/model_manager.py](source/model_manager.py) | 시작 시 모델 로딩 상태 조회 |
| [source/settings_manager.py](source/settings_manager.py) | 환경 설정과 시스템 프롬프트 로딩 |
| [source/project_paths.py](source/project_paths.py) | 프로젝트 루트와 파일 경로 관리 |
| [source/room_commands.py](source/room_commands.py) | 대화방 명령과 수동 검색 |
| [source/semantic_search.py](source/semantic_search.py) | 문답 분할, 유사도 계산, 기준 점수 필터링 |
| [source/embedding_client.py](source/embedding_client.py) | 임베딩 모델 조회와 벡터 계산 요청 |
| [source/embedding_cache.py](source/embedding_cache.py) | 임베딩 저장과 재사용 |
| [source/retrieval.py](source/retrieval.py) | 과거 문답 검색과 요청별 참고 자료 구성 |
| [source/response_timing.py](source/response_timing.py) | 단계별 소요 시간과 전체 응답 시간 측정 |
| [tests/](tests/) | 기능별 회귀 테스트와 임시 프로젝트 생성 도구 |

## 사용 시 유의사항

- 대화 DB와 백업에는 **평문**이 저장됩니다. 비밀번호, API 키, 민감한 소스 코드는 입력하지 마세요. 같은 기록을 여러 창에서 동시에 편집하지 마세요.
- 모델에 전달되는 대화량은 제한되지만 기록 파일은 계속 커집니다. 이전 대화가 입력에서 빠지면 모델이 그 내용을 기억하지 못할 수 있습니다.
- 이어쓰기는 모델에 후속 생성을 요청하는 방식이라 문장이 반복될 수 있습니다. 직전 질문과 답변을 함께 보낼 공간이 부족하면 이어쓰기를 중단합니다.
- 모델이 생성한 설명과 코드는 실행 전에 검토하세요. 이 프로그램은 답변에 포함된 코드를 자동으로 실행하지 않습니다.

## 주요 버전

**v1.0** 터미널 채팅과 대화 관리 → **v1.2** SQLite 대화 저장 → **v1.3** 다중 대화방 → **v2.0** RAG 기반 과거 대화 검색 및 응답 취소 → **v3.0** 데스크톱 GUI
