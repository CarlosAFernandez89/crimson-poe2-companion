"""Following the campaign from the game's log."""

import itertools
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from poe2_companion import leveling as know  # noqa: E402
from poe2_companion.game_log import LogReader, Reader  # noqa: E402
from poe2_companion.leveling import Event, Journal, Run  # noqa: E402

START = 1_798_000_000
_seconds = itertools.count()


def line(text, kind="INFO"):
    moment = time.strftime("%Y/%m/%d %H:%M:%S", time.localtime(START + next(_seconds)))
    return f"{moment} 123456 3ef23348 [{kind} Client 4242] {text}\n"


def area(name, level=1):
    return line(f'Generating level {level} area "{name}" with seed 99', "DEBUG")


def visit(run, *areas):
    for name in areas:
        run.take(Event("area", START, name))


def titles(run):
    return run.section.title


class GuideTests(unittest.TestCase):
    def test_the_guide_is_complete(self):
        permanent = [step for step in know.steps().values() if step.permanent]
        self.assertEqual(len(permanent), 28)
        self.assertEqual(sum(step.permanent == "points" for step in permanent), 12)
        for step in permanent:
            self.assertTrue(step.short and step.how and step.where and know.place_of(step), step)
            self.assertFalse(step.optional, step)  # an alt needs them too
        self.assertEqual([section.act for section in know.route()], sorted(section.act for section in know.route()))
        for section in know.route():
            self.assertTrue(know.area_name(section.area), section.title)


class RunTests(unittest.TestCase):
    def test_follows_the_route_and_ticks_what_was_left_behind(self):
        run = Run()
        visit(run, "G1_1", "G1_town", "G1_2")
        self.assertEqual(titles(run), "Clearfell")
        self.assertTrue(all(step.key in run.done for step in know.route()[0].steps if not step.optional))
        visit(run, "G1_town")  # a detour
        self.assertEqual(titles(run), "Clearfell")

    def test_a_quick_look_for_the_waypoint_does_not_skip_ahead(self):
        run = Run()
        visit(run, "G1_1", "G1_town", "G1_2", "G1_4", "G1_6")
        self.assertEqual(titles(run), "The Grelwood")
        visit(run, "G1_4", "G1_5")
        self.assertEqual(titles(run), "The Red Vale")

    def test_staying_there_does(self):
        run = Run()
        visit(run, "G1_1", "G1_town", "G1_2", "G1_4", "G1_6")
        run.take(Event("speech", START, "Tile hash"))  # not a person
        self.assertEqual(titles(run), "The Grelwood")
        run.take(Event("level", START, "Me", 6))
        self.assertEqual((titles(run), run.level), ("Grim Tangle", 6))
        visit(run, "G1_5")  # and back for what was left out
        self.assertEqual(titles(run), "The Red Vale")

    def test_areas_inside_another_one(self):
        run = Run()
        visit(run, "G1_1", "G1_town", "G1_2", "G1_3")
        self.assertEqual(titles(run), "Clearfell")

    def test_points_go_to_the_right_step(self):
        run = Run()
        visit(run, "G1_1", "G1_11")
        run.take(Event("points", START))
        self.assertEqual([know.steps()[key].where for key, how in run.done.items()
                          if how == know.LOGGED and know.steps()[key].permanent], ["Hunting Grounds"])  # fmt: skip

    def test_speech_ticks_talking_and_what_came_before(self):
        run = Run()
        visit(run, "G1_1")
        run.take(Event("speech", START, "The Bloated Miller"))
        done = [step.plain for step in run.section.steps if step.key in run.done]
        self.assertEqual(len(done), 2)  # the fight has only begun

    def test_warns_once_a_minute_after_leaving(self):
        run = Run()
        visit(run, "G1_1", "G1_town", "G1_2")
        self.assertEqual(run.due(), [])
        visit(run, "G1_4")
        self.assertEqual(run.warnings(START), [])
        self.assertEqual(run.warnings(START + 59), [])
        self.assertEqual([step.short for step in run.warnings(START + 60)], ["+10% cold resistance"])
        self.assertEqual(run.warnings(START + 999), [])

    def test_a_reward_paid_in_town_is_late_after_that_town(self):
        run = Run(here=next(i for i, section in enumerate(know.route()) if section.title == "Ogham Farmlands"))
        run.area = "G1_13_1"

        def late():
            return [step.where for step in run.due() if step.permanent == "points"]

        visit(run, "G1_13_2")
        self.assertIn("Ogham Farmlands", [step.where for step in run.missing()])
        self.assertEqual(late(), [])
        visit(run, "G1_town")
        self.assertEqual(late(), [])
        visit(run, "G1_14")
        self.assertEqual(late(), ["Ogham Farmlands"])

    def test_missing_rewards_start_with_the_one_right_here(self):
        run = Run()
        visit(run, "G1_1", "G2_1")
        self.assertGreater(len(run.missing()), 4)
        self.assertEqual(titles(run), "Vastiri Outskirts")
        visit(run, "G1_12")
        self.assertEqual(run.to_fetch()[0].where, "Freythorn")

    def test_alts_can_leave_out_optional_steps(self):
        run = Run()
        visit(run, "G1_1", "G1_town", "G1_2")
        every = run.left()
        run.alt = True
        self.assertEqual(run.left(), every)
        needed = run.left(extra=False)
        self.assertLess(len(needed), len(every))
        self.assertFalse(any(step.optional for step in needed))
        self.assertEqual(run.skipped(run.here), [])

    def test_maps_end_it(self):
        run = Run()
        visit(run, "G1_1", know.END, "MapSteamingSprings")
        self.assertTrue(run.over)


class JournalTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "leveling.json"
        self.journal = Journal(self.path)
        self.reader = Reader()

    def play(self, *lines):
        for text in lines:
            event = self.reader.read(text)
            if event:
                self.journal.take(event)

    def new(self, name):
        self.play(line("[SCENE] Set Source [(unknown)]"), area("G1_1"), line(f": {name} (Witch) is now level 2"))

    def test_a_new_character_gets_its_own_run(self):
        self.new("First")
        self.play(area("G1_town"), area("G1_2"), area("G1_4"))
        self.new("Second")
        self.assertEqual(self.journal.current, "Second")
        self.assertEqual({name: titles(run) for name, run in self.journal.runs.items()},
                         {"First": "The Grelwood", "Second": "The Riverbank"})  # fmt: skip

    def test_a_wrong_guess_is_taken_back(self):
        self.new("First")
        self.play(area("G1_town"), area("G1_2"))
        self.new("Second")
        self.play(area("G1_town"), area("G1_2"), line("[SCENE] Set Source [(unknown)]"))
        self.play(area("G1_2"), area("G1_4"))  # looks like Second, played last
        self.assertEqual(self.journal.current, "Second")
        self.play(line(": First (Witch) is now level 4"))
        self.assertEqual({name: titles(run) for name, run in self.journal.runs.items()},
                         {"First": "The Grelwood", "Second": "Clearfell"})  # fmt: skip
        self.assertEqual(self.journal.runs["First"].level, 4)

    def test_other_players_are_left_out(self):
        self.new("Me")
        self.play(line(": Friend has joined the area."), line(": Friend (Monk) is now level 40"))
        self.assertEqual((self.journal.current, list(self.journal.runs), self.journal.run.level), ("Me", ["Me"], 2))

    def test_chat_cannot_pretend_to_be_the_game(self):
        for text in ("#Troll: You have received 2 Passive Skill Points.", "@From Troll: : Me (Witch) is now level 90",
                     '%Troll: Generating level 1 area "G4_1" with seed 1'):  # fmt: skip
            self.assertIsNone(self.reader.read(line(text)))

    def test_kept_between_starts(self):
        self.new("Me")
        self.play(area("G1_town"), area("G1_2"), area("G1_4"))
        self.journal.run.alt = True
        self.journal.log, self.journal.offset = "somewhere", 77
        self.journal.save()
        again = Journal(self.path)
        self.assertEqual((again.runs, again.current, again.offset), (self.journal.runs, "Me", 77))
        self.path.write_text('{"characters": 3}', "utf-8")
        self.assertEqual(Journal(self.path).runs, {})

    def test_start_over_keeps_the_character(self):
        self.new("Me")
        self.play(area("G1_town"), area("G1_2"))
        self.journal.run.alt = True
        self.journal.start_over()
        self.assertEqual((titles(self.journal.run), self.journal.run.alt, self.journal.run.level), ("The Riverbank", True, 2))


class LogReaderTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.log = Path(folder.name) / "Client.txt"
        self.got = []

    def make(self, offset=0, find=None):
        def news(events, _path, offset, live):
            self.got.append(([event.text for event in events], offset, live))

        return LogReader(str(self.log) if find is None else "", offset, news, find or (lambda: self.log))

    def test_reads_only_what_is_new(self):
        self.log.write_text(area("G1_1") + "junk\n", "utf-8")
        reader = self.make()
        reader.step()
        size = self.log.stat().st_size
        self.assertEqual(self.got, [(["G1_1"], size, False), ([], size, True)])
        half = area("G1_town")
        with open(self.log, "a", encoding="utf-8", newline="") as file:
            file.write(half[:30])
        reader.step()
        self.assertEqual(len(self.got), 2)  # half a line
        with open(self.log, "a", encoding="utf-8", newline="") as file:
            file.write(half[30:])
        reader.step()
        self.assertEqual(self.got[-1], (["G1_town"], self.log.stat().st_size, True))
        self.got.clear()
        self.make(self.log.stat().st_size).step()
        self.assertEqual([events for events, *_ in self.got], [[]])

    def test_a_new_file_is_read_from_the_start(self):
        self.log.write_text(area("G1_1"), "utf-8")
        self.make(50_000).step()
        self.assertEqual(self.got[0][0], ["G1_1"])

    def test_waits_for_the_game_to_be_found(self):
        found = []
        reader = self.make(find=lambda: found[0] if found else None)
        reader.step()
        self.assertIn("wasn't found", reader.problem)
        self.log.write_text(area("G1_1"), "utf-8")
        found.append(self.log)
        reader.step()
        self.assertEqual((reader.problem, self.got[0][0]), ("", ["G1_1"]))


if __name__ == "__main__":
    unittest.main()
