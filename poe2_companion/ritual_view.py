"""Prices over the rewards in the Ritual window.

Nothing tells the app that the Ritual window opened, and it may not watch the
screen to find out. So it goes by what the player presses, and each press reads
the screen at most once: the game's reroll button, the hotkey when no item is
under the mouse, and the app's own button for those who want one.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from PySide6.QtCore import QObject, QPoint, QPointF, QRectF, QRunnable, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetricsF, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from . import ritual
from .art import ArtLibrary, to_pixels
from .jackpot import AROUND, EACH, draw_jackpot, is_jackpot
from .panels import OVER_THE_GAME, on_screen
from .settings import Settings
from .widgets import css
from .winhotkey import client_area, cursor_position, foreground_window, game_is_focused, is_held, was_pressed
from .worth import Worth, in_best_unit

log = logging.getLogger(__name__)
CELL = ritual.CELL * 1080  # sizes below are for a game that is 1080 high
# Places in the Ritual window, in cells from the grid's top-left corner.
REROLL = QRectF(0.85, -1.52, 1.3, 1.3)
CLOSE = QRectF(11.8, -2.45, 0.75, 0.75)
CLEAR_FIRST = 80  # ms for our own labels to leave the screen
LONGER, LONGEST = 500, 3500  # ms to add when the old rewards were still there, and the limit
OLD_PRICES = 3 * 3600
LEFT_BUTTON, ESCAPE = 0x01, 0x1B


def short_number(value: float) -> str:
    if value < 1:
        return "<1"
    if value >= 9.95:
        return f"{value:,.0f}"
    return f"{value:.1f}".removesuffix(".0")


@dataclass
class Tag:
    """What to show on one reward."""

    reward: ritual.Reward
    text: str = "?"
    unit: str = ""
    good: bool = False  # worth the minimum
    best: bool = False
    jackpot: bool = False


def make_tags(
    rewards: list[ritual.Reward],
    kinds: dict[tuple[str, ...], str],
    worth: Worth,
    minimum: float,
    unit: str,
    skip_dimmed: bool,
    jackpot: int = 0,
) -> list[Tag]:
    """minimum counts in unit, and jackpot in divines. A jackpot always shows."""
    rates = worth.rates()
    tags, values = [], []
    for reward in rewards:
        value = worth.divines(reward.names, kinds.get(reward.names, "")) if reward.names else None
        tag = Tag(reward, jackpot=is_jackpot(reward.names, value, jackpot))
        if skip_dimmed and reward.dimmed and not tag.jackpot:
            continue
        if value is not None:
            amount, tag.unit = in_best_unit(value, rates)
            tag.text = short_number(amount)
            tag.good = value >= minimum * rates.get(unit, 0) * 0.9999
        tags.append(tag)
        values.append(value or 0.0)
    if any(tag.good for tag in tags):
        for tag, value in zip(tags, values):
            tag.best = value == max(values)
    return tags


def _identity(reward: ritual.Reward) -> tuple:
    return reward.column, reward.row, reward.width, reward.height, reward.names


# ----------------------------------------------------------------- labels


def draw_tag(painter: QPainter, tag: Tag, cell: float, orbs: dict[str, QPixmap]) -> None:
    """The frame and price for one reward, with the grid's corner at 0, 0."""
    size, reward = cell / CELL, tag.reward
    box = QRectF(
        reward.column * cell, reward.row * cell,
        reward.width * cell, reward.height * cell,
    )  # fmt: skip
    if tag.jackpot:
        draw_jackpot(painter, box, size)
    elif tag.good:
        line = 2 * size
        painter.setPen(QPen(QColor("#e9c65c" if tag.best else "#c41e3a"), line))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(box.adjusted(line, line, -line, -line))
    painter.setOpacity(1.0 if tag.good or tag.jackpot or not tag.unit else 0.72)

    font = QFont("Alegreya Sans", weight=QFont.Weight.Bold)
    font.setPixelSize(max(9, round(15 * size)))
    painter.setFont(font)
    text_width = QFontMetricsF(font).horizontalAdvance(tag.text)
    orb = orbs.get(tag.unit)
    icon = 18 * size if orb else 0
    gap = 3 * size if orb else 0
    width, height = text_width + gap + icon + 10 * size, 20 * size
    pill = QRectF(box.center().x() - width / 2, box.bottom() - height - 4 * size, width, height)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(10, 7, 8, 219))
    painter.drawRoundedRect(pill, 3 * size, 3 * size)
    color = {"divine": "#ffffff", "chaos": "#f2c45a", "exalted": "#c9bdb6"}.get(tag.unit, "#f0be5e")
    painter.setPen(QColor(color))
    painter.drawText(
        QRectF(pill.left() + 5 * size, pill.top(), text_width + 2, height),
        Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
        tag.text,
    )
    if orb:
        painter.drawPixmap(
            QRectF(pill.right() - 5 * size - icon, pill.center().y() - icon / 2, icon, icon),
            orb, QRectF(orb.rect()),
        )  # fmt: skip
    painter.setOpacity(1.0)


