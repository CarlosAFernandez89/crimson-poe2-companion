"""What the windows over the game share: their behavior, and the trade site inside them."""

from __future__ import annotations

import json
import logging

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QCursor, QDesktopServices, QGuiApplication, QIcon, QPainter, QPen, QPixmap, QScreen
from PySide6.QtWebEngineCore import QWebEngineLoadingInfo, QWebEnginePage, QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .itemparser import DATA_DIR
from .settings import Settings, app_dir
from .widgets import button, clear, label, px, reveal
from .winhotkey import client_area, foreground_window, game_is_focused, take_focus

log = logging.getLogger(__name__)
OVER_THE_GAME = (
    Qt.WindowType.Tool
    | Qt.WindowType.FramelessWindowHint
    | Qt.WindowType.WindowStaysOnTopHint
    | Qt.WindowType.WindowDoesNotAcceptFocus
)
PAGE_WIDTH = 880  # the trade page is laid out this wide, then shrunk to fit


def on_screen(area: tuple[int, int, int, int]) -> tuple[QScreen, QRectF]:
    """The screen a game area is on, and that area in Qt's scaled coordinates."""
    left, top, width, height = area
    middle = QPoint(left + width // 2, top + height // 2)
    chosen = QGuiApplication.primaryScreen()
    for screen in QGuiApplication.screens():
        corner, size, scale = screen.geometry().topLeft(), screen.geometry().size(), screen.devicePixelRatio()
        # Screens keep their real top-left corner, but their size is scaled.
        if QRect(corner, size * scale).contains(middle):
            chosen = screen
    scale, corner = chosen.devicePixelRatio(), chosen.geometry().topLeft()
    return chosen, QRectF(
        corner.x() + (left - corner.x()) / scale, corner.y() + (top - corner.y()) / scale,
        width / scale, height / scale,
    )  # fmt: skip


class TradeBrowser(QObject):
    """One saved sign-in for the trade site, shared by every window."""

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.profile = QWebEngineProfile("trade", self)
        self.profile.setPersistentStoragePath(str(app_dir() / "browser"))
        self.compact_script = (DATA_DIR / "compact.js").read_text("utf-8")
        self.values_script = (DATA_DIR / "values.js").read_text("utf-8")

    def new_page(self, view: QWebEngineView) -> QWebEnginePage:
        page = QWebEnginePage(self.profile, view)
        # Links that ask for a new tab open in the same view.
        page.newWindowRequested.connect(lambda request: page.setUrl(request.requestedUrl()))
        view.setPage(page)
        return page


class Shade(QWidget):
    """Covers the game while a window is open, so clicks can't reach it."""

    clicked = Signal()

    def __init__(self):
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setStyleSheet("background: #000000;")
        self.setWindowOpacity(0.35)

    def mousePressEvent(self, event) -> None:
        event.accept()
        self.clicked.emit()

    def wheelEvent(self, event) -> None:
        event.accept()


def icon_button(lines: list[tuple], circles: list[tuple], name: str) -> QPushButton:
    """A small button with a drawn icon."""
    pixmap = QPixmap(54, 54)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(3, 3)
    painter.setPen(QPen(QColor("#fff5f2"), 1.6, c=Qt.PenCapStyle.RoundCap))
    for line in lines:
        painter.drawLine(*line)
    for x, y in circles:
        painter.drawEllipse(QPoint(x, y), 2, 2)
    painter.end()
    icon = QPushButton()
    icon.setIcon(QIcon(pixmap))
    icon.setIconSize(QSize(px(18), px(18)))
    icon.setFixedSize(px(34), px(34))
    icon.setToolTip(name)
    icon.setAccessibleName(name)
    icon.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return icon


def settings_icon() -> QPushButton:
    return icon_button([(2, 5, 9, 5), (13, 5, 16, 5), (2, 13, 5, 13), (9, 13, 16, 13)],
                       [(11, 5), (7, 13)], "Settings")  # fmt: skip


def close_icon() -> QPushButton:
    return icon_button([(4, 4, 14, 14), (14, 4, 4, 14)], [], "Close")


class GamePanel(QWidget):
    """A window over the game. It holds the keyboard and mouse until the player
    clicks outside it.
    """

    closed = Signal()

    def __init__(self):
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setObjectName("overlay")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.shade = Shade()
        self.shade.clicked.connect(self.dismiss)
        self.game_window = 0  # gets the focus back when this closes
        self._was_active = False
        self._drag: QPoint | None = None

    def _game_area(self) -> QRect:
        """The game's own area, so nothing outside the game gets covered."""
        cursor = QCursor.pos()
        screen = QGuiApplication.screenAt(cursor) or QGuiApplication.primaryScreen()
        area = client_area(self.game_window)
        if area is None:
            return screen.availableGeometry()
        # Windows counts real pixels and Qt counts scaled ones.
        scale = screen.devicePixelRatio()
        native = screen.geometry().topLeft()  # screens keep their real top-left corner
        left, top, width, height = area
        return QRect(
            native.x() + round((left - native.x()) / scale),
            native.y() + round((top - native.y()) / scale),
            round(width / scale),
            round(height / scale),
        )

    def _come_forward(self, area: QRect) -> None:
        self._was_active = False
        if self.game_window:  # nothing to cover when the game isn't there
            self.shade.setGeometry(area)
            self.shade.show()
            self.shade.raise_()
        self.show()
        self.raise_()
        take_focus(int(self.winId()))
        self.activateWindow()
        self.setFocus()  # not in a number box, so a stray key changes nothing

    def _leave(self) -> None:
        """Called as the window closes."""

    def dismiss(self, return_focus: bool = True) -> None:
        if not self.isVisible():
            return
        self._was_active = False
        self.hide()
        self.shade.hide()
        self._leave()
        if return_focus and self.game_window:
            take_focus(self.game_window)
        self.closed.emit()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isVisible():
            if self.isActiveWindow():
                self._was_active = True
            elif self._was_active:
                # Alt+Tab or another window came forward. Wait a moment, because
                # a menu of our own can take the focus briefly.
                QTimer.singleShot(80, self._close_if_left)

    def _close_if_left(self) -> None:
        if QApplication.activePopupWidget() is not None:
            return  # a list is open
        if self._was_active and QApplication.activeWindow() is None:
            self.dismiss(return_focus=False)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event) -> None:
        if self._drag is not None:
            self.move(event.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, _event) -> None:
        self._drag = None


