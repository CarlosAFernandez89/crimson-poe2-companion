"""One craft being played: the item, what it's for, every step so far, and what a step can lead to.

The solver only counts unwanted modifiers. This keeps the item itself, with a text for each one.
"""

from __future__ import annotations

import copy
import random
import re
from dataclasses import asdict, dataclass, field

from . import crafting

SIDES = ("prefix", "suffix")
MARKS = ("fractured", "desecrated", "crafted")
BREACH = "Essence of the Breach"
NEW_BASE = "new base"
MOST_UNDO = 300


# ------------------------------------------------------------------ in words


def odds(chance: float) -> str:
    """0.14 is "14%" and 0.004 is "1 in 250"."""
    if chance >= 0.9985:
        return "Always"
    if chance >= 0.995:
        return "Over 99%"
    if chance >= 0.1:
        return f"{chance:.0%}"
    return f"1 in {1 / chance:,.0f}" if chance > 0 else "Never"


def money(exalted: float, divine: float) -> str:
    if exalted >= divine:
        amount = exalted / divine
        return f"{amount:,.0f} div" if amount >= 20 else f"{amount:.1f} div"
    if exalted <= 0:
        return "0 ex"
    return f"{exalted:,.0f} ex" if exalted >= 10 else f"{exalted:.1f} ex"


def mods_of(page: str) -> list[dict]:
    return crafting.load()["items"][page]["mods"]


def line(text: str) -> str:
    return text.replace("\n", ", ")


def short(page: str, mod: int) -> str:
    """A modifier's name without its numbers: "Cold damage to Attacks"."""
    text = crafting.series(line(mods_of(page)[mod]["tiers"][0][1]))
    text = re.sub(r"^Adds # to # ", "", text)
    text = re.sub(r"^[+#%. ]+(to |increased )?", "", text)
    text = " ".join(re.sub(r"[#%]", "", text).split())
    return text[:1].upper() + text[1:]


def many(count: int, side: int) -> str:
    """"an unwanted prefix" or "2 unwanted suffixes"."""
    return f"{count} unwanted {SIDES[side]}es" if count > 1 else f"unwanted {SIDES[side]}"


def uses(move: dict) -> str:
    return " + ".join(f"{count:.0f} {name}" if count > 1 else name for name, count in move["use"])


# --------------------------------------------------------------- the setup


@dataclass
class Craft:
    """What to make, and on what."""

    page: str
    base: str = ""  # its name, when it's known
    level: int = 82
    cost: float = 5  # of a white base, in Exalted Orbs
    want: list[list[int]] = field(default_factory=list)  # modifier and the lowest tier that's good enough
    limits: list[int] = field(default_factory=lambda: [0, 0])
    never: list[int] = field(default_factory=list)
    more_quality: int = 0
    runes: list[str] = field(default_factory=list)
    careful: bool = False
    breach: bool = False  # the plan may give up a prefix for more quality

    @property
    def info(self) -> dict:
        return crafting.load()["items"][self.page]

    @property
    def title(self) -> str:
        return self.base or self.info["name"]

    def on_base(self, name: str) -> None:
        """Takes over what's special about a base."""
        rules = crafting.base_rules(name)
        self.base, self.limits = name, list(rules["limits"])
        self.never, self.more_quality = list(rules["never"]), rules["more_quality"]

    def room(self, side: int, rare: bool = True) -> int:
        """How many prefixes or suffixes fit."""
        cap = (self.info["cap"] or 1) if rare else 1
        return max(0, cap + self.limits[side]) + (side == 1 and rare and crafting.RUNES[0] in self.runes)

    def request(self, prices: dict[str, float]) -> dict:
        return {
            "cmd": "solve", "item": self.page, "want": self.want, "level": self.level, "base": self.cost,
            "limits": self.limits, "never": self.never, "more_quality": self.more_quality, "runes": self.runes,
            "careful": self.careful, "allow": [BREACH] if self.breach else [], "prices": prices, "seconds": 1,
        }  # fmt: skip


# ------------------------------------------------------------- what can happen


