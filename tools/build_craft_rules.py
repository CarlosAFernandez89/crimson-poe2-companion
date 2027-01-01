"""Lists everything in the game's data that changes how crafting works, and what the planner does about it.

    python tools/build_craft_rules.py materials.json

Writes poe2_companion/data/craft_rules.json, which the planner goes by, and solver/RULES.md, the same to read:

materials   every crafting material: what it does, tags for the items it works on, and if the planner can use it
lines       every line on an item that changes the rules
types       the game's tags of every item type
bases       bases with rules of their own: how many modifiers fit, and modifiers they can never roll

materials.json says what each material does. The tags come from the game's own data (RePoE).
A material or line that nobody has looked at yet gets the status "new", and tests/test_rules.py fails on it.
"""

import collections
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from poe2_companion import crafting  # noqa: E402

DATA = ROOT / "poe2_companion" / "data"
SOURCE = "https://raw.githubusercontent.com/repoe-fork/poe2/master/data/"
NUMBER = re.compile(r"[+-]?\d[\d.]*")

# What a material's text says it works on, as tags. Words in one entry must all match, and one entry is enough.
PLACES = [
    (r"Time-Lost Jewel", ["radius_jewel"]), (r"Basic Jewel", ["basic_jewel"]), (r"\bjewel\b", ["jewel"]),
    (r"Martial Weapon|martial weapon", ["weapon"]), (r"Caster Weapon|wand, staff or sceptre", ["wand", "staff", "sceptre"]),
    (r"\bWeapon", ["weapon", "wand", "staff", "sceptre"]), (r"\bQuiver", ["quiver"]), (r"\bArmour(?!,)\b|an armour", ["armour"]),
    (r"(?i)\bamulet", ["amulet"]), (r"(?i)\bring\b", ["ring"]), (r"(?i)\bbelt", ["belt"]), (r"Jewellery", ["amulet", "ring", "belt"]),
    (r"\bflask", ["flask"]),
]  # fmt: skip
NOT_GEAR = re.compile(r"Tablet|Waystone|Skill Gem|Support Gem|Soul Core|Strongbox|Logbook|Shrine|Rogue Exile|Identifies|Encounter|Atlas|"
                      r"monster|Gamble|Gold value|Experience|Low Life|Skills on an item|Kalguuran Skill")  # fmt: skip

# What the planner can't use, and why. The first that fits counts.
NAMED = [
    (r"^Omen of Corruption$", "gone", "It doesn't drop any more in this version of the game"),
    (r"^Omen of (Greater Annulment|Homogenising|Recombination|(Sinistral|Dextral) (Alchemy|Coronation))", "gone", "It doesn't drop any more in this version of the game"),
    (r"^Vaal .*Infuser$", "last", "It only raises the quality of a finished item, and can corrupt it"),
    (r"^Divine Orb$|^Omen of the Blessed$", "numbers", "It only rolls the numbers again. The modifiers and their tiers stay"),
    (r"^Omen of Sanctification$", "last", "It sanctifies the item, and then nothing can be changed any more. Keep it for a finished item"),
    (r"^Vaal Cultivation Orb$", "none", "It only works on unique items"),
    (r"^Liquid Verisium$|^Perfect Flux$", "other", "It isn't for an item's modifiers"),
    (r"^Cadigan's Epiphany$|^Masterwork Rune$|^Aldur's Legacy$", "none", "It doesn't change the item's modifiers"),
    (r"^Orb of Chance$|^Omen of Chance$|^Omen of the Ancients$", "none", "It makes a unique item or destroys the item"),
    (r"^Mirror of Kalandra$", "none", "It copies an item. The copy can't be changed"),
    (r"^Orb of Extraction$", "none", "It destroys the item"),
    (r"^Artificer's Orb$|^Artificer's Shard$", "none", "It only adds a socket. The planner counts on as many as the item can have"),
]  # fmt: skip

