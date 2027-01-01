"""The crafting planner: finds the cheapest way to make an item with the modifiers you pick.

The work is done by a program of its own (C++, in solver/), so the app never waits for it.
It reads a line of JSON and answers with one. solver/README.md lists what it understands.
"""

import functools
import json
import os
import re
import subprocess
from pathlib import Path

from . import itemparser

HERE = Path(__file__).resolve().parent
DATA = HERE / "data" / "crafting.json"
RULES = HERE / "data" / "craft_rules.json"
ENGINE = HERE / "bin" / ("craft.exe" if os.name == "nt" else "craft")

_NUMBER = re.compile(r"\(-?[\d.]+--?[\d.]+\)|[\d.]*\d")


class CraftError(Exception):
    """The solver can't do what was asked. The text says why."""


@functools.cache
def load() -> dict:
    """Item types, their modifiers with every tier, essences and prices."""
    return json.loads(DATA.read_text("utf-8"))


@functools.cache
def rules() -> dict:
    """What changes how crafting works: materials with the items they work on, lines on items, and special bases."""
    return json.loads(RULES.read_text("utf-8"))


def one_line(text: str) -> str:
    return text.replace("\n", ", ")


def series(text: str) -> str:
    """A modifier's text without its numbers, which every tier shares."""
    return _NUMBER.sub("#", text)


class Engine:
    """The solver as a running program, for scripts and tests. The app uses a QProcess."""

    def __init__(self) -> None:
        if not ENGINE.exists():
            raise CraftError("The crafting solver isn't built. Run tools/build_solver.py first.")
        # Started in its data folder, so a folder name with special letters can't trip it.
        self._run = subprocess.Popen([str(ENGINE), DATA.name], cwd=DATA.parent, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, text=True, encoding="utf-8")

    def ask(self, **request) -> dict:
        self._run.stdin.write(json.dumps(request) + "\n")
        self._run.stdin.flush()
        answer = json.loads(self._run.stdout.readline() or '{"ok":false,"error":"The solver stopped"}')
        if not answer["ok"]:
            raise CraftError(answer["error"])
        return answer

    def close(self) -> None:
        self._run.stdin.close()
        self._run.wait(10)
        self._run.stdout.close()

    def __enter__(self) -> "Engine":
        return self

    def __exit__(self, *_) -> None:
        self.close()


# ------------------------------------------------------------- what works where

RUNES = ("Serle's Triumph", "Astrid's Creativity")  # a fourth suffix, and a second crafted modifier
# What an item shows when one of these is in it. Only one of each can be worn, and none comes out again but Astrid's
RUNE_LINES = {
    "Serle's Triumph": "+1 Suffix Modifier allowed",
    "Astrid's Creativity": "Can have 1 additional Crafted Modifier",
    "Uhtred's Sidereus": "Can roll Chronomancy modifiers",
    "Medved's Tending": "Can roll Soul modifiers",
    "Thrud's Might": "Can roll Destruction modifiers",
    "Vorana's Carnage": "Can roll Berserking modifiers",
    "Kolr's Hunt": "Can roll Marksman modifiers",
    "Katla's Gloom": "Can roll Decay modifiers",
    "Passion of Aldur": "Transforms all Cold and Lightning modifiers on the item into equivalent Fire modifiers",
    "Breath of Aldur": "When socketed, transforms all Fire and Lightning modifiers to equivalent Cold modifiers",
    "Ire of Aldur": "Transforms all Fire and Cold modifiers on the item into equivalent Lightning modifiers",
    "Betrayal of Aldur": "Transforms all Fire, Cold and Lightning modifiers on the item into equivalent Chaos modifiers",
}
WORN_ONCE = tuple(name for name in RUNE_LINES if "Aldur" not in name)
SIPHONER = "Vaal Siphoner"


def turning_runes(page: str) -> dict[str, str]:
    """The runes of Aldur, by the element they turn damage into, where an item type has damage they can turn."""
    item = load()["items"][page]
    can = item["sockets"] and any(mod.get("kin") and not mod["kin"].endswith("resistance") for mod in item["mods"])
    return load()["turns"]["damage"] if can else {}


