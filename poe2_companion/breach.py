"""What the Breach guide knows: tablets, passives, the Genesis Tree and what sells.

Nothing here draws anything. The rolls are the ones Breach Tablets can have in
Path of Exile 2 1.0, and the advice was checked against guides for 1.0.1.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache

from .expedition import rare_tablet_url
from .itemparser import DATA_DIR
from .stash import between, waystones
from .worth import Worth

FARMS = {
    "cities": ("Catalysts in cities", "The best income. Four tablets, and slower maps on the way to each city."),
    "maps": ("Catalysts in any map", "The same farm with three tablets. Start here."),
    "hives": ("Hives", "For Breachlord Sacs. Your build has to kill Tul and Esh quickly."),
}
CHEAPEST = {0.0: "Any price", 1.0: "1 chaos", 3.0: "3 chaos"}

# ------------------------------------------------------- tablets

TABLET = "Breach Tablet"
# What to look for: title, hint, the line on the trade site, lowest and highest roll.
TABLET_MODS = {
    "blood": ("Hiveblood", "", "#% increased Quantity of Hiveblood found in Map", 30, 60),
    "gifts": ("Wombgifts", "", "#% increased Quantity of Wombgifts found in Map", 30, 60),
    "rares": ("Extra rares when Stabilised", "",
              "Unstable Breaches in Map spawn an additional Rare Monster when Stabilised", 1, 2),
    "strong": ("Rare Breach monster effectiveness", "", "#% increased Effectiveness of Rare Breach Monsters in Map", 5, 20),
    "pack": ("Pack size in Breaches", "", "Breaches in Map have #% increased Pack Size", 5, 15),
    "effect": ("Monster effectiveness", "", "Monsters have #% increased Effectiveness", 10, 15),
    "items": ("Item rarity", "", "#% increased Rarity of Items found in Map", 8, 12),
}  # fmt: skip
# What each of them says on the tablet, with # for the number.
_IN_STASH = {
    "blood": "#% increased quantity of hiveblood",
    "gifts": "#% increased quantity of wombgifts",
    "rares": "spawn # additional rare.*stab",
    "strong": "#% increased effectiveness of rare",
    "pack": "breaches in map have #% inc",
    "effect": "monsters have #% increased eff",
    "items": "#% increased rarity of items fo",
}
_ONLY = '"breach tablet"'


@dataclass(frozen=True)
class Tablet:
    title: str
    about: str
    rolls: dict[str, int]  # the lowest to accept
    count: dict[str, int]  # how many, for each way of farming


TABLETS = {
    "blood": Tablet("Hiveblood tablet", "50% or more Hiveblood and 40% or more Wombgifts.",
                    {"blood": 50, "gifts": 40}, {"cities": 1, "maps": 1}),
    "rares": Tablet("Rare monster tablet", "2 extra rares in each Stabilised Breach and 40% or more Wombgifts.",
                    {"rares": 2, "gifts": 40}, {"cities": 3, "maps": 2}),
    "hive_blood": Tablet("Hiveblood tablet", "50% or more Hiveblood, with monster effectiveness.",
                         {"blood": 50, "effect": 10}, {"hives": 1}),
    "hive_gifts": Tablet("Wombgift tablet", "50% or more Wombgifts, with monster effectiveness.",
                         {"gifts": 50, "effect": 10}, {"hives": 2}),
}  # fmt: skip
TABLET_NOTES = (
    "Each tablet adds one Breach and lasts 10 maps. A waystone needs 6 modifiers to hold three.",
    "On a budget, keep the Hiveblood roll and take any Wombgift roll on the others.",
    "[b]Wraeclast Besieged[/b] is a cheap unique with 2 to 5 extra rares and 120 more seconds. It can lower pack size, "
    "so use it while your Breaches keep closing early.",
)
CITY_NOTE = (
    "The fourth tablet comes from the Cartography option of [b]History of the Precursors[/b]. It makes every tablet 25% "
    "weaker, but still adds one more Breach. Guides disagree on whether it still works, so check its tooltip."
)


@lru_cache(maxsize=1)
def _tablet_filters() -> dict[str, str]:
    """The trade site's ids, from the same list the price check uses."""
    lines = {mod[2]: key for key, mod in TABLET_MODS.items()}
    found: dict[str, str] = {}
    for row in json.loads((DATA_DIR / "stats.json").read_text("utf-8")):
        for stat in row.get("stats", [row]):
            ids = stat.get("ref") in lines and stat["trade"]["ids"].get("explicit")
            if ids:
                found.setdefault(lines[stat["ref"]], ids[0].removeprefix("explicit.stat_"))
    return found