# Lines on items: what the planner does when it reads one.
LINES = [
    (r"# (Prefix|Suffix) Modifiers? allowed", "works", "", "Changes how many prefixes or suffixes fit"),
    (r"Can have # additional Crafted Modifiers?", "works", "", "An item can have more modifiers from essences and alloys"),
    (r"Can be modified while Corrupted", "works", "", "Being corrupted doesn't matter"),
    (r"Can have (# additional Instilled Modifiers|a second Instilled Modifier)", "none", "", "More enchantments, which take no prefix or suffix"),
    (r"(#% to )?Maximum Quality.*", "works", "", "More quality makes Omen of Catalysing Exaltation help more"),
    (r"Catalysts can be applied to this item", "works", "", "Catalysts work here too"),
    (r"Can roll Ring Modifiers", "works", "", "Grasping Mail. It can roll what rings can"),
    (r"Can roll \w+ modifiers", "works", "", "A special rune is in it, and more modifiers can roll"),
    (r"(Transforms|When socketed, transforms) all .* modifiers.*", "works", "", "A rune of Aldur was in it, and turned its elemental modifiers"),
    (r"Bears the Mark of the Abyssal Lord", "missing", "This item carries the Mark of the Abyssal Lord. Use a bone on it first", "The next bone replaces this modifier"),
    (r"Can have up to # Crafted Modifiers", "missing", "This item can have more crafted modifiers than the planner can follow", "An item can have more modifiers from essences and alloys"),
    (r"Gems (can be )?Socketed in .*|Has no Sockets|Has one socket of each colour", "none", "", "Left over from the first game"),
    (r"Corrupting will always result in change", "works", "", "A Vaal Orb always changes something"),
    (r"Has (#|1) Sockets?|# to maximum Sockets", "works", "", "How many runes fit"),
    (r"This item gains bonuses from Socketed .*", "works", "", "This base can have a socket, so it can hold a rune"),
    (r"Destroys all Augment Sockets on the item to create a Jewel Socket", "none", "", "Sockets take no prefix or suffix"),
    (r"Only (Runes|Soul Cores) can be Socketed in this item", "none", "", "Sockets take no prefix or suffix"),
]  # fmt: skip
# Words that make a line worth looking at.
SUSPECT = re.compile(r"(?i)modifiers? allowed|crafted modifier|instilled modifier|\bcan roll\b|maximum quality|modified while|catalysts can|transforms all|"
                     r"\bmark of the abyssal|corrupting will|\bsockets?\b(?! (filled|passive))|socketed (items|soul cores) as|socketed in this item")  # fmt: skip
ABOUT_PLAYER = re.compile(r"(?i)\bmaps?\b|monster|skill gem|support gem|sinister|you can (only )?socket|runes? socketed|idols? socketed|bonded|per .*socket|jewel socket passive")


def fetch(name: str) -> dict:
    with urllib.request.urlopen(SOURCE + name) as answer:
        return json.load(answer)


def plain(text: str | None) -> str:
    return re.sub(r"\[(?:[^\]|]*\|)?([^\]]*)\]", r"\1", text or "")


def type_tags(items: dict, game: dict) -> tuple[dict, dict, dict]:
    """The tags every base of an item type shares, each base's own tags, and which bases a type has."""
    named = collections.defaultdict(list)
    for base in game.values():
        named[base["name"]].append(base)
    extras = json.loads((DATA / "extras.json").read_text("utf-8"))["bases"]
    pages, own, implicits = collections.defaultdict(list), {}, {}
    for category, rows in extras.items():
        for name, _level, numbers, lines in rows:
            page = crafting._PAGES.get(category)
            if page and page not in items:
                page = "_".join([page, *(short for word, short in ((" armour", "str"), (" evasion", "dex"), (" energy shield", "int")) if word in numbers)])
            if "Grasping Mail" in name:
                page = "Grasping_Mail"
            if page in items and named[name]:
                best = next((base for base in named[name] if "not_for_sale" not in base["tags"]), named[name][0])
                own[name] = set(best["tags"])
                implicits[name] = lines
                pages[page].append(name)
    shared = {}
    for page, names in pages.items():  # nearly every base: a few odd ones lack a tag
        count = collections.Counter(tag for name in names for tag in own[name])
        shared[page] = {tag for tag in count if count[tag] >= 0.9 * len(names)}
    for category, page in crafting._PAGES.items():  # Claws are in the game's data, but don't drop
        if page in items and page not in shared:
            same = [set(base["tags"]) for base in game.values() if base["item_class"] == category]
            shared[page] = set.intersection(*same) if same else set()
    shared |= {jewel: {"jewel", "basic_jewel", tag} for jewel, tag in (("Ruby", "strjewel"), ("Emerald", "dexjewel"), ("Sapphire", "intjewel"), ("Diamond", "strdexintjewel"))}
    shared |= {f"Time-Lost {jewel}": {"jewel", "radius_jewel", tag} for jewel, tag in (("Ruby", "strjewel"), ("Emerald", "dexjewel"), ("Sapphire", "intjewel"), ("Diamond", "strdexintjewel"))}
    shared["Grasping_Mail"].add("ring_modifiers")  # not a tag of the game's, which tells it only by a line on the item
    shared |= {"Life_Flasks": {"flask", "life_flask"}, "Mana_Flasks": {"flask", "mana_flask"}, "Charms": {"flask", "utility_flask"}}
    return {page: sorted(shared[page] - {"default"}) for page in items}, {name: own[name] for name in own}, {"pages": pages, "implicits": implicits}


