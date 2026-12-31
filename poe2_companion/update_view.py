"""The small notice about a new version."""

from __future__ import annotations

from PySide6.QtCore import QRect, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from . import APP_NAME
from .panels import OVER_THE_GAME, on_screen
from .updates import FOUND, LOADING, Updater
from .widgets import button, label, px
from .winhotkey import client_area, foreground_window, game_is_focused

STAYS = 30_000  # ms


class UpdateNotice(QWidget):
    """In the corner, without taking the focus. It shows up once for each version."""

    def __init__(self, updater: Updater):
        super().__init__(None, OVER_THE_GAME)
        self.updater = updater
        self.told = ""
        self.setObjectName("overlay")
        self.setProperty("private", True)  # not for streams
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setFixedWidth(px(340))
        column = QVBoxLayout(self)
        column.setContentsMargins(px(14), px(10), px(14), px(12))
        column.setSpacing(px(8))
        words = QVBoxLayout()
        words.setSpacing(0)
        self.title = label("", "strong")
        self.detail = label("", "muted")
        words.addWidget(self.title)
        words.addWidget(self.detail)
        column.addLayout(words)
        row = QHBoxLayout()
        row.setSpacing(px(10))
        self.update_button = button("Update", updater.install, "search")
        self.update_button.setProperty("due", True)
        self.update_button.clicked.connect(self.refresh)
        self.later = button("Later", self.hide)
        row.addWidget(self.update_button)
        row.addWidget(self.later)
        row.addStretch(1)
        self.news = button("What's new", self.open_page, "link")
        row.addWidget(self.news)
        column.addLayout(row)
        self.quiet = QTimer(self, singleShot=True, interval=STAYS)
        self.quiet.timeout.connect(self.hide)

    def open_page(self) -> None:
        QDesktopServices.openUrl(QUrl(self.updater.page))

    def refresh(self) -> None:
        updater = self.updater
        loading = updater.state == LOADING
        if updater.state == FOUND and updater.version != self.told:
            self.told = updater.version
            self.quiet.start()
            self._fill()
            self._place()
            self.show()
        elif loading or self.isVisible():
            self._fill()
            if loading:
                self.quiet.stop()
                if not self.isVisible():
                    self._place()
                    self.show()

    def _fill(self) -> None:
        updater = self.updater
        loading = updater.state == LOADING
        if updater.state == FOUND:
            self.title.setText(f"{APP_NAME} {updater.version} is out")
            self.detail.setText(updater.problem or "Updating restarts the app. Your settings stay.")
        elif loading:
            self.title.setText(f"Getting version {updater.version}")
            self.detail.setText(f"{updater.percent}%. The app restarts when it's done.")
        else:
            self.hide()
        for part in (self.update_button, self.later, self.news):
            part.setVisible(not loading)
        self.setFixedHeight(self.layout().totalHeightForWidth(self.width()))

    def _place(self) -> None:
        """The game's corner while playing, or else the screen's."""
        area = client_area(foreground_window()) if game_is_focused() else None
        if area is None:
            box = QGuiApplication.primaryScreen().availableGeometry()
        else:
            box = QRect(on_screen(area)[1].toRect())
        self.move(box.right() - self.width() - px(20), box.top() + px(20))

    def stop(self) -> None:
        self.quiet.stop()
        self.hide()
