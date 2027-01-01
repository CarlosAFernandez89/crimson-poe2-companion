"""Keeping our modifier weights in step with poe2db, on made-up pages in its format."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PROJECT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(PROJECT), str(PROJECT / "tools")]

import update_weights as weights  # noqa: E402


def as_page(mods: dict) -> str:
    """A page the way poe2db writes it."""
    table = []
    for key, entries in mods.items():
        side, family, level = key.split("|")
        for weight, text, *tags in entries:
            shown = text.replace("-", '<span class="ndash">\u2014</span>').replace("\n", "<br/>")
            table.append({"DropChance": str(weight or 1), "Level": level, "ModFamilyList": family.split("+"), "ModGenerationTypeID": "1" if side == "p" else "2",
                          "Name": "x", "str": f'<span class="mod-value">{shown}</span>', "fossil_no": tags[0] if tags else []})
    return "<html><script>new ModsView(" + json.dumps({"config": {"normal": {}}, "normal": table}) + ");</script></html>"


class Weights(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.live = json.loads(weights.SEEN.read_text("utf-8"))
        for name in ("DATA", "SEEN"):
            copy = self.folder / getattr(weights, name).name
            copy.write_bytes(getattr(weights, name).read_bytes())
            patch = mock.patch.object(weights, name, copy)
            patch.start()
            self.addCleanup(patch.stop)

    def run_it(self, *options: str) -> str:
        for page, mods in self.live.items():
            (self.folder / f"{page}.html").write_text(as_page(mods), "utf-8")
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["update", "--folder", str(self.folder), *options]), contextlib.redirect_stdout(out):
            self.code = weights.main()
        return out.getvalue()

    def tier(self, page: str, key: str, text: str) -> list | None:
        return weights.find(json.loads(weights.DATA.read_text("utf-8"))["items"][page], key, text)[1]

    def test_nothing_changed(self):
        before = weights.DATA.read_bytes()
        self.assertIn("up to date", self.run_it())
        self.assertEqual(weights.DATA.read_bytes(), before)

    def test_changes_are_taken_over(self):
        text = "+(31-33) to Strength"
        self.live["Rings"]["s|Strength|74"][0][0] = 250
        self.live["Rings"]["s|AllAttributes|33"][0][1] = "+(12-14) to all Attributes"
        del self.live["Rings"]["s|Dexterity|1"]
        self.live["Rings"]["s|NewThing|10"] = [[300, "+(1-2) to Newness", ["attribute"]]]
        self.assertIn("weight 1000 to 250", self.run_it("--check"))
        self.assertEqual(self.tier("Rings", "s|Strength|74", text)[2], 1000)
        said = self.run_it()
        self.assertIn("6 changes", said)  # two of them on the Grasping Mail too
        self.assertEqual(self.tier("Rings", "s|Strength|74", text)[2:], [250, "poe2db"])
        self.assertEqual(self.tier("Rings", "s|AllAttributes|33", "")[1], "+(12-14) to all Attributes")
        self.assertIsNone(self.tier("Rings", "s|Dexterity|1", ""))
        self.assertEqual(self.tier("Rings", "s|NewThing|10", ""), [10, "+(1-2) to Newness", 300, "poe2db"])
        self.assertIn("up to date", self.run_it())

    def test_a_type_without_a_page_follows_the_ones_it_copies(self):
        """A Grasping Mail rolls what other body armour does, and a ring's modifiers that body armour doesn't have."""
        both, ring = "s|Strength|74", "s|IncreasedCastSpeed|1"
        was = self.tier("Grasping_Mail", both, "+(31-33) to Strength")
        cast = self.live["Rings"][ring][0][1]
        self.live["Rings"][both][0][0] = self.live["Rings"][ring][0][0] = 321
        self.run_it()
        self.assertEqual(self.tier("Grasping_Mail", both, "+(31-33) to Strength"), was)
        self.assertEqual(self.tier("Grasping_Mail", ring, cast)[2:], [321, "poe2db"])

    def test_borrowed_weights_follow(self):
        """Shields have no weights on poe2db, so theirs come from bucklers."""
        key = "s|ColdResistance|82"
        self.assertEqual(self.tier("Targes", key, "")[3], "borrowed")
        self.live["Bucklers"][key][0][0] = 123
        self.assertIn("from similar items", self.run_it())
        self.assertEqual(self.tier("Targes", key, "")[2:], [123, "borrowed"])

    def test_a_first_measurement_replaces_a_borrowed_one(self):
        key = "s|ColdResistance|82"
        self.live["Targes"][key][0][0] = 77
        self.run_it()
        self.assertEqual(self.tier("Targes", key, "")[2:], [77, "poe2db"])

    def test_a_broken_page_changes_nothing(self):
        before = weights.DATA.read_bytes()
        self.live["Rings"]["s|Strength|74"][0][0] = 250
        self.live["Bows"] = {}
        self.assertIn("Nothing was changed", self.run_it())
        self.assertEqual(self.code, 1)
        self.assertEqual(weights.DATA.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
