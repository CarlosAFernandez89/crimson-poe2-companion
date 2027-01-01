"""The Breach guide: its searches, its prices, and that every page opens."""

import json
import os
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import QEvent  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QPushButton  # noqa: E402

from poe2_companion import breach as know, guide  # noqa: E402
from poe2_companion.itemparser import parse_item  # noqa: E402
from poe2_companion.leveling import Journal  # noqa: E402
from poe2_companion.ritual_guide import Progress  # noqa: E402
from poe2_companion.settings import Settings  # noqa: E402
from poe2_companion.stash import LIMIT  # noqa: E402
from poe2_companion.trade import SearchOptions, build_filters, search_url  # noqa: E402
from test_overlay import FakeTrade  # noqa: E402
from test_stash import lights_up, waystone  # noqa: E402

app = QApplication.instance() or QApplication([])
LEAGUE = "Conquerors of Wraeclast"
LINES = {
    "blood": "{}% increased Quantity of Hiveblood found in Map",
    "gifts": "{}% increased Quantity of Wombgifts found in Map",
    "rares": "Unstable Breaches in Map spawn {} additional Rare Monsters when Stabilised",
    "strong": "{}% increased Effectiveness of Rare Breach Monsters in Map",
    "pack": "Breaches in Map have {}% increased Pack Size",
    "effect": "Monsters have {}% increased Effectiveness",
    "items": "{}% increased Rarity of Items found in Map",
}


def tablet(rolls, base="Breach Tablet"):
    lines = [LINES[key].format(value) for key, value in rolls.items()]
    lines = [line.replace("1 additional Rare Monsters", "an additional Rare Monster") for line in lines]
    return "\n".join(["Item Class: Tablet", "Rarity: Rare", "Grim Tablet", base, "--------",
                      "Adds an Otherworldy Breach to a Map", "10 uses remaining (implicit)", "--------", *lines])  # fmt: skip


def query(url):
    return json.loads(urllib.parse.unquote(url.partition("?q=")[2]))


class Prices:
    """Stands in for the prices on this computer."""

    def __init__(self, **dearer):
        self.each = {f"{prefix}{kind} Catalyst": 0.1 for prefix in ("", "Refined ") for kind in know.KINDS}
        self.each |= {know.SAC: 6.5, know.STONE: 1.0, know.SPLINTER: 0.003} | dearer

    def rates(self):
        return {"divine": 1.0, "chaos": 0.05, "exalted": 0.003}

    def divines(self, names, _kind):
        return self.each.get(names[0])


class SearchTests(unittest.TestCase):
    def test_same_search_as_checking_such_a_tablet(self):
        for key, mod in know.TABLET_MODS.items():
            with self.subTest(key):
                item = parse_item(tablet({key: mod[4]}))
                rows = build_filters(item, 0)
                for row in rows:
                    row.enabled = row.label != "Item level"
                self.assertEqual(query(know.tablet_url({key: mod[4]}, LEAGUE, "securable")),
                                 query(search_url(item, rows, SearchOptions(LEAGUE))))  # fmt: skip

    def test_stash_lights_up_good_enough_tablets(self):
        for key, (_title, _hint, _line, low, high) in know.TABLET_MODS.items():
            for least in range(low, high + 1):
                search = know.stash_search({key: least})
                self.assertTrue(lights_up(search, tablet({key: least})), search)
                self.assertTrue(lights_up(search, tablet({key: high})), search)
                self.assertFalse(least > low and lights_up(search, tablet({key: least - 1})), search)
                self.assertFalse(lights_up(search, tablet({key: high}, "Ritual Tablet")))
            for other in know.TABLET_MODS.keys() - {key}:
                text = tablet({other: know.TABLET_MODS[other][4]})
                self.assertFalse(lights_up(know.stash_search({key: low}), text), (key, other))

    def test_any_useful_tablet_and_waystones(self):
        search = know.any_stash_search()
        for rolls, wanted in (({"blood": 50}, True), ({"gifts": 40}, True), ({"rares": 2}, True),
                              ({"blood": 49, "gifts": 39, "pack": 15}, False)):  # fmt: skip
            self.assertEqual(lights_up(search, tablet(rolls)), wanted, rolls)
        self.assertTrue(lights_up(know.waystone_search(15, 25), waystone(15, Monster_Effectiveness=25)))
        everything = {key: mod[3] for key, mod in know.TABLET_MODS.items()}
        for made in (search, *(know.stash_search(each.rolls) for each in know.TABLETS.values())):
            self.assertLessEqual(len(made), LIMIT)
        self.assertEqual(len(query(know.tablet_url(everything, LEAGUE, "any"))["query"]["stats"][0]["filters"]), 8)

    def test_each_way_of_farming_fills_the_map(self):
        for farm, slots in (("cities", 4), ("maps", 3), ("hives", 3)):
            self.assertEqual(sum(each.count.get(farm, 0) for each in know.TABLETS.values()), slots)


