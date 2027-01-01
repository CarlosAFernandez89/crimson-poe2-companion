"""Run with:  python -m unittest discover tests

The items are real listings at about 15 divines, read on 30 December 2026.
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from poe2_companion import smart  # noqa: E402
from poe2_companion.itemparser import parse_item, split_items  # noqa: E402
from poe2_companion.settings import Settings  # noqa: E402
from poe2_companion.trade import accept_lower, build_filters  # noqa: E402


def make(item_class, base, mods, props="", note=""):
    lines = [f"Item Class: {item_class}", "Rarity: Rare", "Test Item", base, "--------"]
    if props:
        lines += [props, "--------"]
    lines += ["Item Level: 82", "--------"]
    for text, tier in mods:
        lines += [f'{{ Prefix Modifier "X" (Tier: {tier}) }}', text]
    if note:
        lines += ["--------", f"Note: {note}"]
    return "\n".join(lines) + "\n"


CASTER_RING = make("Rings", "Prismatic Ring", [
    ("+129 to maximum Life", 1), ("+206 to maximum Mana", 1), ("19% increased Cast Speed", 1),
    ("+31 to Intelligence", 1), ("+33 to Dexterity", 1),
])  # fmt: skip
MINION_RING = make("Rings", "Topaz Ring", [
    ("Adds 2 to 60 Lightning damage to Attacks", 1), ("Minions have 17% increased maximum Life", 4),
    ("Minions have +12% to all Elemental Resistances", 1),
    ("Minions have 40% increased Critical Hit Chance", 1),
])  # fmt: skip
QUIVER = make("Quivers", "Primed Quiver", [
    ("Adds 19 to 30 Cold damage to Attacks", 1), ("26% increased Damage with Bow Skills", 4),
    ("+1 to Level of all Projectile Skills", 2), ("+24 to Dexterity", 3),
])  # fmt: skip
ES_BOOTS = make("Boots", "Sandsworn Sandals", [
    ("35% increased Movement Speed", 1), ("+47 to maximum Energy Shield", 2),
    ("+145 to maximum Life", 1), ("+43% to Cold Resistance", 1),
], "Energy Shield: 204")  # fmt: skip

PLAIN_RING = """Item Class: Rings
Rarity: Rare
Test Item
Iron Ring
--------
Item Level: 60
--------
+30 to maximum Life
+12% to Cold Resistance
+9 to Strength
"""
PLAIN_TABLET = """Item Class: Tablet
Rarity: Rare
Test Item
Ritual Tablet
--------
Item Level: 80
--------
Adds Ritual Altars to a Map (implicit)
10 uses remaining (implicit)
--------
6% increased Pack Size in Map
Deferring Favours at Ritual Altars in Map costs 25% reduced Tribute
Ritual Favours in Map have 50% increased chance to be Omens
"""


def check(text, lessons=None):
    item = parse_item(text)
    rows = build_filters(item)
    return item, rows, smart.suggest(item, rows, lessons)


class SuggestionTests(unittest.TestCase):
    def test_finds_the_right_buyer(self):
        for text, buyer in ((CASTER_RING, "Caster"), (MINION_RING, "Minions"), (QUIVER, "Bow")):
            with self.subTest(buyer):
                self.assertTrue(check(text)[2][0].buyer.startswith(buyer))

    def test_never_mixes_mods_for_different_buyers(self):
        for suggestion in check(MINION_RING)[2]:
            text = " ".join(suggestion.reasons)
            self.assertFalse("Minions" in text and "to Attacks" in text, text)

    def test_caster_boots_search_energy_shield(self):
        item, rows, suggestions = check(ES_BOOTS)
        self.assertNotIn("melee", suggestions[0].buyer)
        smart.apply(item, rows, suggestions[0])
        ticked = [row.label for row in rows if row.enabled]
        self.assertIn("Energy shield", ticked)
        self.assertIn("35% increased Movement Speed", ticked)

    def test_weak_items_still_get_mods_ticked(self):
        weak = [("+20 to maximum Life", 9), ("+8% to Fire Resistance", 8), ("+9 to Strength", 7)]
        for text in (make("Rings", "Iron Ring", weak), PLAIN_RING):
            item, rows, suggestions = check(text)
            smart.apply(item, rows, suggestions[0])
            self.assertGreaterEqual(len(smart.picked_refs(rows)), 2)

    def test_tablets_tick_their_own_mods_without_affix_details(self):
        rows = build_filters(parse_item(PLAIN_TABLET))
        ticked = " ".join(row.label for row in rows if row.enabled)
        self.assertIn("Omens", ticked)
        self.assertIn("Deferring", ticked)
        self.assertNotIn("Pack Size", ticked)

    def test_a_fully_rolled_item_is_searched_as_one(self):
        boots = make("Boots", "Fortress Sabatons", [
            ("+82 to Armour", 1), ("32% increased Movement Speed", 1), ("+150 to maximum Life", 1),
            ("+41% to Fire Resistance", 1), ("25% reduced Slowing Potency of Debuffs on You", 1),
            ("Cannot be Frozen", 1),
        ], "Armour: 464\nEvasion Rating: 412")  # fmt: skip
        item, rows, suggestions = check(boots)
        smart.apply(item, rows, suggestions[0])
        ticked = {row.label for row in rows if row.enabled}
        # The armour mod is already inside the item's Armour number.
        self.assertEqual(ticked, {
            "Armour", "Evasion", "32% increased Movement Speed", "+150 to maximum Life",
            "+41% to Fire Resistance", "25% reduced Slowing Potency of Debuffs on You",
            "Cannot be Frozen",
        })  # fmt: skip

    def test_loosening_a_search(self):
        item, rows, suggestions = check(CASTER_RING)
        smart.apply(item, rows, suggestions[0])
        order = [row.label for row in smart.least_wanted(item, rows)]
        self.assertEqual(order[0], "+31 to Intelligence")
        self.assertEqual(order[-1], "19% increased Cast Speed")
        life = next(row for row in rows if "Life" in row.label)
        accept_lower(life, 20)
        self.assertEqual(life.minimum, 103)
        accept_lower(life, 5)  # never tighter than before
        self.assertEqual(life.minimum, 103)

    def test_rows_follow_the_item(self):
        text = PLAIN_RING.replace("+30 to", "+20% to Fire Resistance (implicit)\n--------\n+30 to")
        labels = [row.section for row in build_filters(parse_item(text)) if row.tag != "total"]
        self.assertEqual(labels[:2], ["base", "implicit"])
        text = make("Rings", "Iron Ring", [("+30 to maximum Life", 3)]).replace("Prefix", "Suffix")
        text += '{ Prefix Modifier "X" (Tier: 1) }\n+90 to maximum Mana\n'
        labels = [row.section for row in build_filters(parse_item(text))]
        self.assertEqual(labels, ["base", "prefix", "suffix"])

    def test_same_search_is_offered_once(self):
        keys = [
            (tuple(sorted(s.picks)), tuple(sorted(s.defences & {"energy_shield"})))
            for s in check(ES_BOOTS)[2]
        ]
        self.assertEqual(len(keys), len(set(keys)))

    def test_unseen_mods_are_sorted_by_wording(self):
        self.assertEqual(smart.themes("Minions gain # maximum Life when you Cast a Spell"), {"minion"})
        self.assertIn("spell", smart.themes("Spells have a brand new effect"))


class LearningTests(unittest.TestCase):
    def setUp(self):
        self.clock = 1_800_000_000.0
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "lessons.jsonl"
        self.lessons = self.load("L1")

    def load(self, league):
        return smart.Lessons(self.path, league, now=lambda: self.clock)

    DEX = "# to Dexterity"  # nothing in the starting builds makes casters want this
    MANA = "# to maximum Mana"

    def correct(self, times):
        for _ in range(times):
            _, rows, found = check(CASTER_RING, self.lessons)
            suggested = {rows[i].ref for i in found[0].picks}
            self.lessons.learn_ticks("Ring", suggested, (suggested - {self.MANA}) | {self.DEX})

    def picks(self, lessons=None):
        _, rows, found = check(CASTER_RING, lessons)
        return {rows[i].ref for i in found[0].picks}

    def test_corrections_change_the_picks(self):
        self.assertNotIn(self.DEX, self.picks())
        self.correct(1)
        self.assertGreater(self.lessons.value("Ring", self.DEX), 0)
        self.correct(5)
        self.assertIn(self.DEX, self.picks(self.lessons))
        self.assertGreater(self.lessons.link("Ring", self.DEX, "#% increased Cast Speed"), 0)
        self.assertIn("goes with", self.lessons.summary())

    def test_agreeing_teaches_nothing(self):
        self.assertFalse(self.lessons.learn_ticks("Ring", {"a"}, {"a"}))
        self.assertFalse(self.lessons.learn_ticks("Ring", {"a"}, set()))
        self.assertEqual(self.lessons.events, [])

    def test_lessons_fade_and_count_less_in_a_new_league(self):
        self.correct(6)
        fresh = self.lessons.value("Ring", self.DEX)
        self.assertLess(self.load("L2").value("Ring", self.DEX), fresh * 0.7)
        self.clock += 60 * smart.DAY
        self.assertLess(self.load("L1").value("Ring", self.DEX), fresh * 0.25)

    def test_prices_raise_what_expensive_items_share(self):
        for price, refs in ((1, "ab"), (1.1, "bc"), (0.9, "bd"), (20, "xy"), (30, "xyb")):
            self.assertTrue(self.lessons.learn_price("Ring", set(refs), price))
        self.assertGreater(self.lessons.value("Ring", "x"), self.lessons.value("Ring", "b"))
        self.assertGreater(self.lessons.link("Ring", "x", "y"), 0)

    def test_repeats_and_bad_prices_are_ignored(self):
        self.assertTrue(self.lessons.learn_price("Ring", {"a"}, 5))
        for price in (5, 0, -1, float("nan"), float("inf")):
            self.assertFalse(self.lessons.learn_price("Ring", {"a"}, price))

    def test_damaged_file_and_forget(self):
        self.correct(1)
        with self.path.open("a", encoding="utf-8") as file:
            file.write("not json\n[1]\n{}\n")
        lessons = self.load("L1")
        self.assertEqual(len(lessons.events), 1)
        lessons.forget()
        self.assertFalse(self.path.exists())
        self.assertEqual(lessons.value("Ring", self.DEX), 0)


class SettingsTests(unittest.TestCase):
    def test_old_hotkey_moves_to_ctrl_d_once(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            path.write_text('{"hotkey": "Alt+D", "percent": 15}', "utf-8")
            settings = Settings.load(path)
            self.assertEqual((settings.hotkey, settings.percent), ("Ctrl+D", 15))
            settings.hotkey = "Alt+D"  # chosen on purpose this time
            settings.save(path)
            self.assertEqual(Settings.load(path).hotkey, "Alt+D")
            path.write_text('{"next_key": "Alt+N", "version": 2}', "utf-8")
            self.assertEqual(Settings.load(path).next_key, "Ctrl+N")
            self.assertEqual(Settings.load(path).back_key, "Ctrl+M")
            path.write_text('{"commands": [["ctrl+m", "/hideout"]], "version": 3}', "utf-8")
            self.assertEqual(Settings.load(path).back_key, "Ctrl+J")
            self.assertEqual(Settings.load(path).skip_key, "Ctrl+B")
            path.write_text('{"back_key": "Ctrl+B"}', "utf-8")
            self.assertEqual(Settings.load(path).skip_key, "Ctrl+J")


class PriceTextTests(unittest.TestCase):
    def test_price_is_read_from_a_listing(self):
        text = make("Rings", "Iron Ring", [("+50 to maximum Life", 3)], note="~b/o 23 chaos")
        self.assertEqual(parse_item(text).price, (23.0, "chaos"))
        self.assertEqual(len(split_items(text + "\n" + CASTER_RING)), 2)
        self.assertIsNone(parse_item(CASTER_RING).price)


if __name__ == "__main__":
    unittest.main()
