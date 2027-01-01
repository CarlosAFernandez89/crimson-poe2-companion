"""What the Ritual guide knows: tablets, the Atlas, the chain and the checklist.

Nothing here draws anything. The rolls are the ones Ritual Tablets can have in
Path of Exile 2 1.0.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .stash import DEADLY, between, waystones
from .trade import TRADE_URL, USES_REMAINING
from .worth import Worth

PREFIX, SUFFIX = "prefix", "suffix"
EACH_SIDE = 2  # a rare tablet holds two of each
FULL_USES = 10
MAPS = 6


@dataclass(frozen=True)
class Mod:
    side: str
    title: str
    line: str
    low: int
    high: int
    trade_id: str
    stash: str  # what to look for in the stash, with # for the number
    hint: str = ""
    unit: str = "%"
    reduced: bool = False  # the trade site stores "reduced" as a negative number

    @property
    def fixed(self) -> bool:
        return self.low == self.high


MODS = {
    "defer": Mod(SUFFIX, "Cheaper deferring", "Deferring Favours at Ritual Altars in Map costs #% reduced Tribute",
                 20, 30, "1345835998", "deferring fav.*costs #%", "Two rolls of 25% make it free", reduced=True),
    "omens": Mod(SUFFIX, "Omen chance", "Ritual Favours in Map have #% increased chance to be Omens",
                 35, 70, "4219853180", "#% increased chance to be omens", "More omens on every page"),
    "reroll": Mod(SUFFIX, "Cheaper rerolls", "Rerolling Favours at Ritual Altars in Map costs #% reduced Tribute",
                  20, 30, "2282052746", "rerolling fav.*costs #%", "More pages for the same tribute", reduced=True),
    "more": Mod(SUFFIX, "Extra rerolls", "Ritual Altars in Map allow rerolling Favours # additional times",
                1, 3, "120737942", "rerolling favours # add", "For hunting one item, such as a belt", unit=""),
    "tribute": Mod(SUFFIX, "More tribute", "Monsters Sacrificed at Ritual Altars in Map grant #% increased Tribute",
                   18, 30, "159726667", "grant #% increased tribute", "Good in every setup"),
    "free": Mod(SUFFIX, "Free reroll chance", "Favours Rerolled at Ritual Altars in Map have #% chance to cost no Tribute",
                3, 6, "937291386", "#% chance to cost no"),
    "sooner": Mod(SUFFIX, "Deferred items return sooner", "Favours Deferred at Ritual Altars in Map reappear #% sooner",
                  25, 40, "28208665", "reappear #% sooner"),
    "revived_rare": Mod(SUFFIX, "Revived monsters are rare",
                        "Revived Monsters from Ritual Altars in Map have #% increased chance to be Rare",
                        25, 40, "3979184174", "revived.*#%.*be rare"),
    "revived_magic": Mod(SUFFIX, "Revived monsters are magic",
                         "Revived Monsters from Ritual Altars in Map have #% increased chance to be Magic",
                         35, 70, "1031644647", "revived.*#%.*be magic"),
    "pack": Mod(PREFIX, "Pack size", "#% increased Pack Size in Map", 5, 7, "2017682521",
                "#% increased pack size", "More monsters to revive"),
    "rare": Mod(PREFIX, "Rare monsters", "Map has #% increased number of Rare Monsters", 25, 35, "3793155082",
                "#% increased number of rare", "More tribute, more danger"),
    "circle": Mod(PREFIX, "Extra Summoning Circle", "Map contains an additional Summoning Circle", 1, 1,
                  "2839545956", "additional summoning circle", "Extra bosses to revive", unit=""),
    "magic": Mod(PREFIX, "Magic monsters", "Map has #% increased Magic Monsters", 30, 40, "3873704640",
                 "#% increased magic mon"),
    "rarity": Mod(PREFIX, "Monster rarity", "Map has #% increased Monster Rarity", 15, 20, "4142653832",
                  "#% increased monster rar"),
    "effect": Mod(PREFIX, "Monster effectiveness", "Monsters have #% increased Effectiveness", 10, 15,
                  "2065500219", "#% increased effectiveness"),
    "exile": Mod(PREFIX, "Extra Rogue Exile", "Map is inhabited by 1 additional Rogue Exile", 1, 1, "3550168289",
                 "additional rogue exile", unit=""),
}  # fmt: skip

FAITH = "Freedom of Faith"
FAITH_COST = "1228222525"  # "Favours at Ritual Altars in Area costs #% increased Tribute"
COST_LOW, COST_HIGH = 10, 15


@dataclass
class Tablet:
    kind: str = "rare"  # or "faith"
    mods: dict[str, int] = field(default_factory=dict)  # the lowest roll to accept
    cost: int = COST_HIGH  # the most extra tribute to accept on Freedom of Faith
    bought: bool = False
    uses: int = FULL_USES

    def can_add(self, side: str) -> list[str]:
        if sum(MODS[key].side == side for key in self.mods) >= EACH_SIDE:
            return []
        return [key for key, mod in MODS.items() if mod.side == side and key not in self.mods]


def _faith() -> Tablet:
    return Tablet("faith")


def _rare(**mods: int) -> Tablet:
    return Tablet("rare", mods)


GOALS = {
    "omens": ("Omens", "Steady income. Two omen tablets and free deferring.",
              lambda: [_faith(), _rare(defer=25, omens=45), _rare(defer=25, omens=45)]),
    "cheap": ("Cheaper set", "For your first chains, or when you run out of tribute before rerolls.",
              lambda: [_faith(), _rare(defer=25, omens=45), _rare(defer=25, reroll=25)]),
    "belts": ("Belts", "As many pages as possible for a Headhunter or Mageblood. The income is less steady.",
              lambda: [_faith(), _rare(more=3, reroll=20), _rare(more=3, reroll=20)]),
}  # fmt: skip


# ------------------------------------------------------- finding a tablet


def tablet_url(tablet: Tablet, league: str, listing: str) -> str:
    """A trade site search, written the same way the price check writes them."""
    stats: list[dict] = []
    off = {"option": "false"}
    query: dict = {"status": {"option": listing}, "stats": [{"type": "and", "filters": stats}]}
    if tablet.kind == "faith":
        query["name"] = FAITH
        query["filters"] = {"misc_filters": {"filters": {"corrupted": off}}}
        if tablet.cost < COST_HIGH:
            stats.append({"id": f"explicit.stat_{FAITH_COST}", "value": {"max": tablet.cost}})
    else:
        query["filters"] = {
            "type_filters": {"filters": {"rarity": {"option": "nonunique"}}},
            "misc_filters": {"filters": {"mirrored": off, "sanctified": off, "corrupted": off}},
        }
        stats.append({"id": USES_REMAINING, "value": {"min": FULL_USES}})
        for key, value in tablet.mods.items():
            limit = {"max": -value} if MODS[key].reduced else {"min": value}
            stats.append({"id": f"explicit.stat_{MODS[key].trade_id}", "value": limit})
    query["type"] = "Ritual Tablet"
    text = json.dumps({"query": query, "sort": {"price": "asc"}}, separators=(",", ":"))
    return f"{TRADE_URL}/search/poe2/{urllib.parse.quote(league, safe='')}?q={urllib.parse.quote(text, safe='')}"


def stash_search(tablet: Tablet) -> str:
    """Text for the stash's search box that lights up tablets like this one."""
    if tablet.kind == "faith":
        return f'"{FAITH.lower()}"'
    words = []
    for key, value in tablet.mods.items():
        numbers = between(value, MODS[key].high)
        if key == "more" and value == 1:
            numbers = "(an|[2-3])"  # it says "an additional time"
        words.append(f'"{MODS[key].stash.replace("#", numbers)}"')
    return " ".join(words)


