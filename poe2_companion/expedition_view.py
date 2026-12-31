"""The Expedition hints on the game, and the guide's pages in the guides window."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QObject, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QCheckBox, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import expedition as know
from .game_log import LogReader
from .leveling import Event
from .panels import OnGame
from .settings import Settings
from .stash_view import TIER, StashSearch, heading
from .widgets import Switch, button, clear, label, px, rich, rule
from .worth import in_best_unit

TAIL = 200_000  # bytes of the log to look back when the app starts
MINIMUMS = {0.5: "Half a divine", 1.0: "1 divine", 3.0: "3 divines"}
RANK_ROLES = {"best": "gold", "great": "gold", "good": "", "fine": "muted", "poor": "muted", "risky": "warning"}


class IslandWatch(QObject):
    """Knows which Grand Expedition the character is in, from the game's log."""

    changed = Signal()
    _news = Signal(object, str, object, bool)  # from the log's own thread

    def __init__(self, settings: Settings, find: Callable | None = None):
        super().__init__()
        self.settings, self.find = settings, find
        self.reader: LogReader | None = None
        self.island: know.Island | None = None
        self._news.connect(self._take)
        if settings.exp_hints:
            self.start()

    @property
    def active(self) -> bool:
        """The hints belong on the game. Also read by the hotkey's thread."""
        return self.settings.exp_hints and self.island is not None

    @property
    def problem(self) -> str:
        return self.reader.problem if self.reader else ""

    def start(self) -> None:
        if self.reader is None:
            options = {"find": self.find} if self.find else {}
            self.reader = LogReader("", 0, self._news.emit, tail=TAIL, **options)
            self.reader.start()

    def stop(self) -> None:
        if self.reader is not None:
            self.reader.stop()
            self.reader = None
        self._go(None)

    def _take(self, events: list[Event], _log: str, _offset: int, _live: bool) -> None:
        if self.reader is None:
            return
        island = self.island
        for event in events:
            if event.kind == "area":
                island = know.island_after(event.text, island)
            elif event.kind == "select":
                island = None  # choosing a character
        self._go(island)

    def _go(self, island: know.Island | None) -> None:
        if island != self.island:
            self.island = island
            self.changed.emit()


class ExpeditionHints(OnGame):
    """What is worth remembering on an island, always on the game while there."""

    def __init__(self, settings: Settings, watch: IslandWatch, values: know.Values,
                 busy: Callable[[], bool] = lambda: False):  # fmt: skip
        super().__init__(settings, "exp", 360)
        self.watch, self.values = watch, values
        self.busy = busy  # the leveling guide is using this place
        watch.changed.connect(self.redraw)
        self.set_read_only(settings.exp_read_only)

    def wanted(self) -> bool:
        return self.watch.active and not self.busy()

    def _part(self, title: str) -> None:
        self.column.addSpacing(px(6))
        self.column.addWidget(rule())
        self.column.addSpacing(px(4))
        if title:
            self.column.addWidget(label(title, "small"))

    def draw(self) -> None:
        clear(self.column)
        self.values.refresh()
        settings, island = self.settings, self.watch.island or know.UNKNOWN
        remnants = settings.exp_farm == "remnants"
        top = QHBoxLayout()
        top.setSpacing(px(10))
        top.addWidget(label(island.name, "strong"), 1)
        if island.key:
            top.addWidget(label("Grand Expedition", "small", wrap=False), 0, Qt.AlignmentFlag.AlignTop)
        self.column.addLayout(top)
        if settings.exp_note and island.hint:
            self.column.addWidget(label(island.hint, "reward"))
        if settings.exp_pass and remnants:
            self._part("Pass these on")
            row = QHBoxLayout()
            row.setSpacing(px(8))
            row.addWidget(label(", ".join(know.ranked("best")), "gold", wrap=False))
            row.addWidget(label(", ".join(know.ranked("great")), "strong", wrap=False))
            row.addStretch(1)
            self.column.addLayout(row)
            self.column.addWidget(label(f"Then {', '.join(know.ranked('good'))}", "small"))
        if settings.exp_lit:
            self._part("")
            self._add_stops()
        if settings.exp_avoid and settings.exp_avoid_runes:
            self._part("You can't do")
            self.column.addWidget(label(", ".join(settings.exp_avoid_runes), "never"))
        if settings.exp_order:
            self._part("Order" if remnants else "Chests")
            self.column.addWidget(label(know.ORDER["remnants" if remnants else "chests"]))
        self.fit()

    def _add_stops(self) -> None:
        grid = QGridLayout()
        grid.setHorizontalSpacing(px(12))
        grid.setVerticalSpacing(px(1))
        rows = [("Stop if lit", "Slots", "Pays")]
        rows += [(f"{stop.rune} {know.ORDINALS[stop.slot]}", stop.sizes, stop.short)
                 for stop in know.hint_stops(self.values, self.settings.exp_min)]  # fmt: skip
        for line, row in enumerate(rows):
            for column, text in enumerate(row):
                role = "small" if not line else ("strong", "muted", "")[column]
                grid.addWidget(label(text, role, wrap=False), line, column)
        grid.setColumnStretch(2, 1)
        self.column.addLayout(grid)
        self.column.addWidget(label("9 or 10 slots: always look", "reward"))


