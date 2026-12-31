"""The overlay's view for currency, omens, lineage gems and similar items."""

from __future__ import annotations

import time

from PySide6.QtCore import QLocale, QPointF, QRectF, Qt, QTime, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .exchange import HOUR, KEEP_HOURS
from .quote import Point, Quote, number
from .widgets import button, css, label, px

INK, MUTED, LINE, GOLD = "#fff5f2", "#a5968f", "#33262a", "#d2bd82"


def clock(moment: float) -> str:
    """A time of day the way the player's PC shows it."""
    local = time.localtime(moment)
    return QLocale.system().toString(
        QTime(local.tm_hour, local.tm_min), QLocale.FormatType.ShortFormat
    )


class PriceChart(QWidget):
    """The average price each hour, with that hour's lowest to highest shaded."""

    hovered = Signal(object)  # the Point under the mouse, or None

    def __init__(self):
        super().__init__()
        self.setFixedHeight(px(172))
        self.setMouseTracking(True)
        self.points: list[Point] = []
        self.span, self.newest, self.sparse = KEEP_HOURS, 0, False
        self.marked: Point | None = None

    def show_points(self, quote: Quote, span: int) -> None:
        self.span, self.newest, self.sparse = span, quote.newest, quote.sparse
        self.points = [point for point in quote.points if point.hour > quote.newest - span * HOUR]
        self.marked = None
        self.setAccessibleName(f"Price over the past {span} hours, now {quote.price} {quote.unit}")
        self.update()

    # The plot sits inside the widget, leaving room for the labels.
    def _plot(self) -> QRectF:
        return QRectF(4, px(8), self.width() - px(64), px(136))

    def _x(self, hour: int) -> float:
        plot = self._plot()
        oldest = self.newest - (self.span - 1) * HOUR
        return plot.left() + (hour - oldest) / ((self.span - 1) * HOUR) * plot.width()

    def _scale(self) -> tuple[float, float]:
        """Always at least 30% of the price tall, so a steady price looks steady."""
        prices = [point.price for point in self.points]
        if not self.sparse:
            prices += [value for point in self.points for value in (point.low, point.high)]
        low, high = min(prices), max(prices)
        pad = max((high - low) * 0.08, (self.points[-1].price * 0.3 - (high - low)) / 2)
        return max(0.0, low - pad), high + pad

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = self.font()
        font.setPixelSize(px(14))
        painter.setFont(font)
        plot = self._plot()
        muted, line = QColor(MUTED), QPen(QColor(LINE), 1)

        def text(x: float, y: float, words: str, align) -> None:
            painter.setPen(muted)
            painter.drawText(QRectF(x - 80, y - 10, 160, 20), align | Qt.AlignmentFlag.AlignVCenter, words)

        bottom = plot.bottom() + px(18)
        text(plot.left() + 80, bottom, f"{self.span // 24} days ago" if self.span > 24 else "24 hours ago",
             Qt.AlignmentFlag.AlignLeft)  # fmt: skip
        text(plot.right() - 80, bottom, "now", Qt.AlignmentFlag.AlignRight)
        if self.span > 24:
            for days in range(1, self.span // 24):
                x = self._x(self.newest - days * 24 * HOUR)
                painter.setPen(line)
                painter.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
                text(x, bottom, "yesterday" if days == 1 else f"{days} days ago", Qt.AlignmentFlag.AlignHCenter)
        if not self.points:
            text(plot.center().x(), plot.center().y(), "No trades in this time", Qt.AlignmentFlag.AlignHCenter)
            return

        low, high = self._scale()

        def y(price: float) -> float:
            return plot.bottom() - (price - low) / (high - low) * plot.height()

        for share in (0.08, 0.5, 0.92):
            price = low + (high - low) * share
            painter.setPen(line)
            painter.drawLine(QPointF(plot.left(), y(price)), QPointF(plot.right(), y(price)))
            text(plot.right() + 80 + px(10), y(price), number(price), Qt.AlignmentFlag.AlignLeft)

        gold = QColor(GOLD)
        path = QPolygonF([QPointF(self._x(point.hour), y(point.price)) for point in self.points])
        if not self.sparse:
            band = QPolygonF([QPointF(self._x(point.hour), y(point.high)) for point in self.points])
            for point in reversed(self.points):
                band.append(QPointF(self._x(point.hour), y(point.low)))
            shade = QColor(gold)
            shade.setAlphaF(0.24)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(shade)
            painter.drawPolygon(band)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(gold, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawPolyline(path)

        ring = QPen(QColor("#120d0e"), 2)
        if self.sparse:
            painter.setPen(ring)
            painter.setBrush(gold)
            for spot in path:
                painter.drawEllipse(spot, 4, 4)
        mark = self.marked or self.points[-1]
        spot = QPointF(self._x(mark.hour), y(mark.price))
        if self.marked:
            painter.setPen(QPen(QColor("#8a7770"), 1))
            painter.drawLine(QPointF(spot.x(), plot.top()), QPointF(spot.x(), plot.bottom()))
        painter.setPen(ring)
        painter.setBrush(QColor(INK))
        painter.drawEllipse(spot, 5, 5)

    def mouseMoveEvent(self, event) -> None:
        if self.points:
            x = event.position().x()
            self._mark(min(self.points, key=lambda point: abs(self._x(point.hour) - x)))

    def leaveEvent(self, _event) -> None:
        self._mark(None)

    def _mark(self, point: Point | None) -> None:
        if point is not self.marked:
            self.marked = point
            self.hovered.emit(point)
            self.update()


class CurrencyView(QWidget):
    """Price, graph and a few numbers for something the exchange sells."""

    def __init__(self):
        super().__init__()
        self.quote: Quote | None = None
        self.span = KEEP_HOURS
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.message = QWidget()  # shown while there's no price
        words = QVBoxLayout(self.message)
        words.setContentsMargins(px(20), px(22), px(20), px(24))
        words.setSpacing(px(6))
        self.message_title = label("", "heading")
        self.message_text = label("")
        words.addWidget(self.message_title)
        words.addWidget(self.message_text)
        outer.addWidget(self.message)

        self.prices = QWidget()
        outer.addWidget(self.prices)
        layout = QVBoxLayout(self.prices)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        top = QHBoxLayout()
        top.setContentsMargins(px(20), px(14), px(20), px(14))
        left = QVBoxLayout()
        left.setSpacing(px(2))
        price = QHBoxLayout()
        price.setSpacing(px(10))
        self.price = label("", wrap=False)
        self.price.setStyleSheet(css(f"font-size: 54px; font-weight: 700; color: {INK};"))
        self.unit = label("", wrap=False)
        self.unit.setStyleSheet(css(f"font-size: 22px; color: {GOLD}; padding-bottom: 9px;"))
        price.addWidget(self.price)
        price.addWidget(self.unit, 1, Qt.AlignmentFlag.AlignBottom)
        left.addLayout(price)
        self.note = label("")
        self.note.setStyleSheet("color: #cfc2bb;")
        left.addWidget(self.note)
        top.addLayout(left, 1)
        right = QVBoxLayout()
        right.setSpacing(px(2))
        right.addStretch(1)
        self.stack = label("", "muted", wrap=False)
        self.total = label("", wrap=False)
        self.total.setStyleSheet(css("font-size: 24px; font-weight: 700;"))
        for widget in (self.stack, self.total):
            right.addWidget(widget, 0, Qt.AlignmentFlag.AlignRight)
        top.addLayout(right)
        layout.addLayout(top)

        self.warning = QFrame()
        self.warning.setObjectName("caution")
        inside = QHBoxLayout(self.warning)
        inside.setContentsMargins(px(14), px(10), px(14), px(11))
        inside.setSpacing(px(12))
        inside.addWidget(_CautionSign(), 0, Qt.AlignmentFlag.AlignTop)
        words = QVBoxLayout()
        words.setSpacing(1)
        self.warning_title = label("")
        self.warning_title.setStyleSheet("font-weight: 700; color: #f6d28c;")
        self.warning_text = label("")
        self.warning_text.setStyleSheet("color: #e6d9c6;")
        words.addWidget(self.warning_title)
        words.addWidget(self.warning_text)
        inside.addLayout(words, 1)
        self.warning_box = QWidget()
        around = QVBoxLayout(self.warning_box)
        around.setContentsMargins(px(20), 0, px(20), px(16))
        around.addWidget(self.warning)
        layout.addWidget(self.warning_box)

        layout.addWidget(_rule())
        graph = QVBoxLayout()
        graph.setContentsMargins(px(20), px(11), px(20), px(8))
        graph.setSpacing(px(8))
        row = QHBoxLayout()
        row.setSpacing(px(16))
        self.readout = label("", wrap=False)
        self.readout.setStyleSheet("color: #cfc2bb;")
        self.readout.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(self.readout, 1)
        self.spans = QButtonGroup(self)
        self.span_buttons = {}
        for hours, name in ((24, "24 hours"), (KEEP_HOURS, "3 days")):
            choice = button(name, lambda hours=hours: self.show_span(hours), "tab")
            choice.setCheckable(True)
            self.span_buttons[hours] = choice
            self.spans.addButton(choice)
            row.addWidget(choice)
        graph.addLayout(row)
        self.chart = PriceChart()
        self.chart.hovered.connect(self._read)
        graph.addWidget(self.chart)
        layout.addLayout(graph)

        layout.addWidget(_rule())
        self.facts = QGridLayout()
        self.facts.setContentsMargins(px(20), px(11), px(20), px(13))
        self.facts.setHorizontalSpacing(px(14))
        self.facts.setVerticalSpacing(px(2))
        self.fact_labels = []
        for column in range(4):
            name, value = label("", "small", wrap=False), label("", wrap=False)
            value.setStyleSheet(css("font-size: 19px; font-weight: 700;"))
            self.facts.addWidget(name, 0, column)
            self.facts.addWidget(value, 1, column)
            self.facts.setColumnStretch(column, 1)
            self.fact_labels.append((name, value))
        layout.addLayout(self.facts)

        layout.addWidget(_rule())
        foot = QHBoxLayout()
        foot.setContentsMargins(px(20), px(10), px(20), px(12))
        self.source = label("", "small")
        foot.addWidget(self.source, 1)
        layout.addLayout(foot)

    @property
    def showing(self) -> QWidget:
        return self.prices if self.quote else self.message

    def show_message(self, title: str, text: str) -> None:
        self.quote = None
        self.prices.hide()
        self.message.show()
        self.message_title.setText(title)
        self.message_text.setText(text)

    def show_quote(self, quote: Quote, stack: int) -> None:
        self.quote = quote
        self.message.hide()
        self.prices.show()
        self.price.setText(quote.price)
        self.unit.setText(quote.unit)
        self.note.setText(quote.note)
        self.stack.setText(f"Your {stack:,}" if quote.total else "")
        self.total.setText(quote.total)
        self.warning_box.setVisible(quote.warning is not None)
        if quote.warning:
            self.warning_title.setText(quote.warning[0])
            self.warning_text.setText(quote.warning[1])
        for (name, value), (name_text, value_text) in zip(self.fact_labels, quote.facts):
            name.setText(name_text)
            value.setText(value_text)
        source = f"In-game exchange, {clock(quote.newest)} to {clock(quote.newest + HOUR)}. "
        if quote.loaded < KEEP_HOURS:
            source += f"Loading history, {quote.loaded} of {KEEP_HOURS} hours."
        else:
            source += f"Next update after {clock(quote.newest + 2 * HOUR)}."
        self.source.setText(source)
        self.show_span(self.span)

    def show_span(self, hours: int) -> None:
        self.span = hours
        self.span_buttons[hours].setChecked(True)
        if self.quote:
            self.chart.show_points(self.quote, hours)
            self._read(None)

    def _read(self, point: Point | None) -> None:
        if not self.quote.points:
            return
        point = point or self.quote.points[-1]
        ago = (self.quote.newest - point.hour) // HOUR
        prices = number(point.price)
        if self.quote.sparse:
            when = f"{ago + 1} hours ago" if ago else "Last full hour"
            self.readout.setText(f"{when}: {prices}, {point.sold} sold")
            return
        when = f"{ago} hour{'s' if ago > 1 else ''} earlier" if ago else "Last full hour"
        low, high = number(point.low), number(point.high)
        self.readout.setText(f"{when}: {prices}" + (f", from {low} to {high}" if low != high else ""))


def _rule() -> QFrame:
    line = QFrame()
    line.setObjectName("line")
    line.setFixedHeight(1)
    return line


class _CautionSign(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(px(20), px(20))
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(self.width() / 20, self.height() / 20)
        painter.setPen(QPen(QColor("#f0be5e"), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                            Qt.PenJoinStyle.RoundJoin))  # fmt: skip
        painter.drawPolygon(QPolygonF([QPointF(10, 2.5), QPointF(18.5, 17), QPointF(1.5, 17)]))
        painter.drawLine(QPointF(10, 8), QPointF(10, 12))
        painter.drawPoint(QPointF(10, 14.6))
