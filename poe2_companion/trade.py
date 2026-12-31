"""Build a search for the official PoE 2 trade site from a parsed item.

The app never calls the trade site's internal API. It builds the same link the
site itself understands, and the real trade page runs the search.
"""

from __future__ import annotations

import json
import math
import re
import urllib.parse
from dataclasses import dataclass, field
from functools import lru_cache

from .itemparser import ARMOUR, DATA_DIR, WEAPONS, Item, Mod, match_mod

TRADE_URL = "https://www.pathofexile.com/trade2"

LISTING_TYPES = {
    "Instant buyout": "securable",
    "Instant buyout and in person": "available",
    "In person (online)": "online",
    "Any": "any",
}

CATEGORY_IDS = {
    "Amulet": "accessory.amulet",
    "Belt": "accessory.belt",
    "Ring": "accessory.ring",
    "Body Armour": "armour.chest",
    "Boots": "armour.boots",
    "Gloves": "armour.gloves",
    "Helmet": "armour.helmet",
    "Quiver": "armour.quiver",
    "Shield": "armour.towershield",
    "Targe": "armour.targe",
    "CrestShield": "armour.crestshield",
    "Focus": "armour.focus",
    "Buckler": "armour.buckler",
    "Bow": "weapon.bow",
    "Claw": "weapon.claw",
    "Dagger": "weapon.dagger",
    "One Hand Axe": "weapon.oneaxe",
    "One Hand Mace": "weapon.onemace",
    "One Hand Sword": "weapon.onesword",
    "Two Hand Axe": "weapon.twoaxe",
    "Two Hand Mace": "weapon.twomace",
    "Two Hand Sword": "weapon.twosword",
    "Sceptre": "weapon.sceptre",
    "Staff": "weapon.staff",
    "Warstaff": "weapon.warstaff",
    "Wand": "weapon.wand",
    "Crossbow": "weapon.crossbow",
    "Spear": "weapon.spear",
    "Flail": "weapon.flail",
    "Talisman": "weapon.talisman",
    "TrapTool": "weapon.trap",
}

ELEMENTAL_TOTAL = "pseudo.pseudo_total_elemental_resistance"
USES_REMAINING = "pseudo.pseudo_number_of_uses_remaining"
_RESISTANCES = {
    "#% to Fire Resistance": 1,
    "#% to Cold Resistance": 1,
    "#% to Lightning Resistance": 1,
    "#% to all Elemental Resistances": 3,
}
_SAME_AS_EXPLICIT = {"explicit", "fractured", "desecrated", "crafted"}
# Mods any tablet can roll. They matter far less than the mechanic's own.
_SHARED_TABLET_MOD = re.compile(
    r"pack size|rarity|gold|experience|effectiveness|(magic|rare) monsters|rare chests?|rogue exile"
    r"|azmeri|additional essence|summoning circle|waystones|strongbox|shrine",
    re.I,
)
# For crafting, no mod needs a higher item level, and more quality or sockets
# than this can't be added to a base. Same limits as Exiled Exchange 2.
BASE_LEVEL = 82
BASE_LEVELS = {"Wand": 81, "Staff": 81}
BASE_QUALITY = 20
TWO_SOCKETS = {
    "Body Armour", "Two Hand Axe", "Two Hand Mace", "Two Hand Sword", "Crossbow", "Bow",
    "Warstaff", "Staff", "Talisman", "TrapTool",
}  # fmt: skip
_RARELY_MATTERS = ("Light Radius", "Attribute Requirements", "Accuracy Rating")


def rarely_matters(ref: str) -> bool:
    return any(word in ref for word in _RARELY_MATTERS)


class CannotSearch(ValueError):
    """There is nothing useful to search for on this item."""


