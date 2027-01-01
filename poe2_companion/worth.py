"""What a reward is worth, from the prices already on this computer."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Iterable

from .exchange import CHAOS, DIVINE, EXALTED, HOUR, ExchangeStore
from .itemparser import DATA_DIR
from .ninja import UniquePrices
from .quote import FEW_SOLD

# Used until live rates arrive (poe.ninja, 30 December 2026).
FALLBACK_RATES = {"divine": 1.0, "chaos": 1 / 13.9, "exalted": 1 / 373}
# Other currencies people list gear for. Without a live price they get no label.
SMALL_CHANGE = (
    "Orb of Annulment", "Regal Orb", "Vaal Orb", "Orb of Alchemy", "Orb of Augmentation", "Orb of Transmutation",
    "Orb of Chance", "Mirror of Kalandra",
)  # fmt: skip
ALIKE = 1.25  # items that share a picture need prices this close


@lru_cache(maxsize=1)
def _exchange_names() -> dict[str, list[str]]:
    return json.loads((DATA_DIR / "exchange.json").read_text("utf-8"))


def in_best_unit(divines: float, rates: dict[str, float]) -> tuple[float, str]:
    """A price in the largest currency that gives at least 1."""
    for unit in ("divine", "chaos"):
        if divines >= rates[unit]:
            return divines / rates[unit], unit
    return divines / rates["exalted"], "exalted"


class Worth:
    def __init__(self, store: ExchangeStore, uniques: UniquePrices, league: str):
        self.store, self.uniques, self.league = store, uniques, league

    def rates(self) -> dict[str, float]:
        """What each currency is worth in divines."""
        rates = dict(FALLBACK_RATES)
        for unit, item in (("chaos", CHAOS), ("exalted", EXALTED)):
            rows = self.store.history(self.league, item)
            if rows:
                rates[unit] = rows[max(rows)][0]
        return rates

    def for_page(self) -> dict:
        """What values.js needs to label prices: divines for each currency by its full name."""
        rates = self.rates()
        each = {"divine orb": rates["divine"], "chaos orb": rates["chaos"], "exalted orb": rates["exalted"]}
        for name in SMALL_CHANGE:
            worth = self._on_exchange(name)
            if worth:
                each[name.lower()] = worth
        return {"each": each, "chaos": 1 / rates["chaos"], "exalted": 1 / rates["exalted"]}

    def divines(self, names: Iterable[str], kind: str) -> float | None:
        """None when it can't be told, or when too few sell to trust a price."""
        find = self.uniques.price if kind == "unique" else self._on_exchange
        prices = [find(name) for name in names]
        if not prices or None in prices or max(prices) > min(prices) * ALIKE:
            return None
        return min(prices)

    def _on_exchange(self, name: str) -> float | None:
        ids = _exchange_names().get(name, [])
        if DIVINE in ids:
            return 1.0
        loaded = self.store.hours(self.league)
        if not loaded:
            return None
        newest = max(loaded)
        found = []
        for item in ids:
            rows = self.store.history(self.league, item)
            day = {hour: row for hour, row in rows.items() if hour > newest - 24 * HOUR}
            if day and sum(row[3] for row in day.values()) >= FEW_SOLD:
                found.append(day[max(day)][0])
        return min(found) if len(found) == 1 or found and max(found) <= min(found) * ALIKE else None

    def in_exalted(self, names: Iterable[str]) -> dict[str, float]:
        """What these sell for on the exchange now. Ones without a price to trust are left out."""
        loaded = self.store.hours(self.league)
        if not loaded:
            return {}
        sales = self.store.latest(self.league, max(loaded) - 24 * HOUR)
        divine = 1 / self.rates()["exalted"]
        out = {}
        for name in names:
            ids = _exchange_names().get(name, [])
            found = [1.0 if item == DIVINE else sales[item][0] for item in ids if item in sales and sales[item][1] >= FEW_SOLD]
            if found and (len(found) == 1 or max(found) <= min(found) * ALIKE):
                out[name] = min(found) * divine
        return out

    def newest(self) -> int:
        """When the latest finished hour ended, or 0."""
        loaded = self.store.hours(self.league)
        return max(loaded) + HOUR if loaded else 0
