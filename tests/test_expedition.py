"""The Expedition guide: Remnants, what they pay, and knowing the island from the log."""

import json
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from poe2_companion import expedition as know  # noqa: E402
from poe2_companion.game_log import LogReader  # noqa: E402
from poe2_companion.settings import Settings  # noqa: E402


class Prices:
    """Stands in for the prices on this computer."""

    league = "Test League"

    def __init__(self, **live: float):
        self.live = {"Divine Orb": 1.0, **live}
        self.hour = 1
        self.asked = 0

    def newest(self) -> int:
        return self.hour

    def divines(self, names, _kind):
        self.asked += 1
        return self.live.get(names[0])


def values(**live: float) -> know.Values:
    found = know.Values(Prices(**live))
    found.refresh()
    return found


class Remnants(unittest.TestCase):
    def test_every_start_can_be_shown(self):
        prices, count = values(), 0
        for rune in know.lit_runes():
            self.assertIn(rune, know.RUNES)
            for slot, size in know.starts(rune):
                count += 1
                found = know.rewards(rune, slot, size, prices)
                self.assertTrue(found, (rune, slot, size))
                for reward in found:
                    self.assertLessEqual(reward.size, size)
                    if reward.runes:
                        self.assertEqual(len(reward.runes), reward.size)
                        self.assertEqual(reward.runes[slot - 1], rune, reward)
                        self.assertLessEqual(set(reward.runes), set(know.RUNES))
        self.assertGreater(count, 150)

    def test_opulent_is_never_lit(self):
        self.assertNotIn("Opulent", know.lit_runes())

    def test_power_in_the_third_slot_pays_divines(self):
        found = {stop.rune + str(stop.slot): stop for stop in know.stops(values(), 1.0)}
        third = found["Power3"]
        self.assertEqual([(size, reward.count) for size, reward in third.pays if reward.name == "Divine Orb"],
                         [(4, 1), (5, 2), (6, 3), (9, 10)])  # fmt: skip
        self.assertEqual((third.sizes, third.short), ("4+", "1 to 10 Divines"))
        self.assertEqual(found["Power1"].pays[0][1].name, "Mirror of Kalandra")

    def test_a_higher_minimum_lists_fewer_and_says_the_right_amounts(self):
        prices = values()
        low, normal, high = (know.hint_stops(prices, least) for least in (0.5, 1.0, 3.0))
        self.assertGreater(len(low), len(normal))
        self.assertGreater(len(normal), len(high))
        self.assertEqual((high[0].rune, high[0].slot, high[0].sizes, high[0].short), ("Power", 3, "6+", "3 to 10 Divines"))
        self.assertTrue(all(stop.size < know.BIG for stop in low))

    def test_live_prices_come_first(self):
        prices = values(**{"Perfect Chaos Orb": 0.2, "Perfect Exalted Orb": 0.1})
        chaos = know.Reward("Perfect Chaos Orb", 3, 9, ())
        self.assertAlmostEqual(prices.of(chaos), 0.6)
        self.assertTrue(prices.is_live(chaos))
        self.assertNotIn(("Power", 4), [(stop.rune, stop.slot) for stop in know.stops(prices, 1.0)])
        mirror = know.Reward("Mirror of Kalandra", 1, 9, ())
        self.assertGreater(prices.of(mirror), 100)
        self.assertFalse(prices.is_live(mirror))
        self.assertIsNone(prices.of(know.Reward("Unique Ring", 1, 4, ())))

    def test_prices_are_looked_up_once_an_hour(self):
        prices = values()
        know.stops(prices, 1.0)
        asked = prices.worth.asked
        prices.refresh()
        know.stops(prices, 1.0)
        self.assertEqual(prices.worth.asked, asked)
        prices.worth.hour = 2
        prices.refresh()
        know.stops(prices, 1.0)
        self.assertEqual(prices.worth.asked, asked * 2)

    def test_titles(self):
        for name, count, title in (("Orb of Annulment", 3, "3 Orbs of Annulment"), ("Divine Orb", 10, "10 Divine Orbs"),
                                   ("Uncut Skill Gem (Level 20)", 1, "Uncut Skill Gem 20")):  # fmt: skip
            self.assertEqual(know.Reward(name, count, 9, ()).title, title)


class Islands(unittest.TestCase):
    def follow(self, *areas: str):
        island = None
        for area in areas:
            island = know.island_after(area, island)
        return island

    def test_only_grand_expeditions_count(self):
        self.assertEqual(self.follow("ExpeditionLogBook_Heath").name, "Moor of Fallen Skies")
        for area in ("HideoutTwisted", "MapSavanna", "G4_town", "ExpeditionSubArea_OlrothBoss"):
            self.assertIsNone(self.follow("ExpeditionLogBook_Heath", area), area)

    def test_a_cave_is_still_the_island(self):
        self.assertEqual(self.follow("ExpeditionLogBook_Atoll", "ExpeditionSubArea_Cavern").key, "Atoll")
        self.assertIsNone(self.follow("MapSavanna", "ExpeditionSubArea_Cavern"))

    def test_an_island_the_guide_does_not_know(self):
        self.assertEqual(self.follow("ExpeditionLogBook_New").name, "Grand Expedition")


class Reading(unittest.TestCase):
    def test_a_tail_skips_old_lines_and_keeps_new_ones(self):
        def line(area: str) -> str:
            return f'2026/12/30 16:00:00 1 2caa05ff [DEBUG Client 1] Generating level 81 area "{area}" with seed 5\n'

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Client.txt"
            path.write_text(line("MapOld") + "x" * 5000 + "\n" + line("ExpeditionLogBook_Reef"), "utf-8")
            seen = []
            reader = LogReader("", 0, lambda events, *_: seen.extend(e.text for e in events), lambda: path, tail=1000)
            while not reader.caught_up:
                reader.step()
            self.assertEqual(seen, ["ExpeditionLogBook_Reef"])
            with open(path, "a", encoding="utf-8") as file:
                file.write(line("HideoutCanal"))
            reader.step()
            self.assertEqual(seen[1:], ["HideoutCanal"])


class Guide(unittest.TestCase):
    def test_every_way_of_farming_has_everything(self):
        for farm in know.FARMS:
            self.assertTrue(know.STEPS[farm] and know.ORDER[farm] and know.PUT_IN[farm] and know.MASTERS[farm])
            for master in know.MASTERS[farm]:
                self.assertLessEqual(len(master.picks), 4)
        self.assertEqual(len(know.PASSIVES), 12)
        for passive in know.PASSIVES:
            self.assertTrue(all(passive.why.values()))
            self.assertIn(sum(map(bool, passive.option.values())), (0, 2))
            self.assertLessEqual(set(passive.first), set(know.FARMS))

    def test_tablet_search(self):
        url = know.tablet_url({"random": 1, "effect": 12, "items": 8}, "Test League", "securable")
        query = json.loads(urllib.parse.unquote(url.partition("?q=")[2]))["query"]
        self.assertEqual(query["type"], "Irradiated Tablet")
        found = {row["id"]: row["value"]["min"] for row in query["stats"][0]["filters"]}
        self.assertEqual(found["explicit.stat_588512487"], 1)
        self.assertEqual(found["explicit.stat_2065500219"], 12)
        self.assertEqual(found["explicit.stat_2306002879"], 8)

    def test_settings_survive(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            Settings(exp_avoid_runes=["Stone", 5], exp_min=3.0).save(path)
            again = Settings.load(path)
            self.assertEqual((again.exp_avoid_runes, again.exp_min, again.exp_hints), (["Stone"], 3.0, True))


if __name__ == "__main__":
    unittest.main()
