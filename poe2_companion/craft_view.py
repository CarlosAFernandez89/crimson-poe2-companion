"""The crafting window: your item on the left, and on the right every way on with what can come of it."""

from __future__ import annotations

import json
import logging
import random
import re
from dataclasses import replace
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import crafting
from .craft_engine import CraftEngine
from .craft_play import (
    BREACH,
    GOOD as WANTED,
    LIKE,
    PUTREFACTION,
    SIDES,
    Craft,
    Entry,
    Play,
    Result,
    Step,
    Way,
    line,
    mods_of,
    money,
    odds,
    read_route,
    read_way,
    results,
    uses,
)
from .currency_view import clock
from .panels import GamePanel, close_icon, settings_icon
from .price_widgets import Segments
from .settings import Settings
from .widgets import Stepper, button, clear, css, label, px, rule, tick
from .worth import Worth

log = logging.getLogger(__name__)
WIDTH, HEIGHT = 1290, 850
SIDE = 345
GAP = 70  # for the wires between a way and its results
SHOWN = 7  # results before the rest is folded away
GOOD, BAD, GOLD, PLAIN = "#9ccf8a", "#ef8d7c", "#e9c65c", "#8a7a74"
ORDERS = {"cheap": "Cheapest to finish", "chance": "Best chance", "now": "Lowest price now"}
NEW, OWN = "new", "own"  # the ways that don't come from the solver's list
ON_ITS_OWN = {
    "Catalyst": "A catalyst alone adds no modifier. Use it with an Exalted Orb and Omen of Catalysing Exaltation.",
    "Omen": "An omen does nothing alone. Pick what it changes first.",
    "Soul Core": "This Soul Core only changes what a Vaal Orb does. Use them together.",
    "Hinekora's Lock": "The Lock shows what the next currency would do. Pick that one first.",
}

STYLE = """
QFrame[craft="way"], QFrame[craft="out"] { background: #1f1618; border: 1px solid #463439; }
QFrame[craft="way"]:hover, QFrame[craft="out"]:hover { background: #2a1c1f; }
QFrame[craft="way"][best="true"] { border-color: #8d7532; }
QFrame[craft="way"][open="true"] { background: #2c1519; border-color: #c41e3a; }
QFrame[craft="way"][open="true"][best="true"] { border-color: #e9c65c; }
QFrame[craft="out"][mood="up"] { border-color: #4d6b42; }
QFrame[craft="out"][mood="down"] { border-color: #70372f; }
QFrame[craft="step"] { background: #1f1618; border: 1px solid #463439; }
QFrame[craft="step"][mood="up"] { border-color: #4d6b42; }
QFrame[craft="step"][mood="down"] { border-color: #70372f; }
QFrame[craft="done"] { background: #241c0d; border: 1px solid #e9c65c; }
QFrame[craft="item"] { background: #0c0808; border: 1px solid #5b4147; }
QFrame[craft="item"][rarity="rare"] { border-color: #6a5a2c; }
QFrame[craft="item"][rarity="magic"] { border-color: #3d4590; }
QLabel[craft="name"] { font-family: "Alegreya Sans SC"; font-size: 19px; font-weight: 700; padding: 7px 8px; background: #231a1c; color: #dddddd; }
QLabel[craft="name"][rarity="rare"] { background: #2b250f; color: #f0e26a; }
QLabel[craft="name"][rarity="magic"] { background: #181c3b; color: #8f9bff; }
QLabel[craft="title"] { font-family: "Alegreya Sans SC"; font-size: 20px; font-weight: 700; color: #e2b9bd; }
QLabel[craft="mod"] { color: #aab3ff; }
QLabel[craft="wanted"] { color: #e9c65c; }
QLabel[craft="open"] { color: #6f5f5b; }
QLabel[craft="mark"] { color: #cf9d6b; font-size: 14px; }
QLabel[craft="pill"] { background: #e9c65c; color: #1a1408; font-size: 13px; font-weight: 700; padding: 0 6px; }
QLabel[craft="bad"] { color: #ef8d7c; }
QLabel[craft="warn"] { color: #f0b35e; }
QLabel[craft="amount"] { color: #e9c65c; font-size: 19px; font-weight: 700; }
QPushButton[craft="weight"] { border: none; padding: 3px 0; color: #d9ccc5; font-size: 15px; text-align: right; }
QPushButton[craft="weight"]:hover { background: transparent; color: #ffffff; text-decoration: underline; }
QPushButton[craft="weight"][sure="guess"] { color: #f0b35e; }
QPushButton[craft="weight"][sure="none"] { color: #6f5f5b; }
QLabel[craft="chance"] { font-size: 18px; font-weight: 700; }
QLabel[craft="finished"] { color: #e9c65c; font-family: "Alegreya Sans SC"; font-size: 30px; font-weight: 700; }
#new { background: #7d1023; }
#craftside, #craftside QScrollArea, #craftside QWidget#plainside { background: #1a1214; }
#craftside { border-right: 1px solid #5b4147; }
"""
MAIN = "search"  # the role of a button that does the main thing


def _column(widget: QWidget, spacing: int = 8, margins: tuple[int, int, int, int] = (0, 0, 0, 0)) -> QVBoxLayout:
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(*(px(size) if size else 0 for size in margins))
    layout.setSpacing(px(spacing) if spacing else 0)
    return layout


def _row(spacing: int = 8) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(px(spacing))
    return row


def craft_label(text: str, kind: str, wrap: bool = True, **more: str) -> QWidget:
    """A label in one of this window's own looks."""
    out = label(text, wrap=wrap)
    out.setProperty("craft", kind)
    for name, value in more.items():
        out.setProperty(name, value)
    return out


def main_button(text: str, action) -> QWidget:
    out = button(text, action, MAIN)
    out.setProperty("due", "true")
    return out


def part_of(share: float) -> str:
    """A share of everything that can roll, like 4.2%."""
    return f"{share:.1%}" if share >= 0.001 else f"{share:.2%}"


def plain(parent: QWidget | None = None) -> QWidget:
    out = QWidget(parent)
    out.setObjectName("plain")
    return out


