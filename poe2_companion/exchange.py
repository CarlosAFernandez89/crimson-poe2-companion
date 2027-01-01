"""Prices from the in-game Currency Exchange, straight from GGG's public feed.

Documented at https://www.pathofexile.com/developer/docs/reference#currencyexchange
The feed has one file per finished hour with every trade summed up. There is
nothing for the hour in progress. The app downloads the files itself, keeps the
few numbers it needs in a small database, and only asks for hours it's missing.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from typing import Callable

from . import web
from .itemparser import DATA_DIR, Item
from .leagues import Seen, public, running

URL = "https://web.poecdn.com/api/currency-exchange/poe2/"
PREFIX = "Metadata/Items/"
DIVINE = "Currency/CurrencyModValues"
CHAOS = "Currency/CurrencyRerollRare"
EXALTED = "Currency/CurrencyAddModToRare"

HOUR = 3600
KEEP_HOURS = 72  # what the graph shows
READY_AFTER = 150  # seconds after an hour ends before asking for it
GAP = 0.4  # seconds between downloads
RETRY = 120

# average, lowest and highest price in divines, and how many were sold
Row = tuple[float, float, float, int]


log = logging.getLogger(__name__)


class NotReady(Exception):
    """The feed doesn't have this hour."""


# ---------------------------------------------------------------- reading


def _short(item_id: str) -> str:
    return item_id.removeprefix(PREFIX)


def _rates(volumes: dict[tuple[str, str], tuple[int, int]]) -> dict[str, float]:
    """What a chaos and an exalted orb are worth in divines this hour."""

    def value(item: str, quote: str) -> float | None:
        sold, paid = volumes.get((item, quote), (0, 0))
        return paid / sold if sold and paid else None

    chaos, exalted = value(CHAOS, DIVINE), value(EXALTED, DIVINE)
    cross = value(CHAOS, EXALTED)  # exalted per chaos
    if chaos is None and exalted and cross:
        chaos = exalted * cross
    if exalted is None and chaos and cross:
        exalted = chaos / cross
    rates = {DIVINE: 1.0, CHAOS: chaos, EXALTED: exalted}
    return {key: rate for key, rate in rates.items() if rate}


def parse_hour(payload: dict, leagues: set[str]) -> dict[str, dict[str, Row]]:
    """Turn one hour of the feed into a price per item, for the leagues asked for."""
    by_league: dict[str, list] = {}
    for market in payload.get("markets") or []:
        if market.get("league") in leagues:
            by_league.setdefault(market["league"], []).append(market)

    result = {}
    for league, markets in by_league.items():
        volumes, ratios = {}, {}
        for market in markets:
            a, b = market["market_pair"]
            volume = market["volume_traded"]
            for item, quote in ((a, b), (b, a)):
                key = _short(item), _short(quote)
                volumes[key] = volume[item], volume[quote]
                ratios[key] = [
                    (market[side][item], market[side][quote])
                    for side in ("lowest_ratio", "highest_ratio")
                ]
        rates = _rates(volumes)
        if len(rates) < 2:
            continue  # too little trading to put a value on anything

        found: dict[str, list] = {}
        for (item, quote), (sold, paid) in volumes.items():
            if quote in rates and sold and paid:
                found.setdefault(item, []).append((paid * rates[quote], sold, quote))
        rows = {}
        for item, sales in found.items():
            value, sold = sum(sale[0] for sale in sales), sum(sale[1] for sale in sales)
            # Everything else is priced with these, so they have to agree with that.
            average = rates.get(item) or value / sold
            rows[item] = (average, *_range(item, sales, value, average, ratios, rates), sold)
        result[league] = rows
    return result


