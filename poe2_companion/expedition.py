"""What the Expedition guide knows: Remnants, runes, islands and the setup.

Nothing here draws anything. Which rewards a Remnant can have comes from
data/expedition.json, and what they're worth from the prices the app has.
"""

from __future__ import annotations

import json
import urllib.parse
from dataclasses import dataclass
from functools import lru_cache

from .itemparser import DATA_DIR
from .stash import any_two, between, waystones
from .trade import TRADE_URL, USES_REMAINING
from .worth import Worth

ORDINALS = ("", "1st", "2nd", "3rd", "4th", "5th", "6th", "7th", "8th", "9th", "10th")
FARMS = {"remnants": "Remnants", "chests": "Chests"}
BIG = 9  # Remnants this large are always worth a look
WORTH_IT = 1.0  # divines, for the list in the guide

# ---------------------------------------------------------------- runes

RANKS = {"best": "Best", "great": "Great", "good": "Good", "fine": "Fine", "poor": "Not worth it",
         "risky": "Dangerous"}  # fmt: skip
RUNES = {
    "Opulent": ("best", "Rarer monsters. Every later pack gets it"),
    "Power": ("great", "Makes every other rune on the Remnant stronger and more rewarding"),
    "Death": ("great", "Slain monsters can merge into stronger ones"),
    "Bond": ("great", "More rare monsters with more modifiers, passed on when they die"),
    "Time": ("good", "Slain monsters can come back at a higher rarity"),
    "Oath": ("good", "Can add a monster that calls in allies"),
    "Rebirth": ("good", "Monsters can come back to life"),
    "Life": ("fine", "Monsters share their life"),
    "Soul": ("fine", "Each kill makes the rest of the pack stronger"),
    "Wisdom": ("fine", "More experience"),
    "Fire": ("fine", "Extra fire damage"),
    "Cold": ("fine", "Extra cold damage"),
    "Lightning": ("fine", "Extra lightning damage"),
    "Earth": ("fine", "Earth spires on the ground"),
    "Moon": ("fine", "Moon beams"),
    "Sky": ("fine", "Elemental tornadoes"),
    "Tidal": ("fine", "Tidal waves"),
    "Ward": ("poor", "Monsters get a protective ward"),
    "Stone": ("poor", "Hard to stun, and can trap you in an earthen prison"),
    "Arcane": ("poor", "Extra energy shield that stuns you when it breaks"),
    "Momentum": ("poor", "Faster, and can't be slowed below normal speed"),
    "Rage": ("poor", "Monsters enrage from time to time"),
    "Protective": ("poor", "Shields that block hits from a distance"),
    "Adaptive": ("poor", "30% less damage from the element you just hit with"),
    "Vision": ("poor", "Reflects curses, and sometimes shock and chill"),
    "Tempest": ("poor", "Immune to shock and chill"),
    "Prismatic": ("poor", "More elemental resistance, and any hit can ignite, chill or shock"),
    "Bloodletting": ("poor", "They leech life, and you can't leech from them"),
    "Cyclonic": ("risky", "Hits can expose you, break your armour or wither you"),
    "Volcanic": ("risky", "Extra fire damage and burning ground"),
    "Electrocuting": ("risky", "Can lock you in place, and leaves shocked ground"),
    "Toxic": ("risky", "Poisons you, and leaves toxic orbs on death"),
    "Celestial": ("risky", "Can explode with fire, cold and lightning on death"),
}
NEVER_LIT = "Never the lit rune. It comes with rewards such as 3 Greater Chaos Orbs or a Perfect Chaos Orb"


def ranked(*ranks: str) -> list[str]:
    return [rune for rune, (rank, _) in RUNES.items() if rank in ranks]


# ------------------------------------------------------------- remnants