class Labels(QWidget):
    """Drawn over the rewards. The mouse goes straight through to the game."""

    def __init__(self):
        super().__init__(None, OVER_THE_GAME | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.tags: list[Tag] = []
        self.only: ritual.Reward | None = None  # the reward under the mouse
        self.cell = CELL
        self.orbs: dict[str, QPixmap] = {}
        self.timer = QTimer(self, interval=EACH)  # only runs for a jackpot
        self.timer.timeout.connect(self._move)

    def margin(self) -> int:
        """Room around the grid, for a jackpot at its edge."""
        return round(AROUND * self.cell / CELL)

    def place(self, left: float, top: float) -> None:
        around = self.margin()
        self.setGeometry(
            round(left) - around, round(top) - around,
            round(ritual.COLUMNS * self.cell) + 2 + 2 * around, round(ritual.ROWS * self.cell) + 2 + 2 * around,
        )  # fmt: skip

    def show_tags(self, tags: list[Tag]) -> None:
        self.tags = tags
        if any(tag.jackpot for tag in tags):
            self.timer.start()
        else:
            self.timer.stop()
        self.update()

    def _move(self) -> None:
        """The next frame, drawing only the part that moves."""
        if not self.isVisible():
            return
        around, cell = self.margin(), self.cell
        for tag in self.tags:
            if tag.jackpot and (self.only is None or tag.reward == self.only):
                reward = tag.reward
                box = QRectF(reward.column * cell, reward.row * cell, reward.width * cell, reward.height * cell)
                self.update(box.toAlignedRect().adjusted(0, 0, 2 * around, 2 * around))

    def set_only(self, reward: ritual.Reward | None) -> None:
        if reward != self.only:
            self.only = reward
            self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
            | QPainter.RenderHint.TextAntialiasing
        )
        around = self.margin()
        painter.translate(around, around)
        # Jackpots go last, so nothing covers their glow.
        for tag in sorted(self.tags, key=lambda tag: tag.jackpot):
            # The game's tooltip covers the other rewards, so their prices would sit on top of it.
            if self.only is None or tag.reward == self.only:
                draw_tag(painter, tag, self.cell, self.orbs)
        painter.end()


# ----------------------------------------------------------------- button


class ScanButton(QWidget):
    """Sits over the game. Drag it to move it."""

    scan = Signal()
    hide_prices = Signal()
    moved = Signal(QPoint)

    def __init__(self):
        super().__init__(None, OVER_THE_GAME)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setObjectName("scan")
        self.setStyleSheet(css(
            "#scan { background: #120d0e; border: 1px solid #c41e3a; }"
            "QPushButton { background: transparent; border: none; padding: 5px 13px; font-weight: 700; }"
            "QPushButton:hover { background: #7d1023; }"
            "QPushButton:disabled { color: #a5968f; }"
            "QPushButton#close { border-left: 1px solid #463439; padding: 5px 10px; }"
        ))  # fmt: skip
        row = QHBoxLayout(self)
        row.setContentsMargins(1, 1, 1, 1)
        row.setSpacing(0)
        self.main = QPushButton("Price rewards")
        self.close_prices = QPushButton("Hide", objectName="close")
        for part, signal in ((self.main, self.scan), (self.close_prices, self.hide_prices)):
            part.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            part.clicked.connect(lambda _checked=False, signal=signal: signal.emit())
            part.installEventFilter(self)
            row.addWidget(part)
        self.close_prices.hide()
        self._from: QPoint | None = None
        self._start = QPoint()
        self.dragging = False

    def say(self, text: str, enabled: bool, prices_showing: bool) -> None:
        if self.main.text() != text or self.close_prices.isHidden() == prices_showing:
            self.main.setText(text)
            self.close_prices.setVisible(prices_showing)
            self.adjustSize()
        self.main.setEnabled(enabled)

    def eventFilter(self, _part, event) -> bool:
        kind = event.type()
        if kind == event.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self._from, self._start = event.globalPosition().toPoint(), self.pos()
        elif kind == event.Type.MouseMove and self._from is not None:
            step = event.globalPosition().toPoint() - self._from
            if self.dragging or step.manhattanLength() > 6:
                self.dragging = True
                self.move(self._start + step)
                return True
        elif kind == event.Type.MouseButtonRelease and self._from is not None:
            self._from = None
            if self.dragging:
                self.dragging = False
                for part in (self.main, self.close_prices):
                    part.setDown(False)
                self.moved.emit(self.pos())
                return True  # letting go after a drag isn't a click
        return False


