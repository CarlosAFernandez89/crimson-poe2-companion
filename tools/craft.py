"""The crafting planner on the command line.

    python tools/craft.py items
    python tools/craft.py mods Rings
    python tools/craft.py solve Rings "cold damage to attacks:2" "rarity suffix" --level 75
    python tools/craft.py read ring.txt
    python tools/craft.py solve --from ring.txt "cold damage to attacks:2" "rarity suffix"
    python tools/craft.py next Rings "cold damage to attacks:2" "rarity suffix" --have 23:1 --have 14:3 --blue
    python tools/craft.py step Rings "cold damage to attacks:2" --have 23:1 --use "Exalted Orb" --use "Omen of Dextral Exaltation"
    python tools/craft.py materials Rings

A wanted modifier is its number from "mods", or words from its text. ":2" accepts tier 2 or better.
"step" tries a step of your own: whether it's possible, and what it gives.
--json prints the solver's whole answer.
ring.txt is an item copied in the game with Ctrl+Alt+C. "-" reads it from the keyboard or a pipe.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from poe2_companion import crafting  # noqa: E402


def item_id(name: str) -> str:
    items = crafting.load()["items"]
    hits = [key for key, item in items.items() if name.lower() in (key.lower(), item["name"].lower())] \
        or [key for key in items if name.lower() in key.lower()]
    if len(hits) != 1:
        raise crafting.CraftError(f"Pick one of: {', '.join(hits or items)}")
    return hits[0]


def read(name: str) -> dict:
    return crafting.read_item(sys.stdin.read() if name == "-" else Path(name).read_text("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("items", "mods", "read", "solve", "next", "step", "materials"))
    parser.add_argument("item", nargs="?")
    parser.add_argument("want", nargs="*")
    parser.add_argument("--from", dest="start", metavar="FILE", help="plan from an item copied in the game")
    parser.add_argument("--level", type=int, help="item level (82, or the copied item's)")
    parser.add_argument("--base", type=float, default=5, help="what a white base costs, in Exalted Orbs (5)")
    parser.add_argument("--effort", type=float, default=2, help="what a click is worth to you, in Exalted Orbs (2)")
    parser.add_argument("--without", action="append", default=[], metavar="MATERIAL", help="never use this material")
    parser.add_argument("--price", action="append", default=[], metavar="MATERIAL=EX")
    parser.add_argument("--have", action="append", default=[], metavar="MOD:TIER[:fractured|desecrated|crafted]", help="a modifier on your item")
    parser.add_argument("--use", action="append", default=[], metavar="MATERIAL", help="what your own step uses")
    parser.add_argument("--on", default="", metavar="BASE", help='the base, if it has rules of its own, such as "Dusk Ring"')
    parser.add_argument("--rune", action="append", default=[], choices=crafting.RUNE_LINES, help="a rune the plan may use")
    parser.add_argument("--sockets", type=int, help="how many augment sockets the item has or can get")
    parser.add_argument("--enchant", metavar="WORDS", help="finish with this corruption enchantment")
    parser.add_argument("--upgraded", action="store_true", help="and upgrade it with an Orb of Sacrifice")
    parser.add_argument("--siphon", action="store_true", help="finish with a Vaal Siphoner")
    parser.add_argument("--turn", choices=crafting.load()["turns"]["damage"], help="finish with the rune of Aldur that turns all elemental damage into this")
    parser.add_argument("--blue", action="store_true", help="keep an item blue, and never give it up, until two wanted modifiers are on")
    parser.add_argument("--careful", action="store_true", help="plan only steps that can't lose a wanted modifier or a place for one")
    parser.add_argument("--allow", action="append", default=[], metavar="MATERIAL", help="Essence of the Breach: may take a prefix for more quality. Omen of Putrefaction: may corrupt the item")
    parser.add_argument("--white", action="store_true", help="your item is white")
    parser.add_argument("--blue", action="store_true", help="your item is blue")
    parser.add_argument("--json", action="store_true")
    o = parser.parse_args()
    try:
        data = crafting.load()
        if o.command == "items":
            print("\n".join(f"{key:24} {item['name']}" for key, item in data["items"].items()))
            return 0
        if o.command == "read":
            print(json.dumps(read(o.item or "-"), indent=2))
            return 0
        mine = read(o.start) if o.start else None
        if mine and o.item:
            o.want.insert(0, o.item)
        item = mine["item"] if mine else item_id(o.item or "")
        if o.command == "mods":
            for index, mod in enumerate(data["items"][item]["mods"]):
                best = mod["tiers"][0]
                kind = crafting.source(mod) or f"{len(mod['tiers'])} tiers, {best[3]}"
                print(f"{index:3}  {'suffix' if mod['side'] else 'prefix'}  {crafting.one_line(best[1])}  ({kind})")
            return 0
        if o.command == "materials":
            print("\n".join(crafting.materials_for(item)))
            return 0
        request = crafting.start_from(mine) if mine else {"level": 82} | crafting.base_rules(o.on)
        request |= {"level": o.level} if o.level else {}
        request["runes"] = sorted({*request.get("runes", []), *o.rune})
        request |= {"sockets": o.sockets} if o.sockets is not None else {}
        finish = {"upgraded": o.upgraded, "siphon": o.siphon} | ({"rune": data["turns"]["damage"][o.turn]} if o.turn else {})
        if o.enchant:
            found = [at for at, one in enumerate(data["items"][item]["enchants"]) if all(word in one["text"].lower() for word in o.enchant.lower().split())]
            if len(found) != 1:
                raise crafting.CraftError("Pick one of:\n  " + "\n  ".join(one["text"] for one in data["items"][item]["enchants"]))
            finish["enchant"] = found[0]
        request["finish"] = finish
        end = {"end": crafting.ending(mine, finish)} if mine and mine["corrupted"] else {}
        if "from" in request:
            request["from"] |= end
        with crafting.Engine() as engine:
            plan = engine.ask(cmd="solve", item=item, want=o.want, base=o.base, effort=o.effort, without=o.without, careful=o.careful, blue=o.blue, allow=o.allow,
                              prices={name: float(ex) for name, _, ex in (p.rpartition("=") for p in o.price)}, **request)
            if o.command == "solve":
                print(json.dumps(plan) if o.json else crafting.report(plan))
                return 0
            mods = crafting.start_from(mine).get("from", {}).get("mods", []) if mine else []
            for text in o.have:
                mod, tier, *marks = text.split(":")
                mods.append({"mod": int(mod), "tier": int(tier)} | dict.fromkeys(marks, True))
            here = {"fresh": True} if o.white or mine and mine["rarity"] == "Normal" else \
                {"rare": mine["rarity"] == "Rare" if mine else not o.blue, "mods": mods, "runes": mine["runes"] if mine else []} | end
            if o.command == "step":
                yours = crafting.check_step(engine, item, o.use, **here)
                before = None if "fresh" in here else engine.ask(cmd="next", ways=1, **here)["have"]
                print(json.dumps(yours) if o.json else crafting.report_step(item, before, yours))
                return 0
            answer = engine.ask(cmd="next", **here)
            print(json.dumps(answer) if o.json else crafting.report_next(item, answer))
    except crafting.CraftError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
