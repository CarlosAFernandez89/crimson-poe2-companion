"""Checks what the game receives, using a stand-in for the Windows calls.

Run with:  python -m unittest discover tests
"""

import ctypes
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock

SOURCE = Path(__file__).resolve().parent.parent / "poe2_companion" / "winhotkey.py"
CTRL, ALT, C, D, UP = 0x11, 0x12, 0x43, 0x44, 0x0002
GAME, EDITOR, OVERLAY = 100, 200, 300


class Call:
    """A Windows function. Accepts argtypes and restype like the real ones."""

    def __init__(self, action):
        self.action = action

    def __call__(self, *args):
        return self.action(*args)


class FakeWindows:
    def __init__(self):
        self.now, self.log = 0.0, []  # log of (time, key, is_release, front window)
        self.down, self.front = set(), GAME
        self.clipboard, self.item_hovered = 1, True
        self.refuse_focus = False
        self.styles: dict[int, int] = {}

    def __getattr__(self, name):
        action = getattr(FakeWindows, "do_" + name, None)
        call = Call((lambda *a: action(self, *a)) if action else (lambda *_a: 1))
        setattr(self, name, call)
        return call

    def do_GetForegroundWindow(self):
        return self.front

    def do_GetWindowTextW(self, window, buffer, _size):
        buffer.value = "Path of Exile 2" if window == GAME else "Something else"

    def do_GetAsyncKeyState(self, key):
        return -32768 if key in self.down else 0

    def do_SendInput(self, count, inputs, _size):
        for index in range(count):
            key = inputs[index].u.ki
            release = bool(key.dwFlags & UP)
            self.log.append((self.now, key.wVk, release, self.front))
            (self.down.discard if release else self.down.add)(key.wVk)
            if key.wVk == C and not release and CTRL in self.down and self.item_hovered:
                self.clipboard += 1
        return count

    def do_GetClipboardSequenceNumber(self):
        return self.clipboard

    def do_SetForegroundWindow(self, window):
        if not self.refuse_focus:
            self.front = window

    def do_AttachThreadInput(self, _a, _b, attach):
        self.refuse_focus = self.refuse_focus and not attach
        return 1

    def do_GetWindowThreadProcessId(self, _window, _process):
        return 77

    def do_GetClientRect(self, _window, rect):
        rect._obj.right, rect._obj.bottom = 1600, 900
        return 1

    def do_FindWindowW(self, _kind, title):
        return GAME if title == "Path of Exile 2" else None

    def do_GetWindowLongW(self, window, _which):
        return self.styles.get(window, 0x80000)

    def do_SetWindowLongW(self, window, _which, style):
        self.styles[window] = style
        return 1

    def do_ClientToScreen(self, _window, point):
        point._obj.x, point._obj.y = 1930, 40
        return 1


