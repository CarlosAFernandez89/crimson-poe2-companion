"""The crafting planner: its data, and the solver against its own simulation."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from poe2_companion import crafting  # noqa: E402

# A Gold Ring with six wanted modifiers, at the prices of the day it was first worked out.
RING = dict(
    item="Rings", level=75,
    want=["cold damage to attacks:2", "physical damage to attacks:2", "rarity prefix", "rarity suffix", "all elemental resistances", "to all attributes"],
    prices={
        "Orb of Transmutation": 0.248, "Orb of Augmentation": 0.2, "Regal Orb": 0.783, "Exalted Orb": 1, "Chaos Orb": 18.2,
        "Greater Orb of Transmutation": 0.311, "Greater Orb of Augmentation": 0.366, "Greater Regal Orb": 2.13, "Greater Exalted Orb": 3.9,
        "Greater Chaos Orb": 55.3, "Perfect Orb of Transmutation": 13.9, "Perfect Orb of Augmentation": 69.7, "Perfect Regal Orb": 17.9,
        "Perfect Exalted Orb": 1020, "Perfect Chaos Orb": 1350, "Tul's Catalyst": 20.5, "Uul-Netol's Catalyst": 7.32,
        "Greater Essence of Opulence": 23, "Orb of Annulment": 143, "Omen of Light": 7625, "Omen of Sinistral Annulment": 2780,
        "Omen of Dextral Annulment": 2700, "Omen of Sinistral Erasure": 2850, "Omen of Dextral Erasure": 2490,
        "Omen of Catalysing Exaltation": 36.1, "Omen of Sinistral Exaltation": 17.9, "Omen of Dextral Exaltation": 9.75,
        "Omen of Greater Exaltation": 3.93, "Preserved Collarbone": 25.3, "Ancient Collarbone": 879, "Omen of Abyssal Echoes": 936,
        "Omen of Sinistral Necromancy": 98.4, "Omen of Dextral Necromancy": 101, "Essence of the Abyss": 12.7,
        "Omen of Sinistral Crystallisation": 49.6, "Omen of Dextral Crystallisation": 105, "Perfect Essence of the Mind": 2.77,
        "Swift Alloy": 5.71, "Fracturing Orb": 1210, "Auric Gold": 633, "Eternal Gold": 2210,
    },
)  # fmt: skip


class Data(unittest.TestCase):
    def test_every_item_type_is_complete(self):
        data = crafting.load()
        self.assertEqual(len(data["items"]), 59)
        self.assertIn("CC BY-NC-SA", data["licence"])
        for key, item in data["items"].items():
            for mod in item["mods"]:
                self.assertTrue(mod["tiers"], key)
                if not mod.get("desecrated") and not mod.get("only"):
                    self.assertTrue(all(tier[2] > 0 for tier in mod["tiers"]), (key, mod))
            for essence in item["essences"]:
                self.assertLess(essence["tier"], len(item["mods"][essence["mod"]]["tiers"]))


@unittest.skipUnless(crafting.ENGINE.exists(), "the solver isn't built")
class Solver(unittest.TestCase):
    def setUp(self):
        self.engine = crafting.Engine()
        self.addCleanup(self.engine.close)

    def agree(self, within: float, **request) -> dict:
        plan = self.engine.ask(cmd="solve", seconds=3, **request)
        sim = plan["simulated"]
        self.assertEqual(sim["lost"], 0, "the simulation met an item the solver doesn't know")
        self.assertAlmostEqual(sim["mean"] / plan["cost"], 1, delta=within + 4 * sim["error"] / sim["mean"])
        return plan

    def test_hard_ring(self):
        """The first version, in Python, came to 599 div at 333 ex, before some moves were added."""
        plan = self.agree(0.05, **RING)
        self.assertAlmostEqual(plan["cost"] / 333, 590, delta=15)
        self.assertEqual(plan["stages"][-1]["moves"], [])
        self.assertEqual(len(plan["stages"][-1]["good"]), 6)

    def test_other_items(self):
        for item, want in {
            "Boots_dex": ["movement speed", "maximum life:3", "+(41-45)% to fire:3", "+(41-45)% to cold:3"],
            "Body_Armours_str": ["(8-10)% increased maximum life", "+(225-250) to maximum life:3", "fire and chaos"],
            "Bows": ["Penetrate Fire", "(170-179)% increased physical prefix:2", "(17-19)% increased attack speed:2"],
            "Foci": ["0:2", "3:2", "5:2", "7:2"],
            "Quivers": ["0:1", "1:1", "3:1", "4:1"],
            "Ruby": ["12", "13", "14", "8"],
            "Life_Flasks": ["0"],
        }.items():
            with self.subTest(item=item):
                self.agree(0.08, item=item, want=want)

    def test_every_run_is_the_same(self):
        ask = dict(cmd="solve", item="Foci", want=["0:2", "3:2"], runs=50, seconds=60)
        one, two = self.engine.ask(**ask, threads=1), self.engine.ask(**ask, threads=4)
        self.assertEqual((one["cost"], one["stages"], one["simulated"]["mean"]), (two["cost"], two["stages"], two["simulated"]["mean"]))

    def test_next_move(self):
        self.engine.ask(cmd="solve", item="Boots_dex", want=["12:1", "5:3"])
        done = self.engine.ask(cmd="next", rare=True, mods=[{"mod": 12, "tier": 1}, {"mod": 5, "tier": 2}, {"side": "suffix"}])
        self.assertEqual(done["do"], "done")
        blue = self.engine.ask(cmd="next", rare=False, mods=[{"mod": 12, "tier": 1}])
        self.assertEqual(blue["do"], "use")
        self.assertAlmostEqual(sum(one["chance"] for one in blue["odds"]) + blue["ruined"], 1, places=4)
        self.assertIn("You have a blue with", crafting.report_next("Boots_dex", blue))

    def test_it_says_what_is_wrong(self):
        for want, why in {("nothing like this",): "No modifier fits", ("resistance",): "More than one", ("57", "80"): "one desecrated"}.items():
            with self.assertRaisesRegex(crafting.CraftError, why):
                self.engine.ask(cmd="solve", item="Ruby" if "57" in want else "Rings", want=list(want))
        with self.assertRaisesRegex(crafting.CraftError, "needs an item of level"):
            self.engine.ask(cmd="solve", item="Boots_dex", want=["12:1"], level=40)

    def test_report(self):
        plan = self.engine.ask(cmd="solve", item="Amulets", want=["60", "9:3"])
        text = crafting.report(plan)
        self.assertIn("Level of all Skills", text)
        self.assertIn("Start: ", text)


if __name__ == "__main__":
    unittest.main()
