"""Windows에서 더블 클릭하면 프로젝트 가상 환경으로 시작합니다."""
import multiprocessing
import subprocess
import sys
from pathlib import Path


def launch():
    script = Path(__file__).resolve()
    environment = script.parent / ".venv"
    pythonw = environment / "Scripts" / "pythonw.exe"
    if pythonw.exists() and Path(sys.prefix).resolve() != environment.resolve():
        subprocess.Popen([str(pythonw), str(script)], cwd=script.parent)
        return

    import tkinter as tk
    from source.desktop import Desktop

    root = tk.Tk()
    app = Desktop(root)
    root.report_callback_exception = lambda kind, error, trace: app.show_error(error)
    root.mainloop()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    try:
        launch()
    except Exception as error:
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(
                0, f"{error}\n\nPython 3.11, Tkinter, .venv와 설정 파일을 확인하세요.",
                "Local_AI 시작 오류", 16)
        else:
            raise