def grants(mod: dict) -> str:
    """What a modifier does to the rest of the item: "quality", or a place for one more "prefix" or "suffix"."""
    if mod["family"] == "LocalMaximumQuality":
        return "quality"
    found = re.fullmatch(r"\+1 (Prefix|Suffix) Modifier allowed", mod["tiers"][0][1])
    return found[1].lower() if found else ""


def source(mod: dict) -> str:
    """Where a modifier that no plain orb gives comes from. Empty for the others."""
    if mod.get("rune"):
        return f"Needs {mod['rune']} in a socket, and you can only wear one"
    if mod.get("blood"):
        return f"From {' or '.join(mod['blood'])}, always fractured"
    if mod.get("made"):
        return f"Only {mod['made']} makes it, out of fire, cold or lightning"
    if mod.get("other"):
        return "Otherworldly, from an Altered Collarbone"
    if mod.get("desecrated"):
        return "Desecrated"
    return "From an essence, alloy or emotion" if mod.get("only") else ""


# What's said about a weight, by where it comes from. PoE2DB's own need no word
WEIGHT_FROM = {"poe2db": "", "borrowed": "similar item", "unknown": "guess"}
# The lowest modifier level each kind of orb gives, as in Model::makeMoves
ORBS = {
    "Plain orbs": 0,
    "Greater Transmutation or Augmentation": 44,
    "Perfect Transmutation or Augmentation": 70,
    "Greater Regal, Exalted or Chaos": 35,
    "Perfect Regal, Exalted or Chaos": 50,
}


def rollable(mod: dict, level: int, floor: int = 0) -> list[int]:
    """The tiers, from 1, that an orb can give on an item of this level. Without one as high as the orb's lowest
    modifier level, the best one can still roll."""
    can = [at for at, tier in enumerate(mod["tiers"], 1) if tier[0] <= level]
    return [at for at in can if mod["tiers"][at - 1][0] >= floor] or can[:1]


def weight_of(page: str, mod: int, tiers: range | list[int], level: int = 100, never: list[int] = (), runes: list[str] = (), floor: int = 0) -> tuple[float, float, str]:
    """How much these tiers weigh together, which share that is of all prefixes (or suffixes) that can roll at an
    item level, and where it comes from (WEIGHT_FROM). All nothing for a modifier that no plain orb gives.
    runes: the special ones in the item, whose modifiers roll too. The one this modifier needs is always counted.
    floor: the orb's lowest modifier level, one of ORBS."""
    mods = load()["items"][page]["mods"]
    mine = mods[mod]
    runes = {"", mine.get("rune", ""), *runes}

    def rolls(at: int) -> bool:
        one = mods[at]
        return at not in never and not one.get("only") and not one.get("desecrated") and one.get("rune", "") in runes

    can = [mine["tiers"][at - 1] for at in rollable(mine, level, floor) if at in tiers] if rolls(mod) else []
    weight = sum(tier[2] for tier in can)
    if not weight:
        return 0, 0, ""
    every = sum(tier[2] for at, one in enumerate(mods) if one["side"] == mine["side"] and rolls(at)
                for tier in (one["tiers"][each - 1] for each in rollable(one, level, floor)))
    found = {tier[3] for tier in can}
    return weight, weight / every, next((WEIGHT_FROM[one] for one in ("unknown", "borrowed") if one in found), "")


def limits_of(lines: list[str]) -> list[int]:
    """How many more or fewer prefixes and suffixes an item's lines allow."""
    out = [0, 0]
    for amount, side in re.findall(r"([+-]\d+)(?:\([^)]*\))? (Prefix|Suffix) Modifiers? allowed", "\n".join(lines)):
        out[side == "Suffix"] += int(amount)
    return out


def fits(material: str, page: str) -> bool:
    """Whether a material works on an item type, by their tags."""
    have = {"any", *rules()["types"][page]}
    return any(have >= set(tags.split()) for tags in rules()["materials"][material]["tags"])