def slot_picture(slot: int, size: int) -> QPixmap:
    """A row of slots with the lit one filled."""
    sharp = 2
    wide, tall, gap = px(8), px(13), 2
    picture = QPixmap(QSize(size * (wide + gap), tall) * sharp)
    picture.setDevicePixelRatio(sharp)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    for place in range(size):
        lit = place + 1 == slot
        painter.setPen(QColor("#e9c65c" if lit else "#8a6d75"))
        painter.setBrush(QColor("#e9c65c") if lit else Qt.BrushStyle.NoBrush)
        painter.drawRect(place * (wide + gap), 0, wide - 1, tall - 1)
    painter.end()
    return picture


class ExpeditionPages:
    """The Expedition guide's tabs in the guides window."""

    TABS = [("remnants", "Remnants"), ("runes", "Runes"), ("island", "Each island"), ("islands", "Islands"),
            ("setup", "Setup")]  # fmt: skip
    ACROSS = 8  # runes in a row

    def __init__(self, settings: Settings, watch: IslandWatch, values: know.Values,
                 change: Callable[[str, object], None], redraw: Callable[[], None],
                 find_tablets: Callable[[], None], copy: Callable[[str, str], None]):  # fmt: skip
        self.settings, self.watch, self.values = settings, watch, values
        self.change, self.redraw, self.find_tablets, self.copy = change, redraw, find_tablets, copy
        self.rune = "Power"
        self.start: tuple[int, int] | None = None  # slot and size, or the best one
        self.smaller = False  # list the smaller rewards too

    def price(self, reward: know.Reward) -> str:
        divines = self.values.of(reward)
        if divines is None:
            return ""
        amount, unit = in_best_unit(divines, self.values.worth.rates())
        shown = f"{amount:,.0f}" if amount >= 10 else f"{amount:.1f}".removesuffix(".0")
        return f"{'' if self.values.is_live(reward) else 'about '}{shown} {unit}"

    def add_choices(self, row: QHBoxLayout) -> None:
        """Above the page, so they stay in sight."""
        row.addWidget(label("I'm farming", wrap=False))
        for key, title in know.FARMS.items():
            farm = button(title, lambda key=key: self.change("exp_farm", key), "choice")
            farm.setCheckable(True)
            farm.setChecked(self.settings.exp_farm == key)
            row.addWidget(farm)
        row.addStretch(1)
        row.addWidget(label("Show hints on islands", wrap=False))
        name = "Show hints on Expedition islands"
        row.addWidget(Switch(name, self.settings.exp_hints, lambda on: self.change("exp_hints", on)))

    def draw(self, tab: str, layout: QVBoxLayout) -> None:
        self.values.refresh()
        getattr(self, f"_draw_{tab}")(layout)

    # -------------------------------------------------------- remnants

    def _choose(self, rune: str, start: tuple[int, int] | None = None) -> None:
        self.rune, self.start, self.smaller = rune, start, False
        self.redraw()

    def _draw_remnants(self, layout: QVBoxLayout) -> None:
        stops = know.stops(self.values, know.WORTH_IT)
        paying = {stop.rune for stop in stops}
        layout.addWidget(label("Which rune is lit?", "strong"))
        runes = QGridLayout()
        runes.setSpacing(px(5))
        for place, rune in enumerate(know.lit_runes()):
            choice = button(rune, lambda rune=rune: self._choose(rune), "choice")
            choice.setCheckable(True)
            choice.setChecked(rune == self.rune)
            choice.setProperty("pays", rune in paying)
            runes.addWidget(choice, place // self.ACROSS, place % self.ACROSS)
        layout.addLayout(runes)

        layout.addWidget(label("Where, and how many slots?", "strong"))
        slot, size = self.start or know.best_start(self.rune, self.values)
        places = QGridLayout()
        places.setSpacing(px(5))
        for place, (at, of) in enumerate(know.starts(self.rune)):
            choice = button(f"{know.ORDINALS[at]} of {of}", lambda at=at, of=of: self._choose(self.rune, (at, of)),
                            "choice")  # fmt: skip
            picture = slot_picture(at, of)
            choice.setIcon(QIcon(picture))
            choice.setIconSize(picture.deviceIndependentSize().toSize())
            choice.setCheckable(True)
            choice.setChecked((at, of) == (slot, size))
            places.addWidget(choice, place // 5, place % 5, Qt.AlignmentFlag.AlignLeft)
        places.setColumnStretch(5, 1)
        layout.addLayout(places)
        self._add_rewards(layout, slot, size)

        layout.addSpacing(px(8))
        layout.addWidget(label("Every start worth a divine or more", "strong"))
        layout.addWidget(label("Any other lit rune is only worth it for what it passes on.", "muted"))
        grid = self._grid(["Lit rune", "Slot", "Best reward by size"], [2, 3, 9])
        for line, stop in enumerate(stops, 1):
            self._rule(grid, line, 3)
            grid.addWidget(button(stop.rune, lambda stop=stop: self._choose(stop.rune, (stop.slot, stop.pays[-1][0])),
                                  "link"), line * 2, 0, Qt.AlignmentFlag.AlignLeft)  # fmt: skip
            where = QHBoxLayout()
            where.setSpacing(px(8))
            slots = QLabel()
            slots.setPixmap(slot_picture(stop.slot, stop.size))
            where.addWidget(slots)
            where.addWidget(label(know.ORDINALS[stop.slot], wrap=False), 1)
            grid.addLayout(where, line * 2, 1)
            pays = ", ".join(f"{count} slots: [b]{reward.title}[/b]" for count, reward in stop.pays)
            grid.addWidget(rich(pays), line * 2, 2)
        layout.addLayout(grid)
        layout.addWidget(label("Starts and rewards from Exiled Exchange 2, github.com/Kvan7/Exiled-Exchange-2. "
                               "\"about\" is a price from December 2026, used when too few sell.", "small"))  # fmt: skip

    def _add_rewards(self, layout: QVBoxLayout, slot: int, size: int) -> None:
        found = know.rewards(self.rune, slot, size, self.values)
        large = [reward for reward in found if reward.permanent or self.values.of(reward) is not None
                 and self.values.of(reward) >= 0.01 or reward.size == size > 4]  # fmt: skip
        shown = found if self.smaller or not large else large
        grid = self._grid(["You can pick", "Runes you fight", "Fight", "Worth"], [5, 13, 2, 3])
        for line, reward in enumerate(shown, 1):
            self._rule(grid, line, 4)
            title = QVBoxLayout()
            title.setSpacing(0)
            title.addWidget(label(reward.title, "strong"))
            if reward.permanent:
                title.addWidget(label("Permanent bonus, once per character", "small"))
            grid.addLayout(title, line * 2, 0)
            if reward.runes:
                runes = QHBoxLayout()
                runes.setSpacing(px(4))
                for place, rune in enumerate(reward.runes, 1):
                    chip = label(rune, wrap=False)
                    avoid = rune in self.settings.exp_avoid_runes
                    kind = "avoid" if avoid else "lit" if place == slot else "pass" if rune in know.ranked(
                        "best", "great") else "plain"  # fmt: skip
                    chip.setProperty("rune", kind)
                    runes.addWidget(chip)
                runes.addStretch(1)
                grid.addLayout(runes, line * 2, 1)
            else:
                grid.addWidget(label(f"{reward.size} runes", "muted"), line * 2, 1)
            waves = reward.size - 1
            grid.addWidget(label(f"{waves} wave{'' if waves == 1 else 's'}", wrap=False), line * 2, 2)
            worth = self.price(reward)
            good = (self.values.of(reward) or 0) >= know.WORTH_IT
            text = worth or ("" if reward.permanent else "No price")
            grid.addWidget(label(text, "gold" if good else "" if worth else "muted", wrap=False), line * 2, 3)
        layout.addLayout(grid)
        rest = len(found) - len(large)
        if large and rest:
            text = "Hide the smaller rewards" if self.smaller else f"Show {rest} smaller reward{'s' * (rest > 1)}"
            layout.addWidget(button(text, self._toggle_smaller, "link"), 0, Qt.AlignmentFlag.AlignLeft)

    def _toggle_smaller(self) -> None:
        self.smaller = not self.smaller
        self.redraw()

    # ------------------------------------------------- the other tabs

    def _grid(self, titles: list[str], stretch: list[int]) -> QGridLayout:
        grid = QGridLayout()
        grid.setHorizontalSpacing(px(18))
        grid.setVerticalSpacing(px(6))
        for column, title in enumerate(titles):
            grid.addWidget(label(title, "small", wrap=False), 0, column)
        for column, share in enumerate(stretch):
            grid.setColumnStretch(column, share)
        return grid

    @staticmethod
    def _rule(grid: QGridLayout, line: int, columns: int) -> None:
        grid.addWidget(rule(), line * 2 - 1, 0, 1, columns)

    def _table(self, layout: QVBoxLayout, titles: list[str], rows: list, stretch: list[int], roles: list[str]) -> None:
        grid = self._grid(titles, stretch)
        for line, row in enumerate(rows, 1):
            self._rule(grid, line, len(stretch))
            for column, text in enumerate(row):
                role = roles[column]
                if isinstance(text, tuple):  # with its own look
                    text, role = text
                grid.addWidget(label(text, role), line * 2, column, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(grid)

    def _avoid(self, rune: str, on: bool) -> None:
        now = [name for name in know.RUNES if name in self.settings.exp_avoid_runes and name != rune or
               on and name == rune]  # fmt: skip
        self.change("exp_avoid_runes", now)

    def _draw_runes(self, layout: QVBoxLayout) -> None:
        layout.addWidget(label("The gold rune on a Remnant carries to every later pack. Tick the ones your build can't "
                               "handle, and they turn red everywhere, including the hints.", "muted"))  # fmt: skip
        grid = self._grid(["Rune", "What it does", "Pass it on?", "Can't do"], [3, 14, 3, 2])
        for line, (rune, (rank, about)) in enumerate(know.RUNES.items(), 1):
            self._rule(grid, line, 4)
            grid.addWidget(label(rune, "gold" if rank == "best" else "strong"), line * 2, 0)
            words = QVBoxLayout()
            words.setSpacing(0)
            words.addWidget(label(about))
            if rune == "Opulent":
                words.addWidget(label(know.NEVER_LIT, "small"))
            grid.addLayout(words, line * 2, 1)
            grid.addWidget(label(know.RANKS[rank], RANK_ROLES[rank], wrap=False), line * 2, 2)
            box = QCheckBox()
            box.setChecked(rune in self.settings.exp_avoid_runes)
            box.setAccessibleName(f"My build can't do {rune}")
            box.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            box.toggled.connect(lambda on, rune=rune: self._avoid(rune, on))
            grid.addWidget(box, line * 2, 3)
        layout.addLayout(grid)

    def _draw_island(self, layout: QVBoxLayout) -> None:
        farm = self.settings.exp_farm
        layout.addWidget(label(f"Farming {know.FARMS[farm].lower() if farm == 'chests' else know.FARMS[farm]}", "strong"))
        for count, (title, detail) in enumerate(know.STEPS[farm], 1):
            layout.addWidget(rule())
            row = QHBoxLayout()
            row.setSpacing(px(10))
            row.addWidget(label(str(count), "gold", wrap=False), 0, Qt.AlignmentFlag.AlignTop)
            row.addWidget(rich(f"[b]{title}[/b] {detail}"), 1)
            layout.addLayout(row)
        layout.addSpacing(px(8))
        layout.addWidget(label("Watch out", "strong"))
        layout.addWidget(label(know.WATCH_OUT))

    def _draw_islands(self, layout: QVBoxLayout) -> None:
        card = QWidget()
        card.setObjectName("caution")
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        column = QVBoxLayout(card)
        column.setContentsMargins(px(14), px(10), px(14), px(11))
        column.setSpacing(px(3))
        column.addWidget(label("Getting 8 or more slots", "gold"))
        for line in know.SLOTS:
            column.addWidget(rich(line))
        layout.addWidget(card)
        layout.addWidget(label("Good island modifiers", "strong"))
        self._table(layout, [], know.GOOD_MODIFIERS, [2, 11], ["strong", ""])
        layout.addSpacing(px(6))
        layout.addWidget(label("What each rumour leads to", "strong"))
        layout.addWidget(label("Spend a Logbook on a region with three or more rumours.", "muted"))
        here = self.watch.island
        rows = [[(island.rumour, "strong"), (island.name, "gold" if island == here else ""), island.about,
                 (island.advice, "gold" if island.advice == "Always" else "")] for island in know.ISLANDS]  # fmt: skip
        rows += [[(rumour, "strong"), name, about, "For the boss"] for name, rumour, about in know.BOSSES]
        self._table(layout, ["Rumour", "Island", "What's there", "Take it?"], rows, [4, 4, 9, 3], ["", "", "", ""])

    def _add_stash(self, layout: QVBoxLayout, farm: str) -> None:
        settings = self.settings
        heading(layout)
        bonus = ("Monster effectiveness at least", "stash_effect", 0, 80, "%") if farm == "remnants" else (
            "Item rarity at least", "stash_rarity", 0, 99, "%")  # fmt: skip
        layout.addWidget(StashSearch(
            "Waystones", "Leaves out less recovery and lower maximum resistances.",
            lambda: know.waystone_search(farm, settings.stash_tier, settings.stash_effect, settings.stash_rarity),
            self.copy, "good waystones", settings, self.change, (TIER, bonus)))  # fmt: skip
        if farm == "remnants":
            good = "monster effectiveness, rare monsters, monster rarity or item rarity"
            for title, detail, make in (
                ("Best tablets", f"One more random modifier, and {good}.", know.best_tablets),
                ("Cheaper tablets", f"Any two of {good}.", know.fair_tablets),
            ):
                layout.addWidget(StashSearch(title, detail, make, self.copy, title.lower(), settings, self.change))

    def _draw_setup(self, layout: QVBoxLayout) -> None:
        farm = self.settings.exp_farm
        layout.addWidget(label("What to put in", "strong"))
        self._table(layout, [], know.PUT_IN[farm], [2, 13], ["strong", ""])
        if farm == "remnants":
            find = button("Find these tablets", self.find_tablets, "search")
            find.setProperty("due", True)
            layout.addWidget(find, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(label("Expedition Tablets do nothing on islands. Keep them for normal maps.", "muted"))
        layout.addSpacing(px(6))
        self._add_stash(layout, farm)
        for place, master in enumerate(know.MASTERS[farm]):
            layout.addSpacing(px(6))
            layout.addWidget(label(f"{'Or' if place else 'Atlas Master'}: {master.name}", "strong"))
            layout.addWidget(label(master.why, "muted"))
            self._table(layout, ["Take", "Row", "What it does"], [[name, str(row), text] for name, row, text in
                        master.picks], [5, 1, 14], ["strong", "muted", ""])  # fmt: skip
        layout.addWidget(label(know.MASTER_POINTS, "small"))
        for title, early in (("Expedition passives, first", True), ("Then the rest", False)):
            layout.addSpacing(px(6))
            layout.addWidget(label(title, "strong"))
            rows = [[passive.name, (passive.option[farm], "gold") if passive.option[farm] else ("No option", "muted"),
                     passive.why[farm]] for passive in know.PASSIVES if (farm in passive.first) == early]  # fmt: skip
            self._table(layout, ["Passive", "Set it to", "Why"], rows, [5, 4, 12], ["strong", "", ""])
