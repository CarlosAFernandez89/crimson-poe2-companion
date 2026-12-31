"""Prices of unique items, from poe.ninja.

Uniques aren't sold on the Currency Exchange, so its feed doesn't have them.
The addresses are the documented ones at https://poe.ninja/docs/api. The data
changes about once an hour, so that's how often the app asks. It keeps a copy
for the next start.
"""

from __future__ import annotations

import json
import logging
import threading
import time
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import web

log = logging.getLogger(__name__)
URL = "https://poe.ninja/poe2/api/economy/stash/current/item/overview"
TYPES = (
    "UniqueAccessories", "UniqueArmours", "UniqueWeapons", "UniqueFlasks",
    "UniqueCharms", "UniqueJewels", "UniqueSanctumRelics", "UniqueTablets",
)  # fmt: skip
HOUR = 3600
RETRY = 300
GAP = 0.5
FEW = 10  # listings
# The same unique on an upgraded base looks the same but can cost far more.
UPGRADED = ("Runemastered ", "Runeforged ")


def _number(value) -> float | None:
    return float(value) if type(value) in (int, float) else None


def read_lines(payload: dict) -> list[tuple[str, str, float, int]]:
    """Name, base, price in divines, and how many are listed. Corrupted ones are left out."""
    core = payload.get("core") or {}
    per_divine = 1.0
    if core.get("primary") != "divine":
        per_divine = _number((core.get("rates") or {}).get("divine")) or 0
        if not per_divine:
            raise ValueError("no divine rate in the answer")
    found = []
    for line in payload.get("lines") or []:
        price, name = _number(line.get("primaryValue")), line.get("name")
        if price and name and not line.get("corrupted"):
            listings = int(_number(line.get("listingCount")) or 0)
            found.append((name, str(line.get("baseType") or ""), price * per_divine, listings))
    return found


def by_picture(lines: list[tuple[str, str, float, int]]) -> dict[str, tuple[float, int]]:
    """One price for each name, for when only the picture is known.

    A unique can come in several versions that look the same. The cheapest one
    is the safe guess.
    """
    found: dict[str, tuple[float, int]] = {}
    for name, base, price, listings in lines:
        if base.startswith(UPGRADED):
            continue
        known = found.get(name)
        # A version with enough listings beats one without, then the cheaper one.
        if known is None or (listings < FEW, price) < (known[1] < FEW, known[0]):
            found[name] = price, listings
    return found


@dataclass
class Quote:
    low: float  # divines
    high: float  # more than low if versions of it have their own price
    listings: int
    at: float  # when it was downloaded


class UniquePrices(threading.Thread):
    def __init__(
        self,
        folder: Path,
        league: str,
        updated: Callable[[], None],
        download: Callable[[str], bytes] = web.fetch,
        now: Callable[[], float] = time.time,
    ):
        super().__init__(name="uniques", daemon=True)
        self.folder, self.league, self.updated = Path(folder), league, updated
        self.download, self.now = download, now
        self.lines: list[tuple[str, str, float, int]] = []
        self.prices: dict[str, tuple[float, int]] = {}  # the same, by picture
        self.at = 0.0  # when they were downloaded
        self.loaded = ""  # the league they are for
        self.wake = threading.Event()
        self.stopping = False

    def set_league(self, league: str) -> None:
        self.league = league
        self.wake.set()

    def stop(self) -> None:
        self.stopping = True
        self.wake.set()

    def price(self, name: str) -> float | None:
        """None when there's no price worth trusting."""
        if self.loaded != self.league:
            return None
        price, listings = self.prices.get(name, (None, 0))
        return price if listings >= FEW else None

    def quote(self, name: str, base: str) -> Quote | None:
        """The price of this exact unique, however few are listed."""
        if self.loaded != self.league:
            return None
        lines = [(price, count) for title, kind, price, count in self.lines if (title, kind) == (name, base)]
        if not lines:
            return None
        trusted = [row for row in lines if row[1] >= FEW] or lines
        prices = [price for price, _count in trusted]
        return Quote(min(prices), max(prices), sum(count for _price, count in trusted), self.at)

    def run(self) -> None:
        while not self.stopping:
            self.wake.wait(self.step())
            self.wake.clear()

    def _file(self, league: str) -> Path:
        safe = "".join(letter if letter.isalnum() else "-" for letter in league)
        return self.folder / f"uniques-{safe}.json"

    def _read(self, league: str) -> None:
        self._keep([], 0.0)
        try:
            saved = json.loads(self._file(league).read_text("utf-8"))
            lines = [(str(name), str(base), float(price), int(count)) for name, base, price, count in saved["lines"]]
            self._keep(lines, float(saved["at"]))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
        self.loaded = league

    def _keep(self, lines: list[tuple[str, str, float, int]], at: float) -> None:
        self.lines, self.prices, self.at = lines, by_picture(lines), at

    def step(self) -> float:
        """Download if it's time. Returns how long to wait."""
        league = self.league
        if self.loaded != league:
            self._read(league)
            self.updated()
        age = self.now() - self.at
        if 0 <= age < HOUR:
            return max(1.0, HOUR - age)
        lines: list[tuple[str, str, float, int]] = []
        try:
            for kind in TYPES:
                query = urllib.parse.urlencode(
                    {"league": league, "type": kind}, quote_via=urllib.parse.quote
                )
                lines += read_lines(json.loads(self.download(f"{URL}?{query}")))
                self.wake.wait(GAP)
                if self.stopping or self.league != league:
                    return 0
        except Exception as error:  # whatever it is, keep the old prices and try again
            log.warning("Couldn't get prices for uniques: %s", error)
            return max(RETRY, getattr(error, "wait", 0))
        if not lines:
            log.info("poe.ninja has no uniques for %s", league)
            return HOUR
        self._keep(lines, self.now())
        log.info("Got prices for %s uniques in %s", len(self.prices), league)
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            self._file(league).write_text(json.dumps({"at": self.at, "lines": lines}), "utf-8")
        except OSError:
            pass  # costs one download at the next start
        self.updated()
        return HOUR