def why_not(names: list[str], page: str) -> str:
    """Why the planner can't use these materials on this item type at all. Empty if it can."""
    known = rules()["materials"]
    for name in names:
        row = known.get(name)
        if not row:
            return f"There's no crafting material called {name}"
        if not fits(name, page):
            return f"{name} doesn't work on {load()['items'][page]['name']}"
        if row["status"] != "works":
            return f"{name}: {row.get('why') or 'the planner does not know this one yet'}"
    return ""


def materials_for(page: str, rarity: str = "") -> list[str]:
    """Every material the planner can use on an item type, and on one rarity of it ("magic")."""
    return [name for name, row in rules()["materials"].items()
            if row["status"] == "works" and fits(name, page) and (not rarity or not row["rarity"] or rarity in row["rarity"])]


def more_quality(lines: list[str]) -> int:
    """How far a base's quality can go over the usual 20%. The modifier that does the same is the solver's to follow."""
    return sum(int(amount) for amount in re.findall(r"(\d+)(?:\([^)]*\))?% to Maximum Quality \(implicit\)", "\n".join(lines)))


def base_rules(name: str) -> dict:
    """What the solver needs to know of a base that isn't like the others: how many modifiers fit, and what it can't roll."""
    base = rules()["bases"].get(name, {})
    more = {"sockets": base["sockets"]} if "sockets" in base else {}
    return more | {"limits": base.get("limits", [0, 0]), "never": base.get("never", []), "more_quality": base.get("quality", 0)}


def check_step(engine: Engine, page: str, use: list[str], **item) -> dict:
    """A step of the player's own, on an item in the craft solved last: if it's possible, and what it gives.

    item is what "next" takes. See solver/README.md for the answer.
    """
    if why := why_not(use, page):
        return {"possible": False, "why": why}
    return engine.ask(cmd="next", use=use, ways=1, **item)["yours"]


# ------------------------------------------------------- an item from the game

_RANGE = r"(-?[\d.]+)(?:\(([^()]*)\))?"
_PAGES = {
    "Amulet": "Amulets", "Belt": "Belts", "Body Armour": "Body_Armours", "Boots": "Boots", "Bow": "Bows", "Buckler": "Bucklers",
    "Charm": "Charms", "Claw": "Claws", "CrestShield": "Crest_Shields", "Crossbow": "Crossbows", "Dagger": "Daggers", "Flail": "Flails",
    "Focus": "Foci", "Gloves": "Gloves", "Helmet": "Helmets", "One Hand Axe": "One_Hand_Axes", "One Hand Mace": "One_Hand_Maces",
    "One Hand Sword": "One_Hand_Swords", "Warstaff": "Quarterstaves", "Quiver": "Quivers", "Ring": "Rings", "Sceptre": "Sceptres",
    "Spear": "Spears", "Staff": "Staves", "Talisman": "Talismans", "Targe": "Targes", "Shield": "Tower_Shields", "TrapTool": "Traps",
    "Two Hand Axe": "Two_Hand_Axes", "Two Hand Mace": "Two_Hand_Maces", "Two Hand Sword": "Two_Hand_Swords", "Wand": "Wands",
}  # fmt: skip
_LOCKED = {"twice corrupted", "mirrored", "sanctified"}


def page_of(item: itemparser.Item) -> str | None:
    """Which of our item types an item is."""
    pages = load()["items"]
    if item.base in pages:  # a Ruby, or a Time-Lost one
        return item.base
    if "Grasping Mail" in item.base:  # it rolls what rings can, too
        return "Grasping_Mail"
    if "Flask" in item.base:
        return "Life_Flasks" if "Life" in item.base else "Mana_Flasks"
    page = _PAGES.get(item.category or "")
    if page in pages or not page:
        return page
    parts = [short for name, short in (("armour", "str"), ("evasion", "dex"), ("energy_shield", "int")) if item.props.get(name)]
    page = "_".join([page, *parts])
    return page if page in pages else None


@functools.cache
def _patterns(page: str) -> dict[str, list[tuple[int, int, list[tuple[float, float]]]]]:
    """Every tier's possible numbers, by the words around them."""
    out: dict[str, list] = {}
    for index, mod in enumerate(load()["items"][page]["mods"]):
        for tier, entry in enumerate(mod["tiers"], 1):
            numbers = []
            for found in _NUMBER.findall(entry[1]):
                ends = re.fullmatch(r"\((-?[\d.]+)-(-?[\d.]+)\)", found)
                ends = [float(end) for end in ends.groups()] if ends else [float(found)] * 2
                numbers.append((min(ends), max(ends)))
            out.setdefault(_words(series(entry[1])), []).append((index, tier, numbers))
    return out


