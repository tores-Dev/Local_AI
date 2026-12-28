"""Local_AI 터미널 실행과 명령 처리."""

import argparse
import sqlite3
from http.client import HTTPException
from urllib.error import HTTPError, URLError

import lmstudio as lms

from source.ai_client import ask_ai
from source.chat_session import ContinuationError, open_session, prepare_turn
from source.history_manager import store_reply
from source.model_manager import get_context_length
from source.response_timing import ResponseTiming
from source.room_commands import handle_room_command, room_label
from source.settings_manager import load_settings, load_system_prompt


def show_model_info(settings):
    # 시작할 때 표시하는 값입니다. 실제 요청 전에는 다시 확인합니다.
    try:
        context_length = get_context_length(settings)
        print(f"Model: {settings['model_name']}")
        if context_length is None:
            print("[모델 정보] 첫 질문 입력 시 모델 로딩을 시도합니다.")
        else:
            print(f"Context Length: {context_length:,} tokens")
    except HTTPError as error:
        print(f"[서버 오류] HTTP {error.code}")
    except (URLError, OSError, HTTPException) as error:
        print(f"[연결 오류] {error}")
    except (ValueError, KeyError, TypeError) as error:
        print(f"[모델 정보 오류] {error}")


def stream_answer(messages, settings, instance_id, response_limit, timing):
    """완료된 답변만 반환합니다. 취소하거나 연결이 끊기면 저장을 건너뜁니다."""
    print("\nAI: ", end="", flush=True)

    try:
        return ask_ai(messages, settings, instance_id, response_limit, timing=timing)
    except KeyboardInterrupt:
        print("\n[중지] 이번 요청의 질문과 답변은 저장하지 않았습니다.")
        return None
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

    print("이번 대화는 저장하지 않았습니다. 다시 입력해 주세요.\n")
    return None


def main(recent_pairs=None, *, timings=False):
    """초기화 후 현재 방에서 질문과 명령을 반복해서 처리합니다."""
    try:
        settings = load_settings()
    except (OSError, ValueError) as error:
        print(f"[설정 오류] {error}")
        return

    show_model_info(settings)
    try:
        database, history = open_session()
        print(f"[대화 기록] SQLite · {database.path.name}")
    except (OSError, ValueError, sqlite3.Error, OverflowError) as error:
        print(f"[불러오기 오류] {error}")
        print("기존 기록을 보호하기 위해 종료합니다.")
        return

    system_prompt = load_system_prompt()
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
        continuing = user_input == "more0"
        try:
            messages, instance_id, response_limit = prepare_turn(
                settings, system_prompt, database, history, user_input,
                continuing=continuing, recent_pairs=recent_pairs, timing=timing,
            )
        except KeyboardInterrupt:
            print("\n[중지] 요청 준비를 취소했습니다. 이번 질문은 저장하지 않았습니다.")
            continue
        except (lms.LMStudioError, OSError, ImportError) as error:
            print(f"[모델 연결 오류] {error}")
            print("LM Studio 서버, 포트와 모델 ID를 확인해 주세요.")
            continue
        except ContinuationError as error:
            print(error)
            continue
        except (ValueError, KeyError, TypeError, RuntimeError) as error:
            print(f"[요청 준비 오류] {error}")
            continue

        result = stream_answer(messages, settings, instance_id, response_limit, timing)
        if result is None:
            continue

        answer, truncated = result
        if timing is not None:
            print("\n" + timing.summary())

        print()
        try:
            store_reply(database, history, user_input, answer, truncated, continuing)
        except (OSError, ValueError, sqlite3.Error) as error:
            print(f"[저장 오류] {error}")
            print("이번 답변은 기록에 추가되지 않았습니다.")
            continue
        if truncated:
            print("[길이 제한] 이어 쓰려면 more0을 입력하세요.")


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
