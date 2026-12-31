"""The price check window with a stand-in for the trade site."""

import json
import os
import sys
import unittest
import urllib.parse
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEvent, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget  # noqa: E402

from poe2_companion import app as companion  # noqa: E402
from poe2_companion.itemparser import parse_item  # noqa: E402
from poe2_companion.settings import Settings  # noqa: E402
from poe2_companion.site_filters import BY_KEY  # noqa: E402
from poe2_companion.worth import Worth  # noqa: E402

app = QApplication.instance() or QApplication([])

WHITE = """Item Class: Bows
Rarity: Normal
Exceptional Rider Bow
--------
Quality: +27% (augmented)
--------
Sockets: S S S
--------
Item Level: 84
"""
RARE = """Item Class: Rings
Rarity: Rare
Rune Loop
Prismatic Ring
--------
Item Level: 79
--------
+8% to all Elemental Resistances (implicit)
--------
+100 to maximum Life
+30% to Fire Resistance
+15% to Cold Resistance
"""


BLUE = """Item Class: Bows
Rarity: Magic
Shocking Rider Bow of Ease
--------
Physical Damage: 36-61
Lightning Damage: 5-82
Attacks per Second: 1.30
--------
Item Level: 84
--------
{ Prefix Modifier "Shocking" (Tier: 1) \u2014 Damage, Elemental, Lightning, Attack }
Adds 5(1-5) to 82(62-89) Lightning Damage
{ Suffix Modifier "of Ease" (Tier: 1) \u2014 Attack, Speed }
8(8-10)% increased Attack Speed
"""


FRACTURED = """Item Class: Amulets
Rarity: Rare
Fate Rosary
Stellar Amulet
--------
Item Level: 82
--------
{ Implicit Modifier }
+7(5-7) to all Attributes (implicit)
--------
{ Fractured Prefix Modifier "Countess'" (Tier: 1) }
+50(47-50) to Spirit (fractured)
{ Prefix Modifier "A" (Tier: 1) }
48(45-50)% increased Evasion Rating
{ Prefix Modifier "B" (Tier: 4) }
32(30-32)% increased maximum Energy Shield
{ Suffix Modifier "C" (Tier: 2) }
+37(36-40)% to Cold Resistance
--------
Fractured Item
"""


class FakeTrade(QWidget):
    found, empty, sign_in = Signal(), Signal(), Signal()

    def __init__(self, _browser):
        super().__init__()
        self.page, self.status, self.url = None, QLabel(), ""
        self.steps, self.top = QVBoxLayout(), QHBoxLayout()
        layout = QVBoxLayout(self)
        layout.addLayout(self.top)
        layout.addLayout(self.steps)
        self.searches = []

    def search(self, url):
        query = json.loads(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["q"][0])["query"]
        self.searches.append(query)

    def fit(self, _width):
        pass

    def show_values(self, values):
        self.values = values

    def stop(self):
        pass

    def show_instead(self, _title, _text):
        pass


class OverlayTestCase(unittest.TestCase):
    def setUp(self):
        self.learned = []
        lessons = companion.smart.Lessons(None, "L")
        lessons.learn_ticks = lambda *ticks: self.learned.append(ticks)
        worth = Worth(SimpleNamespace(history=lambda *_: {}, hours=lambda _: []), None, "L")
        with mock.patch.object(companion, "TradePane", FakeTrade):
            self.overlay = companion.Overlay(Settings(), lessons, None, None, worth)
        self.addCleanup(self.close)

    def close(self):
        """Really gone, so the stream window's tests don't find it on the screen."""
        self.overlay.dismiss(return_focus=False)
        self.overlay.hide()
        self.overlay.deleteLater()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def show(self, text):
        self.overlay.show_item(parse_item(text))
        return self.overlay.trade.searches

    def labels(self):
        return [row.row.label for row in self.overlay.rows]

    def visible(self, part):
        return part.isVisibleTo(self.overlay)

    def ids(self, query):
        return {entry["id"] for group in query["stats"] for entry in group["filters"]}

    def row(self, label):
        return next(row for row in self.overlay.rows if row.row.label == label)

    def rarity(self, query):
        return query["filters"]["type_filters"]["filters"]["rarity"]["option"]


