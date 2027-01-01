"""The in-game overlay, its tray icon and the settings window."""

from __future__ import annotations

import logging
import re
import sys
import time
from logging.handlers import RotatingFileHandler

from PySide6.QtCore import (
    QEvent,
    QLockFile,
    QMimeData,
    QObject,
    QPoint,
    QProcess,
    Qt,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QColor,
    QCursor,
    QFont,
    QFontDatabase,
    QGuiApplication,
    QIcon,
    QPainter,
    QPixmap,
)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from . import APP_NAME, __version__, smart, updates
from .art import ArtLibrary
from .craft_view import CraftWindow
from .currency_view import CurrencyView, clock
from .exchange import KEEP_HOURS, ExchangeStore, ExchangeSync, exchange_ids
from .expedition import Values
from .expedition_view import ExpeditionHints, IslandWatch
from .filter_panel import PANEL_WIDTH, PRICE, FilterPanel, Hidden
from .guide import GuideWindow, PinnedList
from .itemparser import ARMOUR, DATA_DIR, WEAPONS, Item, NotAnItem, game_data, parse_item
from .leagues import next_league, running
from .leveling import Journal
from .leveling_view import LeftBehind, LevelingGuide, LevelingOverlay
from .ninja import FEW, UniquePrices
from .panels import GamePanel, TradeBrowser, TradePane, close_icon, settings_icon
from .price_widgets import AmountBox, FilterRow, ModPicker, Segments
from .quote import make_quote
from .ritual_guide import Progress
from .ritual_view import RitualPrices, short_number
from .settings import Settings, app_dir, is_built, log_dir
from .settings_window import HOTKEYS, SettingsWindow, project_folder
from .site_filters import CORRUPTED, CURRENCIES, STATUS, YES_NO, span
from .stream_window import StreamWindow
from .trade import (
    CATEGORY_IDS,
    SECTIONS,
    TRADE_URL,
    CannotSearch,
    Filter,
    SearchOptions,
    accept_lower,
    any_one_of,
    base_implicits,
    bases_like,
    build_base_filters,
    build_filters,
    build_magic_filters,
    can_add,
    can_add_allocations,
    can_add_corruptions,
    can_add_runes,
    can_add_totals,
    can_search_base,
    can_search_category,
    can_search_magic,
    covered_by,
    is_bulk,
    on_base,
    search_url,
    without_fractured,
)
from .widgets import button, clear, css, label, px, set_scale
from .update_view import UpdateNotice
from .updates import Updater
from .winhotkey import (
    GlobalHotkey,
    HotkeyError,
    copy_hovered_item,
    foreground_window,
    game_is_focused,
    parse_hotkey,
    release_held_keys,
    send_chat_command,
    set_captured,
)
from .worth import Worth, in_best_unit

ITEM_WIDTH = 440  # the left side of the overlay
TRADE_WIDTH = 760  # the right side, when the game is wide enough
CHANNEL = "crimson-poe2-companion"  # how a new copy reaches a running one
CURRENCY_WIDTH = 600
TAGS_SHOWN = 5  # of the filters that are on in the More filters panel
ADDING = {"prefix": "Add prefix", "suffix": "Add suffix"}
ITEM_SECTIONS = {
    "base": "Base", "enchant": "Runes and enchants", "corruption": "Corrupted", "implicit": "Implicit",
    "prefix": "Prefixes", "suffix": "Suffixes", "other": "Mods", "total": "Totals and counts",
}  # fmt: skip

STYLE = """
QWidget { background: #120d0e; color: #efe6df; }
QLabel, QCheckBox { background: transparent; }
QLabel[role="muted"] { color: #a5968f; }
QLabel[role="small"] { color: #a5968f; font-size: 14px; }
QLabel[role="warning"] { color: #e8b04a; }
QLabel[role="heading"] { font-size: 22px; font-weight: 700; }
QLineEdit, QPlainTextEdit, QComboBox, QAbstractSpinBox {
    background: #1f1618; border: 1px solid #463439; padding: 4px 8px;
    selection-background-color: #b3152e; }
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QAbstractSpinBox:focus { border-color: #c41e3a; }
QComboBox QAbstractItemView { background: #1f1618; border: 1px solid #5b4147;
    selection-background-color: #7d1023; }
QPushButton { background: transparent; border: 1px solid #5b4147; padding: 6px 14px; }
QPushButton:hover { background: #2a1c1f; }
QPushButton[role="search"] { border-color: #c41e3a; font-weight: 700; padding: 8px 14px; }
QPushButton[role="search"][due="true"] { background: #b3152e; color: #fff5f2; }
QPushButton[role="search"][due="true"]:hover { background: #c41e3a; }
QListWidget { background: #1f1618; border: 1px solid #463439; outline: none; }
QListWidget::item { padding: 0 8px; }
QListWidget::item:hover { background: #2a1c1f; }
QListWidget::item:selected { background: #7d1023; color: #fff5f2; }
QPushButton[role="link"] { border: none; padding: 0; color: #d9ccc5; text-decoration: underline; }
QPushButton[role="link"]:hover { background: transparent; color: #ffffff; }
QPushButton[role="segment"] { border: 1px solid #5b4147; margin-left: -1px; padding: 3px 9px; color: #a5968f; }
QPushButton[role="segment"]:checked { background: #7d1023; border-color: #c41e3a; color: #fff5f2; }
QPushButton[role="segment"][wide="true"] { padding: 6px 4px; }
QPushButton[role="tag"] { background: #1f1618; border: 1px solid #463439; padding: 2px 8px;
    color: #a5968f; font-size: 14px; }
QPushButton[role="tag"][own="true"] { border-color: #a8283b; color: #efe6df; }
QPushButton[role="tag"]:hover { background: #3a2429; }
#filters { background: #171012; border-right: 1px solid #5b4147; }
#filters QWidget { background: #171012; }
#filters QLineEdit, #filters QComboBox { background: #1f1618; }
#filters QPushButton[role="segment"]:checked { background: #7d1023; }
QPushButton[role="type"] { border: none; padding: 0; color: #a5968f; font-size: 14px; }
QPushButton[role="type"]:hover { background: transparent; color: #ffffff; }
QPushButton[role="type"][chosen="true"] { color: #e0cb90; font-weight: 700; }
QMenu { background: #1f1618; border: 1px solid #5b4147; }
QMenu::item { padding: 5px 18px; }
QMenu::item:selected { background: #7d1023; color: #fff5f2; }
QPushButton[role="tab"] { border: none; border-bottom: 2px solid transparent; padding: 0 0 3px 0;
    color: #a5968f; font-weight: 700; }
QPushButton[role="tab"]:hover { background: transparent; color: #efe6df; }
QPushButton[role="tab"]:checked { color: #fff5f2; border-bottom-color: #c41e3a; }
#header QPushButton[role="mechanic"] { background: transparent; border: 1px solid transparent; padding: 3px 12px;
    color: #e2b9bd; font-weight: 700; }
#header QPushButton[role="mechanic"]:hover { border-color: #c98a92; }
#header QPushButton[role="mechanic"]:checked { background: #4d0a16; border-color: #a8283b; color: #fff5f2; }
QPushButton[role="step"] { background: #1f1618; font-weight: 700; padding: 10px 14px;
    text-align: left; }
QPushButton[role="step"]:hover { background: #3a2429; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #7d6a66; background: #1f1618; }
QCheckBox::indicator:checked { background: #c41e3a; border-color: #c41e3a; image: url("CHECK_IMAGE"); }
QLabel[role="strong"] { font-weight: 700; }
QLabel[role="gold"] { color: #e9c65c; font-weight: 700; }
QLabel[role="good"] { color: #9ccf8a; }
QLabel[role="price"] { color: #e9c65c; font-size: 24px; font-weight: 700; }
QLabel[role="big"], #card QLabel[role="good"] { font-size: 21px; font-weight: 700; }
QLabel[map] { border: 1px solid #5b4147; color: #a5968f; }
QLabel[map="now"] { background: #7d1023; border-color: #c41e3a; color: #fff5f2; font-weight: 700; }
QLabel[map="done"] { background: #2a1c1f; }
QPushButton[role="side"] { border: none; border-left: 3px solid transparent; text-align: left;
    padding: 9px 15px; color: #a5968f; font-weight: 700; }
QPushButton[role="side"]:checked { background: #2c141a; border-left-color: #c41e3a; color: #efe6df; }
QPushButton[role="choice"]:checked { background: #7d1023; border-color: #c41e3a; color: #fff5f2;
    font-weight: 700; }
QPushButton[role="choice"][pays="true"] { color: #e9c65c; }
QPushButton[role="choice"][pays] { padding: 3px 9px; }
QPushButton[role="small"] { padding: 3px 8px; }
QLabel[role="never"] { color: #ff9aa9; }
QLabel[rune] { border: 1px solid #43323a; padding: 0 5px; font-size: 14px; }
QLabel[rune="pass"] { color: #ffe9a8; }
QLabel[rune="lit"] { border-color: #e9c65c; color: #e9c65c; }
QLabel[rune="avoid"] { border-color: #a8283b; color: #ff9aa9; }
QPushButton[role="remove"] { border: none; padding: 2px 6px; color: #a5968f; }
QPushButton[role="key"] { font-weight: 700; }
QPushButton:disabled { color: #6f625d; border-color: #3a2c30; }
QSlider::groove:horizontal { height: 4px; background: #463439; }
QSlider::sub-page:horizontal { background: #b3152e; }
QSlider::handle:horizontal { width: 14px; margin: -6px 0; border-radius: 7px; background: #fff5f2; }
#plain { background: transparent; }
#here { background: #211216; }
#progress { background: #c41e3a; }
#alarm { background: #1c1208; border: 2px solid #e8b04a; }
QLabel[role="alarm"] { color: #e8b04a; font-size: 20px; font-weight: 700; }
QLabel[role="reward"] { color: #e9c65c; font-size: 14px; }
QLabel[role="late"] { color: #e8b04a; font-size: 14px; }
QLabel[role="spare"] { color: #86a3c2; }
QLabel[role="here"] { color: #f0909f; font-size: 14px; }
#card { background: #171012; border: 1px solid #33262a; }
#card[bought="true"] { border-color: #4d6a45; }
QScrollArea { border: none; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }
QScrollBar::handle:vertical { background: #5b4147; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
#overlay { border: 1px solid #4a2a2f; }
#header, #header QWidget { background: #7d1023; color: #fff5f2; }
#header QPushButton { border: none; padding: 0; }
#header QPushButton:hover { background: #a3192f; }
#item { border-right: 1px solid #33262a; }
#line { background: #33262a; }
#caution { background: #2e2210; border: 1px solid #7a5a1e; }
#caution QWidget { background: transparent; }
"""