@dataclass
class Result:
    """One thing that can come of a step."""

    chance: float
    text: str
    item: dict | None  # as the solver describes it, or None when the item is ruined
    up: bool = False  # closer to what's wanted
    down: bool = False
    do: str = "start_over"
    then: str = ""
    spend: float = 0
    left: float = 0


@dataclass
class Way:
    """A step that can be taken now."""

    key: str  # stays the same while the item does
    move: dict
    left: float  # to finish, clicks included. This decides which is best
    spend: float  # the same in currency alone
    chance: float = 0  # to add a wanted modifier
    loses: float = 0
    ruined: float = 0
    takes: float = 0  # a prefix or suffix, for good
    takes_side: str = ""
    room: tuple[float, float] | None = None  # where a bone's modifier goes
    best: bool = False
    own: bool = False
    outcomes: list[dict] = field(default_factory=list)

    @property
    def now(self) -> float:
        return self.move["cost"]

    @property
    def names(self) -> list[str]:
        return [name for name, _ in self.move["use"]]


EMPTY = {"rare": False, "good": [], "low": [], "junk": [0, 0]}


def _side_of(page: str, mark) -> int | None:
    """Which side a mark is on. The solver writes "suffix", or the wanted modifier's number."""
    return None if mark is None else SIDES.index(mark) if isinstance(mark, str) else mods_of(page)[mark]["side"]


def difference(page: str, before: dict | None, after: dict) -> tuple[str, bool, bool]:
    """What a step changed, in words, and whether it's for the better or the worse."""
    old = before or EMPTY
    parts, up, down = [], 0, 0
    junk = [now - was for now, was in zip(after["junk"], old["junk"])]
    quality = after.get("more_quality") and not old.get("more_quality")
    if quality:
        parts.append("+20% to Maximum Quality, fractured")
        junk[0] -= 1
    new_mark = {name for name in ("desecrated", "crafted", "second")
                if name in after and after[name] != old.get(name)}  # fmt: skip
    fresh_desecrated = after.get("desecrated") if "desecrated" in new_mark else None
    # An unwanted modifier that had a mark tells which one went
    gone = [next((name for name in ("desecrated", "crafted") if old.get(name) == side and name not in after), "") for side in SIDES]
    for mod in dict.fromkeys([*old["good"], *old["low"], *after["good"], *after["low"]]):
        was = 1 if mod in old["good"] else 2 if mod in old["low"] else 0
        now = 1 if mod in after["good"] else 2 if mod in after["low"] else 0
        if was == now:
            continue
        name = short(page, mod)
        if now == 1:
            parts.append(f"+ {name}")
            up += 1
        elif was == 1:
            parts.append(f"loses {name}")
            down += 1
        elif now == 2:
            parts.append(f"+ {name}, but too low")
        else:
            parts.append(f"removes the low {name}")
    for side in (0, 1):
        if junk[side] > 0:
            what = many(junk[side], side)
            if fresh_desecrated == SIDES[side]:
                what += ", desecrated"
            parts.append(f"+ {what}")
        elif gone[side]:
            parts.append(f"removes the {gone[side]} {SIDES[side]}")
        elif junk[side] < 0:
            parts.append("removes " + ("an " if junk[side] == -1 else "") + many(-junk[side], side))
    if "fractured" in after and "fractured" not in old and not quality:
        mark = after["fractured"]
        parts.append("fractures " + (f"an unwanted {mark}" if isinstance(mark, str) else short(page, mark)))
    for name in ("desecrated", "crafted"):
        if old.get(name) in after["good"] and name not in after:
            parts.append(f"{short(page, old[name])} rolls again")
    if not parts and before is not None:
        if fresh_desecrated in SIDES:
            parts.append(f"swaps an unwanted {fresh_desecrated} for a desecrated one")
        elif after.get("runes", []) != old.get("runes", []):
            parts.append("the rune is in")
    if before is not None and after["rare"] and not old["rare"]:
        parts.append("the item turns rare")
    return ", ".join(parts) or "Nothing useful changes", up > down, down > up