def never_rolls(items: dict, pages: dict, own: dict, mods: dict) -> dict:
    """Modifiers of an item type that one of its bases can't get, by the game's own rules."""
    known = collections.defaultdict(list)
    for mod in mods.values():
        if mod["generation_type"] in ("prefix", "suffix") and mod["domain"] in ("item", "misc"):
            text = plain(mod["text"])
            known[mod["generation_type"], crafting._words(crafting.series(text))].append((NUMBER.findall(text), mod["spawn_weights"]))
    out = collections.defaultdict(list)
    for page, names in pages.items():
        for index, mod in enumerate(items[page]["mods"]):
            if crafting.source(mod):
                continue
            text = mod["tiers"][0][1]
            same = known["suffix" if mod["side"] else "prefix", crafting._words(crafting.series(text))]
            same = [one for one in same if one[0] == NUMBER.findall(text)] or same
            for name in names:
                if same and not any(next((weight["weight"] for weight in weights if weight["tag"] in own[name] | ({"ring"} if page == "Grasping_Mail" else set())), 0) for _, weights in same):
                    out[name].append(index)
    return out


def main(file: str) -> None:
    materials = json.loads(Path(file).read_text("utf-8"))["materials"]
    items = crafting.load()["items"]
    types, own, found = type_tags(items, fetch("base_items.json"))
    never = never_rolls(items, found["pages"], own, fetch("mods.json"))

    bases = {}
    for page, names in found["pages"].items():
        for name in names:
            limits = crafting.limits_of(found["implicits"][name])
            # The bases with rules the planner can't follow are caught by their lines
            quality = sum(map(int, re.findall(r"(\d+)% to Maximum Quality", " ".join(found["implicits"][name])))) if page in ("Rings", "Amulets") else 0
            words, sockets = " ".join(found["implicits"][name]), items[page]["sockets"]
            if more := re.search(r"Has (\d+) Sockets?|\+(\d+) to maximum Sockets", words):
                sockets = int(more[1]) if more[1] else sockets + int(more[2])
            elif "gains bonuses from Socketed" in words:
                sockets = max(1, sockets)
            own_sockets = sockets != items[page]["sockets"]
            if limits != [0, 0] or quality or own_sockets or (never[name] and not any("Can roll" in line for line in found["implicits"][name])):
                bases[name] = {"type": page} | ({"limits": limits} if limits != [0, 0] else {}) | ({"never": never[name]} if never[name] else {}) | ({"quality": quality} if quality else {}) | ({"sockets": sockets} if own_sockets else {})

    # What the solver can use, and on which item types
    usable = collections.defaultdict(set)
    with crafting.Engine() as engine:
        for page, item in items.items():
            first = next(i for i, mod in enumerate(item["mods"]) if not mod.get("desecrated") and not mod.get("only"))
            for level in (82, 60, 35):  # Gnawed bones stop at item level 64, and the Sanguar materials at 35
                engine.ask(cmd="solve", item=page, want=[[first, len(item["mods"][first]["tiers"])]], level=level, runs=1)
                for step in engine.ask(cmd="steps")["steps"]:
                    for name in step:
                        usable[name].add(page)

    def places(name: str, entry: dict) -> list[str]:
        """The fewest tags that fit exactly the item types a material works on."""
        if name in usable:
            left, out = set(usable[name]), []
            if left == set(items):
                return ["any"]
            options = collections.defaultdict(set)
            for page, tags in types.items():
                for tag in tags:
                    options[tag].add(page)
                    for other in tags:
                        if other > tag:
                            options[f"{tag} {other}"].add(page)
            while left:
                tag = max((tag for tag in options if options[tag] <= usable[name]), key=lambda tag: (len(options[tag] & left), -len(tag), tag))
                out.append(tag)
                left -= options[tag]
            return sorted(out)
        text = entry.get("does") or ""
        out = []
        for pattern, tags in PLACES:
            if re.search(pattern, text):
                out += [tag for tag in tags if tag not in out]
                text = re.sub(pattern, "", text)
        return out or ["any"]

    rows = {}
    for name, entry in sorted(materials.items()):
        does, sockets = entry.get("does") or "", entry.get("socketed_in")
        effect = "; ".join(f"{where}: {' / '.join(lines)}" for where, lines in sockets.items()) if sockets else does
        verdict = next(((status, why) for pattern, status, why in NAMED if re.search(pattern, name)), None)
        if name in usable or name == "Essence of the Abyss":
            verdict = ("works", "")
        elif not verdict and sockets:
            verdict = ("new", "") if SUSPECT.search(effect) and not ABOUT_PLAYER.search(effect) and not re.search("Corrupting will|Gain 1% of Damage", effect) else ("none", "It doesn't change the item's modifiers")
        elif not verdict and re.search(r"(?i)improves the quality|adds quality", does):
            verdict = ("none", "Quality doesn't change which modifiers the item has")
        elif not verdict and (not does or NOT_GEAR.search(does) or entry["group"] == "Fragments"):
            rows[name] = {"does": does, "tags": [], "rarity": [], "status": "other", "why": "It isn't for changing an item"}
            continue
        rarity = [word for word in ("normal", "magic", "rare") if re.search(rf"(?i)\b{word}\b(?! item, adding|ity)", re.sub(r"(?i)to an? (magic|rare) item", "", does))]
        rows[name] = {"does": effect.replace("\n", " "), "tags": places(name, entry), "rarity": rarity, "status": verdict[0] if verdict else "new"} | ({"why": verdict[1]} if verdict and verdict[1] else {})

    # Every line in the game's data that looks like it changes the rules
    texts = {plain(mod.get("text")) for mod in fetch("mods.json").values() if mod["domain"] in ("item", "misc", "crafted", "desecrated") and "DNT" not in (mod.get("text") or "")}
    texts |= {line for entry in materials.values() for lines in (entry.get("socketed_in") or {}).values() for line in lines}
    seen = {NUMBER.sub("#", line).strip() for text in texts for line in text.splitlines() if SUSPECT.search(line) and not ABOUT_PLAYER.search(line)}
    lines = [{"line": pattern, "status": status, "means": means} | ({"why": why} if why else {}) for pattern, status, why, means in LINES]
    lines += [{"line": re.escape(line), "status": "new", "means": ""} for line in sorted(seen) if not any(re.fullmatch(pattern, line) for pattern, *_ in LINES)]

    out = {"types": types, "bases": dict(sorted(bases.items())), "lines": lines, "materials": rows}
    text = ",\n".join(f"{json.dumps(key)}: " + ("[\n" + ",\n".join(json.dumps(x, ensure_ascii=False) for x in part) + "\n]" if isinstance(part, list)
                      else "{\n" + ",\n".join(f"{json.dumps(k, ensure_ascii=False)}: {json.dumps(x, ensure_ascii=False)}" for k, x in part.items()) + "\n}") for key, part in out.items())  # fmt: skip
    (DATA / "craft_rules.json").write_text("{\n" + text + "\n}\n", "utf-8")
    write_page(out, items)
    print({part: len(out[part]) for part in out}, collections.Counter(row["status"] for row in rows.values()))