class OnGame(QWidget):
    """Something that stays on the game while playing, without taking the focus.

    Its place is kept in the settings as a share of the game's size.
    """

    moved = Signal()

    def __init__(self, settings: Settings, name: str, width: int):
        super().__init__(None, OVER_THE_GAME)
        self.settings, self.name = settings, name
        self.setObjectName("overlay")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setWindowOpacity(0.92)
        self.setFixedWidth(px(width))
        self._drag: QPoint | None = None
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(px(14), px(10), px(14), px(11))
        self.column.setSpacing(0)
        self._later = QTimer(self, singleShot=True, interval=0)
        self._later.timeout.connect(self.draw)
        self.follow = QTimer(self, interval=250)
        self.follow.timeout.connect(self.follow_game)
        self.follow.start()

    def wanted(self) -> bool:
        raise NotImplementedError

    def draw(self) -> None:
        raise NotImplementedError

    def redraw(self) -> None:
        self._later.start()

    def stop(self) -> None:
        self.follow.stop()
        self.close()

    def set_read_only(self, read_only: bool) -> None:
        self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, read_only)  # this hides it
        self.draw()

    def fit(self) -> None:
        """Exactly as tall as what it says."""
        reveal(self.column)
        self.column.activate()
        self.setFixedHeight(self.column.totalHeightForWidth(self.width()))

    def place_in(self, box: QRect) -> QPoint:
        left = box.left() + round(getattr(self.settings, f"{self.name}_x") * box.width())
        top = box.top() + round(getattr(self.settings, f"{self.name}_y") * box.height())
        return QPoint(max(box.left(), min(left, box.right() - self.width())),
                      max(box.top(), min(top, box.bottom() - self.height())))  # fmt: skip

    def follow_game(self) -> None:
        """Only be there while it's wanted and the game is in front."""
        if self._drag is not None:
            return
        area = client_area(foreground_window()) if self.wanted() and game_is_focused() else None
        if area is None:
            self.hide()
            return
        _screen, place = on_screen(area)
        self.move(self.place_in(QRect(place.toRect())))
        self.show()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event) -> None:
        if self._drag is not None:
            self.move(event.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, _event) -> None:
        self._drag = None
        area = client_area(foreground_window())
        if area is None:
            return
        _screen, place = on_screen(area)
        for letter, share in (("x", (self.x() - place.left()) / place.width()),
                              ("y", (self.y() - place.top()) / place.height())):  # fmt: skip
            setattr(self.settings, f"{self.name}_{letter}", float(min(1, max(0, share))))
        self.moved.emit()


