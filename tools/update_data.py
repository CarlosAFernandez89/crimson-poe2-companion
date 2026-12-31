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
    can_roll = rolls(bases, download(MODS), items)
    if len(can_roll["bases"]) < 500:
        sys.exit("The mods look incomplete, so rolls.json wasn't changed.")
    (TARGET / "rolls.json").write_text(json.dumps(can_roll, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"rolls.json: {len(can_roll['mods'])} mods for {len(can_roll['bases'])} bases")
    expedition = TARGET / "expedition.json"
    told = remnants(json.loads(expedition.read_text("utf-8")))
    if len(told["starts"]) < 100 or len(told["rewards"]) < 200:
        sys.exit("The Remnants look incomplete, so expedition.json wasn't changed.")
    expedition.write_text(json.dumps(told, ensure_ascii=False, separators=(",", ":")), "utf-8")
    unknown = sum(size > 5 and not runes for _name, _count, size, runes in told["rewards"])
    print(f"expedition.json: {len(told['starts'])} starts, {unknown} larger rewards without their runes")


if __name__ == "__main__":
    main()