def any_stash_search(tablets: list[Tablet]) -> str:
    """Lights up every Ritual Tablet with at least one of the attributes this set uses."""
    lowest: dict[str, int] = {}
    for tablet in tablets:
        if tablet.kind == "rare":
            for key, value in tablet.mods.items():
                lowest[key] = min(value, lowest.get(key, value))
    parts = [stash_search(Tablet(mods={key: value})).strip('"') for key, value in lowest.items()]
    if any(tablet.kind == "faith" for tablet in tablets):
        parts.append(FAITH.lower())
    return f'"ritual tablet" "{"|".join(parts)}"' if parts else ""


def waystone_search(tier: int, pack: int) -> str:
    return waystones(tier, "pack size", pack, f"{DEADLY}|stun buildup")


# ------------------------------------------------------- what a set does


@dataclass
class Totals:
    faiths: int
    amounts: dict[str, int]
    atlas_defer: int

    @property
    def defer(self) -> int:
        return self.atlas_defer + self.amounts["defer"]

    def boxes(self) -> list[tuple[str, str, str, bool]]:
        """Title, value, detail and whether it's as good as it should be."""
        have = self.amounts
        defer = "Free" if self.defer >= 100 else f"{self.defer}% cheaper" if self.defer else "Full cost"
        source = f"{self.atlas_defer}% Atlas, " if self.atlas_defer else ""
        rerolls = ("Twice as many" if self.faiths else "Normal") + (f", +{have['more']}" if have["more"] else "")
        return [
            ("Deferring", defer, f"{source}{have['defer']}% tablets", self.defer >= 100),
            ("Omen chance", f"+{have['omens']}%" if have["omens"] else "Normal",
             "added up over your tablets" if have["omens"] else "no omen tablet", have["omens"] >= 90),
            ("Rerolls", rerolls, f"{have['reroll']}% cheaper" if have["reroll"] else "normal cost", self.faiths == 1),
        ]  # fmt: skip

    def monsters(self) -> str:
        found = [f"+{self.amounts['tribute']}% tribute"] if self.amounts["tribute"] else []
        for key, mod in MODS.items():
            if mod.side == PREFIX and self.amounts[key]:
                found.append(mod.title.lower() if mod.fixed else f"+{self.amounts[key]}% {mod.title.lower()}")
        return ", ".join(found)

    def advice(self) -> str:
        missing = 100 - self.defer
        if self.faiths > 1:
            return ("Freedom of Faith is unique. A second one shouldn't double your rerolls again, "
                    "so use a rare tablet there.")  # fmt: skip
        if self.amounts["defer"] and missing > 0:
            atlas = "" if self.atlas_defer else ", or take Patient Devotion on the Atlas"
            return f"Deferring isn't free yet. The tablets need {missing}% more between them{atlas}."
        if missing <= -5:
            return f"You have {-missing}% more cheaper deferring than you need. Lower a roll to find cheaper tablets."
        return ""


