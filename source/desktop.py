"""Local_AI 데스크톱 화면. Tk 위젯과 대화 저장은 메인 프로세스에서만 처리합니다."""
import multiprocessing
import sys
import tkinter as tk
from tkinter import messagebox

from . import project_paths
from .conversation_database import ConversationDatabase
from .desktop_engine import run_job
from .history_manager import store_reply
from .migrate_history import import_on_startup
from .settings_manager import load_settings, save_preferences

BG, SIDE, PANEL, LINE = "#121820", "#0c1119", "#1d2835", "#304052"
INK, MUTED, MINT, RED = "#edf3fa", "#a4b5c9", "#68e1c1", "#ff9997"
FONT = "Malgun Gothic"


def label(parent, text, size=10, color=INK, bold=False, **options):
    return tk.Label(parent, text=text, bg=parent["bg"], fg=color, bd=0,
                    font=(FONT, size, "bold" if bold else "normal"), **options)


def button(parent, text, action, accent=False):
    return tk.Button(parent, text=text, command=action, cursor="hand2",
                     font=(FONT, 10, "bold"), bd=0, relief="flat",
                     padx=13, pady=7, highlightthickness=0, disabledforeground="#738497",
                     bg=MINT if accent else PANEL, fg=SIDE if accent else INK,
                     activebackground="#9cf6de" if accent else LINE,
                     activeforeground=SIDE if accent else INK)


def entry(parent):
    return tk.Entry(parent, bg=PANEL, fg=INK, insertbackground=INK, relief="flat",
                    font=(FONT, 11), highlightthickness=1, highlightbackground=LINE,
                    highlightcolor=MINT)


def reader(parent):
    bar = tk.Scrollbar(parent, bd=0, width=12)
    bar.pack(side="right", fill="y")
    view = tk.Text(parent, bg=BG, fg=INK, wrap="word", width=1, height=1,
                   font=(FONT, 11), relief="flat", highlightthickness=0, padx=18, pady=12, spacing2=4,
                   selectbackground="#356585", yscrollcommand=bar.set, state="disabled")
    bar.config(command=view.yview)
    view.pack(fill="both", expand=True)
    for tag, color in (("user", MUTED), ("assistant", MINT), ("note", RED)):
        view.tag_configure(tag, foreground=color, font=(FONT, 10, "bold"),
                           spacing1=14, spacing3=5)
    view.tag_configure("code", background=SIDE, foreground="#d0e4ff",
                       font=("Consolas", 11), lmargin1=10, lmargin2=10)
    return view


def write(view, text, tag=None):
    view.config(state="normal")
    view.insert("end", text, (tag,) if tag else ())
    view.config(state="disabled")


