"""Local_AI 메인 창과 작업 프로세스 관리. 기록은 메인 프로세스에서만 저장합니다."""

import multiprocessing
import tkinter as tk
from tkinter import messagebox

from . import desktop_dialogs as dialogs
from .chat_session import open_session
from .desktop_engine import run_job
from .desktop_widgets import (
    BG, FONT, INK, LINE, MINT, MUTED, PANEL, RED, SIDE, button, entry, label, reader, write,
)
from .history_manager import can_continue, store_reply
from .settings_manager import load_settings


class Desktop:
    def __init__(self, root):
        self.root = root
        self.job = None
        self.drafts = {}
        self.settings = load_settings()
        self.db, self.history = open_session()
        root.title("Local_AI   ·   코딩 도우미")
        root.geometry(f"{min(1120, root.winfo_screenwidth()-50)}x"
                      f"{min(760, root.winfo_screenheight()-100)}")
        root.minsize(800, 520)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Escape>", lambda event: self.cancel())

        self.build_sidebar()
        main = tk.Frame(root, bg=BG)
        main.pack(fill="both", expand=True, padx=19, pady=13)
        self.build_header(main)
        self.build_composer(main)
        self.build_conversation(main)
        self.refresh()
        self.input.focus_set()

    def build_sidebar(self):
        sidebar = tk.Frame(self.root, bg=SIDE, width=222)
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

    def build_header(self, main):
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

    def build_composer(self, main):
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

    def build_conversation(self, main):
        body = tk.Frame(main, bg=BG)
        body.pack(fill="both", expand=True, pady=(10, 0))
        self.view = reader(body)
        self.welcome = tk.Frame(body, bg=BG)
        label(self.welcome, "어떤 코드를 함께 살펴볼까요?", 16, INK, True).pack(pady=12)
        for text in ("파이썬 이진 탐색을 예제로 설명해 주세요.", "이 코드에서 오류를 찾아 주세요.\n"):
            button(self.welcome, text.strip(), lambda t=text: self.suggest(t)).pack(fill="x", pady=3)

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
        self.more.config(state=state if can_continue(self.history) else "disabled")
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

    def new_room(self, rename=False):
        def save_title(name):
            if rename:
                self.db.rename_room(name)
                self.refresh()
            else:
                self.open_room(new_title=name)

        dialogs.edit_title(
            self.root, save_title, current_title=self.db.room_title if rename else None,
            return_focus=self.input,
        )

    def manage_room(self):
        dialogs.manage_room(
            self.root, self.db.room_title, len(self.history) // 2, self.remove_room,
        )

    def remove_room(self, permanent):
        old_room = self.db.room_id
        history = self.db.remove_current_room(delete_history=permanent)
        if permanent:
            self.drafts.pop(old_room, None)
            message = "대화방과 기록을 삭제했습니다."
        else:
            self.drafts[old_room] = self.input.get("1.0", "end-1c")
            message = "목록에서 숨겼습니다. ‘숨긴 대화방’에서 복원할 수 있습니다."
        self.display_room(history)
        self.status.config(text=message)

    def show_hidden(self):
        dialogs.show_hidden(
            self.root, self.db.list_rooms(hidden=True),
            lambda number: self.open_room(room_id=number), return_focus=self.input,
        )

    def configure(self):
        def apply_settings(settings):
            self.settings = settings
            self.refresh()
            self.status.config(text="저장했습니다. 다음 요청부터 적용됩니다.", fg=MINT)

        dialogs.edit_preferences(self.root, self.settings, apply_settings)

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
                    self.complete_answer(*data)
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

    def complete_answer(self, answer, truncated, timing):
        """저장이 끝난 뒤에만 새 질문의 초안을 지웁니다."""
        store_reply(
            self.db, self.history, self.question, answer, truncated,
            continuing=self.mode == "continue",
        )
        if self.mode == "chat":
            self.input.config(state="normal")
            self.input.delete("1.0", "end")
            self.input.edit_reset()
        self.finish()
        self.refresh()
        self.status.config(text=self.references + timing.splitlines()[-1])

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
        dialogs.show_results(self.root, self.db.room_title, self.question, rows)