def _words(text: str) -> str:
    return " ".join(text.replace("+", "").replace("-#", "#").lower().split())


def _find(page: str, lines: list[str], side: int | None, kind: str, tier: int | None) -> tuple[int, int, bool] | None:
    """The modifier and tier that a line from the game shows, and whether its numbers fit that tier."""
    text, shown = "\n".join(lines).removesuffix(itemparser.UNSCALABLE), []

    def number(match: re.Match) -> str:
        ends = re.fullmatch(r"(-?[\d.]+)-(-?[\d.]+)", match[2] or "")
        # The range in brackets is the tier's own, also when quality has raised the number before it
        shown.append(sum(map(float, ends.groups())) / 2 if ends else abs(float(match[1])))
        return "#"

    words = _words(re.sub(_RANGE, number, text))
    best = None
    mods = load()["items"][page]["mods"]
    for index, number_, ranges in _patterns(page).get(words, ()):
        mod = mods[index]
        if (side is not None and mod["side"] != side) or len(ranges) != len(shown):
            continue
        if mod.get("desecrated") and kind not in ("desecrated", "fractured", "explicit"):
            continue
        off = sum(max(0, low - 0.051 - x, x - high - 0.051) / max(1, high) for x, (low, high) in zip(shown, ranges))
        special = bool(mod.get("only")) and kind != ("fractured" if mod.get("blood") else "crafted") or bool(mod.get("rune"))
        rank = (round(off, 6), bool(mod.get("desecrated")) != (kind == "desecrated"), special, tier is not None and number_ != tier)
        if best is None or rank < best[0]:
            best = rank, index, number_
    return (best[1], best[2], best[0][0] == 0) if best else None


def _enchants(page: str, lines: list[str]) -> list[list]:
    """The corruption enchantments an item has: their place in the list, and if they're upgraded."""
    have = {_words(series(re.sub(r"\([^()]*\)", "", line))): [float(x) for x in re.findall(r"\d+(?:\.\d+)?", re.sub(r"\([^()]*\)", "", line))] for line in lines}
    out = []
    for at, one in enumerate(load()["items"][page]["enchants"]):
        for text, upgraded in ((one["text"], False), (one.get("upgraded") or "", True)):
            numbers = have.get(_words(series(text))) if text else None
            if numbers is None:
                continue
            ends = [[float(x) for x in found.strip("()").split("-")] for found in _NUMBER.findall(text)]
            if all(min(low_high) - 0.05 <= x <= max(low_high) + 0.05 for x, low_high in zip(numbers, ends)):
                out.append([at, upgraded])
    return out


