"""대화방 명령은 AI에 보내지 않고 현재 컴퓨터에서 처리합니다."""
import sqlite3

from .history_manager import can_continue
from .semantic_search import semantic_search
from .settings_manager import load_settings


USAGE = {
    "new0": "new0 [이름]     대화방을 만들고 바로 열기",
    "list0": "list0           대화방 번호, 이름, 대화 수 보기",
    "semantic0": "semantic0 문장  현재 방에서 유사도 기준을 통과한 문답 최대 3쌍 찾기",
    "open0": "open0 번호      해당 대화방 열기",
    "rename0": "rename0 이름    현재 방 이름 바꾸기",
    "history0": "history0 [개수] 현재 방의 최근 대화 보기 (기본 3쌍, 최대 50쌍)",
    "help0": "help0           명령어 보기",
    "search0": "search0 검색어  현재 방에서 관련 문답 최대 3쌍 찾기",
}


def room_label(database):
    return f"[대화방 {database.room_id}] {database.room_title}"


def read_number(value, maximum, command):
    if not value.isascii() or not value.isdecimal() or len(value) > 19:
        raise ValueError(USAGE[command])
    number = int(value)
    if not 1 <= number <= maximum:
        raise ValueError(USAGE[command])
    return number


def handle_room_command(text, database, history, settings=None):
    """일반 입력은 None, 명령은 처리 후 사용할 대화 목록을 반환합니다."""
    command, *rest = text.split(maxsplit=1)
    if command not in USAGE:
        return None
    argument = rest[0].strip() if rest else ""
    try:
        if command in ("help0", "list0") and argument:
            raise ValueError(USAGE[command])
        if command == "help0":
            print(*USAGE.values(), sep="\n")
            print("more0           중단된 답변 이어쓰기\nexit0, exit     프로그램 종료\nCtrl+C          요청 준비, 의미 검색 또는 답변 중지")
        elif command == "semantic0":
            if argument and history:
                print(f"[의미 검색] {len(history) // 2}쌍 검색 중...", flush=True)
            try:
                if settings is None:
                    settings = load_settings()
                results = semantic_search(database, argument, settings, report=print)
            except KeyboardInterrupt:
                print("\n[중지] 의미 검색을 취소했습니다.")
                return history
            except ValueError as error:
                print(f"[의미 검색 오류] {error} 키워드 검색은 search0을 사용하세요.")
                return history
            for score, turn_id, question, fragment in results:
                print(f"[문답 {turn_id} | 유사도 {score:.3f}] {question[:80]}")
                print(fragment.removeprefix(question + "\n"))
        elif command == "list0":
            for number, title, count in database.list_rooms():
                mark = "*" if number == database.room_id else " "
                print(f"{mark} {number} | {title} | {count}쌍")
        elif command == "search0":
            matches = database.search_turns(argument)

            if not matches:
                print("이 방에서 일치하는 대화를 찾지 못했습니다.")

            for turn_id, question, answer in matches:
                print(f"[문답 {turn_id}] 사용자: {question}\nAI: {answer}")
        elif command == "history0":
            pairs = read_number(argument, 50, command) if argument else 3
            if not history:
                print("이 방에 저장된 대화가 없습니다.")
            for item in history[-2 * pairs:]:
                speaker = "사용자" if item["role"] == "user" else "AI"
                print(f"{speaker}: {item['content']}")
        else:
            if command == "new0":
                history = database.open_room(new_title=argument or "새 대화")
            elif command == "open0":
                history = database.open_room(read_number(argument, 2**63 - 1, command))
            elif command == "rename0":
                database.rename_room(argument)
            print(f"{room_label(database)} | {len(history) // 2}쌍")
            if can_continue(history):
                print("[길이 제한] 이어 쓰려면 more0을 입력하세요.")
    except (OSError, ValueError, sqlite3.Error) as error:
        print(f"[대화방 오류] {error}")
    return history
