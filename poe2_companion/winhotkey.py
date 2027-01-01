"""Global hotkey, item copy and the other Windows calls.

One key press does one thing: ask the game to copy the item under the cursor,
then read the clipboard once.
"""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path
from typing import Callable

GAME_TITLE = "Path of Exile 2"
IS_WINDOWS = sys.platform == "win32"

_MODIFIERS = {"alt": 0x0001, "ctrl": 0x0002}


class HotkeyError(Exception):
    pass


def parse_hotkey(text: str) -> tuple[int, int]:
    """'Alt+D' -> (modifier flags, virtual key code)."""
    parts = [part.strip() for part in text.split("+")]
    flags = 0
    for part in parts[:-1]:
        if part.lower() not in _MODIFIERS:
            raise HotkeyError(f"{part or 'That'} can't be used here. Combine Ctrl or Alt with a key.")
        flags |= _MODIFIERS[part.lower()]
    key = parts[-1].upper()
    if len(key) == 1 and (key.isdigit() or "A" <= key <= "Z"):
        if not flags:
            raise HotkeyError("A letter or number needs Ctrl in front, such as Ctrl+D.")
        if flags == 3 and key == "C":
            raise HotkeyError("Ctrl+Alt+C is the game's own copy shortcut. Pick another.")
        if flags == 2 and key == "C":
            raise HotkeyError("Ctrl+C is the normal copy shortcut. Pick another.")
        return flags, ord(key)
    if key.startswith("F") and key[1:].isdigit() and 1 <= int(key[1:]) <= 12:
        return flags, 0x6F + int(key[1:])
    if key == "ESC" and not flags:
        return 0, 0x1B
    raise HotkeyError(f"{text!r} isn't a hotkey I can use. Try Ctrl+D or F6.")


if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _ULONG_PTR = ctypes.c_size_t

    class _KeyInput(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", _ULONG_PTR),
        ]

    class _MouseInput(ctypes.Structure):  # only here to give the union its real size
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", _ULONG_PTR),
        ]

    class _InputUnion(ctypes.Union):
        _fields_ = [("ki", _KeyInput), ("mi", _MouseInput)]

    class _Input(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _InputUnion)]

    _user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(_Input), ctypes.c_int)
    _user32.SendInput.restype = wintypes.UINT
    _user32.GetForegroundWindow.restype = wintypes.HWND
    _user32.FindWindowW.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR)
    _user32.FindWindowW.restype = wintypes.HWND
    _kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.QueryFullProcessImageNameW.argtypes = (
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
    )  # fmt: skip
    _kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    _user32.SetWindowDisplayAffinity.argtypes = (wintypes.HWND, wintypes.DWORD)
    # Styles are 32 bits wide, so the plain versions do.
    _user32.GetWindowLongW.argtypes = (wintypes.HWND, ctypes.c_int)
    _user32.GetWindowLongW.restype = wintypes.LONG
    _user32.SetWindowLongW.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.LONG)
    _user32.SetWindowLongW.restype = wintypes.LONG
    _user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    _user32.PostThreadMessageW.argtypes = (
        wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
    )  # fmt: skip
    _user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
    _user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
    _user32.GetAsyncKeyState.restype = ctypes.c_short
    _user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
    _user32.BringWindowToTop.argtypes = (wintypes.HWND,)
    _user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.c_void_p)
    _user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    _user32.AttachThreadInput.argtypes = (wintypes.DWORD, wintypes.DWORD, wintypes.BOOL)
    class _KeyEvent(ctypes.Structure):
        _fields_ = [
            ("vkCode", wintypes.DWORD),
            ("scanCode", wintypes.DWORD),
            ("flags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", _ULONG_PTR),
        ]

    _LRESULT = ctypes.c_ssize_t
    _KeyboardProc = ctypes.WINFUNCTYPE(
        _LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM
    )
    _user32.SetWindowsHookExW.argtypes = (
        ctypes.c_int, _KeyboardProc, wintypes.HINSTANCE, wintypes.DWORD,
    )  # fmt: skip
    _user32.SetWindowsHookExW.restype = wintypes.HANDLE
    _user32.CallNextHookEx.argtypes = (
        wintypes.HANDLE, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM,
    )  # fmt: skip
    _user32.CallNextHookEx.restype = _LRESULT
    _user32.UnhookWindowsHookEx.argtypes = (wintypes.HANDLE,)
    _kernel32.GetModuleHandleW.argtypes = (wintypes.LPCWSTR,)
    _kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    _user32.GetClientRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
    _user32.ClientToScreen.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.POINT))
    _user32.GetCursorPos.argtypes = (ctypes.POINTER(wintypes.POINT),)



