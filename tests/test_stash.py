import json
import re
import unittest
from itertools import combinations

from poe2_companion import expedition, ritual_guide, stash
from poe2_companion.itemparser import DATA_DIR


def lights_up(search, text):
    """How the game's search box reads it: every part has to fit, and ! turns one around."""
    for word in re.findall(r'"([^"]*)"', search):
        found = any(re.search(word.removeprefix("!"), line, re.I) for line in text.split("\n"))
        if found == word.startswith("!"):
            return False
    return True


def waystone(tier=15, mods=(), **bonuses):
    lines = [f"{name.replace('_', ' ')}: +{value}% (augmented)" for name, value in bonuses.items()]
    return "\n".join(["Item Class: Waystones", "Rarity: Rare", "Grim Route", f"Waystone (Tier {tier})", "--------",
                      "Revives Available: 0 (augmented)", *lines, "Waystone Drop Chance: +185% (augmented)",
                      "--------", "Item Level: 80", "--------", *mods, "--------", "Corrupted"])  # fmt: skip


def tablet(*mods, base="Irradiated Tablet"):
    return "\n".join(["Item Class: Tablet", "Rarity: Rare", "Grim Tablet", base, "--------",
                      "Adds Irradiated to a Map", "10 uses remaining (implicit)", "--------", *mods])  # fmt: skip


RANDOM = "Map has 1 additional random Modifier"
GOOD = ("Monsters have 12% increased Effectiveness", "Map has 30% increased number of Rare Monsters",
        "Map has 18% increased Monster Rarity", "10% increased Rarity of Items found in Map")  # fmt: skip
OTHER = ("12% increased Quantity of Items found in Map", "Map contains 2 additional Rare Chests",
         "Unique Monsters have 1 additional Rare Modifier", "20% increased Rarity of Items dropped by Map Bosses",
         "Map has 35% increased Magic Monsters", "6% increased Pack Size in Map")  # fmt: skip


class NumberTests(unittest.TestCase):
    def test_at_least(self):
        for low in range(1, 100):
            pattern = re.compile(stash.at_least(low))
            for number in range(1, 400):
                self.assertEqual(bool(pattern.fullmatch(str(number))), number >= low, (low, number))

    def test_between(self):
        for low in range(1, 17):
            pattern = re.compile(stash.between(low, 16))
            self.assertEqual([n for n in range(1, 30) if pattern.fullmatch(str(n))], list(range(low, 17)))


class WaystoneTests(unittest.TestCase):
    def test_limits(self):
        searches = (
            ("Pack_Size", lambda tier, least: ritual_guide.waystone_search(tier, least)),
            ("Monster_Effectiveness", lambda tier, least: expedition.waystone_search("remnants", tier, least, 0)),
            ("Item_Rarity", lambda tier, least: expedition.waystone_search("chests", tier, 0, least)),
        )
        for name, make in searches:
            with self.subTest(name):
                search = make(15, 25)
                self.assertTrue(lights_up(search, waystone(15, **{name: 25})))
                self.assertTrue(lights_up(search, waystone(16, **{name: 104})))
                self.assertFalse(lights_up(search, waystone(14, **{name: 60})))
                self.assertFalse(lights_up(search, waystone(5, **{name: 60})))
                self.assertFalse(lights_up(search, waystone(15, **{name: 24})))
                others = {"Pack_Size": 90, "Monster_Rarity": 90, "Item_Rarity": 90, "Monster_Effectiveness": 90}
                others.pop(name)
                self.assertFalse(lights_up(search, waystone(15, **others)))
                self.assertTrue(lights_up(make(6, 0), waystone(6)))
                self.assertFalse(lights_up(make(6, 0), tablet(*GOOD)))
                for tier in range(1, 17):
                    for least in range(100):
                        self.assertLessEqual(len(make(tier, least)), stash.LIMIT)

    def test_leaves_out_dangerous_ones(self):
        recovery = "Players have 40% less Recovery Rate of Life and Energy Shield"
        resistance = "-8% maximum Player Resistances"
        stun = "Monsters have 50% increased Stun Buildup"
        fine = "Players have 25% less Cooldown Recovery Rate"
        ritual, island = ritual_guide.waystone_search(15, 20), expedition.waystone_search("remnants", 15, 20, 0)
        for search in (ritual, island):
            for mod, wanted in ((recovery, False), (resistance, False), (fine, True)):
                item = waystone(15, [mod], Pack_Size=30, Monster_Effectiveness=30)
                self.assertEqual(lights_up(search, item), wanted, mod)
        item = waystone(15, [stun], Pack_Size=30, Monster_Effectiveness=30)
        self.assertFalse(lights_up(ritual, item))
        self.assertTrue(lights_up(island, item))  # it's one of those that add effectiveness


class IrradiatedTests(unittest.TestCase):
    def test_best(self):
        search = expedition.best_tablets()
        for good in GOOD:
            self.assertTrue(lights_up(search, tablet(RANDOM, good)))
            self.assertFalse(lights_up(search, tablet(good, *OTHER)))
        self.assertFalse(lights_up(search, tablet(RANDOM, *OTHER)))
        self.assertFalse(lights_up(search, tablet(RANDOM, *GOOD, base="Ritual Tablet")))

    def test_any_two(self):
        search = expedition.fair_tablets()
        for pair in combinations(GOOD, 2):
            self.assertTrue(lights_up(search, tablet(*pair)))
        for good in GOOD:
            self.assertFalse(lights_up(search, tablet(good, RANDOM, *OTHER)), good)

    def test_same_rolls_as_the_trade_search(self):
        search = expedition.stash_search({"random": 1, "effect": 12, "items": 10})
        self.assertTrue(lights_up(search, tablet(RANDOM, GOOD[0], GOOD[3])))
        self.assertFalse(lights_up(search, tablet(RANDOM, GOOD[0].replace("12", "11"), GOOD[3])))
        lowest = {key: mod[3] for key, mod in expedition.TABLET_MODS.items()}
        for made in (search, expedition.stash_search(lowest), expedition.best_tablets(), expedition.fair_tablets()):
            self.assertLessEqual(len(made), stash.LIMIT)

    def test_words_are_the_games_own(self):
        rows = json.loads((DATA_DIR / "stats.json").read_text("utf-8"))
        lines = {stat.get("ref") for row in rows for stat in row.get("stats", [row])}
        for line in (RANDOM, *GOOD):
            self.assertTrue(re.sub(r"\d+", "#", line) in lines, line)


class RitualTests(unittest.TestCase):
    def test_any_useful_tablet(self):
        for key, (_title, _text, make) in ritual_guide.GOALS.items():
            with self.subTest(key):
                tablets = make()
                search = ritual_guide.any_stash_search(tablets)
                self.assertLessEqual(len(search), stash.LIMIT)
                self.assertTrue(lights_up(search, tablet(base="Freedom of Faith\nRitual Tablet")))
                self.assertFalse(lights_up(search, tablet(*OTHER, *GOOD, base="Ritual Tablet")))
                for one in tablets:
                    for name, value in one.mods.items():
                        line = ritual_guide.MODS[name].line
                        self.assertTrue(lights_up(search, tablet(line.replace("#", str(value)), base="Ritual Tablet")))
                        if name != "more" or value > 1:
                            low = tablet(line.replace("#", str(value - 1)), base="Ritual Tablet")
                            self.assertFalse(lights_up(search, low), name)
        self.assertEqual(ritual_guide.any_stash_search([ritual_guide.Tablet()]), "")


if __name__ == "__main__":
    unittest.main()
