"""Refresh the item and mod data after a game patch.

Usage:  python tools/update_data.py            (downloads from GitHub)
        python tools/update_data.py <folder>   (reads a local copy)

The data comes from Exiled Exchange 2 and RePoE (MIT, see data/THIRD_PARTY.md).
Fields we don't use are dropped to keep the files small. The item pictures aren't
included, only where GGG publishes them.
"""

import json
import re
import sys
import urllib.request
from pathlib import Path

SOURCE = (
    "https://raw.githubusercontent.com/Kvan7/Exiled-Exchange-2/"
    "master/renderer/public/data/en/"
)
# Links the exchange feed's ids to item names.
BASE_ITEMS = "https://raw.githubusercontent.com/repoe-fork/poe2/master/data/base_items.json"
MODS = "https://raw.githubusercontent.com/repoe-fork/poe2/master/data/mods.json"
AUGMENTS = "https://raw.githubusercontent.com/repoe-fork/poe2/master/data/augments.json"
EXCHANGE_FOLDERS = (
    "Currency", "MapFragments", "SoulCores", "Gem", "Gems", "Pinnacle", "Ultimatum", "Expedition",
)  # fmt: skip
ART = "https://web.poecdn.com/gen/image/"
GONE = ("Krillson's Bay Key", "Aldur's Saga")  # Remnant rewards that no longer exist
PROJECT = Path(__file__).resolve().parent.parent
TARGET = PROJECT / "poe2_companion" / "data"


