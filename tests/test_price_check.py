"""Run with:  python -m unittest discover tests

Item texts marked (EE2) come from Exiled Exchange 2's test suite (MIT).
"""

import json
import sys
import unittest
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from poe2_companion import smart, trade  # noqa: E402
from poe2_companion.itemparser import NotAnItem, parse_item  # noqa: E402
from poe2_companion.trade import (  # noqa: E402
    CannotSearch,
    SearchOptions,
    build_base_filters,
    build_filters,
    build_magic_filters,
    can_add,
    can_search_base,
    can_search_magic,
    build_query,
    search_url,
)
from poe2_companion.winhotkey import HotkeyError, parse_hotkey  # noqa: E402

OPTIONS = SearchOptions("Conquerors of Wraeclast")

RITUAL_TABLET = """Item Class: Tablet
Rarity: Rare
Planar Challenge
Ritual Tablet
--------
Item Level: 82
--------
{ Implicit Modifier }
Adds Ritual Altars to a Map
10 uses remaining
--------
{ Prefix Modifier "Breeding" (Tier: 1) }
6(5-7)% increased Pack Size in Map
{ Suffix Modifier "of Devotion" (Tier: 1) }
Deferring Favours at Ritual Altars in Map costs 28(30-20)% reduced Tribute
{ Suffix Modifier "of Omens" (Tier: 1) }
Ritual Favours in Map have 49(35-70)% increased chance to be Omens
"""

RING = """Item Class: Rings
Rarity: Rare
Rune Loop
Prismatic Ring
--------
Requires: Level 45
--------
Item Level: 79
--------
+8% to all Elemental Resistances (implicit)
--------
+100 to maximum Life
+30% to Fire Resistance
+15% to Cold Resistance
"""

BOW = """Item Class: Bows
Rarity: Rare
Oblivion Strike
Rider Bow
--------
Physical Damage: 36-61
Elemental Damage: 27-36 (fire), 9-13 (cold), 5-82 (lightning)
Critical Hit Chance: 5.00%
Attacks per Second: 1.20
--------
Requires: Level 51, 103 (augmented) Dex
--------
Item Level: 80
--------
{ Prefix Modifier "Shocking" (Tier: 1) \u2014 Damage, Elemental, Lightning, Attack }
Adds 5(1-5) to 82(62-89) Lightning Damage
"""

HEADHUNTER = """Item Class: Belts
Rarity: Unique
Headhunter
Heavy Belt
--------
Item Level: 80
"""

MAGEBLOOD = """Item Class: Belts
Rarity: Unique
Mageblood
Utility Belt
--------
Item Level: 81
--------
{ Unique Modifier }
Legacy of Gold(...) \u2014 Unscalable Value
{ Unique Modifier }
Legacy of Jade(...) \u2014 Unscalable Value
"""

OMEN = "Item Class: Omen\nRarity: Currency\nOmen of Whittling\n--------\nStack Size: 3/10\n"


def query_for(text, change=None, **options):
    item = parse_item(text)
    rows = build_filters(item)
    if change:
        change(rows)
    return build_query(item, rows, SearchOptions("L", **options))["query"]


def stat_ids(query):
    return {f["id"]: f.get("value") for group in query["stats"] for f in group["filters"]}