# ------------------------------------------------------------- the rest

DEVOTION = "devotion"
NODES = [
    ("chants", "Ongoing Chants", "Adds the sixth map to the chain."),
    ("hour", "Hour of the Nameless", "Needed for Mageblood and Headhunter bounties."),
    ("woe", "Traveller's Woe", "Choose Tainted, so belts are more likely."),
    ("darkness", "Spreading Darkness", "Half of the uniques come from the ritual type's own slots."),
    (DEVOTION, "Patient Devotion", "Deferring costs 50% less. The tablets cover the rest."),
    ("umbral", "Umbral Gathering", "20% chance of an extra modifier on map options."),
    ("sacrifices", "Invigorated Sacrifices", "Choose Repetition first. Move to Contrition once you're safe."),
    ("reborn", "Reborn in Shadow", ""),
    ("unseen", "Bring Forth the Unseen", ""),
    ("offers", "Tempting Offers", ""),
    ("rites", "Mysterious Rites", "8% chance for the Queen in the Mists, with 10 extra omens on your first page."),
    ("jado", "Atlas Master: Jado", "With Partial Translations, Unexpected Missions and Long Days."),
]  # fmt: skip

STEPS = [
    ("waystone", "Waystone: corrupted T15 or T16 with 20%+ pack size"),
    ("tablets", "All three tablets in the map"),
    ("boss", "Boss altar first. Kill the boss inside the circle, then activate the altar"),
    ("altars", "Clear every other altar"),
    ("price", "Open the Favours window and press {hotkey} for prices"),
    ("defer", "Defer every valuable omen, then reroll. Repeat until you run out"),
    ("hold", "Keep about 2,000 tribute until the last page, in case a belt shows up"),
    ("spend", "Spend the rest before you leave. It doesn't carry over"),
    ("call", "Pick up the Call of the Shadows. Five open the Bodach fight"),
]