@dataclass
class Filter:
    """One row in the price check window."""

    label: str
    tag: str
    enabled: bool = False
    value: float | None = None
    minimum: float | None = None
    maximum: float | None = None
    trade_ids: list[str] = field(default_factory=list)
    prop: tuple[str, str] | None = None  # (filter group, filter name)
    sign: int = 1
    decimal: bool = False
    # Used to decide which mods to suggest.
    ref: str = ""
    tier: int | None = None
    local: bool = False
    fixed: bool = False  # not part of what makes this copy valuable
    section: str = "base"  # where it goes in the list
    better: int = 1  # -1: lower is better
    added: str = ""  # for a mod the item doesn't have: the best tier it can roll
    types: dict[str, list[str]] = field(default_factory=dict)  # trade ids for one type only
    type: str = ""  # one of those, or empty for any type
    fracture: str = ""  # "good" or "poor", for the item's own fractured mod

    @property
    def has_range(self) -> bool:
        return self.value is not None

    @property
    def searched_ids(self) -> list[str]:
        return self.types.get(self.type, self.trade_ids)

@dataclass
class SearchOptions:
    league: str
    listing: str = "securable"
    exact_base: bool = False
    craft: str = ""  # "normal" or "magic": only this base in that rarity, to craft on


def _loosen(value: float, better: int, percent: float, decimal: bool) -> float:
    """Move a value slightly in the worse direction, rounding outwards."""
    if not decimal and abs(value) < 10:
        percent = 0  # "+3 to Level" and "+2" are different items, not a close match
    places = 100 if decimal else 1
    moved = (value - better * abs(value) * percent / 100) * places
    rounded = math.floor(moved + 1e-9) if better >= 0 else math.ceil(moved - 1e-9)
    result = rounded / places
    return result if decimal else int(result)


def accept_lower(row: Filter, percent: float) -> None:
    """Widen a filter to accept rolls this much worse than the item's own."""
    if row.value is None:
        return
    if row.minimum is not None:
        row.minimum = min(row.minimum, _loosen(row.value, 1, percent, row.decimal))
    elif row.maximum is not None:
        row.maximum = max(row.maximum, _loosen(row.value, -1, percent, row.decimal))


def _merge(mods: list[Mod]) -> list[Mod]:
    """Add up mods the trade site counts as one, such as two life rolls."""
    merged: dict[tuple, Mod] = {}
    for mod in mods:
        # A fractured mod is searched by itself, so its number has to stay its own.
        group = "explicit" if mod.kind in _SAME_AS_EXPLICIT - {"fractured"} else mod.kind
        key = (tuple(mod.trade_ids), group, mod.option)
        seen = merged.get(key)
        if seen is None:
            merged[key] = Mod(**vars(mod))
        elif mod.option is None and mod.value is not None and seen.value is not None:
            flip = 1 if mod.sign == seen.sign else -1
            seen.value += flip * mod.value
            seen.low = seen.high = None
            seen.decimal = seen.decimal or mod.decimal
            shown = f"{seen.value:.2f}".rstrip("0").rstrip(".")
            plus = "+" if seen.text.startswith("+") else ""
            seen.text = plus + seen.ref.replace("#", shown, 1)
            seen.tier = min((t for t in (seen.tier, mod.tier) if t), default=None)
    return list(merged.values())


def _property(label, prop, value, percent, enabled=False, decimal=False) -> Filter:
    return Filter(
        label=label, tag="stat", enabled=enabled, value=round(value, 2),
        minimum=_loosen(value, 1, percent, decimal), prop=("equipment_filters", prop),
        decimal=decimal,
    )  # fmt: skip