def read_item(text: str) -> dict:
    """An item copied in the game (Ctrl+C, or better Ctrl+Alt+C), ready for the solver and for JSON.

    {"item": "Rings", "base": "Gold Ring", "rarity": "Rare", "level": 82, "mods": [
        {"mod": 14, "tier": 2, "side": "suffix", "text": "...", "fractured": true}], "unread": []}
    A modifier we don't know has no "mod". "unsure" marks one whose numbers fit no tier.
    """
    try:
        found = itemparser.parse_item(text)
    except itemparser.NotAnItem as error:
        raise CraftError(str(error)) from None
    page = page_of(found)
    if not page:
        raise CraftError(f"The planner doesn't know how to craft this kind of item: {found.base}")
    if found.rarity not in ("Normal", "Magic", "Rare"):
        raise CraftError(f"A {found.rarity.lower()} item can't be crafted this way")
    lines = [itemparser._strip_suffix(line.strip()) for line in text.splitlines()]
    for rule in rules()["lines"]:
        if rule["status"] == "missing" and any(re.fullmatch(rule["line"], _NUMBER.sub("#", line)) for line in lines):
            raise CraftError(rule["why"])
    if "Can be modified while Corrupted" in lines:
        found.flags -= {"corrupted", "twice corrupted"}
    corrupted = "corrupted" in found.flags and "twice corrupted" not in found.flags
    if locked := sorted(_LOCKED & found.flags):
        raise CraftError(f"This item is {locked[0]}, so it can't be changed any more")
    if found.unidentified:
        raise CraftError("Identify the item first")
    if re.search(r"(?m)^Unrevealed|Unrevealed (Prefix|Suffix)|Desecrated (Prefix|Suffix)$", text):
        raise CraftError("Reveal the desecrated modifier first")
    base = rules()["bases"].get(found.base, {})
    # The base's own limits, whatever language its lines are in, and the ones that runes and modifiers add
    runes = [rune for rune, line in RUNE_LINES.items() if f"{line} (rune)" in text]
    others = [line.strip() for line in text.splitlines() if not line.strip().endswith("(rune)")]
    limits, own = limits_of(others), base.get("limits", [0, 0])
    # The place that a liquid emotion adds to a jewel is the solver's to follow
    grown = page in load()["items"] and load()["items"][page]["kind"] == "jewel" and sum(limits) == sum(own) + 1
    if grown:
        limits = list(own)
    if limits != own:
        raise CraftError("A modifier on this item changes how many modifiers fit, and losing it would change that again. The planner can't follow that yet")
    out = {"item": page, "type": load()["items"][page]["name"], "name": found.name, "base": found.base, "rarity": found.rarity,
           "level": found.item_level or 82, "quality": found.quality or 0, "detailed": bool(found.counts), "limits": limits, "runes": runes, "sockets": max(found.sockets, base.get("sockets", load()["items"][page]["sockets"])), "corrupted": corrupted, "enchants": _enchants(page, lines) if corrupted else [], "never": base.get("never", []), "more_quality": more_quality(text.splitlines()), "mods": [], "unread": []}  # fmt: skip

    def add(lines: list[str], side: int | None, kind: str, tier: int | None) -> bool:
        hit = _find(page, lines, side, kind, tier)
        if not hit and side is None:
            return False
        entry: dict = {"text": "\n".join(lines)}
        if hit:
            entry |= {"mod": hit[0], "tier": hit[1]} | ({} if hit[2] else {"unsure": True})
            side = load()["items"][page]["mods"][hit[0]]["side"]
        else:
            out["unread"].append(entry["text"])
        entry["side"] = "suffix" if side else "prefix"
        if kind in ("fractured", "desecrated", "crafted"):
            entry[kind] = True
        out["mods"].append(entry)
        return True

    for section in re.split(r"(?m)^--------\s*$", text.replace("\u200b", ""))[1:]:
        lines = [line.strip() for line in section.splitlines() if line.strip()]
        if out["detailed"]:
            blocks: list[tuple[str, list[str]]] = []
            for line in lines:
                if line.startswith("{") and line.endswith("}"):
                    blocks.append((line, []))
                elif blocks and not line.startswith("("):
                    blocks[-1][1].append(line)
            for header, body in blocks:
                kind, affix, tier, _ = itemparser._parse_header(header)
                if affix and body:
                    marks = {mark for line in body for ending, mark in itemparser.LINE_SUFFIXES.items() if line.endswith(ending)}
                    add([itemparser._strip_suffix(line) for line in body], int(affix == "suffix"), kind if kind != "explicit" or not marks else marks.pop(), tier)
            continue
        at = 0
        while at < len(lines):
            kind = next((mark for ending, mark in itemparser.LINE_SUFFIXES.items() if lines[at].endswith(ending)), "explicit")
            if kind in ("implicit", "enchant", "rune"):
                at += 1
                continue
            rest = [itemparser._strip_suffix(line) for line in lines[at : at + 3]]
            at += next((size for size in (3, 2, 1) if len(rest) >= size and add(rest[:size], None, kind, None)), 0) or 1
    if not out["detailed"]:
        out["unread"] += found.unknown
    if len(out["mods"]) < len(out["unread"]) or (found.rarity != "Normal" and not out["mods"]):
        raise CraftError("Couldn't read this item's modifiers. Copy it again with Ctrl+Alt+C")
    return out


