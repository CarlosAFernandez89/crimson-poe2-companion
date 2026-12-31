"""Choose which mods to search for, and learn from what happens.

An item's price comes from the few mods that one kind of buyer wants together.
So the app never stores combinations. It keeps:

1. themes: what each mod is about, worked out from its wording
2. buyers: popular build types and the themes they want (data/meta.json)
3. lessons: links between mods learned from the player's own checks

An item has only a handful of mods, so every possible pick can be scored.
"""

from __future__ import annotations

import itertools
import json
import math
import re
import time
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .itemparser import ARMOUR, DATA_DIR, WEAPONS, Item
from .trade import Filter

MIN_PICKS = 2
WORTH_TICKING = 0.2  # below this, a mod adds nothing a buyer would pay for
HALF_LIFE_DAYS = 14  # how fast old lessons fade
OLD_LEAGUE_FACTOR = 0.25
DAY = 86400

# ---------------------------------------------------------------- themes

# Checked in order. A mod can have several themes.
_THEMES = [
    ("minion", r"\bminions?\b|companion"),
    ("ally", r"allies in your presence|presence area|aura skills"),
    ("totem", r"\btotems?\b"),
    ("trap", r"\btraps?\b"),
    ("bow", r"\bbows?\b|\barrows?\b"),
    ("crossbow", r"crossbow|\bbolts?\b|grenade"),
    ("projectile", r"projectile|\barrows?\b"),
    ("melee", r"\bmelee\b"),
    ("cast_speed", r"cast speed"),
    ("attack_speed", r"attack speed|attack, cast"),
    ("spell", r"\bspells?\b|cast speed|elemental infusion"),
    ("attack", r"\battacks?\b|weapon|accuracy|\bmelee\b|\bbows?\b"),
    ("poison", r"poison|damaging ailment"),
    ("leech", r"\bleech"),
    ("curse", r"\bcurse"),
    ("stun", r"stun buildup|heavy stun"),
    ("crit", r"critical"),
    ("physical", r"physical"),
    ("fire", r"\bfire\b|ignite|flammability"),
    ("cold", r"\bcold\b|freeze|chill"),
    ("lightning", r"\blightning\b|\bshock"),
    ("chaos", r"\bchaos\b|decay"),
    ("spirit", r"to spirit|increased spirit"),
    ("mana", r"\bmana\b"),
    ("life", r"\blife\b"),
    ("energy_shield", r"energy shield"),
    ("armour", r"\barmour\b"),
    ("evasion", r"evasion|deflection"),
    ("strength", r"to strength"),
    ("dexterity", r"to dexterity"),
    ("intelligence", r"to intelligence"),
]
_THEMES = [(name, re.compile(pattern, re.I)) for name, pattern in _THEMES]

# When one of these is present, the mod only helps that kind of build.
_EXCLUSIVE = {"minion", "ally", "totem", "trap", "bow", "crossbow", "melee", "projectile"}
_KIND = {"spell", "attack"} | _EXCLUSIVE
_ELEMENTS = {"fire", "cold", "lightning", "chaos", "physical"}

# Useful to nearly everyone, so they neither help nor hurt a match.
_UNIVERSAL = re.compile(
    r"\bto .*resistances?\b|total elemental resistance|rarity of items|movement speed|all attributes|maximum life$|charm slot"
    r"|cannot be frozen|slowing potency", re.I
)


@lru_cache(maxsize=4096)
def themes(ref: str) -> frozenset[str]:
    found = {name for name, pattern in _THEMES if pattern.search(ref)}
    if "minion" in found or "ally" in found:
        found &= {"minion", "ally"}  # minion life isn't life for the player
    elif _UNIVERSAL.search(ref):
        return frozenset()
    return frozenset(found)


# ---------------------------------------------------------------- values

