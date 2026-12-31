"""Finds the Ritual window in a picture of the game and recognizes its rewards.

The game shares neither the rewards nor their places, so both come from the
picture: the grid from its lines, and each reward by comparing it with the
official item pictures. A reward dimmed by the item filter has the same pattern,
only fainter, so the comparison ignores brightness and background color. How
faint it is then tells whether the filter dimmed it.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

COLUMNS, ROWS = 12, 10
CELL = 632 / 12 / 1080  # one grid cell, as a share of the game's height
DETAIL = 16  # samples across one cell
SURE = 0.45  # how well a picture must fit
CLEAR = 0.05  # and by how much more than the next one
ALIKE = 0.1  # pictures that fit this closely get their colors compared
CLEAR_COLOR = 0.15
LIT = 0.5  # contrast compared with the official picture: 1 is normal, 0.2 is dimmed
LIT_ALONE = 16  # the same for a reward nobody recognizes, in brightness steps
EVERY_LINE = 3  # how much brighter than its surroundings a grid line is
FINE = 1500  # taller pictures are shrunk before looking for lines


@dataclass(frozen=True)
class Grid:
    left: float
    top: float
    cell: float


@dataclass(frozen=True)
class Reward:
    column: int
    row: int
    width: int
    height: int
    names: tuple[str, ...]  # empty when it isn't recognized
    score: float = 0.0
    dimmed: bool = False  # by the item filter


class Picture:
    """An image whose average color over any area is quick to look up."""

    def __init__(self, pixels: np.ndarray):
        """pixels: height x width x 3"""
        self.height, self.width = pixels.shape[:2]
        self.sums = np.zeros((self.height + 1, self.width + 1, 3), np.float64)
        self.sums[1:, 1:] = pixels.cumsum(0, np.float64).cumsum(1)

    def sample(self, left, top, right, bottom, across: int, down: int) -> np.ndarray:
        """Shrink an area to across x down averages."""
        xs = np.clip(np.linspace(left, right, across + 1), 0, self.width)
        ys = np.clip(np.linspace(top, bottom, down + 1), 0, self.height)
        x0, y0 = np.minimum(xs.astype(int), self.width - 1), np.minimum(ys.astype(int), self.height - 1)
        fx, fy = (xs - x0)[None, :, None], (ys - y0)[:, None, None]
        rows = self.sums[y0] * (1 - fy) + self.sums[y0 + 1] * fy
        corners = rows[:, x0] * (1 - fx) + rows[:, x0 + 1] * fx
        totals = corners[1:, 1:] - corners[:-1, 1:] - corners[1:, :-1] + corners[:-1, :-1]
        areas = np.diff(ys)[:, None, None] * np.diff(xs)[None, :, None]
        return (totals / np.maximum(areas, 1e-6)).astype(np.float32)


# ------------------------------------------------------------------- grid


def _line_strength(gray: np.ndarray) -> np.ndarray:
    """How much brighter each pixel is than the ones 3 to its left and right."""
    strength = np.zeros_like(gray)
    strength[:, 3:-3] = gray[:, 3:-3] - np.maximum(gray[:, :-6], gray[:, 6:])
    return np.clip(strength, 0, 12)


def _runs(strength: np.ndarray, length: int) -> np.ndarray:
    """Average over this many pixels downwards from each pixel."""
    sums = np.zeros((strength.shape[0] + 1, strength.shape[1]), np.float32)
    sums[1:] = strength.cumsum(0)
    return (sums[length:] - sums[:-length]) / length


def _look_for_grid(pixels: np.ndarray, cell: float) -> Grid | None:
    """12 by 10 cells, with nothing more above or below."""
    gray = pixels.astype(np.float32).mean(2)
    tall, wide = round(ROWS * cell), round(COLUMNS * cell)
    height, width = gray.shape
    if height < tall + 2 * cell or width < wide + 2 * cell:
        return None
    upright, level = _line_strength(gray), _line_strength(gray.T)
    down, across = _runs(upright, tall), _runs(level, wide).T
    short = _runs(upright, round(cell * 0.8))
    rows, columns = height - tall - 2, width - wide - 2
    score = np.zeros((rows, columns), np.float32)
    beyond = np.zeros_like(score)
    margin = round(cell * 0.9)
    for step in range(COLUMNS + 1):
        x = round(step * cell)
        lines = np.maximum(down[:rows, x : x + columns], down[:rows, x + 1 : x + 1 + columns])
        score += lines / (COLUMNS + 1)
        if 0 < step < COLUMNS:  # a taller grid, like the stash, continues here
            beyond[margin:] += short[: rows - margin, x : x + columns] / (COLUMNS - 1)
            under = short[tall + round(cell * 0.1) :, x : x + columns][:rows]
            beyond[: len(under)] += under / (COLUMNS - 1)
    for step in range(ROWS + 1):
        y = round(step * cell)
        lines = np.maximum(across[y : y + rows, :columns], across[y + 1 : y + 1 + rows, :columns])
        score += lines / (ROWS + 1)
    score -= beyond
    top, left = np.unravel_index(score.argmax(), score.shape)
    if score[top, left] < 6:
        return None
    # Nearly every line has to be there. Rewards can hide a few.
    lines = [down[top, round(left + step * cell) :][:2].max() for step in range(COLUMNS + 1)]
    lines += [across[round(top + step * cell) :, left][:2].max() for step in range(ROWS + 1)]
    if sorted(lines)[4] < EVERY_LINE:
        return None
    return Grid(float(left), float(top), cell)


def find_grid(pixels: np.ndarray, near: tuple[float, float] | None = None) -> Grid | None:
    """Where the rewards are, or None when the Ritual window isn't there.

    near is the corner to expect. Only the area around it is looked at then.
    """
    height, width = pixels.shape[:2]
    if near:
        cell = height * CELL
        left, top = (max(0, round(corner - 2 * cell)) for corner in near)
        part = pixels[top : top + round((ROWS + 4) * cell), left : left + round((COLUMNS + 4) * cell)]
        grid = _find(part, cell)
        return grid and Grid(grid.left + left, grid.top + top, grid.cell)
    return _find(pixels, height * CELL)


def _find(pixels: np.ndarray, cell: float) -> Grid | None:
    height, width = pixels.shape[:2]
    shrink = 1
    if cell > FINE * CELL:  # lines get thicker on big screens, so make them thin again
        shrink = cell / (1080 * CELL)
        pixels = Picture(pixels).sample(
            0, 0, width, height, round(width / shrink), round(height / shrink)
        )
        cell /= shrink
    for stretch in (1, 0.995, 1.005, 0.99, 1.01, 0.98, 1.02):
        grid = _look_for_grid(pixels, cell * stretch)
        if grid:
            return Grid(grid.left * shrink, grid.top * shrink, grid.cell * shrink)
    return None


# ---------------------------------------------------------------- rewards


def _mask(width: int, height: int) -> np.ndarray:
    """Leaves out the stack size, the corner ornaments and the grid lines."""
    mask = np.ones((height * DETAIL, width * DETAIL), bool)
    mask[:6, :6] = mask[-5:, -5:] = False
    mask[[0, -1]] = False
    mask[:, [0, -1]] = False
    return mask


def describe(samples: np.ndarray, width: int, height: int) -> tuple[np.ndarray, float]:
    """The pattern of a picture without its background color, and its strength."""
    values = samples[_mask(width, height)]
    values = (values - values.mean(0)).ravel()
    strength = float(np.linalg.norm(values))
    return (values / (strength + 1e-6)).astype(np.float32), strength


def _color(patterns: np.ndarray) -> np.ndarray:
    """Only the color of a pattern, for pictures that share a shape."""
    color = patterns.reshape(len(patterns), -1, 3)
    color = (color - color.mean(2, keepdims=True)).reshape(len(patterns), -1)
    return color / (np.linalg.norm(color, axis=1, keepdims=True) + 1e-6)


@dataclass
class Art:
    """Known pictures of one size."""

    patterns: np.ndarray  # one row each
    strengths: np.ndarray
    names: list[tuple[str, ...]]


def _occupied(samples: np.ndarray) -> np.ndarray:
    """Which cells hold something. Empty ones all look the same, and are the darkest."""
    cells = samples.reshape(ROWS, DETAIL, COLUMNS, DETAIL, 3).swapaxes(1, 2)
    flat = cells.reshape(ROWS * COLUMNS, -1)
    empty = np.median(flat[np.argsort(flat.mean(1))[:30]], 0)
    return (np.abs(flat - empty).mean(1) > 4).reshape(ROWS, COLUMNS)


def recognize(pixels: np.ndarray, grid: Grid, art: dict[tuple[int, int], Art]) -> list[Reward]:
    picture = Picture(pixels)
    nudges = [(x * grid.cell / 30, y * grid.cell / 30) for x in (-1, 0, 1) for y in (-1, 0, 1)]
    samples = [
        picture.sample(
            grid.left + x, grid.top + y,
            grid.left + x + COLUMNS * grid.cell, grid.top + y + ROWS * grid.cell,
            COLUMNS * DETAIL, ROWS * DETAIL,
        )
        for x, y in nudges
    ]  # fmt: skip
    occupied = _occupied(samples[len(samples) // 2])

    found = []
    for (width, height), known in art.items():
        if width > COLUMNS or height > ROWS:
            continue
        places = [
            (column, row)
            for row in range(ROWS - height + 1)
            for column in range(COLUMNS - width + 1)
            if occupied[row : row + height, column : column + width].all()
        ]
        for column, row in places:
            top, left = row * DETAIL, column * DETAIL
            looks = [
                describe(sample[top : top + height * DETAIL, left : left + width * DETAIL], width, height)
                for sample in samples
            ]
            fits = known.patterns @ np.stack([pattern for pattern, _ in looks], 1)
            each = fits.max(1)
            best, sure = _choose(known, looks, fits, each)
            names, score = known.names[best], float(each[best])
            strength = looks[int(fits[best].argmax())][1]
            contrast = score * strength / max(float(known.strengths[best]), 1e-6)
            found.append(
                Reward(column, row, width, height, names if sure else (), score, contrast < LIT)
            )

    # The best fit first. A big picture that fits says more than a small one.
    found.sort(key=lambda reward: -reward.score * (reward.width * reward.height) ** 0.25)
    left_over, rewards = occupied.copy(), []
    for reward in found:
        place = (
            slice(reward.row, reward.row + reward.height),
            slice(reward.column, reward.column + reward.width),
        )
        if reward.score >= SURE and left_over[place].all():
            left_over[place] = False
            rewards.append(reward)
    rewards += _strangers(left_over, samples[len(samples) // 2])
    return sorted(rewards, key=lambda reward: (reward.row, reward.column))


def _choose(known: Art, looks: list, fits: np.ndarray, each: np.ndarray) -> tuple[int, bool]:
    """The picture that fits best, and whether it's clearly that one."""

    def lead(scores: np.ndarray, among: np.ndarray) -> tuple[int, float]:
        best = int(among[scores.argmax()])
        others = [score for i, score in zip(among, scores) if known.names[i] != known.names[best]]
        return best, float(scores.max() - max(others, default=0.0))

    close = np.argsort(-each)[:8]
    best, ahead = lead(each[close], close)
    if ahead >= CLEAR or each[best] < SURE:
        return best, ahead >= CLEAR
    close = close[each[close] > each[best] - ALIKE]
    look = looks[int(fits[best].argmax())][0]
    best, ahead = lead(_color(known.patterns[close]) @ _color(look[None])[0], close)
    return best, ahead >= CLEAR_COLOR


def _strangers(cells: np.ndarray, samples: np.ndarray) -> list[Reward]:
    """Rewards that look like nothing known. Cells that touch count as one."""
    cells, rewards = cells.copy(), []
    for start in zip(*np.nonzero(cells)):
        if not cells[start]:
            continue
        group, todo = [], [start]
        cells[start] = False
        while todo:
            row, column = todo.pop()
            group.append((row, column))
            for near in ((row + 1, column), (row - 1, column), (row, column + 1), (row, column - 1)):
                if 0 <= near[0] < ROWS and 0 <= near[1] < COLUMNS and cells[near]:
                    cells[near] = False
                    todo.append(near)
        top, left = np.min(group, 0)
        bottom, right = np.max(group, 0) + 1
        area = samples[top * DETAIL : bottom * DETAIL, left * DETAIL : right * DETAIL]
        rewards.append(
            Reward(int(left), int(top), int(right - left), int(bottom - top), (),
                   dimmed=bool(area.std((0, 1)).mean() < LIT_ALONE))
        )  # fmt: skip
    return rewards
