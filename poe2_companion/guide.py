"""The guides' window, and the checklist that can stay on the game."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Callable

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import breach, expedition, ritual_guide as know
from .breach_view import BreachPages
from .expedition_view import ExpeditionPages, IslandWatch
from .itemparser import DATA_DIR
from .leveling_view import LevelingGuide, LevelingPages
from .panels import GamePanel, OnGame, TradeBrowser, TradePane, close_icon, settings_icon
from .quote import number
from .ritual_view import short_number
from .settings import Settings
from .stash import LIMIT
from .stash_view import TIER, StashSearch, heading
from .widgets import Stepper, button, clear, css, label, px, rule, tick
from .worth import Worth, in_best_unit

WIDTH, HEIGHT = 1130, 730
SIDE = 340  # the tablet, next to the trade site
GUIDES = {  # each one with its own tabs
    "leveling": ("Leveling", LevelingPages.TABS),
    "ritual": ("Ritual", [
        ("tablets", "Tablets"), ("atlas", "Atlas"), ("chain", "The chain"),
        ("map", "Each map"), ("buy", "What to buy"), ("types", "Ritual types"),
    ]),
    "expedition": ("Expedition", ExpeditionPages.TABS),
    "breach": ("Breach", BreachPages.TABS),
}  # fmt: skip


@lru_cache(maxsize=1)
def _omens() -> list[str]:
    names = json.loads((DATA_DIR / "exchange.json").read_text("utf-8"))
    return [name for name in names if name.startswith("Omen of ")]


def _column(widget: QWidget, spacing: int = 8, margins: tuple[int, int, int, int] = (0, 0, 0, 0)) -> QVBoxLayout:
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(*(px(size) if size else 0 for size in margins))
    layout.setSpacing(px(spacing) if spacing else 0)
    return layout


def _card() -> QFrame:
    frame = QFrame()
    frame.setObjectName("card")
    return frame


def step_text(key_text: str, hotkey: str) -> str:
    return key_text.replace("{hotkey}", hotkey)


class GuideWindow(GamePanel):
    open_settings = Signal()
    changed = Signal()  # ticks, the map or the pin

    def __init__(self, settings: Settings, browser: TradeBrowser, worth: Worth, progress: know.Progress,
                 leveling: LevelingGuide, change: Callable[[str, object], None],
                 watch: IslandWatch, values: expedition.Values):  # fmt: skip
        super().__init__()
        self.setWindowTitle("Guides")
        self.settings, self.worth, self.progress = settings, worth, progress
        self.leveling = leveling
        self.pages = LevelingPages(settings, leveling, change, self.show_tab, self.dismiss)
        self.islands = ExpeditionPages(settings, watch, values, change, self.redraw, self.find_irradiated,
                                      self._copy)
        self.breaches = BreachPages(settings, worth, change, self.find_breach, self._copy)
        self.change = change
        # The lowest rolls to accept, for each tablet that can be searched for.
        self.irradiated = {"random": 1, "effect": 10}
        self.breach_tablets = {key: dict(tablet.rolls) for key, tablet in breach.TABLETS.items()}
        self.finding: tuple | None = None  # the guide that knows the tablet, and its rolls
        leveling.changed.connect(self._leveling_changed)
        self.mechanic = "leveling" if settings.level_on else "ritual"
        self.tab = self._first_tab()
        self._tabs = {self.mechanic: self.tab}  # where each guide was left
        self._find_place = True  # scroll to where the character is
        self.slot: int | None = None  # the tablet being searched for
        self.searched = ""  # the search the trade page shows

        layout = _column(self, 0)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.addWidget(self._make_header())
        layout.addWidget(self._make_tabs())
        layout.addWidget(rule())
        self.above = QWidget()  # between the tabs and the page
        self.above_row = QHBoxLayout(self.above)
        self.above_row.setContentsMargins(px(18), px(9), px(18), px(7))
        self.above_row.setSpacing(px(10))
        layout.addWidget(self.above)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.shop = QWidget()
        sides = QHBoxLayout(self.shop)
        sides.setContentsMargins(0, 0, 0, 0)
        sides.setSpacing(0)
        self.editor_side = QFrame()
        self.editor_side.setObjectName("item")
        self.editor_side.setFixedWidth(px(SIDE))
        self.editor = _column(self.editor_side, 8, (18, 12, 16, 14))
        sides.addWidget(self.editor_side)
        # Made now, because adding a web page later would rebuild the whole window.
        self.trade = TradePane(browser)
        self.trade.found.connect(self._found)
        self.trade.empty.connect(self._nobody)
        sides.addWidget(self.trade, 1)
        self.body = QStackedWidget()
        self.body.addWidget(self.scroll)
        self.body.addWidget(self.shop)
        layout.addWidget(self.body, 1)

        self.message = label("", "small")
        self.message.setContentsMargins(px(18), px(6), px(18), px(8))
        self.message.hide()
        layout.addWidget(self.message)
        self.quiet = QTimer(self, singleShot=True, interval=5000)
        self.quiet.timeout.connect(self.message.hide)
        self._later = QTimer(self, singleShot=True, interval=0)
        self._later.timeout.connect(self.draw)

    # --------------------------------------------------------- window

    def _make_header(self) -> QWidget:
        header = QFrame()
        header.setObjectName("header")
        row = QHBoxLayout(header)
        row.setContentsMargins(px(18), px(8), px(10), px(8))
        row.setSpacing(px(14))
        title = label("Guides", wrap=False)
        title.setStyleSheet(css("font-family: 'Alegreya Sans SC'; font-size: 23px; font-weight: 700;"))
        row.addWidget(title)
        self.mechanics = QButtonGroup(self)
        for index, (key, (name, _)) in enumerate(GUIDES.items()):
            choice = button(name, lambda key=key: self.show_guide(key), "mechanic")
            choice.setCheckable(True)
            self.mechanics.addButton(choice, index)
            row.addWidget(choice)
        row.addStretch(1)
        for icon, action in ((settings_icon(), self.open_settings.emit), (close_icon(), self.dismiss)):
            icon.clicked.connect(lambda _checked=False, action=action: action())
            row.addWidget(icon)
        return header

    def _make_tabs(self) -> QWidget:
        bar = QWidget()
        row = QHBoxLayout(bar)
        row.setContentsMargins(px(18), px(9), px(18), 0)
        row.setSpacing(px(20))
        self.tab_row = row
        return bar

    def _fill_tabs(self) -> None:
        clear(self.tab_row)
        self.tabs = QButtonGroup(self)
        for index, (key, title) in enumerate(GUIDES[self.mechanic][1]):
            tab = button(title, lambda key=key: self.show_tab(key), "tab")
            tab.setCheckable(True)
            tab.setChecked(key == self.tab)
            self.tabs.addButton(tab, index)
            self.tab_row.addWidget(tab, 0, Qt.AlignmentFlag.AlignBottom)
        self.tab_row.addStretch(1)
        if self.mechanic == "ritual":
            text = "Unpin checklist" if self.progress.pinned else "Pin checklist"
            self.tab_row.addWidget(button(text, self.toggle_pin, "tab"))
        elif self.mechanic == "leveling":
            self.pages.add_tools(self.tab_row, self.tab)
        clear(self.above_row)
        if self.mechanic == "leveling":
            self.pages.add_character(self.above_row)
        elif self.mechanic == "expedition":
            self.islands.add_choices(self.above_row)
        elif self.mechanic == "breach":
            self.breaches.add_choices(self.above_row)
        self.above.setVisible(self.mechanic in ("expedition", "breach") and not self.finding or self.mechanic == "leveling" and self.settings.level_on)

    def open(self, game_window: int) -> None:
        self.game_window = game_window
        if self.mechanic == "leveling" and self.tab != "rewards":
            self.leveling.viewed = ""
            self.tab = self._first_tab()
            self._find_place = True
        area = self._game_area()
        width, height = min(area.width() - 20, px(WIDTH)), min(area.height() - 40, px(HEIGHT))
        self.setFixedSize(width, height)
        self.trade.fit(width - px(SIDE))
        self.move(area.left() + (area.width() - width) // 2, area.top() + (area.height() - height) // 2)
        self.draw()
        self._come_forward(area)

    def _leave(self) -> None:
        self.trade.stop()

    def step_back(self) -> None:
        """Esc: from the trade site to the tablets, and from there to the game."""
        if self.shopping:
            self.show_all()
        else:
            self.dismiss()

    def say(self, text: str) -> None:
        self.message.setText(text)
        self.message.show()
        self.quiet.start()

    # --------------------------------------------------------- drawing

    def _first_tab(self) -> str:
        return self.pages.first_tab() if self.mechanic == "leveling" else GUIDES[self.mechanic][1][0][0]

    def show_guide(self, mechanic: str) -> None:
        if mechanic != self.mechanic:
            self._tabs[self.mechanic] = self.tab
            self.mechanic = mechanic
            self.show_tab(self._tabs.get(mechanic) or self._first_tab())
        self.redraw()

    @property
    def shopping(self) -> bool:
        """The trade site is next to a tablet."""
        return self.tab == "tablets" and self.slot is not None or self.finding is not None

    def expedition_changed(self) -> None:
        """A setting, or the island."""
        if self.isVisible() and self.mechanic == "expedition" and not self.shopping:
            self.redraw()

    def breach_changed(self) -> None:
        if self.isVisible() and self.mechanic == "breach" and not self.shopping:
            self.redraw()

    def _leveling_changed(self) -> None:
        if self.isVisible() and self.mechanic == "leveling":
            self.redraw()

    def show_tab(self, key: str) -> None:
        if key != self.tab:
            self._find_place = key == self.pages.first_tab()
            self.tab, self.slot, self.finding = key, None, None
            self.trade.stop()
            self.scroll.verticalScrollBar().setValue(0)
        self.redraw()

    def redraw(self) -> None:
        """Soon, because the button that asked may be about to go."""
        self._later.start()

    def draw(self) -> None:
        self.mechanics.button(list(GUIDES).index(self.mechanic)).setChecked(True)
        self._fill_tabs()
        self.body.setCurrentWidget(self.shop if self.shopping else self.scroll)
        if self.shopping:
            self._draw_editor()
            return
        place = self.scroll.verticalScrollBar().value()
        page = QWidget()
        layout = _column(page, 10, (18, 14, 18, 16))
        if self.mechanic == "leveling":
            self.pages.draw(self.tab, layout)
        elif self.mechanic == "expedition":
            self.islands.draw(self.tab, layout)
        elif self.mechanic == "breach":
            self.breaches.draw(self.tab, layout)
        else:
            getattr(self, f"_draw_{self.tab}")(layout)
        layout.addStretch(1)
        self.scroll.setWidget(page)
        if self._find_place and self.pages.here is not None:
            page.adjustSize()
            page.layout().activate()
            place = self.pages.here.y() - px(14)
        self._find_place = False
        self.scroll.verticalScrollBar().setValue(place)

    def _save(self) -> None:
        self.progress.save()
        self.changed.emit()

    def prices_updated(self) -> None:
        if self.isVisible() and self.tab in ("tablets", "chain", "buy", "remnants", "genesis", "sell", "hives") and not self.shopping:
            self.redraw()

    def _price(self, divines: float | None) -> str:
        if divines is None:
            return ""
        amount, unit = in_best_unit(divines, self.worth.rates())
        return f"{short_number(amount)} {unit}"

    # --------------------------------------------------------- tablets

    def _draw_tablets(self, layout: QVBoxLayout) -> None:
        goals = QHBoxLayout()
        goals.setSpacing(px(8))
        goals.addWidget(label("I'm farming", wrap=False))
        for key, (title, _, _) in know.GOALS.items():
            goal = button(title, lambda key=key: self._choose(key), "choice")
            goal.setCheckable(True)
            goal.setChecked(self.progress.goal == key)
            goals.addWidget(goal)
        about = know.GOALS[self.progress.goal][1] if self.progress.goal else (
            "Your own mix. Pick a goal to start from its set again."
        )
        goals.addSpacing(px(6))
        goals.addWidget(label(about, "muted"), 1)
        layout.addLayout(goals)

        cards = QHBoxLayout()
        cards.setSpacing(px(12))
        for index, tablet in enumerate(self.progress.tablets):
            card = _card()
            card.setProperty("bought", tablet.bought)
            card.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            column = _column(card, 8, (12, 11, 12, 11))
            self._add_editor(column, index)
            column.addStretch(1)
            worth = self._price(self.worth.divines([know.FAITH], "unique")) if tablet.kind == "faith" else ""
            find = button(f"Find it, about {worth}" if worth else "Find it", lambda i=index: self.find(i), "search")
            find.setProperty("due", True)
            column.addWidget(find)
            self._add_actions(column, index, browser=True)
            cards.addWidget(card, 1)
        layout.addLayout(cards)
        self.summary = _card()
        _column(self.summary, 8, (14, 11, 14, 11))
        self._fill_summary()
        layout.addWidget(self.summary)
        layout.addSpacing(px(6))
        heading(layout)
        self.any_tablet = StashSearch(
            "Any useful tablet", "Has at least one attribute from the tablets above, or is Freedom of Faith if you use "
            "it. To find one exact tablet, use Copy stash search on its card.",
            lambda: know.any_stash_search(self.progress.tablets), self._copy, "useful tablets", self.settings,
            self.change)  # fmt: skip
        layout.addWidget(self.any_tablet)
        layout.addWidget(self._waystones())

    def _waystones(self) -> StashSearch:
        return StashSearch(
            "Waystones", "Leaves out less recovery, lower maximum resistances and more stun buildup.",
            lambda: know.waystone_search(self.settings.stash_tier, self.settings.stash_pack), self._copy,
            "good waystones", self.settings, self.change,
            (TIER, ("Pack size at least", "stash_pack", 0, 99, "%")))  # fmt: skip

    def _choose(self, goal: str) -> None:
        self.progress.choose(goal)
        self._save()
        self.redraw()

    def _add_editor(self, column: QVBoxLayout, index: int) -> None:
        """What to look for on one tablet."""
        tablet = self.progress.tablets[index]
        kind = QComboBox()
        kind.setAccessibleName(f"Tablet {index + 1}")
        kind.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        kind.addItem("Ritual Tablet (rare)", "rare")
        kind.addItem(f"{know.FAITH} (unique)", "faith")
        kind.setCurrentIndex(kind.findData(tablet.kind))
        kind.activated.connect(lambda _index: self._set_kind(index, kind.currentData()))
        column.addWidget(kind)
        if tablet.kind == "faith":
            self._add_line(column, "Twice as many rerolls", "Always on this tablet")
            cost = Stepper("extra cost", know.COST_LOW, know.COST_HIGH, tablet.cost, "%")
            cost.changed.connect(lambda value: self._set_cost(index, value))
            self._add_line(column, "Extra cost, at most", "Rolls 10 to 15% more tribute", cost)
            self._add_line(column, "Uses", "Guides disagree on 5 or 10, so check the tooltip")
            return
        for key, value in tablet.mods.items():
            mod = know.MODS[key]
            hint = mod.hint
            stepper = None
            if not mod.fixed:
                hint = f"{hint}. " if hint else ""
                hint += f"Rolls {mod.low} to {mod.high}{mod.unit}"
                stepper = Stepper(f"lowest {mod.title.lower()}", mod.low, mod.high, value)
                stepper.changed.connect(lambda roll, key=key: self._set_roll(index, key, roll))
            remove = button("\u00d7", lambda key=key: self._remove(index, key), "remove")
            remove.setAccessibleName(f"Remove {mod.title}")
            self._add_line(column, mod.title, hint, stepper, remove)
        for side, title in ((know.SUFFIX, "Add a Ritual attribute"), (know.PREFIX, "Add a monster attribute")):
            choices = tablet.can_add(side)
            if choices:
                adder = QComboBox()
                adder.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                adder.addItem(f"{title} ({side})", "")
                for key in choices:
                    adder.addItem(know.MODS[key].title, key)
                adder.activated.connect(lambda _index, adder=adder: self._add(index, adder.currentData()))
                column.addWidget(adder)

    def _add_line(self, column: QVBoxLayout, title: str, detail: str, *tools: QWidget | None) -> None:
        column.addWidget(rule())
        row = QHBoxLayout()
        row.setSpacing(px(8))
        words = QVBoxLayout()
        words.setSpacing(0)
        words.addWidget(label(title))
        if detail:
            words.addWidget(label(detail, "small"))
        row.addLayout(words, 1)
        for tool in tools:
            if tool is not None:
                row.addWidget(tool, 0, Qt.AlignmentFlag.AlignVCenter)
        column.addLayout(row)

    def _add_actions(self, column: QVBoxLayout, index: int, browser: bool = False) -> None:
        tablet = self.progress.tablets[index]
        row = QHBoxLayout()
        row.addWidget(button("Copy stash search", lambda: self._copy_stash(index), "link"))
        row.addStretch(1)
        if browser:
            row.addWidget(button("Open in browser", lambda: self._open_browser(index), "link"))
        column.addLayout(row)
        text = f"I have it, {tablet.uses} uses left" if tablet.bought else "I have it"
        column.addWidget(tick(text, tablet.bought, lambda on: self._set_bought(index, on)))

    def _fill_summary(self) -> None:
        layout = self.summary.layout()
        clear(layout)
        totals = self.progress.totals()
        bought = sum(tablet.bought for tablet in self.progress.tablets)
        boxes = QHBoxLayout()
        boxes.setSpacing(px(20))
        shown = [*totals.boxes(), ("This set", f"{bought} of 3 bought", "10 uses cover a whole chain", bought == 3)]
        for title, value, detail, good in shown:
            box = QVBoxLayout()
            box.setSpacing(0)
            box.addWidget(label(title, "small"))
            big = label(value, "good" if good else "big")
            box.addWidget(big)
            box.addWidget(label(detail, "small"))
            boxes.addLayout(box, 1)
        layout.addLayout(boxes)
        if totals.monsters():
            layout.addWidget(label(f"Also: {totals.monsters()}.", "muted"))
        if totals.advice():
            layout.addWidget(label(totals.advice(), "warning"))

    def _edited(self, index: int, redraw: bool = True) -> None:
        self.progress.goal = ""
        self._save()
        if redraw:
            self.redraw()
        elif self.slot is not None:
            self._show_due()
        else:
            self._fill_summary()
            self.any_tablet.text.setText(self.any_tablet.make())

    def _set_kind(self, index: int, kind: str) -> None:
        if kind != self.progress.tablets[index].kind:
            mods = {"defer": 25, "omens": 45} if kind == "rare" else {}
            self.progress.tablets[index] = know.Tablet(kind, mods)
            self._edited(index)

    def _set_cost(self, index: int, value: int) -> None:
        self.progress.tablets[index].cost = value
        self._edited(index, redraw=False)

    def _set_roll(self, index: int, key: str, value: int) -> None:
        self.progress.tablets[index].mods[key] = value
        self._edited(index, redraw=False)

    def _remove(self, index: int, key: str) -> None:
        self.progress.tablets[index].mods.pop(key, None)
        self._edited(index)

    def _add(self, index: int, key: str) -> None:
        if key:
            self.progress.tablets[index].mods[key] = know.MODS[key].low
            self._edited(index)

    def _set_bought(self, index: int, on: bool) -> None:
        tablet = self.progress.tablets[index]
        tablet.bought, tablet.uses = on, know.FULL_USES
        self._save()
        self.redraw()

    def _open_browser(self, index: int) -> None:
        url = know.tablet_url(self.progress.tablets[index], self.settings.league, self.settings.listing)
        QDesktopServices.openUrl(QUrl.fromEncoded(url.encode("ascii")))

    def _copy_stash(self, index: int) -> None:
        self._copy(know.stash_search(self.progress.tablets[index]), "tablets like this one")

    def _copy(self, text: str, what: str) -> None:
        if not text:
            self.say("Add an attribute first.")
        elif len(text) > LIMIT:
            self.say(f"That's longer than the {LIMIT} letters the stash search takes. Remove an attribute first.")
        else:
            QGuiApplication.clipboard().setText(text)
            self.say(f"Copied. Paste it in the stash search to light up {what}.")

    # ------------------------------------------------------ trade site

    def find(self, index: int) -> None:
        self.slot = index
        self.draw()
        self.search()

    def find_irradiated(self) -> None:
        self._find_rolls(expedition, self.irradiated)

    def find_breach(self, key: str) -> None:
        self._find_rolls(breach, self.breach_tablets[key])

    def _find_rolls(self, guide, rolls: dict[str, int]) -> None:
        self.finding = guide, rolls
        self.draw()
        self.search()

    def show_all(self) -> None:
        self.slot, self.finding = None, None
        self.trade.stop()
        self.redraw()

    def _url(self) -> str:
        if self.finding:
            guide, rolls = self.finding
            return guide.tablet_url(rolls, self.settings.league, self.settings.listing)
        return know.tablet_url(self.progress.tablets[self.slot], self.settings.league, self.settings.listing)

    def search(self) -> None:
        self.searched = self._url()
        self.trade.search(self.searched)
        self._show_due()

    def _draw_editor(self) -> None:
        clear(self.editor)
        back = "Back to the guide" if self.finding else "Back to all three tablets"
        self.editor.addWidget(button(back, self.show_all, "link"), 0, Qt.AlignmentFlag.AlignLeft)
        if self.finding:
            self._add_rolls(self.editor)
        else:
            self._add_editor(self.editor, self.slot)
        self.editor.addStretch(1)
        self.again = button("Search again", self.search, "search")
        self.editor.addWidget(self.again)
        if self.finding:
            guide, rolls = self.finding
            find = button("Copy stash search", lambda: self._copy(guide.stash_search(rolls), "tablets like this one"),
                          "link")  # fmt: skip
            self.editor.addWidget(find, 0, Qt.AlignmentFlag.AlignLeft)
        else:
            self._add_actions(self.editor, self.slot)
        self._show_due()

    def _add_rolls(self, column: QVBoxLayout) -> None:
        """What to look for on an Irradiated or a Breach Tablet."""
        guide, rolls = self.finding
        column.addWidget(label(guide.TABLET, "strong"))
        column.addWidget(label("Tick what it should have. The more you ask for, the dearer it gets.", "small"))
        for key, (title, hint, _id, low, high) in guide.TABLET_MODS.items():
            wanted = key in rolls
            stepper = None
            unit = "%" if high > 3 else ""
            if low < high and wanted:
                stepper = Stepper(f"lowest {title.lower()}", low, high, rolls[key], unit)
                stepper.changed.connect(lambda roll, key=key: self._want(key, roll))
            column.addWidget(rule())
            row = QHBoxLayout()
            row.setSpacing(px(8))
            detail = hint if low == high else f"Rolls {low} to {high}{unit}"
            row.addWidget(tick(title, wanted, lambda on, key=key, low=low: self._want(key, low if on else 0, True),
                               detail), 1)  # fmt: skip
            if stepper is not None:
                row.addWidget(stepper, 0, Qt.AlignmentFlag.AlignVCenter)
            column.addLayout(row)

    def _want(self, key: str, roll: int, redraw: bool = False) -> None:
        rolls = self.finding[1]
        if roll:
            rolls[key] = roll
        else:
            rolls.pop(key, None)
        if redraw:
            self.redraw()
        else:
            self._show_due()

    def _show_due(self) -> None:
        due = self._url() != self.searched
        self.again.setProperty("due", due)
        self.again.style().polish(self.again)
        if due and self.searched:
            self.trade.status.setText("Changed, not searched yet")

    def _found(self) -> None:
        if self.shopping and self._url() == self.searched:
            self.trade.status.setText("Cheapest first")

    def _nobody(self) -> None:
        self.trade.show_instead(
            "Nobody is selling one like this",
            "Lower a roll or remove an attribute, then search again. If none ever show up, "
            "sign in to the trade site first.",
        )

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.shopping:
            self.search()

    # ------------------------------------------------------ other tabs

    def _draw_atlas(self, layout: QVBoxLayout) -> None:
        taken = len(self.progress.nodes)
        top = QHBoxLayout()
        top.addWidget(label(f"Tick what you've taken: {taken} of {len(know.NODES)}. Patient Devotion also counts "
                            "towards free deferring on the Tablets tab.", "muted"), 1)  # fmt: skip
        everything = taken == len(know.NODES)
        top.addWidget(button("Clear" if everything else "I have them all",
                             lambda: self._take_all(not everything)))  # fmt: skip
        layout.addLayout(top)
        grid = QGridLayout()
        grid.setHorizontalSpacing(px(28))
        grid.setVerticalSpacing(px(2))
        for index, (key, title, detail) in enumerate(know.NODES):
            row = tick(title, key in self.progress.nodes, lambda on, key=key: self._take(key, on), detail)
            grid.addWidget(row, index // 2, index % 2)
        for column in (0, 1):
            grid.setColumnStretch(column, 1)
        layout.addLayout(grid)

    def _take(self, key: str, on: bool) -> None:
        (self.progress.nodes.add if on else self.progress.nodes.discard)(key)
        self._save()
        self.redraw()

    def _take_all(self, on: bool) -> None:
        self.progress.nodes = {key for key, *_ in know.NODES} if on else set()
        self._save()
        self.redraw()

    def _draw_chain(self, layout: QVBoxLayout) -> None:
        layout.addWidget(label("A Head of the King links six Ritual maps. Bonuses and bosses build up as you go, "
                               "so the last maps pay the most.", "muted"))  # fmt: skip
        price = self._price(self.worth.divines([know.HEAD], "trade"))
        sides = QHBoxLayout()
        sides.setSpacing(px(28))
        steps = QVBoxLayout()
        steps.setSpacing(px(8))
        for count, text in enumerate(know.CHAIN, 1):
            row = QHBoxLayout()
            row.setSpacing(px(10))
            row.addWidget(label(str(count), "gold", wrap=False), 0, Qt.AlignmentFlag.AlignTop)
            row.addWidget(label(text.replace("{price}", f", about {price}" if price else "")), 1)
            steps.addWidget(rule())
            steps.addLayout(row)
        steps.addStretch(1)
        sides.addLayout(steps, 1)
        notes = QVBoxLayout()
        notes.setSpacing(px(10))
        for title, text in know.CHAIN_NOTES:
            card = _card()
            column = _column(card, 2, (14, 10, 14, 10))
            column.addWidget(label(title, "strong"))
            column.addWidget(label(text))
            notes.addWidget(card)
        notes.addStretch(1)
        sides.addLayout(notes, 1)
        layout.addLayout(sides)

    def _draw_map(self, layout: QVBoxLayout) -> None:
        progress = self.progress
        maps = QHBoxLayout()
        maps.setSpacing(px(6))
        for count in range(1, know.MAPS + 1):
            state = "now" if count == progress.map else "done" if count < progress.map else "later"
            box = label(str(count), wrap=False)
            box.setProperty("map", state)
            box.setAlignment(Qt.AlignmentFlag.AlignCenter)
            box.setFixedSize(px(36), px(36))
            maps.addWidget(box)
        maps.addSpacing(px(8))
        late = progress.map >= 5
        maps.addWidget(label("Most bosses come back on these maps, so skip Delirium." if late else
                             "Defer more now and buy later. Deferred omens get cheaper.", "muted"), 1)  # fmt: skip
        layout.addLayout(maps)
        group = QWidget()
        steps = _column(group, 0)
        for key, text in know.STEPS:
            steps.addWidget(rule())
            steps.addWidget(tick(step_text(text, self.settings.hotkey), key in progress.done,
                                 lambda on, key=key: self.set_step(key, on), crossed=True))  # fmt: skip
        layout.addWidget(group)
        actions = QHBoxLayout()
        actions.setSpacing(px(8))
        done = button("Chain finished" if progress.map == know.MAPS else f"Map {progress.map} done",
                      self.finish_map, "search")  # fmt: skip
        done.setProperty("due", True)
        actions.addWidget(done)
        left = progress.uses_left()
        needed = know.MAPS - progress.map + 1
        if left is None:
            note = label('Tick "I have it" on your tablets to count their uses here.', "muted")
        elif left < needed:
            note = label(f"Tablets: {left} uses left, too few to finish this chain.", "warning")
        else:
            note = label(f"Tablets: {left} uses left.", "muted")
        actions.addSpacing(px(6))
        actions.addWidget(note, 1)
        layout.addLayout(actions)
        layout.addSpacing(px(6))
        heading(layout)
        layout.addWidget(self._waystones())

    def set_step(self, key: str, on: bool) -> None:
        (self.progress.done.add if on else self.progress.done.discard)(key)
        self._save()
        self.redraw()

    def next_step(self) -> None:
        self.progress.next_step()
        self._save()
        if self.isVisible():
            self.redraw()

    def undo_step(self) -> None:
        self.progress.undo_step()
        self._save()
        if self.isVisible():
            self.redraw()

    def finish_map(self) -> None:
        if self.progress.finish_map():
            self.say("Chain finished. Ready for the next Head of the King.")
        self._save()
        self.redraw()

    def toggle_pin(self) -> None:
        self.progress.pinned = not self.progress.pinned
        self._save()
        if self.progress.pinned:
            self.dismiss()
        else:
            self.redraw()

    def _table(self, layout: QVBoxLayout, titles: list[str], rows: list[list[str]], stretch: list[int], marked) -> None:
        grid = QGridLayout()
        grid.setHorizontalSpacing(px(18))
        grid.setVerticalSpacing(px(7))
        for column, title in enumerate(titles):
            grid.addWidget(label(title, "small", wrap=False), 0, column)
            grid.setColumnStretch(column, stretch[column])
        for line, row in enumerate(rows, 1):
            grid.addWidget(rule(), line * 2 - 1, 0, 1, len(titles))
            for column, text in enumerate(row):
                role = marked(line - 1, column)
                grid.addWidget(label(text, role), line * 2, column, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(grid)

    def _draw_buy(self, layout: QVBoxLayout) -> None:
        rates = self.worth.rates()
        least = self.settings.ritual_min * rates.get(self.settings.ritual_unit, 0)
        rows = know.shopping(self.worth, _omens(), least)
        amount = f"{number(self.settings.ritual_min)} {self.settings.ritual_unit}" if least else "0"
        layout.addWidget(label(f"Belts first, then the dearest omens worth at least {amount}, your minimum. "
                               "Prices refresh every hour. "
                               f"{self.settings.hotkey} shows them on the rewards themselves.", "muted"))  # fmt: skip
        self._table(
            layout, ["Reward", "Price", "What to do"],
            [[name, self._price(price) or "No price yet", advice] for name, price, advice in rows], [4, 2, 6],
            lambda line, column: "strong" if column == 0 else "gold" if column == 1 and rows[line][1] else
            "muted" if column == 1 else "",
        )  # fmt: skip

    def _draw_types(self, layout: QVBoxLayout) -> None:
        layout.addWidget(label("Each map has one type, shown by its altar. It sets the hazard and, with Spreading "
                               "Darkness, which uniques you're offered. Pick Tainted: it's the only type that "
                               "favors belts.", "muted"))  # fmt: skip
        self._table(
            layout, ["Type", "Hazard", "How to handle it", "Favors these uniques"],
            [list(row) for row in know.TYPES], [2, 5, 4, 3],
            lambda line, column: "gold" if line == 0 and column in (0, 3) else "strong" if column == 0 else "",
        )  # fmt: skip


class PinnedList(OnGame):
    """The checklist for this map, left on the game while playing."""

    unpin = Signal()
    finish = Signal()
    step = Signal(str, bool)

    def __init__(self, settings: Settings, progress: know.Progress, busy: Callable[[], bool] = lambda: False):
        super().__init__(settings, "pin", 370)
        self.progress = progress
        self.busy = busy  # another guide is using this place
        self.set_read_only(settings.pin_read_only)

    def wanted(self) -> bool:
        return self.progress.pinned and not self.busy()

    def draw(self) -> None:
        clear(self.column)
        read_only = self.settings.pin_read_only
        top = QHBoxLayout()
        top.setSpacing(px(8))
        top.addWidget(label(f"Ritual, map {self.progress.map} of {know.MAPS}", "strong", wrap=False), 1)
        if not read_only:
            top.addWidget(button("Map done", self.finish.emit, "small"))
            top.addWidget(button("Unpin", self.unpin.emit, "small"))
        self.column.addLayout(top)
        for key, text in know.STEPS:
            changed = None if read_only else (lambda on, key=key: self.step.emit(key, on))
            self.column.addWidget(tick(step_text(text, self.settings.hotkey), key in self.progress.done,
                                       changed, crossed=True))  # fmt: skip
        everything = len(self.progress.done) == len(know.STEPS)
        action = "starts the next map" if everything else "ticks the next step"
        self.column.addWidget(label(f"{self.settings.next_key} {action}, {self.settings.back_key} goes back", "small"))
        self.fit()
