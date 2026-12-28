## ======== ##
## Local AI ##
## ======== ##
import argparse
import sqlite3
from http.client import HTTPException
from urllib.error import HTTPError, URLError

import lmstudio as lms

from source import project_paths
from source.response_timing import ResponseTiming
from source.conversation_database import ConversationDatabase
from source.model_manager import get_context_length
from source.ai_client import ask_ai
from source.context_manager import prepare_request
from source.settings_manager import load_settings, load_system_prompt
from source.migrate_history import import_on_startup
from source.room_commands import handle_room_command, room_label


## 메인 프로그램
def main(recent_pairs=None, *, timings=False):
    """질문과 명령을 처리하고 완료되거나 길이 제한에 도달한 답변을 저장합니다."""
    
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
        import_on_startup()
        path = project_paths.HISTORY_PATH.with_suffix(".sqlite3")
        database = ConversationDatabase(path)
        history = database.load_history()
        print(f"[대화 기록] SQLite · {path.name}")
    except (OSError, ValueError, sqlite3.Error, OverflowError) as error:
        print(f"[불러오기 오류] {error}")
        print("기존 기록을 보호하기 위해 종료합니다.")
        return

    system_message = {"role": "system", "content": load_system_prompt()}
    print(f"{room_label(database)} | 명령어 보기 help0")
    print(f"이전 대화 {len(history) // 2}쌍을 불러왔습니다.")

    while True:
        user_input = input("사용자: ").strip()
        if user_input.casefold() in ("exit0", "exit"):
            break

        if not user_input:
            continue

        # 새 방의 대화 목록은 비어 있을 수 있으므로 None과 구분합니다.
        selected = handle_room_command(user_input, database, history, settings)
        if selected is not None:
            history = selected
            continue

        timing = ResponseTiming() if timings else None

        # 이어쓰기 명령어 확인
        continuing = user_input == "more0"

        if continuing:
            if not history or history[-1].get("truncated") is not True:
                print("이어 쓸 답변이 없습니다.")
                continue

            user_input = "직전 답변이 끊긴 지점부터 반복 없이 이어서 작성하세요."

        user_message = {"role": "user", "content": user_input}

        # 요청 준비에 실패한 경우 전체 대화를 보내지 않고 다음 입력을 기다립니다.
        try:
            messages, instance_id, response_limit = prepare_request(
                settings, system_message, history, user_message,
                database=None if continuing else database,
                recent_pairs=None if continuing else recent_pairs,
                timing=timing,
            )
        except KeyboardInterrupt:
            print("\n[중지] 요청 준비를 취소했습니다. 이번 질문은 저장하지 않았습니다.")
            continue
        except (lms.LMStudioError, OSError, ImportError) as error:
            print(f"[모델 연결 오류] {error}")
            print("LM Studio 서버, 포트와 모델 ID를 확인해 주세요.")
            continue
        except (ValueError, KeyError, TypeError, RuntimeError) as error:
            print(f"[요청 준비 오류] {error}")
            continue

        # 이어쓰기에 필요한 이전 대화가 제외된 경우
        if continuing and len(messages) < 4:
            print("이전 답변이 입력 한도를 넘습니다. 필요한 부분을 복사해 질문해 주세요.")
            continue
        print("\nAI: ", end="", flush=True)

        # SQLite 저장 실패 시 변경 직전의 대화로 되돌리기 위한 사본입니다.
        previous_reply = history[-1].copy() if continuing else None

        try:
            answer, truncated = ask_ai(
                messages, settings, instance_id, response_limit, timing=timing
            )

        except KeyboardInterrupt:
            # ask_ai의 with 블록을 빠져나와 스트림이 닫혔습니다.
            # 아래의 기록 갱신을 건너뛰므로 이어쓰기 전 답변도 그대로 남습니다.
            print("\n[중지] 이번 요청의 질문과 답변은 저장하지 않았습니다.")
            continue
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
            if timing is not None:
                print("\n" + timing.summary())

            # 이어쓰기인 경우 기존 답변에 추가
            if continuing:
                if answer.strip() == history[-1]["content"].strip():
                    print("\n[이어쓰기] 직전 답변과 같아서 저장하지 않았습니다.")
                    print("more0으로 다시 시도하거나 새로운 질문을 입력하세요.")
                    continue

                history[-1]["content"] += answer

            # 일반 질문인 경우 새로운 대화 추가
            else:
                history.append(user_message)
                history.append({
                    "role": "assistant",
                    "content": answer
                })

            print("\n")

            # 답변 중단 상태 관리
            if truncated:
                history[-1]["truncated"] = True
                print("[길이 제한] 이어 쓰려면 more0을 입력하세요.")

            else:
                history[-1].pop("truncated", None)
            try:
                database.save_turn(
                    user_input, answer, truncated, continuing=continuing
                )
            except (OSError, ValueError, sqlite3.Error) as error:
                print(f"[저장 오류] {error}")
                if continuing:
                    history[-1] = previous_reply
                else:
                    del history[-2:]
                print("이번 답변은 기록에 추가되지 않았습니다.")
            continue
        print("이번 대화는 저장하지 않았습니다. 다시 입력해 주세요.\n")


## 프로그램 실행
if __name__ == "__main__":
    try:
        parser = argparse.ArgumentParser(description="Local_AI 코딩 도우미")
        parser.add_argument("--recent-pairs", type=int, help="이번 실행에서 일반 질문에 포함할 최근 문답 수의 상한")
        parser.add_argument("--timings", action="store_true", help="질문별 검색, 로딩 및 응답 시간을 표시합니다.")
        args = parser.parse_args()
        if args.recent_pairs is not None and args.recent_pairs < 1:
            parser.error("--recent-pairs에는 1 이상의 정수를 입력하세요.")
        main(args.recent_pairs, timings=args.timings)
    except (KeyboardInterrupt, EOFError):
        print("\n프로그램을 종료합니다.")