class ItemTests(unittest.TestCase):
    def test_ritual_tablet_searches_its_ritual_mods(self):
        query = query_for(RITUAL_TABLET)
        self.assertEqual(query["type"], "Ritual Tablet")
        ids = stat_ids(query)
        # "28% reduced" is stored as -28, so the search needs a maximum.
        self.assertEqual(ids["explicit.stat_1345835998"], {"max": -25})
        self.assertEqual(ids["explicit.stat_4219853180"], {"min": 44})
        self.assertEqual(ids["pseudo.pseudo_number_of_uses_remaining"], {"min": 10})
        self.assertEqual(len(ids), 3)

    def test_resistances_are_searched_as_a_total(self):
        rows = {row.label: row for row in build_filters(parse_item(RING))}
        self.assertEqual(rows["Total elemental resistance"].value, 8 * 3 + 30 + 15)
        self.assertTrue(rows["Total elemental resistance"].enabled)
        self.assertFalse(rows["+30% to Fire Resistance"].enabled)

    def test_plain_copy_matches_every_mod(self):
        item = parse_item(RING)
        self.assertEqual((len(item.mods), item.unknown), (4, []))
        self.assertEqual(item.mods[0].kind, "implicit")

    def test_two_life_rolls_are_added_up(self):
        rows = build_filters(parse_item(RING + "+40 to maximum Life\n"))
        life = [row for row in rows if "maximum Life" in row.label]
        self.assertEqual([(row.label, row.value) for row in life], [("+140 to maximum Life", 140)])

    def test_weapon_uses_dps_instead_of_its_local_mods(self):
        query = query_for(BOW)
        dps = query["filters"]["equipment_filters"]["filters"]["dps"]["min"]
        self.assertEqual(dps, 145)  # 134.5 average hit x 1.2, minus 10%
        self.assertEqual(query["stats"], [{"type": "and", "filters": []}])

    def test_rares_search_the_slot_unless_the_base_is_ticked(self):
        category = query_for(BOW)["filters"]["type_filters"]["filters"]["category"]
        self.assertEqual(category, {"option": "weapon.bow"})
        self.assertEqual(query_for(BOW, exact_base=True)["type"], "Rider Bow")

    def test_uniques(self):
        query = query_for(HEADHUNTER)
        self.assertEqual((query["name"], query["type"]), ("Headhunter", "Heavy Belt"))
        self.assertEqual(
            set(stat_ids(query_for(MAGEBLOOD))),
            {"explicit.stat_264262054|5", "explicit.stat_264262054|7"},
        )

    def test_unidentified_unique_searches_its_base(self):
        text = "Item Class: Belts\nRarity: Unique\nHeavy Belt\n--------\nItem Level: 80\n--------\nUnidentified\n"
        query = query_for(text)
        self.assertNotIn("name", query)
        self.assertEqual(query["type"], "Heavy Belt")
        self.assertEqual(query["filters"]["misc_filters"]["filters"]["identified"]["option"], "false")

    def test_edited_and_cleared_ranges(self):
        def change(rows):
            for row in rows:
                if "Omens" in row.label:
                    row.minimum, row.maximum = 60, 70
                elif "Deferring" in row.label:
                    row.minimum = row.maximum = None

        ids = stat_ids(query_for(RITUAL_TABLET, change))
        self.assertEqual(ids["explicit.stat_4219853180"], {"min": 60, "max": 70})
        self.assertIsNone(ids["explicit.stat_1345835998"])

    def test_mods_the_item_does_not_have_can_be_added(self):
        item = parse_item(RITUAL_TABLET)
        rows = build_filters(item)
        listed = {row.ref for row in rows}
        for side in ("prefix", "suffix"):
            choices = can_add(item, rows, side)
            self.assertGreater(len(choices), 3)
            self.assertFalse(listed & {row.ref for row in choices})
            self.assertTrue(all(row.section == side and row.trade_ids and row.added for row in choices))
        extra = choices[0]
        extra.minimum = 7
        ids = stat_ids(build_query(item, [*rows, extra], SearchOptions("L"))["query"])
        self.assertEqual(ids[extra.trade_ids[0]], {"min": 7})
        self.assertEqual(can_add(parse_item(MAGEBLOOD), [], "prefix"), [])  # uniques can't have others

    def test_each_base_only_offers_what_it_can_have(self):
        def labels(base, item_class, side):
            text = f"Item Class: {item_class}\nRarity: Rare\nTest Item\n{base}\n--------\nItem Level: 82\n"
            return {row.label for row in can_add(parse_item(text), [], side)}

        self.assertIn("#% increased Attack Speed", labels("Vaal Mitts", "Gloves", "suffix"))
        self.assertIn("+#% to Lightning Resistance", labels("Vaal Mitts", "Gloves", "suffix"))
        self.assertNotIn("+# to maximum Energy Shield", labels("Vaal Mitts", "Gloves", "prefix"))
        self.assertIn("#% increased Movement Speed", labels("Fortress Sabatons", "Boots", "prefix"))
        self.assertNotIn("#% increased Attack Speed", labels("Fortress Sabatons", "Boots", "suffix"))

    def test_unknown_mods_are_reported_not_dropped(self):
        text = RITUAL_TABLET + '{ Suffix Modifier "of Tests" (Tier: 1) }\nGrants 5 wibbles\n'
        self.assertEqual(parse_item(text).unknown, ["Grants 5 wibbles"])

    def test_not_an_item(self):
        for text in ("", "hello", "--------", "Rarity: Rare"):
            with self.assertRaises(NotAnItem):
                parse_item(text)

    def test_unknown_base_says_so(self):
        item = parse_item("Item Class: Rings\nRarity: Rare\nA B\nMade Up Ring\n")
        with self.assertRaises(CannotSearch):
            search_url(item, build_filters(item), OPTIONS)