HEAD = "Head of the King"
CHAIN = [
    "Buy a Head of the King on the Currency Exchange{price}.",
    "Place it on the effigy in Caer Tarth, near plenty of open maps. Otherwise the chain ends early.",
    "Look at the options on each map before you start. If the path is bad, re-attach the Head to reroll it.",
    "Finish the chain before you place another Head. A new one cancels it.",
]
CHAIN_NOTES = [
    ("Run first: bonuses for every later map", "20% more favours, 25% more tribute, or cheaper rerolls."),
    ("Leave for late maps: one-off bounties", "Always take a Mageblood or Headhunter bounty."),
    ("Staying alive", "Dying loses the map and its rewards. Up to six bosses come back at once on the last map. "
                      "Get stun threshold, freeze protection and capped resistances."),
]  # fmt: skip

TYPES = [
    ("Tainted", "Boils that grow and burst when touched (chaos)", "Walk around them", "Belts, charms, flasks"),
    ("Contaminated", "Blood waves crossing the circle (physical)", "Watch the edge and sidestep", "Weapons, off-hands"),
    ("Infested", "Moving rat tornadoes (physical, bleeding)", "Keep moving. Hard on slow builds", "Body armour, boots"),
    ("Sapping", "Clouds that slow you and lower resistances", "Fight outside the clouds", "Gloves, rings"),
    ("Smothered", "Plants with exploding pods (chaos)", "Keep moving", "Helmets, amulets"),
]  # fmt: skip

BELTS = ("Mageblood", "Headhunter")
ADVICE = {
    "Mageblood": "Always take it, also as a bounty",
    "Headhunter": "Always take it, also as a bounty",
    "Omen of Sanctification": "Costs about as much tribute as an Erasure omen",
}
HIGH_AREA = re.compile(r"Annulment|Erasure")
LISTED = 14
# Still traded, so they have prices, but Ritual never offers them.
NOT_OFFERED = {
    # Removed from the game's drops.
    "Omen of Chaotic Rarity", "Omen of Chaotic Quantity", "Omen of Chaotic Monsters", "Omen of Chaotic Effectiveness",
    "Omen of Secret Compartments", "Omen of the Hunt", "Omen of Reinforcements", "Omen of Answered Prayers",
    # From the Abyss.
    "Omen of Abyssal Echoes", "Omen of Light", "Omen of Putrefaction", "Omen of the Blackblooded", "Omen of the Liege",
    "Omen of the Sovereign", "Omen of Dextral Necromancy", "Omen of Sinistral Necromancy",
}  # fmt: skip


def shopping(worth: Worth, omens: list[str], least: float) -> list[tuple[str, float | None, str]]:
    """The belts, then every Ritual omen worth at least this many divines, dearest first."""
    priced = [(name, worth.divines([name], "trade")) for name in omens if name not in NOT_OFFERED]
    priced = sorted(((name, price) for name, price in priced if price and price >= least), key=lambda row: -row[1])
    rows = [(name, worth.divines([name], "unique"), ADVICE[name]) for name in BELTS]
    for name, price in priced[: LISTED - len(rows)]:
        advice = ADVICE.get(name, "Defer it early, buy it later")
        if HIGH_AREA.search(name):
            advice += ". Needs area level 79 or higher"
        rows.append((name, price, advice))
    return rows