# (slots or None for any, wording, value). First match wins.
_VALUES = [
    (None, r"light radius|attribute requirements|thorns|stun threshold", 0.05),
    (None, r"per enemy (killed|hit)|life regeneration|on kill", 0.1),
    (None, r"accuracy", 0.2),
    ({"Boots"}, r"movement speed", 1.6),
    ({"Boots"}, r"cannot be frozen|slowing potency", 0.5),
    (None, r"to level of all", 1.6),
    (None, r"additional (arrow|projectile|bolt|skill slot)|to maximum (frenzy|power|endurance)", 1.4),
    ({"Sceptre", "Amulet", "Body Armour"}, r"spirit", 1.2),
    ({"Wand", "Staff", "Focus"}, r"as extra|spell damage", 1.2),
    (None, r"as extra", 1.0),
    (None, r"rarity of items", 0.95),
    ({"Gloves", "Quiver", "Ring"}, r"adds # to # .*to attacks", 1.0),
    (None, r"attack speed|cast speed|attack and cast", 1.05),
    (None, r"critical", 0.9),
    (None, r"minions? deal|minions have .*damage|allies .*damage", 0.95),
    (None, r"minion|allies", 0.7),
    (None, r"increased .*damage|damage with", 0.7),
    (None, r"total elemental resistance", 0.8),
    (None, r"all elemental resistances|chaos resistance", 0.65),
    (None, r"resistance", 0.4),
    (None, r"maximum life", 0.85),
    ({"Helmet", "Ring", "Amulet", "Wand", "Sceptre", "Focus", "Staff"}, r"maximum mana", 0.75),
    (None, r"maximum (energy shield|mana)|applies to|deflection", 0.6),
    (None, r"all attributes", 0.5),
    (None, r"to (strength|dexterity|intelligence)", 0.35),
    (None, r"leech|curse|magnitude|cooldown|recouped", 0.5),
]
_VALUES = [(slots, re.compile(pattern, re.I), value) for slots, pattern, value in _VALUES]
_TIERS = {1: 1.0, 2: 0.88, 3: 0.72, 4: 0.55, 5: 0.42}


@lru_cache(maxsize=4096)
def base_value(slot: str | None, ref: str) -> float:
    for slots, pattern, value in _VALUES:
        if (slots is None or slot in slots) and pattern.search(ref):
            return value
    return 0.3


# -------------------------------------------------------------- learning


