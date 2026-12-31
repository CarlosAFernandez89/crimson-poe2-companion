"""Text for the game's own search box, which lights up matching items in the stash.

Every part in quotes has to be on the item, | means "or", and ! means "not on it".
"""

from __future__ import annotations

from itertools import combinations

LIMIT = 250  # letters the search box takes
TOP_TIER = 16
DEADLY = "less rec|maximum player"  # less recovery, and lower maximum resistances


def between(low: int, high: int) -> str:
    """A pattern for the whole numbers from low to high."""
    parts = []
    for ten in range(low // 10, high // 10 + 1):
        first, last = max(low, ten * 10) % 10, min(high, ten * 10 + 9) % 10
        digits = str(first) if first == last else r"\d" if (first, last) == (0, 9) else f"[{first}-{last}]"
        parts.append((str(ten) if ten else "") + digits)
    return f"({'|'.join(parts)})"


def at_least(low: int) -> str:
    """A pattern for whole numbers from low up to 999. Low is at most 99."""
    ten, one = divmod(low, 10)
    if not ten:
        return rf"([{one}-9]|\d\d+)" if one else r"\d+"
    parts = [f"{ten}[{one}-9]" if one < 9 else f"{ten}9"] if one else []
    first = ten + bool(one)
    if first <= 9:
        parts.append(rf"[{first}-9]\d" if first < 9 else r"9\d")
    return rf"({'|'.join(parts)}|\d{{3}})"


def waystones(tier: int, bonus: str, least: int, never: str = DEADLY) -> str:
    """Waystones of this tier and up with at least this much of one of the bonuses above the modifiers."""
    words = [rf'"er {between(tier, TOP_TIER)}\)"']
    if least:
        words.append(rf'"{bonus}: \+{at_least(least)}%"')
    return " ".join([*words, f'"!{never}"'])


def any_two(parts: list[str]) -> str:
    """Items with at least two of these. Leaving out any one of them must still leave one that fits."""
    return " ".join(f'"{"|".join(rest)}"' for rest in combinations(parts, len(parts) - 1))
