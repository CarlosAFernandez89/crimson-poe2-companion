"""Turn the text the game copies for an item into structured data.

The mod matching rules follow Exiled Exchange 2 / Awakened PoE Trade (MIT).
Works with both the normal copy (Ctrl+C) and the detailed one (Ctrl+Alt+C);
the detailed one adds mod tiers and roll ranges.
"""

from __future__ import annotations

import itertools
import json
import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"

WEAPONS = {
    "Sceptre", "Wand", "One Hand Axe", "One Hand Mace", "One Hand Sword", "Claw",
    "Dagger", "Rune Dagger", "Spear", "Flail", "Two Hand Axe", "Two Hand Mace",
    "Two Hand Sword", "Warstaff", "Talisman", "Bow", "Crossbow", "TrapTool",
    "Staff", "Fishing Rod",
}  # fmt: skip
ARMOUR = {
    "Body Armour", "Boots", "Gloves", "Helmet", "Focus", "Buckler", "Shield",
    "Targe", "CrestShield",
}  # fmt: skip

LINE_SUFFIXES = {
    " (implicit)": "implicit",
    " (enchant)": "enchant",
    " (rune)": "rune",
    " (added rune)": "rune",
    " (fractured)": "fractured",
    " (desecrated)": "desecrated",
    " (crafted)": "crafted",
}
UNSCALABLE = " \u2014 Unscalable Value"
FLAGS = {
    "Corrupted": "corrupted",
    "Twice Corrupted": "twice corrupted",
    "Mirrored": "mirrored",
    "Sanctified": "sanctified",
    "Fractured Item": "fractured",
}


class NotAnItem(ValueError):
    """The text is not a PoE 2 item copied from an English game client."""


@dataclass
class Mod:
    text: str  # as shown on the item, without roll ranges
    ref: str
    kind: str  # explicit, implicit, enchant, rune, ...
    trade_ids: list[str]
    value: float | None = None  # as shown on the item (always the visible sign)
    low: float | None = None  # possible roll range, when the copy includes it
    high: float | None = None
    sign: int = 1  # multiply a shown value by this to get the trade value
    better: int = 1  # 1: higher is better, -1: lower is better, 0: neither
    option: int | None = None
    decimal: bool = False
    local: bool = False  # already counted in the weapon or armour numbers
    tier: int | None = None
    affix: str | None = None  # prefix / suffix
    types: dict[str, list[str]] = field(default_factory=dict)  # trade ids for one type only


@dataclass
class Item:
    name: str
    base: str
    rarity: str
    item_class: str
    category: str | None = None
    trade_tag: str | None = None
    is_gem: bool = False
    known: bool = True  # the base or unique name is in our data
    item_level: int | None = None
    gem_level: int | None = None
    quality: int | None = None
    stack: int = 1
    sockets: int = 0
    unidentified: bool = False
    flags: set[str] = field(default_factory=set)
    props: dict[str, float] = field(default_factory=dict)
    uses: int | None = None
    counts: dict[str, int] = field(default_factory=dict)  # mods of each kind, from a detailed copy
    price: tuple[float, str] | None = None  # (amount, currency) when listed
    mods: list[Mod] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ data


class GameData:
    def __init__(self, folder: Path = DATA_DIR):
        self.bases: dict[str, dict] = {}
        self.uniques: dict[str, list[dict]] = {}
        self.gems: dict[str, dict] = {}
        for item in json.loads((folder / "items.json").read_text("utf-8")):
            if item["ns"] == "UNIQUE":
                self.uniques.setdefault(item["name"], []).append(item)
            elif item["ns"] == "GEM":
                self.gems.setdefault(item["name"], item)
            else:
                self.bases.setdefault(item["name"], item)
        self.stats: dict[str, dict] = {}
        for entry in json.loads((folder / "stats.json").read_text("utf-8")):
            for stat in entry.get("stats") or [entry]:
                for matcher in stat["matchers"]:
                    self.stats.setdefault(matcher["string"], entry)
                    if matcher.get("advanced"):
                        self.stats.setdefault(matcher["advanced"], entry)


