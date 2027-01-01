"""Keeps the crafting planner's modifier weights the same as poe2db's.

    python tools/update_weights.py            downloads them and updates our data
    python tools/update_weights.py --check    only says what would change
    python tools/update_weights.py --folder pages    reads saved pages (Rings.html, ...) instead

tools/poe2db_weights.json holds what poe2db showed the last time. Only what changed since then
is changed in poe2_companion/data/crafting.json, so our own corrections stay until poe2db has a
newer number. Modifiers without a weight there get one from similar items again.
The weights are CC BY-NC-SA 3.0, see poe2_companion/data/THIRD_PARTY.md.
"""

import argparse
import datetime
import html
import json
import re
import statistics
import sys
import time
import urllib.request
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
DATA = PROJECT / "poe2_companion" / "data" / "crafting.json"
SEEN = PROJECT / "tools" / "poe2db_weights.json"
SITE = "https://poe2db.tw/us/"
AGENT = "Mozilla/5.0 (compatible; weights-check/1.0)"
sys.path.insert(0, str(PROJECT))

from poe2_companion.crafting import series  # noqa: E402

NO_LENDERS = {"Charms", "Diamond", "Emerald", "Ruby", "Sapphire", "Life_Flasks", "Mana_Flasks"}
MARTIAL = ["Bows", "Claws", "Crossbows", "Daggers", "Flails", "One_Hand_Axes", "One_Hand_Maces", "One_Hand_Swords", "Quarterstaves",
           "Spears", "Talismans", "Traps", "Two_Hand_Axes", "Two_Hand_Maces", "Two_Hand_Swords"]  # fmt: skip
SIMILAR = {"Crest_Shields": ["Bucklers"], "Targes": ["Bucklers"], "Tower_Shields": ["Bucklers"], "Wands": ["Staves"], "Staves": ["Wands"]} \
    | dict.fromkeys(MARTIAL, MARTIAL)
# Item types without a page of their own there, and the pages their modifiers are on. Time-Lost jewels have neither
COPIES = {"Grasping_Mail": ["Body_Armours_str_dex_int", "Rings"]}


# ---------------------------------------------------------------- reading poe2db


def page_data(text: str) -> dict:
    """The data a modifier page hands to its table."""
    start = text.find("ModsView(")
    if start < 0:
        raise ValueError("the page has no modifier table")
    return json.JSONDecoder().raw_decode(text, start + len("ModsView("))[0]


def plain(text: str) -> str:
    text = re.sub(r"<br\s*/?>", "\n", text)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    return re.sub(r"[ \t]+", " ", text.replace("\u2014", "-").replace("\u2013", "-")).strip()


def read_page(text: str) -> dict[str, list]:
    """{"s|Strength|1": [[1000, "+(5-8) to Strength", ["attribute"]]]}, weight 0 where poe2db has none"""
    found: dict[str, list] = {}
    for mod in page_data(text)["normal"]:
        side = "p" if str(mod["ModGenerationTypeID"]) == "1" else "s"
        weight = int(mod["DropChance"] or 0)
        key = f"{side}|{'+'.join(mod['ModFamilyList'])}|{int(mod['Level'])}"
        found.setdefault(key, []).append([weight if weight > 1 else 0, plain(mod["str"]), mod.get("fossil_no") or []])
    for entries in found.values():
        entries.sort(key=lambda entry: entry[1])
    if len(found) < 5:
        raise ValueError("the page has almost no modifiers")
    return found


def download(page: str) -> str:
    request = urllib.request.Request(SITE + page, headers={"User-Agent": AGENT, "Accept-Encoding": "identity"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.read().decode("utf-8")
        except OSError:
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))
    raise AssertionError


def save_seen(live: dict) -> None:
    """One line for each item type, so a change is easy to see in git."""
    pages = (json.dumps(page) + ":" + json.dumps({key: [entry[:2] for entry in mods[key]] for key in sorted(mods)}, ensure_ascii=False, separators=(",", ":"))
             for page, mods in sorted(live.items()))
    SEEN.write_text("{\n" + ",\n".join(pages) + "\n}\n", "utf-8")


