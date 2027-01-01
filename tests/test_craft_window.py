"""The crafting window: playing a craft, and the window with the real solver behind it."""

import json
import os
import random
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QRect, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from poe2_companion import craft_play, craft_view, crafting  # noqa: E402
from poe2_companion import app as companion  # noqa: E402
from poe2_companion.craft_play import Craft, Play, difference, read_way, results  # noqa: E402
from poe2_companion.exchange import CHAOS, EXALTED, ExchangeStore  # noqa: E402
from poe2_companion.settings import Settings  # noqa: E402
from poe2_companion.settings_window import HOTKEYS, TABS  # noqa: E402
from poe2_companion.worth import Worth  # noqa: E402

app = QApplication.instance() or QApplication([])
BOOTS = """Item Class: Boots
Rarity: Rare
Foe Trail
Embossed Boots
--------
Evasion Rating: 31 (augmented)
--------
Item Level: 82
--------
{ Prefix Modifier "Gazelle's" (Tier: 2) \u2014 Speed }
30% increased Movement Speed
{ Suffix Modifier "of the Volcano" (Tier: 2) \u2014 Elemental, Fire, Resistance }
+38(36-40)% to Fire Resistance
{ Suffix Modifier "of Stone Skin" (Tier: 8) }
+52(50-72) to Stun Threshold
"""


@unittest.skipUnless(crafting.ENGINE.exists(), "the solver isn't built")
class PlayTests(unittest.TestCase):
    """The item in the window has to stay the same as the one the solver counts."""

    def follow(self, craft: Craft, steps: int = 150) -> None:
        random.seed(5)
        with crafting.Engine() as engine:
            craft.want = engine.ask(**craft.request({}) | {"runs": 50})["want"]
            play = Play(craft)
            for _ in range(steps):
                answer = engine.ask(cmd="next", ways=20, **play.here())
                if answer["do"] == "done" or not answer["ways"]:
                    play = Play(craft)
                    continue
                before = answer.get("have")
                way = read_way(craft.page, before, random.choice(answer["ways"]), "0")
                found = results(craft.page, before, way, answer["do"])
                self.assertAlmostEqual(sum(one.chance for one in found), 1)
                one = random.choices(found, [one.chance for one in found])[0]
                play.take(way, one, invent=random.random() < 0.7)
                if one.item is None:
                    self.assertIsNone(play.have)
                    continue
                shown = play.here()
                shown.pop("have")
                self.assertEqual(engine.ask(cmd="next", ways=1, **shown)["have"], one.item, way.move)

    def test_rings(self):
        self.follow(Craft("Rings", want=[[14, 2], [9, 3], [23, 1]]))

    def test_a_base_with_other_limits(self):
        craft = Craft("Rings", want=[[14, 2], [9, 3], [23, 1]])
        craft.on_base("Dusk Ring")
        self.assertEqual((craft.room(0), craft.room(1)), (4, 2))
        self.follow(craft)

    def test_runes_and_more_quality(self):
        self.follow(Craft("Amulets", want=[[60, 1], [9, 3]], runes=list(crafting.RUNES)))
        self.follow(Craft("Rings", want=[[14, 2], [9, 3], [23, 1]], breach=True))

    def test_jewels_and_flasks(self):
        self.follow(Craft("Ruby", want=[[12, 1], [13, 1], [14, 1]]))
        self.follow(Craft("Life_Flasks", want=[[0, 1]]), 40)

    def find(self, page: str, **has) -> int:
        return next(at for at, mod in enumerate(craft_play.mods_of(page)) if all(mod.get(key) == value for key, value in has.items()))

    def test_runes_that_let_modifiers_roll(self):
        self.follow(Craft("Boots_dex", want=[[self.find("Boots_dex", rune="Uhtred's Sidereus"), 1], [12, 3]]), 60)

    def test_bloodvials_and_upgrades(self):
        self.follow(Craft("Rings", want=[[self.find("Rings", blood=["Bloodvial of Rithva"]), 1], [9, 3]]), 60)
        self.follow(Craft("Rings", want=[[9, 4]], level=35), 60)

    def test_turned_modifiers(self):
        runes = list(crafting.turning_runes("Bows").values())
        fire = self.find("Bows", element="fire", side=0)
        self.follow(Craft("Bows", want=[[fire, 5]], runes=runes), 60)
        self.follow(Craft("Bows", want=[[fire, 8]], finish={"rune": "Breath of Aldur"}), 40)
        self.follow(Craft("Boots_dex", want=[[self.find("Boots_dex", element="cold", side=1), 4]]), 60)

    def test_corrupted_items(self):
        self.follow(Craft("Rings", want=[[9, 5]], finish={"enchant": 0}), 60)
        self.follow(Craft("Rings", want=[[9, 5]], finish={"siphon": True}), 60)
        self.follow(Craft("Rings", want=[[9, 3], [14, 3]], putrefy=True), 60)