@lru_cache(maxsize=1)
def game_data() -> GameData:
    return GameData()


# --------------------------------------------------------- mod matching

_NUMBER = re.compile(
    r"((?<![\d)])[+-]?\d+(?:\.\d+)?)(?:\((.[^)-]*)(?:-([^)]+))?\))?"
)


def _float(text: str | None) -> float | None:
    try:
        return float(text)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


@dataclass
class _Roll:
    value: float
    text: str
    decimal: bool
    low: float | None
    high: float | None


def _candidates(text: str):
    """Yield (text with # for numbers, the rolls replaced), likeliest first."""
    rolls: list[_Roll] = []

    def capture(match: re.Match) -> str:
        shown, low, high = match.groups()
        if low is not None and high is None:
            high = low
        roll = _Roll(
            float(shown), shown, "." in shown + (low or "") + (high or ""),
            _float(low), _float(high),
        )  # fmt: skip
        rolls.append(roll)
        if low is not None and (roll.low is None or roll.high is None):
            roll.low = roll.high = None
            return f"#({low}-{high})"
        return "#"

    clean = text.replace("()", "").replace("(...)", "")
    template = _NUMBER.sub(capture, clean)
    if len(rolls) <= 4:
        for keep_count in range(len(rolls) + 1):
            for keep in itertools.combinations(range(len(rolls)), keep_count):
                index = itertools.count()

                def fill(_match, keep=keep, index=index):
                    position = next(index)
                    return rolls[position].text if position in keep else "#"

                yield (
                    re.sub("#", fill, template),
                    [roll for i, roll in enumerate(rolls) if i not in keep],
                )
    yield text, []


def _category_matches(category: str | None, expected) -> bool:
    if category is None or not isinstance(expected, str):
        return False
    if expected == "WEAPON":
        return category in WEAPONS
    if expected == "ARMOUR":
        return category in ARMOUR
    return expected == category


def _ids(stat: dict) -> dict:
    return stat["trade"].get("ids") or {}


def _has_text(stat: dict, text: str) -> bool:
    return any(text in (m["string"], m.get("advanced")) for m in stat["matchers"])


def _resolve(entry: dict, text: str, kind: str, item: Item) -> tuple[dict, list[str]] | None:
    """Pick the right stat when several share the same wording."""
    if "stats" not in entry:
        ids = _ids(entry).get(kind)
        return (entry, ids) if ids else None

    rule = entry["resolve"]
    options = [
        (stat, test)
        for stat, test in itertools.zip_longest(entry["stats"], rule.get("test") or [])
        if stat and kind in _ids(stat)
    ]
    if len(options) == 1:
        stat = options[0][0]
        return (stat, _ids(stat)[kind]) if _has_text(stat, text) else None
    if not options:
        return None

    strategy = rule["strat"]
    if strategy == "trivial-merge":
        found = [stat for stat, _ in options if _has_text(stat, text)]
        ids = list(dict.fromkeys(i for stat in found for i in _ids(stat)[kind]))
        return (found[0], ids) if found else None

    if strategy == "with-ref":
        exact = [stat for stat, test in options if test and test == item.name]
    elif strategy == "only-type":
        exact = [
            stat
            for stat, test in options
            if isinstance(test, dict) and _category_matches(item.category, test.get(kind))
        ]
    else:
        exact = [stat for stat, test in options if _category_matches(item.category, test)]
        if not exact and strategy == "select":
            exact = [stat for stat, test in options if test and test == item.rarity]
    for stat in exact or [stat for stat, test in options if test is None]:
        if _has_text(stat, text):
            return stat, _ids(stat)[kind]
    return None


MOD_TYPES = ("fractured", "crafted", "desecrated")


def _type_ids(entry: dict, template: str, item: Item, ids: list[str]) -> dict[str, list[str]]:
    """The same mod, but only as fractured and so on, where the trade site has that."""
    same = {i.partition(".")[2] for i in ids}
    found = {}
    for kind in MOD_TYPES:
        resolved = _resolve(entry, template, kind, item)
        # Another stat can share the wording, such as a local one.
        if resolved and resolved[1] != ids and {i.partition(".")[2] for i in resolved[1]} <= same:
            found[kind] = resolved[1]
    return found