# ---------------------------------------------------------------- changing ours


def normal(item: dict) -> list[dict]:
    return [mod for mod in item["mods"] if not mod.get("desecrated") and not mod.get("only")]


def same(text: str) -> tuple:
    """A modifier's text without what sites write differently: 3.0 or 3, (17-15) or (15-17), capitals."""
    return series(text).lower(), sorted(float(number) for number in re.findall(r"\d+(?:\.\d+)?", text))


def find(item: dict, key: str, text: str) -> tuple[dict, list] | tuple[None, None]:
    """Our tier for a modifier of poe2db's."""
    side, family, level = key.split("|")
    hits = [(mod, tier) for mod in normal(item) if mod["side"] == (side == "s") and mod["family"] == family for tier in mod["tiers"] if tier[0] == int(level)]
    if len(hits) > 1:
        hits = [hit for hit in hits if same(hit[1][1]) == same(text)] or [hit for hit in hits if same(hit[1][1])[0] == same(text)[0]]
    return hits[0] if len(hits) == 1 else (None, None)


def pair(before: list, after: list) -> list[tuple]:
    """Which modifier of before is which one now. None where it's gone, or new."""
    pairs, left = [], list(after)
    rest = []
    for was in before:
        now = next((entry for entry in left if same(entry[1]) == same(was[1])), None)
        if now:
            left.remove(now)
            pairs.append((was, now))
        else:
            rest.append(was)
    for was in rest:  # the same modifier with other numbers
        now = next((entry for entry in left if same(entry[1])[0] == same(was[1])[0]), None) or (left[0] if len(left) == len(rest) == 1 else None)
        if now:
            left.remove(now)
        pairs.append((was, now))
    return pairs + [(None, now) for now in left]


def apply(data: dict, page: str, old: dict, new: dict) -> list[str]:
    """Bring one item type from what poe2db showed before to what it shows now."""
    item, notes = data["items"][page], []
    for key in sorted(old.keys() | new.keys()):
        side, family, level = key.split("|")
        for was, now in pair(old.get(key, []), new.get(key, [])):
            mod, tier = find(item, key, (was or now)[1])
            name = (now or was)[1].replace("\n", ", ")
            if now is None:
                if mod:
                    mod["tiers"].remove(tier)
                    notes.append(f"gone: {name}")
            elif mod is None or was is None:
                if mod and same(tier[1]) == same(now[1]):
                    continue  # we had it already
                home = next((m for m in normal(item) if m["side"] == (side == "s") and m["family"] == family and m["tiers"]
                             and same(m["tiers"][0][1])[0] == same(now[1])[0]), None)
                if home is None:
                    home = {"side": int(side == "s"), "family": family, "tags": now[2], "tiers": []}
                    item["mods"].append(home)
                home["tiers"].append([int(level), now[1], now[0], "poe2db" if now[0] else "unknown"])
                home["tiers"].sort(key=lambda t: -t[0])
                notes.append(f"new: {name}, weight {now[0] or 'unknown'}")
            else:
                if was[0] != now[0]:
                    notes.append(f"{name}: weight {tier[2]} to {now[0] or 'unknown'}")
                    tier[2:] = [now[0], "poe2db" if now[0] else "unknown"]
                if same(was[1]) != same(now[1]):
                    notes.append(f"{was[1]} is now {now[1]}".replace("\n", ", "))
                    tier[1] = now[1]
    drop_empty(item)
    return notes


def copied(copy: str, pages: dict) -> dict:
    """What a type without a page has, from the pages of others. Each modifier comes from the first page that has it."""
    out, have = {}, set()
    for page in COPIES[copy]:
        mine = {key: kept for key, mods in pages[page].items() if (kept := [[*entry[:2], *([entry[2]] if len(entry) > 2 else [[]])] for entry in mods if (key[0], series(entry[1])) not in have])}
        have |= {(key[0], series(entry[1])) for key, mods in mine.items() for entry in mods}
        for key, mods in mine.items():
            out[key] = out.get(key, []) + mods
    return out


