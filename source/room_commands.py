"""대화방 명령은 AI에 보내지 않고 현재 컴퓨터에서 처리합니다."""
import sqlite3


USAGE = {
    "new0": "new0 [이름]     대화방을 만들고 바로 열기",
    "list0": "list0           대화방 번호, 이름, 대화 수 보기",
    "open0": "open0 번호      해당 대화방 열기",
    "rename0": "rename0 이름    현재 방 이름 바꾸기",
    "history0": "history0 [개수] 현재 방의 최근 대화 보기 (기본 3쌍, 최대 50쌍)",
    "help0": "help0           명령어 보기",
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


def handle_room_command(text, database, history):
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
            print("more0           중단된 답변 이어쓰기\nexit0           프로그램 종료")
        elif command == "list0":
            for number, title, count in database.list_rooms():
                mark = "*" if number == database.room_id else " "
                print(f"{mark} {number} | {title} | {count}쌍")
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
            if history and history[-1].get("truncated"):
                print("[길이 제한] 이어 쓰려면 more0을 입력하세요.")
    except (OSError, ValueError, sqlite3.Error) as error:
        print(f"[대화방 오류] {error}")
    return history