def match_mod(text: str, kind: str, item: Item, increase: float = 0) -> Mod | None:
    unscalable = text.endswith(UNSCALABLE)
    if unscalable:
        text = text[: -len(UNSCALABLE)]
    # The trade site's "explicit" filters also cover fractured, desecrated and
    # crafted mods, so prefer them and fall back to the special kind.
    kinds = ["explicit", kind] if kind in MOD_TYPES else [kind]

    for template, rolls in _candidates(text):
        entry = game_data().stats.get(template)
        if not entry:
            continue
        resolved = next(filter(None, (_resolve(entry, template, k, item) for k in kinds)), None)
        if not resolved:
            continue
        stat, ids = resolved
        matcher = next(
            m for m in stat["matchers"] if template in (m["string"], m.get("advanced"))
        )
        mod = Mod(
            text=re.sub(r"(?<=\d)\([^)]*\)", "", text).replace("(...)", ""),
            ref=stat["ref"],
            kind=kind,
            trade_ids=ids,
            sign=(-1 if matcher.get("negate") else 1)
            * (-1 if stat["trade"].get("inverted") else 1),
            better=stat.get("better", 1) * (-1 if matcher.get("negate") else 1),
            decimal=bool(stat.get("dp")) or any(roll.decimal for roll in rolls),
            local=str(stat.get("id", "")).startswith("local_"),
            types=_type_ids(entry, template, item, ids) if kind in ("explicit", *MOD_TYPES) else {},
        )
        if stat["trade"].get("option"):
            mod.option = matcher.get("value")
            if mod.option is None:
                continue
            return mod
        if rolls:
            values = [roll.value for roll in rolls]
            lows = [roll.value if roll.low is None else min(roll.low, roll.high) for roll in rolls]
            highs = [roll.value if roll.high is None else max(roll.low, roll.high) for roll in rolls]
            numbers = [sum(n) / len(n) for n in (values, lows, highs)]
            if increase and not unscalable:
                places = 100 if mod.decimal else 1
                numbers = [
                    math.trunc(n * (1 + increase / 100) * places + 1e-9) / places for n in numbers
                ]
            mod.value = numbers[0]
            mod.low = min(numbers[0], numbers[1])
            mod.high = max(numbers[0], numbers[2])
        elif matcher.get("value") is not None:
            mod.value = mod.low = mod.high = float(matcher["value"])
        return mod
    return None


# -------------------------------------------------------------- sections

_HEADER_TYPE = re.compile(r'^([^"]+?)(?:\s+"([^"]*)")?(?:\s*\(Tier: (\d+)\))?(?:\s*\(Rank: \d+\))?$')


def _strip_suffix(line: str) -> str:
    """Drop endings such as ' (rune)' that say where a mod came from."""
    return next((line[: -len(s)] for s in LINE_SUFFIXES if line.endswith(s)), line)


def _parse_header(line: str) -> tuple[str, str | None, int | None, float]:
    """'{ Prefix Modifier "Icy" (Tier: 8) - ... }' -> kind, affix, tier, increase."""
    parts = [part.strip() for part in line[1:-1].split("\u2014")]
    match = _HEADER_TYPE.match(parts[0])
    label, tier = (match.group(1), match.group(3)) if match else (parts[0], None)
    kind = "explicit"
    for word in ("Fractured", "Desecrated", "Crafted"):
        if label.startswith(word):
            label = label[len(word):].strip()
            kind = word.lower() if kind == "explicit" else kind
    if label in ("Implicit Modifier",):
        kind = "implicit"
    elif label in ("Enhancement", "Corruption Enhancement"):
        kind = "enchant"
    affix = {"Prefix Modifier": "prefix", "Suffix Modifier": "suffix"}.get(label)
    increase = 0.0
    for part in parts[1:]:
        found = re.fullmatch(r"([\d.]+)% Increased", part)
        if found:
            increase = float(found.group(1))
    return kind, affix, int(tier) if tier else None, increase