def read(name: str) -> list[dict]:
    if len(sys.argv) > 1:
        text = (Path(sys.argv[1]) / name).read_text("utf-8")
    else:
        with urllib.request.urlopen(SOURCE + name, timeout=60) as response:
            text = response.read().decode("utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def slim_item(item: dict) -> dict:
    slim = {"name": item["refName"], "ns": item["namespace"]}
    category = (item.get("craftable") or {}).get("category")
    if category:
        slim["category"] = category
    if item.get("unique"):
        slim["base"] = item["unique"].get("base")
    if item.get("tradeTag"):
        slim["tag"] = item["tradeTag"]
    return slim


def download(address: str) -> dict:
    with urllib.request.urlopen(address, timeout=120) as response:
        return json.load(response)


def exchange_names(bases: dict, known: set[str]) -> dict[str, list[str]]:
    names: dict[str, list[str]] = {}
    for item_id, base in bases.items():
        short = item_id.removeprefix("Metadata/Items/")
        folder, _, rest = short.partition("/")
        skill = folder in ("Gem", "Gems") and "Support" not in rest and "Uncut" not in rest
        if folder in EXCHANGE_FOLDERS and base["name"] in known and not skill:
            names.setdefault(base["name"], []).append(short)
    return dict(sorted(names.items()))


def _can_roll(mod: dict, tags: set[str]) -> bool:
    """The first tag that fits decides."""
    return next((rule["weight"] > 0 for rule in mod["spawn_weights"] if rule["tag"] in tags), False)


def _as_copied(line: str) -> str:
    """'(15-18)% [Tag|words]' -> '18(15-18)% words', like an item with the best roll."""
    line = re.sub(r"\[(?:[^\]|]*\|)?([^\]]*)\]", r"\1", line)
    return re.sub(r"\((-?[\d.]+)-(-?[\d.]+)\)", lambda found: f"{found[2]}{found[0]}", line)


def rolls(bases: dict, mods: dict, items: list[dict]) -> dict:
    """The prefixes and suffixes each base can have, each with its best tier."""
    sys.path.insert(0, str(PROJECT))
    from poe2_companion.itemparser import Item, match_mod

    categories = {item["name"]: item.get("category") for item in items if item["ns"] == "ITEM"}
    affixes = sorted(
        (mod for mod in mods.values() if mod["generation_type"] in ("prefix", "suffix") and mod["spawn_weights"]
         and mod.get("text")), key=lambda mod: -mod["required_level"],
    )  # fmt: skip
    texts: dict[str, int] = {}
    pools: list[dict] = []
    known: dict[tuple, int] = {}
    chosen: dict[str, int] = {}
    for base in bases.values():
        name, tags = base["name"], frozenset(base["tags"])
        if base["release_state"] != "released" or name not in categories or name in chosen:
            continue
        key = tags, base["domain"], categories[name]
        if key not in known:
            item = Item(name=name, base=name, item_class=base["item_class"], category=categories[name], rarity="Rare")
            pool: dict[str, list[int]] = {"prefix": [], "suffix": []}
            seen = set()
            # Mods of one kind first, so that the ones with two only add what's left.
            fitting = [mod for mod in affixes if mod["domain"] in (base["domain"], "desecrated") and _can_roll(mod, tags)]
            for mod in sorted(fitting, key=lambda mod: (mod["domain"] == "desecrated", "\n" in mod["text"])):
                kind = "desecrated" if mod["domain"] == "desecrated" else "explicit"
                text = _as_copied(mod["text"])
                for part in [text] if match_mod(text, kind, item) else text.split("\n"):
                    found = match_mod(part, kind, item)
                    side = mod["generation_type"]
                    if found and (side, found.ref) not in seen:
                        seen.add((side, found.ref))
                        row = f"{kind[0]}{part}"
                        pool[side].append(texts.setdefault(row, len(texts)))
            known[key] = len(pools) if any(pool.values()) else -1
            if known[key] >= 0:
                pools.append(pool)
        if known[key] >= 0:
            chosen[name] = known[key]
    return {"mods": list(texts), "pools": pools, "bases": chosen}


CASTER = {"Wand", "Staff"}
MACES = {"One Hand Mace", "Two Hand Mace"}
# What RePoE calls the gear a rune fits, where that isn't simply its category.
RUNE_FITS = {
    "Quarterstaff": {"Warstaff"}, "Trap": {"TrapTool"}, "Sword": {"One Hand Sword", "Two Hand Sword"},
    "Wand or Staff": CASTER, "Caster Weapon": CASTER, "Buckler or Targe": {"Buckler", "Targe"},
    "Shield": {"Shield", "CrestShield"}, "Non-parrying Shields": {"Shield", "CrestShield"},
    "One Hand Mace or Quarterstaff": {"One Hand Mace", "Warstaff"}, "Maces or Talisman": MACES | {"Talisman"},
    "Crossbow Bow or Spear": {"Crossbow", "Bow", "Spear"}, "Quarterstaff or Spear": {"Warstaff", "Spear"},
}  # fmt: skip
DEFENCES = {"armour": "armour", "evasion": "evasion", "energy_shield": "energy shield", "ward": "runic ward"}


def _rune_fits(group: str, category: str) -> bool:
    from poe2_companion.itemparser import ARMOUR, WEAPONS

    martial = WEAPONS - CASTER - {"Sceptre", "Fishing Rod"}
    groups = RUNE_FITS | {
        "All": WEAPONS | ARMOUR, "Armour": ARMOUR, "Martial Weapon": martial,
        "Martial Or Caster Weapon": martial | CASTER, "Martial Weapon Wand or Staff": martial | CASTER,
    }  # fmt: skip
    return category in groups.get(group, {group})


def _is_drop(base: dict, categories: dict) -> bool:
    return base["release_state"] == "released" and bool(categories.get(base["name"]))


def corruptions(bases: dict, mods: dict, items: list[dict]) -> dict:
    """What a Vaal Orb can add to each base."""
    from poe2_companion.itemparser import Item, match_mod

    categories = {item["name"]: item.get("category") for item in items if item["ns"] == "ITEM"}
    vaal = [mod for mod in mods.values() if mod["generation_type"] == "corrupted" and mod.get("text")]
    texts: dict[str, int] = {}
    pools: list[list[int]] = []
    chosen: dict[str, int] = {}
    for base in bases.values():
        name, tags = base["name"], set(base["tags"])
        if not _is_drop(base, categories) or name in chosen:
            continue
        item = Item(name=name, base=name, item_class=base["item_class"], category=categories[name], rarity="Rare")
        pool = []
        for mod in vaal:
            text = _as_copied(mod["text"])
            if mod["domain"] == base["domain"] and _can_roll(mod, tags) and match_mod(text, "enchant", item):
                pool.append(texts.setdefault(text, len(texts)))
        if pool:
            if pool not in pools:
                pools.append(pool)
            chosen[name] = pools.index(pool)
    return {"mods": list(texts), "pools": pools, "bases": chosen}


def runes(bases: dict, augments: dict) -> dict[str, list]:
    """What runes do in each kind of gear: the effect with its best number, and the rune's name."""
    from poe2_companion.itemparser import ARMOUR, WEAPONS, Item, match_mod

    found = {}
    for category in sorted(WEAPONS | ARMOUR):
        item = Item(name="", base="", item_class=category, category=category, rarity="Rare")
        best: dict[str, tuple] = {}
        for item_id, augment in augments.items():
            base = bases.get(item_id) or {}
            if base.get("release_state") != "released":
                continue
            for group, effect in augment["categories"].items():
                for text in effect.get("stat_text") or [] if _rune_fits(group, category) else []:
                    text = _as_copied(text)
                    mod = match_mod(text, "rune", item)
                    if mod and (mod.ref not in best or (mod.value or 0) > best[mod.ref][0]):
                        best[mod.ref] = mod.value or 0, text, base["name"]
        if best:
            found[category] = [list(row[1:]) for row in best.values()]
    return found


def base_list(bases: dict, mods: dict, items: list[dict]) -> dict[str, list]:
    """The bases of each kind of gear: name, level, main numbers, and the implicits as copied."""
    from poe2_companion.trade import CATEGORY_IDS

    categories = {item["name"]: item.get("category") for item in items if item["ns"] == "ITEM"}
    found: dict[str, dict] = {}
    for base in bases.values():
        if not _is_drop(base, categories) or categories[base["name"]] not in CATEGORY_IDS:
            continue
        has = base["properties"]
        numbers = [f"{has[key]['max']} {name}" for key, name in DEFENCES.items() if has.get(key)]
        if has.get("physical_damage_max"):
            numbers.append(f"{has['physical_damage_min']}-{has['physical_damage_max']} physical damage")
        implicits = [_as_copied(mods[key]["text"]) for key in base["implicits"] if mods.get(key, {}).get("text")]
        found.setdefault(categories[base["name"]], {}).setdefault(
            base["name"], [base["name"], base["drop_level"], ", ".join(numbers), implicits]
        )
    return {category: sorted(rows.values()) for category, rows in sorted(found.items())}


def remnants(before: dict) -> dict:
    """What each start of a Verisium Remnant can pay. The runes of a reward aren't in
    the source, so the ones we know are kept."""
    if len(sys.argv) > 1:
        source = json.loads((Path(sys.argv[1]) / "remnants.json").read_text("utf-8"))
    else:
        source = download(SOURCE.removesuffix("en/") + "remnants.json")
    known = {(name, count, size): runes for name, count, size, runes in before["rewards"] if runes}
    rewards, places = [], {}
    for place, row in enumerate(source["rewards"]):
        size = re.match(r"(\d+)Slot", row["id"])
        # Maps are level 79 and up. The key and the Saga left the game.
        if not size or not row["minLevel"] <= 80 <= row["maxLevel"] or row["refReward"] in GONE:
            continue
        places[place] = len(rewards)
        reward = (row["refReward"], row["count"], int(size[1]))
        rewards.append([*reward, known.get(reward, [])])
    starts = {
        key.replace("Gasp", "Volcanic"): [places[place] for place in found if place in places]
        for key, found in source["recipes"].items()
    }
    return before | {"starts": starts, "rewards": rewards}


def item_art(items: list[dict]) -> list[list]:
    """Picture, width, height, kind and names, for everything Ritual can offer.

    That's uniques and what the Currency Exchange trades, never rare gear.
    """
    art: dict[str, list] = {}
    for item in items:
        icon = item.get("icon") or ""
        if item["namespace"] == "UNIQUE":
            kind = "unique"
        elif item["namespace"] == "ITEM" and item.get("tradeTag"):
            kind = "trade"
        else:
            continue
        name = item.get("refName") or "INCOMPLETE"
        if not icon.startswith(ART) or not item.get("w") or name.startswith(("INCOMPLETE", "[DNT]")):
            continue
        row = art.setdefault(icon, [icon.removeprefix(ART), item["w"], item["h"], kind, []])
        if row[3] == kind and name not in row[4]:
            row[4].append(name)
    return list(art.values())


def main() -> None:
    source = read("items.ndjson")
    items = [slim_item(item) for item in source if item.get("refName")]
    stats = read("stats.ndjson")
    if len(items) < 1000 or len(stats) < 1000:
        sys.exit("The download looks incomplete, so nothing was changed.")
    bases = download(BASE_ITEMS)
    names = exchange_names(bases, {item["name"] for item in items})
    if len(names) < 500:
        sys.exit("The exchange names look incomplete, so nothing was changed.")
    art = item_art(source)
    if len(art) < 800:
        sys.exit("The item pictures look incomplete, so nothing was changed.")
    TARGET.mkdir(parents=True, exist_ok=True)
    files = {"items.json": items, "stats.json": stats, "exchange.json": names, "art.json": art}
    for name, rows in files.items():
        text = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
        (TARGET / name).write_text(text, "utf-8")
        print(f"{name}: {len(rows)} entries")
    # After the others, because it uses them to check each mod.
    mods = download(MODS)
    can_roll = rolls(bases, mods, items)
    if len(can_roll["bases"]) < 500:
        sys.exit("The mods look incomplete, so rolls.json wasn't changed.")
    (TARGET / "rolls.json").write_text(json.dumps(can_roll, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"rolls.json: {len(can_roll['mods'])} mods for {len(can_roll['bases'])} bases")
    extras = {
        "corruptions": corruptions(bases, mods, items),
        "runes": runes(bases, download(AUGMENTS)),
        "bases": base_list(bases, mods, items),
    }
    if len(extras["corruptions"]["bases"]) < 500 or len(extras["runes"]) < 15 or len(extras["bases"]) < 20:
        sys.exit("The corruptions, runes or bases look incomplete, so extras.json wasn't changed.")
    (TARGET / "extras.json").write_text(json.dumps(extras, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"extras.json: {len(extras['corruptions']['mods'])} corruptions, {len(extras['runes'])} kinds with runes")
    expedition = TARGET / "expedition.json"
    told = remnants(json.loads(expedition.read_text("utf-8")))
    if len(told["starts"]) < 100 or len(told["rewards"]) < 200:
        sys.exit("The Remnants look incomplete, so expedition.json wasn't changed.")
    expedition.write_text(json.dumps(told, ensure_ascii=False, separators=(",", ":")), "utf-8")
    unknown = sum(size > 5 and not runes for _name, _count, size, runes in told["rewards"])
    print(f"expedition.json: {len(told['starts'])} starts, {unknown} larger rewards without their runes")


if __name__ == "__main__":
    main()