def load_look(app: QApplication) -> None:
    """The fonts and colors every window shares."""
    for path in sorted((DATA_DIR / "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(path))
    font = QFont("Alegreya Sans")
    font.setPixelSize(px(16))
    font.setFeature(QFont.Tag("lnum"), 1)  # numbers that line up in columns
    font.setFeature(QFont.Tag("tnum"), 1)
    app.setFont(font)
    app.setStyleSheet(css(STYLE).replace("CHECK_IMAGE", (DATA_DIR / "check.svg").as_posix()))


class SignInWindow(QWidget):
    """A normal window, because signing in needs the keyboard."""

    def __init__(self, browser: TradeBrowser):
        super().__init__()
        self.setWindowTitle("Sign in to the trade site")
        self.resize(1000, 800)
        layout = QVBoxLayout(self)
        layout.addWidget(
            label("Sign in below, then close this window. The overlay remembers it. "
                  "The app never sees your password.")
        )  # fmt: skip
        self.address = label("", "muted")
        layout.addWidget(self.address)
        self.view = QWebEngineView(self)
        self.page = browser.new_page(self.view)
        self.page.urlChanged.connect(
            lambda url: self.address.setText(f"{url.scheme()}://{url.host()}{url.path()}")
        )
        layout.addWidget(self.view, 1)

    def open(self) -> None:
        self.page.setUrl(QUrl(f"{TRADE_URL}/search/poe2"))
        self.show()
        self.raise_()
        self.activateWindow()


class Overlay(GamePanel):
    """Gear: the item on the left, the live trade page on the right.
    Currency and the like: the in-game exchange's price and its history.
    """

    sign_in = Signal()
    open_settings = Signal()
    settings_changed = Signal()

    def __init__(
        self,
        settings: Settings,
        lessons: smart.Lessons,
        browser: TradeBrowser,
        sync: ExchangeSync,
        worth: Worth,
    ):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.settings, self.lessons, self.browser = settings, lessons, browser
        self.sync, self.worth = sync, worth
        self.item: Item | None = None
        self.filters: list[Filter] = []
        self.rows: list[FilterRow] = []
        self.suggestions: list[smart.Suggestion] = []
        self.suggested: set[str] = set()
        self.hidden = Hidden()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        self.header = self._make_header()
        layout.addWidget(self.header)
        self.gear = QWidget()
        sides = QHBoxLayout(self.gear)
        sides.setContentsMargins(0, 0, 0, 0)
        sides.setSpacing(0)
        self.item_side = self._make_item_side()
        sides.addWidget(self.item_side)
        self.trade = TradePane(browser)
        self.trade.sign_in.connect(self.sign_in)
        self.trade.found.connect(self._found)
        self.trade.empty.connect(self._offer_steps)
        self.page, self.status = self.trade.page, self.trade.status
        sides.addWidget(self.trade, 1)
        self.real_values = QCheckBox("Real value")
        self.real_values.setToolTip("Write what each price is worth at today's rates beside it.\n"
                                    "The site sorts by its own rates, which can be old.")  # fmt: skip
        self.real_values.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.real_values.setChecked(settings.real_values)
        self.real_values.toggled.connect(self._switch_values)
        self.trade.top.insertWidget(1, self.real_values)
        self.panel = FilterPanel(self.gear)
        self.panel.changed.connect(self._panel_changed)
        self.panel.pick_unwanted.connect(self.pick_unwanted)
        layout.addWidget(self.gear, 1)
        self.currency = CurrencyView()
        layout.addWidget(self.currency)

    def _make_header(self) -> QWidget:
        header = QFrame()
        header.setObjectName("header")
        row = QHBoxLayout(header)
        row.setContentsMargins(px(18), px(8), px(10), px(8))
        row.setSpacing(px(12))
        self.title = label("", wrap=False)
        self.title.setStyleSheet(css("font-family: 'Alegreya Sans SC'; font-size: 23px; font-weight: 700;"))
        self.details = label("", wrap=False)
        self.details.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(self.title)
        row.addWidget(self.details, 1)
        for icon, action in (
            (settings_icon(), self.open_settings.emit),
            (close_icon(), self.dismiss),
        ):
            icon.clicked.connect(lambda _checked=False, action=action: action())
            row.addWidget(icon)
        return header

    def _make_item_side(self) -> QWidget:
        side = QFrame()
        side.setObjectName("item")
        side.setFixedWidth(px(ITEM_WIDTH))
        layout = QVBoxLayout(side)
        layout.setContentsMargins(px(18), px(12), px(16), px(14))
        layout.setSpacing(px(10))

        self.usual = QFrame()  # what poe.ninja says a unique goes for
        self.usual.setObjectName("card")
        card = QVBoxLayout(self.usual)
        card.setContentsMargins(px(14), px(9), px(14), px(10))
        card.setSpacing(px(2))
        self.usual_base = label("", "small")
        self.usual_price = label("", "price")
        self.usual_note = label("", "small")
        self.usual_warning = label("", "warning")
        for part in (self.usual_base, self.usual_price, self.usual_note, self.usual_warning):
            card.addWidget(part)
        layout.addWidget(self.usual)

        self.craft = ""  # the rarity to craft on, or empty for a finished item
        self.kinds = Segments("What to search", {"": "Finished item", "normal": "White base", "magic": "Blue base"}, "")
        for key, tip in (
            ("", "This item, or one like it"),
            ("normal", "White ones to craft on, without mods"),
            ("magic", "Blue ones to craft on, with these mods"),
        ):
            self.kinds.buttons[key].setToolTip(tip)
            self.kinds.buttons[key].setProperty("wide", True)
        self.kinds.picked.connect(self.change_craft)
        layout.addWidget(self.kinds)

        self.buyer_line = QWidget()
        line = QHBoxLayout(self.buyer_line)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(px(10))
        line.addWidget(label("Best for", "muted", wrap=False))
        self.buyer = QComboBox()
        self.buyer.setAccessibleName("Best for")
        self.buyer.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.buyer.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.buyer.activated.connect(self.change_buyer)
        line.addWidget(self.buyer, 1)
        layout.addWidget(self.buyer_line)

        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setFrameShape(QFrame.Shape.NoFrame)
        self.area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.area.setMinimumHeight(1)  # so an item without mods gets a short window
        layout.addWidget(self.area, 1)
        self.message = label("", "warning")
        layout.addWidget(self.message)

        layout.addWidget(self._make_price_line())
        self.search_button = button("Search again", self.search_again, "search")
        layout.addWidget(self.search_button)
        return side

    def _make_price_line(self) -> QWidget:
        """The buyout price, the rates, and what's on in the panel. Always in sight."""
        footer = QWidget()
        column = QVBoxLayout(footer)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(px(7))
        line = QHBoxLayout()
        line.setSpacing(px(8))
        line.addWidget(label("Buyout", "muted", wrap=False))
        self.price_in = QComboBox()
        self.price_in.setAccessibleName("Buyout currency")
        self.price_in.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.price_in.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        for key, text in CURRENCIES.items():
            self.price_in.addItem(text, key)
        self.price_in.setCurrentIndex(max(0, self.price_in.findData(self.settings.price_currency)))
        self.price_in.activated.connect(self._change_currency)
        line.addWidget(self.price_in, 1)
        self.price_low, self.price_high = AmountBox("Lowest price", "min"), AmountBox("Highest price", "max")
        for box in (self.price_low, self.price_high):
            box.changed.connect(self._changed)
            line.addWidget(box)
        column.addLayout(line)
        under = QHBoxLayout()
        self.rate_line = label("", "small", wrap=False)
        self.rate_line.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        under.addWidget(self.rate_line, 1)
        self.more = button("More filters \u25b8", self.toggle_panel, "link")
        under.addWidget(self.more)
        column.addLayout(under)
        self.tag_lines = QVBoxLayout()
        self.tag_lines.setSpacing(px(5))
        column.addLayout(self.tag_lines)
        return footer

    # ----------------------------------------------------------- item

    def show_item(self, item: Item) -> None:
        self.item = self.target = item  # the target can be on another base
        self.only_base = False
        self.hidden = Hidden.start(item)
        self.every: set[str] = set()  # sections where all that's ticked is needed
        self.panel.hide()
        self.panel.find.clear()
        for box in (self.price_low, self.price_high):
            box.set(None)
        self.price_in.setCurrentIndex(max(0, self.price_in.findData(self.settings.price_currency)))
        self._show_rates()
        self.filters = build_filters(item, self.settings.percent)
        self.suggestions = smart.suggest(item, self.filters, self.lessons)
        self.suggested = set()
        self._lowered = 0
        if self.suggestions:
            self._use(self.suggestions[0])
        self.own_implicits = [row for row in self.filters if row.section == "implicit"]
        self.lists = {"": self.filters}  # each choice keeps its own ticks
        if can_search_base(item):
            self.lists["normal"] = build_base_filters(item)
        if can_search_magic(item):
            self.lists["magic"] = build_magic_filters(item, self.settings.percent)
        self.kinds.setVisible(len(self.lists) > 1)
        for name, part in self.kinds.buttons.items():
            part.setVisible(name in self.lists)
        own = item.rarity.lower()
        self._set_craft(own if own in self.lists else "")

        self.title.setText(item.name)
        details = [item.base if item.base != item.name else "", item.item_class]
        details += sorted(item.flags)
        if item.unidentified:
            details.append("unidentified")
        self.details.setText(", ".join(filter(None, details)))

        self.buyer.clear()
        for index, suggestion in enumerate(self.suggestions):
            self.buyer.addItem(suggestion.buyer)
            self.buyer.setItemData(
                index, "Would want: " + ", ".join(suggestion.reasons), Qt.ItemDataRole.ToolTipRole
            )

        self._fill_rows()
        # Currency has nothing to choose, but a unique always has its price there.
        self.item_side.setVisible(bool(self.rows) or item.rarity == "Unique")
        self._show_choices()
        self.say("Not recognized, so not searched: " + "; ".join(item.unknown) if item.unknown else "")
        self._cursor = QCursor.pos()
        self.usual.setVisible(item.rarity == "Unique")
        if self.show_price():
            return
        if item.rarity == "Unique":
            self.show_usual_price()
        else:
            self.show_listings()

    def _show_choices(self) -> None:
        """Who would wear it means nothing for something to craft on."""
        finished = not self.craft
        self.buyer_line.setVisible(finished and bool(self.suggestions))
        self._fill_tags()

    def _set_craft(self, rarity: str) -> None:
        self.craft, self.filters = rarity, self.lists[rarity]
        self.kinds.set(rarity)

    def change_craft(self, rarity: str) -> None:
        """Switch between this item and a white or blue one of its base."""
        for row in self.rows:
            row.apply()
        self._set_craft(rarity)
        self._lowered = 0
        self._show_choices()
        self._fill_rows()
        self._refresh_panel()
        self.search()

    def show_price(self) -> bool:
        """Show the exchange's price. False if it's an item for the trade site."""
        ids = exchange_ids(self.item)
        if not ids:
            return False
        store, league = self.sync.store, self.settings.league
        quote = make_quote(store, league, ids, self.item.stack, time.time())
        message = None
        if quote is None:
            hours = len(store.hours(league))
            # Ordinary gems share the names list, but only lineage gems are sold there.
            if not is_bulk(self.item) and (hours >= 24 or self.sync.problem):
                return False
            message = self._no_price(hours)
        already_open = self.isVisible() and not self.gear.isVisibleTo(self)
        self.gear.hide()
        self.currency.show()
        if quote:
            self.currency.show_quote(quote, self.item.stack)
        else:
            self.currency.show_message(*message)
        if already_open:  # only the numbers changed, so stay in place
            self.setFixedHeight(self._currency_height())
        else:
            self._place()
        return True

    def _no_price(self, hours: int) -> tuple[str, str]:
        """Never player listings instead: those prices are mostly bait."""
        if hours == 0 and self.sync.problem:
            return "Couldn't get exchange prices", f"{self.sync.problem} Trying again every 2 minutes."
        if hours == 0:
            return "Getting exchange prices", "This takes a few seconds the first time."
        if hours < KEEP_HOURS:
            return "No trades found yet", f"Checked the last {hours} hours so far, still loading."
        return "Nobody is trading this", "No trades on the in-game exchange in the past 3 days."

    def _currency_height(self) -> int:
        """Tall enough for what it says, with or without a warning."""
        layout = self.currency.showing.layout()
        layout.invalidate()
        layout.activate()
        needed = self.header.sizeHint().height() + layout.totalHeightForWidth(self.width() - 2) + 2
        return min(self._game_area().height() - 40, needed)

    def show_listings(self) -> None:
        self.currency.hide()
        self.gear.show()
        self._show_trade(True)
        self._place()
        self.search()

    # A search for every unique would use up the trade site's limit, and poe.ninja
    # already knows what most go for. So the site waits until it's asked for.

    def show_usual_price(self) -> None:
        self.currency.hide()
        self.gear.show()
        self.trade.stop()
        self.trade.url = ""
        self._show_trade(False)
        self._fill_usual_price()
        self._place()

    def _show_trade(self, on: bool) -> None:
        self.trade.setVisible(on)
        self.details.setVisible(on)  # the narrow window has no room for it at the top
        self.usual_base.setVisible(not on)
        self.search_button.setText("Search again" if on else "Search the trade site")
        self._set_due(not on)

    def _fill_usual_price(self) -> None:
        item, uniques = self.item, self.worth.uniques
        self.usual_base.setText(self.details.text())
        quote = uniques.quote(item.name, item.base)
        warning = ""
        if quote is None:
            if item.unidentified:
                price, note = "Not identified", "Identify it to see its price."
            elif uniques.loaded != uniques.league or not uniques.lines:
                price, note = "No price yet", "Still getting prices from poe.ninja."
            else:
                price, note = "No price", "poe.ninja has none for this one."
        else:
            rates = self.worth.rates()
            amount, unit = in_best_unit(quote.low, rates)
            price = f"{short_number(amount)} {unit}"
            if quote.high > quote.low * 1.02:
                most, most_unit = in_best_unit(quote.high, rates)
                price = f"{short_number(amount)}{'' if unit == most_unit else ' ' + unit}"
                price += f" to {short_number(most)} {most_unit}"
            note = f"on poe.ninja at {clock(quote.at)}, {quote.listings:,} listed, any rolls"
            if quote.listings < FEW:
                warning = "Too few listed to trust this price."
            elif "corrupted" in item.flags:
                warning = "That's for ones that aren't corrupted."
        self.usual_price.setText(price)
        self.usual_note.setText(note)
        self.usual_warning.setText(warning)
        self.usual_warning.setVisible(bool(warning))

    def _show_rates(self) -> None:
        rates = self.worth.rates()
        self.rate_line.setText(f"1 divine = {1 / rates['chaos']:.1f} chaos or {1 / rates['exalted']:.0f} exalted")
        self.trade.show_values(self.worth.for_page() if self.settings.real_values else None)

    def _switch_values(self, on: bool) -> None:
        self.settings.real_values = on
        self._show_rates()
        self.settings_changed.emit()

    def prices_updated(self) -> None:
        if self.isVisible():
            self._show_rates()
        if self.isVisible() and self.usual.isVisibleTo(self):
            self._fill_usual_price()
            if not self.trade.isVisibleTo(self):
                self.setFixedHeight(min(self._game_area().height() - 40, self._narrow_height()))
        if self.isVisible() and self.currency.isVisibleTo(self) and not self.show_price():
            self.show_listings()

    def _fill_rows(self) -> None:
        self.rows = []
        body = QWidget()
        grid = QGridLayout(body)
        grid.setContentsMargins(0, 0, px(8), 0)
        grid.setHorizontalSpacing(px(8))
        grid.setVerticalSpacing(px(4))
        grid.setColumnStretch(1, 1)
        line = 0
        numbers = self.item.category in WEAPONS | ARMOUR and not self.craft
        shown = [] if is_bulk(self.item) else self.filters
        self.exact_base = None
        for name in SECTIONS:
            rows = [row for row in shown if row.section == name]
            control = self._section_control(name) if shown else None
            if not rows and control is None:
                continue
            heading = label(self._section_name(name), "muted", wrap=False)
            top = QWidget()
            top.setObjectName("plain")
            across = QHBoxLayout(top)
            across.setContentsMargins(0, px(8) if line else 0, 0, 0)
            across.setSpacing(px(10))
            across.addWidget(heading)
            if name == "corruption":
                across.addWidget(self._corrupted_choice())
            across.addStretch(1)
            if control is not None:
                across.addWidget(control)
            grid.addWidget(top, line, 0, 1, 5)
            line += 1
            if name == "base" and can_search_category(self.item):
                line = self._fill_base(grid, line)
            line = self._fill_section(grid, line, rows, numbers)
            if len(any_one_of(name, rows)) > 1:
                grid.addWidget(self._any_or_all(name), line, 1, 1, 4)
                line += 1
        grid.setRowStretch(line, 1)
        self.area.setWidget(body)

    def _is_gear(self) -> bool:
        return self.item.category in CATEGORY_IDS and not self.item.unidentified

    def _section_name(self, name: str) -> str:
        if name == "enchant" and self._is_gear():
            return "Enchant" if self.item.category == "Amulet" else "Runes"
        return ITEM_SECTIONS[name]

    def _section_control(self, name: str) -> QWidget | None:
        """The section's button for adding to it. None leaves an empty section out."""
        if name == "base":
            choices = can_search_category(self.item) and bases_like(self.item)
            return self._add_button(name, "Set base item") if choices else None
        if self.craft == "normal":
            return None
        if name == "corruption" and not self._choices(name):
            return QWidget()  # still has its yes and no
        words = {
            "enchant": "Add allocation" if self.item.category == "Amulet" else "Add rune",
            "corruption": "Add corruption", "total": "Add total or count", **ADDING,
        }.get(name)  # fmt: skip
        # Kept until all are added, so there's always a place for the button.
        return self._add_button(name, words) if words and self._choices(name) else None

    def _choices(self, name: str) -> list[Filter]:
        """What can be added to a section."""
        if name in ADDING:
            rows = can_add(self.target, self.filters, name)
            return without_fractured(rows) if self.craft else rows
        if name == "enchant":
            return can_add_allocations(self.target, self.filters) or can_add_runes(self.target, self.filters)
        if name == "corruption":
            return can_add_corruptions(self.target, self.filters)
        if name == "total" and can_search_category(self.item):
            return can_add_totals(self.target, self.filters, self.settings.percent)
        return []

    def _fill_base(self, grid: QGridLayout, line: int) -> int:
        """Whether to look for this base only. A base to craft on is always that one."""
        if self.craft:
            grid.addWidget(label(f"Only {self.target.base}"), line, 1, 1, 4)
        else:
            self.exact_base = QCheckBox()
            self.exact_base.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.exact_base.setAccessibleName(f"Only {self.target.base}")
            self.exact_base.setChecked(self.only_base)
            self.exact_base.toggled.connect(self._only_base)
            words = label(f"Only {self.target.base}")
            words.mousePressEvent = lambda _event, check=self.exact_base: check.toggle()
            grid.addWidget(self.exact_base, line, 0)
            grid.addWidget(words, line, 1, 1, 4)
        grid.setRowMinimumHeight(line, px(30))
        return line + 1

    def _only_base(self, on: bool) -> None:
        self.only_base = on
        self._changed()

    def _corrupted_choice(self) -> Segments:
        now = self.hidden.site.get(CORRUPTED.key, {}).get("option", "")
        choice = Segments("Corrupted", YES_NO, now)
        choice.picked.connect(self.set_corrupted)
        return choice

    def set_corrupted(self, key: str) -> None:
        for row in self.rows:
            row.apply()
        self.hidden.set(CORRUPTED.key, {"option": key} if key else None)
        if key == "false":  # nothing that isn't corrupted has one
            for row in self.filters:
                if row.section == "corruption":
                    row.enabled = False
        self._refill()

    def _any_or_all(self, section: str) -> QWidget:
        line = QWidget()
        line.setObjectName("plain")
        across = QHBoxLayout(line)
        across.setContentsMargins(0, 0, 0, 0)
        across.setSpacing(px(8))
        across.addWidget(label("Item needs", "small", wrap=False))
        choice = Segments("Item needs", {"any": "Any one of these", "all": "All"}, "all" if section in self.every else "any")
        choice.picked.connect(lambda key: self._need(section, key == "all"))
        across.addWidget(choice)
        across.addStretch(1)
        return line

    def _need(self, section: str, every: bool) -> None:
        self.every = self.every | {section} if every else self.every - {section}
        self._changed()

    def _fill_section(self, grid: QGridLayout, line: int, rows: list[Filter], numbers: bool) -> int:
        for row in rows:
            counted = numbers and row.local and row.section in ("prefix", "suffix", "other")
            self.rows.append(FilterRow(grid, line, row, counted, lambda row=row: self._row_changed(row), self.remove_mod))
            grid.setRowMinimumHeight(line, px(30))
            line += 1
        return line

    # ----------------------------------------------- mods it doesn't have

    def _add_button(self, side: str, text: str) -> QPushButton:
        add = button(text, lambda: self.pick_mod(side, add), "link")
        return add

    def _row_changed(self, row: Filter) -> None:
        """Ticking a second corruption or allocation brings the any or all choice."""
        section = row.section
        before = len(any_one_of(section, self.filters)) > 1
        for shown in self.rows:
            shown.apply()
        if row.enabled and section == "corruption" and self.hidden.site.get(CORRUPTED.key) == {"option": "false"}:
            self.hidden.set(CORRUPTED.key, {"option": "true"})
            QTimer.singleShot(0, self, self._refill)
        elif (len(any_one_of(section, self.filters)) > 1) != before:
            QTimer.singleShot(0, self, self._refill)  # not while the checkbox is still being clicked
        self._changed()

    def pick_mod(self, side: str, below: QWidget) -> None:
        if side == "base":
            self._pick_from(self._base_choices(), self.set_base, below)
        else:
            self._pick_from(self._choices(side), self.add_mod, below)

    def pick_unwanted(self, below: QWidget) -> None:
        """Any prefix or suffix the base can have, for the panel."""
        taken = {row.ref for row in self.hidden.without}
        rows = [row for side in ADDING for row in can_add(self.target, [], side) if row.ref not in taken]
        self._pick_from(without_fractured(rows) if self.craft else rows, self.add_unwanted, below)

    def add_unwanted(self, row: Filter) -> None:
        self.hidden.without.append(row)
        self.panel.redraw()
        self._panel_changed()

    def _base_choices(self) -> list[Filter]:
        rows = [] if self.craft else [Filter(label="Any base of this kind", tag="base")]
        for name, level, numbers, implicits in bases_like(self.item):
            about = [f"level {level}", numbers, *(re.sub(r"\d+(?:\.\d+)?\(([^)]*)\)", r"(\1)", text) for text in implicits)]
            rows.append(Filter(label=name, tag="base", ref=name, note=", ".join(filter(None, about)).replace("\n", ", ")))
        return rows

    def set_base(self, choice: Filter) -> None:
        """Search for another base, or for any. Its own implicits take the place of these."""
        for row in self.rows:
            row.apply()
        self.only_base = bool(choice.ref)
        base = choice.ref or self.item.base
        if base != self.target.base:
            self.target = on_base(self.item, base)
            finished = self.lists[""]
            finished[:] = [row for row in finished if row.section != "implicit"]
            finished += self.own_implicits if base == self.item.base else base_implicits(self.target)
            finished.sort(key=lambda row: SECTIONS.index(row.section))
        self._refill()

    def _pick_from(self, rows: list[Filter], picked, below: QWidget) -> None:
        self.picker = ModPicker(rows, picked)
        self.picker.open(below.mapToGlobal(QPoint(below.width(), below.height())), self._game_area())

    def add_mod(self, row: Filter) -> None:
        """Only onto the list. Searching waits, because each search counts toward the site's limit."""
        for shown in self.rows:
            shown.apply()  # keep any changed numbers
        if row.section == "corruption":
            self.hidden.set(CORRUPTED.key, {"option": "true"})
        for single in covered_by(row, self.filters) if row.section == "total" else ():
            single.enabled = False
        self.filters.append(row)
        self.filters.sort(key=lambda other: SECTIONS.index(other.section))
        self._refill()
        new = next(shown for shown in self.rows if shown.row is row)
        self.area.ensureWidgetVisible(new.text)
        if new.low:
            new.low.setFocus()

    def remove_mod(self, row: Filter) -> None:
        for shown in self.rows:
            shown.apply()
        self.filters.remove(row)
        self._refill()

    def _refill(self) -> None:
        place = self.area.verticalScrollBar().value()
        self._fill_rows()
        self.area.widget().adjustSize()
        self.area.verticalScrollBar().setValue(place)
        self._changed()

    def _use(self, suggestion: smart.Suggestion) -> None:
        smart.apply(self.item, self.filters, suggestion)
        self.suggested = smart.picked_refs(self.filters)

    def change_buyer(self, index: int) -> None:
        """Switch to another buyer's mods and search for them."""
        for row in self.rows:
            row.apply()  # keep any changed numbers
        self._use(self.suggestions[index])
        self._fill_rows()
        if self.trade.isVisibleTo(self):
            self.search()

    # ---------------------------------------------- price and the panel

    def _change_currency(self) -> None:
        self.settings.price_currency = self.price_in.currentData()  # kept for the next item too
        self.settings_changed.emit()
        self._changed()

    def _price(self) -> dict:
        found = span(self.price_low.value, self.price_high.value)
        currency = self.price_in.currentData()
        return ({"option": currency} if currency else {}) | found

    def toggle_panel(self) -> None:
        if self.panel.isVisibleTo(self.gear):
            self.panel.hide()
            return
        if not self.trade.isVisibleTo(self):  # a unique starts without the listings
            self._show_trade(True)
            self._place(stay=True)
            self._changed()
        self._refresh_panel(show=True)

    def _refresh_panel(self, show: bool = False) -> None:
        if not show and not self.panel.isVisibleTo(self.gear):
            return
        listed = {row.prop for row in self.filters if row.prop}
        for row in self.rows:
            row.apply()
        mods = sum(row.enabled and row.section in ("prefix", "suffix", "other") for row in self.filters)
        self.panel.show_for(self.item, self.hidden, listed, self.settings.listing, mods, self.craft)
        self.panel.show()
        self._fit_panel()
        self.panel.raise_()

    def _fit_panel(self) -> None:
        left = px(ITEM_WIDTH)
        self.panel.setGeometry(left, 0, min(px(PANEL_WIDTH), self.width() - left), self.gear.height())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        QTimer.singleShot(0, self, self._fit_panel)  # once the layout has settled

    def _panel_changed(self) -> None:
        self._fill_tags()
        self._changed()

    def _fill_tags(self) -> None:
        """What's on in the panel, so nothing narrows the search unseen."""
        clear(self.tag_lines)
        tags = self.hidden.tags()
        if self.craft:  # these come with the base
            tags = [tag for tag in tags if tag[0] != "Unidentified"]
        self.more.setText(f"More filters, {len(tags)} on \u25b8" if tags else "More filters \u25b8")
        room = px(ITEM_WIDTH) - px(18) - px(16)
        line, used = None, 0
        shown = tags[:TAGS_SHOWN]
        if len(tags) > TAGS_SHOWN:
            shown.append((f"+{len(tags) - TAGS_SHOWN} more", False, None))
        for text, own, turn_off in shown:
            action = self.toggle_panel if turn_off is None else lambda turn_off=turn_off: self._turn_off(turn_off)
            tag = button("", action, "tag")
            tag.setProperty("own", own)
            tag.ensurePolished()
            words = text if turn_off is None else f"{text}  \u00d7"
            tag.setText(tag.fontMetrics().elidedText(words, Qt.TextElideMode.ElideMiddle, room - px(30)))
            tag.setToolTip(text if turn_off is None else f"{text}. Click to turn it off")
            wide = tag.sizeHint().width()
            if line is None or used + wide > room:
                line, used = QHBoxLayout(), 0
                line.setSpacing(px(5))
                self.tag_lines.addLayout(line)
                line.addStretch(1)
            line.insertWidget(line.count() - 1, tag)
            used += wide + px(5)

    def _turn_off(self, turn_off) -> None:
        turn_off()
        self._refresh_panel()
        self._panel_changed()

    # --------------------------------------------------------- search

    def search_again(self) -> None:
        for row in self.rows:
            row.apply()
        if self.suggestions and not self.craft:
            chosen = smart.picked_refs(self.filters)
            if self.lessons.learn_ticks(smart.slot_name(self.item), self.suggested, chosen):
                self.suggested = chosen  # one correction is one lesson
        self.search()

    def search(self) -> None:
        site = dict(self.hidden.site)
        listing = site.pop(STATUS.key, {}).get("option", self.settings.listing)
        price = self._price()
        if price:
            site[PRICE] = price
        options = SearchOptions(
            league=self.settings.league,
            listing=listing,
            exact_base=self.only_base,
            craft=self.craft,
            site=site,
            at_least=self.hidden.at_least,
            every=frozenset(self.every),
            without=self.hidden.without,
        )
        if not self.trade.isVisibleTo(self):
            self._show_trade(True)
            self._place(stay=True)
        self._set_due(False)
        try:
            url = search_url(self.target, self.filters, options)
        except CannotSearch as error:
            self.trade.stop()
            self.trade.url = ""
            self.trade.show_instead("This can't be searched", str(error))
            return
        self.trade.search(url)

    def _changed(self) -> None:
        """A tick or number no longer matches the listings on show."""
        self._set_due(True)
        self.status.setText(f"{self._ticked()} ticked, not searched yet")

        if self.panel.isVisibleTo(self.gear):
            mods = sum(row.check.isChecked() and row.row.section in ("prefix", "suffix", "other") for row in self.rows)
            if mods != self.panel.mods:
                QTimer.singleShot(0, self, self._refresh_panel)

    def _set_due(self, due: bool) -> None:
        self.search_button.setProperty("due", due)
        self.search_button.style().polish(self.search_button)

    def _ticked(self) -> int:
        return sum(row.check.isChecked() for row in self.rows)

    def _found(self) -> None:
        if not self.search_button.property("due"):
            count = self._ticked()
            self.status.setText(f"{count} ticked, cheapest first" if count else "Listings")

    def _offer_steps(self) -> None:
        for row in self.rows:
            row.apply()
        # What the item itself doesn't have is the first thing to do without.
        ticked = [row for row in self.filters if row.enabled]
        if self.craft:
            wanted = ticked[::-1]  # item level last
        else:
            wanted = [row for row in ticked if row.added]
            wanted += smart.least_wanted(self.item, self.filters, self.lessons)
        self.trade.show_instead(
            "Nobody is selling one like this",
            "Loosen the search one step to see the nearest items." if ticked else "Try again later.",
        )
        slack = self.settings.percent + 10 * (self._lowered + 1)
        ranged = any(row.minimum is not None or row.maximum is not None for row in self._rolled(ticked))
        if ranged and slack <= 50:
            self.trade.steps.addWidget(
                button(f"Accept rolls up to {slack}% lower", lambda: self.lower_rolls(slack), "step")
            )
        for row in [row for row in ticked if row.type][:2]:
            self.trade.steps.addWidget(
                button(
                    f"Accept any type of {row.label}, not only {row.type}",
                    lambda row=row: self.any_type(row), "step",
                )
            )  # fmt: skip
        if len(ticked) > 1 or self.craft:
            for row in wanted[:2]:
                self.trade.steps.addWidget(
                    button(f"Leave out {row.label}", lambda row=row: self.leave_out(row), "step")
                )

        for text, own, turn_off in self.hidden.tags()[:2]:
            if own:
                self.trade.steps.addWidget(
                    button(f"Turn off \u201c{text}\u201d", lambda turn_off=turn_off: self._loosen(turn_off), "step")
                )
        if self._price():
            self.trade.steps.addWidget(button("Accept any price", self.any_price, "step"))

    def _loosen(self, turn_off) -> None:
        self._turn_off(turn_off)
        self.search()

    def any_price(self) -> None:
        for box in (self.price_low, self.price_high):
            box.set(None)
        self.price_in.setCurrentIndex(0)
        self.search()

    def _rolled(self, rows: list[Filter]) -> list[Filter]:
        """A base's item level, quality and sockets aren't rolls, so they're never loosened."""
        return [row for row in rows if not self.craft or row.section != "base"]

    def lower_rolls(self, percent: int) -> None:
        self._lowered += 1
        for row in self._rolled(self.filters):
            if row.enabled:
                accept_lower(row, percent)
        self._fill_rows()
        self.search()

    def any_type(self, row: Filter) -> None:
        row.type = ""
        self._fill_rows()
        self.search()

    def leave_out(self, row: Filter) -> None:
        """Only to find something to compare with, so it isn't a lesson."""
        row.enabled = False
        self.suggested = smart.picked_refs(self.filters)
        self._fill_rows()
        self.search()

    def say(self, text: str) -> None:
        self.message.setText(text)
        self.message.setVisible(bool(text))

    # --------------------------------------------------------- window

    def _narrow_height(self) -> int:
        """The item alone, tall enough for all of its rows."""
        rows = self.area.widget()
        needed = self.header.sizeHint().height() + rows.sizeHint().height() + px(12)
        side = self.item_side.layout()
        side.invalidate()
        side.activate()
        others = [side.itemAt(index).widget() for index in range(side.count())]
        others = [part for part in others if part is not self.area and part.isVisibleTo(self.item_side)]
        inside = px(ITEM_WIDTH) - side.contentsMargins().left() - side.contentsMargins().right()
        for part in others:
            needed += part.heightForWidth(inside) if part.hasHeightForWidth() else part.sizeHint().height()
        margins = side.contentsMargins().top() + side.contentsMargins().bottom()
        return needed + margins + side.spacing() * len(others)

    def _place(self, stay: bool = False) -> None:
        """Sit beside the cursor, on the side with more room, or grow from where it is."""
        cursor = self._cursor
        area = self._game_area()
        if self.currency.isVisibleTo(self):
            width = min(area.width() - 20, px(CURRENCY_WIDTH))
            self.setFixedWidth(width)
            height = self._currency_height()
        elif not self.trade.isVisibleTo(self):
            width = min(area.width() - 20, px(ITEM_WIDTH))
            height = min(area.height() - 40, self._narrow_height())
        else:
            width = min(area.width() - 20, px(ITEM_WIDTH + TRADE_WIDTH))
            height = min(area.height() - 40, px(900))
        if stay:
            x = self.x()
        elif cursor.x() > area.center().x():
            x = cursor.x() - 60 - width
        else:
            x = cursor.x() + 60
        x = max(min(x, area.right() - width - 10), area.left() + 10)
        self.setFixedSize(width, height)
        page = width - (px(ITEM_WIDTH) if self.item_side.isVisibleTo(self) else 0)
        self.trade.fit(page)
        self.move(x, area.top() + (area.height() - height) // 2)
        self._come_forward(area)

    def _leave(self) -> None:
        self.trade.stop()
        popup = QApplication.activePopupWidget()
        if popup is not None:
            popup.close()

    def keyPressEvent(self, event) -> None:
        """Enter searches, also from a number box, which passes it on to here."""
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.rows:
            self.search_again()


class StreamGuard(QObject):
    """Keeps every window of the app, menus included, out of streams when asked."""

    def __init__(self, visible: bool):
        super().__init__()
        self.visible = True
        self.set_visible(visible)

    def set_visible(self, visible: bool) -> None:
        if visible == self.visible:
            return
        self.visible = visible
        app = QApplication.instance()
        if visible:
            app.removeEventFilter(self)
        else:
            app.installEventFilter(self)  # for windows that open later
        for window in QApplication.topLevelWidgets():
            if window.internalWinId():
                self._apply(window)

    def _apply(self, window: QWidget) -> None:
        if window.property("for_streams"):
            return
        if not set_captured(int(window.winId()), self.visible):
            logging.warning("Windows couldn't change whether streams show a window")

    def eventFilter(self, watched, event) -> bool:
        # This comes just before the window appears, so no frame of it leaks.
        if event.type() == QEvent.Type.Show and isinstance(watched, QWidget) and watched.isWindow():
            self._apply(watched)
        return False


class Notice(QLabel):
    """A short message over the game that goes away by itself."""

    def __init__(self):
        super().__init__(
            None,
            Qt.WindowType.ToolTip
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.WindowTransparentForInput,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setStyleSheet(css("border: 1px solid #c41e3a; padding: 8px 12px;"))
        self.timer = QTimer(self, singleShot=True, interval=3500)
        self.timer.timeout.connect(self.hide)

    def say(self, text: str) -> None:
        self.setText(text)
        self.adjustSize()
        self.move(QCursor.pos() + QPoint(24, 24))
        self.show()
        self.timer.start(max(3500, 55 * len(text)))  # time to read it


def app_icon() -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(QColor("#7d1023"))
    painter = QPainter(pixmap)
    font = QFont("Alegreya Sans", weight=QFont.Weight.Bold)
    font.setPixelSize(52)
    painter.setFont(font)
    painter.setPen(QColor("#fff5f2"))
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "C")
    painter.end()
    return QIcon(pixmap)


class Companion(QObject):
    """Runs in the tray and ties the hotkey, overlay and settings together."""

    hotkey_pressed = Signal()
    guide_pressed = Signal()
    craft_pressed = Signal()
    next_pressed = Signal()
    back_pressed = Signal()
    skip_pressed = Signal()
    command_pressed = Signal(str)
    escape_pressed = Signal()
    prices_changed = Signal()
    update_changed = Signal()

    def __init__(self, settings: Settings | None = None):
        super().__init__()
        self.settings = settings or Settings.load()
        self.lessons = smart.Lessons(app_dir() / "lessons.jsonl", self.settings.league)
        self.stream_guard = StreamGuard(self.settings.on_stream)  # before any window opens
        self.browser = TradeBrowser(self)
        self.notice = Notice()
        self.exchange = ExchangeStore(app_dir() / "exchange.db")
        self.sync = ExchangeSync(
            self.exchange, self.settings.league, self.prices_changed.emit
        )
        self.uniques = UniquePrices(
            app_dir() / "cache", self.settings.league, self.prices_changed.emit
        )
        self.worth = Worth(self.exchange, self.uniques, self.settings.league)
        self.art = ArtLibrary(app_dir() / "art", self.prices_changed.emit)
        self.ritual = RitualPrices(self.settings, self.art, self.worth)
        self.ritual.problem.connect(self.notice.say)
        self.ritual.settings_changed.connect(self.save)
        self.overlay = Overlay(self.settings, self.lessons, self.browser, self.sync, self.worth)
        self.progress = Progress.load(app_dir() / "ritual-guide.json")
        self.leveling = LevelingGuide(self.settings, Journal(app_dir() / "leveling.json"))
        self.islands = IslandWatch(self.settings)
        values = Values(self.worth)
        self.guide = GuideWindow(
            self.settings, self.browser, self.worth, self.progress, self.leveling, self.set, self.islands, values
        )
        self.pinned = PinnedList(
            self.settings, self.progress, lambda: self.leveling.active or self.islands.active
        )
        self.hints = ExpeditionHints(self.settings, self.islands, values, lambda: self.leveling.active)
        self.leveling_overlay = LevelingOverlay(self.settings, self.leveling)
        self.left_behind = LeftBehind(self.settings, self.leveling)
        self.craft = CraftWindow(self.settings, self.worth, lambda: self.art.pictures, app_dir() / "craft.json")
        self.stream_window = StreamWindow(self.settings)
        self.sign_in_window: SignInWindow | None = None
        self.updater = Updater(self.update_changed.emit)
        self.update_notice = UpdateNotice(self.updater)
        self.settings_window = SettingsWindow(self)
        self.overlay_open = self.guide_open = self.craft_open = False  # read by the hotkeys' own threads
        self.hotkeys: dict[str, GlobalHotkey] = {}
        self.command_keys: list[GlobalHotkey] = []
        self._clipboard: QMimeData | None = None  # what was there before a chat command
        self.escape: GlobalHotkey | None = None

        self.overlay.sign_in.connect(self.open_sign_in)
        self.overlay.open_settings.connect(self.open_settings)
        self.overlay.settings_changed.connect(self.save)
        self.overlay.closed.connect(self._overlay_closed)
        self.hotkey_pressed.connect(self.check_hovered)
        self.guide_pressed.connect(self.toggle_guide)
        self.craft_pressed.connect(self.toggle_craft)
        self.next_pressed.connect(self.next_step)
        self.back_pressed.connect(self.undo_step)
        self.skip_pressed.connect(self.leveling.skip_step)
        self.command_pressed.connect(self.send_command)
        self.escape_pressed.connect(self._escape)
        self.prices_changed.connect(self.overlay.prices_updated)
        self.prices_changed.connect(self.guide.prices_updated)
        self.prices_changed.connect(self.craft.prices_updated)
        self.craft.closed.connect(self._craft_closed)
        self.craft.open_settings.connect(self.open_settings)
        self.guide.closed.connect(self._guide_closed)
        self.guide.changed.connect(self.pinned.redraw)
        self.guide.open_settings.connect(lambda: self.open_settings(self.guide.mechanic))
        self.guide.trade.sign_in.connect(self.open_sign_in)
        self.pinned.step.connect(self.guide.set_step)
        self.pinned.finish.connect(self.guide.finish_map)
        self.pinned.unpin.connect(self.unpin)
        self.pinned.moved.connect(self.save)
        self.leveling_overlay.moved.connect(self.save)
        self.hints.moved.connect(self.save)
        self.islands.changed.connect(self.guide.expedition_changed)
        self.prices_changed.connect(self.hints.redraw)
        self.leveling_overlay.step.connect(
            lambda key, on: self.leveling.set_step(self.leveling.run, key, on)
        )
        self.prices_changed.connect(self._look_at_leagues)
        self._make_tray()
        self.update_changed.connect(self._update_changed)

        problems = [self._start_hotkey(name) for name in HOTKEYS]
        problems.append(self._start_commands())
        problem = next(filter(None, problems), "")
        if problem:
            self.settings_window.say(problem)
            self.settings_window.show()
        else:
            ready = (f"{APP_NAME} is ready. {self.settings.hotkey} checks prices, "
                     f"{self.settings.guide_key} opens the guides and {self.settings.craft_key} plans crafts (work in progress).")  # fmt: skip
            if self.settings.exp_hints and not self.settings.log_told:
                ready += ("\nIt reads the game's log to show hints on Expedition islands. "
                          "You can turn that off in the settings.")  # fmt: skip
                self.set("log_told", True)
            self.notice.say(ready)
        QTimer.singleShot(0, game_data)  # load early so the first check is quick
        for thread in (self.sync, self.uniques, self.art, self.updater):
            thread.start()
        if self.settings.stream_window:
            self.stream_window.start()

    def _make_tray(self) -> None:
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.setToolTip(APP_NAME)
        self.menu = QMenu()
        self.update_entry = QAction("", self.menu)
        self.update_entry.triggered.connect(self.install_update)
        self.update_entry.setVisible(False)
        self.menu.addAction(self.update_entry)
        for text, action in (
            ("Guides", self.toggle_guide),
            ("Crafting (work in progress)", self.toggle_craft),
            ("Settings", self.open_settings),
            ("Sign in to the trade site", self.open_sign_in),
            ("Quit", self.quit),
        ):
            entry = QAction(text, self.menu)
            entry.triggered.connect(lambda _checked=False, action=action: action())
            self.menu.addAction(entry)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(
            lambda reason: self.open_settings()
            if reason == QSystemTrayIcon.ActivationReason.DoubleClick
            else None
        )
        self.tray.show()

    # -------------------------------------------------------- updates

    def _update_changed(self) -> None:
        found = self.updater.state == updates.FOUND
        self.update_entry.setText(f"Update to {self.updater.version}")
        self.update_entry.setVisible(found)
        self.update_notice.refresh()
        self.settings_window.update_changed()
        if self.updater.state == updates.READY:
            self.quit()  # Velopack is waiting for it, and starts the new version

    def install_update(self) -> None:
        self.updater.install()
        self._update_changed()

    # -------------------------------------------------------- leagues

    def leagues(self) -> list[str]:
        """The ones that are running now, as far as the exchange feed shows."""
        return running(self.exchange.seen())

    def _look_at_leagues(self) -> None:
        league = self.settings.league
        following = next_league(league, self.exchange.seen())
        if following:
            logging.info("%s has ended, so on to %s", league, following)
            self.set("league", following)
            self.notice.say(f"{league} has ended. Prices are for {following} now.\nYou can change that in the settings.")
        self.settings_window.leagues_changed()

    # ------------------------------------------------------- settings

    def set(self, name: str, value) -> None:
        if value == "" or value is None:
            return
        setattr(self.settings, name, value)
        if name == "league":
            self.lessons.set_league(value)
            self.sync.set_league(value)
            self.uniques.set_league(value)
            self.worth.league = value
            self.ritual.clear()
        elif name == "on_stream":
            self.stream_guard.set_visible(value)
        elif name == "stream_window":
            self.stream_window.start() if value else self.stream_window.stop()
        elif name == "stream_solid":
            self.stream_window.update()
        elif name == "pin_read_only":
            self.pinned.set_read_only(value)
        elif name == "level_read_only":
            self.leveling_overlay.set_read_only(value)
        elif name == "level_on":
            self.leveling.start() if value else self.leveling.stop()
        elif name == "exp_hints":
            self.islands.start() if value else self.islands.stop()
        elif name == "exp_read_only":
            self.hints.set_read_only(value)
        if name.startswith("exp_"):
            self.hints.redraw()
            self.guide.expedition_changed()
        if name.startswith("breach_"):
            self.guide.breach_changed()
        if name.startswith("level_"):
            self.leveling.refresh()
        self.save()

    def save(self) -> None:
        try:
            self.settings.save()
        except OSError as error:
            self.settings_window.say(f"Settings couldn't be saved: {error}")

    def open_settings(self, tab: str = "") -> None:
        self.overlay.dismiss(return_focus=False)
        self.guide.dismiss(return_focus=False)
        self.craft.dismiss(return_focus=False)
        if tab:
            self.settings_window.show_tab(tab)
        else:
            self.settings_window.redraw()  # lessons or prices may have changed
        self.settings_window.show()
        self.settings_window.raise_()
        self.settings_window.activateWindow()

    def open_sign_in(self) -> None:
        self.overlay.dismiss(return_focus=False)
        self.guide.dismiss(return_focus=False)
        self.craft.dismiss(return_focus=False)
        if self.sign_in_window is None:
            self.sign_in_window = SignInWindow(self.browser)
        self.sign_in_window.open()

    def restart(self) -> None:
        """Start a new copy. It asks this one to quit, as running start.bat again does."""
        how = [] if is_built() else ["-m", "poe2_companion"]
        if not QProcess.startDetached(sys.executable, how, str(project_folder())):
            self.settings_window.say("It couldn't restart by itself. Close it from its tray icon, then start it again.")

    def _start_hotkey(self, name: str) -> str:
        """Returns a problem to show, or an empty string."""

        def has_steps() -> bool:
            pinned = self.progress.pinned and not self.islands.active
            return (self.leveling.active or pinned) and game_is_focused()

        action, when = {
            "hotkey": (self.hotkey_pressed.emit, lambda: self.overlay_open or game_is_focused()),
            "guide_key": (
                self.guide_pressed.emit,
                lambda: self.guide_open or self.overlay_open or self.craft_open or game_is_focused(),
            ),
            "craft_key": (
                self.craft_pressed.emit,
                lambda: self.craft_open or self.overlay_open or self.guide_open or game_is_focused(),
            ),
            "next_key": (self.next_pressed.emit, has_steps),
            "back_key": (self.back_pressed.emit, has_steps),
            "skip_key": (self.skip_pressed.emit, lambda: self.leveling.active and game_is_focused()),
        }[name]
        try:
            hotkey = GlobalHotkey(getattr(self.settings, name), action, when=when)
            hotkey.start()
        except HotkeyError as error:
            return str(error)
        self.hotkeys[name] = hotkey
        return ""

    def change_hotkey(self, name: str, text: str) -> str:
        """Returns a problem to show, or an empty string."""
        previous = getattr(self.settings, name)
        if text == previous and name in self.hotkeys:
            return ""
        problem = self._refuse_key(text, name)
        if problem:
            return problem
        if name in self.hotkeys:
            self.hotkeys.pop(name).stop()
        setattr(self.settings, name, text)
        problem = self._start_hotkey(name)
        if problem:
            setattr(self.settings, name, previous)
            self._start_hotkey(name)
            return problem
        self.set(name, text)
        self.pinned.redraw()
        self.leveling.refresh()
        return ""

    def _refuse_key(self, text: str, own: str | int) -> str:
        """Why these keys can't be used, or an empty string. Own is what they are for."""
        for other, title in HOTKEYS.items():
            if other != own and getattr(self.settings, other).lower() == text.lower():
                return f'{text} is already used for "{title}".'
        for index, (key, command) in enumerate(self.settings.commands):
            if index != own and key.lower() == text.lower():
                return f"{text} is already used for {command}."
        if "That key" in text:
            return "Use a letter, a number, or F1 to F12."
        try:
            parse_hotkey(text)
        except HotkeyError as error:
            return str(error)
        return ""

    # -------------------------------------------------- chat commands

    def _start_commands(self) -> str:
        for hotkey in self.command_keys:
            hotkey.stop()
        self.command_keys = []
        problem = ""
        for key, command in self.settings.commands:
            try:
                hotkey = GlobalHotkey(
                    key, lambda command=command: self.command_pressed.emit(command), when=game_is_focused
                )
                hotkey.start()
                self.command_keys.append(hotkey)
            except HotkeyError as error:
                problem = str(error)
        return problem

    def change_command(self, index: int, key: str, command: str) -> str:
        """Returns a problem to show, or an empty string."""
        command = command.strip()
        if not command.startswith("/") or len(command) < 2 or not command.isprintable():
            return "A chat command starts with a slash, such as /hideout."
        problem = self._refuse_key(key, index)
        if problem:
            return problem
        rows = [list(row) for row in self.settings.commands]
        rows[index:index + 1] = [[key, command]]
        self.set("commands", rows)
        return self._start_commands()

    def reset_commands(self, rows: list) -> None:
        self.set("commands", rows)
        self._start_commands()

    def remove_command(self, index: int) -> None:
        self.set("commands", [row for place, row in enumerate(self.settings.commands) if place != index])
        self._start_commands()

    def send_command(self, command: str) -> None:
        """One key press types one command, as if the player did."""
        clipboard = QGuiApplication.clipboard()
        if self._clipboard is None:
            before, kept = clipboard.mimeData(), QMimeData()
            for kind in before.formats() if before else ():
                kept.setData(kind, before.data(kind))
            self._clipboard = kept
            QTimer.singleShot(600, self._restore_clipboard)  # once the game has pasted it
        clipboard.setText(command)
        send_chat_command()

    def _restore_clipboard(self) -> None:
        kept, self._clipboard = self._clipboard, None
        if kept is not None:
            QGuiApplication.clipboard().setMimeData(kept)

    # ---------------------------------------------------------- guide

    def next_step(self) -> None:
        if self.leveling.active:
            self.leveling.next_step()
        else:
            self.guide.next_step()

    def undo_step(self) -> None:
        if self.leveling.active:
            self.leveling.undo_step()
        else:
            self.guide.undo_step()

    def toggle_guide(self) -> None:
        if self.guide.isVisible():
            self.guide.dismiss()
            return
        game = self._leave_others()
        if game:
            release_held_keys()  # before the guide takes the focus
        self.settings_window.hide()
        self.guide.open(game)
        self.guide_open = True
        self._take_escape()

    def _leave_others(self) -> int:
        """Closes the window that's open, and returns the game's."""
        for window in (self.overlay, self.guide, self.craft):
            if window.isVisible():
                window.dismiss(return_focus=False)
                return window.game_window
        return foreground_window() if game_is_focused() else 0

    def toggle_craft(self) -> None:
        if self.craft.isVisible():
            self.craft.dismiss()
            return
        text = ""
        if game_is_focused() and copy_hovered_item(timeout=0.25, detailed=True):
            text = QGuiApplication.clipboard().text()
        game = self._leave_others()
        if game:
            release_held_keys()
        self.settings_window.hide()
        self.craft.open(game, text)
        self.craft_open = True
        self._take_escape()

    def _craft_closed(self) -> None:
        self.craft_open = False
        self._release_escape()

    def _guide_closed(self) -> None:
        self.guide_open = False
        self._release_escape()

    def _escape(self) -> None:
        popup = QApplication.activePopupWidget()
        if popup is not None:  # an open list
            popup.close()
            return
        if self.guide.isVisible():
            self.guide.step_back()
        elif self.craft.isVisible():
            self.craft.step_back()
        else:
            self.overlay.dismiss()

    def unpin(self) -> None:
        self.progress.pinned = False
        self.progress.save()

    def guide_start_over(self) -> None:
        self.progress.start_over()
        self.progress.save()
        self.pinned.redraw()

    # ---------------------------------------------------- price check

    def check_hovered(self) -> None:
        if self.overlay.isVisible():
            self.overlay.dismiss()
            return
        if not game_is_focused():
            return
        self.overlay.game_window = foreground_window()
        if not copy_hovered_item():
            self.ritual.scan()  # no item there, so it's for the Ritual window
            return
        release_held_keys()  # before the overlay takes the focus
        problem = self.check_text(QGuiApplication.clipboard().text())
        if problem:
            self.notice.say(problem)

    def check_text(self, text: str) -> str:
        """Returns a problem to show, or an empty string."""
        try:
            item = parse_item(text)
        except NotAnItem as error:
            return str(error)
        self.guide.dismiss(return_focus=False)
        self.craft.dismiss(return_focus=False)
        self.overlay.show_item(item)
        self.learn_price(item)  # listings show their price, so each check can teach
        self.overlay_open = True
        self._take_escape()
        return ""

    def _take_escape(self) -> None:
        """Esc closes the overlay instead of opening the game's menu."""
        if self.escape is None:
            try:
                escape = GlobalHotkey("Esc", self.escape_pressed.emit)
                escape.start()
                self.escape = escape
            except HotkeyError:
                pass  # the Close button still works

    def _overlay_closed(self) -> None:
        self.overlay_open = False
        self._release_escape()

    def _release_escape(self) -> None:
        if self.overlay_open or self.guide_open or self.craft_open:
            return  # still needed, or needed again
        if self.escape is not None and self.escape.is_held:
            # Still pressed. Letting go now would open the game's menu.
            QTimer.singleShot(30, self._release_escape)
            return
        if self.escape is not None:
            self.escape.stop()
            self.escape = None

    # ------------------------------------------------------- learning

    def learn_price(self, item: Item) -> bool:
        rates = self.worth.rates()
        if not item.price or item.price[1] not in rates:
            return False
        rows = build_filters(item, self.settings.percent)
        if not smart.suggest(item, rows, self.lessons):
            return False
        divine = item.price[0] * rates[item.price[1]]
        return self.lessons.learn_price(
            smart.slot_name(item), smart.item_refs(item, rows), round(divine, 4)
        )

    def quit(self) -> None:
        self.overlay_open = self.guide_open = self.craft_open = False
        if self.escape is not None:
            self.escape.stop()
            self.escape = None
        for hotkey in self.hotkeys.values():
            hotkey.stop()
        for hotkey in self.command_keys:
            hotkey.stop()
        for thread in (self.sync, self.uniques, self.art, self.ritual, self.pinned,
                       self.leveling, self.leveling_overlay, self.left_behind, self.islands, self.hints,
                       self.stream_window, self.updater, self.update_notice, self.craft):  # fmt: skip
            thread.stop()
        self.tray.hide()
        # Pages must go before the profile they belong to.
        self.overlay.page.deleteLater()
        self.guide.trade.page.deleteLater()
        if self.sign_in_window is not None:
            self.sign_in_window.page.deleteLater()
        QTimer.singleShot(100, QApplication.quit)


def start_log() -> None:
    """Notes what the app does, for finding problems. Never item text."""
    folder = log_dir()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            folder / "companion.log", maxBytes=200_000, backupCount=1, encoding="utf-8"
        )
    except OSError:
        return
    logging.basicConfig(
        handlers=[handler], level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    sys.excepthook = lambda *error: logging.critical("Unexpected error", exc_info=error)
    logging.info("Started %s%s on Python %s, %s", __version__, " (built)" if is_built() else "", sys.version.split()[0], sys.platform)


def close_other_copy() -> None:
    """Ask a copy that's already running to quit, so this one can take over."""
    socket = QLocalSocket()
    socket.connectToServer(CHANNEL)
    if socket.waitForConnected(500):
        socket.waitForDisconnected(3000)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    settings = Settings.load()
    set_scale(settings.scale)  # before any window is made
    load_look(app)
    app.setWindowIcon(app_icon())
    app.setQuitOnLastWindowClosed(False)  # it lives in the tray
    app_dir().mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(app_dir() / "running.lock"))
    if not lock.tryLock(100):
        close_other_copy()
        if not lock.tryLock(6000):
            QMessageBox.information(
                None, APP_NAME,
                f"An older {APP_NAME} is still running. Right-click its icon near the clock, "
                "choose Quit, then start it again.",
            )  # fmt: skip
            return 0
    start_log()
    logging.info("Streams and screenshots %s the app", "show" if settings.on_stream else "leave out")
    companion = Companion(settings)
    server = QLocalServer()
    QLocalServer.removeServer(CHANNEL)
    server.listen(CHANNEL)
    server.newConnection.connect(companion.quit)  # a newer copy is starting
    return app.exec()