@dataclass(frozen=True)
class Reward:
    name: str
    count: int
    size: int  # how many runes it takes
    runes: tuple[str, ...]  # empty when they aren't known

    @property
    def title(self) -> str:
        name = self.name.replace(" (Level 20)", " 20")
        if self.count == 1:
            return name
        first, of, rest = name.partition(" of ")
        return f"{self.count} {first}s{of}{rest}" if first.endswith("Orb") else f"{self.count} {name}"

    @property
    def permanent(self) -> bool:
        return self.name.endswith("'s Boon")


@lru_cache(maxsize=1)
def _data() -> dict:
    return json.loads((DATA_DIR / "expedition.json").read_text("utf-8"))


@lru_cache(maxsize=1)
def _starts() -> dict[tuple[str, int, int], tuple[Reward, ...]]:
    rewards = [Reward(name, count, size, tuple(runes)) for name, count, size, runes in _data()["rewards"]]
    found = {}
    for key, places in _data()["starts"].items():
        rune, slot, size = key.split("|")
        found[rune, int(slot), int(size)] = tuple(rewards[place] for place in places)
    return dict(sorted(found.items()))


def lit_runes() -> list[str]:
    """The runes a Remnant can start with."""
    return sorted({rune for rune, _slot, _size in _starts()})


def starts(rune: str) -> list[tuple[int, int]]:
    """Which slot it can be in, and how many slots there are then."""
    return [(slot, size) for name, slot, size in _starts() if name == rune]


class Values:
    """What rewards are worth in divines. Looked up once for each new hour, so call
    refresh before using it for something new.
    """

    def __init__(self, worth: Worth):
        self.worth = worth
        self._found: dict[str, tuple[float | None, bool]] = {}
        self._from: tuple = ()

    def refresh(self) -> None:
        now = (self.worth.league, self.worth.newest())
        if now != self._from:
            self._from, self._found = now, {}

    def _each(self, name: str) -> tuple[float | None, bool]:
        if name not in self._found:
            price = self.worth.divines([name], "trade")
            usual = _data()["usual"].get(name)
            self._found[name] = (price, True) if price is not None else (usual, False)
        return self._found[name]

    def of(self, reward: Reward) -> float | None:
        price, _live = self._each(reward.name)
        return None if price is None else price * reward.count

    def is_live(self, reward: Reward) -> bool:
        """False for a price from when the guide was written, because too few sell."""
        return self._each(reward.name)[1]

    def best(self, rewards: tuple[Reward, ...]) -> Reward | None:
        priced = [reward for reward in rewards if self.of(reward) is not None]
        return max(priced, key=self.of, default=None)


def rewards(rune: str, slot: int, size: int, values: Values) -> list[Reward]:
    """What can be picked there, the best first."""
    return sorted(_starts().get((rune, slot, size), ()),
                  key=lambda reward: (not reward.permanent, -(values.of(reward) or 0), -reward.size, reward.name))  # fmt: skip


def best_start(rune: str, values: Values) -> tuple[int, int]:
    def pays(start: tuple[int, int]) -> float:
        best = values.best(_starts()[(rune, *start)])
        return values.of(best) if best else 0

    return max(starts(rune), key=pays)


@dataclass(frozen=True)
class Stop:
    """A lit rune that pays enough, and the best reward for each size."""

    rune: str
    slot: int
    pays: tuple[tuple[int, Reward], ...]  # smallest Remnant first
    most: float

    @property
    def size(self) -> int:
        return self.pays[0][0]

    @property
    def sizes(self) -> str:
        return f"{self.size}+" if len(self.pays) > 1 else str(self.size)

    @property
    def short(self) -> str:
        """For the hints, where there is little room."""
        first = self.pays[0][1]
        if first.name == "Divine Orb":
            counts = [reward.count for _size, reward in self.pays if reward.name == first.name]
            low, high = min(counts), max(counts)
            return f"{low} to {high} Divines" if low < high else "1 Divine" if low == 1 else f"{low} Divines"
        if "(Level 20)" in first.name:
            return "Level 20 gem"
        name = first.name.removeprefix("Orb of ")
        if name in ("Annulment", "Chance"):
            name += "s"
        return name.removesuffix(" Orb")