def _range(item, sales, value, average, ratios, rates) -> tuple[float, float]:
    """The lowest and highest price paid.

    The feed gives whole-number ratios, so "1 to 7" is coarse and "1 to 107" is
    fine. Use the finest one among the markets where the item really sells.
    One odd trade can be far off, and says nothing about the price, so skip it.
    """
    if item == DIVINE:
        return 1.0, 1.0
    markets = [quote for paid, _sold, quote in sales if paid >= 0.05 * value]
    if item in rates and DIVINE in markets:
        markets = [DIVINE]
    quote = max(markets, key=lambda quote: max(ratios[item, quote][0]))
    prices = [paid / sold * rates[quote] for sold, paid in ratios[item, quote] if sold and paid]
    prices = [price for price in prices if 2 / 3 <= price / average <= 1.5]
    return min([average, *prices]), max([average, *prices])


@lru_cache(maxsize=1)
def _names() -> dict[str, list[str]]:
    return json.loads((DATA_DIR / "exchange.json").read_text("utf-8"))


def exchange_ids(item: Item) -> list[str]:
    """The feed's ids for an item, or nothing if it can't be on the exchange."""
    if item.rarity in ("Magic", "Rare", "Unique"):
        return []
    return _names().get(item.name) or _names().get(item.base) or []


# ---------------------------------------------------------------- storing


class ExchangeStore:
    """A few days of hourly prices, in one small file."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._prepare()
        except sqlite3.DatabaseError:  # damaged: it can all be downloaded again
            self.path.unlink(missing_ok=True)
            self._prepare()

    def _open(self):
        return closing(sqlite3.connect(self.path, timeout=10))

    def _prepare(self) -> None:
        with self._open() as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS prices (league TEXT, item TEXT, hour INTEGER, "
                "average REAL, low REAL, high REAL, sold INTEGER, "
                "PRIMARY KEY (league, item, hour)) WITHOUT ROWID"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS hours (league TEXT, hour INTEGER, "
                "PRIMARY KEY (league, hour)) WITHOUT ROWID"
            )
            db.execute("CREATE TABLE IF NOT EXISTS leagues (name TEXT PRIMARY KEY, hour INTEGER, markets INTEGER)")

    def saw(self, hour: int, leagues: dict[str, int]) -> None:
        """Which leagues were in this hour, and how many markets each had."""
        with self._open() as db, db:
            db.executemany(
                "INSERT INTO leagues VALUES (?, ?, ?) ON CONFLICT (name) DO UPDATE "
                "SET hour = excluded.hour, markets = excluded.markets WHERE excluded.hour > hour",
                [(name, hour, markets) for name, markets in leagues.items()],
            )

    def seen(self) -> Seen:
        with self._open() as db:
            rows = db.execute("SELECT name, hour, markets FROM leagues").fetchall()
            if not rows:  # filled before the app kept track of leagues
                rows = db.execute("SELECT league, MAX(hour), 0 FROM hours GROUP BY league").fetchall()
        return {name: (hour, markets) for name, hour, markets in rows}

    def save(self, hour: int, leagues: set[str], prices: dict[str, dict[str, Row]]) -> None:
        with self._open() as db, db:
            for league in leagues:
                db.execute("INSERT OR REPLACE INTO hours VALUES (?, ?)", (league, hour))
                db.executemany(
                    "INSERT OR REPLACE INTO prices VALUES (?, ?, ?, ?, ?, ?, ?)",
                    [(league, item, hour, *row) for item, row in prices.get(league, {}).items()],
                )

    def forget_before(self, hour: int) -> None:
        with self._open() as db, db:
            db.execute("DELETE FROM prices WHERE hour < ?", (hour,))
            db.execute("DELETE FROM hours WHERE hour < ?", (hour,))

    def hours(self, league: str) -> set[int]:
        with self._open() as db:
            return {hour for (hour,) in db.execute("SELECT hour FROM hours WHERE league = ?", (league,))}

    def history(self, league: str, item: str) -> dict[int, Row]:
        with self._open() as db:
            found = db.execute(
                "SELECT hour, average, low, high, sold FROM prices WHERE league = ? AND item = ?",
                (league, item),
            )
            return {hour: tuple(row) for hour, *row in found}

    def latest(self, league: str, since: int) -> dict[str, tuple[float, int]]:
        """Every item's newest average after an hour, and how many were sold in that time."""
        with self._open() as db:
            found = db.execute(  # SQLite takes the average from the row with the highest hour
                "SELECT item, average, MAX(hour), SUM(sold) FROM prices WHERE league = ? AND hour > ? GROUP BY item",
                (league, since),
            )
            return {item: (average, sold) for item, average, _hour, sold in found}