class PriceTests(unittest.TestCase):
    def test_blocks_the_cheapest_but_never_one_with_a_dear_refined_kind(self):
        worth = Prices(**{"Necrotic Catalyst": 0.01, know.NECROTIC: 3.0, "Skittering Catalyst": 0.05,
                          "Uul-Netol's Catalyst": 0.02, "Carapace Catalyst": 0.02})  # fmt: skip
        self.assertEqual(know.to_block(worth), [("Ignorant to Power", "Skittering"),
                                                ("Rejection of One", "Uul-Netol's"), ("Forgo the Flesh", "Carapace")])  # fmt: skip
        del worth.each[know.NECROTIC]  # it could be the dearest one, so say nothing
        self.assertEqual([node for node, _kind in know.to_block(worth)], ["Rejection of One", "Forgo the Flesh"])

    def test_dearest_first_and_the_rest_counted(self):
        worth = Prices(**{know.NECROTIC: 3.0, "Reaver Catalyst": 0.3, "Flesh Catalyst": 0.04})
        del worth.each["Tul's Catalyst"]
        shown, hidden = know.catalysts(worth, 0.05)
        self.assertEqual([name for name, _price in shown[:2]], [know.NECROTIC, "Reaver Catalyst"])
        self.assertEqual((len(shown), hidden), (24, 1))


class WindowTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.settings = Settings()
        self.worth = Prices()
        leveling = guide.LevelingGuide(self.settings, Journal(Path(folder.name) / "leveling.json"))
        with mock.patch.object(guide, "TradePane", FakeTrade):
            self.window = guide.GuideWindow(
                self.settings, None, self.worth, Progress(), leveling,
                lambda name, value: setattr(self.settings, name, value), SimpleNamespace(island=None),
                guide.expedition.Values(SimpleNamespace(league="", newest=lambda: 0, divines=lambda *_: None,
                                                        rates=self.worth.rates)),
            )  # fmt: skip
        self.addCleanup(self.close)
        self.window.show_guide("breach")
        self.window.draw()

    def close(self):
        self.window.hide()
        self.window.deleteLater()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def text(self):
        return "\n".join(each.text() for each in self.window.scroll.widget().findChildren(QLabel))

    def test_tabs_have_their_own_names(self):
        keys = [key for _name, tabs in guide.GUIDES.values() for key, _title in tabs]
        self.assertEqual(len(keys), len(set(keys)))

    def test_every_page_opens_for_every_way_of_farming(self):
        for farm in (*know.FARMS, "something old"):
            self.settings.breach_farm = farm
            for prices in (Prices().each, {}):
                self.worth.each = prices
                for key, _title in guide.BreachPages.TABS:
                    self.window.show_tab(key)
                    self.window.draw()
                    self.assertGreater(len(self.text()), 100, (farm, key))
                    self.assertEqual("No prices yet" in self.text(), key == "sell" and not prices)

    def test_finds_a_tablet_on_the_trade_site(self):
        buttons = self.window.scroll.widget().findChildren(QPushButton)
        next(each for each in buttons if each.accessibleName() == "Find a Rare monster tablet").click()
        self.assertTrue(self.window.shopping)
        self.assertEqual(self.window.trade.searches[-1]["type"], "Breach Tablet")
        self.assertEqual([stat["value"]["min"] for stat in self.window.trade.searches[-1]["stats"][0]["filters"]],
                         [10, 2, 40])  # fmt: skip
        self.window.step_back()
        self.assertFalse(self.window.shopping)
        self.window.find_irradiated()
        self.assertEqual(self.window.trade.searches[-1]["type"], "Irradiated Tablet")
        self.window.show_tab("sell")
        self.assertFalse(self.window.shopping)


if __name__ == "__main__":
    unittest.main()