class Desktop:
    def __init__(self, root):
        self.root = root
        self.job = None
        self.drafts = {}
        self.settings = load_settings()
        import_on_startup()
        self.db = ConversationDatabase(project_paths.HISTORY_PATH.with_suffix(".sqlite3"))
        self.history = self.db.load_history()
        root.title("Local_AI   ·   코딩 도우미")
        root.geometry(f"{min(1120, root.winfo_screenwidth()-50)}x"
                      f"{min(760, root.winfo_screenheight()-100)}")
        root.minsize(800, 520)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Escape>", lambda event: self.cancel())

        sidebar = tk.Frame(root, bg=SIDE, width=222)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        label(sidebar, "</>   Local_AI", 16, MINT, True).pack(anchor="w", padx=18, pady=22)
        self.new = button(sidebar, "＋   새 대화", self.new_room, True)
        self.new.pack(fill="x", padx=15)
        label(sidebar, "대화방", 10, MUTED, True).pack(anchor="w", padx=18, pady=(24, 9))
        self.preferences = button(sidebar, "모델 및 검색 설정", self.configure)
        self.preferences.pack(side="bottom", fill="x", padx=15, pady=16)
        self.hidden = button(sidebar, "숨긴 대화방", self.show_hidden)
        self.hidden.pack(side="bottom", fill="x", padx=15)
        self.rooms = tk.Listbox(sidebar, bg=SIDE, fg=INK, bd=0, highlightthickness=0,
                                font=(FONT, 11), selectbackground="#203d42",
                                selectforeground=MINT, activestyle="none", exportselection=False)
        self.rooms.pack(fill="both", expand=True, padx=12)
        self.rooms.bind("<<ListboxSelect>>", self.switch)

        main = tk.Frame(root, bg=BG)
        main.pack(fill="both", expand=True, padx=19, pady=13)
        header = tk.Frame(main, bg=BG)
        header.pack(fill="x", pady=(0, 12))
        self.remove = button(header, "숨기기 / 삭제", self.manage_room)
        self.remove.pack(side="right", padx=(6, 0))
        self.rename = button(header, "이름 변경", lambda: self.new_room(rename=True))
        self.rename.pack(side="right", pady=5)
        self.title = label(header, "", 15, INK, True, anchor="w")
        self.title.pack(fill="x")
        self.model = label(header, "", 9, MUTED, anchor="w")
        self.model.pack(fill="x")

        search = tk.Frame(main, bg=BG)
        search.pack(fill="x")
        self.meaning = button(search, "의미 검색", lambda: self.start("semantic"))
        self.meaning.pack(side="right")
        self.keyword = button(search, "키워드 검색", lambda: self.start("keyword"))
        self.keyword.pack(side="right", padx=6)
        label(search, "이 방에서", 9, MUTED).pack(side="left", padx=(0, 8))
        self.query = entry(search)
        self.query.pack(fill="x", expand=True, ipady=4)
        self.query.bind("<Return>", lambda event: self.start("keyword"))

        footer = tk.Frame(main, bg=BG)
        footer.pack(side="bottom", fill="x", pady=(6, 0))
        label(footer, "Enter 전송   ·   Shift+Enter 줄바꿈   ·   Esc 중지", 9, MUTED).pack(side="left")
        self.more = button(footer, "이어쓰기", lambda: self.start("continue"))
        self.more.pack(side="right")
        self.copy = button(footer, "답변 복사", self.copy_reply)
        self.copy.pack(side="right", padx=6)
        composer = tk.Frame(main, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        composer.pack(side="bottom", fill="x")
        self.send = button(composer, "전송", self.submit, True)
        self.send.pack(side="right", padx=12)
        self.input = tk.Text(composer, height=3, width=1, wrap="word", undo=True, highlightthickness=0,
                             bg=PANEL, fg=INK, insertbackground=MINT, relief="flat",
                             font=(FONT, 11), padx=12, pady=10)
        self.input.pack(fill="x", expand=True)
        self.input.bind("<Return>", self.enter)
        self.status = label(main, "", 9, MUTED, anchor="w")
        self.status.pack(side="bottom", fill="x", pady=7)
        body = tk.Frame(main, bg=BG)
        body.pack(fill="both", expand=True, pady=(10, 0))
        self.view = reader(body)
        self.welcome = tk.Frame(body, bg=BG)
        label(self.welcome, "어떤 코드를 함께 살펴볼까요?", 16, INK, True).pack(pady=12)
        for text in ("파이썬 이진 탐색을 예제로 설명해 주세요.", "이 코드에서 오류를 찾아 주세요.\n"):
            button(self.welcome, text.strip(), lambda t=text: self.suggest(t)).pack(fill="x", pady=3)
        self.refresh()
        self.input.focus_set()

    def suggest(self, text):
        if not self.input.get("1.0", "end-1c").strip():
            self.input.insert("end", text)
        self.input.focus_set()

    def refresh(self):
        self.title.config(text=self.db.room_title)
        rag = "켜짐" if self.settings["rag_enabled"] else "꺼짐"
        self.model.config(text=f"{self.settings['model_name']}     ·     자동 검색 {rag}")
        self.rooms.config(state="normal")
        self.rooms.delete(0, "end")
        self.room_ids = []
        for i, (number, title, count) in enumerate(reversed(self.db.list_rooms())):
            self.rooms.insert("end", f"  {title}   ·   {count}")
            self.room_ids.append(number)
            if number == self.db.room_id:
                self.rooms.selection_set(i)
                self.rooms.see(i)
        self.render()
        self.controls(False)
        self.status.config(text=f"이전 대화 {len(self.history)//2}쌍   ·   이 컴퓨터에 저장", fg=MUTED)

    def render(self):
        self.view.config(state="normal")
        self.view.delete("1.0", "end")
        self.view.config(state="disabled")
        self.welcome.place_forget()
        if not self.history:
            self.welcome.place(relx=.5, rely=.48, anchor="center")
        for item in self.history:
            if item["role"] == "user":
                write(self.view, "나\n", "user")
                write(self.view, item["content"] + "\n")
            else:
                write(self.view, "Local_AI\n", "assistant")
                for i, section in enumerate(item["content"].split("```")):
                    write(self.view, section, "code" if i % 2 else None)
                write(self.view, "\n")
                if item.get("truncated"):
                    write(self.view, "길이 제한으로 답변이 끊겼습니다.\n", "note")
        self.view.see("end")

    def controls(self, busy):
        state = "disabled" if busy else "normal"
        for widget in (self.input, self.rooms, self.new, self.rename, self.preferences,
                       self.query, self.meaning, self.keyword, self.hidden, self.remove):
            widget.config(state=state)
        self.copy.config(state=state if self.history else "disabled")
        can_continue = self.history and self.history[-1].get("truncated")
        self.more.config(state=state if can_continue else "disabled")
        self.send.config(text="중지" if busy else "전송", bg=RED if busy else MINT)

    def switch(self, event):
        selected = self.rooms.curselection()
        if selected and not self.job:
            number = self.room_ids[selected[0]]
            if number != self.db.room_id:
                self.open_room(room_id=number)

    def open_room(self, **options):
        self.drafts[self.db.room_id] = self.input.get("1.0", "end-1c")
        self.display_room(self.db.open_room(**options))

    def display_room(self, history):
        self.history = history
        self.input.delete("1.0", "end")
        self.input.insert("end", self.drafts.get(self.db.room_id, ""))
        self.input.edit_reset()
        self.query.delete(0, "end")
        self.refresh()
        self.input.focus_set()

    def popup(self, title):
        window = tk.Toplevel(self.root, bg=BG)
        window.withdraw()
        window.title(title)
        window.transient(self.root)
        window.bind("<Escape>", lambda event: window.destroy())
        return window

    def present(self, window, *, size=None, focus=None):
        # 창을 보이기 전에 실제 배치 크기와 부모 창의 화면 좌표를 계산합니다.
        window.update_idletasks()
        width, height = size or (window.winfo_reqwidth(), window.winfo_reqheight())
        x = self.root.winfo_rootx() + (self.root.winfo_width() - width) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - height) // 2
        window.geometry(f"{width}x{height}+{x}+{y}")
        window.deiconify()
        window.wait_visibility()
        window.grab_set()
        (focus or window).focus_set()

    def new_room(self, rename=False):
        window = self.popup("이름 변경" if rename else "새 대화")
        label(window, "대화방 이름", 11, INK, True).pack(anchor="w", padx=20, pady=(18, 8))

        def accept(event=None):
            name = read_name().strip()
            try:
                if rename:
                    self.db.rename_room(name)
                    self.refresh()
                else:
                    self.open_room(new_title=name)
            except ValueError as error:
                error_label.config(text=str(error), fg=RED)
                return "break"
            window.destroy()
            self.input.focus_set()
            return "break"

        title = self.db.room_title if rename else ""
        field = None
        if sys.platform == "win32":
            try:
                from .windows_title import TitleField
                field = TitleField(window, title, accept)
                read_name = field.value
            except (ImportError, AttributeError, OSError, tk.TclError):
                # Windows 구성 요소를 사용할 수 없는 환경에서도 이름 편집을 허용합니다.
                pass
        if field is None:
            field = entry(window)
            field.config(width=32)
            field.insert(0, title)
            field.selection_range(0, "end")
            field.bind("<Return>", accept)
            read_name = field.get
        field.pack(fill="x", padx=20, ipady=4)
        error_label = label(window, "1~80자", 9, MUTED, wraplength=310, justify="left")
        error_label.pack(anchor="w", padx=20, pady=6)
        button(window, "저장" if rename else "만들기", accept, True).pack(
            side="right", padx=(6, 20), pady=(0, 16))
        button(window, "취소", window.destroy).pack(side="right", pady=(0, 16))
        self.present(window, focus=field)

    def manage_room(self):
        window = self.popup("대화방 관리")
        label(window, self.db.room_title, 13, INK, True, wraplength=340).pack(
            anchor="w", padx=22, pady=(18, 4))
        label(window, f"대화 {len(self.history)//2}쌍", 10, MUTED).pack(anchor="w", padx=22)

        def remove(permanent):
            if permanent and not messagebox.askyesno(
                    "대화방 삭제 확인",
                    f"‘{self.db.room_title}’의 문답 {len(self.history)//2}쌍과 검색 캐시를 "
                    "삭제할까요?\n이 작업은 되돌릴 수 없습니다.\n기존 JSON과 백업 파일은 남습니다.",
                    default=messagebox.NO, icon="warning", parent=window):
                return
            old = self.db.room_id
            try:
                history = self.db.remove_current_room(delete_history=permanent)
            except Exception as error:
                messagebox.showerror("대화방 관리", str(error), parent=window)
                return
            if permanent:
                self.drafts.pop(old, None)
            else:
                self.drafts[old] = self.input.get("1.0", "end-1c")
            window.destroy()
            self.display_room(history)
            self.status.config(text="대화방과 기록을 삭제했습니다." if permanent else
                               "목록에서 숨겼습니다. ‘숨긴 대화방’에서 복원할 수 있습니다.")

        button(window, "목록에서만 숨기기", lambda: remove(False), True).pack(
            fill="x", padx=22, pady=(18, 4))
        label(window, "기록을 보관하고 나중에 다시 열 수 있습니다.", 10, MUTED).pack(padx=22)
        danger = button(window, "대화방과 기록 삭제", lambda: remove(True))
        danger.config(fg=RED)
        danger.pack(fill="x", padx=22, pady=(18, 4))
        label(window, "이 방의 문답과 임베딩 캐시를 삭제합니다.", 10, MUTED).pack(padx=22)
        button(window, "취소", window.destroy).pack(anchor="e", padx=22, pady=16)
        self.present(window)

    def show_hidden(self):
        rooms = self.db.list_rooms(hidden=True)
        window = self.popup("숨긴 대화방")
        label(window, "복원할 대화방을 선택하세요." if rooms else "숨긴 대화방이 없습니다.",
              11, INK, True).pack(anchor="w", padx=18, pady=14)
        if rooms:
            choices = tk.Listbox(window, bg=PANEL, fg=INK, font=(FONT, 11),
                                 selectbackground=LINE, selectforeground=MINT,
                                 exportselection=False, width=36, height=min(10, len(rooms)))
            choices.pack(padx=18, fill="both", expand=True)
            for number, title, count in rooms:
                choices.insert("end", f"{number}   {title}   ·   {count}쌍")
            choices.selection_set(0)

            def restore(event=None):
                selected = choices.curselection()
                if selected:
                    self.open_room(room_id=rooms[selected[0]][0])
                    window.destroy()
                    self.input.focus_set()

            choices.bind("<Double-Button-1>", restore)
            choices.bind("<Return>", restore)
            button(window, "복원하고 열기", restore, True).pack(side="right", padx=18, pady=14)
        button(window, "닫기", window.destroy).pack(side="left", padx=18, pady=14)
        self.present(window)

    def copy_reply(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.history[-1]["content"])
        self.status.config(text="마지막 답변을 복사했습니다.", fg=MINT)

    def enter(self, event):
        if event.state & 1:
            self.input.insert("insert", "\n")
            return "break"
        if not self.job:
            self.start("chat")
        return "break"

    def submit(self):
        if self.job:
            self.cancel()
        else:
            self.start("chat")

    def start(self, mode):
        if self.job:
            return
        searching = mode in ("semantic", "keyword")
        question = self.query.get().strip() if searching else self.input.get("1.0", "end-1c").strip()
        if not question and mode != "continue":
            self.status.config(text="검색어를 입력하세요." if searching else "질문을 입력하세요.", fg=MINT)
            return
        ctx = multiprocessing.get_context("spawn")
        inbox, outbox = ctx.Pipe(duplex=False)
        process = ctx.Process(target=run_job, daemon=True,
                              args=(outbox, mode, self.db, [] if searching else self.history,
                                    question, self.settings))
        try:
            process.start()
        except Exception:
            inbox.close()
            raise
        finally:
            outbox.close()
        self.job = process
        self.references = ""
        self.inbox = inbox
        self.mode, self.question = mode, question
        self.controls(True)
        self.status.config(text="검색 중…" if searching else "모델 준비 중…", fg=MINT)
        if not searching:
            self.welcome.place_forget()
            if mode == "chat":
                write(self.view, "나\n", "user")
                write(self.view, question + "\n")
            write(self.view, "Local_AI\n" if mode == "chat" else "이어쓰기\n", "assistant")
            self.view.see("end")
        self.root.after(30, self.poll, process)

    def poll(self, process):
        # 취소 직후 새 질문을 보내도 이전 타이머가 새 작업을 읽지 않습니다.
        if self.job is not process:
            return
        try:
            for _ in range(48):
                if not self.inbox.poll():
                    break
                kind, *data = self.inbox.recv()
                if kind == "status":
                    if data[0].startswith("[RAG] 참고 문답"):
                        self.references = data[0].split("|")[0].strip() + "    ·    "
                    self.status.config(text=data[0])
                elif kind == "text":
                    follow = self.view.yview()[1] > .98
                    write(self.view, data[0])
                    if follow:
                        self.view.see("end")
                    self.status.config(text="답변 생성 중…")
                elif kind == "done":
                    answer, truncated, timing = data
                    store_reply(self.db, self.history, self.question, answer, truncated,
                                self.mode == "continue")
                    if self.mode == "chat":
                        self.input.config(state="normal")
                        self.input.delete("1.0", "end")
                        self.input.edit_reset()
                    self.finish()
                    self.refresh()
                    self.status.config(text=self.references + timing.splitlines()[-1])
                    return
                elif kind == "results":
                    self.finish()
                    self.status.config(text=f"검색 결과 {len(data[0])}건", fg=MUTED)
                    self.results(data[0])
                    return
                elif kind == "error":
                    raise RuntimeError(data[0])
        except Exception as error:
            if self.job is process:
                self.finish(stop=True)
                self.render()
            self.show_error(error)
            return
        self.root.after(30, self.poll, process)

    def finish(self, stop=False):
        process, self.job = self.job, None
        if stop and process.is_alive():
            process.terminate()
        self.inbox.close()
        process.join(timeout=.05)
        self.controls(False)
        self.input.focus_set()

    def cancel(self):
        if self.job:
            self.finish(stop=True)
            self.render()
            self.status.config(text="작업을 중지했습니다. 대화 기록은 그대로입니다.", fg=MUTED)

    def close(self):
        if self.job:
            self.finish(stop=True)
        self.root.destroy()

    def show_error(self, error):
        self.status.config(text="작업을 완료하지 못했습니다.", fg=RED)
        messagebox.showerror("Local_AI", str(error) or "작업 프로세스와 연결이 끊겼습니다.",
                             parent=self.root)

    def results(self, rows):
        window = self.popup(f"{self.db.room_title}  ·  검색 결과")
        label(window, self.question, 13, INK, True).pack(anchor="w", padx=18, pady=12)
        view = reader(window)
        if not rows:
            write(view, "이 방에 일치하는 대화가 없습니다.", "user")
        for info, question, answer in rows:
            write(view, info + "\n", "assistant")
            write(view, question + "\n", "user")
            write(view, answer + "\n")

        self.present(window, size=(640, 450))

    def configure(self):
        window = self.popup("모델 및 검색 설정")
        fields = {}
        for key, caption, cast in (("model_name", "LM Studio 모델 ID", str),
                                   ("server_port", "서버 포트", int),
                                   ("temperature", "Temperature  (0 ~ 2)", float),
                                   ("timeout_seconds", "응답 대기 제한 (초)", int),
                                   ("semantic_min_score", "검색 유사도 기준  (-1 ~ 1)", float)):
            label(window, caption, color=MUTED).pack(anchor="w", padx=22, pady=(10, 3))
            field = entry(window)
            field.config(width=35)
            field.insert(0, str(self.settings[key]))
            field.pack(padx=22, ipady=4)
            fields[key] = field, cast
        enabled = tk.BooleanVar(window, self.settings["rag_enabled"])
        tk.Checkbutton(window, text="이전 대화 자동 검색 (RAG)", variable=enabled,
                       bg=BG, fg=INK, selectcolor=PANEL, activebackground=BG,
                       activeforeground=MINT, font=(FONT, 10)).pack(anchor="w", padx=18, pady=12)

        def save():
            try:
                changes = {key: cast(field.get().strip()) for key, (field, cast) in fields.items()}
                self.settings = save_preferences(dict(changes, rag_enabled=enabled.get()))
            except (ValueError, OSError) as error:
                messagebox.showerror("설정 오류", str(error), parent=window)
                return
            window.destroy()
            self.refresh()
            self.status.config(text="저장했습니다. 다음 요청부터 적용됩니다.", fg=MINT)

        button(window, "개인 설정 저장", save, True).pack(fill="x", padx=22, pady=(0, 18))
        self.present(window)
