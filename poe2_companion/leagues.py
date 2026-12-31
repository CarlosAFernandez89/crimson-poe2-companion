"""Which leagues there are, from the exchange feed that the prices come from.

GGG's own list of leagues needs a secret key, which an app that everyone can download
can't keep. The feed is public and names every league that people trade in.
"""

from __future__ import annotations

import re

PERMANENT = ("Standard", "Hardcore")
GONE_AFTER = 24 * 3600  # seconds without any trade
_PRIVATE = re.compile(r"\(PL\d+\)\s*$")

Seen = dict[str, tuple[int, int]]  # the last hour it was in the feed, and its markets then


def is_private(name: str) -> bool:
    return bool(_PRIVATE.search(name))


def is_permanent(name: str) -> bool:
    """These never end. Early Access holds the characters from before 1.0."""
    return name in PERMANENT or "Early Access" in name


def is_hardcore(name: str) -> bool:
    return name.startswith(("HC ", "Hardcore"))


def public(markets: list[dict]) -> dict[str, int]:
    """How many markets each league has in one hour of the feed."""
    found: dict[str, int] = {}
    for market in markets:
        name = market.get("league")
        if name and not is_private(name):
            found[name] = found.get(name, 0) + 1
    return found


def running(seen: Seen) -> list[str]:
    """The leagues to choose from, the busiest challenge league first."""
    newest = max((hour for hour, _markets in seen.values()), default=0)
    names = [name for name, (hour, _markets) in seen.items() if hour > newest - GONE_AFTER and name not in PERMANENT]
    names.sort(key=lambda name: (is_hardcore(name), -seen[name][1], name))
    older = [name for name in names if is_permanent(name)]
    return [*(name for name in names if name not in older), *PERMANENT, *older]


def next_league(league: str, seen: Seen) -> str:
    """The one to go on with when this league has ended, or nothing."""
    if is_permanent(league) or is_private(league):
        return ""
    names = running(seen)
    if league in names:
        return ""
    return next((name for name in names if not is_permanent(name) and is_hardcore(name) == is_hardcore(league)), "")