def scrolled(widget: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    area.setWidget(widget)
    return area


def grow_to(layout: QVBoxLayout, width: int) -> int:
    """How tall a column gets at this width."""
    return layout.heightForWidth(width) if layout.hasHeightForWidth() else layout.sizeHint().height()


# ---------------------------------------------------------------- pictures

HUES = (("Omen", 350), ("Transmut", 205), ("Augment", 185), ("Alchemy", 45), ("Regal", 38), ("Exalt", 50), ("Annul", 265),
        ("Chaos", 28), ("Fractur", 300), ("Essence", 150), ("Alloy", 20), ("Hide", 12), ("Vaal", 0), ("Architect", 0), ("Blood", 355), ("Blazing", 15),
        ("Chilling", 200), ("Crackling", 55), ("Void", 285), ("Liquid", 170), ("Aldur", 30), ("Sanguar", 345), ("Lock", 240))  # fmt: skip


class Pictures:
    """The game's own pictures, as far as the app has downloaded them. A drawn orb until then."""

    def __init__(self, files: Callable[[], dict[str, Path]]):
        self.files = files
        self.ready: dict[tuple[str, int], QPixmap] = {}

    def get(self, name: str, size: int, ratio: float) -> QPixmap:
        pixels = round(size * ratio)
        if (name, pixels) in self.ready:
            return self.ready[name, pixels]
        file = self.files().get(name)
        made = QPixmap(str(file)) if file and file.exists() else QPixmap()
        if made.isNull():
            return self._draw(name, size, ratio)  # not kept, because the real one may come
        made = made.scaled(pixels, pixels, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        made.setDevicePixelRatio(ratio)
        self.ready[name, pixels] = made
        return made

    @staticmethod
    def _draw(name: str, size: int, ratio: float) -> QPixmap:
        made = QPixmap(round(size * ratio), round(size * ratio))
        made.setDevicePixelRatio(ratio)
        made.fill(Qt.GlobalColor.transparent)
        hue = next((hue for word, hue in HUES if word in name), 90)
        painter = QPainter(made)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        light = QRadialGradient(size * 0.35, size * 0.3, size * 0.7)
        for stop, lightness in ((0, 205), (0.5, 120), (1, 40)):
            light.setColorAt(stop, QColor.fromHsl(hue, 140, lightness))
        painter.setBrush(light)
        painter.setPen(QPen(QColor("#0c0808"), 1))
        painter.drawEllipse(QRectF(1.5, 1.5, size - 3, size - 3))
        painter.end()
        return made


class Orbs(QWidget):
    """What a way uses, as overlapping pictures."""

    def __init__(self, names: list[str], pictures: Pictures):
        super().__init__()
        self.setObjectName("plain")
        self.names, self.pictures, self.size_ = names, pictures, px(36)
        self.step = round(self.size_ * 0.62)
        self.setFixedSize(QSize(self.size_ + self.step * (len(names) - 1), self.size_))

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        for index, name in enumerate(self.names):
            picture = self.pictures.get(name, self.size_, self.devicePixelRatio())
            size = picture.deviceIndependentSize()
            painter.drawPixmap(QPointF(index * self.step + (self.size_ - size.width()) / 2, (self.size_ - size.height()) / 2), picture)
        painter.end()


# ------------------------------------------------------------------- cards


# What a rune is for, on its card
OPENS = {crafting.RUNES[0]: "Allows a fourth suffix", crafting.RUNES[1]: "Allows a second crafted modifier"}


class Choice(QFrame):
    """A card that can be clicked anywhere."""

    clicked = Signal()

    def __init__(self, kind: str, name: str, **looks: str):
        super().__init__()
        self.setProperty("craft", kind)
        for key, value in looks.items():
            self.setProperty(key, value)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(name)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self.share, self.color = 0.0, PLAIN  # a bar along the bottom

    def finish(self) -> Choice:
        """Lets clicks on the words through. Call it once everything is on the card."""
        for child in self.findChildren(QWidget):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        return self

    def mousePressEvent(self, event) -> None:
        event.accept()  # or the window would be dragged

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.share:
            painter = QPainter(self)
            painter.fillRect(QRectF(0, self.height() - px(3), max(0.015, self.share) * self.width(), px(3)), QColor(self.color))
            painter.end()


class Luck(QWidget):
    """What's spent so far, next to what a craft like this usually costs."""

    def __init__(self, spent: float, marks: list[tuple[str, float]], divine: float):
        super().__init__()
        self.setObjectName("plain")
        self.spent, self.marks, self.divine = spent, marks, divine
        self.setFixedHeight(px(66))
        self.setAccessibleName("; ".join(f"{name}: {money(value, divine)}" for name, value in [("Spent", spent), *marks]))

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        most = max([self.spent, *(value * 1.25 for _name, value in self.marks)]) or 1
        place = lambda value: (min(1, value / most) ** 0.5) * self.width()  # noqa: E731
        top, tall = px(8), px(10)
        painter.fillRect(QRectF(0, top, self.width(), tall), QColor("#2b2022"))
        painter.fillRect(QRectF(0, top, place(self.spent), tall), QColor(GOLD))
        font = painter.font()
        font.setPixelSize(px(14))
        painter.setFont(font)
        right = 0.0
        for name, value in self.marks:
            at = place(value)
            painter.fillRect(QRectF(at - 1, top - px(4), 2, tall + px(8)), QColor("#b3a29b"))
            text = f"{name}\n{money(value, self.divine)}"
            wide = max(painter.fontMetrics().horizontalAdvance(part) for part in text.split("\n"))
            left = min(max(at - wide / 2, right), self.width() - wide)
            right = left + wide + px(8)
            painter.setPen(QColor("#b3a29b"))
            painter.drawText(QRectF(left, top + tall + px(6), wide + 1, px(40)), Qt.AlignmentFlag.AlignHCenter, text)
        painter.end()


class Tree(QWidget):
    """The ways on the left, what the open one can lead to on the right, and wires between them."""

    def __init__(self):
        super().__init__()
        self.setObjectName("plain")
        self.ways, self.outs = plain(self), plain(self)
        self.way_column, self.out_column = _column(self.ways, 8), _column(self.outs, 8)
        self.open: QWidget | None = None
        self.ends: list[tuple[QWidget, str, float]] = []  # a card, the wire's colour and its chance
        self.single = False  # only the left side, across the whole width

    def clear(self) -> None:
        self.open, self.ends = None, []
        clear(self.way_column)
        clear(self.out_column)

    def resizeEvent(self, _event) -> None:
        self.place()

    def place(self) -> None:
        width = self.width()
        gap = px(GAP)
        left = width if self.single else round((width - gap) * 0.52)
        right = max(1, width - left - gap)
        self.way_column.activate()
        self.out_column.activate()
        tall, other = grow_to(self.way_column, left), 0 if self.single else grow_to(self.out_column, right)
        self.ways.setGeometry(0, 0, left, tall)
        top = 0
        if self.open is not None:
            top = max(0, min(self.open.y() - px(40), tall - other))
        self.outs.setGeometry(left + gap, top, right, other)
        self.outs.setVisible(not self.single)
        height = max(tall, top + other)
        if self.minimumHeight() != height:
            self.setMinimumHeight(height)
        self.update()

    def paintEvent(self, _event) -> None:
        if self.open is None or self.single:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        start = QPointF(self.ways.x() + self.open.geometry().right() + 1, self.ways.y() + self.open.geometry().center().y())
        for card, color, chance in self.ends:
            end = QPointF(self.outs.x() + card.x(), self.outs.y() + card.geometry().center().y())
            middle = (start.x() + end.x()) / 2
            path = QPainterPath(start)
            path.cubicTo(QPointF(middle, start.y()), QPointF(middle, end.y()), end)
            ink = QColor(color)
            ink.setAlphaF(0.75)
            painter.setPen(QPen(ink, px(2) + px(6) * chance**0.5))
            painter.drawPath(path)
        painter.end()


# ------------------------------------------------------------------ window


class CraftWindow(GamePanel):
    open_settings = Signal()

    def __init__(self, settings: Settings, worth: Worth, pictures: Callable[[], dict[str, Path]], saved: Path):
        super().__init__()
        self.setWindowTitle("Crafting")
        self.setStyleSheet(css(STYLE))
        self.settings, self.worth, self.saved = settings, worth, saved
        self.pictures = Pictures(pictures)
        self.engine = CraftEngine(self)
        self.play: Play | None = None
        self.plan: dict | None = None  # the solver's answer for the whole craft
        self.other: dict | None = None  # and what it costs when blue items are kept, or aren't if they are now
        self.answer: dict | None = None  # and for the item as it is now
        self.ways: list[Way] = []
        self.own: Way | None = None  # a step of the player's own
        self.chosen = ""  # the open way's key. Empty is the best one
        self.order = "cheap"
        self.more = False  # every result, also the rare ones
        self.problem = ""
        self.listing = False  # shows the steps to the end in place of the choices
        self.route: dict | None = None  # the solver's answer for those
        self.divine = crafting.load()["divine"]
        self.prices: dict[str, float] = {}  # in Exalted Orbs, as far as the exchange has them
        self.prices_from = 0
        self._loaded = False

        layout = _column(self, 0)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.addWidget(self._make_header())
        self.pages = QStackedWidget()
        layout.addWidget(self.pages, 1)
        self.start_page, self.play_page = self._make_start(), self._make_play()
        self.import_page = ImportPage(self)
        self.goal_page = GoalPage(self)
        self.own_page = OwnPage(self)
        for page in (self.start_page, self.play_page, self.import_page, self.goal_page, self.own_page):
            self.pages.addWidget(page)
        self._later = QTimer(self, singleShot=True, interval=0)
        self._later.timeout.connect(self.draw)

    def _make_header(self) -> QWidget:
        header = QFrame()
        header.setObjectName("header")
        row = QHBoxLayout(header)
        row.setContentsMargins(px(18), px(8), px(10), px(8))
        row.setSpacing(px(14))
        title = label("Crafting", wrap=False)
        title.setStyleSheet(css("font-family: 'Alegreya Sans SC'; font-size: 23px; font-weight: 700;"))
        row.addWidget(title)
        row.addWidget(label("Work in progress. Check a step before you spend a lot on it.", "small", wrap=False))
        for text, action in (("Import item", self.show_import), ("New item", self.new_item)):
            row.addWidget(button(text, action, "mechanic"))
        row.addStretch(1)
        for icon, action in ((settings_icon(), self.open_settings.emit), (close_icon(), self.dismiss)):
            icon.clicked.connect(lambda _checked=False, action=action: action())
            row.addWidget(icon)
        return header

    def _make_start(self) -> QWidget:
        page = QWidget()
        column = _column(page, 12, (60, 60, 60, 60))
        column.addWidget(label("What do you want to craft?", "heading"))
        column.addWidget(label(
            "Pick the modifiers you want. The app works out the cheapest way to get them, and shows each step with its "
            "price, its chance and everything that can come of it.", "muted",
        ))  # fmt: skip
        row = _row(10)
        row.addWidget(main_button("Import item", self.show_import))
        row.addWidget(button("New item", self.new_item))
        row.addStretch(1)
        column.addLayout(row)
        column.addWidget(label("Import plans on from an item you already have. New starts from a white base.", "small"))
        column.addStretch(1)
        return page

    def _make_play(self) -> QWidget:
        page = QWidget()
        sides = QHBoxLayout(page)
        sides.setContentsMargins(0, 0, 0, 0)
        sides.setSpacing(0)
        side = QFrame()
        side.setObjectName("craftside")
        side.setFixedWidth(px(SIDE))
        self.side = QWidget()
        self.side.setObjectName("plainside")
        self.side_column = _column(self.side, 7, (16, 14, 14, 14))
        _column(side, 0).addWidget(scrolled(self.side))
        sides.addWidget(side)

        body = QWidget()
        column = _column(body, 10, (18, 12, 16, 16))
        bar = _row(14)
        self.heading = craft_label("", "title", wrap=False)
        bar.addWidget(self.heading)
        self.orders = Segments("Order", ORDERS, self.order)
        self.orders.picked.connect(self._reorder)
        bar.addWidget(self.orders)
        bar.addStretch(1)
        self.back_button = button("Back to your choices", self.hide_route, "small")
        bar.addWidget(self.back_button)
        column.addLayout(bar)
        self.news = label("", "muted")
        column.addWidget(self.news)
        self.tree = Tree()
        column.addWidget(self.tree)
        self.list = plain()
        self.list_column = _column(self.list, 8)
        column.addWidget(self.list)
        self.steps = plain()
        self.steps_column = _column(self.steps, 8, (0, 14, 0, 0))
        column.addWidget(self.steps)
        column.addStretch(1)
        self.scroll = scrolled(body)
        sides.addWidget(self.scroll, 1)
        return page

    # --------------------------------------------------------- window

    def open(self, game_window: int, item_text: str = "") -> None:
        """item_text is what the mouse was over in the game, if anything."""
        self.game_window = game_window
        if not self._loaded:
            self._load()
        area = self._game_area()
        self.setFixedSize(min(area.width() - 20, px(WIDTH)), min(area.height() - 40, px(HEIGHT)))
        self.move(area.left() + (area.width() - self.width()) // 2, area.top() + (area.height() - self.height()) // 2)
        if re.search(r"(?m)^Rarity: (Normal|Magic|Rare|Unique)$", item_text):
            self.show_import(item_text)
        elif self.pages.currentWidget() in (self.start_page, self.play_page):
            self.show_play()
        if self.play and (self.plan is None or self.prices_from != self.worth.newest()):
            self.solve()
        self._come_forward(area)

    def prices_updated(self) -> None:
        """The exchange's first prices replace the ones that came with the app. Later ones wait for the next time it opens."""
        if self.isVisible() and self.play and not self.prices_from and self.worth.newest():
            self.solve()

    def _leave(self) -> None:
        self.save()

    def step_back(self) -> None:
        """Esc: from a page to the craft, and from there to the game."""
        if self.listing and self.pages.currentWidget() is self.play_page:
            self.hide_route()
        elif self.pages.currentWidget() in (self.start_page, self.play_page):
            self.dismiss()
        else:
            self.show_play()

    def stop(self) -> None:
        self.save()
        self.engine.stop()

    def save(self) -> None:
        if self.play is None:
            return
        try:
            self.saved.parent.mkdir(parents=True, exist_ok=True)
            self.saved.write_text(json.dumps(self.play.to_json()), "utf-8")
        except OSError:
            log.warning("The craft couldn't be saved", exc_info=True)

    def _load(self) -> None:
        self._loaded = True
        try:
            self.play = self.play or Play.from_json(json.loads(self.saved.read_text("utf-8")))
        except (OSError, ValueError):
            pass

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.step_back()
        else:
            super().keyPressEvent(event)

    def show_play(self) -> None:
        self.pages.setCurrentWidget(self.play_page if self.play else self.start_page)
        self.redraw()

    def show_import(self, text: str = "") -> None:
        if not text:
            text = QGuiApplication.clipboard().text()
        self.import_page.start(text if "Rarity: " in text else "")
        self.pages.setCurrentWidget(self.import_page)

    def new_item(self) -> None:
        before = self.play.craft if self.play else Craft("Rings")
        self.goal_page.start(Craft(before.page, level=before.level, cost=before.cost, careful=before.careful), None)
        self.pages.setCurrentWidget(self.goal_page)

    def change_goal(self) -> None:
        self.goal_page.start(self.play.craft, None, keep=True)
        self.pages.setCurrentWidget(self.goal_page)

    def show_own(self, names: list[str] | None = None) -> None:
        self.own_page.start(names or [])
        self.pages.setCurrentWidget(self.own_page)

    def money(self, exalted: float) -> str:
        return money(exalted, self.divine)

    def price_of(self, name: str) -> float | None:
        return self.prices.get(name) or crafting.load()["prices"].get(name)

    # -------------------------------------------------------- solving

    def _get_prices(self) -> dict[str, float]:
        data = crafting.load()
        prices = self.prices = self.worth.in_exalted(data["prices"])
        self.prices_from = self.worth.newest()
        self.divine = 1 / self.worth.rates()["exalted"] if prices else data["divine"]
        return prices

    def begin(self, craft: Craft, read: dict | None, keep: bool = False) -> None:
        """A new craft, or the same one with another goal. It counts once the solver has found a way."""
        if keep and self.play:
            play = self.play
            before = play.craft
            play.craft = craft
        else:
            play, before = Play(craft), None
            if read:
                play.load(read)

        def failed() -> None:
            if before is not None:
                play.craft = before

        self._solve(play, self.goal_page, failed)

    def solve(self) -> None:
        """Again, with the newest prices."""
        self._solve(self.play, None, lambda: None)

    def switch_blue(self) -> None:
        """The same craft, with or without staying blue until two modifiers are on."""
        play = self.play
        before = play.craft
        play.craft = replace(before, blue=not before.blue)

        def failed() -> None:
            play.craft = before

        self._solve(play, None, failed)

    def _compare(self) -> None:
        """What the same craft costs the other way. Any other question goes first, and then this one is asked again."""
        craft, plan = self.play.craft, self.plan
        if self.other is not None or craft.info["cap"] < 2 or plan is None:
            return

        def came(answer: dict) -> None:
            if plan is self.plan and (answer["ok"] or answer["error"] != "stopped"):
                self.other = answer
                if self.pages.currentWidget() is self.play_page:
                    self._draw_side()  # not the ways, because one of them may be about to be clicked

        self.engine.ask(came, **craft.request(self._get_prices()) | {"cmd": "compare", "blue": not craft.blue})

    def _solve(self, play: Play, page: GoalPage | None, failed: Callable[[], None]) -> None:
        say = page.say if page else self._say
        say("Working out the cheapest way")

        def solved(answer: dict) -> None:
            if not answer["ok"]:
                if answer["error"] != "stopped":
                    failed()
                    say(f"{answer['error']}.".replace("..", "."), bad=True)
                return
            play.craft.want = answer["want"]
            if play is not self.play:
                self.chosen, self.listing = "", False
            self.play, self.plan, self.own, self.other = play, answer, None, None
            self.own_page.forget()
            self.ask_next()
            if page:
                self.show_play()

        self.engine.ask(solved, **play.craft.request(self._get_prices()))

    def _say(self, text: str, bad: bool = False) -> None:
        self.problem = text if bad else ""
        self.news.setText(text)

    def ask_next(self) -> None:
        """What can be done with the item as it is now."""
        self.answer, self.ways = None, []
        play = self.play

        def came(answer: dict) -> None:
            if play is not self.play:
                return
            if not answer["ok"]:
                self.problem = f"{answer['error']}."
            else:
                self.problem = ""
                self.answer = answer
                play.have = answer.get("have")
                self.ways = [read_way(play.craft.page, play.have, way, str(index)) for index, way in enumerate(answer["ways"])]
                keeps = play.craft.blue and not (play.have or {}).get("rare")  # such a plan never gives up a blue item
                if play.have is not None and answer["do"] != "done" and not keeps:
                    move = {"kind": NEW, "use": [["New white base", 1]], "cost": 0}
                    self.ways.append(Way(NEW, move, answer["fresh"], answer["fresh_spend"]))
                best = NEW if answer["do"] == "start_over" else "0"
                for way in self.ways:
                    way.best = way.key == best
                if self.listing:
                    self._ask_route()
                else:
                    self._compare()
            self.redraw()

        self.engine.ask(came, cmd="next", ways=12, **play.here())

    def use_own(self, way: dict) -> None:
        """A step of the player's own goes into the list with the others."""
        self.own = read_way(self.play.craft.page, self.play.have, way, OWN)
        self.own.own = True
        self.chosen, self.more = OWN, False
        self.show_play()

    # --------------------------------------------------------- playing

    def _before(self) -> None:
        self.play.keep()
        self.chosen, self.more, self.own = "", False, None
        self.listing, self.route = False, None

    def take(self, way: Way, result: Result, invent: bool) -> None:
        self._before()
        self.play.take(way, result, invent)
        self.ask_next()

    def roll(self, way: Way) -> None:
        """Lets chance decide, as the game would."""
        self.take(way, self._pick(way), invent=True)

    def _pick(self, way: Way) -> Result:
        found = results(self.play.craft.page, self.play.have, way)
        return random.choices(found, [one.chance for one in found])[0]

    def start_over(self) -> None:
        self._before()
        self.play.start_over()
        self.ask_next()

    def undo(self) -> None:
        if self.play.step_back():
            self.chosen, self.more, self.own = "", False, None
            self.ask_next()

    def again(self) -> None:
        self._before()
        self.play = Play(self.play.craft)
        self.ask_next()

    def show_route(self) -> None:
        """The few steps that lead to the finished item, when each goes well."""
        self.listing = True
        self._ask_route()

    def hide_route(self) -> None:
        self.listing, self.route = False, None
        self.redraw()

    def _ask_route(self) -> None:
        play = self.play

        def came(answer: dict) -> None:
            if play is not self.play or not self.listing:
                return
            if answer["ok"]:
                self.route = answer
                self.scroll.verticalScrollBar().setValue(0)
            else:
                self.listing, self.problem = False, f"{answer['error']}."
            self.redraw()

        self.engine.ask(came, cmd="route", **play.here())

    # --------------------------------------------------------- drawing

    def redraw(self) -> None:
        """Soon, because the card that was clicked may be about to go."""
        self._later.start()

    def _reorder(self, order: str) -> None:
        self.order = order
        self.redraw()

    def sorted_ways(self) -> list[Way]:
        ways = [*self.ways, *([self.own] if self.own else [])]
        orders = {
            "cheap": lambda way: (-2 if way.best else -1 if way.own else 0, way.left),
            "chance": lambda way: (-way.chance, way.left),
            "now": lambda way: (way.key == NEW, way.now, way.left),
        }
        return sorted(ways, key=orders[self.order])

    def draw(self) -> None:
        if self.play is None or self.pages.currentWidget() is not self.play_page:
            return
        self._draw_side()
        self.heading.setText("Steps to the finished item" if self.listing else "What to use next")
        for part, shown in ((self.orders, not self.listing), (self.tree, not self.listing), (self.steps, not self.listing),
                            (self.back_button, self.listing), (self.list, self.listing)):  # fmt: skip
            part.setVisible(shown)
        if self.listing:
            if self.route and not self.problem:
                self._draw_route()
            return
        self._draw_steps()
        play = self.play
        self.tree.clear()
        done = self.answer is not None and self.answer["do"] == "done"
        self.tree.single = done
        if self.problem:
            self.news.setText(self.problem)
        elif self.answer is None:
            if not self.news.text():
                self.news.setText("Working it out")
            return
        else:
            self.news.setText("" if done else play.last or self._welcome())
        if done:
            self._draw_done()
        elif self.ways:
            self._draw_ways()
        self.tree.place()
        self.tree.update()
        # Words wrap once the cards have their width, so look again after that
        QTimer.singleShot(0, self.tree.place)

    def _welcome(self) -> str:
        if self.play.have is None or self.play.clicks:
            return "Pick a way on the left to see what can happen. Roll it, or click the result you got in the game."
        if self.answer["do"] == "start_over":
            return f"Your item isn't worth finishing. Starting over costs {self.money(self.answer['fresh_spend'])} on average."
        return (f"From your item it takes {self.money(self.answer['spend'])} on average. "
                f"From a white base it's {self.money(self.answer['fresh_spend'])}.")  # fmt: skip

    def _draw_side(self) -> None:
        play, craft = self.play, self.play.craft
        column = self.side_column
        clear(column)
        column.addWidget(self._item_card())
        row = _row()
        row.addWidget(craft_label("The item you want", "title", wrap=False), 1)
        row.addWidget(button("Change", self.change_goal, "small"))
        column.addSpacing(px(6))
        column.addLayout(row)
        grades = {place: play.grade(one) for place, one in play.places().items()}
        mods = mods_of(craft.page)
        for place, (mod, tier) in enumerate(craft.want):
            grade = grades.get(place, 0)
            row = _row(6)
            sign = label("\u25cb" if not grade else "\u2713" if grade == WANTED else "\u21bb" if grade == LIKE else "\u2193", "muted" if not grade else "good" if grade == WANTED else "warning", wrap=False)
            if grade == LIKE:
                sign.setToolTip("Your item has one of another element, which can be turned into this")
            sign.setFixedWidth(px(18))
            row.addWidget(sign, 0, Qt.AlignmentFlag.AlignTop)
            words = _column(box := plain(), 0)
            words.addWidget(label(line(mods[mod]["tiers"][tier - 1][1]), "good" if grade == 1 else ""))
            words.addWidget(label((f"Tier {tier} or better" if tier > 1 else "Tier 1") + f", {SIDES[mods[mod]['side']]}", "small"))
            runes = craft.runes + [mods[one].get("rune", "") for one, _ in craft.want]
            weight, share, sure = crafting.weight_of(craft.page, mod, range(1, tier + 1), craft.level, craft.never, runes)
            if weight:
                words.addWidget(label(f"Weight {weight:,.0f}{f' ({sure})' if sure else ''}, {part_of(share)} of {SIDES[mods[mod]['side']]}es with a plain orb", "small"))
            row.addWidget(box, 1)
            column.addLayout(row)
        if ending := craft.ending():
            have = play.have or {}
            done = (have.get("end") == "finished" or not ("enchant" in craft.finish or craft.finish.get("siphon"))) and (bool(have.get("turned")) or "rune" not in craft.finish)
            row = _row(6)
            sign = label("\u2713" if done else "\u25cb", "good" if done else "muted", wrap=False)
            sign.setFixedWidth(px(18))
            row.addWidget(sign, 0, Qt.AlignmentFlag.AlignTop)
            words = _column(box := plain(), 0)
            words.addWidget(label(ending, "good" if done else ""))
            words.addWidget(label("The finish", "small"))
            row.addWidget(box, 1)
            column.addLayout(row)
        column.addSpacing(px(6))
        column.addWidget(craft_label("This craft", "title"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(px(10))
        grid.setVerticalSpacing(px(3))
        grid.setColumnStretch(0, 1)
        for at, (name, value) in enumerate(self._sums()):
            grid.addWidget(label(name, "muted"), at, 0)
            grid.addWidget(label(value, "strong", wrap=False), at, 1, Qt.AlignmentFlag.AlignRight)
        column.addLayout(grid)
        if self.plan:
            column.addSpacing(px(4))
            column.addWidget(label("What a craft from a white base costs", "small"))
            sim = self.plan["simulated"]
            column.addWidget(Luck(play.spent, [("Lucky", sim["lucky"]), ("Usual", sim["half"]), ("Unlucky", sim["unlucky"])], self.divine))
            self._draw_blue(column)
        for text, role in self._notes():
            column.addWidget(label(text, role))
        column.addStretch(1)

    def _draw_blue(self, column: QVBoxLayout) -> None:
        """Staying blue against the cheapest way."""
        if not self.other or not self.other["ok"]:
            return
        blue = self.play.craft.blue
        stay, mine, other = (self.plan if blue else self.other)["stay"], self.plan["cost"], self.other["cost"]
        if stay < 2 and not blue:
            return  # one modifier on a blue item isn't worth a way of its own
        until = "both are on" if stay == 2 and len(self.play.craft.want) == 2 else "two are on" if stay == 2 else "one is on"
        column.addSpacing(px(4))
        column.addWidget(label(f"Staying blue until {until}", "strong"))
        if blue:
            column.addWidget(label(f"It costs {self.money(mine)} on average, and never gives up a blue item. The cheapest way costs {self.money(other)}.", "small"))
        else:
            column.addWidget(label(f"Augmentation and Annulment in turns, on the same base. It costs {self.money(other)} on average. This way costs {self.money(mine)}.", "small"))
        column.addWidget(button("Plan the cheapest way" if blue else "Plan it that way", self.switch_blue), 0, Qt.AlignmentFlag.AlignLeft)

    def _sums(self) -> list[tuple[str, str]]:
        play, answer = self.play, self.answer
        out = [("Spent so far", self.money(play.spent))]
        if answer:
            done = answer["do"] == "done"
            out.append(("Still to pay, on average", "Nothing" if done else self.money(answer["spend"])))
            if play.have is not None and not done:
                out.append(("Chance this item makes it", "Better to start over" if answer["do"] == "start_over" else odds(answer["finish"])))
        return [*out, ("Clicks", f"{play.clicks:,}"), ("New bases used", f"{play.bases:,}")]

    def _notes(self) -> list[tuple[str, str]]:
        """What the numbers rest on."""
        craft, out = self.play.craft, []
        if self.plan:
            for key, text in (("guessed", "Nobody has measured how often these roll, so their odds are a guess: "),
                              ("borrowed", "Odds taken from similar items: ")):  # fmt: skip
                if self.plan[key]:
                    out.append((text + crafting.names(craft.page, self.plan[key]), "warning" if key == "guessed" else "small"))
        data = crafting.load()
        used = {name for name, _uses, _ex in self.plan["materials"]} if self.plan else set()
        for name in crafting.WORN_ONCE:
            if name in used:
                out.append((f"{name} takes an augment socket for good, and you can only wear one item with it.", "small"))
        if self.prices_from:
            out.append((f"Prices from the exchange at {clock(self.prices_from)}.", "small"))
        else:
            out.append((f"Prices from {data['prices_from']}, until the exchange's are in.", "small"))
        out.append(("Odds are players' estimates from poe2db.tw (CC BY-NC-SA 3.0).", "small"))
        return out

    def _item_card(self) -> QWidget:
        play, craft = self.play, self.play.craft
        rare = bool(play.have and play.have["rare"])
        rarity = "white" if play.have is None or play.have.get("white") else "rare" if rare else "magic"
        card = QFrame()
        card.setProperty("craft", "item")
        card.setProperty("rarity", rarity)
        column = _column(card, 2)
        column.setContentsMargins(1, 1, 1, px(10))
        name = play.name + "\n" + craft.title if rare and play.name else {"white": "", "rare": "Rare ", "magic": "Magic "}[rarity] + craft.title
        title = craft_label(name, "name", rarity=rarity)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(title)
        level = label(f"Item level {craft.level}, {rarity}", "small")
        level.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(level)
        if rarity == "white":
            nothing = label("No modifiers yet", "muted")
            nothing.setAlignment(Qt.AlignmentFlag.AlignCenter)
            nothing.setContentsMargins(0, px(10), 0, px(6))
            column.addWidget(nothing)
            if play.have:
                column.addWidget(label("Rune: " + ", ".join(play.have["runes"]), "small"))
            return card
        for side in (0, 1):
            mine = [one for one in play.entries if one.side == side]
            for one in mine:
                column.addWidget(self._modifier(one))
            left = craft.room(side, rare) + (play.have.get("grown") == SIDES[side]) - len(mine)
            if left > 0:
                text = craft_label(f"{left} open {SIDES[side]}{'es' if left > 1 else ''}", "open")
                text.setContentsMargins(px(66), px(2), px(8), px(2))
                column.addWidget(text)
        if runes := play.have.get("runes"):
            column.addWidget(label("Rune: " + ", ".join(runes), "small"))
        if play.have.get("turned") and not any("Aldur" in rune for rune in runes or ()):
            column.addWidget(label("A rune of Aldur has turned its modifiers", "small"))
        if play.have.get("end"):
            bad = craft_label("Corrupted", "bad")
            bad.setAlignment(Qt.AlignmentFlag.AlignCenter)
            column.addWidget(bad)
        return card

    def _modifier(self, one: Entry) -> QWidget:
        good = self.play.grade(one) == WANTED
        box = plain()
        if one.fresh:
            box.setObjectName("new")
            box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)

            def calm() -> None:  # a short flash
                box.setObjectName("plain")
                box.setStyleSheet("background: transparent;")

            QTimer.singleShot(700, box, calm)
        row = QHBoxLayout(box)
        row.setContentsMargins(px(10), px(3), px(10), px(3))
        row.setSpacing(px(6))
        side = label(SIDES[one.side].capitalize(), "small", wrap=False)
        side.setFixedWidth(px(50))
        row.addWidget(side, 0, Qt.AlignmentFlag.AlignTop)
        words = _column(middle := plain(), 0)
        words.addWidget(craft_label(one.text, "wanted" if good else "mod"))
        if marks := [mark for mark in ("fractured", "desecrated", "crafted") if getattr(one, mark)]:
            words.addWidget(craft_label(", ".join(marks), "mark"))
        row.addWidget(middle, 1)
        tier = f"T{one.tier}" + ("+" if one.about and one.tier > 1 and good else "") if one.tier else ""
        row.addWidget(label(tier + (" \u2713" if good else ""), "good" if good else "small", wrap=False), 0, Qt.AlignmentFlag.AlignTop)
        return box

    def _draw_ways(self) -> None:
        ways = self.sorted_ways()
        best = next((way for way in ways if way.best), ways[0])
        shown = next((way for way in ways if way.key == self.chosen), best)
        for way in ways:
            card = self._way_card(way, best, way is shown)
            card.clicked.connect(lambda key=way.key: self._open_way(key))
            self.tree.way_column.addWidget(card)
            if way is shown:
                self.tree.open = card
        self.tree.way_column.addWidget(button("Use something else", self.show_own))
        self._draw_results(shown)
        for side in (self.tree.ways, self.tree.outs):
            side.show()

    def _open_way(self, key: str) -> None:
        self.chosen, self.more = key, False
        self.redraw()

    def _way_card(self, way: Way, best: Way, shown: bool) -> Choice:
        title = "Start over with a new base" if way.key == NEW else uses(way.move) + (" on a white base" if self.play.have is None else "")
        card = Choice("way", title, best="true" if way.best else "false", open="true" if shown else "false")
        row = QHBoxLayout(card)
        row.setContentsMargins(px(12), px(8), px(12), px(8))
        row.setSpacing(px(12))
        if way.key != NEW:
            row.addWidget(Orbs(way.names[:4], self.pictures), 0, Qt.AlignmentFlag.AlignTop)
        words = _column(middle := plain(), 2)
        words.addWidget(label(title, "strong"))
        facts: list[QWidget] = []
        if way.key == NEW:
            facts.append(label("Gives this item up", "small"))
        else:
            facts.append(label(f"{self.money(way.now)} now", "small"))
            if way.chance > 0:
                text = "Always adds one you want" if way.chance >= 0.995 else f"{odds(way.chance)} to add one you want"
            elif way.ends:
                text = f"{odds(way.ends)} to get the finish you want"
            elif way.move["kind"] in ("vaal", "architect"):
                text = "Makes the next step possible"
            elif way.move["kind"] == "turn":
                text = "Turns its damage"
            else:
                text = OPENS.get(way.names[0], "Lets its own modifiers roll" if way.names[0] in crafting.RUNE_LINES else "Adds none you want yet")
            facts.append(label(text, "good" if max(way.chance, way.ends) > 0.2 else "small"))
            if way.room:
                text = "Prefix or suffix, 50% each" if 0.01 < way.room[0] < 0.99 else f"Always a {SIDES[way.room[0] < 0.5]}"
                if text.startswith("Prefix") and abs(way.room[0] - 0.5) > 0.02:
                    text = f"Prefix {odds(way.room[0])}, suffix {odds(way.room[1])}"
                facts.append(label(text, "small"))
            if way.takes > 0.0005:
                facts.append(craft_label(("Takes" if way.takes > 0.995 else f"{odds(way.takes)} to take") + f" up a {way.takes_side} for good", "warn"))
            if way.loses > 0.0005:
                what = "ruin the item" if way.ruined > way.loses * 0.9 else "lose one you want"
                facts.append(craft_label(f"{odds(way.loses)} to {what}", "bad"))
        for fact in facts:
            words.addWidget(fact)
        row.addWidget(middle, 1)
        price = _column(right := plain(), 0)
        amount = craft_label(self.money(way.spend), "amount", wrap=False)
        amount.setAlignment(Qt.AlignmentFlag.AlignRight)
        price.addWidget(amount)
        more = way.spend - best.spend
        note = label("to finish", "small", wrap=False)
        note.setAlignment(Qt.AlignmentFlag.AlignRight)
        price.addWidget(note)
        if not way.best and abs(more) > best.spend * 0.005:
            extra = label(f"{self.money(more)} more" if more > 0 else "but more clicks", "small", wrap=False)
            extra.setAlignment(Qt.AlignmentFlag.AlignRight)
            price.addWidget(extra)
        if way.best or way.own:
            pill = craft_label("Best" if way.best else "Yours", "pill", wrap=False)
            pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
            price.addWidget(pill, 0, Qt.AlignmentFlag.AlignRight)
            if way.best:
                card.setToolTip("Cheapest on average, with each click counted as 2 Exalted Orbs of your time")
        price.addStretch(1)
        row.addWidget(right)
        return card.finish()

    def _draw_results(self, way: Way) -> None:
        column = self.tree.out_column
        if way.key == NEW:
            column.addWidget(label(f"You keep nothing. A new base costs about {self.money(self.play.craft.cost)}, and the whole "
                                   f"craft {self.money(way.spend)} on average.", "small"))  # fmt: skip
            go = main_button("Start over", self.start_over)
            column.addWidget(go, 0, Qt.AlignmentFlag.AlignLeft)
            return
        row = _row()
        row.addWidget(main_button("Roll it", lambda: self.roll(way)))
        row.addWidget(button("Steps to the end", self.show_route))
        row.addWidget(button("Change the step", lambda: self.show_own(way.names)))
        row.addStretch(1)
        column.addLayout(row)
        for text in way.about:
            column.addWidget(label(text, "small"))
        column.addWidget(label("Or click what you got:", "small"))
        found = results(self.play.craft.page, self.play.have, way, self.answer["do"])
        shown = found
        if not self.more and len(found) > SHOWN:
            likely = sorted(found, key=lambda one: -one.chance * (9 if one.up else 1))[: SHOWN - 1]
            shown = [one for one in found if one in likely]
        for one in shown:
            card = self._result_card(one)
            card.clicked.connect(lambda one=one: self.take(way, one, invent=False))
            column.addWidget(card)
            self.tree.ends.append((card, card.color, one.chance))
        if len(shown) < len(found):
            rest = sum(one.chance for one in found if one not in shown)
            column.addWidget(button(f"{len(found) - len(shown)} more, {odds(rest).lower()} together", self._show_all))

    def _show_all(self) -> None:
        self.more = True
        self.redraw()

    def _result_card(self, one: Result) -> Choice:
        mood = "up" if one.up else "down" if one.down else ""
        card = Choice("out", f"{odds(one.chance)}: {one.text}", mood=mood)
        card.share, card.color = one.chance, {"up": GOOD, "down": BAD}.get(mood, PLAIN)
        row = QHBoxLayout(card)
        row.setContentsMargins(px(12), px(7), px(12), px(9))
        row.setSpacing(px(12))
        chance = craft_label(odds(one.chance), "chance", wrap=False)
        chance.setMinimumWidth(px(66))
        row.addWidget(chance)
        words = _column(middle := plain(), 1)
        words.addWidget(label(one.text[:1].upper() + one.text[1:]))
        if one.do == "done":
            then = "Finished"
        elif one.do == "start_over":
            then = "Then start over"
        else:
            then = f"Then {one.then}, {self.money(one.spend)} left"
        words.addWidget(label(then, "small"))
        row.addWidget(middle, 1)
        return card.finish()

    def _draw_route(self) -> None:
        clear(self.list_column)
        answer, page = self.route, self.play.craft.page
        steps = read_route(page, answer)
        self.news.setText(
            ("Your item isn't worth finishing, so these start from a new white base. " if answer["over"] else "")
            + f"{many_steps(len(steps))} when each one goes well. Misses make you repeat some, so on average it takes "
            f"{self.money(answer['spend'])} and about {max(len(steps), round((answer['left'] - answer['spend']) / answer['effort'])):,} clicks."
        )
        hardest = max(steps, key=lambda step: step.spend)
        for number, step in enumerate(steps, 1):
            self.list_column.addWidget(self._step_card(number, step, step is hardest and len(steps) > 1 and step.spend > answer["spend"] / 2))

    def _step_card(self, number: int, step: Step, hardest: bool) -> QWidget:
        card = QFrame()
        card.setProperty("craft", "step")
        row = QHBoxLayout(card)
        row.setContentsMargins(px(12), px(9), px(12), px(9))
        row.setSpacing(px(12))
        top = Qt.AlignmentFlag.AlignTop
        place = craft_label(str(number), "amount", wrap=False)
        place.setFixedWidth(px(20))
        row.addWidget(place, 0, top)
        row.addWidget(Orbs(step.way.names[:4], self.pictures), 0, top)
        words = _column(middle := plain(), 2)
        first = step.way.move["kind"] == "start"
        words.addWidget(label(uses(step.way.move) + (" on a white base" if first else ""), "strong"))
        words.addWidget(label(f"{'You need' if step.chance < 0.9985 else 'Gives'}: {step.need}", "good"))
        if step.misses:
            words.addWidget(label("If it misses: " + ", ".join(f"{what} ({odds(chance).lower()})" for chance, what in step.misses[:3]), "small"))
        words.addWidget(label(f"{step.have} of {len(self.play.craft.want)} wanted modifiers on the item after this", "small"))
        row.addWidget(middle, 1)
        numbers = _column(right := plain(), 0)
        for text, kind in ((odds(step.chance), "chance"), (self.money(step.spend), "amount")):
            one = craft_label(text, kind, wrap=False)
            one.setAlignment(Qt.AlignmentFlag.AlignRight)
            numbers.addWidget(one)
        note = label("with the misses" if step.spend > step.way.now * 1.01 else "once", "small", wrap=False)
        note.setAlignment(Qt.AlignmentFlag.AlignRight)
        numbers.addWidget(note)
        if hardest:
            numbers.addSpacing(px(3))
            numbers.addWidget(craft_label("Most of the cost", "pill", wrap=False), 0, Qt.AlignmentFlag.AlignRight)
        numbers.addStretch(1)
        row.addWidget(right)
        return card

    def _draw_done(self) -> None:
        card = QFrame()
        card.setProperty("craft", "done")
        column = _column(card, 10, (22, 22, 22, 22))
        title = craft_label("Finished", "finished")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(title)
        spent, clicks = self.play.spent, self.play.clicks
        text = f"You spent {self.money(spent)} in {clicks:,} clicks."
        if self.plan and clicks:
            sim = self.plan["simulated"]
            if spent <= sim["lucky"]:
                text += " Only 1 in 10 crafts from a white base is this cheap."
            elif spent <= sim["half"]:
                text += " That's cheaper than half of all crafts from a white base."
            elif spent <= sim["unlucky"]:
                text += " More than half of all crafts from a white base cost less."
            else:
                text += " Only 1 in 10 crafts from a white base costs this much."
        elif not clicks:
            text = "This item already has everything you want."
        words = label(text)
        words.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(words)
        row = _row()
        row.addStretch(1)
        row.addWidget(main_button("Craft another", self.again))
        row.addWidget(button("Change what you want", self.change_goal))
        row.addStretch(1)
        column.addLayout(row)
        self.tree.way_column.addWidget(card)
        self.tree.ways.show()

    def _draw_steps(self) -> None:
        column, log_ = self.steps_column, self.play.log
        clear(column)
        row = _row()
        row.addWidget(craft_label("Your steps, newest first", "title", wrap=False))
        back = button("Undo", self.undo, "small")
        back.setEnabled(bool(self.play.undo))
        row.addWidget(back)
        row.addStretch(1)
        column.addLayout(row)
        if not log_:
            column.addWidget(label("None yet", "small"))
            return
        grid = QGridLayout()
        grid.setSpacing(px(6))
        across = 3
        for index, (what, result, mood) in enumerate(reversed(log_[-12:])):
            card = QFrame()
            card.setProperty("craft", "step")
            card.setProperty("mood", mood)
            words = _column(card, 0, (10, 4, 10, 5))
            words.addWidget(label(what))
            if result:
                words.addWidget(label(result, "small"))
            words.addStretch(1)
            grid.addWidget(card, index // across, index % across)
        for at in range(across):
            grid.setColumnStretch(at, 1)
        column.addLayout(grid)


def many_steps(count: int) -> str:
    return "1 step" if count == 1 else f"{count} steps"


# ------------------------------------------------------------------- pages


class Page(QWidget):
    """One that's open instead of the craft, with a way back."""

    def __init__(self, window: CraftWindow, title: str):
        super().__init__()
        self.window_ = window
        self.column = _column(self, 10, (20, 14, 20, 16))
        row = _row()
        self.title = craft_label(title, "title", wrap=False)
        row.addWidget(self.title, 1)
        row.addWidget(button("Back", window.show_play, "small"))
        self.column.addLayout(row)


class ImportPage(Page):
    """An item copied in the game, read into a plan."""

    def __init__(self, window: CraftWindow):
        super().__init__(window, "Import item")
        self.read: dict | None = None
        self.column.addWidget(label(
            "In the game, hold the mouse over the item and press Ctrl+Alt+C. Then paste it here with Ctrl+V. Plain Ctrl+C works "
            f"too, but doesn't say which modifiers are prefixes. Or press {window.settings.craft_key} while the mouse is over the item.",
            "muted",
        ))  # fmt: skip
        self.text = QPlainTextEdit()
        self.text.setAccessibleName("Item text from the game")
        self.text.setPlaceholderText("Paste the item here")
        self.text.textChanged.connect(self.look)
        self.column.addWidget(self.text, 2)
        self.says = label("")
        self.column.addWidget(self.says)
        row = _row()
        self.update_button = main_button("Go on with this item", self.go_on)
        self.plan_button = main_button("Plan from this item", self.plan)
        self.json_button = button("Show as JSON", self.show_json)
        self.copy_button = button("Copy JSON", lambda: QGuiApplication.clipboard().setText(self.json.toPlainText()))
        for one in (self.update_button, self.plan_button, self.json_button, self.copy_button):
            row.addWidget(one)
        row.addStretch(1)
        self.column.addLayout(row)
        self.hint = label("Go on keeps what you want and what you've spent, and only updates the item.", "small")
        self.column.addWidget(self.hint)
        self.json = QPlainTextEdit()
        self.json.setReadOnly(True)
        self.json.setAccessibleName("The item as JSON")
        self.column.addWidget(self.json, 3)
        self.column.addStretch(0)
        self.show_json(False)

    def start(self, text: str) -> None:
        self.show_json(False)
        self.text.setPlainText(text)
        self.look()
        self.text.setFocus()

    def show_json(self, on: bool | None = None) -> None:
        on = not self.json.isVisibleTo(self) if on is None else on
        self.json.setVisible(on)
        self.copy_button.setVisible(on)
        self.json_button.setText("Hide the JSON" if on else "Show as JSON")

    def look(self) -> None:
        text = self.text.toPlainText()
        self.read, self.problem = None, ""
        if text.strip():
            try:
                self.read = crafting.read_item(text)
            except crafting.CraftError as error:
                self.problem = f"{error}.".replace("..", ".")
            except Exception:  # an item nobody has seen yet must not close the window
                log.exception("Couldn't read an item")
                self.problem = "Couldn't read that."
        read = self.read
        if read:
            words = f"{read['name']}: {read['rarity'].lower()} {read['type']} with {len(read['mods'])} modifiers, item level {read['level']}."
            if read["unread"]:
                words += f" Not known: {'; '.join(map(line, read['unread']))}."
            self.says.setText(words)
        else:
            self.says.setText(self.problem)
        self.says.setProperty("role", "good" if read else "warning")
        self.says.style().polish(self.says)
        self.json.setPlainText(json.dumps(read, indent=2, ensure_ascii=False) if read else "")
        play = self.window_.play
        same = bool(read and play and play.craft.page == read["item"] and self._same_base(play.craft, read))
        self.update_button.setVisible(same)
        self.hint.setVisible(same)
        self.plan_button.setEnabled(bool(read))
        self.plan_button.setProperty("due", "false" if same else "true")
        self.plan_button.style().polish(self.plan_button)

    @staticmethod
    def _same_base(craft: Craft, read: dict) -> bool:
        return (craft.limits, craft.never, craft.more_quality) == (read["limits"], read["never"], read["more_quality"])

    def go_on(self) -> None:
        window, play, read = self.window_, self.window_.play, self.read
        window._before()
        play.load(read)
        play.last = f"Your item is up to date: {read['name']}."
        sockets = max(play.craft.holes, read["sockets"])
        changed = play.craft.level != read["level"] or set(read["runes"]) - set(play.craft.runes) or sockets != play.craft.holes
        play.craft.sockets = sockets
        play.craft.level, play.craft.base = read["level"], read["base"]
        play.craft.runes = [rune for rune in crafting.RUNE_LINES if rune in (*play.craft.runes, *read["runes"])]
        if changed:
            window.solve()
        else:
            window.ask_next()
        window.show_play()

    def plan(self) -> None:
        read, window = self.read, self.window_
        craft = Craft(read["item"], read["base"], read["level"], limits=read["limits"], never=read["never"],
                      more_quality=read["more_quality"], runes=read["runes"], sockets=read["sockets"])  # fmt: skip
        if window.play:
            craft.cost, craft.careful, craft.blue = window.play.craft.cost, window.play.craft.careful, window.play.craft.blue
        window.goal_page.start(craft, read)
        window.pages.setCurrentWidget(window.goal_page)


class GoalPage(Page):
    """What to make: the item type, and the modifiers it should get."""

    ANY = "Any other base"

    def __init__(self, window: CraftWindow):
        super().__init__(window, "The item you want")
        self.craft = Craft("Rings")
        self.item: dict | None = None  # one that was imported
        self.keep = False  # the same craft with another goal
        self.goal: dict[int, int] = {}
        self._filling = False

        items = crafting.load()["items"]
        top = _row(14)
        self.captions: dict[str, QWidget] = {}
        self.types = QComboBox()
        self.types.setAccessibleName("Item type")
        for page, info in sorted(items.items(), key=lambda one: one[1]["name"]):
            self.types.addItem(info["name"], page)
        self.types.setMaxVisibleItems(20)
        self.types.currentIndexChanged.connect(self._type_changed)
        self.bases = QComboBox()
        self.bases.setAccessibleName("Base")
        self.bases.currentIndexChanged.connect(self._base_changed)
        self.fixed = label("", "strong", wrap=False)
        self.level = Stepper("item level", 1, 100, 82)
        self.level.changed.connect(self._level_changed)
        self.cost = Stepper("price of a white base", 0, 9999, 5, "ex")
        self.sockets = Stepper("augment sockets", 0, 6, 0)
        self.sockets.setToolTip("How many augment sockets the item has or can get. An Artificer's Orb adds one. Special runes need one each")
        for name, widget in (("Item", self.types), ("Base", self.bases), ("", self.fixed), ("Item level", self.level),
                             ("A white base costs", self.cost), ("Augment sockets", self.sockets)):  # fmt: skip
            both = _row(8)
            if name:
                text = label(name, "muted", wrap=False)
                both.addWidget(text)
                self.captions[name] = text
            both.addWidget(widget)
            top.addLayout(both)
        top.addStretch(1)
        self.column.addLayout(top)

        self.find = QLineEdit()
        self.find.setPlaceholderText("Search modifiers")
        self.find.setAccessibleName("Search modifiers")
        self.find.setClearButtonEnabled(True)
        self.find.textChanged.connect(self._search)
        self.orb = QComboBox()
        self.orb.setAccessibleName("Show weights for")
        self.orb.setToolTip("Greater and Perfect orbs can't give low tiers, so the others come more often.\n"
                            "If all tiers of a modifier are too low for the orb, its best one can still come.\n"
                            "This only changes the numbers shown here. The plan always counts with the orb it uses")  # fmt: skip
        for name, floor in crafting.ORBS.items():
            self.orb.addItem(f"{name}, level {floor} or higher" if floor else name, floor)
        self.orb.currentIndexChanged.connect(lambda _at: self._weigh())
        finding = _row(8)
        finding.addWidget(self.find, 1)
        finding.addSpacing(px(8))
        finding.addWidget(label("Weights with", "muted", wrap=False))
        finding.addWidget(self.orb)
        self.column.addLayout(finding)
        lists = _row(16)
        self.heads, self.totals, self.lists = [], [], []
        for side in (0, 1):
            box = _column(holder := plain(), 4)
            head = label("", "strong")
            self.heads.append(head)
            total = label("", "small", wrap=False)
            self.totals.append(total)
            both = _row()
            both.addWidget(head, 1)
            both.addWidget(total)
            box.addLayout(both)
            inside = QWidget()
            _column(inside, 0, (8, 2, 8, 2))
            area = scrolled(inside)
            area.setStyleSheet("QScrollArea { border: 1px solid #463439; }")
            self.lists.append(area)
            box.addWidget(area, 1)
            lists.addWidget(holder, 1)
        self.column.addLayout(lists, 1)
        about = label("Click a weight for every tier. Weights are players' estimates from poe2db.tw (CC BY-NC-SA 3.0), because the game doesn't publish its own.", "small")
        about.setToolTip("The share is how often an orb that adds a prefix, or a suffix, gives this one on an item of this level.\n"
                         "It goes up once other modifiers are on, because an item can't get the same kind twice.\n"
                         "\"similar item\": nobody measured it on this item type, so it's the weight from one like it. \"guess\": nobody measured it at all.")  # fmt: skip
        self.column.addWidget(about)

        ends = _row(14)
        self.finish, self.turn = QComboBox(), QComboBox()
        for name, widget, tip in (
            ("Finish with", self.finish, "Once the item has every modifier you want. A Vaal Orb corrupts it, and most of them miss, so this costs many items"),
            ("Turn its damage into", self.turn, "A rune of Aldur in a free socket turns every fire, cold and lightning modifier at the end. Pick the modifiers as they are before that"),
        ):  # fmt: skip
            widget.setAccessibleName(name)
            widget.setToolTip(tip)
            widget.setMaxVisibleItems(20)
            widget.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
            text = label(name, "muted", wrap=False)
            self.captions[name] = text
            both = _row(8)
            both.addWidget(text)
            both.addWidget(widget)
            ends.addLayout(both)
        ends.addStretch(1)
        self.column.addLayout(ends)
        self.careful = QCheckBox("Only plan steps that can't lose a modifier you want, or ruin the item")
        self.blue = QCheckBox("Keep the item blue until two of them are on")
        self.blue.setToolTip("With Augmentation and Annulment in turns, and without giving up the base. It usually costs more")
        self.breach = QCheckBox(f"{BREACH} may give up a prefix for 40% quality")
        self.putrefy = QCheckBox(f"{PUTREFACTION} may be used, which corrupts the item")
        self.runes = [QCheckBox(f"{crafting.RUNES[0]}: a fourth suffix"), QCheckBox(f"{crafting.RUNES[1]}: a second crafted modifier")]
        self.aldur = QCheckBox("A rune of Aldur may turn damage into the element you want")
        for one in self.runes:
            one.setToolTip("Takes an augment socket for good, and you can only wear one item with it")
        options = _row(24)
        for side in ((self.careful, self.blue, self.breach, self.putrefy), (*self.runes, self.aldur)):
            part = QVBoxLayout()
            part.setSpacing(px(4))
            for one in side:
                one.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                part.addWidget(one)
            part.addStretch(1)
            options.addLayout(part)
        options.addStretch(1)
        self.column.addLayout(options)
        self.runes[0].toggled.connect(lambda _on: self._heads())
        self.says = label("", "muted")
        self.column.addWidget(self.says)
        row = _row()
        self.plan_button = main_button("Plan this", self.plan)
        row.addWidget(self.plan_button)
        row.addStretch(1)
        self.column.addLayout(row)
        self.rows: dict[int, QWidget] = {}
        self.tiers: dict[int, QComboBox] = {}
        self.weights: dict[int, QWidget] = {}
        self.details: dict[int, QWidget] = {}  # every tier of a modifier, once its weight was clicked

    def start(self, craft: Craft, item: dict | None, keep: bool = False) -> None:
        self._filling = True
        self.craft, self.item, self.keep = craft, item, keep
        self.goal = {mod: tier for mod, tier in craft.want}
        self.says.setText("")
        if item:  # its best ones are likely what it's for
            for mod in item["mods"]:
                if "mod" in mod and mod["tier"] <= 2 and len(self.goal) < 6:
                    self.goal[mod["mod"]] = mod["tier"]
            if self.goal:
                self._tell("The best modifiers your item has are ticked. Add what it still needs.")
        fixed = bool(item or keep)
        for one in (self.types, self.bases, self.captions["Item"], self.captions["Base"]):
            one.setVisible(not fixed)
        self.fixed.setVisible(fixed)
        self.fixed.setText(craft.title)
        self.level.setEnabled(not item)
        self.types.setCurrentIndex(self.types.findData(craft.page))
        self._fill_bases()
        self.level.set(craft.level)
        self.cost.set(round(craft.cost))
        self.sockets.set(craft.holes)
        self._fill_finish()
        self.careful.setChecked(craft.careful)
        self.blue.setChecked(craft.blue)
        self.breach.setChecked(craft.breach)
        self.putrefy.setChecked(craft.putrefy)
        self.aldur.setChecked(any("Aldur" in rune for rune in craft.runes))
        for rune, box in zip(crafting.RUNES, self.runes):
            box.setChecked(rune in craft.runes)
            box.setEnabled(not (item and rune in item["runes"]))
        self._filling = False
        self.find.clear()
        self._fill()
        self.find.setFocus()

    def _fill_finish(self) -> None:
        """What can come after the last modifier."""
        craft = self.craft
        self.finish.clear()
        self.finish.addItem("Nothing more", {})
        enchants = craft.info.get("enchants", [])
        for upgraded in (False, True):
            for at, one in enumerate(enchants):
                if not upgraded or one.get("upgraded"):
                    text = line(one["upgraded"] if upgraded else one["text"])
                    self.finish.addItem(f"Corrupted: {text}" + (", upgraded" if upgraded else ""), {"enchant": at, "upgraded": upgraded})
        if craft.page in ("Rings", "Amulets"):
            self.finish.addItem(f"Corrupted: {crafting.SIPHONER}, one modifier less and higher numbers", {"siphon": True})
        now = {key: value for key, value in craft.finish.items() if key != "rune"}
        self.finish.setCurrentIndex(next((at for at in range(self.finish.count()) if self.finish.itemData(at) == now), 0))
        self.turn.clear()
        self.turn.addItem("Leave it as it is", "")
        for element, rune in crafting.turning_runes(craft.page).items():
            self.turn.addItem(f"{element.capitalize()} ({rune})", rune)
        self.turn.setCurrentIndex(max(0, self.turn.findData(craft.finish.get("rune", ""))))
        for name, widget in (("Finish with", self.finish), ("Turn its damage into", self.turn)):
            widget.setVisible(widget.count() > 1)
            self.captions[name].setVisible(widget.count() > 1)

    def _fill_bases(self) -> None:
        special = [name for name, base in crafting.rules()["bases"].items() if base["type"] == self.craft.page]
        self.bases.clear()
        self.bases.addItem(self.ANY, "")
        for name in special:
            self.bases.addItem(name, name)
        self.bases.setCurrentIndex(max(0, self.bases.findData(self.craft.base)))
        shown = bool(special) and not (self.item or self.keep)
        self.bases.setVisible(shown)
        self.captions["Base"].setVisible(shown)

    def _type_changed(self) -> None:
        if self._filling:
            return
        self._filling = True
        self.craft = Craft(self.types.currentData(), level=self.craft.level, cost=self.craft.cost)
        self.goal = {}
        self._fill_bases()
        self._fill_finish()
        self.sockets.set(self.craft.holes)
        self._filling = False
        self._fill()

    def _base_changed(self) -> None:
        if self._filling or self.bases.currentData() is None:
            return
        self.craft.on_base(self.bases.currentData())
        self.sockets.set(self.craft.holes)
        self._fill()

    def _level_changed(self, level: int) -> None:
        if not self._filling:
            self.craft = Craft(**{**self.craft.__dict__, "level": level})
            self._fill()

    def _fill(self) -> None:
        """The modifiers this base can have, the ones on the item and the wanted ones first."""
        craft = self.craft
        mods = mods_of(craft.page)
        on_item = {mod["mod"]: mod["tier"] for mod in self.item["mods"] if "mod" in mod} if self.item else {}
        self.goal = {mod: tier for mod, tier in self.goal.items() if mod not in craft.never and self._tiers(mod)}
        self.rows, self.tiers, self.weights, self.details = {}, {}, {}, {}
        for side, area in enumerate(self.lists):
            inside = QWidget()
            column = _column(inside, 0, (8, 2, 8, 2))
            can = [index for index, mod in enumerate(mods) if mod["side"] == side and index not in craft.never and self._tiers(index)]
            for index in sorted(can, key=lambda index: (index not in self.goal, index not in on_item, bool(crafting.source(mods[index])), bool(mods[index].get("desecrated")), bool(mods[index].get("only")))):
                row = plain()
                inner = QHBoxLayout(row)
                inner.setContentsMargins(0, 0, 0, 0)
                inner.setSpacing(px(8))
                kind = crafting.source(mods[index])
                mine = f"On your item, tier {on_item[index]}" if index in on_item else ""
                words = line(mods[index]["tiers"][self._tiers(index)[0] - 1][1])
                inner.addWidget(tick(words, index in self.goal, lambda on, index=index: self._pick(index, on), ". ".join(filter(None, (mine, kind)))), 1)
                weight = self.weights[index] = button("", lambda index=index: self._show_tiers(index))
                weight.setProperty("craft", "weight")
                weight.setCursor(Qt.CursorShape.PointingHandCursor)
                inner.addWidget(weight, 0, Qt.AlignmentFlag.AlignVCenter)
                column.addWidget(row)
                self.rows[index] = row
                if index in self.goal:
                    self._add_tiers(index)
            column.addStretch(1)
            area.setWidget(inside)
        rune = craft.info["cap"] == 3
        for box in self.runes:
            box.setVisible(rune)
        for one in (self.sockets, self.captions["Augment sockets"]):
            one.setVisible(rune and bool(craft.info["sockets"] or craft.holes))
        self.blue.setVisible(craft.info["cap"] > 1)
        self.aldur.setVisible(bool(crafting.turning_runes(craft.page)))
        self.putrefy.setVisible(bool(craft.info["bone"]))
        self.breach.setVisible(any(one["name"] == BREACH for one in craft.info["essences"]))
        self._heads()
        self._search(self.find.text())

    def _tiers(self, mod: int) -> list[int]:
        """The ones an item of this level can have."""
        return [at for at, tier in enumerate(mods_of(self.craft.page)[mod]["tiers"], 1) if tier[0] <= self.craft.level]

    def _add_tiers(self, mod: int) -> None:
        can = self._tiers(mod)
        if len(can) < 2:
            self.goal[mod] = can[0]
            return
        box = QComboBox()
        box.setAccessibleName("Lowest tier that's good enough")
        tiers = mods_of(self.craft.page)[mod]["tiers"]
        for tier in can:
            box.addItem(f"T{tier}" + (" or better" if tier > can[0] else ""), tier)
            box.setItemData(box.count() - 1, line(tiers[tier - 1][1]), Qt.ItemDataRole.ToolTipRole)
        box.setCurrentIndex(max(0, box.findData(self.goal[mod])))
        self.goal[mod] = box.currentData()
        box.currentIndexChanged.connect(lambda _at: (self.goal.update({mod: box.currentData()}), self._weigh()))
        self.rows[mod].layout().insertWidget(1, box, 0, Qt.AlignmentFlag.AlignVCenter)
        self.tiers[mod] = box

    def _room(self, side: int) -> int:
        craft = Craft(self.craft.page, limits=self.craft.limits, runes=[crafting.RUNES[0]] if self.runes[0].isChecked() else [])
        # A Liquid Contempt trades a place on one side for one on the other
        trade = any(crafting.grants(mods_of(craft.page)[one["mod"]]) == SIDES[side] for one in craft.info["essences"])
        other = Craft.room(craft, 1 - side)
        return craft.room(side) + (trade and self._count(side) >= craft.room(side) and self._count(1 - side) < other)

    def _count(self, side: int) -> int:
        return sum(mods_of(self.craft.page)[mod]["side"] == side for mod in self.goal)

    def _heads(self) -> None:
        for side, head in enumerate(self.heads):
            head.setText(f"{('Prefixes', 'Suffixes')[side]} ({self._count(side)} of {self._room(side)})")
        self.plan_button.setEnabled(bool(self.goal))
        self._weigh()

    def _weight(self, mod: int, tiers: range) -> tuple[float, float, str]:
        mods = mods_of(self.craft.page)
        runes = [*(self.item or {}).get("runes", []), *(mods[one].get("rune", "") for one in self.goal)]
        return crafting.weight_of(self.craft.page, mod, tiers, self.craft.level, self.craft.never, runes, self.orb.currentData())

    def _weigh(self) -> None:
        """The weight of each modifier: of the tiers that are good enough for a wanted one, and of all for the others."""
        mods = mods_of(self.craft.page)
        for mod, show in self.weights.items():
            weight, share, sure = self._weight(mod, range(1, self.goal.get(mod, len(mods[mod]["tiers"])) + 1))
            show.setText(f"{weight:,.0f} \u00b7 {part_of(share)}" + (f"\n{sure}" if sure else "") if weight else "no weight")
            show.setToolTip("The weight of the tiers you want, and its share" if mod in self.goal else "The weight of all its tiers, and its share")
            if not weight:
                show.setToolTip("No orb rolls this by chance from all the others, so it has no weight")
            sure = sure if weight else "none"
            if show.property("sure") != sure:
                show.setProperty("sure", sure)
                show.style().polish(show)
        for side, total in enumerate(self.totals):
            every = [weight / share for mod in self.weights if mods[mod]["side"] == side and not mods[mod].get("rune")
                     for weight, share, _ in [self._weight(mod, range(1, 100))] if weight]  # fmt: skip
            total.setText(f"Weight and share, {every[0]:,.0f} in all" if every else "")
        for mod in self.details:
            self._fill_tiers(mod)

    def _show_tiers(self, mod: int) -> None:
        if mod in self.details:
            box = self.details.pop(mod)
            box.hide()
            box.deleteLater()
            return
        box = self.details[mod] = plain()
        _column(box, 0, (28, 0, 0, 6))
        column = self.rows[mod].parentWidget().layout()
        column.insertWidget(column.indexOf(self.rows[mod]) + 1, box)
        self._fill_tiers(mod)

    def _fill_tiers(self, mod: int) -> None:
        outer = self.details[mod].layout()
        clear(outer)
        table = plain()
        grid = QGridLayout(table)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(px(10))
        grid.setVerticalSpacing(px(2))
        grid.setColumnStretch(1, 1)
        one_of = mods_of(self.craft.page)[mod]
        rolls = crafting.rollable(one_of, self.craft.level, self.orb.currentData()) if not crafting.source(one_of) or one_of.get("rune") else self._tiers(mod)
        for at, (level, text, *_) in enumerate(one_of["tiers"], 1):
            weight, share, sure = self._weight(mod, range(at, at + 1))
            can = at in rolls
            for place, (words, wraps) in enumerate((
                (f"T{at}", False), (line(text), True), (f"level {level}", False), (f"{weight:,.0f}" if weight else "", False),
                (part_of(share) if weight else "" if can else "too high" if level > self.craft.level else "too low", False), (sure, False),
            )):  # fmt: skip
                one = craft_label(words, "open", wraps) if not can else label(words, "warning" if place == 5 and sure == "guess" else "small", wraps)
                if not can and place < 3:
                    font = one.font()
                    font.setStrikeOut(True)
                    one.setFont(font)
                grid.addWidget(one, at - 1, place, Qt.AlignmentFlag.AlignTop | (Qt.AlignmentFlag.AlignRight if place > 1 else Qt.AlignmentFlag(0)))
        outer.addWidget(table)

    def _pick(self, mod: int, on: bool) -> None:
        side = mods_of(self.craft.page)[mod]["side"]
        box = self.rows[mod].layout().itemAt(0).widget().box
        if on and mod not in self.goal:
            if self._count(side) >= self._room(side):
                room = self._room(side)
                self._tell(f"This item has room for {room} {SIDES[side]}{'es' if room != 1 else ''}.", True)
                box.setChecked(False)
                return
            self.goal[mod] = self._tiers(mod)[0]
            self._add_tiers(mod)
            self._tell("")
        elif not on and mod in self.goal:
            del self.goal[mod]
            if tiers := self.tiers.pop(mod, None):
                tiers.hide()
                tiers.deleteLater()
        self._heads()

    def _search(self, text: str) -> None:
        words = text.lower().split()
        mods = mods_of(self.craft.page)
        for mod, row in self.rows.items():
            name = f"{line(mods[mod]['tiers'][0][1])} {crafting.source(mods[mod])} {'desecrated' if mods[mod].get('desecrated') else ''}".lower()
            row.setVisible(all(word in name for word in words))
            if mod in self.details:
                self.details[mod].setVisible(not row.isHidden())

    def _tell(self, text: str, bad: bool = False) -> None:
        self.says.setText(text)
        self.says.setProperty("role", "warning" if bad else "muted")
        self.says.style().polish(self.says)

    def say(self, text: str, bad: bool = False) -> None:
        self._tell(text, bad)
        self.plan_button.setEnabled(bad)

    def plan(self) -> None:
        craft = Craft(**{**self.craft.__dict__, "want": [[mod, tier] for mod, tier in self.goal.items()], "cost": self.cost.value, "level": self.level.value})
        craft.careful = self.careful.isChecked()
        craft.blue = self.blue.isChecked() and not self.blue.isHidden()
        craft.breach = self.breach.isChecked() and not self.breach.isHidden()
        craft.putrefy = self.putrefy.isChecked() and not self.putrefy.isHidden()
        craft.runes = [rune for rune, box in zip(crafting.RUNES, self.runes) if box.isChecked() and not box.isHidden()]
        # What the item has in it already, and the ones that turn damage
        craft.runes += [rune for rune in (self.item or {}).get("runes", []) if rune not in craft.runes]
        if self.aldur.isChecked() and not self.aldur.isHidden():
            craft.runes += [rune for rune in crafting.turning_runes(craft.page).values() if rune not in craft.runes]
        craft.sockets = self.sockets.value if self.sockets.value != craft.info["sockets"] else None
        craft.finish = dict(self.finish.currentData() or {}) | ({"rune": self.turn.currentData()} if self.turn.currentData() else {})
        if self.item and self.item["corrupted"] and not ({"enchant", "siphon"} & set(craft.finish)):
            self._tell("This item is corrupted, so only what you pick under Finish with can still change it.", True)
            return
        self.window_.begin(craft, self.item, self.keep)


class OwnPage(Page):
    """A step the player thinks up: whether the game allows it, and what comes of it."""

    def __init__(self, window: CraftWindow):
        super().__init__(window, "Your own step")
        self.column.addWidget(label("Pick anything. You see if the game allows it on your item, and what comes of it.", "muted"))
        self.steps: list[list[str]] | None = None  # every set of materials that makes a step
        self.mine: list[str] = []
        self.turn = 0
        sides = _row(18)
        left = _column(holder := plain(), 8)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Search materials")
        self.find.setAccessibleName("Search materials")
        self.find.setClearButtonEnabled(True)
        self.find.textChanged.connect(self.fill)
        left.addWidget(self.find)
        self.list = QListWidget()
        self.list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.list.itemClicked.connect(self._picked)
        left.addWidget(self.list, 1)
        sides.addWidget(holder, 2)
        self.inside = QWidget()
        self.says = _column(self.inside, 8, (0, 0, 10, 0))
        sides.addWidget(scrolled(self.inside), 3)
        self.column.addLayout(sides, 1)

    def forget(self) -> None:
        """Another craft has other steps."""
        self.steps = None

    def start(self, names: list[str]) -> None:
        self.mine = list(names)
        self.find.clear()
        self.fill()
        if self.steps is None:
            def came(answer: dict) -> None:
                if answer["ok"]:
                    self.steps = answer["steps"]
                    self.fill()
                    self.ask()

            self.window_.engine.ask(came, cmd="steps")
        self.ask()
        self.find.setFocus()

    def fill(self) -> None:
        self.list.clear()
        if self.steps is None or self.window_.play is None:
            return
        page = self.window_.play.craft.page
        text = self.find.text().lower()
        main = {step[0] for step in self.steps}
        usable = {name for step in self.steps for name in step}
        rank = lambda name: (0 if "Orb" in name else 1 if any(word in name for word in ("Rib", "Collar", "Jaw", "Bone", "Hide")) else 2)  # noqa: E731
        grade = lambda name: name.removeprefix("Greater ").removeprefix("Perfect ")  # noqa: E731
        order = sorted(usable, key=lambda name: (rank(name), grade(name), self.window_.price_of(name) or 0))
        parts = [("Changes this item", [name for name in order if name in main]), ("Goes with one of those", [name for name in order if name not in main])]
        if text:
            known = crafting.rules()["materials"]
            parts.append(("Can't be used here", [name for name, row in known.items() if name not in usable and row["status"] != "other"]))
        for title, names in parts:
            names = [name for name in names if text in name.lower()]
            if not names:
                continue
            head = QListWidgetItem(title)
            head.setFlags(Qt.ItemFlag.NoItemFlags)
            head.setSizeHint(QSize(0, px(32)))
            head.setForeground(QColor("#e2b9bd"))
            self.list.addItem(head)
            for name in names[:80]:
                price = self.window_.price_of(name) if name in usable else None
                row = QListWidgetItem(name + (f"   {self.window_.money(price)}" if price else ""))
                row.setData(Qt.ItemDataRole.UserRole, name)
                row.setSizeHint(QSize(0, px(30)))
                if name not in usable:
                    row.setForeground(QColor("#a5968f"))
                    row.setToolTip(crafting.why_not([name], page))
                self.list.addItem(row)
                if self.mine and name == self.mine[0]:
                    self.list.setCurrentItem(row)
        if not self.list.count():
            self.list.addItem("No material has that name")

    def _picked(self, row: QListWidgetItem) -> None:
        if name := row.data(Qt.ItemDataRole.UserRole):
            self.mine = [name]
            self.ask()

    def _with(self, name: str) -> None:
        self.mine = [one for one in self.mine if one != name] if name in self.mine else [*self.mine, name]
        self.ask()

    def _instead(self, main: str, name: str) -> None:
        """An omen was picked first, and now what it goes with."""
        sets = sorted((step for step in self.steps if step[0] == main and name in step), key=len)
        self.mine = list(sets[0])
        self.fill()
        self.ask()

    def ask(self) -> None:
        self.turn += 1
        turn, mine, window = self.turn, list(self.mine), self.window_
        if not mine or self.steps is None:
            self._show(None)
            return
        if why := crafting.why_not(mine, window.play.craft.page):
            self._show({"possible": False, "why": why})
            return
        if not any(step[0] == mine[0] for step in self.steps):
            why = next((why for word, why in ON_ITS_OWN.items() if word in mine[0]), "")
            if why:
                self._show({"possible": False, "why": why}, hosts=sorted({step[0] for step in self.steps if mine[0] in step}))
                return

        def came(answer: dict) -> None:
            if turn == self.turn:
                self._show(answer["yours"] if answer["ok"] else {"possible": False, "why": answer["error"]})

        window.engine.ask(came, cmd="next", use=mine, ways=1, **window.play.here())

    def _show(self, yours: dict | None, hosts: list[str] = ()) -> None:
        column, window, mine = self.says, self.window_, self.mine
        clear(column)
        if yours is None:
            column.addWidget(label("Pick a material on the left." if self.steps is not None else "Getting the materials", "muted"))
            column.addStretch(1)
            return
        main = mine[0]
        column.addWidget(label(main, "heading"))
        if does := crafting.rules()["materials"].get(main, {}).get("does"):
            column.addWidget(label(does, "muted"))
        with_ = list(dict.fromkeys(name for step in self.steps if step[0] == main for name in step[1:]))
        if hosts:
            column.addWidget(label(f"{yours['why'].rstrip('.')}."))
            self._choices(column, [(name, name, False, lambda name=name: self._instead(name, main)) for name in hosts])
            column.addStretch(1)
            return
        if with_:
            column.addWidget(label("Together with", "strong"))
            self._choices(column, [(name, name.removeprefix("Omen of "), name in mine, lambda name=name: self._with(name)) for name in with_])
        if not yours["possible"]:
            column.addWidget(craft_label("Not possible", "bad"))
            column.addWidget(label(f"{yours['why'].rstrip('.')}."))
            column.addStretch(1)
            return
        play = window.play
        way = read_way(play.craft.page, play.have, yours, OWN)
        column.addWidget(label("Possible", "good"))
        best = next((one for one in window.ways if one.best), None)
        text = f"Costs {window.money(way.now)} now and {window.money(way.spend)} to finish on average"
        if best and way.spend > best.spend * 1.005:
            text += f", {window.money(way.spend - best.spend)} more than the best way"
        column.addWidget(label(f"{text}."))
        for words in way.about:
            column.addWidget(label(words, "small"))
        if "Omen of Whittling" in mine and (low := play.lowest(way.move.get("side"))):
            column.addWidget(label(f"Removes {line(low.text)}, the modifier with the lowest level."))
        if yours.get("unpriced"):
            column.addWidget(label(f"No price is known for {', '.join(yours['unpriced'])}, so it isn't counted.", "warning"))
        if way.takes > 0.0005:
            column.addWidget(craft_label("Careful: " + ("this takes" if way.takes > 0.995 else f"{odds(way.takes)} that this takes") + f" up a {way.takes_side} for good.", "warn"))
        if way.loses > 0.0005:
            what = "ruin the item" if way.ruined > way.loses * 0.9 else "lose a modifier you want"
            column.addWidget(craft_label(f"Careful: {odds(way.loses)} to {what}.", "bad"))
        found = sorted(results(play.craft.page, play.have, way, window.answer["do"] if window.answer else "use"), key=lambda one: -one.chance)
        grid = QGridLayout()
        grid.setHorizontalSpacing(px(14))
        grid.setVerticalSpacing(px(5))
        grid.setColumnStretch(1, 1)
        for at, one in enumerate(found[:8]):
            chance = label(odds(one.chance), "good" if one.up else "strong", wrap=False)
            grid.addWidget(chance, at, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(label(one.text[:1].upper() + one.text[1:]), at, 1)
        column.addWidget(rule())
        column.addLayout(grid)
        if len(found) > 8:
            column.addWidget(label(f"And {len(found) - 8} rarer results.", "small"))
        column.addWidget(main_button("Use this step", lambda: window.use_own(yours)), 0, Qt.AlignmentFlag.AlignLeft)
        column.addStretch(1)

    def _choices(self, column: QVBoxLayout, names: list[tuple[str, str, bool, Callable[[], None]]]) -> None:
        """Buttons in rows, as many as fit."""
        grid = QGridLayout()
        grid.setSpacing(px(6))
        across = 3
        for at, (name, text, on, action) in enumerate(names):
            one = button(text, action, "choice")
            one.setCheckable(True)
            one.setChecked(on)
            one.setToolTip(crafting.rules()["materials"].get(name, {}).get("does", ""))
            grid.addWidget(one, at // across, at % across)
        column.addLayout(grid)