class ModTypeTests(OverlayTestCase):
    SPIRIT = "stat_3981240776"

    def test_a_fractured_mod_is_searched_as_fractured(self):
        searches = self.show(FRACTURED)
        self.assertIn(f"fractured.{self.SPIRIT}", self.ids(searches[0]))
        self.assertNotIn(f"explicit.{self.SPIRIT}", self.ids(searches[0]))

    def test_it_stays_ticked_for_every_buyer(self):
        searches = self.show(FRACTURED)
        self.assertGreater(len(self.overlay.suggestions), 1)
        for index in range(len(self.overlay.suggestions)):
            self.overlay.change_buyer(index)
            self.assertIn(f"fractured.{self.SPIRIT}", self.ids(searches[-1]))

    def test_changing_the_type(self):
        searches = self.show(FRACTURED)
        self.row("+50 to Spirit").type.choose("")
        self.assertEqual(len(searches), 1)  # waits for Search again
        self.overlay.search_again()
        self.assertIn(f"explicit.{self.SPIRIT}", self.ids(searches[-1]))

    def test_adding_a_fractured_mod(self):
        searches = self.show(FRACTURED)
        self.overlay.pick_mod("suffix", self.overlay)
        picker = self.overlay.picker
        picker.choose_type("fractured")
        picker.box.setText("level of all melee")
        picker._pick()
        self.overlay.search_again()
        self.assertIn("fractured.stat_9187492", self.ids(searches[-1]))

    def test_blue_items_have_no_fractured_mods(self):
        self.show(BLUE)
        self.assertFalse(any("fractured" in row.row.types for row in self.overlay.rows))
        self.overlay.pick_mod("prefix", self.overlay)
        self.assertNotIn("fractured", self.overlay.picker.types)
        self.overlay.picker.close()

    def test_nobody_sells_it_fractured(self):
        searches = self.show(FRACTURED)
        self.overlay._offer_steps()
        steps = {step.text(): step for step in self.overlay.trade.findChildren(QPushButton)}
        steps["Accept any type of +50 to Spirit, not only fractured"].click()
        self.assertIn(f"explicit.{self.SPIRIT}", self.ids(searches[-1]))


class KindSwitchTests(OverlayTestCase):
    def choose(self, kind):
        self.overlay.kinds.buttons[kind].click()

    def test_white_gear_opens_as_a_base(self):
        searches = self.show(WHITE)
        self.assertEqual(self.overlay.kinds.chosen, "normal")
        self.assertEqual(self.labels(), ["Item level", "Quality", "Rune sockets"])
        self.assertEqual(len(searches), 1)
        self.assertEqual(self.rarity(searches[0]), "normal")

    def test_switching_a_rare_there_and_back(self):
        searches = self.show(RARE)
        self.assertEqual(self.overlay.kinds.chosen, "")
        self.assertTrue(self.visible(self.overlay.buyer))
        before = self.labels()

        self.choose("normal")
        self.assertEqual(self.labels(), ["Item level"])
        self.assertFalse(self.visible(self.overlay.buyer))
        self.assertIsNone(self.overlay.exact_base)
        self.assertEqual((searches[-1]["type"], self.rarity(searches[-1])), ("Prismatic Ring", "normal"))
        self.overlay.search_again()
        self.assertEqual(self.learned, [])  # says nothing about which mods matter

        self.choose("")
        self.assertEqual(self.labels(), before)
        self.assertTrue(self.visible(self.overlay.buyer))
        self.assertEqual(searches[-1], searches[0])

    def test_blue_gear_opens_as_magic(self):
        searches = self.show(BLUE)
        self.assertEqual(self.overlay.kinds.chosen, "magic")
        self.assertEqual(self.rarity(searches[-1]), "magic")
        self.assertEqual(self.labels()[0], "Item level")
        self.assertEqual(len(self.labels()), 3)
        self.assertFalse(self.visible(self.overlay.buyer))
        self.overlay.search_again()
        self.assertEqual(self.learned, [])

        self.choose("normal")
        self.assertEqual((self.rarity(searches[-1]), self.labels()), ("normal", ["Item level"]))
        self.choose("")
        self.assertEqual(self.rarity(searches[-1]), "nonunique")
        self.choose("magic")
        self.assertEqual(searches[-1], searches[0])

    def test_magic_is_only_offered_on_blue_gear(self):
        for text in (WHITE, RARE):
            self.show(text)
            self.assertFalse(self.visible(self.overlay.kinds.buttons["magic"]))

    def test_lower_rolls_leave_the_item_level(self):
        self.show(BLUE)
        self.overlay.lower_rolls(30)
        level, prefix, suffix = self.overlay.filters
        self.assertEqual(level.minimum, 82)
        self.assertLess(prefix.minimum, prefix.value * 0.75)

    def test_the_next_item_starts_over(self):
        self.show(RARE)
        self.choose("normal")
        searches = self.show(RARE)
        self.assertEqual(self.overlay.kinds.chosen, "")
        self.assertEqual(searches[-1], searches[0])

    def test_nobody_sells_it(self):
        self.show(WHITE)
        self.overlay._offer_steps()
        steps = [step.text() for step in self.overlay.trade.findChildren(QPushButton)]
        self.assertEqual(steps, ["Leave out Rune sockets", "Leave out Quality"])