class WordsTests(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual([craft_play.odds(x) for x in (1, 0.996, 0.42, 0.04, 0)], ["Always", "Over 99%", "42%", "1 in 25", "Never"])
        self.assertEqual([craft_play.money(x, 300) for x in (0, 2.25, 40, 450, 9000)], ["0 ex", "2.2 ex", "40 ex", "1.5 div", "30 div"])

    def test_what_changed(self):
        empty = {"rare": True, "good": [], "low": [], "junk": [1, 0]}
        for after, text, up in (
            ({"good": [14]}, "+ Cold damage to Attacks", True),
            ({"junk": [1, 2]}, "+ 2 unwanted suffixes", False),
            ({"junk": [0, 0]}, "removes an unwanted prefix", False),
            ({"junk": [2, 0], "desecrated": "prefix"}, "+ unwanted prefix, desecrated", False),
            ({}, "Nothing useful changes", False),
        ):
            self.assertEqual(difference("Rings", empty, empty | after)[:2], (text, up))

    def test_a_result_you_clicked_makes_up_nothing(self):
        play = Play(Craft("Rings", want=[[14, 2]]))
        way = craft_play.Way("0", {"kind": "start", "use": [["Orb of Transmutation", 1]], "cost": 5}, 0, 0)
        item = {"rare": False, "good": [14], "low": [], "junk": [0, 1]}
        play.take(way, craft_play.Result(1, "x", item), invent=False)
        self.assertEqual([(one.mod, one.tier, one.about) for one in play.entries], [(14, 2, True), (None, None, False)])
        self.assertEqual(play.entries[1].text, "Unwanted suffix")
        self.assertEqual((play.spent, play.clicks, play.bases), (5, 1, 1))

    def test_saved_and_opened_again(self):
        play = Play(Craft("Boots_dex", want=[[12, 2]]))
        play.load(crafting.read_item(BOOTS))
        again = Play.from_json(json.loads(json.dumps(play.to_json())))
        self.assertEqual((again.craft, again.entries, again.have), (play.craft, play.entries, play.have))
        other = play.to_json() | {"data": ["0", "0"]}  # the modifiers have other numbers in other data
        self.assertIsNone(Play.from_json(other))
        self.assertIsNone(Play.from_json({}))


class PriceTests(unittest.TestCase):
    def test_from_the_exchange(self):
        with tempfile.TemporaryDirectory() as folder:
            store = ExchangeStore(Path(folder) / "x.db")
            worth = Worth(store, None, "L")
            self.assertEqual(worth.in_exalted(["Chaos Orb"]), {})
            hour = 3600 * 1000
            store.save(hour - 3600, {"L"}, {"L": {EXALTED: (0.004, 0, 0, 500), CHAOS: (0.02, 0, 0, 500)}})
            store.save(hour, {"L"}, {"L": {EXALTED: (0.005, 0, 0, 500), CHAOS: (0.1, 0, 0, 500)}})
            prices = worth.in_exalted(["Chaos Orb", "Divine Orb", "Exalted Orb", "Regal Orb"])
            self.assertEqual({name: round(ex, 6) for name, ex in prices.items()}, {"Chaos Orb": 20, "Exalted Orb": 1})


@unittest.skipUnless(crafting.ENGINE.exists(), "the solver isn't built")
class WindowTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name)
        self.window = self.make()

    def make(self):
        worth = Worth(ExchangeStore(self.path / "x.db"), None, "L")
        window = craft_view.CraftWindow(Settings(), worth, dict, self.path / "craft.json")
        window._game_area = lambda: QRect(0, 0, 1920, 1080)
        self.addCleanup(window.stop)
        self.addCleanup(window.dismiss)  # other tests look at every open window
        return window

    def wait(self, ready, seconds=30):
        until = time.monotonic() + seconds
        while not ready():
            app.processEvents()
            time.sleep(0.002)
            self.assertLess(time.monotonic(), until, self.window.news.text())
        for _ in range(5):
            app.processEvents()

    def solved(self):
        self.wait(lambda: self.window.answer is not None)

    def begin(self, **more):
        self.window.open(0)
        self.window.begin(Craft("Boots_dex", want=[[12, 2], [5, 3], [1, 3]], **more), None)
        self.solved()

    def cards(self, kind):
        return [card for card in self.window.tree.findChildren(craft_view.Choice) if card.property("craft") == kind and not card.isHidden()]

    def texts(self, widget):
        return [one.text() for one in widget.findChildren(QLabel) if not one.isHidden()]

    def test_from_an_item_to_a_finished_one(self):
        window = self.window
        window.open(0, BOOTS)
        self.assertIs(window.pages.currentWidget(), window.import_page)
        self.assertIn("3 modifiers", window.import_page.says.text())
        self.assertEqual(json.loads(window.import_page.json.toPlainText())["item"], "Boots_dex")
        window.import_page.plan()
        self.assertEqual(window.goal_page.goal, {12: 2, 1: 2})  # its best ones
        window.goal_page.rows[5].layout().itemAt(0).widget().box.click()
        window.goal_page.tiers[5].setCurrentIndex(2)
        window.goal_page.plan()
        self.solved()
        self.assertIs(window.pages.currentWidget(), window.play_page)
        self.assertEqual(sorted(window.play.craft.want), [[1, 2], [5, 3], [12, 2]])
        self.assertIn("From your item it takes", window.news.text())
        self.assertIn("Foe Trail\nEmbossed Boots", self.texts(window.side))
        ways = self.cards("way")
        self.assertGreater(len(ways), 5)
        self.assertEqual(ways[0].property("best"), "true")
        QTest.mouseClick(self.cards("out")[0], Qt.MouseButton.LeftButton)
        self.solved()
        self.assertEqual(window.play.clicks, 1)
        self.assertGreater(window.play.spent, 0)
        window.undo()
        self.solved()
        self.assertEqual((window.play.clicks, len(window.play.entries)), (0, 3))
        for _ in range(3000):
            if window.answer["do"] == "done":
                break
            window.start_over() if window.answer["do"] == "start_over" else window.roll(window.ways[0])
            self.wait(lambda: window.answer is not None)
        self.solved()
        self.assertIn("Finished", self.texts(window.tree.ways))

    def test_sockets_runes_and_a_finish(self):
        window = self.window
        window.open(0)
        window.new_item()
        page = window.goal_page
        page.types.setCurrentIndex(page.types.findData("Boots_dex"))
        mods = craft_play.mods_of("Boots_dex")
        fast = next(at for at, mod in enumerate(mods) if mod.get("rune") == "Uhtred's Sidereus")
        self.assertIn("Needs Uhtred's Sidereus in a socket, and you can only wear one", self.texts(page.rows[fast]))
        page.find.setText("uhtred")
        self.assertEqual({mods[at].get("rune") for at, row in page.rows.items() if not row.isHidden()}, {"Uhtred's Sidereus"})
        page.rows[fast].layout().itemAt(0).widget().box.click()
        page.sockets.set(0)
        page.plan()
        self.wait(lambda: "augment socket" in page.says.text())  # the rune has no place to go
        page.sockets.set(1)
        page.finish.setCurrentIndex(1)
        page.plan()
        self.solved()
        self.assertTrue(window.play.craft.ending().startswith("Corrupted with"))
        self.assertIn("The finish", self.texts(window.side))
        self.assertTrue(any("you can only wear one item with it" in text for text in self.texts(window.side)))
        window.show_route()
        self.wait(lambda: window.route is not None)
        steps = craft_play.read_route("Boots_dex", window.route)
        kinds = [step.way.move["kind"] for step in steps]
        self.assertEqual(steps[0].way.names, ["Uhtred's Sidereus"])  # into the white base
        self.assertIn("vaal", kinds)  # an Architect's Orb can come after it
        self.assertLess(steps[-1].chance, 0.1)
        self.assertTrue(steps[-1].way.about)

    def test_every_finish_is_offered_where_it_works(self):
        self.window.open(0)
        self.window.new_item()
        page = self.window.goal_page
        for item, finishes, turns in (("Rings", True, False), ("Bows", True, True), ("Life_Flasks", False, False)):
            page.types.setCurrentIndex(page.types.findData(item))
            self.assertEqual((page.finish.count() > 1, page.turn.count() > 1), (finishes, turns), item)
            self.assertEqual(page.finish.isHidden(), not finishes)
        page.types.setCurrentIndex(page.types.findData("Rings"))
        self.assertTrue(any(crafting.SIPHONER in page.finish.itemText(at) for at in range(page.finish.count())))

    def test_the_steps_to_the_end(self):
        self.begin()
        window = self.window
        clicks = window.play.clicks
        window.show_route()
        self.wait(lambda: window.route is not None)
        steps = craft_play.read_route("Boots_dex", window.route)
        cards = [card for card in window.list.children() if card.property("craft") == "step"]
        self.assertEqual(len(cards), len(steps))
        self.assertTrue(3 <= len(steps) <= 12, steps)
        self.assertEqual(steps[-1].have, 3)
        self.assertTrue(all(0 < step.chance <= 1.0001 and step.need for step in steps))
        self.assertFalse(window.tree.isVisibleTo(window))
        self.assertEqual(window.play.clicks, clicks)  # it only tells
        window.step_back()
        self.wait(lambda: window.tree.isVisibleTo(window))
        self.assertFalse(window.list.isVisibleTo(window))
        window.roll(window.ways[0])
        self.solved()
        self.assertFalse(window.listing)

    def test_every_order_and_starting_over(self):
        self.begin()
        self.window.roll(self.window.ways[0])
        self.solved()
        for order in craft_view.ORDERS:
            self.window.orders._pick(order)
            ways = self.window.sorted_ways()
            self.wait(lambda: len(self.cards("way")) == len(ways) and not self.window._later.isActive())
        self.assertIn(craft_view.NEW, [way.key for way in ways])
        self.window.start_over()
        self.solved()
        self.assertIsNone(self.window.play.have)
        self.assertEqual(self.window.play.clicks, 1)

    def test_a_step_of_your_own(self):
        self.begin()
        window, page = self.window, self.window.own_page
        window.show_own()
        self.wait(lambda: page.steps is not None)
        page.mine = ["Chaos Orb"]
        page.ask()
        self.wait(lambda: "Not possible" in self.texts(page.inside))  # the base is white
        page.mine = ["Omen of Dextral Exaltation"]
        page.ask()
        self.wait(lambda: "An omen does nothing alone. Pick what it changes first." in self.texts(page.inside))
        page._instead("Exalted Orb", "Omen of Dextral Exaltation")
        self.assertEqual(page.mine, ["Exalted Orb", "Omen of Dextral Exaltation"])
        page.mine = ["Orb of Alchemy"]
        page.ask()
        self.wait(lambda: "Possible" in self.texts(page.inside))
        window.engine.ask(lambda answer: window.use_own(answer["yours"]), cmd="next", use=["Orb of Alchemy"], ways=1, fresh=True)
        self.wait(lambda: window.own is not None and window.pages.currentWidget() is window.play_page)
        self.assertIn("Yours", sum((self.texts(card) for card in self.cards("way")), []))

    def test_weights_are_shown(self):
        window = self.window
        window.open(0)
        window.new_item()
        page = window.goal_page
        page.types.setCurrentIndex(page.types.findData("Rings"))
        every = page.weights[2].text()
        self.assertRegex(every, r"^8,000 \u00b7 \d+\.\d%$")
        page.rows[2].layout().itemAt(0).widget().box.click()
        self.assertTrue(page.weights[2].text().startswith("1,000 "))  # only the best tier is wanted now
        page.tiers[2].setCurrentIndex(page.tiers[2].count() - 1)
        self.assertEqual(page.weights[2].text(), every)
        page.weights[2].click()
        self.assertIn("level 74", self.texts(page.details[2]))
        page.orb.setCurrentIndex(page.orb.findData(70))
        self.assertTrue(page.weights[2].text().startswith("1,000 "))  # only T1 is high enough
        self.assertEqual(self.texts(page.details[2]).count("too low"), page.tiers[2].count() - 1)
        page.orb.setCurrentIndex(0)
        self.assertEqual(page.weights[2].text(), every)
        page._search("no such modifier")
        self.assertTrue(page.details[2].isHidden())
        page._search("")
        page.weights[2].click()
        self.assertNotIn(2, page.details)
        bones = next(at for at, one in enumerate(crafting.load()["items"]["Rings"]["mods"]) if one.get("desecrated"))
        self.assertEqual(page.weights[bones].text(), "no weight")
        page.types.setCurrentIndex(page.types.findData("Boots_dex"))
        self.assertIn("guess", page.weights[42].text())
        page.types.setCurrentIndex(page.types.findData("One_Hand_Swords"))
        self.assertIn("similar item", page.weights[3].text())
        window.begin(Craft("Rings", want=[[2, 1]]), None)
        self.solved()
        self.assertTrue(any(text.startswith("Weight 1,000, ") for text in self.texts(window.side)))

    def test_staying_blue(self):
        window = self.window
        window.open(0)
        window.begin(Craft("Rings", want=[[14, 3], [23, 1]]), None)
        self.solved()
        self.wait(lambda: window.other is not None)
        self.wait(lambda: "Staying blue until both are on" in self.texts(window.side))
        cheapest, blue = window.plan["cost"], window.other["cost"]
        cards = self.cards("way")
        window.other = None
        window._compare()
        self.wait(lambda: window.other is not None)
        self.assertEqual(self.cards("way"), cards)  # the same ones, not new ones
        self.assertGreater(blue, cheapest)
        window.switch_blue()
        self.wait(lambda: window.play.craft.blue and window.plan["stay"] == 2 and window.other is not None)
        self.assertAlmostEqual(window.plan["cost"], blue, delta=blue * 0.01)
        self.assertAlmostEqual(window.other["cost"], cheapest, delta=cheapest * 0.01)
        window.roll(window.ways[0])
        self.solved()
        self.assertEqual({way.move["kind"] for way in window.ways} - {"augment", "annul"}, set())
        window.switch_blue()
        self.wait(lambda: window.plan["stay"] == 0 and window.answer is not None)
        self.assertEqual(window.play.clicks, 1)  # the item is still there

    def test_a_rune_in_a_white_base(self):
        window, page = self.window, self.window.own_page
        rune = "Uhtred's Sidereus"
        fast = next(at for at, mod in enumerate(craft_play.mods_of("Boots_dex")) if mod.get("rune") == rune)
        window.open(0)
        window.begin(Craft("Boots_dex", want=[[fast, 1], [1, 3]]), None)
        self.solved()
        window.show_own()
        self.wait(lambda: page.steps is not None)
        page.mine = [rune]
        page.ask()
        self.wait(lambda: "Possible" in self.texts(page.inside))
        window.engine.ask(lambda answer: window.use_own(answer["yours"]), cmd="next", use=[rune], ways=1, fresh=True)
        self.wait(lambda: window.own is not None and window.pages.currentWidget() is window.play_page)
        window.roll(next(way for way in window.ways if way.names == [rune]))
        self.solved()
        self.assertTrue(window.play.have["white"])
        self.assertIn(f"Rune: {rune}", self.texts(window.side))
        self.assertIn("No modifiers yet", self.texts(window.side))
        self.assertIn("transmute", [way.move["kind"] for way in window.ways if way.key != craft_view.NEW])
        again = Play.from_json(json.loads(json.dumps(window.play.to_json())))
        self.assertEqual(again.here(), window.play.here())

    def test_what_does_not_work_is_said(self):
        self.window.open(0)
        self.window.new_item()
        page = self.window.goal_page
        self.window.begin(Craft("Boots_dex", want=[[12, 1]], level=20), None)
        self.wait(lambda: "needs an item of level" in page.says.text())
        self.assertIsNone(self.window.play)
        page.types.setCurrentIndex(page.types.findData("Rings"))
        prefixes = [mod for mod in page.rows if craft_play.mods_of("Rings")[mod]["side"] == 0]
        for mod in prefixes[:4]:
            page.rows[mod].layout().itemAt(0).widget().box.click()
        self.assertEqual(len(page.goal), 3)
        self.assertIn("room for 3 prefixes", page.says.text())

    def test_every_item_type_opens(self):
        self.window.open(0)
        self.window.new_item()
        page = self.window.goal_page
        for at in range(page.types.count()):
            page.types.setCurrentIndex(at)
            self.assertEqual(page.craft.page, page.types.itemData(at))
            self.assertTrue(page.rows)

    def test_the_same_item_again(self):
        self.begin()
        self.window.roll(self.window.ways[0])
        self.solved()
        spent = self.window.play.spent
        self.window.show_import(BOOTS)
        self.assertFalse(self.window.import_page.update_button.isHidden())
        self.window.import_page.go_on()
        self.solved()
        self.assertEqual((self.window.play.spent, self.window.play.name), (spent, "Foe Trail"))

    def test_it_comes_back_as_it_was(self):
        self.begin()
        self.window.roll(self.window.ways[0])
        self.solved()
        have = self.window.play.have
        self.window.dismiss()
        self.window = self.make()
        self.window.open(0)
        self.solved()
        self.assertEqual((self.window.play.have, self.window.play.clicks), (have, 1))

    def test_a_solver_that_stops(self):
        self.begin()
        self.window.engine.process.kill()
        self.wait(lambda: self.window.engine.process is None)
        self.window.roll(self.window.ways[0])
        self.solved()
        self.assertFalse(self.window.problem)
        with mock.patch.object(crafting, "ENGINE", self.path / "nothing"):
            self.window.engine.stop()
            self.window.solve()
            self.assertIn("solver is missing", self.window.news.text())

    def test_escape_goes_one_step_back(self):
        self.begin()
        self.window.show_import()
        self.window.step_back()
        self.assertIs(self.window.pages.currentWidget(), self.window.play_page)
        self.window.step_back()
        self.assertFalse(self.window.isVisible())


