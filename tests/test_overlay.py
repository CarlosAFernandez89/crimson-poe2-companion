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
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget  # noqa: E402

from poe2_companion import app as companion  # noqa: E402
from poe2_companion.itemparser import parse_item  # noqa: E402
from poe2_companion.settings import Settings  # noqa: E402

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
        self.steps = QVBoxLayout(self)
        self.searches = []

    def search(self, url):
        query = json.loads(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["q"][0])["query"]
        self.searches.append(query)

    def fit(self, _width):
        pass

    def stop(self):
        pass

    def show_instead(self, _title, _text):
        pass


class OverlayTestCase(unittest.TestCase):
    def setUp(self):
        self.learned = []
        lessons = companion.smart.Lessons(None, "L")
        lessons.learn_ticks = lambda *ticks: self.learned.append(ticks)
        with mock.patch.object(companion, "TradePane", FakeTrade):
            self.overlay = companion.Overlay(Settings(), lessons, None, None, SimpleNamespace())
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


class BaseItemSwitchTests(OverlayTestCase):
    def test_white_gear_opens_as_a_base(self):
        searches = self.show(WHITE)
        self.assertTrue(self.overlay.base_item.isChecked())
        self.assertEqual(self.labels(), ["Item level", "Quality", "Rune sockets"])
        self.assertEqual(len(searches), 1)
        self.assertEqual(self.rarity(searches[0]), "normal")

    def test_switching_a_rare_there_and_back(self):
        searches = self.show(RARE)
        self.assertFalse(self.overlay.base_item.isChecked())
        self.assertTrue(self.visible(self.overlay.buyer))
        before = self.labels()

        self.overlay.base_item.click()
        self.assertEqual(self.labels(), ["Item level"])
        self.assertFalse(self.visible(self.overlay.buyer))
        self.assertFalse(self.visible(self.overlay.exact_base))
        self.assertEqual((searches[-1]["type"], self.rarity(searches[-1])), ("Prismatic Ring", "normal"))
        self.overlay.search_again()
        self.assertEqual(self.learned, [])  # says nothing about which mods matter

        self.overlay.base_item.click()
        self.assertEqual(self.labels(), before)
        self.assertTrue(self.visible(self.overlay.buyer))
        self.assertEqual(searches[-1], searches[0])

    def test_blue_gear_opens_as_magic(self):
        searches = self.show(BLUE)
        magic, base = self.overlay.magic_item, self.overlay.base_item
        self.assertEqual((magic.isChecked(), base.isChecked()), (True, False))
        self.assertEqual(self.rarity(searches[-1]), "magic")
        self.assertEqual(self.labels()[0], "Item level")
        self.assertEqual(len(self.labels()), 3)
        self.assertFalse(self.visible(self.overlay.buyer))
        self.overlay.search_again()
        self.assertEqual(self.learned, [])

        base.click()  # only one of the two at a time
        self.assertEqual((magic.isChecked(), base.isChecked()), (False, True))
        self.assertEqual((self.rarity(searches[-1]), self.labels()), ("normal", ["Item level"]))
        base.click()
        self.assertEqual((magic.isChecked(), base.isChecked()), (False, False))
        self.assertEqual(self.rarity(searches[-1]), "nonunique")
        magic.click()
        self.assertEqual(searches[-1], searches[0])

    def test_magic_is_only_offered_on_blue_gear(self):
        for text in (WHITE, RARE):
            self.show(text)
            self.assertFalse(self.visible(self.overlay.magic_item))

    def test_lower_rolls_leave_the_item_level(self):
        self.show(BLUE)
        self.overlay.lower_rolls(30)
        level, prefix, suffix = self.overlay.filters
        self.assertEqual(level.minimum, 82)
        self.assertLess(prefix.minimum, prefix.value * 0.75)

    def test_the_next_item_starts_over(self):
        self.show(RARE)
        self.overlay.base_item.click()
        searches = self.show(RARE)
        self.assertFalse(self.overlay.base_item.isChecked())
        self.assertEqual(searches[-1], searches[0])

    def test_nobody_sells_it(self):
        self.show(WHITE)
        self.overlay._offer_steps()
        steps = [step.text() for step in self.overlay.trade.findChildren(QPushButton)]
        self.assertEqual(steps, ["Leave out Rune sockets", "Leave out Quality"])


if __name__ == "__main__":
    unittest.main()