def ending(read: dict, finish: dict) -> str:
    """How far a corrupted item is with the corrupted finish that's wanted. Empty for one that isn't corrupted."""
    if not read["corrupted"]:
        return ""
    want = finish.get("enchant")
    if want is None:
        return "corrupted"
    if [want, True] in read["enchants"] or ([want, False] in read["enchants"] and not finish.get("upgraded") and not finish.get("siphon")):
        return "finished"
    return "enchanted" if [want, False] in read["enchants"] else "corrupted"


def start_from(read: dict) -> dict:
    """What the solver needs to know of an item that read_item() has read."""
    out = {"level": read["level"], "limits": read["limits"], "never": read["never"], "runes": read["runes"], "more_quality": read["more_quality"], "sockets": read["sockets"]}
    if read["rarity"] == "Normal":
        return out | ({"from": {"white": True, "runes": read["runes"], "mods": []}} if read["runes"] else {})
    keep = ("mod", "tier", "side", "fractured", "desecrated", "crafted")
    end = {"end": "corrupted"} if read["corrupted"] else {}
    return out | {"from": end | {"rare": read["rarity"] == "Rare", "runes": read["runes"], "mods": [{key: mod[key] for key in keep if key in mod} for mod in read["mods"]]}}


# ---------------------------------------------------------------- in words


def odds(chance: float) -> str:
    """0.14 is "1 in 7"."""
    if chance >= 0.995:
        return "always" if chance > 0.9999 else "over 99%"
    if chance >= 0.2:
        return f"{chance:.0%}"
    return f"1 in {1 / chance:,.0f}" if chance > 0 else "never"


def price(ex: float) -> str:
    divine = load()["divine"]
    if ex >= divine:
        div = ex / divine
        return f"{div:,.0f} div" if div >= 20 else f"{div:.1f} div"
    return f"{ex:,.0f} ex" if ex >= 10 else f"{ex:.1f} ex"


def names(item: str, mods: list[int]) -> str:
    """What the modifiers are called, short enough for a sentence."""
    known = load()["items"][item]["mods"]
    return ", ".join(one_line(series(known[mod]["tiers"][0][1])).replace("#", "").replace("+", "").replace("%", "").strip(" ,") for mod in mods)


def materials(move: dict) -> str:
    return " + ".join(f"{uses:.0f} {name}" if uses > 1 else name for name, uses in move["use"])


def have(item: str, state: dict) -> str:
    """An item in the solver's terms, in words."""
    if state.get("white"):
        return "white with " + " and ".join(state.get("runes", []))
    parts = [names(item, state["good"])] if state["good"] else []
    if state["low"]:
        parts.append("too low " + names(item, state["low"]))
    if state.get("near"):
        parts.append("one tier too low " + names(item, state["near"]))
    if state.get("like"):
        parts.append("another element in place of " + names(item, state["like"]))
    for count, side in zip(state["junk"], ("prefix", "suffix")):
        if count:
            parts.append(f"{count} unwanted {side}{'es' if count > 1 else ''}")
    for mark in ("fractured", "desecrated"):
        if mark in state:
            what = state[mark]
            parts.append(f"{mark} " + (f"unwanted {what}" if isinstance(what, str) else names(item, [what])))
    kind = {"corrupted": "corrupted ", "enchanted": "corrupted, enchanted ", "finished": "corrupted, finished "}.get(state.get("end", ""), "")
    return kind + ("rare" if state["rare"] else "blue") + " with " + (", ".join(parts) or "nothing")