# ---------------------------------------------------------------- reading


def read_screen(area: tuple[int, int, int, int]) -> QImage:
    screen, place = on_screen(area)
    inside = place.translated(-QPointF(screen.geometry().topLeft())).toRect()
    return screen.grabWindow(0, inside.x(), inside.y(), inside.width(), inside.height()).toImage()


@dataclass
class Found:
    grid: ritual.Grid | None
    rewards: list[ritual.Reward]
    tags: list[Tag]
    black: bool = False


class _Signals(QObject):
    done = Signal(int, object)


class Reader(QRunnable):
    """Recognizes the rewards without freezing anything."""

    def __init__(
        self, number: int, image: QImage, art: ArtLibrary, worth: Worth, settings: Settings,
        near: tuple[float, float] | None,
    ):  # fmt: skip
        super().__init__()
        self.near = near
        self.number, self.image, self.art, self.worth = number, image, art, worth
        self.options = settings.ritual_min, settings.ritual_unit, settings.skip_filtered, settings.ritual_jackpot
        self.signals = _Signals()

    def run(self) -> None:
        found = Found(None, [], [])
        try:
            start = time.perf_counter()
            pixels = to_pixels(self.image)
            found.black = bool(pixels.size == 0 or pixels[::16, ::16].max() < 8)
            grid = None if found.black else ritual.find_grid(pixels, self.near)
            if grid:
                rewards = ritual.recognize(pixels, grid, self.art.art)
                tags = make_tags(rewards, self.art.kinds, self.worth, *self.options)
                found = Found(grid, rewards, tags)
            log.info(
                "Read %sx%s in %.2f s: %s, %s rewards, %s recognized, %s dimmed, %s priced",
                self.image.width(), self.image.height(), time.perf_counter() - start, grid,
                len(found.rewards), sum(bool(reward.names) for reward in found.rewards),
                sum(reward.dimmed for reward in found.rewards), sum(bool(tag.unit) for tag in found.tags),
            )  # fmt: skip
        except Exception:
            log.exception("Couldn't read the Ritual window")
        self.signals.done.emit(self.number, found)