def foreground_window() -> int:
    return int(_user32.GetForegroundWindow() or 0) if IS_WINDOWS else 0


def game_is_focused() -> bool:
    if not IS_WINDOWS:
        return False
    title = ctypes.create_unicode_buffer(256)
    _user32.GetWindowTextW(_user32.GetForegroundWindow(), title, 256)
    return title.value == GAME_TITLE


_held: dict[int, bool] = {}


def _is_down(key: int) -> bool:
    return bool(_user32.GetAsyncKeyState(key) & 0x8000)


def was_pressed(key: int) -> bool:
    """Whether a key or mouse button went down since the last time this was asked.

    A button that is simply still held doesn't count.
    """
    if not IS_WINDOWS:
        return False
    down = _is_down(key)
    pressed = down and not _held.get(key, False)
    _held[key] = down
    return pressed


def is_held(key: int) -> bool:
    return IS_WINDOWS and _is_down(key)


def cursor_position() -> tuple[int, int]:
    """In real screen pixels."""
    if not IS_WINDOWS:
        return 0, 0
    point = wintypes.POINT()
    _user32.GetCursorPos(ctypes.byref(point))
    return point.x, point.y


def _send(*presses: tuple[int, int]) -> bool:
    inputs = (_Input * len(presses))()
    for slot, (key, flags) in zip(inputs, presses):
        slot.type = 1
        slot.u.ki = _KeyInput(key, _user32.MapVirtualKeyW(key, 0), flags, 0, 0)
    return _user32.SendInput(len(inputs), inputs, ctypes.sizeof(_Input)) == len(inputs)


_CTRL, _ALT, _ENTER, _C, _V, _KEY_UP = 0x11, 0x12, 0x0D, 0x43, 0x56, 0x0002
_KEY_GAP = 0.02  # the game misses key releases that arrive instantly


def copy_hovered_item(timeout: float = 0.5, detailed: bool = False) -> bool:
    """Press the game's copy shortcut (Ctrl+C) once. Ctrl+Alt+C is the detailed one.

    Returns True when the clipboard changed.
    """
    if not game_is_focused():
        return False
    before = _user32.GetClipboardSequenceNumber()
    # Don't press Ctrl again when the player is already holding it.
    pressed_ctrl = not _is_down(_CTRL)
    if pressed_ctrl:
        _send((_CTRL, 0))
        time.sleep(_KEY_GAP)
    pressed_alt = detailed and not _is_down(_ALT)
    if pressed_alt:
        _send((_ALT, 0))
        time.sleep(_KEY_GAP)
    _send((_C, 0))
    time.sleep(_KEY_GAP)
    _send((_C, _KEY_UP))
    if pressed_alt:
        time.sleep(_KEY_GAP)
        _send((_ALT, _KEY_UP))
    if pressed_ctrl:
        time.sleep(_KEY_GAP)
        _send((_CTRL, _KEY_UP))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if _user32.GetClipboardSequenceNumber() != before:
            time.sleep(0.03)  # let the game finish writing
            return True
        time.sleep(0.01)
    return False