def report(plan: dict) -> str:
    """The plan as text."""
    item = plan["item"]
    info = load()["items"][item]
    sim = plan["simulated"]
    out = [f"{info['name']}, item level {plan['level']:.0f}"]
    for mod, tier in plan["want"]:
        entry = info["mods"][mod]
        out.append(f"  {'suffix' if entry['side'] else 'prefix'}  {one_line(entry['tiers'][0][1])}" + (f"  (tier {tier} or better)" if tier > 1 else ""))
    out += ["", f"Costs about {price(plan['cost'])} on average and {plan['clicks']:,.0f} clicks, with {plan['bases']:,.0f} bases.",
            f"Of {sim['runs']:,.0f} simulated crafts, half cost under {price(sim['half'])}, 1 in 10 under {price(sim['lucky'])}, 1 in 10 over {price(sim['unlucky'])}."]
    if plan["guessed"]:
        out.append(f"Nobody has measured how often these roll, so this is a guess: {names(item, plan['guessed'])}")
    if plan["borrowed"]:
        out.append(f"Odds taken from similar items: {names(item, plan['borrowed'])}")
    if mine := plan.get("from"):
        verdict = "isn't worth finishing, so start over" if mine["do"] == "start_over" else f"finishes {odds(mine['finish'])} before you'd start over"
        out.append(f"Your item ({have(item, mine['have'])}) {verdict}.")
    out += ["", f"{'New base' if mine else 'Start'}: {plan['start']} on a white base."]
    for number, stage in enumerate(plan["stages"], 1):
        if not stage["moves"]:
            out.append(f"{number}. Finished.")
            continue
        title = "Blue" if not stage["rare"] else "Rare"
        out.append(f"{number}. {title} with {names(item, stage['good']) or 'none of them yet'}: {price(stage['left'])} left, {odds(stage['finish'])} to finish this one")
        for move in stage["moves"]:
            text = f"     {materials(move['move'])}  ({have(item, move['on'])}): "
            bits = []
            if move["up"] > 0.0005:
                bits.append(f"{odds(move['up'])} adds a wanted one")
            if move["down"] > 0.0005:
                bits.append(f"{odds(move['down'])} loses one")
            out.append(text + (", ".join(bits) or "clears the way") + f". Used {move['uses']:,.1f} times")
    out += ["", "Where the money goes:"]
    out += [f"  {price(ex):>9}  {uses:,.1f} x {name}" for name, uses, ex in plan["materials"][:10]]
    return "\n".join(out)


def change(item: str, before: dict, after: dict) -> str:
    """What is different about an item after a step."""
    good, now = set(before["good"]), set(after["good"])
    parts = [f"adds {names(item, sorted(now - good))}"] * bool(now - good) + [f"loses {names(item, sorted(good - now))}"] * bool(good - now)
    return " and ".join(parts) or "no wanted change"


def report_way(item: str, before: dict | None, way: dict, mark: str = "") -> list[str]:
    """A step as text, with what can come of it."""
    chances: dict[str, float] = {}
    for one in way["outcomes"]:
        what = change(item, before, one["item"]) if before else have(item, one["item"])
        chances[what] = chances.get(what, 0) + one["chance"]
    if way["ruined"] > 0.0005:
        chances["ruined"] = way["ruined"]
    out = [f"{materials(way['move'])}: {price(way['move']['cost'])} now, {price(way['spend'])} to finish on average{mark}"]
    if way.get("takes"):
        out.append(f"  Careful: {odds(way['takes'])} takes up a {way['takes_side']} for good")
    if way.get("loses"):
        out.append(f"  Careful: {odds(way['loses'])} loses a modifier you want" + (", or the item" if way["ruined"] > 0.0005 else ""))
    return out + [f"  {odds(chance):>10}  {what}" for what, chance in sorted(chances.items(), key=lambda pair: -pair[1])]


def report_step(item: str, before: dict | None, yours: dict) -> str:
    """A step of the player's own, as text."""
    if not yours["possible"]:
        return f"Not possible. {yours['why']}."
    out = report_way(item, before, yours)
    if yours.get("unpriced"):
        out.append(f"No price known for {', '.join(yours['unpriced'])}, so it isn't counted.")
    return "\n".join(out)


def report_next(item: str, answer: dict, most: int = 4) -> str:
    """What to do with one item, as text."""
    before = answer.get("have")
    out = [f"You have a {have(item, before)}." if before else "You have a white base."]
    if answer["do"] == "done":
        return out[0] + " It's finished."
    if answer["do"] == "start_over":
        out.append(f"Start over with a new base, {price(answer['spend'])} from the finished item on average. Other ways:")
    for number, way in enumerate(answer["ways"][:most]):
        best = " (best)" if number == 0 and answer["do"] == "use" else ""
        out += report_way(item, before, way, best)
    return "\n".join(out)
