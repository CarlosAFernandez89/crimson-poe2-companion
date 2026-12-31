"""The window OBS shows on top of the game."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QWidget  # noqa: E402

from poe2_companion import settings, stream_window  # noqa: E402
from poe2_companion.panels import OVER_THE_GAME  # noqa: E402

app = QApplication.instance() or QApplication([])


def box(kind, color: str, x: int, y: int, parent=None) -> QWidget:
    window = QLabel("", parent, kind)
    window.setStyleSheet(f"background: {color};")
    window.setGeometry(x, y, 50, 40)
    window.show()
    return window


class StreamWindow(unittest.TestCase):
    def setUp(self):
        self.area = (100, 50, 800, 600)
        for name, stand_in in (("game_window", lambda: 1), ("client_area", lambda _window: self.area),
                               ("on_screen", lambda area: (None, QRectF(*area)))):  # fmt: skip
            patch = mock.patch.object(stream_window, name, stand_in)
            patch.start()
            self.addCleanup(patch.stop)
        self.window = stream_window.StreamWindow(settings.Settings())
        self.addCleanup(self.window.stop)
        self.opened = []
        self.addCleanup(lambda: [window.close() for window in self.opened])

    def open(self, *args) -> QWidget:
        self.opened.append(box(*args))
        return self.opened[-1]

    def color(self, x: int, y: int) -> tuple[str, int]:
        pixel = self.window.picture().pixelColor(x, y)
        return pixel.name(), pixel.alpha()

    def test_obs_can_list_it(self):
        kind = self.window.windowType()
        self.assertEqual(kind, Qt.WindowType.Window)  # OBS skips tool windows
        self.assertEqual(self.window.windowTitle(), stream_window.TITLE)
        self.assertTrue(self.window.windowFlags() & Qt.WindowType.WindowStaysOnBottomHint)

    def test_same_place_and_see_through_elsewhere(self):
        self.open(OVER_THE_GAME, "#ff0000", 300, 250)
        self.window.look()
        self.assertEqual(self.window.geometry().getRect(), self.area)
        self.assertEqual(self.color(210, 210), ("#ff0000", 255))
        self.assertEqual(self.color(500, 500)[1], 0)

    def test_follows_the_game_and_keeps_its_size_without_it(self):
        self.window.look()
        self.area = (0, 0, 640, 480)
        self.window.look()
        self.assertEqual(self.window.geometry().getRect(), (0, 0, 640, 480))
        self.area = None
        self.window.look()
        self.assertEqual(self.window.geometry().getRect(), (0, 0, 640, 480))

    def test_leaves_out_normal_windows_and_their_lists(self):
        plain = self.open(Qt.WindowType.Window, "#00ffff", 200, 150)
        self.open(Qt.WindowType.Popup, "#ffff00", 260, 150, plain)
        self.window.look()
        self.assertEqual(self.window.copies, [])

    def test_leaves_out_private_windows(self):
        self.open(OVER_THE_GAME, "#ff0000", 300, 250).setProperty("private", True)
        self.window.look()
        self.assertEqual(self.window.copies, [])

    def test_a_closed_window_goes_away(self):
        shown = self.open(OVER_THE_GAME, "#ff0000", 300, 250)
        self.window.look()
        shown.hide()
        self.window.look()
        self.assertEqual(self.color(210, 210)[1], 0)

    def test_green_background_only_with_the_game(self):
        self.window.settings.stream_solid = True
        self.window.look()
        self.assertEqual(self.color(500, 500), ("#00ff00", 255))
        self.area = None
        self.window.look()
        self.assertEqual(self.color(500, 500)[1], 0)


class Built(unittest.TestCase):
    def test_the_finished_program_logs_where_it_may_write(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, LOCALAPPDATA=folder):
            self.assertEqual(settings.log_dir(), Path(settings.__file__).resolve().parent.parent / "logs")
            with mock.patch.object(sys, "frozen", True, create=True):
                self.assertEqual(settings.log_dir(), Path(folder) / "poe2-companion" / "logs")


if __name__ == "__main__":
    unittest.main()
