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
        self.assertIn("Press Ctrl+N when it's done, Ctrl+B to skip it", self.words())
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

    def test_skips_a_trial_that_comes_next(self):
        place = next(i for i, section in enumerate(know.route()) if section.title == "Trial of the Sekhemas")
        trial = {step.key for step in know.route()[place].steps}
        run = self.guide.journal.runs[""] = Run(
            here=place - 1, area="G2_town", been={place - 1}, closed=set(range(place - 1)), played=time.time()
        )
        run.came = time.time()
        for _ in self.guide.left():
            self.guide.next_step()
        before = dict(run.done)
        self.assertIn("Ctrl+B skips the next trial", self.words())
        self.guide.skip_step()
        self.assertEqual(trial, {key for key, how in run.done.items() if how == know.SKIPPED})
        self.assertEqual(run.then().title, "The Dreadnought")
        self.assertNotIn("Ctrl+B", self.words())
        self.guide.skip_step()
        self.assertEqual(run.then().title, "The Dreadnought")
        self.guide.undo_step()
        self.assertEqual(run.done, before)
        self.assertEqual(run.then().title, "Trial of the Sekhemas")

    def test_skipping_the_way_to_a_trial_skips_the_trial(self):
        self.go("G1_1", "G1_town", "G3_5")
        run = self.guide.run
        while self.guide.to_skip().on != {"visit": ["G3_10_Airlock"]}:
            self.guide.skip_step()
        before = dict(run.done), set(run.closed)
        self.assertIn("Ctrl+B to skip the whole trial", self.words())
        self.guide.skip_step()
        self.assertEqual(len(run.given_up), 1)
        self.guide.undo_step()
        self.assertEqual((run.done, run.closed), before)
        self.guide.skip_step()
        run.take(Event("area", time.time() + 100, "G3_10_Airlock"))  # with a carry
        run.take(Event("area", time.time() + 900, "G3_5"))
        self.assertEqual(run.section.area, "G3_5")
        reward = next(step for step in know.steps().values() if step.area == "G3_10_Airlock" and step.permanent)
        self.assertNotIn(reward, run.missing())
        run.tick(reward.key)
        self.assertTrue(run.got(reward))

    def test_skips_a_reward_it_warns_about(self):
        self.go("G1_1", "G1_town", "G2_1")
        reward = self.guide.run.missing()[0]
        self.guide.alarm = [reward]
        self.guide.skip_step()
        self.assertEqual(self.guide.alarm, [])
        self.assertNotIn(reward, self.guide.run.missing())
        self.assertFalse(self.guide.run.got(reward))

    def test_the_log_still_finishes_skipped_steps(self):
        run = self.guide.run
        points = [step for step in know.steps().values() if step.permanent == "points"][:2]
        run.been = {int(step.key.partition(".")[0]) for step in points}
        run.skip(points[0].key)
        run.take(Event("points", 10.0))
        run.take(Event("points", 20.0))
        self.assertEqual([run.done[step.key] for step in points], [know.LOGGED] * 2)
        self.assertEqual(list(run.done), [points[1].key, points[0].key])


if __name__ == "__main__":
    unittest.main()