def _item_numbers(item: Item, percent: float) -> list[Filter]:
    props, rows = item.props, []
    if item.category in WEAPONS and props.get("aps"):
        speed = props["aps"]
        physical = props.get("physical", 0) * speed
        elemental = props.get("elemental", 0) * speed
        total = physical + elemental + props.get("chaos", 0) * speed
        if total:
            rows.append(_property("Total DPS", "dps", total, percent, enabled=True))
        if physical and total > physical:
            rows.append(_property("Physical DPS", "pdps", physical, percent))
        if elemental and total > elemental:
            rows.append(_property("Elemental DPS", "edps", elemental, percent))
        rows.append(_property("Attacks per second", "aps", speed, percent, decimal=True))
        if props.get("crit"):
            rows.append(_property("Critical hit chance", "crit", props["crit"], percent, decimal=True))
    if item.category in ARMOUR:
        for key, prop, label in (
            ("armour", "ar", "Armour"),
            ("evasion", "ev", "Evasion"),
            ("energy_shield", "es", "Energy shield"),
            ("ward", "ward", "Runic ward"),
        ):
            if props.get(key):
                rows.append(
                    _property(label, prop, props[key], percent, enabled=item.rarity != "Unique")
                )
        if props.get("block"):
            rows.append(_property("Block chance", "block", props["block"], percent))
    if props.get("spirit"):
        rows.append(_property("Spirit", "spirit", props["spirit"], percent))
    if item.sockets and not item.is_gem:
        rows.append(_property("Rune sockets", "rune_sockets", item.sockets, 0))
    if item.category == "Map":
        for key, prop, label in (
            ("map_pack", "map_packsize", "Pack size"),
            ("map_rarity", "map_iir", "Item rarity"),
            ("map_drop", "map_bonus", "Waystone drop chance"),
        ):
            if props.get(key):
                row = _property(label, prop, props[key], percent, enabled=key == "map_pack")
                row.prop = ("map_filters", prop)
                rows.append(row)
    return rows


def _starts_enabled(item: Item, mod: Mod) -> bool:
    """Tick the mods that usually set the price; the player adjusts the rest."""
    if mod.option is not None:
        return True  # variant uniques, such as which Legacies a Mageblood has
    if item.rarity not in ("Magic", "Rare") or mod.kind not in _SAME_AS_EXPLICIT:
        return False
    if mod.local and item.category in WEAPONS | ARMOUR:
        return False  # already part of the DPS or defence numbers
    if rarely_matters(mod.ref):
        return False
    if item.category == "TowerAugment":
        return not _SHARED_TABLET_MOD.search(mod.ref)  # keep the mechanic's own mods
    if item.category == "Map":
        return False
    return mod.tier is not None and mod.tier <= 2


def _section(mod: Mod) -> str:
    if mod.kind == "implicit":
        return "implicit"
    if mod.kind in ("enchant", "rune"):
        return "enchant"
    return mod.affix or "other"


SECTIONS = ("base", "enchant", "implicit", "prefix", "suffix", "other")


def _item_order(row: Filter) -> int:
    return SECTIONS.index(row.section)


def _with_option(ids: list[str], option: int | None) -> list[str]:
    return [i if option is None else f"{i}|{option}" for i in ids]


def build_filters(item: Item, percent: float = 10) -> list[Filter]:
    rows = _item_numbers(item, percent)
    mods = _merge(item.mods)

    # Total elemental resistance finds far more comparable items than
    # asking for the exact same fire/cold/lightning split.
    resistances = [m for m in mods if m.ref in _RESISTANCES and m.value and m.sign > 0]
    use_total = item.rarity in ("Magic", "Rare") and len(resistances) > 1
    if use_total:
        total = sum(m.value * _RESISTANCES[m.ref] for m in resistances)
        rows.append(
            Filter(
                label="Total elemental resistance", tag="total", enabled=True, value=total,
                minimum=_loosen(total, 1, percent, False), trade_ids=[ELEMENTAL_TOTAL],
                ref="#% total Elemental Resistance", section="other",
            )  # fmt: skip
        )

    for mod in mods:
        types = {}
        if item.rarity in ("Magic", "Rare"):
            types = {kind: _with_option(ids, mod.option) for kind, ids in mod.types.items()}
        row = Filter(
            label=mod.text.replace("\n", " "),
            tag=f"{mod.kind} T{mod.tier}" if mod.tier else mod.kind,
            enabled=_starts_enabled(item, mod) and not (use_total and mod in resistances),
            trade_ids=_with_option(mod.trade_ids, mod.option),
            types=types,
            type=mod.kind if mod.kind == "fractured" and mod.kind in types else "",
            sign=mod.sign,
            decimal=mod.decimal,
            ref=mod.ref,
            tier=mod.tier,
            local=mod.local,
            section=_section(mod),
            better=mod.better,
            fixed=mod.kind not in _SAME_AS_EXPLICIT or mod.option is not None,
        )
        if mod.option is None and mod.value is not None:
            row.value = mod.value
            fixed = item.rarity == "Unique" and mod.low == mod.high
            limit = _loosen(mod.value, mod.better, 0 if fixed else percent, mod.decimal)
            if mod.better >= 0:
                row.minimum = limit
            else:
                row.maximum = limit
        if row.type and row.tier and item.category not in ("Map", "TowerAugment"):
            # A good one sets the price, whoever it's for, even when it's also in a total or the DPS.
            row.enabled = row.tier <= 2 and not rarely_matters(row.ref)
            row.fracture = "good" if row.enabled else "poor"
        rows.append(row)

    if item.uses is not None:
        rows.append(
            Filter(
                label="Uses remaining", tag="tablet", enabled=item.rarity != "Unique",
                value=item.uses, minimum=item.uses, trade_ids=[USES_REMAINING],
            )  # fmt: skip
        )
    if item.item_level and item.rarity in ("Normal", "Magic", "Rare"):
        rows.append(
            Filter(
                label="Item level", tag="item", enabled=item.rarity == "Normal",
                value=item.item_level, minimum=item.item_level, prop=("type_filters", "ilvl"),
            )  # fmt: skip
        )
    rows.sort(key=_item_order)  # stable, so mods keep their order on the item
    if item.is_gem:
        if item.gem_level:
            rows.append(
                Filter(
                    label="Gem level", tag="gem", enabled=True, value=item.gem_level,
                    minimum=item.gem_level, prop=("misc_filters", "gem_level"),
                )  # fmt: skip
            )
        if item.quality:
            rows.append(
                Filter(
                    label="Quality", tag="gem", enabled=True, value=item.quality,
                    minimum=item.quality, prop=("type_filters", "quality"),
                )  # fmt: skip
            )
    return rows


