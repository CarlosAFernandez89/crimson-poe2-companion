"""The rows and lists the price check window is made of."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .trade import Filter
from .widgets import button, css, label, px

MOD_TYPES = {"": "Any type", "fractured": "Fractured", "crafted": "Crafted", "desecrated": "Desecrated"}


class ValueBox(QLineEdit):
    """A number to type or change with the mouse wheel. Empty means any."""

    changed = Signal()

    def __init__(self, name: str, value: float | None, start: float, decimal: bool, empty: str = "any"):
        super().__init__()
        self.setFixedWidth(px(56))
        self.setStyleSheet(css("padding: 4px 5px;"))
        self.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.setPlaceholderText(empty)
        self.setToolTip("Type a number, or scroll to change it")
        self.setAccessibleName(name)
        self.start, self.decimal = start, decimal
        self.set(value)
        self.textEdited.connect(self.changed)

    @property
    def value(self) -> float | int | None:
        try:
            value = float(self.text().strip().replace(",", "."))
        except ValueError:
            return None
        if value != value or abs(value) == float("inf"):
            return None
        return int(value) if value.is_integer() else value

    def set(self, value: float | None) -> None:
        if value is not None:
            value = round(value, 2) if self.decimal else int(round(value))
        self.setText("" if value is None else str(value))

    def _size(self) -> float:
        return max(abs(self.start) * 0.05, 0.05 if self.decimal else 1)

    def step(self, direction: int) -> None:
        if self.value is None:
            self.set(self.start)
        else:
            size = self._size()
            self.set(self.value + direction * (size if self.decimal else max(1, round(size))))
        self.changed.emit()

    def wheelEvent(self, event) -> None:
        if event.angleDelta().y():
            self.step(1 if event.angleDelta().y() > 0 else -1)
        event.accept()


class AmountBox(ValueBox):
    """A price. It steps by more as it grows, and never goes below nothing."""

    def __init__(self, name: str, empty: str):
        super().__init__(name, None, 1, True, empty)
        self.setFixedWidth(px(62))

    def _size(self) -> float:
        value = self.value or 0
        return 1 if value < 20 else 5 if value < 100 else 25

    def step(self, direction: int) -> None:
        super().step(direction)
        if (self.value or 0) < 0:
            self.set(None)


def range_boxes(name: str, low, high, start: float, decimal: bool, changed) -> tuple[ValueBox, ValueBox]:
    """The least and the most, side by side. Empty means no limit."""
    boxes = ValueBox(f"Lowest {name}", low, start, decimal, "min"), ValueBox(f"Highest {name}", high, start, decimal, "max")
    for box in boxes:
        box.changed.connect(changed)
    return boxes


class Segments(QWidget):
    """A few choices in a row, of which one is on."""

    picked = Signal(str)

    def __init__(self, name: str, choices: dict[str, str], chosen: str):
        super().__init__()
        self.setObjectName("plain")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.buttons: dict[str, QPushButton] = {}
        for key, text in choices.items():
            part = button(text, lambda key=key: self._pick(key), "segment")
            part.setCheckable(True)
            part.setAccessibleName(f"{name}: {text}")
            self.buttons[key] = part
            row.addWidget(part)
        self.set(chosen)

    def set(self, chosen: str) -> None:
        self.chosen = chosen
        for key, part in self.buttons.items():
            part.setChecked(key == chosen)

    def _pick(self, key: str) -> None:
        changed = key != self.chosen
        self.set(key)  # clicking the one that's on leaves it on
        if changed:
            self.picked.emit(key)


class TypeButton(QPushButton):
    """Says which type of the mod is searched, and opens the others."""

    def __init__(self, row: Filter, changed):
        super().__init__()
        self.row, self.changed = row, changed
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setProperty("role", "type")
        self.setToolTip("Any type finds this mod however it got on the item")
        self.clicked.connect(self._open)
        self._show()

    def _show(self) -> None:
        name = MOD_TYPES[self.row.type]
        self.setText(f"{name} \u25be")
        self.setAccessibleName(f"Type of {self.row.label}: {name}")
        self.setProperty("chosen", bool(self.row.type))
        self.style().unpolish(self)
        self.style().polish(self)

    def _open(self) -> None:
        self.menu = QMenu(self)
        for kind, name in MOD_TYPES.items():
            if not kind or kind in self.row.types:
                self.menu.addAction(name, lambda kind=kind: self.choose(kind))
        self.menu.popup(self.mapToGlobal(QPoint(0, self.height())))

    def choose(self, kind: str) -> None:
        if kind != self.row.type:
            self.row.type = kind
            self._show()
            self.changed()


def possible(row: Filter) -> str:
    """The rolls a mod can have, for one the item doesn't have."""
    if row.added in ("", "any"):
        return ""
    return f"T1 {row.added}" if row.section in ("prefix", "suffix") else row.added


