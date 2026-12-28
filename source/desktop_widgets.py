"""데스크톱 공통 색상과 Tk 위젯 생성 함수입니다."""

import tkinter as tk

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
