"""The list of everything that changes how crafting works, and the planner keeping to it."""

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from poe2_companion import crafting  # noqa: E402

RING = """Item Class: Rings
Rarity: {rarity}
{name}
--------
Item Level: 82
--------
{implicit} (implicit)
--------
{mods}
"""
SUFFIXES = ["+(41-45)% to Fire Resistance", "+(41-45)% to Cold Resistance", "+(41-45)% to Lightning Resistance", "+(31-33) to Dexterity"]


def ring(name: str, implicit: str, *mods: str, rarity: str = "Rare") -> dict:
    return crafting.read_item(RING.format(name=f"Foe Loop\n{name}" if rarity == "Rare" else name, rarity=rarity, implicit=implicit, mods="\n".join(mods)))


class TheList(unittest.TestCase):
    def test_nothing_new_is_left_unread(self):
        """A material or line the list doesn't know needs a look: see tools/build_craft_rules.py."""
        rules, data = crafting.rules(), crafting.load()
        self.assertEqual([name for name, row in rules["materials"].items() if row["status"] == "new"], [])
        self.assertEqual([row["line"] for row in rules["lines"] if row["status"] == "new"], [])
        self.assertEqual([name for name in data["prices"] if name not in rules["materials"]], [])
        for row in rules["materials"].values():
            self.assertTrue(row["tags"] or row["status"] == "other")
            self.assertTrue(row["status"] == "works" or row["why"])

    def test_every_base_with_its_own_limits_is_listed(self):
        bases = json.loads((crafting.DATA.parent / "extras.json").read_text("utf-8"))["bases"]
        odd = {name: crafting.limits_of(lines) for rows in bases.values() for name, _, _, lines in rows if "allowed" in "".join(lines)}
        self.assertGreater(len(odd), 10)
        self.assertEqual(odd, {name: base["limits"] for name, base in crafting.rules()["bases"].items() if "limits" in base})

    def test_tags_and_the_solver_agree(self):
        """Searching the tags finds exactly the materials the solver can use, for every item type."""
        items = crafting.load()["items"]
        with crafting.Engine() as engine:
            for page, item in items.items():
                first = next(at for at, mod in enumerate(item["mods"]) if not mod.get("desecrated") and not mod.get("only"))
                used = set()
                for level in (82, 60, 35):
                    engine.ask(cmd="solve", item=page, want=[[first, len(item["mods"][first]["tiers"])]], level=level, runs=1)
                    used |= {name for step in engine.ask(cmd="steps")["steps"] for name in step}
                self.assertEqual(used, set(crafting.materials_for(page)), page)

    def test_it_says_why_a_material_cannot_be_used(self):
        for name, page, why in (
            ("Preserved Rib", "Rings", "doesn't work on Rings"), ("Omen of Corruption", "Rings", "doesn't drop any more"), ("Divine Orb", "Rings", "only rolls the numbers"),
            ("Exlted Orb", "Rings", "no crafting material"), ("Ire of Aldur", "Boots_dex", "doesn't work on"), ("Flesh Catalyst", "Belts", "doesn't work on"),
        ):  # fmt: skip
            self.assertIn(why, crafting.why_not([name], page))
        self.assertEqual(crafting.why_not(["Exalted Orb", "Omen of Sinistral Exaltation"], "Rings"), "")