def base_query(text):
    item = parse_item(text)
    return build_query(item, build_base_filters(item), SearchOptions("L", craft="normal"))["query"]


def white_bow(level=84, quality=0, sockets=0, flag=""):
    parts = ["Item Class: Bows\nRarity: Normal\nRider Bow"]
    parts += [f"Quality: +{quality}% (augmented)"] if quality else []
    parts += ["Sockets: " + "S " * sockets] if sockets else []
    parts += [f"Item Level: {level}"] + ([flag] if flag else [])
    return "\n--------\n".join(parts)


FRACTURED_RING = """Item Class: Rings
Rarity: Rare
Rune Loop
Prismatic Ring
--------
Item Level: 79
--------
{ Fractured Prefix Modifier "A" (Tier: LIFE) }
+100(90-100) to maximum Life (fractured)
{ Desecrated Prefix Modifier "B" (Tier: 3) }
+30(25-35) to maximum Life (desecrated)
{ Suffix Modifier "C" (Tier: 1) }
+45(41-45)% to Fire Resistance
{ Fractured Suffix Modifier "D" (Tier: 2) }
+38(36-40)% to Cold Resistance (fractured)
--------
Fractured Item
"""


class ModTypeTests(unittest.TestCase):
    def rows(self, tier):
        item = parse_item(FRACTURED_RING.replace("LIFE", str(tier)))
        rows = build_filters(item)
        smart.apply(item, rows, smart.suggest(item, rows)[0])
        return {row.label: row for row in rows}

    def test_a_fractured_mod_keeps_its_own_row(self):
        rows = self.rows(1)
        life, other = rows["+100 to maximum Life"], rows["+30 to maximum Life"]
        self.assertEqual((life.type, life.searched_ids), ("fractured", ["fractured.stat_3299347043"]))
        self.assertEqual((other.type, other.searched_ids), ("", ["explicit.stat_3299347043"]))
        self.assertEqual(set(other.types), {"fractured", "crafted", "desecrated"})
        cold, total = rows["+38% to Cold Resistance"], rows["Total elemental resistance"]
        self.assertTrue(cold.enabled and life.enabled)
        self.assertEqual((cold.type, total.value), ("fractured", 83))

    def test_a_poor_one_is_not_ticked(self):
        self.assertFalse(self.rows(6)["+100 to maximum Life"].enabled)

    def test_every_regular_mod_of_gear_can_be_fractured(self):
        for base, item_class in (("Stellar Amulet", "Amulets"), ("Rider Bow", "Bows")):
            item = parse_item(f"Item Class: {item_class}\nRarity: Rare\nTest\n{base}\n--------\nItem Level: 82\n")
            for side in ("prefix", "suffix"):
                for row in can_add(item, [], side):
                    numbers = {i.partition(".")[2] for i in row.trade_ids}
                    for kind, ids in row.types.items():
                        self.assertTrue(all(i.startswith(f"{kind}.") for i in ids))
                        self.assertLessEqual({i.partition(".")[2] for i in ids}, numbers)
                    if row.tag == "explicit":
                        self.assertIn("fractured", row.types, row.label)


