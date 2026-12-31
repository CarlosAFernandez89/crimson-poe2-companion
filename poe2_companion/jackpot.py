"""The moving border around a reward that's worth a fortune."""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QConicalGradient,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)

ALWAYS = ("Headhunter", "Mageblood")  # whatever they cost, and without a price too
EACH = 33  # ms between frames
AROUND = 30  # room it needs outside the reward, for a game that is 1080 high
LAP = 2.6  # seconds for the lights to go around once
BREATH = 1.3  # seconds for the glow to swell and fade
GOLD, HOT, RED = "#ffcf4d", "#fff6d8", "#ff2f4f"


def is_jackpot(names: tuple[str, ...], divines: float | None, least: int) -> bool:
    """least is in divines, and 0 turns it off."""
    if least <= 0:
        return False
    return bool(names) and all(name in ALWAYS for name in names) or divines is not None and divines >= least


def _faded(color: str, share: float) -> QColor:
    made = QColor(color)
    made.setAlphaF(max(0.0, min(1.0, share)))
    return made


def _star(painter: QPainter, at: QPointF, reach: float, share: float) -> None:
    path = QPainterPath()
    for corner in range(8):
        angle, far = corner * math.pi / 4, reach if corner % 2 == 0 else reach * 0.16
        point = at + QPointF(math.sin(angle) * far, -math.cos(angle) * far)
        path.lineTo(point) if corner else path.moveTo(point)
    path.closeSubpath()
    painter.fillPath(path, _faded(HOT, share))


def _light(painter: QPainter, at: QPointF, reach: float, share: float) -> None:
    glow = QRadialGradient(at, reach)
    glow.setColorAt(0, _faded(HOT, share))
    glow.setColorAt(0.35, _faded(GOLD, share * 0.65))
    glow.setColorAt(1, _faded(RED, 0))
    painter.setBrush(glow)
    painter.drawEllipse(at, reach, reach)


def draw_jackpot(painter: QPainter, box: QRectF, size: float, now: float | None = None) -> None:
    """One frame of it. The size is 1 for a game that is 1080 high."""
    now = time.monotonic() if now is None else now
    swell = 0.5 - 0.5 * math.cos(now / BREATH * math.tau)
    edge = box.adjusted(2 * size, 2 * size, -2 * size, -2 * size)
    path = QPainterPath()
    path.addRoundedRect(edge, 3 * size, 3 * size)
    painter.save()

    # A glow that breathes, mostly outside so the item stays easy to see.
    painter.setBrush(Qt.BrushStyle.NoBrush)
    outside = QPainterPath()
    outside.addRect(box.adjusted(-AROUND * size, -AROUND * size, AROUND * size, AROUND * size))
    painter.setClipPath(outside.subtracted(path))
    layers = 16
    for layer in range(layers, 0, -1):
        share = 1 - (layer - 1) / layers
        color = GOLD if layer <= 7 else RED
        pen = QPen(_faded(color, (0.055 + 0.115 * swell) * share + 0.015), (4 + 3.05 * layer * (0.62 + 0.38 * swell)) * size)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawPath(path)

    # A band of light that sweeps over the item.
    painter.setClipPath(path)
    sweep = now / LAP % 1 * 2.2 - 0.6
    middle = edge.left() + edge.width() * sweep
    slant = edge.height() * 0.35
    band = QLinearGradient(middle - 16 * size, edge.top(), middle + 16 * size, edge.top() + slant)
    band.setColorAt(0, _faded(HOT, 0))
    band.setColorAt(0.5, _faded(HOT, 0.34))
    band.setColorAt(1, _faded(HOT, 0))
    painter.fillRect(edge, band)
    painter.setClipping(False)

    # The border itself, with its colors running around.
    colors = QConicalGradient(edge.center(), -now / LAP * 360 % 360)
    for place, color in ((0, HOT), (0.10, GOLD), (0.25, RED), (0.40, GOLD), (0.5, HOT), (0.60, GOLD), (0.75, RED),
                         (0.90, GOLD), (1, HOT)):  # fmt: skip
        colors.setColorAt(place, QColor(color))
    painter.setPen(QPen(QColor(20, 6, 8), 6.5 * size))
    painter.drawPath(path)
    painter.setPen(QPen(colors, 4 * size))
    painter.drawPath(path)

    # Two lights with tails chase each other around it.
    painter.setPen(Qt.PenStyle.NoPen)
    for start in (0, 0.5):
        for back in range(14, -1, -1):
            share = 1 - back / 15
            at = path.pointAtPercent((now / LAP + start - back * 0.009) % 1)
            _light(painter, at, (4 + 9 * share) * size, 0.75 * share * share)

    # Sparks.
    for spark in range(9):
        life = (now / 1.1 + spark * 0.377) % 1
        turn = math.floor(now / 1.1 + spark * 0.377)
        at = path.pointAtPercent((spark * 0.618 + turn * 0.237) % 1)
        away = at - edge.center()
        far = math.hypot(away.x(), away.y()) or 1
        at += away / far * (3 + 15 * life) * size
        _star(painter, at, (3 + 6 * math.sin(life * math.pi)) * size, math.sin(life * math.pi))

    font = QFont("Alegreya Sans SC", weight=QFont.Weight.Bold)
    font.setPixelSize(max(9, round(14 * size)))
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.2 * size)
    wide = QFontMetricsF(font).horizontalAdvance("Jackpot") + 12 * size
    plate = QRectF(edge.center().x() - wide / 2, edge.top() - 10 * size, wide, 17 * size)
    painter.setPen(QPen(colors, 1.5 * size))
    painter.setBrush(QColor(74, 8, 20))
    painter.drawRoundedRect(plate, 3 * size, 3 * size)
    painter.setFont(font)
    painter.setPen(QColor(HOT))
    painter.drawText(plate, Qt.AlignmentFlag.AlignCenter, "Jackpot")
    painter.restore()