def load_problem(code: int, wait: int = 0) -> tuple[str, str]:
    """What to say when the trade page fails. The code is 0 when the site didn't answer."""
    if not code:
        return "The trade site didn't load", "Check your connection, then search again."
    if code == 429:
        pause = f"Wait {wait} seconds" if 0 < wait < 120 else f"Wait {-(-wait // 60)} minutes" if wait else "Wait a bit"
        return "Too many searches", f"The trade site asks you to slow down. {pause}, then search again."
    if code >= 500:
        return "The trade site has a problem", f"It answered with error {code}. Try again in a few minutes."
    return "The trade site refused the search", f"It answered with error {code}. Try Open in browser."


class TradePane(QWidget):
    """The live trade page, with only its listings showing."""

    found = Signal()
    empty = Signal()  # nobody sells it. Whoever listens says what to do next
    sign_in = Signal()

    def __init__(self, browser: TradeBrowser):
        super().__init__()
        self.browser = browser
        self.url = ""
        self.checking = False  # the page is asking whether a human is there
        self.values: dict | None = None  # currency rates for labels on the listings
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        top = QHBoxLayout()
        top.setContentsMargins(px(18), px(12), px(18), px(11))
        top.setSpacing(px(18))
        self.status = label("", wrap=False)
        top.addWidget(self.status, 1)
        self.top = top
        top.addWidget(button("Sign in", self.sign_in.emit, "link"))
        top.addWidget(button("Open in browser", self.open_in_browser, "link"))
        layout.addLayout(top)
        line = QFrame()
        line.setObjectName("line")
        line.setFixedHeight(1)
        layout.addWidget(line)

        self.view = QWebEngineView(self)
        self.page = browser.new_page(self.view)
        self.page.setBackgroundColor(QColor("#120d0e"))
        self.page.loadingChanged.connect(self._loading)

        self.instead = QWidget()  # shown in place of the page when it has no listings
        note = QVBoxLayout(self.instead)
        note.setContentsMargins(px(28), px(36), px(28), px(28))
        note.setSpacing(px(8))
        self.instead_title = label("", "heading")
        self.instead_text = label("")
        note.addWidget(self.instead_title)
        note.addWidget(self.instead_text)
        note.addSpacing(px(8))
        self.steps = QVBoxLayout()
        self.steps.setSpacing(px(8))
        note.addLayout(self.steps)
        note.addStretch(1)

        self.results = QStackedWidget()
        self.results.addWidget(self.view)
        self.results.addWidget(self.instead)
        layout.addWidget(self.results, 1)

        # The trade page fills in its listings after it has loaded.
        self.watch = QTimer(self, interval=400)
        self.watch.timeout.connect(self._ask_page)

    def fit(self, width: int) -> None:
        self.view.setZoomFactor(min(1.0, width / PAGE_WIDTH))

    def search(self, url: str) -> None:
        self.watch.stop()
        self.url, self.checking = url, False
        self.status.setText("Searching\u2026")
        self.results.setCurrentWidget(self.view)
        self.page.setUrl(QUrl.fromEncoded(url.encode("ascii")))

    def show_values(self, values: dict | None) -> None:
        """Label the listings with their worth at these rates, or not at all."""
        self.values = values
        self.page.runJavaScript(f"window.poe2CompanionValues && window.poe2CompanionValues({json.dumps(values)})")

    def stop(self) -> None:
        self.watch.stop()
        self.page.triggerAction(QWebEnginePage.WebAction.Stop)

    def show_instead(self, title: str, text: str) -> None:
        clear(self.steps)
        self.status.setText("No listings")
        self.instead_title.setText(title)
        self.instead_text.setText(text)
        self.results.setCurrentWidget(self.instead)

    def open_in_browser(self) -> None:
        if self.url:
            QDesktopServices.openUrl(QUrl.fromEncoded(self.url.encode("ascii")))

    def _loading(self, load: QWebEngineLoadingInfo) -> None:
        if load.status() == QWebEngineLoadingInfo.LoadStatus.LoadSucceededStatus:
            self._page_loaded()
        elif load.status() == QWebEngineLoadingInfo.LoadStatus.LoadFailedStatus and self.url:
            self._page_failed(load)

    def _page_loaded(self) -> None:
        self.watch.stop()
        address = self.page.url()
        if address.host() == "www.pathofexile.com" and address.path().startswith("/trade2/"):
            if self.checking:  # the player passed, and the site went on to the search
                self.checking = False
                self.status.setText("Searching\u2026")
            self.page.runJavaScript(self.browser.compact_script)
            self.page.runJavaScript(self.browser.values_script)
            self.show_values(self.values)
            self._empty_answers, self._asks_left = 0, 75  # about 30 seconds
            self.watch.start()

    def _page_failed(self, load: QWebEngineLoadingInfo) -> None:
        self.watch.stop()
        answered = load.errorDomain() == QWebEngineLoadingInfo.ErrorDomain.HttpStatusCodeDomain
        headers = {
            bytes(name).lower(): bytes(values[0]).strip().lower()  # a header can come more than once
            for name, values in load.responseHeaders().items()
            if values
        }
        # The site's human check comes with an error code. Cloudflare marks it with this header.
        self.checking = answered and headers.get(b"cf-mitigated") == b"challenge"
        log.warning(
            "The trade site didn't load: %s %s%s", "HTTP" if answered else load.errorDomain().name,
            load.errorCode(), ", a human check" if self.checking else "",
        )  # fmt: skip
        if self.checking:
            self.status.setText("Pass the site's human check to see listings")
            self.results.setCurrentWidget(self.view)
            return
        wait = headers.get(b"retry-after", b"")
        title, text = load_problem(load.errorCode() if answered else 0, int(wait) if wait.isdigit() else 0)
        self.show_instead(title, text)

    def _ask_page(self) -> None:
        self._asks_left -= 1
        if self._asks_left < 0:
            self.watch.stop()
            return
        url = self.url
        self.page.runJavaScript(
            "window.poe2CompanionState ? window.poe2CompanionState() : ''",
            0,
            lambda state: self._page_state(state) if url == self.url else None,
        )

    def _page_state(self, state: str) -> None:
        if not self.watch.isActive():
            return
        # Two in a row, in case the page says so before its search has finished.
        self._empty_answers = self._empty_answers + 1 if state == "none" else 0
        if state == "results":
            self.watch.stop()
            self.found.emit()
        elif self._empty_answers >= 2:
            self.watch.stop()
            self.empty.emit()
