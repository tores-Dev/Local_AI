"""대화방 관리, 검색 결과, 설정에 쓰는 팝업 창입니다."""

import sys
import tkinter as tk
from tkinter import messagebox

from .desktop_widgets import (
    BG, FONT, INK, LINE, MINT, MUTED, PANEL, RED, button, entry, label, reader, write,
)
from .settings_manager import save_preferences


def _popup(root, title):
    window = tk.Toplevel(root, bg=BG)
    window.withdraw()
    window.title(title)
    window.transient(root)
    window.bind("<Escape>", lambda event: window.destroy())
    return window


def _present(window, *, size=None, focus=None):
    root = window.master
    # 창을 보이기 전에 실제 배치 크기와 부모 창의 화면 좌표를 계산합니다.
    window.update_idletasks()
    width, height = size or (window.winfo_reqwidth(), window.winfo_reqheight())
    x = root.winfo_rootx() + (root.winfo_width() - width) // 2
    y = root.winfo_rooty() + (root.winfo_height() - height) // 2
    window.geometry(f"{width}x{height}+{x}+{y}")
    window.deiconify()
    window.wait_visibility()
    window.grab_set()
    (focus or window).focus_set()


def edit_title(root, on_accept, *, current_title=None, return_focus=None):
    rename = current_title is not None
    window = _popup(root, "이름 변경" if rename else "새 대화")
    label(window, "대화방 이름", 11, INK, True).pack(anchor="w", padx=20, pady=(18, 8))

    def accept(event=None):
        name = read_name().strip()
        try:
            on_accept(name)
        except ValueError as error:
            error_label.config(text=str(error), fg=RED)
            return "break"
        window.destroy()
        (return_focus or root).focus_set()
        return "break"

    title = current_title or ""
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
    _present(window, focus=field)


def manage_room(root, title, pair_count, on_remove):
    window = _popup(root, "대화방 관리")
    label(window, title, 13, INK, True, wraplength=340).pack(
        anchor="w", padx=22, pady=(18, 4))
    label(window, f"대화 {pair_count}쌍", 10, MUTED).pack(anchor="w", padx=22)

    def remove(permanent):
        if permanent and not messagebox.askyesno(
                "대화방 삭제 확인",
                f"‘{title}’의 문답 {pair_count}쌍과 검색 캐시를 "
                "삭제할까요?\n이 작업은 되돌릴 수 없습니다.\n기존 JSON과 백업 파일은 남습니다.",
                default=messagebox.NO, icon="warning", parent=window):
            return
        try:
            on_remove(permanent)
        except Exception as error:
            messagebox.showerror("대화방 관리", str(error), parent=window)
            return
        window.destroy()

    button(window, "목록에서만 숨기기", lambda: remove(False), True).pack(
        fill="x", padx=22, pady=(18, 4))
    label(window, "기록을 보관하고 나중에 다시 열 수 있습니다.", 10, MUTED).pack(padx=22)
    danger = button(window, "대화방과 기록 삭제", lambda: remove(True))
    danger.config(fg=RED)
    danger.pack(fill="x", padx=22, pady=(18, 4))
    label(window, "이 방의 문답과 임베딩 캐시를 삭제합니다.", 10, MUTED).pack(padx=22)
    button(window, "취소", window.destroy).pack(anchor="e", padx=22, pady=16)
    _present(window)


def show_hidden(root, rooms, on_restore, *, return_focus=None):
    window = _popup(root, "숨긴 대화방")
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
                on_restore(rooms[selected[0]][0])
                window.destroy()
                (return_focus or root).focus_set()

        choices.bind("<Double-Button-1>", restore)
        choices.bind("<Return>", restore)
        button(window, "복원하고 열기", restore, True).pack(side="right", padx=18, pady=14)
    button(window, "닫기", window.destroy).pack(side="left", padx=18, pady=14)
    _present(window)


def show_results(root, title, query, rows):
    window = _popup(root, f"{title}  ·  검색 결과")
    label(window, query, 13, INK, True).pack(anchor="w", padx=18, pady=12)
    view = reader(window)
    if not rows:
        write(view, "이 방에 일치하는 대화가 없습니다.", "user")
    for info, question, answer in rows:
        write(view, info + "\n", "assistant")
        write(view, question + "\n", "user")
        write(view, answer + "\n")

    _present(window, size=(640, 450))


def edit_preferences(root, settings, on_saved):
    window = _popup(root, "모델 및 검색 설정")
    fields = {}
    for key, caption, cast in (
        ("model_name", "LM Studio 모델 ID", str),
        ("server_port", "서버 포트", int),
        ("temperature", "Temperature  (0 ~ 2)", float),
        ("timeout_seconds", "응답 대기 제한 (초)", int),
        ("semantic_min_score", "검색 유사도 기준  (-1 ~ 1)", float),
    ):
        label(window, caption, color=MUTED).pack(anchor="w", padx=22, pady=(10, 3))
        field = entry(window)
        field.config(width=35)
        field.insert(0, str(settings[key]))
        field.pack(padx=22, ipady=4)
        fields[key] = field, cast
    enabled = tk.BooleanVar(window, settings["rag_enabled"])
    tk.Checkbutton(window, text="이전 대화 자동 검색 (RAG)", variable=enabled,
                   bg=BG, fg=INK, selectcolor=PANEL, activebackground=BG,
                   activeforeground=MINT, font=(FONT, 10)).pack(anchor="w", padx=18, pady=12)

    def save():
        try:
            changes = {key: cast(field.get().strip()) for key, (field, cast) in fields.items()}
            updated = save_preferences(dict(changes, rag_enabled=enabled.get()))
        except (ValueError, OSError) as error:
            messagebox.showerror("설정 오류", str(error), parent=window)
            return
        window.destroy()
        on_saved(updated)

    button(window, "개인 설정 저장", save, True).pack(fill="x", padx=22, pady=(0, 18))
    _present(window)
