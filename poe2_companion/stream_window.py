"""A see-through window for OBS, with a copy of whatever the app shows over the game.

It has the size and place of the game and stays behind it, so only OBS sees it. OBS
puts it on top of the game as a second source. The app's own windows can't be picked
there, because OBS leaves small tool windows off its list.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from .panels import GamePanel, Shade, on_screen
from .settings import Settings
from .winhotkey import client_area, game_window, keep_in_background

log = logging.getLogger(__name__)
TITLE = "Crimson PoE2 overlay"
EACH = 100  # ms between looks at the other windows
KEY_COLOR = QColor("#00ff00")  # what OBS's Color Key filter removes unless told otherwise
KINDS = (Qt.WindowType.Tool, Qt.WindowType.ToolTip, Qt.WindowType.Popup)


def _layer(window: QWidget) -> int | None:
    """What it's on top of, or None for windows that aren't part of the overlay.

    Settings and the sign-in window never belong on a stream, nor do their lists.
    """
    if isinstance(window, (Shade, StreamWindow)) or window.windowType() not in KINDS or window.property("private"):
        return None
    parent = window.parentWidget()
    if parent is not None:
        below = _layer(parent.window())
        return None if below is None else below + 2
    if isinstance(window, QMenu):
        return None  # the tray's
    return 1 if isinstance(window, GamePanel) else 2 if window.windowType() != Qt.WindowType.Tool else 0


class StreamWindow(QWidget):
    def __init__(self, settings: Settings):
        super().__init__(
            None,
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnBottomHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        self.settings = settings
        self.setWindowTitle(TITLE)
        self.setProperty("for_streams", True)  # stays visible to OBS, whatever the other windows do
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setGeometry(0, 0, 1280, 720)  # until the game is there
        self.playing = False
        self.copies: list[tuple[QRect, QImage, float]] = []  # bottom one first
        self.timer = QTimer(self, interval=EACH)
        self.timer.timeout.connect(self.look)

    def start(self) -> None:
        if self.timer.isActive():
            return
        kept = keep_in_background(int(self.winId()))  # before it appears, or it gets a taskbar button
        self.show()
        self.lower()
        self.look()
        self.timer.start()
        log.info("The window for OBS is open%s", "" if kept else ", but Windows may list it in the taskbar")

    def stop(self) -> None:
        self.timer.stop()
        self.copies = []
        self.hide()

    def look(self) -> None:
        self._follow_game()
        corner, area = self.geometry().topLeft(), self.rect()
        found = []
        for window in QApplication.topLevelWidgets():
            if not window.isVisible() or not window.geometry().translated(-corner).intersects(area):
                continue
            layer = _layer(window)
            if layer is not None:
                found.append((layer, window))
        copies = []
        for _layer_number, window in sorted(found, key=lambda row: row[0]):
            image = window.grab().toImage()
            copies.append((QRect(window.pos() - corner, window.size()), image, window.windowOpacity()))
        self._replace(copies)

    def _follow_game(self) -> None:
        area = client_area(game_window())
        playing = area is not None
        if playing:
            _screen, place = on_screen(area)
            if place.toRect() != self.geometry():
                self.setGeometry(place.toRect())
                self.copies = []
                self.update()
        if playing != self.playing:
            self.playing = playing
            self.update()

    def _replace(self, copies: list) -> None:
        """Draw again only what changed, because the window is as large as the game."""
        for old, new in zip(self.copies, copies):
            if old != new:
                self.update(old[0])
                self.update(new[0])
        for extra in self.copies[len(copies):] + copies[len(self.copies):]:
            self.update(extra[0])
        self.copies = copies

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        if self.settings.stream_solid and self.playing:
            painter.fillRect(event.rect(), KEY_COLOR)
        for place, image, opacity in self.copies:
            if place.intersects(event.rect()):
                painter.setOpacity(opacity)
                painter.drawImage(place, image)
        painter.end()

    def picture(self) -> QImage:
        """What OBS gets, for tests."""
        image = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        self.render(image, QPoint(), renderFlags=QWidget.RenderFlag.DrawChildren)
        return image