class Lessons:
    """What the player's own checks have taught the app.

    Every lesson is kept with its date. Strengths are recalculated from the
    list, so old lessons fade and a mistake can't damage anything for good.
    """

    def __init__(self, path: Path | None = None, league: str = "", now=time.time):
        self.path, self.league, self._now = path, league, now
        self.events: list[dict] = []
        if path and path.exists():
            for line in path.read_text("utf-8").splitlines():
                try:
                    event = json.loads(line)
                    if isinstance(event, dict) and {"t", "slot", "kind", "mods"} <= event.keys():
                        self.events.append(event)
                except ValueError:
                    continue  # skip a damaged line and keep the rest
        self._rebuild()

    def set_league(self, league: str) -> None:
        self.league = league
        self._rebuild()

    def _add(self, event: dict) -> None:
        event = {"t": self._now(), "league": self.league, **event}
        self.events.append(event)
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as file:
                file.write(json.dumps(event, ensure_ascii=False) + "\n")
        self._rebuild()

    def learn_ticks(self, slot: str, suggested: set[str], chosen: set[str]) -> bool:
        """Learn only from changes, so the app never just agrees with itself."""
        if suggested == chosen or not chosen:
            return False
        self._add(
            {
                "kind": "ticks", "slot": slot, "mods": sorted(chosen),
                "added": sorted(chosen - suggested), "removed": sorted(suggested - chosen),
            }  # fmt: skip
        )
        return True

    def learn_price(self, slot: str, mods: set[str], divine: float) -> bool:
        if not mods or not divine > 0 or math.isinf(divine):
            return False
        mods_list = sorted(mods)
        today = [e for e in self.events if self._now() - e["t"] < DAY and e["kind"] == "price"]
        if any(e["slot"] == slot and e["mods"] == mods_list and e["divine"] == divine for e in today):
            return False  # the same listing checked twice counts once
        self._add({"kind": "price", "slot": slot, "mods": mods_list, "divine": divine})
        return True

    def forget(self) -> None:
        self.events = []
        if self.path:
            self.path.unlink(missing_ok=True)
        self._rebuild()

    def _weight(self, event: dict) -> float:
        age = max(0.0, self._now() - event["t"]) / DAY
        weight = 0.5 ** (age / HALF_LIFE_DAYS)
        return weight if event.get("league") == self.league else weight * OLD_LEAGUE_FACTOR

    def _rebuild(self) -> None:
        single: dict = defaultdict(lambda: [0.0, 0.0])  # key -> [signal, evidence]
        pair: dict = defaultdict(lambda: [0.0, 0.0])

        def note(table, key, signal, weight):
            table[key][0] += signal * weight
            table[key][1] += weight

        prices = defaultdict(list)
        for event in self.events:
            if event["kind"] == "price" and event.get("divine", 0) > 0:
                prices[event["slot"]].append(math.log2(event["divine"]))
        typical = {
            slot: sorted(values)[len(values) // 2] for slot, values in prices.items() if len(values) >= 4
        }

        for event in self.events:
            slot, weight = event["slot"], self._weight(event)
            if weight < 0.01:
                continue
            if event["kind"] == "ticks":
                added, removed = event.get("added", []), event.get("removed", [])
                for ref in added:
                    note(single, (slot, ref), 1, weight)
                for ref in removed:
                    note(single, (slot, ref), -1, weight)
                for ref in added:
                    for other in event["mods"]:
                        if other != ref:
                            note(pair, (slot, *sorted((ref, other))), 1, weight)
            elif event["kind"] == "price" and slot in typical:
                # Asking prices are noisy, so cap each one and count it for less.
                gap = math.log2(event["divine"]) - typical[slot]
                signal, weight = max(-1.0, min(1.0, gap / 3)), weight * 0.5
                for ref in event["mods"]:
                    note(single, (slot, ref), signal, weight)
                for a, b in itertools.combinations(event["mods"], 2):
                    note(pair, (slot, a, b), signal, weight)

        # Dividing by (evidence + constant) keeps one odd check from mattering much.
        self.single = {key: s / (n + 3) for key, (s, n) in single.items()}
        self.pair = {key: s / (n + 3) for key, (s, n) in pair.items()}

    def value(self, slot: str, ref: str) -> float:
        return 0.9 * self.single.get((slot, ref), 0.0)

    def link(self, slot: str, a: str, b: str) -> float:
        return 0.7 * self.pair.get((slot, *sorted((a, b))), 0.0)

    def summary(self, limit: int = 12) -> str:
        if not self.events:
            return (
                "Nothing yet. It learns when you change the ticked mods before searching, "
                "and from items that carry a price."
            )
        ticks = sum(event["kind"] == "ticks" for event in self.events)
        lines = [
            f"{ticks} checks where you changed the mods, {len(self.events) - ticks} listing prices.",
            "",
            "Strongest links:",
        ]
        ranked = sorted(self.pair.items(), key=lambda entry: -abs(entry[1]))[:limit]
        for (slot, a, b), strength in ranked:
            if abs(strength) >= 0.05:
                word = "goes with" if strength > 0 else "adds little to"
                lines.append(f"  {slot}: {a}  {word}  {b}  ({strength:+.2f})")
        if len(lines) == 3:
            lines.append("  Not enough checks to be sure of any yet.")
        return "\n".join(lines)


# -------------------------------------------------------------- choosing


@dataclass
class Suggestion:
    buyer: str
    score: float
    picks: list[int] = field(default_factory=list)  # positions in the filter list
    reasons: list[str] = field(default_factory=list)
    defences: set[str] = field(default_factory=set)  # the ones this buyer uses


@lru_cache(maxsize=1)
def load_buyers() -> tuple[dict, ...]:
    return tuple(json.loads((DATA_DIR / "meta.json").read_text("utf-8"))["buyers"])


def fit(buyer: dict, ref: str) -> float:
    """How much this buyer wants a mod, from 0 to 1."""
    about = themes(ref)
    if not about:
        # Resistances, rarity and similar suit everyone. Anything else is niche.
        return 0.75 if _UNIVERSAL.search(ref) else 0.4
    wants = buyer["wants"]
    kinds = about & _KIND
    if kinds and not all(wants.get(kind, 0) >= 0.5 for kind in kinds):
        return 0.0  # attack mods on a caster item are worth nothing to them
    if kinds and about & _ELEMENTS:
        return max(wants.get(theme, 0) for theme in about & _ELEMENTS) * 0.6 + 0.4
    return max(wants.get(theme, 0) for theme in about)


def _slot(item: Item) -> str:
    return item.category or item.item_class or "Unknown"


def _quality(row: Filter) -> float:
    if row.tier is None:
        return 0.8  # no tiers in a plain copy, so assume a decent roll
    return _TIERS.get(row.tier, 0.3)


def _candidates(item: Item, rows: list[Filter]) -> list[int]:
    totals = any(row.tag == "total" for row in rows)
    chosen = []
    for index, row in enumerate(rows):
        if not row.ref or row.prop or row.fixed:
            continue
        if row.local and item.category in WEAPONS | ARMOUR:
            continue  # already part of the DPS or defence numbers
        if totals and re.search(r"to (Fire|Cold|Lightning|all Elemental) Resistance", row.ref):
            continue  # counted in the total
        chosen.append(index)
    return chosen


def _worth(slot: str, row: Filter, lessons: Lessons | None) -> float:
    learned = lessons.value(slot, row.ref) if lessons else 0.0
    return max(0.0, base_value(slot, row.ref) + learned) * _quality(row)


def least_wanted(item: Item, rows: list[Filter], lessons: Lessons | None = None) -> list[Filter]:
    """The ticked mods, starting with the one a search can best do without."""
    candidates = _candidates(item, rows)
    ticked = [
        row for index, row in enumerate(rows)
        if row.enabled and (index in candidates or row.fracture == "good")
    ]  # fmt: skip
    return sorted(ticked, key=lambda row: (row.fracture == "good", _worth(_slot(item), row, lessons)))


def suggest(item: Item, rows: list[Filter], lessons: Lessons | None = None) -> list[Suggestion]:
    """Rank buyer types for this item, each with the mods they'd pay for."""
    if item.rarity not in ("Magic", "Rare") or item.category in ("TowerAugment", "Map", None):
        return []
    slot = _slot(item)
    candidates = _candidates(item, rows)
    # A poor fractured mod only gets in the way, unless there's nothing else.
    candidates = [i for i in candidates if rows[i].fracture != "poor"] or candidates
    if not candidates:
        return []

    values = {index: _worth(slot, rows[index], lessons) for index in candidates}
    # Ten candidates is more than any rare has, but keep the search small anyway.
    candidates = sorted(candidates, key=lambda i: -values[i])[:12]
    links = {
        (a, b): lessons.link(slot, rows[a].ref, rows[b].ref) if lessons else 0.0
        for a, b in itertools.combinations(candidates, 2)
    }

    proven = {
        i: min(1.0, max(0.0, 1.2 * lessons.single.get((slot, rows[i].ref), 0.0))) if lessons else 0.0
        for i in candidates
    }

    buyers = load_buyers()
    top_share = max(buyer["share"] for buyer in buyers)
    results = []
    for buyer in buyers:
        # Enough lessons can overrule the starting builds, so a new meta that
        # wants an unexpected mod still gets picked up.
        fits = {i: max(fit(buyer, rows[i].ref), proven[i]) for i in candidates}
        best = Suggestion(buyer["name"], 0.0)
        special = 0.0
        usable = sum(1 for i in candidates if fits[i] > 0)
        # Always pick something, even on a weak item. A search with nothing
        # ticked would only show the cheapest item in the slot.
        for size in range(min(MIN_PICKS, usable) or 1, usable + 1):
            for picks in itertools.combinations(candidates, size):
                if any(fits[i] == 0 for i in picks):
                    continue
                gains = [values[i] * fits[i] for i in picks]
                score = sum(gains) - WORTH_TICKING * max(0, size - MIN_PICKS)
                score += sum(links[pair] for pair in itertools.combinations(picks, 2))
                if score > best.score:
                    best.score, best.picks = score, list(picks)
                    special = sum(
                        gain for gain, i in zip(gains, picks) if themes(rows[i].ref)
                    )
        if best.picks:
            # Popular builds bring more buyers. A mod only this build wants says
            # far more about who's buying than life or resistances do.
            best.score = (best.score + 0.5 * special) * (0.85 + 0.15 * buyer["share"] / top_share)
            best.score += 0.6 * _defence_match(item, buyer)
            best.reasons = [rows[i].label for i in best.picks]
            best.defences = {d for d in _DEFENCES.values() if buyer["wants"].get(d, 0) >= 0.4}
            results.append(best)
    results.sort(key=lambda suggestion: -suggestion.score)

    # Buyers who want the same mods would run the same search, so show them once.
    merged: dict[frozenset, Suggestion] = {}
    for suggestion in results:
        key = frozenset(suggestion.picks), frozenset(suggestion.defences & _present(item))
        if key not in merged:
            merged[key] = suggestion
        elif merged[key].buyer.count(",") < 2:
            merged[key].buyer += f", {suggestion.buyer}"
    return list(merged.values())


_DEFENCES = {"ar": "armour", "ev": "evasion", "es": "energy_shield"}


def _present(item: Item) -> set[str]:
    if item.category not in ARMOUR:
        return set()
    return {name for name in _DEFENCES.values() if item.props.get(name)}


def _defence_match(item: Item, buyer: dict) -> float:
    present = _present(item)
    if not present:
        return 0.0
    return sum(buyer["wants"].get(name, 0) for name in present) / len(present)


def apply(item: Item, rows: list[Filter], suggestion: Suggestion) -> None:
    """Tick the suggested mods, and the defences when they're worth searching."""
    good_defence = any(
        row.local and row.tier and row.tier <= 3 and themes(row.ref) & {"armour", "evasion", "energy_shield"}
        for row in rows
    )
    used = suggestion.defences & _present(item) if good_defence else set()
    # No limit on how many: a fully rolled item is rare, and few matches says so.
    picks = set(suggestion.picks)
    for index, row in enumerate(rows):
        if row.prop:
            name = row.prop[1]
            if name in _DEFENCES and item.category in ARMOUR:
                row.enabled = _DEFENCES[name] in used
        elif row.ref and not row.fixed:
            row.enabled = index in picks or row.fracture == "good"


def picked_refs(rows: list[Filter]) -> set[str]:
    return {row.ref for row in rows if row.ref and row.enabled and not row.fixed}


def item_refs(item: Item, rows: list[Filter]) -> set[str]:
    return {rows[index].ref for index in _candidates(item, rows)}


def slot_name(item: Item) -> str:
    return _slot(item)