class FullSearchTests(OverlayTestCase):
    """Everything the trade site can search for, from the window."""

    ALLOCATES = "enchant.stat_2954116742"

    def pick(self, section, words):
        self.overlay.pick_mod(section, self.overlay)
        self.overlay.picker.box.setText(words)
        self.overlay.picker._pick()
        app.processEvents()

    def last(self):
        self.overlay.search_again()
        return self.overlay.trade.searches[-1]

    def option(self, query, group, name):
        return query["filters"].get(group, {"filters": {}})["filters"].get(name)

    def counts(self, query):
        return [group for group in query["stats"] if group["type"] == "count"]

    def test_corruptions(self):
        self.show(FRACTURED)
        self.pick("corruption", "level of all skills")
        self.assertEqual(self.option(self.last(), "misc_filters", "corrupted"), {"option": "true"})
        self.assertEqual(self.counts(self.last()), [])
        self.pick("corruption", "rarity of items")
        (group,) = self.counts(self.last())
        self.assertEqual((group["value"], len(group["filters"])), ({"min": 1}, 2))
        self.overlay._need("corruption", True)
        self.assertEqual(self.counts(self.last()), [])
        self.overlay.set_corrupted("false")
        query = self.last()
        self.assertEqual(self.option(query, "misc_filters", "corrupted"), {"option": "false"})
        self.assertFalse(any(i.startswith("enchant.") for i in self.ids(query)))
        # Ticking one again asks for corrupted items again.
        next(row for row in self.overlay.rows if row.row.section == "corruption").check.click()
        app.processEvents()
        self.assertEqual(self.option(self.last(), "misc_filters", "corrupted"), {"option": "true"})

    def test_allocations_and_runes(self):
        self.show(FRACTURED)
        self.pick("enchant", "allocates void")
        self.assertIn(f"{self.ALLOCATES}|3492", self.ids(self.last()))
        self.show(BLUE)
        self.pick("enchant", "increased physical damage")
        self.assertTrue(any(i.startswith("rune.") for i in self.ids(self.last())))

    def test_setting_another_base(self):
        self.show(FRACTURED)
        self.pick("base", "solar amulet")
        self.assertEqual(self.last()["type"], "Solar Amulet")
        self.assertIn("+# to Spirit", self.labels())
        self.assertNotIn("+7 to all Attributes", self.labels())
        self.pick("base", "any base")
        query = self.last()
        self.assertNotIn("type", query)
        self.assertIn("+7 to all Attributes", self.labels())
        self.overlay.exact_base.click()
        self.assertEqual(self.last()["type"], "Stellar Amulet")

    def test_totals_take_over_from_single_mods(self):
        self.show(FRACTURED)
        cold = self.row("+37% to Cold Resistance")
        cold.check.setChecked(True)
        self.pick("total", "total elemental resistance")
        self.assertFalse(self.row("+37% to Cold Resistance").check.isChecked())
        self.pick("total", "empty suffix")
        entries = {entry["id"]: entry.get("value") for entry in self.last()["stats"][0]["filters"]}
        self.assertEqual(entries["pseudo.pseudo_total_elemental_resistance"], {"min": 33})
        self.assertEqual(entries["pseudo.pseudo_number_of_empty_suffix_mods"], {"min": 2})

    def test_least_and_most(self):
        self.show(FRACTURED)
        spirit = self.row("+50 to Spirit")
        self.assertIsNone(spirit.high.value)
        spirit.low.set(47)
        spirit.high.set(49)
        entries = {entry["id"]: entry.get("value") for entry in self.last()["stats"][0]["filters"]}
        self.assertEqual(entries["fractured.stat_3981240776"], {"min": 47, "max": 49})

    def test_buyout_price(self):
        self.show(FRACTURED)
        self.assertIsNone(self.option(self.last(), "trade_filters", "price"))
        self.overlay.price_in.setCurrentIndex(self.overlay.price_in.findData("divine"))
        self.overlay._change_currency()
        self.overlay.price_high.set(2.5)
        self.assertEqual(self.option(self.last(), "trade_filters", "price"), {"option": "divine", "max": 2.5})
        self.show(RARE)  # the currency stays, the amounts don't
        self.assertEqual(self.option(self.last(), "trade_filters", "price"), {"option": "divine"})
        self.overlay.any_price()
        self.assertIsNone(self.option(self.last(), "trade_filters", "price"))

    def test_the_panel_stays_in_force_while_closed(self):
        self.show(FRACTURED)
        panel, hidden = self.overlay.panel, self.overlay.hidden
        self.overlay.toggle_panel()
        self.assertTrue(self.visible(panel))
        panel._set(BY_KEY["trade_filters", "indexed"], {"option": "1day"})
        panel._set(BY_KEY["req_filters", "lvl"], {"max": 60})
        panel._set(BY_KEY["", "status"], {"option": "online"})
        panel._match("2")
        self.overlay.toggle_panel()
        self.assertFalse(self.visible(panel))
        for row in self.overlay.rows:
            row.check.setChecked(row.row.section in ("prefix", "suffix"))
        query = self.last()
        self.assertEqual(self.option(query, "trade_filters", "indexed"), {"option": "1day"})
        self.assertEqual(self.option(query, "req_filters", "lvl"), {"max": 60})
        self.assertEqual(query["status"], {"option": "online"})
        (group,) = self.counts(query)
        self.assertEqual((group["value"], len(group["filters"])), ({"min": 2}, 4))
        tags = [tag[0] for tag in hidden.tags()]
        self.assertIn("Level needed up to 60", tags)
        self.assertEqual(tags[-2:], ["Not mirrored", "Not sanctified"])
        panel._reset()
        self.assertEqual([tag[0] for tag in hidden.tags()], ["Not mirrored", "Not sanctified"])

    def test_mods_it_must_not_have(self):
        self.show(FRACTURED)
        self.overlay.toggle_panel()
        self.overlay.pick_unwanted(self.overlay)
        self.overlay.picker.box.setText("maximum mana")
        self.overlay.picker._pick()
        unwanted = next(group for group in self.last()["stats"] if group["type"] == "not")
        self.assertTrue(unwanted["filters"] and all(set(entry) == {"id"} for entry in unwanted["filters"]))

    def test_every_filter_of_the_panel_opens(self):
        for text in (FRACTURED, WHITE, BLUE, RARE):
            self.show(text)
            self.overlay.panel.hide()
            self.overlay.toggle_panel()
            self.overlay.panel.find.setText("tier")
            self.assertTrue(any(not part.isHidden() for _words, parts in self.overlay.panel.parts for part in parts))
            self.overlay.panel.find.clear()

    def test_other_kinds_of_items_still_open(self):
        unique = "Item Class: Amulets\nRarity: Unique\nAstramentis\nStellar Amulet\n--------\nItem Level: 80\n"
        waystone = "Item Class: Waystones\nRarity: Rare\nDire Path\nWaystone (Tier 15)\n--------\nItem Level: 80\n"
        with mock.patch.object(self.overlay, "show_price", return_value=False), \
                mock.patch.object(self.overlay, "_fill_usual_price"):
            for text in (unique, waystone):
                self.show(text)
                self.overlay.toggle_panel()
                self.assertTrue(self.visible(self.overlay.panel))
                self.assertEqual(self.option(self.last(), "misc_filters", "corrupted"), {"option": "false"})
            self.show(unique)
            self.pick("corruption", "level of all skills")
            query = self.last()
        self.assertEqual((query["name"], query["type"]), ("Astramentis", "Stellar Amulet"))
        self.assertEqual(self.option(query, "misc_filters", "corrupted"), {"option": "true"})

    def test_real_values_can_be_turned_off(self):
        self.show(FRACTURED)
        self.assertEqual(self.overlay.trade.values["each"]["divine orb"], 1)
        self.overlay.real_values.click()
        self.assertIsNone(self.overlay.trade.values)


if __name__ == "__main__":
    unittest.main()