class ExtrasTests(unittest.TestCase):
    """Corruptions, runes, allocations, bases and totals that can be added."""

    def item(self, base, item_class, rest=""):
        return parse_item(f"Item Class: {item_class}\nRarity: Rare\nTest\n{base}\n--------\nItem Level: 82\n{rest}")

    def test_what_fits_each_kind_of_item(self):
        amulet, bow = self.item("Stellar Amulet", "Amulets"), self.item("Rider Bow", "Bows")
        self.assertGreater(len(trade.can_add_allocations(amulet, [])), 900)
        self.assertEqual(trade.can_add_allocations(bow, []), [])
        self.assertEqual(trade.can_add_runes(amulet, []), [])
        self.assertGreater(len(trade.can_add_runes(bow, [])), 50)
        for item in (amulet, bow):
            rows = trade.can_add_corruptions(item, [])
            self.assertTrue(len(rows) > 5 and all(row.trade_ids for row in rows))
            self.assertNotIn(rows[0].ref, [row.ref for row in trade.can_add_corruptions(item, rows[:1])])

    def test_every_base_has_its_implicits(self):
        for category, rows in trade._extras()["bases"].items():
            self.assertIn(category, trade.CATEGORY_IDS)
            for name, _level, _numbers, implicits in rows:
                self.assertTrue(name and all(implicits))
        self.assertEqual(len(trade.base_implicits(self.item("Absent Amulet", "Amulets"))), 2)

    def test_all_pseudo_modifiers(self):
        item = self.item("Stellar Amulet", "Amulets", """--------
{ Prefix Modifier "A" (Tier: 1) }
+90(80-99) to maximum Life
{ Desecrated Suffix Modifier "B" (Tier: 3) }
+30(26-30)% to Fire Resistance (desecrated)
{ Suffix Modifier "C" (Tier: 3) }
+12(10-13)% to all Elemental Resistances
""")
        rows = {row.trade_ids[0].removeprefix("pseudo.pseudo_"): row for row in trade.can_add_totals(item, [])}
        self.assertEqual(len(rows), 35)
        has = {name: row.note.removeprefix("this item: ") for name, row in rows.items()}
        self.assertEqual(has["total_elemental_resistance"], "66")
        self.assertEqual((has["total_fire_resistance"], has["total_life"]), ("42", "90"))
        self.assertEqual((has["number_of_empty_prefix_mods"], has["number_of_empty_suffix_mods"]), ("2", "1"))
        self.assertEqual((has["number_of_desecrated_suffix_mods"], has["count_resistances"]), ("1", "3"))

    def test_a_corrupted_item_shows_its_corruption(self):
        item = self.item("Stellar Amulet", "Amulets", """--------
{ Corruption Enhancement }
+1 to Level of all Skills (enchant)
--------
Twice Corrupted
""")
        self.assertEqual(item.flags, {"corrupted", "twice corrupted"})
        self.assertIn("corruption", [row.section for row in build_filters(item)])
        self.assertNotIn(("misc_filters", "corrupted"), trade.starting_site(item))


class BaseItemTests(unittest.TestCase):
    def test_a_rare_becomes_its_white_base(self):
        query = base_query(BOW)
        self.assertEqual(query["type"], "Rider Bow")
        self.assertEqual(query["filters"]["type_filters"]["filters"], {"rarity": {"option": "normal"}, "ilvl": {"min": 80}})
        self.assertNotIn("equipment_filters", query["filters"])
        self.assertEqual(stat_ids(query), {})

    def test_item_level_stops_where_it_no_longer_matters(self):
        self.assertEqual(base_query(white_bow(84))["filters"]["type_filters"]["filters"]["ilvl"], {"min": 82})
        self.assertEqual(base_query(white_bow(60))["filters"]["type_filters"]["filters"]["ilvl"], {"min": 60})
        for item_class, base, least in (("Wands", "Withered Wand", 81), ("Staves", "Ashen Staff", 81)):
            text = f"Item Class: {item_class}\nRarity: Normal\n{base}\n--------\nItem Level: 84\n"
            self.assertEqual(base_query(text)["filters"]["type_filters"]["filters"]["ilvl"], {"min": least})

    def test_only_unusual_quality_and_sockets_are_ticked(self):
        def ticks(**values):
            return {row.label: row.enabled for row in build_base_filters(parse_item(white_bow(**values)))}

        self.assertEqual(ticks(), {"Item level": True})
        self.assertEqual(ticks(quality=20, sockets=2), {"Item level": True, "Quality": False, "Rune sockets": False})
        self.assertEqual(ticks(quality=27, sockets=3), {"Item level": True, "Quality": True, "Rune sockets": True})
        filters = base_query(white_bow(quality=27, sockets=3))["filters"]
        self.assertEqual(filters["type_filters"]["filters"]["quality"], {"min": 27})
        self.assertEqual(filters["equipment_filters"]["filters"], {"rune_sockets": {"min": 3}})

    def test_only_for_gear_that_can_be_crafted(self):
        self.assertTrue(can_search_base(parse_item(white_bow())))
        self.assertTrue(can_search_base(parse_item(RING)))
        for text in (white_bow(flag="Corrupted"), white_bow(flag="Mirrored"), HEADHUNTER, RITUAL_TABLET, OMEN):
            self.assertFalse(can_search_base(parse_item(text)))