class RitualPrices(QObject):
    """Ties the button, the reading and the labels together."""

    problem = Signal(str)
    settings_changed = Signal()

    def __init__(self, settings: Settings, art: ArtLibrary, worth: Worth):
        super().__init__()
        self.settings, self.art, self.worth = settings, art, worth
        self.labels, self.button = Labels(), ScanButton()
        self.area: tuple[int, int, int, int] | None = None  # the game, in real pixels
        self.grid: ritual.Grid | None = None  # set while prices belong on the screen
        self.rewards: list[ritual.Reward] = []
        self.reading = 0  # number of the reading in progress
        self._last = 0
        self._asked = True  # with the button, so say what went wrong
        self._near: tuple[float, float] | None = None
        self._seen = False
        self._on_reroll = False  # the button is being held down
        self._before: set[tuple] = set()  # the rewards from before a reroll

        self.button.scan.connect(self.scan)
        self.button.hide_prices.connect(self.clear)
        self.button.moved.connect(self._remember_place)
        self.pause = QTimer(self, singleShot=True)
        self.pause.timeout.connect(self._hide_then_read)
        self.settle = QTimer(self, singleShot=True, interval=CLEAR_FIRST)
        self.settle.timeout.connect(self._read)
        self.front = QTimer(self, interval=250)  # is the game in front?
        self.front.timeout.connect(self.follow_game)
        self.front.start()
        self.hands = QTimer(self, interval=20)  # the mouse and Esc
        self.hands.timeout.connect(self._watch_hands)

    def stop(self) -> None:
        for timer in (self.front, self.hands, self.pause, self.settle):
            timer.stop()
        self.labels.close()
        self.button.close()

    # ------------------------------------------------------ on the screen

    def follow_game(self) -> None:
        """Only be there while the game is in front."""
        if self.button.dragging:
            return
        area = client_area(foreground_window()) if game_is_focused() else None
        if area is None:
            self.button.hide()
            self.labels.hide()
            self.hands.stop()
            return
        if not self._seen:
            self._seen = True
            log.info("The game is in front, at %s", area)
        if self.area != area:
            self.area = area
            self.clear()  # moved or resized, so the prices are in the wrong place
        self._update_button()
        self.button.setVisible(self.settings.keep_button)
        if not self.hands.isActive():
            self._forget_presses()
            self.hands.start()
        if self.grid and self.labels.tags and not self.busy:
            self.labels.show()

    @property
    def busy(self) -> bool:
        return bool(self.reading) or self.pause.isActive() or self.settle.isActive()

    def _update_button(self) -> None:
        busy = self.busy
        if not self.art.ready:
            text = f"Getting item pictures, {self.art.percent}%"
        elif busy:
            text = "Reading"
        else:
            text = "Price again" if self.grid else "Price rewards"
        self.button.say(text, self.art.ready and not busy, bool(self.grid) and not busy)
        if self.button.dragging or self.area is None:
            return
        _screen, place = on_screen(self.area)
        left = place.left() + self.settings.scan_x * place.width()
        top = place.top() + self.settings.scan_y * place.height() - self.button.height() / 2
        self.button.move(
            round(max(place.left(), min(left, place.right() - self.button.width()))),
            round(max(place.top(), min(top, place.bottom() - self.button.height()))),
        )

    def _remember_place(self, corner: QPoint) -> None:
        if self.area is None:
            return
        _screen, place = on_screen(self.area)
        x = (corner.x() - place.left()) / place.width()
        y = (corner.y() + self.button.height() / 2 - place.top()) / place.height()
        self.settings.scan_x, self.settings.scan_y = (float(min(1, max(0, v))) for v in (x, y))
        self.settings_changed.emit()

    def clear(self) -> None:
        self.grid, self.rewards, self.reading = None, [], 0
        self.pause.stop()
        self.settle.stop()
        self.labels.show_tags([])
        self.labels.hide()
        self._update_button()

    # ------------------------------------------------------------- reading

    def scan(self) -> None:
        """One press, one reading."""
        if self.busy or not game_is_focused():
            return
        if not self.art.ready:
            self._not_ready()
            return
        self._asked, self._near, self._before = True, None, set()
        self._hide_then_read()

    def _not_ready(self) -> None:
        self.problem.emit(f"Still getting the item pictures, {self.art.percent}% done. Try again in a moment.")

    def _expected(self) -> tuple[float, float]:
        """The corner of the rewards, going by where they were last time."""
        cell = self.area[3] * ritual.CELL
        return self.area[2] / 2 + self.settings.ritual_x * cell, self.settings.ritual_y * cell

    def _scan_after_reroll(self, near: tuple[float, float]) -> None:
        # After two quick rerolls, the last rewards it read are still the old ones.
        self._before = {_identity(reward) for reward in self.rewards} or self._before
        self.clear()
        if not self.settings.rescan:
            return
        if self.art.ready:
            log.info("Let go of the reroll button")
            self._asked, self._near = False, near
            self.pause.start(self.settings.reroll_wait)
            self._update_button()

    def _hide_then_read(self) -> None:
        self.labels.hide()
        self.settle.start()
        self._update_button()

    def _read(self) -> None:
        if self.area is None or not game_is_focused():
            self.clear()
            return
        self._last += 1
        self.reading = self._last
        reader = Reader(
            self.reading, read_screen(self.area), self.art, self.worth, self.settings, self._near
        )
        self._signals = reader.signals  # keep it alive until the answer arrives
        reader.signals.done.connect(self.show_found)
        QThreadPool.globalInstance().start(reader)
        self._update_button()

    def show_found(self, number: int, found: Found) -> None:
        if number != self.reading or self.area is None:
            return  # hidden or asked again in the meantime
        self.reading = 0
        if found.grid is None:
            self.clear()
            if not self._asked:
                return
            if found.black:
                self.problem.emit("The screen came out black. Set the game to Windowed Fullscreen.")
            else:
                self.problem.emit("Hover over an item or open the Ritual window first.")
            return
        before, self._before = self._before, set()
        if before and found.rewards and {_identity(reward) for reward in found.rewards} <= before:
            # The game hadn't changed them yet. Old prices would only mislead.
            wait = self.settings.reroll_wait
            log.info("The old rewards were still there after %s ms", wait)
            if wait < LONGEST:
                self.settings.reroll_wait = min(wait + LONGER, LONGEST)
                self.settings_changed.emit()
            self.clear()
            self.problem.emit(f"The new rewards weren't there yet. Press {self.settings.hotkey} to price them.")
            return
        self.grid, self.rewards = found.grid, found.rewards
        self._forget_presses()
        self._remember_window(found.grid)

        screen, place = on_screen(self.area)
        scale = screen.devicePixelRatio()
        self.labels.cell = found.grid.cell / scale
        if not self.labels.orbs:
            self.labels.orbs = {unit: QPixmap(str(path)) for unit, path in self.art.orbs.items()}
        left, top = place.left() + found.grid.left / scale, place.top() + found.grid.top / scale
        self.labels.place(left, top)
        self.labels.only = None
        self.labels.show_tags(found.tags)
        self.labels.setVisible(bool(found.tags))
        self._update_button()
        if found.rewards and not found.tags:
            self.problem.emit("Your item filter dims all of these rewards.")
        elif not self._asked:
            return
        elif not self.worth.newest():
            self.problem.emit("Exchange prices are still downloading. Try again in a moment.")
        elif time.time() - self.worth.newest() > OLD_PRICES:
            hours = int((time.time() - self.worth.newest()) // 3600)
            self.problem.emit(f"These prices are {hours} hours old. Newer ones couldn't be downloaded.")

    # ------------------------------------------------------ mouse and Esc

    def _forget_presses(self) -> None:
        was_pressed(LEFT_BUTTON)
        was_pressed(ESCAPE)

    def _remember_window(self, grid: ritual.Grid) -> None:
        """So the next reroll is noticed even when no prices are showing."""
        cell = self.area[3] * ritual.CELL
        x, y = (grid.left - self.area[2] / 2) / cell, grid.top / cell
        if abs(x - self.settings.ritual_x) > 0.1 or abs(y - self.settings.ritual_y) > 0.1:
            self.settings.ritual_x, self.settings.ritual_y = float(x), float(y)
            self.settings_changed.emit()

    def _watch_hands(self) -> None:
        clicked, escaped = was_pressed(LEFT_BUTTON), was_pressed(ESCAPE)
        if self.area is None or not game_is_focused():
            self._on_reroll = False
            return
        x, y = cursor_position()
        x, y = x - self.area[0], y - self.area[1]
        cell = self.area[3] * ritual.CELL
        clicked = clicked and not self.button.geometry().contains(QCursor.pos())
        if self.grid:
            left, top, cell = self.grid.left, self.grid.top, self.grid.cell
        else:
            left, top = self._expected()
        spot = QPointF((x - left) / cell, (y - top) / cell)
        if clicked and REROLL.contains(spot):
            self._on_reroll = True
        if self._on_reroll:
            if not is_held(LEFT_BUTTON):  # the game rerolls when the button is let go
                self._on_reroll = False
                if REROLL.contains(spot):
                    self._scan_after_reroll((left, top))
            return
        if self.grid is None:
            return
        under = next(
            (
                reward for reward in self.rewards
                if reward.column <= spot.x() < reward.column + reward.width
                and reward.row <= spot.y() < reward.row + reward.height
            ),
            None,
        )  # fmt: skip
        self.labels.set_only(under)
        if escaped or clicked and CLOSE.contains(spot):
            self.clear()
        elif clicked and under:
            # Bought or put aside. Its price is of no more use either way.
            self.rewards = [reward for reward in self.rewards if reward != under]
            self.labels.show_tags([tag for tag in self.labels.tags if tag.reward != under])
