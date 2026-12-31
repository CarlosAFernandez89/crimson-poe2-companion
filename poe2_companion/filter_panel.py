"""The More filters panel: the trade site's other filters, which keep working while it's closed."""

from __future__ import annotations

from dataclasses import dataclass, field

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from .itemparser import Item
from .price_widgets import Segments, range_boxes
from .site_filters import BY_KEY, CORRUPTED, STATUS, YES_NO, SiteFilter, describe, groups_for, span
from .trade import Filter, starting_site
from .widgets import button, label, px

PANEL_WIDTH = 470
PRICE = ("trade_filters", "price")
ELSEWHERE = {PRICE, CORRUPTED.key}  # these have a place in the main window


@dataclass
class Hidden:
    """What's set in the panel, for one item."""

    site: dict[tuple[str, str], dict] = field(default_factory=dict)
    at_least: int = 0  # of the ticked prefixes and suffixes, or 0 for all
    without: list[Filter] = field(default_factory=list)
    usual: dict[tuple[str, str], dict] = field(default_factory=dict)  # on from the start

    @classmethod
    def start(cls, item: Item) -> Hidden:
        site = starting_site(item)
        return cls(site=site, usual=dict(site))

    def set(self, key: tuple[str, str], value: dict | None) -> None:
        if value:
            self.site[key] = value
        else:
            self.site.pop(key, None)

    def reset(self) -> None:
        kept = {key: value for key, value in self.site.items() if key in ELSEWHERE}
        self.site = {key: value for key, value in self.usual.items() if key not in ELSEWHERE} | kept
        self.at_least, self.without = 0, []

    def tags(self) -> list[tuple[str, bool, object]]:
        """What's on: its words, whether the player set it, and how to turn it off."""
        found = []
        if self.at_least:
            found.append((f"At least {self.at_least} of the mods", True, lambda: setattr(self, "at_least", 0)))
        for row in self.without:
            found.append((f"Without {row.label}", True, lambda row=row: self.without.remove(row)))
        for key, value in self.site.items():
            if key not in ELSEWHERE:
                own = self.usual.get(key) != value
                found.append((describe(BY_KEY[key], value), own, lambda key=key: self.set(key, None)))
        return sorted(found, key=lambda tag: not tag[1])  # the player's own first