class Limits(unittest.TestCase):
    def setUp(self):
        self.engine = crafting.Engine()
        self.addCleanup(self.engine.close)

    def solve(self, **request) -> dict:
        plan = self.engine.ask(cmd="solve", runs=20000, seconds=10, **request)
        self.assertEqual(plan["simulated"]["lost"], 0)
        self.assertAlmostEqual(plan["simulated"]["mean"], plan["cost"], delta=plan["cost"] * 0.07)
        return plan

    def test_bases_that_change_how_many_modifiers_fit(self):
        self.solve(item="Rings", want=["14:3", "9:4"], **crafting.base_rules("Dusk Ring"))
        blue = self.engine.ask(cmd="next", rare=False, mods=[{"side": "prefix"}])
        self.assertTrue(any(way["move"]["kind"] == "augment" and any(one["item"]["junk"] == [2, 0] for one in way["outcomes"]) for way in blue["ways"]))
        want = ["14:3", "9:4", "12:4", "13:4"]
        with self.assertRaisesRegex(crafting.CraftError, "more than 3 prefixes"):
            self.engine.ask(cmd="solve", item="Rings", want=want)
        self.solve(item="Rings", want=want, **crafting.base_rules("Dusk Ring"))
        with self.assertRaisesRegex(crafting.CraftError, "more than 1 suffixes"):
            self.engine.ask(cmd="solve", item="Rings", want=["4:4", "5:4"], **crafting.base_rules("Penumbra Ring"))

    def test_serles_triumph_fits_four_suffixes(self):
        """3 and 4 on a rare item, 1 and 2 on a blue one."""
        rune, full = ["Serle's Triumph"], [{"side": "prefix"}] * 3 + [{"side": "suffix"}] * 3
        want = [[0, 6], [1, 6], [2, 6], [3, 6], [5, 7], [6, 7], [7, 5]]  # seven takes half a minute, so only what's said about it is tried
        with self.assertRaisesRegex(crafting.CraftError, "more than 3 suffixes"):
            self.engine.ask(cmd="solve", item="Boots_dex", want=want)
        self.solve(item="Boots_dex", want=want[:4], runes=rune)
        step = crafting.check_step(self.engine, "Boots_dex", ["Exalted Orb"], rare=True, mods=full, runes=rune)
        self.assertTrue(all(one["item"]["junk"][0] == 3 for one in step["outcomes"]))
        self.assertFalse(crafting.check_step(self.engine, "Boots_dex", ["Exalted Orb"], rare=True, mods=full)["possible"])
        blue = [{"side": "prefix"}, {"side": "suffix"}]
        self.assertTrue(crafting.check_step(self.engine, "Boots_dex", ["Orb of Augmentation"], rare=False, mods=blue, runes=rune)["possible"])
        self.assertFalse(crafting.check_step(self.engine, "Boots_dex", ["Orb of Augmentation"], rare=False, mods=blue)["possible"])

    def test_the_weights_shown_are_the_ones_planned_with(self):
        rune = "Uhtred's Sidereus"
        plain, greater, perfect = "Orb of Augmentation", "Greater Orb of Augmentation", "Perfect Orb of Augmentation"
        for page, mod, tier, level, runes, orb in (
            ("Boots_dex", 7, 1, 82, [], plain), ("Rings", 2, 4, 60, [], plain), ("Boots_dex", 42, 2, 82, [rune], plain),
            ("Boots_dex", 1, 2, 82, [], greater), ("Boots_dex", 1, 2, 82, [], perfect), ("Boots_dex", 7, 1, 82, [], perfect), ("Rings", 2, 4, 60, [], perfect),
        ):  # fmt: skip
            side = crafting.load()["items"][page]["mods"][mod]["side"]
            weight, share, sure = crafting.weight_of(page, mod, range(1, tier + 1), level, runes=runes, floor={plain: 0, greater: 44, perfect: 70}[orb])
            self.assertEqual(sure, "guess" if runes else "")
            self.assertGreater(weight, 0)
            self.solve(item=page, want=[[mod, tier]], level=level)
            # A blue item with the other side taken can only get this side
            mods = [{"side": ("suffix", "prefix")[side]}]
            step = crafting.check_step(self.engine, page, [orb], rare=False, mods=mods, runes=runes, level=level)
            hit = sum(one["chance"] for one in step["outcomes"] if mod in one["item"]["good"])
            self.assertAlmostEqual(hit, share, places=3)
        life = crafting.load()["items"]["Boots_dex"]["mods"][5]
        self.assertEqual(crafting.rollable(life, 82, 70), [1])  # none is that high, so the best one still comes
        self.assertEqual(crafting.weight_of("Rings", 2, [1], 60), (0, 0, ""))  # needs item level 74
        bones = next(at for at, one in enumerate(crafting.load()["items"]["Rings"]["mods"]) if one.get("desecrated"))
        self.assertEqual(crafting.weight_of("Rings", bones, [1]), (0, 0, ""))

    def test_staying_blue_until_two_are_on(self):
        request = {"item": "Rings", "want": ["14:3", "23:1", "9:5"]}
        cheapest = self.solve(**request)
        blue = self.engine.ask(cmd="compare", blue=True, **request)
        # Comparing leaves the solved craft alone
        self.assertAlmostEqual(self.engine.ask(cmd="next", fresh=True)["spend"], cheapest["cost"], delta=cheapest["cost"] * 0.01)
        plan = self.solve(blue=True, **request)
        self.assertEqual(plan["stay"], 2)
        self.assertAlmostEqual(plan["cost"], blue["cost"], delta=plan["cost"] * 0.01)
        self.assertGreater(plan["cost"], cheapest["cost"])
        self.assertIn("Orb of Annulment", [name for name, _, _ in plan["materials"]])
        for mods in ([{"side": "prefix"}], [{"side": "prefix"}, {"side": "suffix"}], [{"mod": 14, "tier": 1}], [{"mod": 14, "tier": 1}, {"side": "suffix"}]):
            now = self.engine.ask(cmd="next", rare=False, mods=mods, ways=50)
            self.assertEqual(now["do"], "use")
            self.assertEqual({way["move"]["kind"] for way in now["ways"]} - {"augment", "annul"}, set())
        ready = self.engine.ask(cmd="next", rare=False, mods=[{"mod": 14, "tier": 1}, {"mod": 23, "tier": 1}])
        self.assertNotIn(ready["ways"][0]["move"]["kind"], ("augment", "annul"))

    def test_a_rune_goes_in_at_any_stage(self):
        rune, orb = "Uhtred's Sidereus", "Orb of Transmutation"
        mods = crafting.load()["items"]["Boots_dex"]["mods"]
        want = [[next(at for at, mod in enumerate(mods) if mod.get("rune") == rune and mod["side"] == side), 1] for side in (0, 1)]
        plan = self.solve(item="Boots_dex", want=want, runes=list(crafting.RUNES), sockets=3)
        # The way players do it: the rune first, and both modifiers before the item turns rare
        self.assertEqual(plan["start"], rune)
        steps = self.engine.ask(cmd="route", fresh=True)["steps"]
        self.assertEqual([step["move"]["kind"] for step in steps[:3]], ["start", "transmute", "augment"])
        for name in (rune, *crafting.RUNES):
            white = crafting.check_step(self.engine, "Boots_dex", [name], fresh=True)
            self.assertEqual([one["item"]["runes"] for one in white["outcomes"]], [[name]])
            self.assertTrue(white["outcomes"][0]["item"]["white"])
            for rare in (False, True):
                self.assertTrue(crafting.check_step(self.engine, "Boots_dex", [name], rare=rare, mods=[{"side": "prefix"}])["possible"])
        ready = {"white": True, "runes": [rune], "mods": []}
        chance = lambda way: sum(one["chance"] for one in way["outcomes"] if one["item"]["good"])  # noqa: E731
        self.assertGreater(chance(crafting.check_step(self.engine, "Boots_dex", [orb], **ready)), 0)
        self.assertEqual(chance(crafting.check_step(self.engine, "Boots_dex", [orb], fresh=True)), 0)
        self.assertIn("needs an Orb of Transmutation", crafting.check_step(self.engine, "Boots_dex", ["Exalted Orb"], **ready)["why"])
        self.assertIn("already has this rune", crafting.check_step(self.engine, "Boots_dex", [rune], **ready)["why"])

    def test_more_quality_helps_a_catalyst(self):
        self.assertEqual(crafting.base_rules("Breach Ring")["more_quality"], 20)
        want = ["14:1", "9:1", "10:1"]
        cheap = {"Flesh Catalyst": 3, "Tul's Catalyst": 3, "Reaver Catalyst": 3}
        gold, breach = (self.solve(item="Rings", want=want, prices=cheap, **crafting.base_rules(name)) for name in ("Gold Ring", "Breach Ring"))
        self.assertIn("Omen of Catalysing Exaltation", [name for name, _, _ in gold["materials"]])
        self.assertLess(breach["cost"], gold["cost"])

    def test_essence_of_the_breach_helps_catalysts(self):
        mods = [{"mod": 9, "tier": 1}, {"side": "prefix"}, {"side": "suffix"}]
        want = ["9:1", "4:1", "5:1", "6:1"]
        allowed = self.solve(item="Rings", want=want, allow=["Essence of the Breach"])
        self.assertIn("Essence of the Breach", [name for name, _, _ in allowed["materials"]])
        plan = self.solve(item="Rings", want=want)
        self.assertNotIn("Essence of the Breach", [name for name, _, _ in plan["materials"]])
        use = ["Exalted Orb", "Omen of Catalysing Exaltation", "Xoph's Catalyst"]
        before = crafting.check_step(self.engine, "Rings", use, rare=True, mods=mods)
        self.assertEqual(before["move"]["use"][2][1], 20)
        essence = crafting.check_step(self.engine, "Rings", ["Essence of the Breach"], rare=True, mods=mods)
        self.assertEqual((essence["takes"], essence["takes_side"]), (1, "prefix"))
        self.assertAlmostEqual(essence["loses"], 1 / 3, places=4)
        for one in essence["outcomes"]:
            self.assertTrue(one["item"]["more_quality"])
            self.assertEqual((one["item"]["fractured"], one["item"]["crafted"]), ("prefix", "prefix"))
        fractured = mods[:2] + [{"side": "suffix", "fractured": True}]
        self.assertIn("already has one", crafting.check_step(self.engine, "Rings", ["Essence of the Breach"], rare=True, mods=fractured)["why"])
        fire = lambda way: sum(one["chance"] for one in way["outcomes"] if 4 in one["item"]["good"])  # noqa: E731
        ready = [{"mod": 9, "tier": 1}, {"mod": 53, "tier": 1, "fractured": True, "crafted": True}]
        after = [way for way in self.engine.ask(cmd="next", ways=200, rare=True, mods=ready)["ways"] if way["move"]["use"][0][0] == "Exalted Orb" and ["Xoph's Catalyst", 40] in way["move"]["use"] and "side" not in way["move"]]
        self.assertEqual(len(after), 1)
        self.assertGreater(fire(after[0]), fire(before))
        fresh = crafting.Engine()  # an item nobody has asked about before gets the same answer
        self.addCleanup(fresh.close)
        fresh.ask(cmd="solve", item="Rings", want=want, runs=10)
        self.assertAlmostEqual(fresh.ask(cmd="next", rare=True, mods=ready)["spend"], self.engine.ask(cmd="next", rare=True, mods=ready)["spend"], delta=1)

    def test_a_step_that_would_break_the_item(self):
        """With three wanted prefixes there's no place for one that never goes away."""
        self.engine.ask(cmd="solve", item="Rings", want=["9:1", "14:1", "10:1"], runs=10)
        mine = crafting.check_step(self.engine, "Rings", ["Essence of the Breach"], rare=True, mods=[{"mod": 9, "tier": 1}, {"side": "suffix"}])
        self.assertEqual((mine["ruined"], mine["loses"]), (1, 1))

    def test_careful(self):
        want = ["9:4", "4:4", "5:4"]
        bold, careful = (self.solve(item="Rings", want=want, careful=careful) for careful in (False, True))
        self.assertGreaterEqual(careful["cost"] * 1.1, bold["cost"])
        item = {"rare": True, "mods": [{"mod": 9, "tier": 1}, {"mod": 4, "tier": 1}, {"side": "suffix"}, {"side": "suffix"}]}
        ways = self.engine.ask(cmd="next", ways=200, **item)["ways"]
        self.assertTrue(ways)
        for way in ways:
            self.assertNotIn("loses", way)
            self.assertNotIn("takes", way)

    def test_runes(self):
        want = [[1, 5], [2, 5], [3, 5], [0, 5]]
        with self.assertRaisesRegex(crafting.CraftError, "more than 3 suffixes"):
            self.engine.ask(cmd="solve", item="Boots_dex", want=want)
        plan = self.solve(item="Boots_dex", want=want, runes=["Serle's Triumph"])
        self.assertGreaterEqual(next(uses for name, uses, _ in plan["materials"] if name == "Serle's Triumph"), 1)

    def test_a_second_crafted_modifier(self):
        mods = crafting.load()["items"]["Rings"]["mods"]
        only = [at for at, mod in enumerate(mods) if mod.get("only")]
        pair = next([a, b] for a in only for b in only if a < b and mods[a]["family"] != mods[b]["family"] and mods[a]["tiers"][0][0] <= 82 and mods[b]["tiers"][0][0] <= 82)
        want = [[at, len(mods[at]["tiers"])] for at in pair]
        with self.assertRaisesRegex(crafting.CraftError, "Astrid's Creativity"):
            self.engine.ask(cmd="solve", item="Rings", want=want)
        with self.assertRaisesRegex(crafting.CraftError, "Astrid's Creativity"):  # a ring has no socket for it
            self.engine.ask(cmd="solve", item="Rings", want=want, runes=["Astrid's Creativity"])
        self.solve(item="Rings", want=want, runes=["Astrid's Creativity"], **crafting.base_rules("Grasping Ring"))

    def test_a_base_that_cannot_roll_everything(self):
        rules = crafting.base_rules("Ashen Staff")
        mods = crafting.load()["items"]["Staves"]["mods"]
        self.assertIn("Cold Spell", mods[rules["never"][1]]["tiers"][0][1] + mods[rules["never"][0]]["tiers"][0][1])
        with self.assertRaisesRegex(crafting.CraftError, "This base can't roll"):
            self.engine.ask(cmd="solve", item="Staves", want=[[rules["never"][0], 1]], **rules)


