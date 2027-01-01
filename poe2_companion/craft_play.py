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
PUTREFACTION = "Omen of Putrefaction"
NEW_BASE = "new base"
MOST_UNDO = 300
GOOD, LOW, LIKE, NEAR = 1, 2, 3, 4  # a wanted modifier, one too low, another element's that can be turned into it, one tier too low
VALUES = {GOOD: "good", LOW: "low", LIKE: "like", NEAR: "near"}
BETTER = {0: 0, LOW: 1, NEAR: 2, LIKE: 3, GOOD: 4}

# What's only an estimate about a step, and what to do with it in the game
ABOUT = {
    "vaal": "The odds are a guess from players' counts: nothing, new modifiers, an enchantment or a socket, a quarter each, and every enchantment as likely as the others.",
    "architect": "Half of them destroy the item. The rest add an enchantment of another kind, and the planner takes each as equally likely, which is a guess.",
    "sacrifice": "It upgrades the enchantment and removes a modifier. The planner takes each modifier as equally likely.",
    "siphon": "Wear the item and kill monsters until it's full. It then removes a modifier and raises the numbers of the others. The planner takes each modifier as equally likely.",
    "putrefy": "The planner counts on six modifiers, with three choices for each. How many you really get isn't published. The item is corrupted after this.",
    "blood": "You pick the suffix it replaces. Then use the Reforging Bench. The planner takes each of the vial's modifiers as equally likely, which is a guess.",
    "upgrade": "You pick the modifier. Then use the Reforging Bench, which raises it by one tier and fractures it.",
    "flux": "If the item has more than one resistance it could turn, chance picks one.",
    "turn": "It turns all of them at once, and modifiers added later stay as they are. The rune can't come out again.",
}
LOCKED = "Hinekora's Lock shows the result first. Only use the orb if it helps. The price counts on a new Lock for each look, because any other change to the item uses it up."
RUINED = {
    "vaal": "Ruined: corrupted, with other modifiers",
    "architect": "Destroyed, or it gets another enchantment and nothing can change it any more",
    "sacrifice": "Ruined: it takes a modifier you want",
    "siphon": "Ruined: it takes a modifier you want",
    "putrefy": "Ruined: corrupted without all the modifiers you want",
}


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
    blue: bool = False  # the item stays blue, and is never given up, until two wanted modifiers are on
    breach: bool = False  # the plan may give up a prefix for more quality
    putrefy: bool = False  # and may corrupt the item with an Omen of Putrefaction
    sockets: int | None = None  # None: as many as this kind of item has
    finish: dict = field(default_factory=dict)  # what comes after the last modifier: "enchant" and "upgraded", "siphon", "rune"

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
        self.sockets = rules.get("sockets")

    @property
    def holes(self) -> int:
        """How many augment sockets it can have."""
        return self.info["sockets"] if self.sockets is None else self.sockets

    def ending(self) -> str:
        """What comes after the last modifier, in words. Empty for nothing."""
        parts = []
        if rune := self.finish.get("rune"):
            parts.append(f"{rune} turns its damage into {next(element for element, name in crafting.turning_runes(self.page).items() if name == rune)}")
        if (at := self.finish.get("enchant")) is not None:
            one = self.info["enchants"][at]
            parts.append("Corrupted with " + line(one["upgraded"] if self.finish.get("upgraded") else one["text"]))
        if self.finish.get("siphon"):
            parts.append(f"{crafting.SIPHONER}: one modifier less, and higher numbers on the others")
        return ". ".join(parts)

    def room(self, side: int, rare: bool = True) -> int:
        """How many prefixes or suffixes fit."""
        cap = (self.info["cap"] or 1) if rare else 1
        return max(0, cap + self.limits[side]) + (side == 1 and crafting.RUNES[0] in self.runes)

    def request(self, prices: dict[str, float]) -> dict:
        return {
            "cmd": "solve", "item": self.page, "want": self.want, "level": self.level, "base": self.cost,
            "limits": self.limits, "never": self.never, "more_quality": self.more_quality, "runes": self.runes,
            "careful": self.careful, "blue": self.blue, "allow": [BREACH] * self.breach + [PUTREFACTION] * self.putrefy,
            "sockets": self.holes, "finish": self.finish, "prices": prices, "seconds": 1,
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
    ends: float = 0  # to get the finish, or the enchantment before it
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

    @property
    def about(self) -> list[str]:
        """What the player should know of a step that isn't an ordinary one."""
        out = [ABOUT[self.move["kind"]]] if self.move["kind"] in ABOUT else []
        if any(name.startswith("Altered ") for name in self.names):
            out.append("The planner takes an otherworldly modifier as likely as any other desecrated one, which is a guess.")
        return out + [LOCKED] * bool(self.move.get("lock"))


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
    place = after.get("grown") if not old.get("grown") else None
    if quality:
        parts.append("+20% to Maximum Quality, fractured")
        junk[0] -= 1
    elif place:
        parts.append(f"+1 {place} allowed, fractured")
        junk[place == "prefix"] -= 1  # it takes a place on the other side
    new_mark = {name for name in ("desecrated", "crafted", "second")
                if name in after and after[name] != old.get(name)}  # fmt: skip
    fresh_desecrated = after.get("desecrated") if "desecrated" in new_mark else None
    # An unwanted modifier that had a mark tells which one went
    gone = [next((name for name in ("desecrated", "crafted") if old.get(name) == side and name not in after), "") for side in SIDES]
    worth = lambda item, mod: next((value for value, name in VALUES.items() if mod in item.get(name, [])), 0)  # noqa: E731
    for mod in dict.fromkeys(mod for item in (old, after) for name in VALUES.values() for mod in item.get(name, [])):
        was, now = worth(old, mod), worth(after, mod)
        if was == now:
            continue
        name = short(page, mod)
        if now == GOOD:
            parts.append(f"+ {name}")
            up += 1
        elif was == GOOD:
            parts.append(f"loses {name}")
            down += 1
        if now in (LIKE, NEAR):
            parts.append(f"+ one that can turn into {name}" if now == LIKE else f"+ {name}, one tier too low")
            up += was != GOOD and BETTER[now] > BETTER[was]
        elif was != GOOD and now == LOW:
            parts.append(f"+ {name}, but too low")
        elif was not in (GOOD, 0) and not now:
            parts.append(f"removes the {'low' if was != LIKE else 'one that could turn into'} {name}")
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
    if "fractured" in after and "fractured" not in old and not quality and not place:
        mark = after["fractured"]
        parts.append("fractures " + (f"an unwanted {mark}" if isinstance(mark, str) else short(page, mark)))
    if (end := after.get("end")) and end != old.get("end"):
        parts.append({"corrupted": "corrupted, and keeps its modifiers", "enchanted": "corrupted, with the enchantment you want",
                      "finished": "gets its finish"}[end])
        up, down = up + (end != "corrupted"), down + (end == "corrupted")
    for name in ("desecrated", "crafted"):
        if old.get(name) in after["good"] and name not in after:
            parts.append(f"{short(page, old[name])} rolls again")
    if not parts and before is not None:
        if fresh_desecrated in SIDES:
            parts.append(f"swaps an unwanted {fresh_desecrated} for a desecrated one")
        elif after.get("turned") and not old.get("turned"):
            parts.append("its damage is turned")
        elif after.get("runes", []) != old.get("runes", []):
            parts.append("the rune is in")
    elif not parts and after.get("white"):
        parts.append("the rune is in")
    if before is not None and after["rare"] and not old["rare"] and not old.get("white"):
        parts.append("the item turns rare")
    return ", ".join(parts) or "Nothing useful changes", up > down, down > up


def read_way(page: str, before: dict | None, way: dict, key: str) -> Way:
    """The solver's answer for one step, ready to show."""
    have = len(before["good"]) if before else 0
    out = Way(key, way["move"], way["left"], way["spend"], ruined=way["ruined"], outcomes=way["outcomes"],
              loses=way.get("loses", 0), takes=way.get("takes", 0), takes_side=way.get("takes_side", ""))  # fmt: skip
    out.chance = sum(one["chance"] for one in way["outcomes"] if len(one["item"]["good"]) > have)
    was = (before or {}).get("end")
    out.ends = sum(one["chance"] for one in way["outcomes"] if one["item"].get("end") in ("enchanted", "finished") and one["item"]["end"] != was)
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
        if way.move["kind"] == "blood":
            # It's fractured and replaces a suffix each time, so that says nothing
            text = text.split(",")[0] if up else "another of the vial's modifiers, which can't be removed"
        then = one["do"]
        down = down or then == "start_over" and not up and before is not None and doing != "start_over"
        out.append(Result(one["chance"], text, one["item"], up, down, then, " + ".join(one.get("then", [])), one["spend"], one["left"]))
    if way.ruined > 0.0005:
        out.append(Result(way.ruined, RUINED.get(way.move["kind"], "Ruined: a modifier you can't remove is in the way"), None, down=True))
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

    def value(self, mod: int | None, tier: int | None = None) -> tuple[int | None, int]:
        """Which wanted modifier's place one can take, and how good it is there."""
        if mod is None:
            return None, 0
        mods = mods_of(self.craft.page)
        mine = mods[mod]
        for place, (wanted, least) in enumerate(self.craft.want):
            if wanted == mod:
                near = (tier or 1) == least + 1 and self.craft.level <= 35 and not mine.get("only") and not mine.get("desecrated")
                return place, GOOD if (tier or 1) <= least else NEAR if near else LOW
        if mine.get("desecrated"):
            return None, 0
        turning = [crafting.load()["turns"]["damage"].get(mods[wanted].get("element")) in self.craft.runes or mods[wanted].get("made")
                   for wanted, _least in self.craft.want]  # fmt: skip
        for place, (wanted, least) in enumerate(self.craft.want):
            goal = mods[wanted]
            if (goal.get("kin") and goal["kin"] == mine.get("kin") and goal["side"] == mine["side"] and mine["element"] != "chaos"
                    and (goal["kin"].endswith("resistance") or turning[place]) and mine["steps"][(tier or 1) - 1] >= goal["steps"][least - 1]):  # fmt: skip
                return place, LIKE
        for place, (wanted, _least) in enumerate(self.craft.want):
            if mods[wanted]["family"] == mine["family"] and mods[wanted]["side"] == mine["side"]:
                return place, LOW
        return None, 0

    def places(self) -> dict[int, Entry]:
        """The best modifier on the item for each wanted one, and only that one counts."""
        out: dict[int, Entry] = {}
        for one in self.entries:
            place, value = self.value(one.mod, one.tier)
            if place is not None and (place not in out or BETTER[value] > BETTER[self.grade(out[place])]):
                out[place] = one
        return out

    def grade(self, entry: Entry) -> int:
        """GOOD, LOW, LIKE or NEAR, and 0 for a modifier that isn't wanted."""
        return self.value(entry.mod, entry.tier)[1]

    def here(self) -> dict:
        """What the solver needs to know of the item."""
        if self.have is None:
            return {"fresh": True}
        mods = []
        for one in self.entries:
            mods.append({"side": SIDES[one.side]} | ({} if one.mod is None else {"mod": one.mod, "tier": one.tier or 1})
                        | {mark: True for mark in MARKS if getattr(one, mark)})  # fmt: skip
        about = {"mods": mods, "rare": self.have["rare"], "runes": self.have.get("runes", [])} | {name: self.have[name] for name in ("end", "turned", "white") if self.have.get(name)}
        return about if self.have.get("new") else about | {"have": self.have}

    def load(self, read: dict) -> None:
        """Puts an item from the game on the table."""
        self.name = read["name"] if read["rarity"] == "Rare" and read["name"] != read["base"] else ""
        if read["rarity"] == "Normal":
            self.have, self.entries = EMPTY | {"white": True, "runes": read["runes"], "new": True} if read["runes"] else None, []
            return
        self.entries = sorted((
            Entry(SIDES.index(mod["side"]), re.sub(r"\([^()]*\)", "", mod["text"]), mod.get("mod"), mod.get("tier"),
                  **{mark: True for mark in MARKS if mod.get(mark)})
            for mod in read["mods"]
        ), key=lambda one: one.side)  # fmt: skip
        # The solver puts it in its own words in the next answer
        self.have = EMPTY | {"rare": read["rarity"] == "Rare", "runes": read["runes"], "new": True}
        if end := crafting.ending(read, self.craft.finish):
            self.have["end"] = end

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

    def _wanted(self, place: int, value: int, invent: bool, floor: int) -> Entry:
        mod, tier = self.craft.want[place]
        mods = mods_of(self.craft.page)
        good = value == GOOD
        if value == LIKE:
            least = mods[mod]["steps"][tier - 1]
            can = [(index, [at for at, step in enumerate(one["steps"], 1) if step >= least]) for index, one in enumerate(mods)
                   if self.value(index, 1) == (place, LIKE) and not any(one.get(name) for name in ("desecrated", "only", "rune"))]  # fmt: skip
            mod, tiers_ = random.choice(can)
            if invent:
                return self._roll(mod, tiers_[0], tiers_[-1], floor)
            return Entry(mods[mod]["side"], mods[mod]["tiers"][tiers_[-1] - 1][1], mod, tiers_[-1], about=True, fresh=True)
        if value == NEAR:
            return self._roll(mod, tier + 1, tier + 1, 0)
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
               and one["tiers"][-1][0] <= self.craft.level and self.value(index, 1)[0] is None and not one.get("other")
               and ("rune" not in one or one["rune"] in (self.have or EMPTY).get("runes", []))]  # fmt: skip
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
        if kind == "putrefy":
            entries = []
        self.entries = entries
        if kind in ("turn", "flux", "upgrade"):
            self._turned(after, way)

        def junk(side: int) -> list[Entry]:
            counted = [id(one) for one in self.places().values()]
            return [one for one in entries if one.side == side and id(one) not in counted]

        for place, (mod, _tier) in enumerate(self.craft.want):
            value = next((value for value, name in VALUES.items() if mod in after.get(name, [])), 0)
            # A better one leaves what was there behind as an unwanted one, if there's one more of those now
            while (mine := self.places().get(place)) and (now := self.grade(mine)) != value:
                side = mine.side
                if BETTER[value] > BETTER[now] and len(junk(side)) < after["junk"][side]:
                    break
                entries.remove(mine)
                moved = True
            if value and not (mine and self.grade(mine) == value):
                entries.append(self._wanted(place, value, invent, 0 if kind in ("essence", "swap", "putrefy") else floor))
                moved = True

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

        mods = mods_of(self.craft.page)
        gifts = [one for one in self.craft.info["essences"] if one["name"] == way.names[0]] if kind in ("essence", "swap") else []
        for side in (0, 1):
            swaps = not moved and kind in ("chaos", "bone_replace", "abyss_bone", "forge", "swap", "blood")
            other = was[1 - side] == after["junk"][1 - side]
            if swaps and was[side] and was[side] == after["junk"][side] and not any(one.fresh for one in entries):
                if SIDES[side] == way.move["side"] if "side" in way.move else other:
                    drop(side)
            while len(junk(side)) > after["junk"][side]:
                drop(side)
            while len(junk(side)) < after["junk"][side]:
                gift = next((one for one in gifts if mods[one["mod"]]["side"] == side and not any(has.mod == one["mod"] for has in entries)), None)
                vial = [index for index, one in enumerate(mods) if way.names[0] in one.get("blood", ()) and self.value(index)[0] is None]
                if gift:
                    entries.append(self._roll(gift["mod"], gift["tier"] + 1, gift["tier"] + 1, 0))
                elif vial and side:
                    entries.append(self._roll(random.choice(vial), 1, 1, 0) if invent else Entry(side, f"Another one from {way.names[0]}", fresh=True))
                elif invent:
                    entries.append(self._unwanted(side, entries, floor, "bone" in kind))
                else:
                    entries.append(Entry(side, f"Unwanted {SIDES[side]}", fresh=True))
        self._mark(entries, after)
        return sorted(entries, key=lambda one: one.side)

    def _turned(self, after: dict, way: Way) -> None:
        """Modifiers that became the same one of another element, or of a better tier."""
        mods, kind = mods_of(self.craft.page), way.move["kind"]
        if kind == "upgrade":
            one = next((one for one in self.entries if one.mod == way.move["gives"] and self.grade(one) == NEAR), None)
            if one:
                one.tier, one.text, one.fresh = one.tier - 1, mods[one.mod]["tiers"][one.tier - 2][1], True
            return
        if self.craft.finish.get("rune") and kind == "turn":
            return  # the wanted ones go by the names they had
        element = next(element for turns in crafting.load()["turns"].values() for element, name in turns.items() if name == way.names[0])
        can = [one for one in self.entries if one.mod is not None and mods[one.mod].get("kin") and mods[one.mod]["element"] not in ("chaos", element)
               and mods[one.mod]["kin"].endswith("resistance") == (kind == "flux")]  # fmt: skip
        if kind == "flux":
            can = [one for one in can if not one.fractured and self.grade(one) == LIKE][:1] if way.move["gives"] in after["good"] else []
        for one in can:
            was = mods[one.mod]
            to = next((index for index, mod in enumerate(mods) if (mod.get("kin"), mod.get("element"), mod["side"]) == (was["kin"], element, was["side"])
                       and not mod.get("rune") and not mod.get("desecrated")), None)  # fmt: skip
            if to is not None:
                step = was["steps"][(one.tier or 1) - 1]
                one.mod, one.fresh = to, True
                one.tier = next((at for at, mine in enumerate(mods[to]["steps"], 1) if mine <= step), len(mods[to]["steps"]))
                one.text = mods[to]["tiers"][one.tier - 1][1]

    def _mark(self, entries: list[Entry], after: dict) -> None:
        """Which ones are fractured, desecrated and crafted."""
        mods, places = mods_of(self.craft.page), self.places()
        counted = [id(one) for one in places.values()]
        for name, marks in (("fractured", [after.get("fractured")]), ("desecrated", [after.get("desecrated")]),
                            ("crafted", [after.get("crafted"), after.get("second")])):  # fmt: skip
            chosen: list[Entry] = []
            for mark in marks:
                if mark is None:
                    continue
                if isinstance(mark, str):
                    can = [one for one in entries if SIDES[one.side] == mark and id(one) not in counted]
                else:
                    can = [places[place] for place, (mod, _tier) in enumerate(self.craft.want) if mod == mark and place in places]
                can = [one for one in can if one not in chosen]
                if not can:
                    continue
                quality = (after.get("more_quality") or after.get("grown")) and next((one for one in can if one.mod is not None and crafting.grants(mods[one.mod])), None)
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
