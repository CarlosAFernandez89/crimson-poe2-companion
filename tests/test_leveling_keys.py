"""Moving through the leveling guide's steps with the key."""

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from poe2_companion import leveling as know  # noqa: E402
from poe2_companion.leveling import Event, Journal, Run  # noqa: E402
from poe2_companion.leveling_view import LevelingGuide, LevelingOverlay  # noqa: E402
from poe2_companion.settings import Settings  # noqa: E402

app = QApplication.instance() or QApplication([])


class KeyTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.settings = Settings(level_on=False)
        self.guide = LevelingGuide(self.settings, Journal(Path(folder.name) / "leveling.json"))
        self.settings.level_on = self.guide.ready = True

    def go(self, *areas):
        now = time.time() - 200 * len(areas)
        for count, area in enumerate(areas):
            self.guide.run.take(Event("area", now + 200 * count, area))

    def words(self):
        self.guide.keep()
        overlay = LevelingOverlay(self.settings, self.guide)
        overlay.draw()
        return " ".join(part.text() for part in overlay.findChildren(QLabel))

    def test_the_key_walks_through_every_zone(self):
        """Every step can be passed with the key, whatever else the overlay asks."""
        for place, section in enumerate(know.route()):
            self.guide.journal.runs[""] = run = Run(here=place, been={place}, closed=set(range(place)))
            for step in self.guide.left():
                self.assertNotIn(step.key, run.done)
                self.guide.next_step()
                self.assertIn(step.key, run.done, step)
            self.assertEqual(self.guide.left(), [], section.title)
            count = len(run.done)
            for _ in range(count):
                self.guide.undo_step()
            self.assertEqual(run.done, {}, section.title)

    def test_says_when_a_step_needs_the_key(self):
        self.go("G1_1", "G1_town", "G2_1")
        self.assertEqual(self.guide.left()[0].plain, "Talk to The Hooded One")
        self.assertIn("Press Ctrl+N when it's done", self.words())
        for _ in range(4):
            self.guide.next_step()
        self.assertEqual(self.guide.left()[0].plain, "Enter The Ardura Caravan")
        self.assertIn("Ticks itself, or press Ctrl+N", self.words())
        self.assertIn("Ctrl+M goes back a step", self.words())
        self.guide.undo_step()
        self.assertEqual(self.guide.left()[0].plain, "Talk to Zarka")

    def test_going_back_leaves_other_zones_alone(self):
        self.go("G1_1", "G1_town", "G2_1")
        self.guide.run.tick("0.0")
        before = dict(self.guide.run.done)
        self.guide.undo_step()
        self.assertEqual(self.guide.run.done, before)
        self.assertNotIn("Ctrl+M", self.words())

    def test_going_back_takes_back_an_answer_from_another_zone(self):
        self.go("G1_1", "G1_town", "G2_1")
        reward = next(step for step in know.steps().values() if step.permanent and step.permanent != "points")
        self.guide.alarm = [reward]
        self.guide.next_step()
        self.assertIn(reward.key, self.guide.run.done)
        self.guide.undo_step()
        self.assertNotIn(reward.key, self.guide.run.done)


if __name__ == "__main__":
    unittest.main()