def blue_bow(prefix_tier=1, suffix_tier=6, flag=""):
    return f"""Item Class: Bows
Rarity: Magic
Shocking Rider Bow of Ease
--------
Physical Damage: 36-61
Lightning Damage: 5-82
Attacks per Second: 1.30
--------
Item Level: 84
--------
{{ Prefix Modifier "Shocking" (Tier: {prefix_tier}) \u2014 Damage, Elemental, Lightning, Attack }}
Adds 5(1-5) to 82(62-89) Lightning Damage
{{ Suffix Modifier "of Ease" (Tier: {suffix_tier}) \u2014 Attack, Speed }}
8(8-10)% increased Attack Speed
""" + (f"--------\n{flag}\n" if flag else "")


class MagicItemTests(unittest.TestCase):
    def test_same_base_in_blue_with_its_good_mods(self):
        item = parse_item(blue_bow())
        rows = build_magic_filters(item)
        self.assertEqual([row.enabled for row in rows], [True, True, False])
        query = build_query(item, rows, SearchOptions("L", craft="magic"))["query"]
        self.assertEqual(query["type"], "Rider Bow")
        self.assertEqual(query["filters"]["type_filters"]["filters"], {"rarity": {"option": "magic"}, "ilvl": {"min": 82}})
        self.assertNotIn("equipment_filters", query["filters"])  # the mod itself, not the DPS
        self.assertEqual(len(query["stats"]), 1 if len(rows[1].trade_ids) == 1 else 2)
        self.assertEqual(set(stat_ids(query)), set(rows[1].trade_ids))

    def test_both_mods_when_both_are_good(self):
        rows = build_magic_filters(parse_item(blue_bow(2, 1)))
        self.assertEqual([row.enabled for row in rows], [True, True, True])

    def test_only_for_blue_gear_that_can_be_crafted(self):
        self.assertTrue(can_search_magic(parse_item(blue_bow())))
        for text in (blue_bow(flag="Corrupted"), blue_bow(flag="Unidentified"), white_bow(), RING, RITUAL_TABLET):
            self.assertFalse(can_search_magic(parse_item(text)))


class UrlTests(unittest.TestCase):
    def test_link_survives_a_round_trip(self):
        item = parse_item(RITUAL_TABLET)
        url = urllib.parse.urlsplit(search_url(item, build_filters(item), OPTIONS))
        self.assertEqual(url.netloc, "www.pathofexile.com")
        self.assertEqual(url.path, "/trade2/search/poe2/Conquerors%20of%20Wraeclast")
        body = json.loads(urllib.parse.parse_qs(url.query)["q"][0])
        self.assertEqual(body["query"]["type"], "Ritual Tablet")


class HotkeyTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(parse_hotkey("Alt+D"), (1, ord("D")))
        self.assertEqual(parse_hotkey("ctrl + alt + x"), (3, ord("X")))
        self.assertEqual(parse_hotkey("F6"), (0, 0x75))

    def test_invalid(self):
        for text in ("", "D", "Shift+D", "Ctrl+C", "Ctrl+Alt+C", "Alt+", "F13", "+"):
            with self.subTest(text), self.assertRaises(HotkeyError):
                parse_hotkey(text)


if __name__ == "__main__":
    unittest.main()