class FilterRow:
    """Checkbox, tier, type and limits for one mod."""

    def __init__(self, grid: QGridLayout, line: int, row: Filter, counted: bool, changed, remove):
        self.row = row
        self.check = QCheckBox()
        self.check.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.check.setChecked(row.enabled)
        self.check.setAccessibleName(row.label)
        self.text = label(row.label + (" (counted in base)" if counted else ""))
        self.text.mousePressEvent = lambda _event: self.check.toggle()
        grid.addWidget(self.check, line, 0)
        self.type = None
        if row.types:
            self.type = TypeButton(row, lambda: (self.check.setChecked(True), self._color(), changed()))
            words = QWidget()
            words.setObjectName("plain")
            under = QGridLayout(words)
            under.setContentsMargins(0, 0, 0, px(3))
            under.setHorizontalSpacing(px(8))
            under.setVerticalSpacing(0)
            under.setColumnStretch(1, 1)
            under.addWidget(self.text, 0, 0, 1, 2)
            if row.tier:
                under.addWidget(label(f"T{row.tier}", "small", wrap=False), 1, 0)
            under.addWidget(self.type, 1, 1, Qt.AlignmentFlag.AlignLeft)
            grid.addWidget(words, line, 1)
        else:
            grid.addWidget(self.text, line, 1)
        self.low = self.high = None
        if row.added:
            drop = button("\u00d7", lambda: remove(row), "remove")
            drop.setAccessibleName(f"Remove {row.label}")
            grid.addWidget(drop, line, 2)
        elif row.tier and not row.types:
            grid.addWidget(label(f"T{row.tier}", "muted", wrap=False), line, 2)
        about = [possible(row)] if row.has_range and possible(row) else []
        if about or row.note:
            self.text.setText(f"{self.text.text()} ({', '.join([*about, row.note] if row.note else about)})")
        if row.has_range:
            self.low, self.high = range_boxes(
                row.label, row.minimum, row.maximum, row.value, row.decimal,
                lambda: (self.check.setChecked(True), changed()),
            )  # fmt: skip
            grid.addWidget(self.low, line, 3)
            grid.addWidget(self.high, line, 4)
        self._color()
        self.check.toggled.connect(self._color)
        self.check.toggled.connect(lambda _on: changed())

    def _color(self) -> None:
        if not self.check.isChecked():
            color = "#a5968f"
        elif self.row.section == "base":
            color = "#efe6df"
        elif self.row.type == "fractured":
            color = "#e0cb90"
        else:
            color = "#b9b6ff"  # the game's own mod color, a little lighter
        self.text.setStyleSheet(f"color: {color};")

    def apply(self) -> None:
        self.row.enabled = self.check.isChecked()
        if self.low is not None:
            self.row.minimum = self.low.value
        if self.high is not None:
            self.row.maximum = self.high.value