class RouteTests(unittest.TestCase):
    def test_what_a_step_has_to_give(self):
        blue = {"rare": False, "good": [], "low": [], "junk": [0, 1]}
        rare = {"rare": True, "good": [], "low": [], "junk": [1, 1]}
        for before, goal, chance, better, text in (
            (None, blue, 0.5, 0.2, "Any suffix, or one you want"),
            (None, blue, 0.5, 0.5, "Any result is fine"),
            (blue, rare, 0.9, 0, "Any prefix"),
            (blue, rare | {"good": [14], "junk": [0, 1]}, 0.1, 0, "+ Cold damage to Attacks, the item turns rare"),
            (rare, rare | {"junk": [0, 1]}, 1, 0, "Removes an unwanted prefix"),
            (rare, rare | {"junk": [3, 1]}, 0.9, 0, "Any 2 prefixes"),
            (rare, rare | {"junk": [2, 1], "desecrated": "prefix"}, 0.9, 0, "Any desecrated prefix"),
        ):
            with self.subTest(text):
                self.assertEqual(craft_play.need("Rings", before, goal, chance, better), text)


class HotkeyTests(unittest.TestCase):
    def test_it_has_a_key(self):
        self.assertEqual(Settings().craft_key, "Ctrl+T")
        self.assertIn("craft_key", HOTKEYS)
        self.assertIn("craft_key", TABS["general"][1])
        keys = [getattr(Settings(), name) for name in HOTKEYS]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue(re.search(r'"craft_key": \(', Path(companion.__file__).read_text("utf-8")))


if __name__ == "__main__":
    unittest.main()