def stops(values: Values, least: float) -> list[Stop]:
    """Every start whose best reward is worth at least this many divines, the best first."""
    found: dict[tuple[str, int], list[tuple[int, Reward]]] = {}
    for (rune, slot, size), choices in _starts().items():
        best = values.best(choices)
        if best is not None and round(values.of(best), 4) >= least:
            found.setdefault((rune, slot), []).append((size, best))
    rows = [Stop(rune, slot, tuple(sorted(pays, key=lambda row: row[0])), max(values.of(best) for _size, best in pays))
            for (rune, slot), pays in found.items()]  # fmt: skip
    return sorted(rows, key=lambda stop: (-stop.most, stop.rune, stop.slot))


def hint_stops(values: Values, least: float) -> list[Stop]:
    """The ones to remember. Larger Remnants are always worth a look, so they're left out."""
    rows = [stop for stop in stops(values, least) if stop.size < BIG]
    best: dict[str, float] = {}
    for stop in rows:
        best[stop.rune] = max(best.get(stop.rune, 0), stop.most)
    # Power pays in the most places, so it's the one to look for first.
    return sorted(rows, key=lambda stop: (stop.rune != "Power", -best[stop.rune], stop.rune, stop.slot))


# -------------------------------------------------------------- islands


@dataclass(frozen=True)
class Island:
    key: str  # as in the game's log
    name: str
    rumour: str
    about: str
    advice: str
    hint: str


ISLANDS = (
    Island("Heath", "Moor of Fallen Skies", "Fallen stars...", "A central Remnant with up to 10 slots", "Always",
           "Blow up every small henge first. Each one adds a rune to the big Remnant in the middle, up to 10."),
    Island("Digsite", "Exhumed Ruins", "Unknown ruins...", "Three leylines that open another region for free", "Always",
           "Hit all three leylines, marked X on the map. The tower they open reveals another region for free."),
    Island("Peninsula", "Craggy Peninsula", "Endless cliffs", "More item rarity and extra Rogue Exiles", "Yes",
           "More item rarity here, and extra Rogue Exiles."),
    Island("Wastes", "Scorched Cay", "Sulphite!", "More item rarity, and a hidden boss", "Yes",
           "More item rarity here. Look for the hidden boss you can free."),
    Island("Atoll", "Barren Atoll", "Bleak and awful...", "Extra Strongboxes", "Yes",
           "Extra Strongboxes. Some are buried, and some are in the Smuggler's Den."),
    Island("Tundra", "Frigid Bluffs", "Cold as ice...", "Old Expedition relics, and bosses frozen in ice",
           "Strong builds", "Vaal relics add the old Expedition bonuses. Bosses are frozen in the ice."),
    Island("Reef", "Bleached Shoals", "Somethin' fishy...", "Clam chests with Pearlescent Amulets", "If they sell",
           "Open the clam chests for Pearlescent Amulets."),
    Island("Prairie", "Grazed Prairie", "Warm but risky...", "Azmeri wisps, Beyond and hoards", "Fine",
           "Azmeri wisps, Beyond and hoards here."),
    Island("Gully", "Sloughed Gully", "It's dry at least...", "Woodman's Locker chests, stronger monsters", "Fine",
           "Look for the Woodman's Locker chests. Monsters are stronger here."),
    Island("Basin", "Stagnant Basin", "Nothin' to drink...", "Oil derricks that explode over a wide area", "Fine",
           "Put explosives by the oil derricks. They blow up a wide area."),
    Island("Tropical", "Lush Isle", "Wild roaming free...", "Totems and more experience", "For leveling",
           "Totems and more experience here."),
)  # fmt: skip
BOSSES = (
    ("Obscure Island", "Origin of the fall...", "Olroth, who drops the Shattered Triskelion for The Aberration"),
    ("Sprawling Jungle", "End of the circle...", "Medved"),
    ("Secluded Temple", "Stardrinker...", "Uhtred"),
    ("Mournful Cliffside", "The last to fall...", "Vorana"),
)
_ISLAND, _INSIDE = "ExpeditionLogBook_", "ExpeditionSubArea_"
UNKNOWN = Island("", "Grand Expedition", "", "", "", "")