class KeyTests(unittest.TestCase):
    def setUp(self):
        self.windows = windows = FakeWindows()
        patches = [
            mock.patch.object(sys, "platform", "win32"),
            mock.patch.object(ctypes, "WinDLL", lambda *_a, **_k: windows, create=True),
            mock.patch.object(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE, create=True),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        spec = importlib.util.spec_from_file_location("winhotkey_under_test", SOURCE)
        self.keys = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = self.keys
        self.addCleanup(sys.modules.pop, spec.name)
        spec.loader.exec_module(self.keys)

        def sleep(seconds):
            windows.now += seconds

        self.keys.time = mock.Mock(sleep=sleep, monotonic=lambda: windows.now)

    def test_the_window_for_obs(self):
        self.assertEqual(self.keys.game_window(), GAME)
        self.assertTrue(self.keys.keep_in_background(OVERLAY))
        self.assertEqual(self.windows.styles[OVERLAY], 0x08080000)  # its other styles stay

    def assert_nothing_stuck(self):
        """Every key the game saw go down also came up, while it was in front."""
        held = set()
        for _time, key, release, front in self.windows.log:
            self.assertEqual(front, GAME)
            (held.discard if release else held.add)(key)
        self.assertEqual(held, set())

    def test_a_press_counts_once(self):
        answers = []
        for down in (False, True, True, False, True):
            (self.windows.down.add if down else self.windows.down.discard)(D)
            answers.append(self.keys.was_pressed(D))
        self.assertEqual(answers, [False, True, False, False, True])

    def test_hiding_from_streams(self):
        asked = []
        self.windows.SetWindowDisplayAffinity = Call(lambda *args: asked.append(args) or 1)
        self.assertTrue(self.keys.set_captured(OVERLAY, False))
        self.assertTrue(self.keys.set_captured(OVERLAY, True))
        self.assertEqual(asked, [(OVERLAY, 0x11), (OVERLAY, 0)])

    def test_the_detailed_copy_holds_alt(self):
        self.windows.down = {CTRL}
        self.assertTrue(self.keys.copy_hovered_item(detailed=True))
        self.assertEqual([entry[1:3] for entry in self.windows.log], [(ALT, False), (C, False), (C, True), (ALT, True)])

    def test_ctrl_d_leaves_no_key_held_in_the_game(self):
        self.windows.down = {CTRL}  # the player is still holding it
        self.assertTrue(self.keys.copy_hovered_item())
        self.assertEqual([entry[1] for entry in self.windows.log], [C, C])
        self.keys.release_held_keys()
        released = self.windows.now
        self.assertTrue(self.keys.take_focus(OVERLAY))
        self.assertEqual(self.windows.log[-1][1:], (CTRL, True, GAME))
        self.assertGreaterEqual(released - self.windows.log[-1][0], 0.03)
        self.assert_nothing_stuck()

    def test_function_key_presses_and_releases_ctrl_slowly(self):
        self.assertTrue(self.keys.copy_hovered_item())
        self.assert_nothing_stuck()
        times = [entry[0] for entry in self.windows.log]
        self.assertEqual(len(times), 4)
        self.assertTrue(all(b - a >= 0.015 for a, b in zip(times, times[1:])))

    def test_alt_is_never_pressed_but_is_released(self):
        self.windows.down = {ALT}
        self.keys.copy_hovered_item()
        self.assertNotIn(ALT, [key for _t, key, release, _f in self.windows.log if not release])
        self.keys.release_held_keys()
        self.assertNotIn(ALT, self.windows.down)

    def test_nothing_hovered_or_game_not_in_front(self):
        self.windows.item_hovered = False
        self.assertFalse(self.keys.copy_hovered_item())
        self.windows.front, self.windows.log = EDITOR, []
        self.assertFalse(self.keys.copy_hovered_item())
        self.assertEqual(self.windows.log, [])

    def test_focus_works_when_windows_refuses_at_first(self):
        self.windows.refuse_focus = True
        self.assertTrue(self.keys.take_focus(OVERLAY))

    def test_hotkey_is_free_outside_the_game(self):
        hotkey = self.keys.GlobalHotkey("Ctrl+D", lambda: None, when=self.keys.game_is_focused)
        self.windows.down, self.windows.front = {CTRL}, EDITOR
        self.assertFalse(hotkey._handle(D, True))

    def test_d_never_reaches_the_game_even_after_ctrl_comes_up(self):
        presses = []
        hotkey = self.keys.GlobalHotkey("Ctrl+D", lambda: presses.append(1), when=self.keys.game_is_focused)
        self.windows.down = {CTRL}
        self.assertTrue(hotkey._handle(D, True))
        self.windows.down = set()  # Ctrl released first, D still held and repeating
        self.assertTrue(hotkey._handle(D, True))
        self.windows.front = OVERLAY
        self.assertTrue(hotkey._handle(D, True))
        self.assertTrue(hotkey.is_held)
        self.assertTrue(hotkey._handle(D, False))
        self.assertFalse(hotkey.is_held)
        self.assertEqual(presses, [1])
        self.windows.front = GAME  # walking right with a plain D still works
        self.assertFalse(hotkey._handle(D, True))
        self.assertFalse(hotkey._handle(D, False))

    def test_other_shortcuts_with_d_are_left_alone(self):
        hotkey = self.keys.GlobalHotkey("Ctrl+D", self.fail)
        self.windows.down = {CTRL, ALT}
        self.assertFalse(hotkey._handle(D, True))
        self.assertFalse(hotkey._handle(C, True))

    def test_one_listener_serves_every_hotkey(self):
        presses = []
        keyboard = self.keys._Keyboard()
        price, guide = (
            self.keys.GlobalHotkey(keys, lambda keys=keys: presses.append(keys)) for keys in ("Ctrl+D", "Alt+C")
        )
        keyboard.hotkeys = (price, guide)
        self.windows.down = {ALT}
        self.assertFalse(keyboard.handle(D, True))
        self.assertTrue(keyboard.handle(C, True))
        self.windows.down = {CTRL}
        self.assertTrue(keyboard.handle(D, True))
        self.assertTrue(keyboard.handle(C, False))
        self.assertTrue(keyboard.handle(D, False))
        self.assertEqual(presses, ["Alt+C", "Ctrl+D"])
        keyboard.remove(price)
        self.assertEqual(keyboard.hotkeys, (guide,))

    def test_a_chat_command_is_opened_pasted_and_sent(self):
        enter, v = 0x0D, 0x56
        self.windows.down = {CTRL}  # held for the hotkey, and Ctrl+Enter would start a whisper
        self.assertTrue(self.keys.send_chat_command())
        self.assertEqual([(key, release) for _at, key, release, _front in self.windows.log], [
            (CTRL, True), (enter, False), (enter, True), (CTRL, False), (v, False), (v, True), (CTRL, True),
            (enter, False), (enter, True),
        ])  # fmt: skip
        self.windows.front = EDITOR
        self.windows.log.clear()
        self.assertFalse(self.keys.send_chat_command())
        self.assertEqual(self.windows.log, [])

    def test_covers_only_the_game(self):
        self.assertEqual(self.keys.client_area(GAME), (1930, 40, 1600, 900))
        self.assertIsNone(self.keys.client_area(0))


if __name__ == "__main__":
    unittest.main()