def read_way(page: str, before: dict | None, way: dict, key: str) -> Way:
    """The solver's answer for one step, ready to show."""
    have = len(before["good"]) if before else 0
    out = Way(key, way["move"], way["left"], way["spend"], ruined=way["ruined"], outcomes=way["outcomes"],
              loses=way.get("loses", 0), takes=way.get("takes", 0), takes_side=way.get("takes_side", ""))  # fmt: skip
    out.chance = sum(one["chance"] for one in way["outcomes"] if len(one["item"]["good"]) > have)
    if "bone" in way["move"]["kind"] and before and "desecrated" not in before:
        sides = [0.0, 0.0]
        for one in way["outcomes"]:
            side = _side_of(page, one["item"].get("desecrated"))
            if side is not None:
                sides[side] += one["chance"]
        if total := sum(sides):
            out.room = sides[0] / total, sides[1] / total
    return out


def results(page: str, before: dict | None, way: Way, doing: str = "use") -> list[Result]:
    """What can come of a step, the best first."""
    out = []
    for one in way.outcomes:
        text, up, down = difference(page, before, one["item"])
        then = one["do"]
        down = down or then == "start_over" and not up and before is not None and doing != "start_over"
        out.append(Result(one["chance"], text, one["item"], up, down, then, " + ".join(one.get("then", [])), one["spend"], one["left"]))
    if way.ruined > 0.0005:
        out.append(Result(way.ruined, "Ruined: a modifier you can't remove is in the way", None, down=True))
    total = sum(one.chance for one in out) or 1
    for one in out:
        one.chance /= total
    return sorted(out, key=lambda one: (one.item is None, one.left))


@dataclass
class Step:
    """One of the steps to the finished item, when each goes well."""

    way: Way
    need: str  # what has to come of it
    chance: float  # of that or something better
    have: int  # how many of the wanted modifiers are on the item then
    misses: list[tuple[float, str]]  # what to do otherwise, the likeliest first
    spend: float  # to get past it, with everything that goes wrong on average
    clicks: float


def need(page: str, before: dict | None, goal: dict, chance: float, better: float) -> str:
    """What a step has to give. A place that only has to be filled takes anything."""
    text, up, _down = difference(page, before, goal)
    parts = re.findall(r"\+ (\d+ )?unwanted (prefix|suffix)(?:es)?(, desecrated)?", text)
    if up or not parts or re.sub(r"\+ (\d+ )?unwanted (prefix|suffix)(es)?(, desecrated)?|, |the item turns rare", "", text):
        return text[:1].upper() + text[1:]
    if chance + better >= 0.9985:
        return "Any result is fine"
    words = " and ".join(f"any {count}{'desecrated ' if marked else ''}{side}{'es' if count else ''}" for count, side, marked in parts)
    return words[:1].upper() + words[1:] + (", or one you want" if better > 0.0005 else "")


def read_route(page: str, answer: dict) -> list[Step]:
    """The solver's steps to the finished item, ready to show."""
    out = []
    for index, step in enumerate(answer["steps"]):
        before, goal = step.get("have"), step["goal"]
        way = read_way(page, before, step, str(index))
        found = results(page, before, way)
        aim = next(one for one in found if one.item == goal)
        good = [one for one in found if one.item is not None and one.left <= aim.left * 1.0001]
        misses: dict[str, float] = {}
        for one in found:
            if one in good:
                continue
            if one.item is None or one.do == "start_over":
                what = "start over with a new base"
            else:
                what = "do this again" if one.then == " + ".join(way.names) else f"go on with {one.then}"
            misses[what] = misses.get(what, 0) + one.chance
        after = answer["steps"][index + 1] if index + 1 < len(answer["steps"]) else {"left": 0, "spend": 0}
        spend = step["spend"] - after["spend"]
        clicks = (step["left"] - after["left"] - spend) / answer["effort"] if answer["effort"] else 1
        chance = sum(one.chance for one in good)
        out.append(Step(way, need(page, before, goal, aim.chance, chance - aim.chance), chance, len(goal["good"]),
                        sorted(((share, what) for what, share in misses.items()), reverse=True), max(spend, way.now), max(clicks, 1)))  # fmt: skip
    return out


# -------------------------------------------------------------- the play


@dataclass
class Entry:
    """A modifier on the item."""

    side: int
    text: str
    mod: int | None = None  # None when nobody knows which
    tier: int | None = None
    about: bool = False  # the tier is only the lowest it can be
    fractured: bool = False
    desecrated: bool = False
    crafted: bool = False
    fresh: bool = False  # new since the last step