def island_after(area: str, before: Island | None) -> Island | None:
    """Where the character is after entering an area. None when it's no Grand Expedition."""
    if area.startswith(_ISLAND):
        key = area.removeprefix(_ISLAND)
        return next((island for island in ISLANDS if island.key == key), UNKNOWN)
    if area.startswith(_INSIDE) and not area.endswith("Boss"):
        return before  # a cave or cellar on the island
    return None


SLOTS = (
    "[b]Fallen stars...[/b] always leads to Moor of Fallen Skies, the only sure way.",
    "An island can roll [b]one extra Remnant with at least 7, 8 or 9 slots[/b]. Check its modifiers on the Atlas.",
    "The highest minimum for [b]every[/b] Remnant on an island is 7. Reroll all the poor ones there.",
    "Higher level areas have bigger Remnants, so use Tier 15.",
)
GOOD_MODIFIERS = (
    ("For Remnants", "All Remnants have at least 5, 6 or 7 slots; one extra with at least 7, 8 or 9; Remnants are "
     "Lucky; 1 to 3 more Remnants; one with a Power rune; Runic Monsters duplicated"),
    ("For chests", "Chests can hold double items; 8 to 16 more chests; more explosives; larger blast radius or "
     "placement range"),
)  # fmt: skip

# ----------------------------------------------------------- each island

STEPS = {
    "remnants": (
        ("Scout the whole island first.", "Click each Remnant to see its rewards. Nothing is spent until you place an "
         "explosive."),
        ("Start with small ones, 4 to 6 slots.", "Pick a reward that passes on a good rune. The gold rune is the one "
         "that carries to every later pack."),
        ("Reroll small ones that pass nothing good.", "One Liquid Verisium each, and only once per Remnant. It never "
         "goes under the island's minimum, so on an island where all have at least 6 or 7 slots, reroll every poor "
         "one."),
        ("Leave 7 slots and up for last.", "They get every rune you collected on the way."),
        ("Check the gold rune again before you place.", "It can move after you pick a reward."),
        ("Place all 15 explosives, then clear each wave before the next.", "A Remnant won't shatter while one of its "
         "monsters is alive."),
    ),
    "chests": (
        ("Open the map and find the bright gold chests.", "Those are currency chests, and your path goes through "
         "them."),
        ("Take dimmer chests on the way.", "Don't spend an explosive only on them."),
        ("Keep Remnants outside the blast.", "They show as blue stars. Every one you hit adds a fight."),
        ("Stop for a Remnant when it pays a divine or more.", "The Remnants tab lists every start that does."),
        ("Place all 15 explosives, then run the path.", "Explosive radius and placement range on an island are worth "
         "the most here."),
        ("Nothing good on the map? Leave.", "Blow up one explosive near the start and go to the next island."),
    ),
}  # fmt: skip
WATCH_OUT = (
    "Your revives depend on how many modifiers the waystone has, and a death in the last wave can cost you the island. "
    "If the waves start killing you, set Double or Nothing back to its normal option first."
)
ORDER = {
    "remnants": "4 to 6 slots first, 7 and up last. Reroll small ones that pass nothing good.",
    "chests": "Bright gold chests first. Keep other Remnants out of the blast.",
}

# ---------------------------------------------------------------- setup

PUT_IN = {
    "remnants": (
        ("Waystone", "Corrupted Tier 15 with 8 modifiers. Monster effectiveness first, then monster rarity, then item "
         "rarity. Start with 6 modifiers if that's too hard"),
        ("Tablets", "Three Irradiated Tablets. One more random modifier first, then monster effectiveness, more rare "
         "monsters, monster rarity"),
    ),
    "chests": (
        ("Waystone", "The highest tier you clear easily, with an Orb of Alchemy. Tier 6 is the lowest that works, and "
         "higher tiers have more Remnants, up to Tier 15"),
        ("Tablets", "None"),
    ),
}  # fmt: skip


