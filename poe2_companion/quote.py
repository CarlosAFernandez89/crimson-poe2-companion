"""Works out what the currency view says about one item."""

from __future__ import annotations

from dataclasses import dataclass, field

from .exchange import CHAOS, DIVINE, EXALTED, HOUR, ExchangeStore, newest_hour

SWING = 0.15  # moved this much in six hours
FEW_SOLD = 10  # in a day


@dataclass
class Point:
    hour: int
    price: float  # in the unit the view shows
    low: float
    high: float
    sold: int


@dataclass
class Quote:
    price: str
    unit: str
    note: str
    total: str = ""  # what the whole stack is worth
    warning: tuple[str, str] | None = None
    points: list[Point] = field(default_factory=list)
    facts: list[tuple[str, str]] = field(default_factory=list)
    newest: int = 0  # start of the last hour we have
    loaded: int = 0  # hours downloaded so far
    sparse: bool = False  # sells so rarely that only the trades should be drawn


def number(value: float) -> str:
    if value >= 99.95:
        return f"{value:,.0f}"
    text = f"{value:.{1 if value >= 9.995 else 2}f}".rstrip("0").rstrip(".")
    return text if float(text) else "under 0.01"


def _amount(divines: float, chaos: float, exalted: float) -> tuple[float, str]:
    """A price in the unit a player would use."""
    if divines >= 1:
        return divines, "divine"
    if divines >= chaos:
        return divines / chaos, "chaos"
    return divines / exalted, "exalted"


def _change(points: dict[int, Point], loaded: set[int], hours: int, slack: int) -> str:
    latest = points[max(points)]
    for offset in sorted(range(-slack, slack + 1), key=abs):
        before = points.get(latest.hour - (hours + offset) * HOUR)
        if before and before is not latest:
            percent = round((latest.price / before.price - 1) * 100)
            return f"{percent:+d}%" if percent else "0%"
    return "no trades" if max(loaded) - hours * HOUR in loaded else "not yet"


def make_quote(
    store: ExchangeStore, league: str, ids: list[str], stack: int, now: float
) -> Quote | None:
    """None when the exchange has no price for this item."""
    chaos_rows, exalted_rows = store.history(league, CHAOS), store.history(league, EXALTED)
    rates = {
        hour: (chaos_rows[hour][0], exalted_rows[hour][0])
        for hour in chaos_rows.keys() & exalted_rows.keys()
    }
    item, rows = max(
        ((item, store.history(league, item)) for item in ids), key=lambda found: len(found[1])
    )
    rows = {hour: row for hour, row in rows.items() if hour in rates}
    if not rows:
        return None
    last = max(rows)
    chaos, exalted = rates[last]
    worth = rows[last][0]

    def points(rate) -> dict[int, Point]:
        return {
            hour: Point(hour, *(rate(value, *rates[hour]) for value in rows[hour][:3]), rows[hour][3])
            for hour in sorted(rows)
        }

    def flipped(source: dict) -> dict[int, Point]:
        """Divines cost so many chaos, which is a chaos orb's price upside down."""
        return {
            hour: Point(hour, 1 / source[hour][0], 1 / source[hour][2], 1 / source[hour][1], rows[hour][3])
            for hour in sorted(rows)
        }

    if item == DIVINE:
        shown, unit = flipped(chaos_rows), "chaos"
        note = f"each, or {number(1 / exalted)} exalted"
    elif item == EXALTED:
        shown, unit = flipped(exalted_rows), "per divine"
        note = f"each worth {number(exalted / chaos)} chaos"
    else:
        _, unit = _amount(worth, chaos, exalted)
        shown = points(
            {
                "divine": lambda value, _chaos, _exalted: value,
                "chaos": lambda value, chaos, _exalted: value / chaos,
                "exalted": lambda value, _chaos, exalted: value / exalted,
            }[unit]
        )
        other = {
            "divine": f"{number(worth / chaos)} chaos",
            "chaos": f"{number(worth)} divine",
            "exalted": f"{number(worth / chaos)} chaos",
        }[unit]
        note = f"each, about {other}"
    latest = shown[last]

    loaded = store.hours(league)
    newest = max(loaded)
    behind = (newest - last) // HOUR
    if behind:
        note = f"last trade was {behind + 1} hours ago"
    day = [point for point in shown.values() if point.hour > newest - 24 * HOUR]
    day_loaded = sum(hour > newest - 24 * HOUR for hour in loaded)
    sold = sum(point.sold for point in day)
    few = sold < FEW_SOLD and day_loaded >= 20
    recent = [point.price for point in day if point.hour > newest - 6 * HOUR]

    warning = None
    if newest < newest_hour(now) - 2 * HOUR:
        warning = (
            "This price is old",
            "Newer prices couldn't be downloaded. Check the in-game exchange.",
        )
    elif few:
        warning = (
            "Few of these sell",
            f"Only {sold} traded in the past day, so treat this price as a rough guide.",
        )
    elif worth >= chaos and len(recent) >= 4 and max(recent) / min(recent) - 1 >= SWING:
        warning = (
            "Price is swinging",
            f"It went between {number(min(recent))} and {number(max(recent))} in the past 6 hours. "
            "Check the exchange first.",
        )

    if few or behind:
        prices = [point.price for point in day] or [latest.price]
        span = ("Past 24 hours", min(prices), max(prices))
    else:
        span = ("Last hour", latest.low, latest.high)
    low, high = number(span[1]), number(span[2])
    facts = [
        (span[0], low if low == high else f"{low} to {high}"),
        ("Past 6 hours", _change(shown, loaded, 6, 6 if few else 1)),
        ("Past 3 days", _change(shown, loaded, 71, 12 if few else 3)),
        ("Traded past day", f"{sold:,}") if few or behind else ("Traded last hour", f"{latest.sold:,}"),
    ]
    total = ""
    if stack > 1:
        value, total_unit = _amount(worth * stack, chaos, exalted)
        total = f"{number(value)} {total_unit}"
    return Quote(
        price=number(latest.price), unit=unit, note=note, total=total, warning=warning,
        points=list(shown.values()), facts=facts, newest=newest, loaded=len(loaded),
        sparse=len(shown) < 0.6 * len(loaded),
    )  # fmt: skip