def send_chat_command() -> bool:
    """Open the chat, paste what's on the clipboard and send it."""
    if not game_is_focused():
        return False
    release_held_keys()  # Ctrl with Enter would start a whisper
    for presses in (
        ((_ENTER, 0),), ((_ENTER, _KEY_UP),), ((_CTRL, 0),), ((_V, 0),), ((_V, _KEY_UP),), ((_CTRL, _KEY_UP),),
        ((_ENTER, 0),), ((_ENTER, _KEY_UP),),
    ):  # fmt: skip
        if not _send(*presses):
            return False
        time.sleep(_KEY_GAP)
    return True


def release_held_keys() -> None:
    """Tell the game Ctrl and Alt are up before it loses focus.

    Otherwise the real release goes to the overlay, and the game goes on
    behaving as if the key were held, which leaves item tooltips stuck.
    """
    if not IS_WINDOWS:
        return
    held = [key for key in (_CTRL, _ALT) if _is_down(key)]
    for key in held:
        _send((key, _KEY_UP))
    if held:
        time.sleep(_KEY_GAP * 2)


def take_focus(window: int) -> bool:
    """Bring a window to the front and give it the keyboard."""
    if not IS_WINDOWS or not window:
        return False
    current = foreground_window()
    if current == window:
        return True
    _user32.SetForegroundWindow(window)
    if foreground_window() == window:
        return True
    # Windows can refuse. Sharing input state with the front window allows it.
    ours = _kernel32.GetCurrentThreadId()
    theirs = _user32.GetWindowThreadProcessId(current, None)
    if theirs and theirs != ours and _user32.AttachThreadInput(ours, theirs, True):
        try:
            _user32.BringWindowToTop(window)
            _user32.SetForegroundWindow(window)
        finally:
            _user32.AttachThreadInput(ours, theirs, False)
    return foreground_window() == window


def game_window() -> int:
    """The game's window, in front or not. 0 when it isn't running."""
    return (_user32.FindWindowW(None, GAME_TITLE) or 0) if IS_WINDOWS else 0


def keep_in_background(window: int) -> bool:
    """No taskbar button and never in front, while OBS can still list the window."""
    if not IS_WINDOWS:
        return True
    extended, no_activate = -20, 0x08000000  # GWL_EXSTYLE, WS_EX_NOACTIVATE
    _user32.SetWindowLongW(window, extended, _user32.GetWindowLongW(window, extended) | no_activate)
    return bool(_user32.GetWindowLongW(window, extended) & no_activate)


def game_folder() -> Path | None:
    """Where the running game is installed."""
    if not IS_WINDOWS:
        return None
    window, process = game_window(), wintypes.DWORD()
    if not window:
        return None
    _user32.GetWindowThreadProcessId(window, ctypes.byref(process))
    handle = _kernel32.OpenProcess(0x1000, False, process.value)  # may only ask for its name
    if not handle:
        return None
    try:
        path, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        if not _kernel32.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size)):
            return None
        return Path(path.value).parent
    finally:
        _kernel32.CloseHandle(handle)


def client_area(window: int) -> tuple[int, int, int, int] | None:
    """Left, top, width and height of a window's contents, in screen pixels."""
    if not IS_WINDOWS or not window:
        return None
    size, corner = wintypes.RECT(), wintypes.POINT(0, 0)
    if not _user32.GetClientRect(window, ctypes.byref(size)):
        return None
    if not _user32.ClientToScreen(window, ctypes.byref(corner)):
        return None
    if size.right < 200 or size.bottom < 200:
        return None  # minimized
    return corner.x, corner.y, size.right, size.bottom


def set_captured(window: int, captured: bool) -> bool:
    """Choose whether streams, recordings and screenshots include a window."""
    if not IS_WINDOWS:
        return True
    everywhere, only_on_the_monitor = 0x00, 0x11  # WDA_NONE, WDA_EXCLUDEFROMCAPTURE
    return bool(_user32.SetWindowDisplayAffinity(window, everywhere if captured else only_on_the_monitor))


_KEY_MESSAGES_DOWN = (0x0100, 0x0104)  # WM_KEYDOWN, WM_SYSKEYDOWN
_INJECTED = 0x10