def _match_lines(lines, kind, item, affix=None, tier=None, increase=0.0):
    """Match one block of lines. Some mods span several lines."""
    mods, unmatched = [], []
    start, in_reminder = 0, False
    while start < len(lines):
        line = lines[start].strip()
        if in_reminder or line.startswith("("):
            in_reminder = not line.endswith(")")
            start += 1
            continue
        for end in range(start + 1, len(lines) + 1):
            mod = match_mod("\n".join(lines[start:end]), kind, item, increase)
            if mod:
                mod.affix, mod.tier = affix, tier
                mods.append(mod)
                start = end
                break
        else:
            unmatched.append(line)
            start += 1
    return mods, unmatched


def _parse_mod_section(lines: list[str], item: Item, detailed: bool) -> None:
    if lines[0].startswith("{") and lines[0].endswith("}"):
        blocks: list[tuple[str, list[str]]] = []
        for line in lines:
            if line.startswith("{") and line.endswith("}"):
                blocks.append((line, []))
            else:
                blocks[-1][1].append(line)
        for header, body in blocks:
            kind, affix, tier, increase = _parse_header(header)
            names = {kind, affix, "affix", f"{kind} {affix}"} if affix else {kind}
            for name in names - {"explicit"}:
                item.counts[name] = item.counts.get(name, 0) + 1
            body = [_strip_suffix(line) for line in body]
            mods, unmatched = _match_lines(body, kind, item, affix, tier, increase)
            item.mods += mods
            item.unknown += [line for line in unmatched if "uses remaining" not in line]
        return

    found: list[Mod] = []
    missed: list[str] = []
    marked = False
    for kind, group in itertools.groupby(
        lines, key=lambda l: next((k for s, k in LINE_SUFFIXES.items() if l.endswith(s)), None)
    ):
        body = list(group)
        if kind:
            marked = True
            body = [_strip_suffix(line) for line in body]
        elif detailed:
            continue  # flavour text or usage notes
        mods, unmatched = _match_lines(body, kind or "explicit", item)
        found += mods
        missed += unmatched
    item.mods += found
    if found or marked:
        item.unknown += [line for line in missed if "uses remaining" not in line]


_PROPERTY = re.compile(r"^([A-Z][A-Za-z ]+): (.+)$")
_PLAIN_PROPS = {
    "Armour": "armour",
    "Evasion Rating": "evasion",
    "Energy Shield": "energy_shield",
    "Runic Ward": "ward",
    "Block chance": "block",
    "Critical Hit Chance": "crit",
    "Attacks per Second": "aps",
    "Reload Time": "reload",
    "Spirit": "spirit",
    "Revives Available": "revives",
    "Item Rarity": "map_rarity",
    "Pack Size": "map_pack",
    "Waystone Drop Chance": "map_drop",
}
_DAMAGE = {
    "Physical Damage": "physical",
    "Elemental Damage": "elemental",
    "Fire Damage": "elemental",
    "Cold Damage": "elemental",
    "Lightning Damage": "elemental",
    "Chaos Damage": "chaos",
}


def _first_number(text: str) -> float | None:
    match = re.search(r"-?\d[\d,]*(?:\.\d+)?", text)
    return float(match.group().replace(",", "")) if match else None


def _parse_properties(lines: list[str], item: Item) -> bool:
    """Read 'Name: value' lines. Returns True if the section held any."""
    seen = False
    for line in lines:
        match = _PROPERTY.match(line)
        if not match:
            if re.match(r"^(Lasts|Consumes|Currently has|Recovers) .*\d", line):
                seen = True
            elif line.startswith("Requires:") or line == "Requirements:":
                seen = True
            continue
        key, value = match.groups()
        number = _first_number(value)
        seen = True
        if key == "Item Level":
            item.item_level = int(number or 0)
        elif key == "Quality":
            item.quality = int(number or 0)
        elif key == "Level" and item.is_gem:
            item.gem_level = int(number or 0)
        elif key == "Stack Size":
            item.stack = int(number or 1)
        elif key == "Sockets":
            item.sockets = len(value.split())
        elif key in _DAMAGE:
            total = sum(
                (float(low) + float(high)) / 2
                for low, high in re.findall(r"(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)", value.replace(",", ""))
            )
            name = _DAMAGE[key]
            item.props[name] = item.props.get(name, 0) + total
        elif key in _PLAIN_PROPS and number is not None:
            item.props[_PLAIN_PROPS[key]] = number
    return seen


