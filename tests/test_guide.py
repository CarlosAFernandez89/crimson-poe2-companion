"""The Ritual guide's rules, and that its searches match the price check's."""

import json
import re
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from poe2_companion import ritual_guide as guide  # noqa: E402
from poe2_companion.itemparser import DATA_DIR, parse_item  # noqa: E402
from poe2_companion.stash import LIMIT, between  # noqa: E402
from poe2_companion.trade import SearchOptions, build_filters, search_url  # noqa: E402

LEAGUE = "Conquerors of Wraeclast"


def query(url):
    return json.loads(urllib.parse.unquote(url.partition("?q=")[2]))


def item_text(mods):
    lines = [guide.MODS[key].line.replace("#", str(value)) for key, value in mods.items()]
    return "\n".join([
        "Item Class: Tablet", "Rarity: Rare", "Grim Tablet", "Ritual Tablet", "--------",
        "Adds Ritual Altars to a Map", "10 uses remaining (implicit)", "--------", *lines,
    ])  # fmt: skip


class SearchTests(unittest.TestCase):
    def test_same_search_as_checking_such_a_tablet(self):
        for key, mod in guide.MODS.items():
            with self.subTest(key):
                item = parse_item(item_text({key: mod.high}))
                self.assertEqual([line for line in item.unknown if "Adds Ritual" not in line], [])
                rows = build_filters(item, 0)
                for row in rows:
                    row.enabled = row.label != "Item level"
                wanted = query(search_url(item, rows, SearchOptions(LEAGUE)))
                url = guide.tablet_url(guide.Tablet(mods={key: mod.high}), LEAGUE, "securable")
                self.assertEqual(query(url), wanted)
                self.assertTrue(url.startswith(
                    "https://www.pathofexile.com/trade2/search/poe2/Conquerors%20of%20Wraeclast?q="
                ))  # fmt: skip
                url.encode("ascii")

    def test_freedom_of_faith(self):
        any_cost = query(guide.tablet_url(guide.Tablet("faith"), LEAGUE, "any"))["query"]
        self.assertEqual((any_cost["name"], any_cost["type"]), ("Freedom of Faith", "Ritual Tablet"))
        self.assertEqual(any_cost["stats"][0]["filters"], [])
        low = query(guide.tablet_url(guide.Tablet("faith", cost=12), LEAGUE, "any"))["query"]
        self.assertEqual(low["stats"][0]["filters"][0]["value"], {"max": 12})

    def test_number_patterns(self):
        for low in range(0, 71):
            for high in range(low, 71):
                pattern = re.compile(between(low, high))
                found = {number for number in range(100) if pattern.fullmatch(str(number))}
                self.assertEqual(found, set(range(low, high + 1)), (low, high))

    def test_stash_search_lights_up_good_enough_tablets(self):
        def lights_up(search, text):
            words = re.findall(r'"([^"]*)"', search)
            return all(any(re.search(word, line, re.I) for line in text.split("\n")) for word in words)

        for key, mod in guide.MODS.items():
            least = (mod.low + mod.high + 1) // 2
            search = guide.stash_search(guide.Tablet(mods={key: least}))
            self.assertTrue(lights_up(search, item_text({key: least})), search)
            self.assertTrue(lights_up(search, item_text({key: mod.high})), search)
            self.assertFalse(lights_up(search, item_text({"defer" if key != "defer" else "omens": 25})), search)
            if not mod.fixed:
                self.assertFalse(lights_up(search, item_text({key: least - 1})), search)
        once = "Ritual Altars in Map allow rerolling Favours an additional time"
        self.assertTrue(lights_up(guide.stash_search(guide.Tablet(mods={"more": 1})), once))
        for _title, _text, make in guide.GOALS.values():
            for tablet in make():
                self.assertLessEqual(len(guide.stash_search(tablet)), LIMIT)


class SetTests(unittest.TestCase):
    def test_deferring_adds_up_with_the_atlas(self):
        progress = guide.Progress()
        self.assertEqual(progress.totals().boxes()[0][1], "50% cheaper")
        self.assertIn("50% more", progress.totals().advice())
        self.assertIn("Patient Devotion", progress.totals().advice())
        progress.nodes.add(guide.DEVOTION)
        self.assertEqual(progress.totals().boxes()[0][1:], ("Free", "50% Atlas, 50% tablets", True))
        self.assertEqual(progress.totals().advice(), "")
        self.assertEqual(progress.totals().boxes()[1][1], "+90%")
        progress.tablets[1].mods["defer"] = 30
        self.assertIn("5% more cheaper", progress.totals().advice())
        progress.tablets[2] = guide.Tablet("faith")
        self.assertIn("unique", progress.totals().advice())

    def test_two_of_each_side(self):
        tablet = guide.Tablet(mods={"defer": 25, "omens": 45, "pack": 5})
        self.assertEqual(tablet.can_add(guide.SUFFIX), [])
        self.assertNotIn("pack", tablet.can_add(guide.PREFIX))
        self.assertIn("rare", tablet.can_add(guide.PREFIX))


class ProgressTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "new" / "guide.json"

    def test_steps_maps_and_uses(self):
        progress = guide.Progress()
        progress.tablets[1].bought = True
        for _ in guide.STEPS:
            progress.next_step()
        self.assertEqual((progress.map, len(progress.done)), (1, len(guide.STEPS)))
        progress.next_step()
        self.assertEqual((progress.map, progress.done, progress.uses_left()), (2, set(), 9))
        self.assertEqual([progress.finish_map() for _ in range(5)], [False] * 4 + [True])
        self.assertEqual((progress.map, progress.uses_left()), (1, 4))

    def test_undo_step(self):
        progress = guide.Progress()
        progress.tablets[1].bought = True
        uses = progress.uses_left()
        for _ in range(len(guide.STEPS) + 1):
            progress.next_step()
        self.assertEqual((progress.map, progress.uses_left()), (2, uses - 1))
        progress.undo_step()
        self.assertEqual((progress.map, len(progress.done), progress.uses_left()), (1, len(guide.STEPS), uses))
        for left in reversed(range(len(guide.STEPS))):
            progress.undo_step()
            self.assertEqual(len(progress.done), left)
        progress.undo_step()
        self.assertEqual((progress.map, progress.done), (1, set()))

    def test_saved_and_read_back(self):
        progress = guide.Progress.load(self.path)
        progress.choose("belts")
        progress.tablets[1].mods["pack"] = 6
        progress.tablets[1].bought = True
        progress.nodes, progress.done, progress.map = {"chants"}, {"boss"}, 4
        progress.save()
        self.assertEqual(guide.Progress.load(self.path), progress)

    def test_damaged_file(self):
        self.path.parent.mkdir()
        for text in ("", "[]", '{"tablets": 5}', '{"tablets": [{}, {}, {}]}', "null"):
            self.path.write_text(text)
            self.assertEqual(guide.Progress.load(self.path), guide.Progress(path=self.path))
        saved = {"goal": "?", "tablets": [{"kind": "x", "mods": {"defer": 999, "gone": 3}, "cost": 0,
                 "bought": 1, "uses": 99}] * 3, "nodes": ["gone"], "done": [], "map": 40}  # fmt: skip
        self.path.write_text(json.dumps(saved))
        progress = guide.Progress.load(self.path)
        self.assertEqual(progress.tablets[0], guide.Tablet("rare", {"defer": 30}, 10, False, 10))
        self.assertEqual((progress.goal, progress.nodes, progress.map), ("", set(), 6))


class ShoppingTests(unittest.TestCase):
    def test_belts_first_then_omens_by_price(self):
        prices = {"Mageblood": 560, "Omen of Whittling": 5, "Omen of Sinistral Erasure": 6.5, "Omen of Refreshment": 0.01}
        worth = mock.Mock(divines=lambda names, _kind: prices.get(names[0]))
        rows = guide.shopping(worth, [name for name in prices if "Omen" in name] + ["Omen of Light"], 1)
        self.assertEqual([row[:2] for row in rows], [
            ("Mageblood", 560), ("Headhunter", None), ("Omen of Sinistral Erasure", 6.5), ("Omen of Whittling", 5),
        ])  # fmt: skip
        self.assertIn("79", rows[2][2])

    def test_omens_ritual_does_not_offer_are_left_out(self):
        omens = json.loads((DATA_DIR / "exchange.json").read_text("utf-8"))
        self.assertLessEqual(guide.NOT_OFFERED, set(omens))  # catches a misspelled name
        worth = mock.Mock(divines=lambda _names, _kind: 50)
        names = ["Omen of the Hunt", "Omen of Light", "Omen of Chaotic Rarity", "Omen of Whittling"]
        self.assertEqual([row[0] for row in guide.shopping(worth, names, 1)][2:], ["Omen of Whittling"])


if __name__ == "__main__":
    unittest.main()