class Reading(unittest.TestCase):
    def test_limits_come_from_the_item(self):
        dusk = ring("Dusk Ring", "+1 Prefix Modifier allowed\n-1 Suffix Modifier allowed", "+42% to Fire Resistance")
        self.assertEqual(dusk["limits"], [1, -1])
        self.assertEqual(crafting.start_from(dusk)["limits"], [1, -1])

    def test_runes_come_from_the_item(self):
        socketed = ring("Gold Ring", "+1 Suffix Modifier allowed (rune)\n15% increased Rarity of Items found", *(re.sub(r"\((\d+)-\d+\)", r"\1", line) for line in SUFFIXES))
        self.assertEqual((socketed["limits"], socketed["runes"]), ([0, 0], ["Serle's Triumph"]))
        self.assertEqual(len(socketed["mods"]), 4)
        with crafting.Engine() as engine:
            plan = engine.ask(cmd="solve", item="Rings", want=["4:5", "5:5"], runs=200, **crafting.start_from(socketed))
            self.assertEqual(plan["from"]["have"]["runes"], ["Serle's Triumph"])
            self.assertEqual(plan["from"]["have"]["junk"], [0, 2])

    def test_it_says_what_it_cannot_plan(self):
        for name, line, why in (
            ("Gold Ring", "Bears the Mark of the Abyssal Lord", "Mark of the Abyssal Lord"),
        ):  # fmt: skip
            with self.assertRaisesRegex(crafting.CraftError, why):
                ring(name, line, "+42% to Fire Resistance")

    def test_grasping_mail_rolls_ring_modifiers(self):
        mail = RING.format(name="Foe Shell\nGrasping Mail", rarity="Rare", implicit="Can roll Ring Modifiers", mods="Adds 22 to 34 Cold damage to Attacks")
        read = crafting.read_item(mail.replace("Class: Rings", "Class: Body Armours").replace("Item Level", "Armour: 300\nEvasion Rating: 200\nEnergy Shield: 90\n--------\nItem Level"))
        self.assertEqual((read["item"], read["sockets"], read["unread"]), ("Grasping_Mail", 2, []))
        self.assertIn("mod", read["mods"][0])