class FilterPanel(QFrame):
    """Slides over the listings. Every change goes straight into Hidden."""

    changed = Signal()
    pick_unwanted = Signal(QWidget)

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("filters")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(px(18), px(12), px(10), px(12))
        layout.setSpacing(px(10))
        top = QHBoxLayout()
        top.setSpacing(px(14))
        top.addWidget(label("More filters", "strong", wrap=False), 1)
        top.addWidget(button("Reset", self._reset, "link"))
        top.addWidget(button("Close", self.hide, "link"))
        top.addSpacing(px(8))
        layout.addLayout(top)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find a filter")
        self.find.setAccessibleName("Find a filter")
        self.find.textChanged.connect(self._narrow)
        layout.addWidget(self.find)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.area, 1)
        self.hidden = Hidden()
        self.status = "securable"
        self.others_open = False
        self.hide()

    def show_for(self, item: Item, hidden: Hidden, listed: set, status: str, mods: int, crafting: str) -> None:
        """Listed: filters the main window has. Mods: how many prefixes and suffixes are ticked."""
        self.item, self.hidden, self.listed, self.status = item, hidden, listed, status
        self.mods, self.crafting = mods, crafting
        self.redraw()

    def redraw(self) -> None:
        place = self.area.verticalScrollBar().value()
        self.parts: list[tuple[str, list[QWidget]]] = []  # words to find a row by, and its widgets
        self.headings: list[tuple[QWidget, list[int], bool]] = []  # with the rows below it
        body = QWidget()
        grid = QGridLayout(body)
        grid.setContentsMargins(0, 0, px(12), 0)
        grid.setHorizontalSpacing(px(8))
        grid.setVerticalSpacing(px(6))
        grid.setColumnStretch(0, 1)
        line = self._how_to_match(grid) if self.crafting != "normal" else 0
        for title, rows in groups_for(self.item, self.listed | ELSEWHERE | self._fixed()):
            other = title == "Filters for other items"
            if other:
                heading = button(title, self._toggle_others, "link")
                grid.addWidget(heading, line, 0, Qt.AlignmentFlag.AlignLeft)
            else:
                heading = label(title, "muted", wrap=False)
                grid.addWidget(heading, line, 0)
            heading.setContentsMargins(0, px(8), 0, 0)
            grid.setRowMinimumHeight(line, px(30))
            line, below = line + 1, []
            for one in rows:
                below.append(len(self.parts))
                self._row(grid, line, one)
                line += 1
            self.headings.append((heading, below, other))
        grid.setRowStretch(line, 1)
        self.area.setWidget(body)
        self._narrow(self.find.text())
        body.adjustSize()
        self.area.verticalScrollBar().setValue(place)

    def _fixed(self) -> set[tuple[str, str]]:
        """A white or blue base has its rarity, and only known items are bases."""
        return {("type_filters", "rarity"), ("misc_filters", "identified")} if self.crafting else set()

    def _how_to_match(self, grid: QGridLayout) -> int:
        heading = label("How to match", "muted", wrap=False)
        grid.addWidget(heading, 0, 0)
        words = label("Ticked prefixes and suffixes")
        choices = {"0": "All"} | {str(n): f"{n}+" for n in range(1, max(self.mods, self.hidden.at_least + 1, 2))}
        if len(choices) > 5:
            match = QComboBox()
            match.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            for key, text in choices.items():
                match.addItem(text if key == "0" else f"At least {key}", key)
            match.setCurrentIndex(match.findData(str(self.hidden.at_least)))
            match.activated.connect(lambda _index: self._match(match.currentData()))
        else:
            match = Segments("How many must match", choices, str(self.hidden.at_least))
            match.picked.connect(self._match)
        grid.addWidget(words, 1, 0)
        grid.addWidget(match, 1, 1, 1, 2, Qt.AlignmentFlag.AlignRight)
        unwanted = label("Mods it must not have")
        add = button("Add mod", lambda: self.pick_unwanted.emit(add), "link")
        grid.addWidget(unwanted, 2, 0)
        grid.addWidget(add, 2, 1, 1, 2, Qt.AlignmentFlag.AlignRight)
        self.parts.append(("how to match all at least count ticked", [words, match]))
        self.parts.append(("not without must not have", [unwanted, add]))
        line = 3
        for row in self.hidden.without:
            text = label(row.label)
            text.setIndent(px(12))
            drop = button("\u00d7", lambda row=row: self._allow(row), "remove")
            drop.setAccessibleName(f"Allow {row.label}")
            grid.addWidget(text, line, 0, 1, 2)
            grid.addWidget(drop, line, 2, Qt.AlignmentFlag.AlignRight)
            self.parts.append((f"not without {row.label}", [text, drop]))
            line += 1
        self.headings.append((heading, list(range(len(self.parts))), False))
        return line

    def _row(self, grid: QGridLayout, line: int, one: SiteFilter) -> None:
        value = self.hidden.site.get(one.key, {})
        words = label(one.label)
        grid.addWidget(words, line, 0)
        if one.kind == "range":
            low, high = range_boxes(
                one.label, value.get("min"), value.get("max"), 1, one.name in ("aps", "crit", "reload_time"),
                lambda: self._set(one, span(low.value, high.value)),
            )  # fmt: skip
            both = QWidget()
            across = QHBoxLayout(both)
            across.setContentsMargins(0, 0, 0, 0)
            across.setSpacing(px(8))
            across.addWidget(low)
            across.addWidget(high)
            grid.addWidget(both, line, 1, 1, 2, Qt.AlignmentFlag.AlignRight)
            parts = [both]
        elif one.kind == "text":
            box = QLineEdit(value.get("input", ""))
            box.setAccessibleName(one.label)
            box.setPlaceholderText("Account name")
            box.setFixedWidth(px(190))
            box.textEdited.connect(lambda text: self._set(one, {"input": text.strip()} if text.strip() else None))
            grid.addWidget(box, line, 1, 1, 2, Qt.AlignmentFlag.AlignRight)
            parts = [box]
        elif one.kind == "switch" or one.choices is YES_NO:
            choices = {"": "Off", "true": "On"} if one.kind == "switch" else YES_NO
            part = Segments(one.label, choices, value.get("option", ""))
            part.picked.connect(lambda key: self._set(one, {"option": key} if key else None))
            grid.addWidget(part, line, 1, 1, 2, Qt.AlignmentFlag.AlignRight)
            parts = [part]
        else:
            usual = self.status if one is STATUS else ""
            box = QComboBox()
            box.setAccessibleName(one.label)
            box.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            for key, text in one.choices.items():
                box.addItem(text, key)
            box.setCurrentIndex(max(0, box.findData(value.get("option", usual))))
            box.activated.connect(
                lambda _index: self._set(one, None if box.currentData() == usual else {"option": box.currentData()})
            )
            box.setFixedWidth(px(230))
            grid.addWidget(box, line, 1, 1, 2, Qt.AlignmentFlag.AlignRight)
            parts = [box]
        self.parts.append((f"{one.label} {' '.join(one.choices.values())}".lower(), [words, *parts]))

    def _set(self, one: SiteFilter, value: dict | None) -> None:
        self.hidden.set(one.key, value)
        self.changed.emit()

    def _match(self, key: str) -> None:
        self.hidden.at_least = int(key)
        self.changed.emit()

    def _allow(self, row: Filter) -> None:
        self.hidden.without.remove(row)
        self.redraw()
        self.changed.emit()

    def _reset(self) -> None:
        self.hidden.reset()
        self.redraw()
        self.changed.emit()

    def _toggle_others(self) -> None:
        self.others_open = not self.others_open
        self._narrow(self.find.text())

    def _narrow(self, text: str) -> None:
        """Show what fits the words. Filters for other items stay folded until asked for."""
        words = text.lower().split()
        for heading, below, other in self.headings:
            any_left = False
            for index in below:
                about, widgets = self.parts[index]
                fits = all(word in about.lower() for word in words)
                any_left |= fits
                for widget in widgets:
                    widget.setVisible(fits and (not other or self.others_open or bool(words)))
            heading.setVisible(any_left)
            if other:
                arrow = "\u25b4" if self.others_open or words else "\u25be"
                heading.setText(f"Filters for other items {arrow}")