def can_search_base(item: Item) -> bool:
    """Whether a white one of this base is something to craft on in its place."""
    return (
        item.known
        and item.rarity in ("Normal", "Magic", "Rare")
        and item.category in CATEGORY_IDS
        and not item.flags & {"corrupted", "mirrored", "sanctified"}
    )


def build_base_filters(item: Item) -> list[Filter]:
    """What sets the price of a white base: item level, and unusual quality or sockets."""
    rows = []

    def add(label: str, value: int, least: int, enabled: bool, prop: tuple[str, str]) -> None:
        rows.append(Filter(label=label, tag="item", enabled=enabled, value=value, minimum=least, prop=prop))

    if item.item_level:
        most = BASE_LEVELS.get(item.category, BASE_LEVEL)
        add("Item level", item.item_level, min(item.item_level, most), True, ("type_filters", "ilvl"))
    if item.category in WEAPONS | ARMOUR:
        if item.quality:
            add("Quality", item.quality, item.quality, item.quality > BASE_QUALITY, ("type_filters", "quality"))
        if item.sockets:
            usual = 2 if item.category in TWO_SOCKETS else 1
            add("Rune sockets", item.sockets, item.sockets, item.sockets > usual, ("equipment_filters", "rune_sockets"))
    return rows


def without_fractured(rows: list[Filter]) -> list[Filter]:
    """Only rares have fractured mods, so there's nothing to find among the blue ones."""
    for row in rows:
        row.types.pop("fractured", None)
        if row.type == "fractured":
            row.type = ""
    return rows


def can_search_magic(item: Item) -> bool:
    return can_search_base(item) and item.rarity == "Magic" and not item.unidentified


def build_magic_filters(item: Item, percent: float = 10) -> list[Filter]:
    """A blue one of this base: the same, plus its one or two mods. The good ones are ticked."""
    mods = [row for row in build_filters(item, percent) if row.section in ("prefix", "suffix", "other")]
    mods = [row for row in mods if row.tag != "total" and not row.fixed]
    for row in mods:
        # Local mods count here, because there's no DPS or defence number beside them.
        good = row.tier is None or row.tier <= 2
        row.enabled = good and not rarely_matters(row.ref)
    without_fractured(mods)
    return build_base_filters(item) + sorted(mods, key=_item_order)


@lru_cache(maxsize=1)
def _rolls() -> dict:
    return json.loads((DATA_DIR / "rolls.json").read_text("utf-8"))