class GlobalHotkey:
    """Runs callback (on the keyboard's thread) each time the hotkey is pressed.

    The key is taken before any program sees it, from the first press until
    it's let go. A registered Windows hotkey isn't enough: once Ctrl comes up,
    a D that is still held repeats as a plain D and walks the character away.

    Pass when to limit it, for example to the game being in front, so the same
    shortcut keeps working in every other program.
    """

    def __init__(
        self,
        hotkey: str,
        callback: Callable[[], None],
        when: Callable[[], bool] = lambda: True,
    ):
        self.flags, self.key = parse_hotkey(hotkey)
        self.hotkey = hotkey
        self.callback = callback
        self.when = when
        self._taking = False  # the key is down and being kept from other programs

    def start(self) -> None:
        if not IS_WINDOWS:
            raise HotkeyError("The in-game hotkey only works on Windows.")
        _keyboard.add(self)

    @property
    def is_held(self) -> bool:
        """The key hasn't been let go yet, so stopping now would let it through."""
        return self._taking

    def _handle(self, key: int, is_down: bool) -> bool:
        """Returns True to keep this key press from every other program."""
        if key != self.key:
            return False
        if self._taking:
            if not is_down:
                self._taking = False
            return True  # repeats and the release, even after Ctrl comes up
        if not is_down:
            return False
        held = (1 if _is_down(_ALT) else 0) | (2 if _is_down(_CTRL) else 0)
        if held != self.flags or not self.when():
            return False
        self._taking = True
        self.callback()  # only queues work, so the keyboard never waits
        return True

    def stop(self) -> None:
        _keyboard.remove(self)


class _Keyboard:
    """Listens to the keyboard once, for all hotkeys together.

    Every key press waits for each listener before the game gets it, so there
    should only be one.
    """

    def __init__(self):
        self.hotkeys: tuple[GlobalHotkey, ...] = ()  # replaced, never changed in place
        self._lock = threading.Lock()
        self._thread_id = 0
        self._error = ""

    def add(self, hotkey: GlobalHotkey) -> None:
        with self._lock:
            if not self._thread_id:
                self._start()
            self.hotkeys += (hotkey,)

    def remove(self, hotkey: GlobalHotkey) -> None:
        with self._lock:
            self.hotkeys = tuple(other for other in self.hotkeys if other is not hotkey)
            if not self.hotkeys and self._thread_id:
                _user32.PostThreadMessageW(self._thread_id, 0x0012, 0, 0)  # WM_QUIT
                self._thread.join(2)
                self._thread_id = 0

    def _start(self) -> None:
        self._error = ""
        ready = threading.Event()
        self._thread = threading.Thread(target=self._listen, args=(ready,), name="keyboard", daemon=True)
        self._thread.start()
        ready.wait(3)
        if self._error:
            self._thread_id = 0
            raise HotkeyError(self._error)

    def handle(self, key: int, is_down: bool) -> bool:
        """Returns True to keep this key press from every other program."""
        for hotkey in self.hotkeys:
            if hotkey._handle(key, is_down):
                return True
        return False

    def _listen(self, ready: threading.Event) -> None:
        self._thread_id = _kernel32.GetCurrentThreadId()

        def on_key(code, message, details):
            if code == 0:
                event = ctypes.cast(details, ctypes.POINTER(_KeyEvent)).contents
                # Ignore key presses made by programs, including our own copy.
                if not event.flags & _INJECTED and self.handle(event.vkCode, message in _KEY_MESSAGES_DOWN):
                    return 1
            return _user32.CallNextHookEx(None, code, message, details)

        procedure = _KeyboardProc(on_key)  # must stay referenced while in use
        hook = _user32.SetWindowsHookExW(13, procedure, _kernel32.GetModuleHandleW(None), 0)
        if not hook:
            self._error = "Windows didn't allow the hotkey. Restart the app and try again."
            ready.set()
            return
        message = wintypes.MSG()
        _user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)  # so it can be told to stop
        ready.set()
        while _user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            pass
        _user32.UnhookWindowsHookEx(hook)


_keyboard = _Keyboard()