TITLES = {
    "new": "Nobody has looked at these yet", "works": "The planner uses these", "part": "The planner uses these in part", "missing": "The planner can't use these yet, and says so",
    "gone": "Not in the game any more", "last": "For a finished item only", "numbers": "These only change the numbers", "none": "These don't change an item's modifiers",
    "other": "Not for items at all",
}  # fmt: skip


def write_page(rules: dict, items: dict) -> None:
    page = ["# What changes how crafting works", "", "Made by `tools/build_craft_rules.py`. Change the lists in there, not this page.", "", "## Lines on an item", "",
            "| Line | What it means | Planner |", "|---|---|---|"]  # fmt: skip
    short = {"works": "follows it", "part": "in part", "missing": "can't plan this item yet, and says so", "none": "nothing to do", "new": "not looked at yet"}
    page += [f"| `{row['line'].replace('|', chr(92) + '|')}` | {row['means']} | {short[row['status']]} |" for row in rules["lines"]]
    page += ["", "## Bases with their own rules", "", "| Base | Prefixes and suffixes | Augment sockets | Can never roll |", "|---|---|---|---|"]
    for name, base in rules["bases"].items():
        limits = base.get("limits")
        page.append(f"| {name} | {f'{max(0, 3 + limits[0])} and {max(0, 3 + limits[1])}' if limits else '3 and 3'} | {base.get('sockets', items[base['type']]['sockets'])} | {crafting.names(base['type'], base.get('never', []))} |")
    for status, title in TITLES.items():
        rows = {name: row for name, row in rules["materials"].items() if row["status"] == status}
        if rows:
            page += ["", f"## Materials: {title[0].lower() + title[1:]} ({len(rows)})", "", "| Material | Works on | Needs | Notes |", "|---|---|---|---|"]
            page += [f"| {name} | {', '.join(row['tags'])} | {' or '.join(row['rarity'])} | {(row['does'] if status == 'other' else row.get('why') or row['does']).replace('|', '/')} |" for name, row in rows.items()]
    (ROOT / "solver" / "RULES.md").write_text("\n".join(page) + "\n", "utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