def _number(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


def can_add(item: Item, rows: list[Filter], side: str) -> list[Filter]:
    """Prefixes or suffixes this base can have, without the ones already listed."""
    if item.rarity not in ("Magic", "Rare") or item.unidentified or item.base not in _rolls()["bases"]:
        return []
    listed = {row.ref for row in rows}
    found = []
    for index in _rolls()["pools"][_rolls()["bases"][item.base]][side]:
        kind, text = _rolls()["mods"][index][0], _rolls()["mods"][index][1:]
        mod = match_mod(text, "desecrated" if kind == "d" else "explicit", item)
        if mod is None or mod.ref in listed:
            continue
        best = ""
        if mod.value is not None:
            low, high = _number(mod.low), _number(mod.high)
            best = low if low == high else f"{low} to {high}"
        found.append(
            Filter(
                label=re.sub(r"\d+(\.\d+)?(\([^)]*\))?", "#", text).replace("\n", " "),
                tag="desecrated" if kind == "d" else "explicit", enabled=True, value=mod.value,
                trade_ids=mod.trade_ids, sign=mod.sign, decimal=mod.decimal, ref=mod.ref,
                fixed=True, section=side, better=mod.better, added=best or "any", types=mod.types,
            )  # fmt: skip
        )
    return sorted(found, key=lambda row: re.sub(r"[^a-z]", "", row.label.lower()))


def can_search_category(item: Item) -> bool:
    return not item.unidentified and item.rarity in ("Magic", "Rare") and item.category in CATEGORY_IDS


def is_bulk(item: Item) -> bool:
    """Currency-like items trade on the in-game exchange, not the trade site."""
    return bool(item.trade_tag) and item.rarity not in ("Magic", "Rare", "Unique")


def _bounds(row: Filter) -> dict:
    low, high = row.minimum, row.maximum
    if row.sign < 0:
        low, high = (None if high is None else -high), (None if low is None else -low)
    return {k: v for k, v in (("min", low), ("max", high)) if v is not None}


def build_query(item: Item, rows: list[Filter], options: SearchOptions) -> dict:
    if not item.known:
        raise CannotSearch(f"{item.name} isn't in the item data. It may need an update.")
    query: dict = {"status": {"option": options.listing}, "stats": [], "filters": {}}

    def put(group: str, name: str, value) -> None:
        query["filters"].setdefault(group, {"filters": {}})["filters"][name] = value

    if item.rarity == "Unique":
        if item.unidentified:
            put("type_filters", "rarity", {"option": "unique"})
        else:
            query["name"] = item.name
        query["type"] = item.base
    elif can_search_category(item) and not (options.exact_base or options.craft):
        put("type_filters", "category", {"option": CATEGORY_IDS[item.category]})
    else:
        query["type"] = item.base

    if item.unidentified and not options.craft:
        put("misc_filters", "identified", {"option": "false"})
    if item.rarity in ("Normal", "Magic", "Rare"):
        put("type_filters", "rarity", {"option": options.craft or "nonunique"})
        for flag in ("mirrored", "sanctified"):
            if flag not in item.flags:
                put("misc_filters", flag, {"option": "false"})
    if "corrupted" not in item.flags and not item.is_gem:
        put("misc_filters", "corrupted", {"option": "false"})

    every: list[dict] = []
    groups: list[dict] = []
    for row in rows:
        if not row.enabled:
            continue
        bounds = _bounds(row)
        if row.prop:
            if bounds:
                put(*row.prop, bounds)
            continue
        entries = [{"id": i, "value": bounds} if bounds else {"id": i} for i in row.searched_ids]
        if len(entries) == 1:
            every += entries
        else:
            groups.append({"type": "count", "value": {"min": 1}, "filters": entries})
    query["stats"] = [{"type": "and", "filters": every}, *groups]
    return {"query": query, "sort": {"price": "asc"}}


def search_url(item: Item, rows: list[Filter], options: SearchOptions) -> str:
    league = urllib.parse.quote(options.league, safe="")
    body = build_query(item, rows, options)
    text = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
    return f"{TRADE_URL}/search/poe2/{league}?q={urllib.parse.quote(text, safe='')}"