@dataclass(frozen=True)
class Master:
    name: str
    why: str
    picks: tuple[tuple[str, int, str], ...]  # name, row and what it does


_REVIVE = ("Stitch the Flesh", 1, "One more revive on every map")
_VOLATILE = ("Volatile Connection", 3, "15% chance the area is Cleansed or Corrupted")
MASTERS = {
    "remnants": (
        Master("Doryani", "Best loot, and the monsters get harder.", (
            ("Evolutionary Pressure", 1, "Each modifier on the map adds monster effectiveness, item rarity and more "
             "modifiers on rare monsters"),
            ("Improved Calibration", 2, "25% more effect from your waystone's prefixes or suffixes. Pick the half that "
             "has the monster effectiveness"),
            _REVIVE, _VOLATILE,
        )),
        Master("Jado", "If you keep dying with Doryani. Your tablets get stronger, and the monsters don't.", (
            ("Partial Translations", 3, "Up to 40% more effect from your tablets, random on each map"),
            ("Unexpected Missions", 1, "One more modifier on maps opened with a corrupted waystone"),
            ("Keen Appraisal", 4, "50% more Exceptional Items"),
            ("Unforeseen Threats", 2, "For a spare point. 5% chance to reveal an Anomaly map"),
        )),
    ),
    "chests": (
        Master("Doryani", "Most Master picks only change monsters, so for chests you just want to survive. Leave out "
               "Evolutionary Pressure and Improved Calibration, which make the map harder. The other two points don't "
               "matter here.", (_REVIVE, _VOLATILE)),
    ),
}  # fmt: skip
MASTER_POINTS = (
    "Each step of a Master's quest gives one point and opens the next row. With fewer points, take them from the top. "
    "Changing them is free before you open a map."
)


@dataclass(frozen=True)
class Passive:
    name: str
    option: dict[str, str]  # for each way of farming, or empty
    why: dict[str, str]
    first: tuple[str, ...]  # the ways of farming that want it early


def _passive(name: str, why: str, other: str = "", option: tuple[str, str] = ("", ""), first: str = "") -> Passive:
    kinds = tuple(FARMS)
    return Passive(name, dict(zip(kinds, option)), dict(zip(kinds, (why, other or why))), tuple(first.split()))


PASSIVES = (
    _passive("The Quest Continues", "Islands get up to three modifiers, and one more area level",
             first="remnants chests"),
    _passive("Double or Nothing", "A chance to pass on a second rune",
             "Runes stop passing on, so the fights stay easy", ("Double", "Nothing"), "remnants chests"),
    _passive("Gaining Traction", "50% more monster rarity for each Remnant you finish", first="remnants"),
    _passive("Steady Development", "One more Remnant", "One more explosive, so you reach more chests",
             ("Remnant", "Explosive"), "remnants chests"),
    _passive("Expanding Territory", "More Remnants", "More Expeditions on normal maps, which drop Logbooks",
             ("Remnants", "Expeditions"), "remnants"),
    _passive("Calculated Investment", "1% more items for each rune on the monsters",
             option=("Quantity", "Quantity"), first="remnants"),
    _passive("Feeling Lucky?", "Farrow sells Liquid Verisium, which you need for rerolls", first="remnants"),
    _passive("Cultivate the Sea",
             "Islands count as that biome. Forest adds rare monsters, and Grass Mastery adds monster effectiveness",
             "Islands count as Water, so Water Mastery set to Currency works there from area level 75",
             ("Forest or Grass", "Water"), "remnants chests"),
    _passive("Strategic Advantage", "Runic Monsters start with 20% less life",
             "Explosions only wait for half the monsters, so you keep moving", ("Impact", "Speed"), "chests"),
    _passive("Sown Seeds", "More Logbooks for each rune on the monsters"),
    _passive("Face the Past", "The Tomb of the Fallen Knight can appear"),
    _passive("Buried Ambition", "Verisium Sentries can appear"),
)  # fmt: skip


