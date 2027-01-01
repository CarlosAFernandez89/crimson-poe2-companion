"""What the pages of several guides have in common."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout

from .widgets import label, px, rich, rule


class Tables:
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

    def _steps(self, layout: QVBoxLayout, steps: tuple[tuple[str, str], ...]) -> None:
        for count, (title, detail) in enumerate(steps, 1):
            layout.addWidget(rule())
            row = QHBoxLayout()
            row.setSpacing(px(10))
            row.addWidget(label(str(count), "gold", wrap=False), 0, Qt.AlignmentFlag.AlignTop)
            row.addWidget(rich(f"[b]{title}[/b] {detail}"), 1)
            layout.addLayout(row)
