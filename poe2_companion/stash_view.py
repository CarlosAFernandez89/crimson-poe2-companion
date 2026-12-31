"""One stash search in a guide: what it finds, its limits, the text and a button to copy it."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from .settings import Settings
from .stash import TOP_TIER
from .widgets import Stepper, button, label, px, rule

Limit = tuple[str, str, int, int, str]  # words before it, setting, lowest, highest, unit
TIER: Limit = ("Tier at least", "stash_tier", 1, TOP_TIER, "")


class StashSearch(QWidget):
    def __init__(self, title: str, detail: str, make: Callable[[], str], copy: Callable[[str, str], None], what: str,
                 settings: Settings, change: Callable[[str, object], None], limits: tuple[Limit, ...] = ()):  # fmt: skip
        super().__init__()
        self.make, self.change = make, change
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(px(5))
        column.addWidget(rule())
        row = QHBoxLayout()
        row.setSpacing(px(14))
        words = QVBoxLayout()
        words.setSpacing(0)
        words.addWidget(label(title, "strong"))
        words.addWidget(label(detail, "muted"))
        row.addLayout(words, 1)
        for before, name, low, high, unit in limits:
            part = QHBoxLayout()
            part.setSpacing(px(8))
            part.addWidget(label(before, wrap=False))
            stepper = Stepper(before.lower(), low, high, getattr(settings, name), unit)
            stepper.changed.connect(lambda value, name=name: self._set(name, value))
            part.addWidget(stepper)
            row.addLayout(part)
        self.copy = button("Copy", lambda: copy(self.make(), what))
        self.copy.setAccessibleName(f"Copy the stash search for {title}")
        row.addWidget(self.copy, 0, Qt.AlignmentFlag.AlignVCenter)
        column.addLayout(row)
        self.text = label(make(), "small")
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        column.addWidget(self.text)

    def _set(self, name: str, value: int) -> None:
        self.change(name, value)
        self.text.setText(self.make())


def heading(layout: QVBoxLayout) -> None:
    layout.addWidget(label("Find them in your stash", "strong"))
    layout.addWidget(label("Copy one and paste it in the stash's search box. Everything that fits lights up. "
                           "The game has to be in English.", "muted"))  # fmt: skip