def drop_empty(item: dict) -> None:
    """Take out modifiers without tiers, and keep the essences pointing at the right ones."""
    kept = [index for index, mod in enumerate(item["mods"]) if mod["tiers"]]
    place = {index: at for at, index in enumerate(kept)}
    item["mods"] = [item["mods"][index] for index in kept]
    item["essences"] = [essence | {"mod": place[essence["mod"]], "tier": min(essence["tier"], len(item["mods"][place[essence["mod"]]]["tiers"]) - 1)}
                        for essence in item["essences"] if essence["mod"] in place]


def lenders(data: dict) -> dict:
    """Measured weights by page and modifier."""
    known: dict = {}
    for page, item in data["items"].items():
        for mod in normal(item):
            for level, text, weight, source in mod["tiers"]:
                if source == "poe2db" and weight:
                    known.setdefault((mod["side"], series(text)), []).append((page, level, weight))
    return known


def borrow(page: str, side: int, tier: list, known: dict) -> int | None:
    """The weight of the same modifier on similar items, then on any item."""
    if page in NO_LENDERS:
        return None
    similar = SIMILAR.get(page, [other for other in {p for v in known.values() for p, _, _ in v} if other.startswith("Body_Armours")]
                          if page == "Body_Armours_str_dex_int" else [])
    entries = known.get((side, series(tier[1])), [])
    for pages in (similar, None):
        for apart in (0, 5):
            hits = [weight for other, level, weight in entries if (pages is None or other in pages) and abs(level - tier[0]) <= apart]
            if hits:
                return statistics.median_low(hits)
    return None


def fill_gaps(data: dict, before: dict) -> list[str]:
    """Borrow again where the weights it was borrowed from changed."""
    after, notes = lenders(data), []
    for page, item in data["items"].items():
        measured = [tier[2] for mod in normal(item) for tier in mod["tiers"] if tier[3] != "unknown"]
        for mod in normal(item):
            for tier in mod["tiers"]:
                if tier[3] == "poe2db":
                    continue
                was, now = borrow(page, mod["side"], tier, before), borrow(page, mod["side"], tier, after)
                if now and now != was:
                    notes.append(f"{item['name']}, {tier[1]}: {tier[2]} to {now}, from similar items".replace("\n", ", "))
                    tier[2:] = [now, "borrowed"]
                elif not tier[2]:
                    tier[2] = now or (round(statistics.median(measured)) if measured else 1000)
                    tier[3] = "borrowed" if now else "unknown"
    return notes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="only say what would change")
    parser.add_argument("--folder", type=Path, help="read saved pages from here")
    options = parser.parse_args()
    data = json.loads(DATA.read_text("utf-8"))
    seen = json.loads(SEEN.read_text("utf-8"))
    before, live, failed = lenders(data), {}, []
    for page in seen:
        try:
            live[page] = read_page((options.folder / f"{page}.html").read_text("utf-8") if options.folder else download(page))
        except (OSError, ValueError, KeyError) as error:
            failed.append(f"{page}: {error}")
        if not options.folder:
            time.sleep(1)
    if failed:  # a half update would leave the items out of step with each other
        print("Nothing was changed, because these pages couldn't be read:", *failed, sep="\n  ")
        return 1
    notes = [f"{data['items'][page]['name']}, {note}" for page, mods in live.items() for note in apply(data, page, seen[page], mods)]
    for copy in COPIES:
        old, new = copied(copy, seen), copied(copy, live)
        changed = {key for key in old.keys() | new.keys() if [entry[:2] for entry in old.get(key, [])] != [entry[:2] for entry in new.get(key, [])]}
        notes += [f"{data['items'][copy]['name']}, {note}" for note in apply(data, copy, *({key: mods[key] for key in changed & mods.keys()} for mods in (old, new)))]
    if notes:
        notes += fill_gaps(data, before)
    print(f"{len(notes)} changes." if notes else "Our weights are up to date.", *notes, sep="\n  ")
    if options.check:
        return 0
    if notes:
        data["weights_from"] = datetime.date.today().isoformat()
        DATA.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf-8")
        save_seen(live)
    return 0


if __name__ == "__main__":
    sys.exit(main())