# ------------------------------------------------------------ downloading


def download_hour(hour: int) -> dict:
    try:
        payload = json.loads(web.fetch(f"{URL}{hour}"))
    except web.Refused as error:
        if error.status == 404:  # how the feed says "not yet" or "no longer"
            raise NotReady from error
        raise
    if payload.get("next_change_id") == hour:
        raise NotReady
    return payload


def newest_hour(now: float) -> int:
    """The start of the last hour the feed should have."""
    return int((now - READY_AFTER) // HOUR) * HOUR - HOUR


class ExchangeSync(threading.Thread):
    """Fetches missing hours: the newest first, then back through the graph."""

    def __init__(
        self,
        store: ExchangeStore,
        league: str,
        updated: Callable[[], None],
        download: Callable[[int], dict] = download_hour,
        now: Callable[[], float] = time.time,
    ):
        super().__init__(name="exchange", daemon=True)
        self.store, self.league = store, league
        self.updated, self.download, self.now = updated, download, now
        self.problem = ""  # why the last download didn't work
        self.wake = threading.Event()
        self.stopping = False
        self._later: dict[int, float] = {}

    def set_league(self, league: str) -> None:
        self.league = league
        self.wake.set()

    def stop(self) -> None:
        self.stopping = True
        self.wake.set()

    def run(self) -> None:
        while not self.stopping:
            wait = self.step()
            self.wake.wait(wait)
            self.wake.clear()

    def step(self) -> float:
        """Fetch one hour if any is missing. Returns how long to wait."""
        now = self.now()
        newest = newest_hour(now)
        league = self.league
        have = self.store.hours(league)
        missing = [
            hour
            for hour in range(newest, newest - KEEP_HOURS * HOUR, -HOUR)
            if hour not in have and self._later.get(hour, 0) <= now
        ]
        if not missing:
            due = [at for hour, at in self._later.items() if hour not in have and at > now]
            due.append(newest + 2 * HOUR + READY_AFTER)
            return min(max(1.0, min(due) - now), 300)
        hour = missing[0]
        leagues = {league, *running(self.store.seen())}
        try:
            payload = self.download(hour)
            found = public(payload.get("markets") or [])
            leagues.update(found)
            prices = parse_hour(payload, leagues)
            self.store.saw(hour, found)
            self.store.save(hour, leagues, prices)
        except NotReady:
            if hour < newest:
                self.store.save(hour, leagues, {})  # gone from the feed, so stop asking
            else:
                log.info("The hour from %s isn't out yet", hour)
                self._later[hour] = now + RETRY
            return GAP
        except Exception as error:  # whatever it is, try again later and say why
            log.warning("Couldn't get the hour from %s", hour, exc_info=True)
            self.problem = f"The exchange feed answered with error {error.status}." if isinstance(error, web.Refused) else (
                f"The exchange feed couldn't be read ({getattr(error, 'reason', None) or error})."
            )
            self.updated()
            return max(RETRY, getattr(error, "wait", 0))
        self.problem = ""
        self._later.pop(hour, None)
        if hour == newest:
            self.store.forget_before(newest - (KEEP_HOURS + 24) * HOUR)
        if hour == newest or len(missing) == 1:
            sizes = {name: len(rows) for name, rows in prices.items()}
            log.info("Got the hour from %s: %s. %s hours left", hour, sizes, len(missing) - 1)
        self.updated()
        return GAP
