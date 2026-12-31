"""Small pieces every window uses."""

from __future__ import annotations

import html
import re

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QIntValidator, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


_scale = 0.8


def set_scale(percent: int) -> None:
    """Sizes in the code are for 100%. Set this before making any window."""
    global _scale
    _scale = percent / 100


def px(size: int) -> int:
    return round(size * _scale) if size > 1 else size


def css(style: str) -> str:
    return re.sub(r"(\d+)px", lambda match: f"{px(int(match[1]))}px", style)


def label(text: str, role: str = "", wrap: bool = True) -> QLabel:
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(wrap)
    if role:
        widget.setProperty("role", role)
    return widget


def rich(text: str, role: str = "", struck: bool = False) -> QLabel:
    """Text with [b] around the parts that stand out."""
    if "[b]" not in text:
        widget = label(text, role)
        font = widget.font()
        font.setStrikeOut(struck)
        widget.setFont(font)
        return widget
    widget = label("", role)
    words = html.escape(text).replace("[b]", "<b>").replace("[/b]", "</b>")
    widget.setTextFormat(Qt.TextFormat.RichText)
    widget.setText(f"<s>{words}</s>" if struck else words)
    return widget


def button(text: str, action, role: str = "") -> QPushButton:
    widget = QPushButton(text)
    widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    if role:
        widget.setProperty("role", role)
    widget.clicked.connect(lambda: action())
    return widget


def clear(layout) -> None:
    while layout.count():
        entry = layout.takeAt(0)
        if entry.widget():
            entry.widget().hide()
            entry.widget().deleteLater()
        elif entry.layout():
            clear(entry.layout())


def reveal(layout) -> None:
    """Qt shows new widgets a moment later. Do it now, so the layout knows its height."""
    for index in range(layout.count()):
        entry = layout.itemAt(index)
        if entry.widget():
            entry.widget().show()
        elif entry.layout():
            reveal(entry.layout())


class Switch(QAbstractButton):
    """On or off."""

    def __init__(self, name: str, on: bool, changed):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(on)
        self.setAccessibleName(name)
        self.setFixedSize(px(44), px(24))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggled.connect(changed)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        body = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        on = self.isChecked()
        edge = "#e9c65c" if self.hasFocus() else "#c41e3a" if on else "#5b4147"
        painter.setPen(QPen(QColor(edge), 1))
        painter.setBrush(QColor("#b3152e" if on else "#1f1618"))
        painter.drawRoundedRect(body, body.height() / 2, body.height() / 2)
        size = body.height() - px(6)
        left = body.right() - size - px(3) if on else body.left() + px(3)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#fff5f2" if on else "#a5968f"))
        painter.drawEllipse(QRectF(left, body.center().y() - size / 2, size, size))
        painter.end()


class Stepper(QWidget):
    """A whole number with buttons to change it. The mouse wheel works too."""

    changed = Signal(int)

    def __init__(self, name: str, low: int, high: int, value: int, unit: str = ""):
        super().__init__()
        self.setObjectName("plain")
        self.low, self.high, self.value = low, high, value
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.box = QLineEdit(str(value))
        self.box.setValidator(QIntValidator(0, 9999, self))
        self.box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.box.setFixedWidth(px(52 if high < 1000 else 66))
        self.box.setAccessibleName(name)
        self.box.editingFinished.connect(self._typed)
        for text, change in (("\u2212", -1), ("+", 1)):
            part = button(text, lambda change=change: self.set(self.value + change), "small")
            part.setAccessibleName(f"{'Raise' if change > 0 else 'Lower'} {name}")
            part.setFixedWidth(px(28))
            part.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
            part.setAutoRepeat(True)
            row.addWidget(part)
            if change < 0:
                row.addWidget(self.box)
        if unit:
            row.addSpacing(px(6))
            row.addWidget(label(unit, "muted", wrap=False))

    def _typed(self) -> None:
        text = self.box.text()
        self.set(int(text) if text.isdigit() else self.value)

    def set(self, value: int) -> None:
        value = min(self.high, max(self.low, value))
        self.box.setText(str(value))
        if value != self.value:
            self.value = value
            self.changed.emit(value)

    def wheelEvent(self, event) -> None:
        if event.angleDelta().y():
            self.set(self.value + (1 if event.angleDelta().y() > 0 else -1))
        event.accept()


class KeyButton(QPushButton):
    """Shows a hotkey. Click it, then press the new keys."""

    pressed_keys = Signal(str)
    WAITING = "Press the keys now"

    def __init__(self, name: str, keys: str):
        super().__init__(keys)
        self.keys = keys
        self.setAccessibleName(name)
        self.setProperty("role", "key")
        self.clicked.connect(lambda: self._wait(True))

    def _wait(self, waiting: bool) -> None:
        self.setText(self.WAITING if waiting else self.keys)

    @property
    def waiting(self) -> bool:
        return self.text() == self.WAITING

    def show_keys(self, keys: str) -> None:
        self.keys = keys
        self._wait(False)

    def focusOutEvent(self, event) -> None:
        self._wait(False)
        super().focusOutEvent(event)

    def event(self, event) -> bool:
        if self.waiting and event.type() == event.Type.ShortcutOverride:
            event.accept()  # so Alt with a letter comes here too
            return True
        return super().event(event)

    def keyPressEvent(self, event) -> None:
        if not self.waiting:
            super().keyPressEvent(event)
            return
        key, held = event.key(), event.modifiers()
        if key in (Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Shift, Qt.Key.Key_Meta, Qt.Key.Key_AltGr):
            return
        if key == Qt.Key.Key_Escape:
            self._wait(False)
            return
        if Qt.Key.Key_F1 <= key <= Qt.Key.Key_F12:
            name = f"F{key - Qt.Key.Key_F1 + 1}"
        elif Qt.Key.Key_0 <= key <= Qt.Key.Key_9 or Qt.Key.Key_A <= key <= Qt.Key.Key_Z:
            name = chr(key)
        else:
            name = "That key"  # refused with a reason by whoever listens
        parts = [word for word, flag in (("Ctrl", Qt.KeyboardModifier.ControlModifier),
                                         ("Alt", Qt.KeyboardModifier.AltModifier)) if held & flag]  # fmt: skip
        self.pressed_keys.emit("+".join([*parts, name]))


def tick(text: str, on: bool, changed, detail: str = "", crossed: bool = False, role: str = "") -> QWidget:
    """A checkbox whose text can be long. Clicking the text works too."""
    row = QWidget()
    row.setObjectName("plain")
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, px(5), 0, px(5))
    layout.setSpacing(px(10))
    box = QCheckBox()
    box.setChecked(on)
    box.setAccessibleName(text.replace("[b]", "").replace("[/b]", ""))
    words = rich(text, "muted" if crossed and on else role, crossed and on)
    layout.addWidget(box, 0, Qt.AlignmentFlag.AlignTop)
    if detail:
        both = QWidget()
        both.setObjectName("plain")
        lines = QVBoxLayout(both)
        lines.setContentsMargins(0, 0, 0, 0)
        lines.setSpacing(0)
        lines.addWidget(words)
        lines.addWidget(label(detail, "small" if on or not crossed else role or "reward"))
        layout.addWidget(both, 1)
    else:
        layout.addWidget(words, 1)
    if changed is None:
        box.setEnabled(False)
    else:
        box.toggled.connect(changed)
        row.mousePressEvent = lambda _event: box.toggle()
    row.box = box
    return row


def rule() -> QWidget:
    """A thin line across."""
    line = QWidget()
    line.setObjectName("line")
    line.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
    line.setFixedHeight(1)
    return line