def tablet_url(chosen: dict[str, int], league: str, listing: str) -> str:
    """A trade site search for a Breach Tablet with these rolls or better."""
    return rare_tablet_url(TABLET, {_tablet_filters()[key]: low for key, low in chosen.items()}, league, listing)


def _pattern(key: str, low: int) -> str:
    numbers = between(low, TABLET_MODS[key][4])
    if key == "rares" and low == 1:
        numbers = "(an|2)"  # it says "an additional Rare Monster"
    return _IN_STASH[key].replace("#", numbers)


def stash_search(chosen: dict[str, int]) -> str:
    """Lights up the Breach Tablets in the stash that have these rolls or better."""
    return " ".join([_ONLY, *(f'"{_pattern(key, low)}"' for key, low in chosen.items())])


def any_stash_search() -> str:
    """Breach Tablets with at least one roll worth keeping."""
    return f'{_ONLY} "{"|".join(_pattern(key, low) for key, low in (("blood", 50), ("gifts", 40), ("rares", 2)))}"'


def waystone_search(tier: int, effect: int) -> str:
    return waystones(tier, "monster effectiveness", effect)


WAYSTONE = {
    "cities": "Tier 15 with 6 modifiers. Corrupt it for 7 or 8 once that feels safe. Look for monster effectiveness, "
              "rare monsters and pack size.",
    "maps": "Tier 15 with 6 modifiers. Look for monster effectiveness, rare monsters and pack size. Pick open maps, "
            "because a Breach has no monsters where it crosses walls.",
    "hives": "Tier 15 with 6 modifiers, then corrupt it. Look for 40% or more monster effectiveness and item rarity "
             "together.",
}  # fmt: skip

# --------------------------------------------------------- Atlas

PASSIVES = (
    ("Breeding Program", "Lavish", "100% more chance to find the Wombgifts that make Catalysts"),
    ("Moment of Risk", "", "2 more rares in each Stabilised Breach"),
    ("Shape the Chains", "Grow Quantity", "15% more pack size. Change it to Empower Rares once rares die fast"),
    ("Diverse Control", "", "2 more points for every womb of the Genesis Tree"),
    ("Growing Wealth", "", "5 more points for the Currency womb"),
    ("Reality Wound", "", "10 more seconds before a Breach collapses"),
)
LATER = {
    "cities": "Take the small Hiveblood and Wombgift passives on the way, and the Hive passives last.",
    "maps": "Take the small Hiveblood and Wombgift passives on the way, and the Hive passives last.",
    "hives": "For Hives, then take Swelling Hives for one more wave and Provoke the Swarm for more of Ailith's flames.",
}
_DORYANI = ("Doryani", "Forgives a death while you learn the farm.", (
    ("Stitch the Flesh", 1, "One more revive on every map"),
    ("Evolutionary Pressure", 1, "Each modifier on the map adds monster effectiveness and item rarity"),
    ("Improved Calibration", 2, "25% more effect from your waystone's prefixes or suffixes"),
    ("Volatile Connection", 3, "15% chance the area is Cleansed or Corrupted"),
))  # fmt: skip
MASTERS = {
    "cities": ("Jado", "Makes your tablets stronger, which counts most with four of them.", (
        ("Partial Translations", 3, "Up to 40% more effect from your tablets, random on each map"),
        ("Unexpected Missions", 1, "One more modifier on maps opened with a corrupted waystone"),
    )),
    "maps": _DORYANI,
    "hives": _DORYANI,
}  # fmt: skip
UNLOCK = (
    ("Finish one Breach", "to meet Ailith. Then go to the Monastery of the Keepers, south of where your Atlas starts."),
    ("Hatch a Wombgift", "at the Genesis Tree there."),
    ("Stabilise five Breaches", "for Ailith. She gives you a Breachstone."),
    ("Use the Breachstone", "to reveal a Breach Stronghold. Its maps give points for the Breach passives."),
    ("Beat Tul and Esh", "in the Hive Colony for a Breachlord Sac."),
    ("Beat Xesht", "by taking the Sac to the Dreamer. Every kill gives 3 more points."),
)

# ------------------------------------------------- opening Breaches

STEPS = (
    ("Pick open ground.", "Monsters only come out inside the circle, and not where it crosses walls."),
    ("Step on the purple hand", "to open the Breach."),
    ("Run around the growing edge.", "Kill each pack once and keep moving. Leave the loot for now."),
    ("Fill the bar.", "Every kill adds time, and rares add more. If the time runs out first, the Breach collapses and "
                      "gives much less."),
    ("Go back to the centre.", "More rares come out there, and sometimes Vruun. Most of the loot drops once they die."),
    ("Loot, then run to the next Breach.", "Skip the rest of the map."),
    ("Spend your Hiveblood", "before it reaches 100,000. Anything above that is lost."),
)  # fmt: skip
WATCH_OUT = (
    ("Vruun", "Keep moving sideways when his large arms slam down, and stay away from the hands he summons."),
    ("Dying", "You can lose every Breach left in the map."),
    ("Waystones", "Avoid less recovery and lower maximum resistances."),
    ("Delirium", "It didn't add any Hiveblood in tests, and it makes you slower."),
)

