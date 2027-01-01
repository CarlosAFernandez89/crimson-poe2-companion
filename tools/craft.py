"""The crafting planner on the command line.

    python tools/craft.py items
    python tools/craft.py mods Rings
    python tools/craft.py solve Rings "cold damage to attacks:2" "rarity suffix" --level 75
    python tools/craft.py next Rings "cold damage to attacks:2" "rarity suffix" --have 23:1 --have 14:3 --blue

A wanted modifier is its number from "mods", or words from its text. ":2" accepts tier 2 or better.
--json prints the solver's whole answer.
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("items", "mods", "solve", "next"))
    parser.add_argument("item", nargs="?")
    parser.add_argument("want", nargs="*")
    parser.add_argument("--level", type=int, default=82, help="item level (82)")
    parser.add_argument("--base", type=float, default=5, help="what a white base costs, in Exalted Orbs (5)")
    parser.add_argument("--effort", type=float, default=2, help="what a click is worth to you, in Exalted Orbs (2)")
    parser.add_argument("--without", action="append", default=[], metavar="MATERIAL", help="never use this material")
    parser.add_argument("--price", action="append", default=[], metavar="MATERIAL=EX")
    parser.add_argument("--have", action="append", default=[], metavar="MOD:TIER[:fractured|desecrated|crafted]", help="a modifier on your item")
    parser.add_argument("--blue", action="store_true", help="your item is blue")
    parser.add_argument("--json", action="store_true")
    o = parser.parse_args()
    try:
        data = crafting.load()
        if o.command == "items":
            print("\n".join(f"{key:24} {item['name']}" for key, item in data["items"].items()))
            return 0
        item = item_id(o.item or "")
        if o.command == "mods":
            for index, mod in enumerate(data["items"][item]["mods"]):
                best = mod["tiers"][0]
                kind = "desecrated" if mod.get("desecrated") else "essence or alloy" if mod.get("only") else f"{len(mod['tiers'])} tiers, {best[3]}"
                print(f"{index:3}  {'suffix' if mod['side'] else 'prefix'}  {crafting.one_line(best[1])}  ({kind})")
            return 0
        with crafting.Engine() as engine:
            plan = engine.ask(cmd="solve", item=item, want=o.want, level=o.level, base=o.base, effort=o.effort, without=o.without,
                              prices={name: float(ex) for name, _, ex in (p.rpartition("=") for p in o.price)})
            if o.command == "solve":
                print(json.dumps(plan) if o.json else crafting.report(plan))
                return 0
            mods = []
            for text in o.have:
                mod, tier, *marks = text.split(":")
                mods.append({"mod": int(mod), "tier": int(tier)} | dict.fromkeys(marks, True))
            answer = engine.ask(cmd="next", rare=not o.blue, mods=mods)
            print(json.dumps(answer) if o.json else crafting.report_next(item, answer))
    except crafting.CraftError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