# ------------------------------------------------------------- progress


@dataclass
class Progress:
    """Where the player is, saved after every change."""

    goal: str = "omens"  # empty once the set was changed by hand
    tablets: list[Tablet] = field(default_factory=lambda: GOALS["omens"][2]())
    nodes: set[str] = field(default_factory=set)
    map: int = 1
    done: set[str] = field(default_factory=set)
    pinned: bool = False
    path: Path | None = None
    # The map before this one, its ticks, and the tablets it used. Not saved.
    before: tuple[int, set[str], list[Tablet]] | None = None

    @classmethod
    def load(cls, path: Path) -> Progress:
        progress = cls(path=path)
        try:
            saved = json.loads(path.read_text("utf-8"))
            tablets = [_read_tablet(row) for row in saved["tablets"]]
            if len(tablets) == 3:
                progress.tablets = tablets
            progress.goal = saved["goal"] if saved["goal"] in GOALS else ""
            progress.nodes = {key for key, *_ in NODES} & set(saved["nodes"])
            progress.done = {key for key, _ in STEPS} & set(saved["done"])
            progress.map = min(MAPS, max(1, int(saved["map"])))
            progress.pinned = saved.get("pinned") is True
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass  # keeps what it could read
        return progress

    def save(self) -> None:
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({
                "goal": self.goal, "tablets": [asdict(tablet) for tablet in self.tablets],
                "nodes": sorted(self.nodes), "map": self.map, "done": sorted(self.done), "pinned": self.pinned,
            }, indent=2), "utf-8")  # fmt: skip
        except OSError:
            pass  # only costs the ticks

    def choose(self, goal: str) -> None:
        self.goal, self.tablets = goal, GOALS[goal][2]()

    def totals(self) -> Totals:
        return Totals(
            sum(tablet.kind == "faith" for tablet in self.tablets),
            {key: sum(tablet.mods.get(key, 0) for tablet in self.tablets) for key in MODS},
            50 if DEVOTION in self.nodes else 0,
        )

    def next_step(self) -> None:
        """Tick the next step, or start the next map when all are ticked."""
        for key, _ in STEPS:
            if key not in self.done:
                self.done.add(key)
                return
        self.finish_map()

    def undo_step(self) -> None:
        """Untick the last step, or go back to the map before if none are ticked."""
        for key, _ in reversed(STEPS):
            if key in self.done:
                self.done.remove(key)
                return
        if self.before:
            self.map, self.done, used = self.before
            self.before = None
            for tablet in used:
                tablet.uses += 1

    def finish_map(self) -> bool:
        """Returns whether that was the last map of the chain."""
        used = [tablet for tablet in self.tablets if tablet.bought and tablet.uses > 0]
        for tablet in used:
            tablet.uses -= 1
        self.before = self.map, self.done, used
        self.done = set()
        last = self.map >= MAPS
        self.map = 1 if last else self.map + 1
        return last

    def uses_left(self) -> int | None:
        bought = [tablet.uses for tablet in self.tablets if tablet.bought]
        return min(bought) if bought else None

    def start_over(self) -> None:
        """Clears the ticks and the map. The tablets stay."""
        self.nodes, self.done, self.map = set(), set(), 1


def _read_tablet(row: dict) -> Tablet:
    mods = {}
    for key, value in row["mods"].items():
        if key in MODS and type(value) is int:
            mods[key] = min(MODS[key].high, max(MODS[key].low, value))
    return Tablet(
        "faith" if row["kind"] == "faith" else "rare",
        mods,
        min(COST_HIGH, max(COST_LOW, int(row["cost"]))),
        row["bought"] is True,
        min(FULL_USES, max(0, int(row["uses"]))),
    )