def _identify(item: Item, names: list[str], data: GameData) -> None:
    """Work out the base type and category from the name lines."""

    def strip(name: str) -> str:
        return re.sub(r"^(Superior|Exceptional) ", "", name)

    item.name = strip(names[0])
    item.base = strip(names[-1])
    found: dict | None = None
    if item.rarity == "Unique" and len(names) > 1:
        variants = data.uniques.get(item.name, [])
        found = next((u for u in variants if u.get("base") == item.base), None)
        item.known = found is not None
        base = data.bases.get(item.base)
        item.category = base.get("category") if base else None
        return
    if item.is_gem:
        found = data.gems.get(item.base)
    else:
        found = data.bases.get(item.base)
        if not found and item.rarity == "Magic":
            words = item.base.split(" ")
            for size in range(len(words) - 1, 0, -1):
                for start in range(len(words) - size + 1):
                    name = " ".join(words[start : start + size])
                    if (data.bases.get(name) or {}).get("category"):
                        found = data.bases[name]
                        item.base = name
                        break
                if found:
                    break
    item.known = found is not None
    if found:
        item.category = found.get("category")
        item.trade_tag = found.get("tag")


def split_items(text: str) -> list[str]:
    """Split several copied items pasted one after another."""
    parts = re.split(r"(?m)^(?=Item Class: )", text)
    return [part for part in parts if part.strip()]


def parse_item(text: str) -> Item:
    lines = [line.rstrip() for line in text.replace("\u200b", "").splitlines()]
    sections: list[list[str]] = [[]]
    for line in lines:
        if line == "--------":
            sections.append([])
        elif line:
            sections[-1].append(line)
    sections = [section for section in sections if section]
    if not sections or not any(line.startswith("Rarity: ") for line in sections[0][:2]):
        raise NotAnItem("That isn't a PoE 2 item copied from an English game client.")
    # "You cannot use this item..." splits the title from the name.
    if len(sections) > 1 and any(line.startswith("You cannot use") for line in sections[0]):
        kept = [line for line in sections[0] if not line.startswith("You cannot use")]
        sections = [kept + sections[1], *sections[2:]]

    item_class = rarity = ""
    names = []
    for line in sections[0]:
        if line.startswith("Item Class: "):
            item_class = line.removeprefix("Item Class: ")
        elif line.startswith("Rarity: "):
            rarity = line.removeprefix("Rarity: ")
        else:
            names.append(line)
    if not names:
        raise NotAnItem("The copied text has no item name.")

    item = Item(names[0], names[-1], rarity, item_class, is_gem=rarity == "Gem")
    body = sections[1:]
    item.unidentified = any(re.match(r"^Unidentified\b", s[0]) for s in body)
    _identify(item, names, game_data())

    uses = re.search(r"^(\d+)(?:\([^)]*\))? uses? remaining", "\n".join(lines), re.M)
    item.uses = int(uses.group(1)) if uses else None
    note = re.search(r"^Note: ~(?:b/o|price) ([\d.]+)(?:/[\d.]+)? ([a-z-]+)", "\n".join(lines), re.M)
    if note and _float(note.group(1)):
        item.price = float(note.group(1)), note.group(2)
    detailed = any(line.startswith("{ ") for section in body for line in section)

    for section in body:
        if section[0] in FLAGS:
            item.flags.add(FLAGS[section[0]])
            if section[0] == "Twice Corrupted":
                item.flags.add("corrupted")
        elif re.match(r"^(Unidentified|Grants Skill: |Note: )", section[0]):
            continue
        elif section[0].startswith("{") or not _parse_properties(section, item):
            if not item.is_gem:
                _parse_mod_section(section, item, detailed)
    return item