# -------------------------------------------------------------- tablets

TABLET = "Irradiated Tablet"
FULL_USES = 10
# What to look for: title, hint, trade filter, lowest and highest roll.
TABLET_MODS = {
    "random": ("One more random modifier", "The best one", "", 1, 1),
    "effect": ("Monster effectiveness", "", "2065500219", 10, 15),
    "rare": ("Rare monsters", "", "3793155082", 25, 35),
    "monsters": ("Monster rarity", "", "4142653832", 15, 20),
    "items": ("Item rarity", "", "", 8, 12),
}


@lru_cache(maxsize=1)
def _tablet_filters() -> dict[str, str]:
    """The trade site's ids, from the same list the price check uses."""
    lines = {"random": "Map has # additional random Modifier", "items": "#% increased Rarity of Items found in Map"}
    found = {key: mod[2] for key, mod in TABLET_MODS.items() if mod[2]}
    stats = json.loads((DATA_DIR / "stats.json").read_text("utf-8"))
    for row in stats:
        for stat in row.get("stats", [row]):
            for key, line in lines.items():
                if stat.get("ref") == line:
                    ids = stat["trade"]["ids"].get("explicit") or []
                    if ids:
                        found.setdefault(key, ids[0].removeprefix("explicit.stat_"))
    return found


def tablet_url(chosen: dict[str, int], league: str, listing: str) -> str:
    """A trade site search for an Irradiated Tablet with these rolls or better."""
    return rare_tablet_url(TABLET, {_tablet_filters()[key]: low for key, low in chosen.items()}, league, listing)


def rare_tablet_url(kind: str, lowest: dict[str, int], league: str, listing: str) -> str:
    """A trade site search for a tablet that isn't unique, by the lowest roll for each of the site's ids."""
    stats: list[dict] = [{"id": USES_REMAINING, "value": {"min": FULL_USES}}]
    for stat, low in lowest.items():
        stats.append({"id": f"explicit.stat_{stat}", "value": {"min": low}})
    off = {"option": "false"}
    query = {
        "status": {"option": listing},
        "type": kind,
        "stats": [{"type": "and", "filters": stats}],
        "filters": {
            "type_filters": {"filters": {"rarity": {"option": "nonunique"}}},
            "misc_filters": {"filters": {"mirrored": off, "sanctified": off, "corrupted": off}},
        },
    }
    text = json.dumps({"query": query, "sort": {"price": "asc"}}, separators=(",", ":"))
    return f"{TRADE_URL}/search/poe2/{urllib.parse.quote(league, safe='')}?q={urllib.parse.quote(text, safe='')}"


# What each of them says on the tablet, with # for the number.
_IN_STASH = {
    "random": "additional random mod",
    "effect": "#% increased effectiveness",
    "rare": "#% increased number of rare",
    "monsters": "#% increased monster rar",
    "items": "#% increased rarity of items fo",
}
_ONLY = '"irradiated tablet"'


def stash_search(chosen: dict[str, int]) -> str:
    """Lights up the Irradiated Tablets in the stash that have these rolls or better."""
    words = [_IN_STASH[key].replace("#", between(low, TABLET_MODS[key][4])) for key, low in chosen.items()]
    return " ".join([_ONLY, *(f'"{word}"' for word in words)])


def _good() -> list[str]:
    return [line.removeprefix("#% increased ") for key, line in _IN_STASH.items() if key != "random"]


def best_tablets() -> str:
    """One more random modifier, and anything else that helps."""
    return f'{stash_search({"random": 1})} "{"|".join(_good())}"'


def fair_tablets() -> str:
    """Any two attributes that help."""
    return f"{_ONLY} {any_two(_good())}"


def waystone_search(farm: str, tier: int, effect: int, rarity: int) -> str:
    if farm == "remnants":
        return waystones(tier, "monster effectiveness", effect)
    return waystones(tier, "item rarity", rarity)