# --------------------------------------------------- Genesis Tree

WOMB = (
    ("Complete Refinement", "Everything you birth is a Catalyst"),
    ("Additional Duplicate Catalyst Chance", "30% each for one more of the same Catalyst"),
    ("Wild Growth", "10% chance of 5 more items"),
    ("Enhanced Creation and Jewel Catalyst Chance", "10%, then 4% each, for a Refined Catalyst"),
    ("Additional Item Chance", "For the points you have left"),
)
COSTS = (("65 to 71", 157), ("72 to 78", 327), ("79 and up", 558))  # level of a Lavish Wombgift, Hiveblood
CAP = 100_000
WOMB_NOTES = (
    "Use your cheapest Wombgifts to open new nodes. Their level doesn't matter for that.",
    "If you run out of Wombgifts first, look for more Wombgifts on your tablets. If you run out of Hiveblood first, "
    "look for more of that.",
)
NECROTIC = "Refined Necrotic Catalyst"
DEAR = 0.5  # divines, from which it alone makes Refined Catalysts worth it
REFINED = 0.18  # of all Catalysts, with Enhanced Creation and both Jewel Catalyst Chance nodes
BLOCKS = {  # each of these can take one of its Catalysts away
    "Ignorant to Power": ("Reaver", "Sibilant", "Skittering", "Necrotic"),
    "Rejection of One": ("Xoph's", "Tul's", "Esh's", "Uul-Netol's", "Chayula's"),
    "Forgo the Flesh": ("Flesh", "Neural", "Carapace", "Adaptive"),
}
KINDS = tuple(kind for kinds in BLOCKS.values() for kind in kinds)


def to_block(worth: Worth) -> list[tuple[str, str]]:
    """The Catalyst to take away with each node, by what it's worth today.

    It isn't known if the Refined kind goes too, so this expects it to. That
    way it never suggests one whose Refined kind is dear. A node is left out
    when a price is missing, because that one could be the cheapest or the dearest.
    """
    found = []
    for node, kinds in BLOCKS.items():
        values = {}
        for kind in kinds:
            plain = worth.divines([f"{kind} Catalyst"], "trade")
            refined = worth.divines([f"Refined {kind} Catalyst"], "trade")
            if plain is not None and refined is not None:
                values[kind] = plain * (1 - REFINED) + refined * REFINED
        if len(values) == len(kinds):
            found.append((node, min(values, key=values.get)))
    return found


# -------------------------------------------------------- selling

SAC, STONE, SPLINTER = "Breachlord Sac", "Breachstone", "Breach Splinter"
STACK = 300  # splinters for a Breachstone


def catalysts(worth: Worth, least: float) -> tuple[list[tuple[str, float]], int]:
    """Catalysts worth at least this many divines, dearest first, and how many were left out.

    The ones too few people sell for a price are neither.
    """
    names = [f"{prefix}{kind} Catalyst" for prefix in ("", "Refined ") for kind in KINDS]
    priced = [(name, price) for name in names if (price := worth.divines([name], "trade")) is not None]
    shown = sorted((row for row in priced if row[1] >= least), key=lambda row: -row[1])
    return shown, len(priced) - len(shown)


# --------------------------------------------- Hives and bosses

HIVE = (
    ("Burn the walls", "by walking into them before you start. Each one adds monsters and loot, so burn only what you "
                       "can handle."),
    ("Press the button in the centre", "to call Ailith, and keep her alive."),
    ("Stand between her and the busiest side.", "Kill rares first."),
    ("Use the purple flames.", "Save Freeze and Shield for waves full of rares."),
)  # fmt: skip
BOSSES = (
    ("Hive Fortress", "The same defence with more waves, and you can store 6 flames. Run for the exit when it ends, or "
                      "you lose the loot. Skip it if it takes too long."),
    ("Tul and Esh", "In the Hive Colony. They take turns, then fight together from 40% life. Cap your cold and lightning "
                    "resistances. Stand inside Tul's ice shield in the storm, and leave it before the final slam."),
    ("Xesht", "Costs one Breachlord Sac. Roll sideways when the outline of the giant hand lights up. Each kill gives 3 "
              "Breach passive points until you have them all, and one Breach unique."),
)  # fmt: skip
