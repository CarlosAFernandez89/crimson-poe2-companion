"""The trade site's own filters, for the More filters panel.

The names on the right of each line are the site's. The app only puts them in the link.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .itemparser import ARMOUR, WEAPONS, Item
from .trade import CATEGORY_IDS, LISTING_TYPES

YES_NO = {"": "Any", "true": "Yes", "false": "No"}
# What a price is given in. The site turns other currencies into exalted for the first one,
# with rates that can be days old.
CURRENCIES = {
    "": "Any currency",
    "exalted_chaos_divine": "Exalted, chaos or divine",
    "exalted_divine": "Exalted or divine",
    "divine": "Divine Orb",
    "chaos": "Chaos Orb",
    "exalted": "Exalted Orb",
    "annul": "Orb of Annulment",
    "regal": "Regal Orb",
    "vaal": "Vaal Orb",
    "alch": "Orb of Alchemy",
    "aug": "Orb of Augmentation",
    "transmute": "Orb of Transmutation",
    "mirror": "Mirror of Kalandra",
}


@dataclass(frozen=True)
class SiteFilter:
    label: str
    group: str  # the site's group and name for it
    name: str
    kind: str = "range"  # range, choice, switch or text
    choices: dict[str, str] = field(default_factory=dict, hash=False)
    on: str = ""  # what its tag says for yes, when "label" isn't enough
    off: str = ""  # and for no

    @property
    def key(self) -> tuple[str, str]:
        return self.group, self.name


def _state(label: str, name: str, on: str = "", off: str = "") -> SiteFilter:
    return SiteFilter(label, "misc_filters", name, "choice", YES_NO, on or label, off or f"Not {label.lower()}")


STATE = [
    _state("Fractured", "fractured_item"),
    _state("Crafted", "crafted"),
    _state("Desecrated", "desecrated"),
    _state("Unrevealed mods", "veiled", "Has unrevealed mods", "No unrevealed mods"),
    _state("Mirrored", "mirrored"),
    _state("Sanctified", "sanctified"),
    _state("Twice corrupted", "twice_corrupted"),
    _state("Identified", "identified", off="Unidentified"),
    SiteFilter("Unidentified tier", "misc_filters", "unidentified_tier"),
    _state("Foreseeing", "foreseeing"),
]
RARITY = SiteFilter("Rarity", "type_filters", "rarity", "choice", {
    "": "Any but unique", "normal": "Normal", "magic": "Magic", "rare": "Rare",
})  # fmt: skip
QUALITY = SiteFilter("Quality", "type_filters", "quality")
LEVEL = SiteFilter("Item level", "type_filters", "ilvl")
SOCKETS = [
    SiteFilter("Rune sockets", "equipment_filters", "rune_sockets"),
    SiteFilter("All augment sockets", "equipment_filters", "total_augment_sockets"),
]
DEFENCES = [
    SiteFilter("Armour", "equipment_filters", "ar"),
    SiteFilter("Evasion", "equipment_filters", "ev"),
    SiteFilter("Energy shield", "equipment_filters", "es"),
    SiteFilter("Runic ward", "equipment_filters", "ward"),
    SiteFilter("Block chance", "equipment_filters", "block"),
]
WEAPON = [
    SiteFilter("Damage", "equipment_filters", "damage"),
    SiteFilter("Total DPS", "equipment_filters", "dps"),
    SiteFilter("Physical DPS", "equipment_filters", "pdps"),
    SiteFilter("Elemental DPS", "equipment_filters", "edps"),
    SiteFilter("Attacks per second", "equipment_filters", "aps"),
    SiteFilter("Critical hit chance", "equipment_filters", "crit"),
    SiteFilter("Reload time", "equipment_filters", "reload_time"),
]
SPIRIT = SiteFilter("Spirit", "equipment_filters", "spirit")
NEEDS = [
    SiteFilter("Level needed", "req_filters", "lvl"),
    SiteFilter("Strength needed", "req_filters", "str"),
    SiteFilter("Dexterity needed", "req_filters", "dex"),
    SiteFilter("Intelligence needed", "req_filters", "int"),
]
STATUS = SiteFilter("How it's sold", "", "status", "choice", {ident: name for name, ident in LISTING_TYPES.items()})
LISTING = [
    STATUS,
    SiteFilter("Listed", "trade_filters", "indexed", "choice", {
        "": "Any time", "1hour": "In the last hour", "3hours": "In the last 3 hours",
        "12hours": "In the last 12 hours", "1day": "In the last day", "3days": "In the last 3 days",
        "1week": "In the last week", "2weeks": "In the last 2 weeks", "1month": "In the last month",
        "2months": "In the last 2 months",
    }),
    SiteFilter("One listing per seller", "trade_filters", "collapse", "switch"),
    SiteFilter("Sale type", "trade_filters", "sale_type", "choice", {
        "": "With a price", "priced_with_info": "Price with a note", "unpriced": "Without a price", "any": "Any",
    }),
    SiteFilter("Gold fee", "trade_filters", "fee"),
    SiteFilter("Seller", "trade_filters", "account", "text"),
]  # fmt: skip
MAPS = [
    SiteFilter("Waystone tier", "map_filters", "map_tier"),
    SiteFilter("Revives", "map_filters", "map_revives"),
    SiteFilter("Pack size", "map_filters", "map_packsize"),
    SiteFilter("Magic monsters", "map_filters", "map_magic_monsters"),
    SiteFilter("Rare monsters", "map_filters", "map_rare_monsters"),
    SiteFilter("Waystone drop chance", "map_filters", "map_bonus"),
    SiteFilter("Item rarity", "map_filters", "map_iir"),
]
GEMS = [
    SiteFilter("Gem level", "misc_filters", "gem_level"),
    SiteFilter("Gem sockets", "misc_filters", "gem_sockets"),
]
OTHER = [
    SiteFilter("Area level", "misc_filters", "area_level"),
    SiteFilter("Stack size", "misc_filters", "stack_size"),
    SiteFilter("Barya sacred water", "misc_filters", "sanctum_gold"),
]
CORRUPTED = _state("Corrupted", "corrupted")  # has its own place in the main window

EVERY = [*STATE, RARITY, QUALITY, LEVEL, *SOCKETS, *DEFENCES, *WEAPON, SPIRIT, *NEEDS, *LISTING, *MAPS, *GEMS, *OTHER]
BY_KEY = {one.key: one for one in [*EVERY, CORRUPTED]}


def groups_for(item: Item, listed: set[tuple[str, str]]) -> list[tuple[str, list[SiteFilter]]]:
    """The panel's groups. Leaves out what the main window already lists for this item."""
    unique = item.rarity == "Unique"
    about = [QUALITY, LEVEL] if unique else [RARITY, QUALITY, LEVEL]
    fits: list[SiteFilter] = []
    others = [*MAPS, *GEMS, *OTHER]
    gear: list[SiteFilter] = [*SOCKETS, *DEFENCES, *WEAPON, SPIRIT]
    if item.category == "Map":
        fits, others = MAPS, [*GEMS, *OTHER]
    elif item.is_gem:
        fits, others = GEMS, [*MAPS, *OTHER]
    elif item.category in ARMOUR:
        fits = [*SOCKETS, *DEFENCES, SPIRIT]
    elif item.category in WEAPONS:
        fits = [*SOCKETS, *WEAPON, SPIRIT]
    elif item.category in CATEGORY_IDS:
        fits = [SOCKETS[1]]
    others = [one for one in gear if one not in fits] + others
    found = [
        ("State", STATE), ("Item", about), ("Numbers and sockets", fits), ("Requirements", NEEDS),
        ("Listing", LISTING), ("Filters for other items", others),
    ]  # fmt: skip
    left = [(title, [one for one in rows if one.key not in listed]) for title, rows in found]
    return [(title, rows) for title, rows in left if rows]


def span(low: float | None, high: float | None) -> dict:
    return {name: value for name, value in (("min", low), ("max", high)) if value is not None}


def describe(one: SiteFilter, value: dict) -> str:
    """What its tag says, such as 'Quality 20+' or 'Not mirrored'."""
    if one.kind == "switch":
        return one.label
    if one.kind == "text":
        return f"{one.label}: {value['input']}"
    if one.kind == "choice":
        if one.choices is YES_NO:
            return one.on if value["option"] == "true" else one.off
        return f"{one.label}: {one.choices.get(value['option'], value['option']).lower()}"
    low, high = value.get("min"), value.get("max")
    if high is None:
        return f"{one.label} {low}+"
    if low is None:
        return f"{one.label} up to {high}"
    return f"{one.label} {low}" if low == high else f"{one.label} {low} to {high}"
