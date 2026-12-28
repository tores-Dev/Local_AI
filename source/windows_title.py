"""대화방 제목 한 줄만 Windows Rich Edit에서 입력합니다. 한글 조합은 OS가 처리합니다."""
import ctypes as c
from ctypes import wintypes as w
import tkinter as tk

user = c.WinDLL("user32", use_last_error=True)
controls = c.WinDLL("comctl32", use_last_error=True)
rich_edit = c.WinDLL("msftedit.dll")
ptr, uint, result = c.c_void_p, w.UINT, c.c_ssize_t
subclass = c.WINFUNCTYPE(result, w.HWND, uint, w.WPARAM, w.LPARAM, c.c_size_t, c.c_size_t)


def api(lib, name, returns, *args):
    function = getattr(lib, name)
    function.restype, function.argtypes = returns, args
    return function


create = api(user, "CreateWindowExW", w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR,
             w.DWORD, c.c_int, c.c_int, c.c_int, c.c_int, w.HWND, ptr, ptr, ptr)
send = api(user, "SendMessageW", result, w.HWND, uint, w.WPARAM, w.LPARAM)
focus = api(user, "SetFocus", w.HWND, w.HWND)
move = api(user, "MoveWindow", w.BOOL, w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.BOOL)
read = api(user, "GetWindowTextW", c.c_int, w.HWND, w.LPWSTR, c.c_int)
install = api(controls, "SetWindowSubclass", w.BOOL, w.HWND, subclass, c.c_size_t, c.c_size_t)
remove = api(controls, "RemoveWindowSubclass", w.BOOL, w.HWND, subclass, c.c_size_t)
forward = api(controls, "DefSubclassProc", result, w.HWND, uint, w.WPARAM, w.LPARAM)


class CharFormat(c.Structure):
    _fields_ = [("size", w.UINT), ("mask", w.DWORD), ("effects", w.DWORD),
                ("height", w.LONG), ("offset", w.LONG), ("color", w.DWORD),
                ("charset", c.c_byte), ("pitch", c.c_byte), ("face", c.c_wchar * 32)]


class TitleField(tk.Frame):
    def __init__(self, parent, title, accept):
        scale = parent.winfo_fpixels("1i") / 96
        super().__init__(parent, width=round(312*scale), height=round(38*scale), bg="#1d2835")
        # WS_CHILD | WS_VISIBLE | ES_AUTOHSCROLL. 한 줄의 일반 텍스트만 받습니다.
        self.handle = create(0, "RICHEDIT50W", "", 0x50000080, 0, 0, 1, 1,
                             self.winfo_id(), None, None, None)
        if not self.handle:
            self.destroy()
            raise c.WinError()
        send(self.handle, 0x459, 1, 0)  # EM_SETTEXTMODE / TM_PLAINTEXT
        send(self.handle, 0x443, 0, 0x35281D)  # EM_SETBKGNDCOLOR, BGR
        fmt = CharFormat(size=c.sizeof(CharFormat), mask=0xE0000000,
                         height=240, color=0xFAF3ED, face="Malgun Gothic")
        send(self.handle, 0x444, 0, c.addressof(fmt))  # EM_SETCHARFORMAT
        initial = c.create_unicode_buffer(title)
        send(self.handle, 0x000C, 0, c.addressof(initial))  # WM_SETTEXT
        send(self.handle, 0x00B1, 0, -1)  # EM_SETSEL
        self.bind("<Configure>", lambda e: move(self.handle, 7, 6, max(1, e.width-14),
                                                  max(1, e.height-8), True))
        self.composing = False

        self._accept = accept
        self._pending = None
        self._closed = False
        self._timer = None
        self._focus_timer = None

        # Windows 콜백 안에서는 after_idle을 포함한 Tk 호출을 하지 않습니다.
        # 입력창을 닫는 작업은 미리 등록한 Tk 타이머만 처리합니다.
        @subclass
        def handle_key(hwnd, message, key, data, identity, context):
            if message == 0x0082:  # WM_NCDESTROY
                self._closed = True
                remove(hwnd, self.callback, identity)
            elif message in (0x010D, 0x010E):  # WM_IME_STARTCOMPOSITION / END
                self.composing = message == 0x010D
            elif message == 0x0102 and key in (13, 27) and not self.composing:  # WM_CHAR
                # 한 번의 키 입력만 보관합니다. bit 30은 길게 누른 키의 반복입니다.
                if not self._closed and self._pending is None and not (data & (1 << 30)):
                    self._pending = key
                return 0
            return forward(hwnd, message, key, data)

        self.callback = handle_key  # 자식 창이 살아 있는 동안 콜백을 유지합니다.
        if not install(self.handle, self.callback, 1, 0):
            self.destroy()
            raise OSError("제목 입력창을 초기화하지 못했습니다.")

        self._timer = self.after(20, self._dispatch)

    def _dispatch(self):
        self._timer = None
        if self._closed:
            return
        key, self._pending = self._pending, None
        try:
            if key == 13:
                self._accept()  # 저장 버튼과 같은 함수
            elif key == 27:
                self.master.destroy()
        finally:
            # 이름 검증에 실패하면 창이 남아 있으므로 다시 입력할 수 있습니다.
            if not self._closed:
                self._timer = self.after(20, self._dispatch)

    def destroy(self):
        self._closed = True
        self._pending = None
        for timer in (getattr(self, "_timer", None), getattr(self, "_focus_timer", None)):
            if timer is not None:
                self.after_cancel(timer)
        super().destroy()

    def focus_set(self):
        super().focus_set()
        if self._focus_timer is None:
            self._focus_timer = self.after_idle(self._focus_editor)

    def _focus_editor(self):
        self._focus_timer = None
        if not self._closed:
            focus(self.handle)

    def value(self):
        # 80자 초과 입력은 기존 validate_title에서 거부합니다. 보조 평면 문자도 고려합니다.
        buffer = c.create_unicode_buffer(164)
        read(self.handle, buffer, len(buffer))
        return buffer.value