class Play:
    """A craft in progress."""

    def __init__(self, craft: Craft):
        self.craft = craft
        self.entries: list[Entry] = []
        self.have: dict | None = None  # the solver's words for the item. None is a white base
        self.name = ""
        self.spent = 0.0
        self.clicks = self.bases = 0
        self.log: list[list[str]] = []
        self.last = ""
        self.undo: list[dict] = []

    # ---- saving

    _KEPT = ("have", "name", "spent", "clicks", "bases", "log", "last")

    def snapshot(self) -> dict:
        return copy.deepcopy({key: getattr(self, key) for key in self._KEPT}) | {"entries": [asdict(one) for one in self.entries]}

    def restore(self, state: dict) -> None:
        for key in self._KEPT:
            setattr(self, key, state[key])
        self.entries = [Entry(**one) for one in state["entries"]]

    def keep(self) -> None:
        """Remember this moment, to undo to."""
        self.undo = [*self.undo[-MOST_UNDO:], self.snapshot()]

    def step_back(self) -> bool:
        if self.undo:
            self.restore(self.undo.pop())
            return True
        return False

    def to_json(self) -> dict:
        data = crafting.load()
        return {"data": [data["game_version"], data["weights_from"]], "craft": asdict(self.craft), "play": self.snapshot()}

    @classmethod
    def from_json(cls, saved: dict) -> Play | None:
        """None when it was saved with other data, where the modifiers have other numbers."""
        data = crafting.load()
        try:
            if saved["data"] != [data["game_version"], data["weights_from"]]:
                return None
            play = cls(Craft(**saved["craft"]))
            play.restore(saved["play"])
            play.craft.info  # the item type is still there
            return play
        except (KeyError, TypeError, ValueError):
            return None

    # ---- the item

    def target(self, mod: int | None) -> int | None:
        """Which wanted modifier's place one takes: itself, or one of its kind."""
        if mod is None:
            return None
        mods = mods_of(self.craft.page)
        for place, (wanted, _tier) in enumerate(self.craft.want):
            if wanted == mod:
                return place
        mine = mods[mod]
        if not mine.get("desecrated"):
            for place, (wanted, _tier) in enumerate(self.craft.want):
                if mods[wanted]["family"] == mine["family"] and mods[wanted]["side"] == mine["side"]:
                    return place
        return None

    def grade(self, entry: Entry) -> int:
        """1 for a wanted modifier, 2 for one that's too low, 0 for any other."""
        place = self.target(entry.mod)
        if place is None:
            return 0
        mod, tier = self.craft.want[place]
        return 1 if entry.mod == mod and (entry.tier or 1) <= tier else 2

    def here(self) -> dict:
        """What the solver needs to know of the item."""
        if self.have is None:
            return {"fresh": True}
        mods = []
        for one in self.entries:
            mods.append({"side": SIDES[one.side]} | ({} if one.mod is None else {"mod": one.mod, "tier": one.tier or 1})
                        | {mark: True for mark in MARKS if getattr(one, mark)})  # fmt: skip
        about = {"mods": mods, "rare": self.have["rare"], "runes": self.have.get("runes", [])}
        return about if self.have.get("new") else about | {"have": self.have}

    def load(self, read: dict) -> None:
        """Puts an item from the game on the table."""
        self.name = read["name"] if read["rarity"] == "Rare" and read["name"] != read["base"] else ""
        if read["rarity"] == "Normal":
            self.have, self.entries = None, []
            return
        self.entries = sorted((
            Entry(SIDES.index(mod["side"]), re.sub(r"\([^()]*\)", "", mod["text"]), mod.get("mod"), mod.get("tier"),
                  **{mark: True for mark in MARKS if mod.get(mark)})
            for mod in read["mods"]
        ), key=lambda one: one.side)  # fmt: skip
        # The solver puts it in its own words in the next answer
        self.have = EMPTY | {"rare": read["rarity"] == "Rare", "runes": read["runes"], "new": True}

    def start_over(self) -> None:
        self.have, self.entries, self.name = None, [], ""
        self.log.append(["New base", "", ""])
        self.last = "You start over with a new white base."

    def take(self, way: Way, result: Result, invent: bool) -> None:
        """A step was done and this came of it. invent makes up the rolls, as in a simulation."""
        self.spent += way.now
        self.clicks += 1
        if self.have is None:
            self.bases += 1
        self.log = [*self.log[-60:], [uses(way.move), result.text, "up" if result.up else "down" if result.down else ""]]
        self.last = f"{uses(way.move)}: {result.text} ({odds(result.chance).lower()})."
        if result.item is None:
            self.have, self.entries, self.name = None, [], ""
            self.last += " You need a new base."
        else:
            self.entries = self._fit(result.item, way, invent)
            self.have = result.item

    # ---- an item that fits the solver's words

    def _wanted(self, place: int, good: bool, invent: bool, floor: int) -> Entry:
        mod, tier = self.craft.want[place]
        mods = mods_of(self.craft.page)
        tiers = mods[mod]["tiers"]
        if not good and tier >= len(tiers):  # its lowest tier is fine, so it's another one of its kind
            others = [index for index, one in enumerate(mods) if index != mod and not one.get("desecrated")
                      and (one["family"], one["side"]) == (mods[mod]["family"], mods[mod]["side"])]  # fmt: skip
            if others:
                mod, tier = others[0], 0
                tiers = mods[mod]["tiers"]
        low, high = (1, tier) if good else (min(tier + 1, len(tiers)), len(tiers))
        if invent:
            return self._roll(mod, low, high, floor)
        show = high if good else low
        return Entry(mods[mod]["side"], tiers[show - 1][1], mod, show, about=True, fresh=True)

    def _roll(self, mod: int, low: int, high: int, floor: int) -> Entry:
        one = mods_of(self.craft.page)[mod]
        can = [tier for tier in range(low, high + 1) if floor <= one["tiers"][tier - 1][0] <= self.craft.level] or [high]
        tier = random.choices(can, [one["tiers"][tier - 1][2] or 1 for tier in can])[0]

        def number(match: re.Match) -> str:
            ends = float(match[1]), float(match[2])
            return f"{random.uniform(*ends):.{1 if '.' in match[0] else 0}f}"

        text = re.sub(r"\((-?[\d.]+)-(-?[\d.]+)\)", number, one["tiers"][tier - 1][1])
        return Entry(one["side"], text, mod, tier, fresh=True)

    def _unwanted(self, side: int, entries: list[Entry], floor: int, desecrated: bool) -> Entry:
        """Any modifier that could be there by chance."""
        mods = mods_of(self.craft.page)
        taken = {(mods[mod]["side"], mods[mod]["family"])
                 for mod in [*(one.mod for one in entries if one.mod is not None), *(mod for mod, _ in self.craft.want)]}  # fmt: skip
        can = [index for index, one in enumerate(mods) if one["side"] == side and not one.get("only")
               and index not in self.craft.never and (side, one["family"]) not in taken
               and one["tiers"][-1][0] <= self.craft.level]  # fmt: skip
        special = [index for index in can if mods[index].get("desecrated")]
        plain = [index for index in can if not mods[index].get("desecrated")]
        can = special if desecrated and special and random.random() < 0.5 else plain
        if not can:
            return Entry(side, f"Unwanted {SIDES[side]}", fresh=True)
        weights = [sum(tier[2] or 1 for tier in mods[index]["tiers"]) for index in can]
        mod = random.choices(can, weights)[0]
        return self._roll(mod, 1, len(mods[mod]["tiers"]), floor)

    def _fit(self, after: dict, way: Way, invent: bool) -> list[Entry]:
        """The item after a step. What the step can't tell is made up, or left open."""
        entries = [copy.copy(one) for one in self.entries]
        for one in entries:
            one.fresh = False
        names, kind = ",".join(way.names), way.move["kind"]
        blue = "start" in kind or "Transmutation" in names or "Augmentation" in names
        floor = 0
        if "Perfect" in names:
            floor = 70 if blue else 50
        elif re.search(r"Greater (Orb|Regal|Exalted|Chaos)", names):
            floor = 44 if blue else 35
        elif "Ancient" in names:
            floor = 40
        moved = False
        if "Omen of Whittling" in names and (low := self.lowest(way.move.get("side"))):
            entries.pop(self.entries.index(low))
            moved = True
        for place, (mod, _tier) in enumerate(self.craft.want):
            value = 1 if mod in after["good"] else 2 if mod in after["low"] else 0
            mine = next((one for one in entries if self.target(one.mod) == place), None)
            if mine and self.grade(mine) != value:
                entries.remove(mine)
                mine, moved = None, True
            if value and not mine:
                entries.append(self._wanted(place, value == 1, invent, 0 if kind in ("essence", "swap") else floor))
                moved = True

        def junk(side: int) -> list[Entry]:
            return [one for one in entries if one.side == side and self.target(one.mod) is None]

        was = [len(junk(0)), len(junk(1))]

        def drop(side: int) -> None:
            loose = [one for one in junk(side) if not one.fractured] or junk(side)
            marked = [one for one in loose if one.desecrated]
            if marked and "desecrated" not in after:
                loose = marked
            elif marked and len(loose) > 1 and kind != "bone_replace":
                loose = [one for one in loose if not one.desecrated]
            # Which one went is for the game to say. An unknown one makes the best guess
            entries.remove(next((one for one in loose if one.mod is None), None) or random.choice(loose))

        gift = next((one for one in self.craft.info["essences"] if one["name"] == way.names[0]), None) if kind in ("essence", "swap") else None
        for side in (0, 1):
            swaps = not moved and kind in ("chaos", "bone_replace", "abyss_bone", "forge", "swap")
            other = was[1 - side] == after["junk"][1 - side]
            if swaps and was[side] and was[side] == after["junk"][side] and not any(one.fresh for one in entries):
                if SIDES[side] == way.move["side"] if "side" in way.move else other:
                    drop(side)
            while len(junk(side)) > after["junk"][side]:
                drop(side)
            while len(junk(side)) < after["junk"][side]:
                given = gift and mods_of(self.craft.page)[gift["mod"]]["side"] == side
                if given and not any(one.mod == gift["mod"] for one in entries):
                    entries.append(self._roll(gift["mod"], gift["tier"] + 1, gift["tier"] + 1, 0))
                elif invent:
                    entries.append(self._unwanted(side, entries, floor, "bone" in kind))
                else:
                    entries.append(Entry(side, f"Unwanted {SIDES[side]}", fresh=True))
        self._mark(entries, after)
        return sorted(entries, key=lambda one: one.side)

    def _mark(self, entries: list[Entry], after: dict) -> None:
        """Which ones are fractured, desecrated and crafted."""
        family = lambda one: one.mod is not None and mods_of(self.craft.page)[one.mod]["family"]  # noqa: E731
        for name, marks in (("fractured", [after.get("fractured")]), ("desecrated", [after.get("desecrated")]),
                            ("crafted", [after.get("crafted"), after.get("second")])):  # fmt: skip
            chosen: list[Entry] = []
            for mark in marks:
                if mark is None:
                    continue
                if isinstance(mark, str):
                    can = [one for one in entries if SIDES[one.side] == mark and self.target(one.mod) is None]
                else:
                    can = [one for one in entries if self.target(one.mod) == self.target(mark)]
                can = [one for one in can if one not in chosen]
                if not can:
                    continue
                quality = after.get("more_quality") and next((one for one in can if family(one) == "LocalMaximumQuality"), None)
                chosen.append(
                    (name == "fractured" and quality) or next((one for one in can if getattr(one, name)), None)
                    or (name != "fractured" and next((one for one in can if one.fresh), None)) or random.choice(can)
                )  # fmt: skip
            for one in entries:
                setattr(one, name, any(one is mark for mark in chosen))

    def lowest(self, side: str | None = None) -> Entry | None:
        """The one Omen of Whittling removes."""
        can = [one for one in self.entries if not one.fractured and (side is None or SIDES[one.side] == side)]
        if not can or any(one.mod is None for one in self.entries):
            return None
        mods = mods_of(self.craft.page)
        return min(can, key=lambda one: mods[one.mod]["tiers"][(one.tier or 1) - 1][0])