class YourOwnStep(unittest.TestCase):
    def setUp(self):
        self.engine = crafting.Engine()
        self.addCleanup(self.engine.close)
        self.engine.ask(cmd="solve", item="Boots_dex", want=["12:2", "5:3", "1:3"], runs=10)

    def step(self, *use: str, **item) -> dict:
        return crafting.check_step(self.engine, "Boots_dex", list(use), **item)

    def test_it_matches_the_plan(self):
        """A step the planner also lists comes out the same."""
        for here in ({"rare": False, "mods": [{"mod": 12, "tier": 1}]}, {"rare": True, "mods": [{"mod": 12, "tier": 1}, {"side": "suffix"}, {"side": "prefix"}]}):
            for way in self.engine.ask(cmd="next", ways=40, **here)["ways"]:
                use = [name for name, _ in way["move"]["use"]]
                mine = self.step(*use, **here)
                self.assertTrue(mine["possible"], use)
                self.assertLessEqual(mine["left"], way["left"] * 1.001)
                self.assertAlmostEqual(sum(one["chance"] for one in mine["outcomes"]) + mine["ruined"], 1, places=4)

    def test_it_says_why_not(self):
        blue = {"rare": False, "mods": [{"mod": 12, "tier": 1}]}
        full = {"rare": True, "mods": [{"side": "prefix"}] * 3 + [{"side": "suffix"}] * 3}
        for use, item, why in (
            (["Exalted Orb"], blue, "rare"), (["Regal Orb"], full, "blue"), (["Exalted Orb"], full, "full"), (["Exalted Orb"], {"fresh": True}, "white"),
            (["Omen of Whittling"], full, "do nothing alone"), (["Exalted Orb", "Omen of Whittling"], full, "does nothing with"),
            (["Exalted Orb", "Chaos Orb"], full, "one at a time"), (["Preserved Collarbone"], full, "doesn't work on Boots"),
            (["Orb of Annulment", "Omen of Light"], full, "desecrated"),
        ):  # fmt: skip
            mine = self.step(*use, **item)
            self.assertFalse(mine["possible"], use)
            self.assertIn(why, mine["why"])
            self.assertIn("Not possible", crafting.report_step("Boots_dex", None, mine))

    def test_steps_the_plan_would_never_take(self):
        mine = self.step("Orb of Alchemy", rare=False, mods=[{"mod": 12, "tier": 1}])
        self.assertTrue(mine["possible"])
        for one in mine["outcomes"]:
            self.assertTrue(one["item"]["rare"])
            self.assertEqual(len(one["item"]["good"]) + len(one["item"]["low"]) + len(one["item"].get("like", [])) + sum(one["item"]["junk"]), 4)
        lost = self.step("Orb of Annulment", rare=True, mods=[{"mod": 12, "tier": 1}, {"mod": 5, "tier": 1}, {"mod": 1, "tier": 1, "fractured": True}])
        self.assertEqual(sorted((one["item"]["good"], round(one["chance"], 4)) for one in lost["outcomes"]), [([5, 1], 0.5), ([12, 1], 0.5)])

    def test_bones_go_where_there_is_room(self):
        def side(prefixes: int, suffixes: int, *omen: str) -> float | str:
            mine = self.step("Preserved Rib", *omen, rare=True, mods=[{"side": "prefix"}] * prefixes + [{"side": "suffix"}] * suffixes)
            if not mine["possible"]:
                return mine["why"]
            return round(sum(one["chance"] for one in mine["outcomes"] if one["item"]["desecrated"] in ("prefix", 12, 5)), 3)
        self.assertEqual([side(1, 1), side(3, 1), side(1, 3)], [0.5, 0, 1])
        self.assertEqual([side(1, 1, "Omen of Sinistral Necromancy"), side(1, 1, "Omen of Dextral Necromancy")], [1, 0])
        self.assertEqual(side(3, 1, "Omen of Sinistral Necromancy"), "The prefixes are full")

    def test_crystallisation_picks_what_an_essence_removes(self):
        essence = next(one for one in crafting.load()["items"]["Boots_dex"]["essences"] if one["swap"] and crafting.load()["items"]["Boots_dex"]["mods"][one["mod"]]["side"])
        mods = [{"mod": 12, "tier": 1}, {"side": "suffix"}]
        for omen, lost in (("Omen of Sinistral Crystallisation", 1), ("Omen of Dextral Crystallisation", 0)):
            mine = self.step(essence["name"], omen, rare=True, mods=mods)
            self.assertEqual(round(mine.get("loses", 0), 3), lost)

    def test_whittling_takes_the_lowest_modifier(self):
        mods = [{"mod": 12, "tier": 1}, {"mod": 5, "tier": 1}, {"mod": 2, "tier": 8}]
        mine = self.step("Chaos Orb", "Omen of Whittling", rare=True, mods=mods)
        self.assertTrue(all({12, 5} <= set(one["item"]["good"]) for one in mine["outcomes"]))
        self.assertIn("Import the item", self.step("Chaos Orb", "Omen of Whittling", rare=True, mods=[{"side": "prefix"}])["why"])


if __name__ == "__main__":
    unittest.main()