class ModPicker(QFrame):
    """A list to search through. Typing narrows it, and Enter or a click picks."""

    def __init__(self, rows: list[Filter], picked):
        super().__init__(None, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setObjectName("overlay")
        self.picked = picked
        layout = QVBoxLayout(self)
        layout.setContentsMargins(px(10), px(10), px(10), px(10))
        layout.setSpacing(px(8))
        self.box = QLineEdit()
        self.box.setPlaceholderText("Type to search")
        self.box.setAccessibleName("Search the mods")
        self.box.textChanged.connect(self._narrow)
        self.box.returnPressed.connect(self._pick)
        self.box.installEventFilter(self)
        layout.addWidget(self.box)
        self.type = ""
        self.types: dict[str, QPushButton] = {}
        offered = {kind for row in rows for kind in row.types}
        if offered:
            line = QHBoxLayout()
            line.setSpacing(px(6))
            for kind, name in MOD_TYPES.items():
                if not kind or kind in offered:
                    choice = button(name, lambda kind=kind: self.choose_type(kind), "choice")
                    choice.setCheckable(True)
                    choice.setChecked(not kind)
                    choice.setStyleSheet(f"padding: {px(3)}px {px(9)}px;")
                    self.types[kind] = choice
                    line.addWidget(choice)
            line.addStretch(1)
            layout.addLayout(line)
        self.list = QListWidget()
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for row in rows:
            about = "   ".join(filter(None, (possible(row) if row.has_range else "", row.note)))
            entry = QListWidgetItem(f"{row.label}   {about}".rstrip())
            entry.setData(Qt.ItemDataRole.UserRole, row)
            entry.setSizeHint(QSize(0, px(27)))
            entry.setToolTip("From the Abyss" if row.tag == "desecrated" else entry.text())
            self.list.addItem(entry)
        self.list.setCurrentRow(0)
        self.list.itemClicked.connect(lambda _entry: self._pick())
        layout.addWidget(self.list, 1)

    def open(self, corner: QPoint, area: QRect) -> None:
        """Below that corner, inside the game."""
        width = px(460)
        height = min(px(480), px(110 if self.types else 72) + self.list.count() * px(27))
        self.setFixedSize(width, max(height, px(120)))
        left = max(area.left(), min(corner.x() - width, area.right() - width))
        top = max(area.top(), min(corner.y() + px(4), area.bottom() - self.height()))
        self.move(left, top)
        self.show()
        self.box.setFocus()

    def choose_type(self, kind: str) -> None:
        """Only list the mods that exist as this type."""
        self.type = kind
        for name, choice in self.types.items():
            choice.setChecked(name == kind)
        self._narrow(self.box.text())

    @staticmethod
    def _length(entry: QListWidgetItem) -> int:
        return len(entry.data(Qt.ItemDataRole.UserRole).label)

    def _narrow(self, text: str) -> None:
        words = text.lower().split()
        shortest = None  # the plainest match, so Enter picks that one
        for index in range(self.list.count()):
            entry = self.list.item(index)
            fits = all(word in entry.text().lower() for word in words)
            fits = fits and (not self.type or self.type in entry.data(Qt.ItemDataRole.UserRole).types)
            entry.setHidden(not fits)
            if fits and (shortest is None or words and self._length(entry) < self._length(shortest)):
                shortest = entry
        self.list.setCurrentItem(shortest)

    def _pick(self) -> None:
        entry = self.list.currentItem()
        if entry is not None and not entry.isHidden():
            row = entry.data(Qt.ItemDataRole.UserRole)
            row.type = self.type
            self.close()
            self.picked(row)

    def eventFilter(self, watched, event) -> bool:
        """Up and Down move through the list while typing."""
        if event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            step = 1 if event.key() == Qt.Key.Key_Down else -1
            index = self.list.currentRow() + step
            while 0 <= index < self.list.count():
                if not self.list.item(index).isHidden():
                    self.list.setCurrentRow(index)
                    break
                index += step
            return True
        return super().eventFilter(watched, event)
