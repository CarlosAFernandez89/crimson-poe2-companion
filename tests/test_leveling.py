"""Following the campaign from the game's log."""

import itertools
import re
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


def visit(run, *areas, stay=100):
    """Goes to each area in turn and stays there. An area can come with its own number of seconds."""
    for row in areas:
        name, seconds = row if isinstance(row, tuple) else (row, stay)
        now = max(run.played, START)
        run.take(Event("area", now, name))
        run.played = now + seconds
        run.wait(run.played)


def say(run, name):
    run.take(Event("speech", run.played, name))


def place(title):
    return next(i for i, section in enumerate(know.route()) if section.title == title)


def ticked(run, title):
    """The steps of a section that are ticked, by their number."""
    return [count for count, step in enumerate(know.route()[place(title)].steps) if step.key in run.done]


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
        visit(run, "G1_1", "G1_town", "G1_2", "G1_4", ("G1_6", 7))
        self.assertEqual((titles(run), ticked(run, "The Grelwood")), ("The Grelwood", []))
        visit(run, ("G1_4", 10))
        self.assertEqual(ticked(run, "The Grelwood"), [3])  # there and back
        visit(run, ("G1_5", 7), "G1_4")
        self.assertEqual((titles(run), ticked(run, "The Grelwood")), ("The Grelwood", [3, 4]))
        visit(run, "G1_5")
        self.assertEqual(titles(run), "The Red Vale")

    def test_staying_there_does(self):
        run = Run()
        visit(run, "G1_1", "G1_town", "G1_2", "G1_4", ("G1_6", know.QUICK - 1))
        self.assertEqual(titles(run), "The Grelwood")
        self.assertTrue(run.wait(run.played + 1))
        self.assertEqual(titles(run), "Grim Tangle")
        visit(run, ("G1_4", 10))  # what was left open is still there
        self.assertEqual(titles(run), "The Grelwood")
        visit(run, "G1_5")
        self.assertEqual(titles(run), "The Red Vale")

    def test_the_cemetery_in_either_order(self):
        tomb, mausoleum = ("G1_9", "Asinia, the Praetor's Consort", 6), ("G1_8", "Draven, the Eternal Praetor", 4)
        for voices in (True, False):
            for first, second in ((tomb, mausoleum), (mausoleum, tomb)):
                run = Run(here=place("Cemetery of the Eternals"), voices=voices)
                visit(run, "G1_7")
                expected = []
                for area, boss, step in (first, second):
                    visit(run, area)
                    if voices:
                        say(run, boss)
                    self.assertEqual(ticked(run, "Cemetery of the Eternals"), expected)  # still fighting
                    visit(run, "G1_7")
                    expected = sorted([*expected, step])
                    self.assertEqual(ticked(run, "Cemetery of the Eternals"), expected)
                visit(run, ("G1_11", 7), "G1_town")
                self.assertEqual(run.section.steps[0].plain, "Talk to Finn, Una, The Hooded One")

    def test_the_side_area_you_are_in_comes_first(self):
        run = Run(here=place("Cemetery of the Eternals"))
        visit(run, "G1_7", "G1_9")
        self.assertIn("Asinia", run.left()[0].plain)
        visit(run, "G1_7")
        self.assertIn("Lachlann", run.left()[0].plain)

    def test_leaving_a_side_area_without_the_kill_does_not_count(self):
        run = Run(here=place("Cemetery of the Eternals"), voices=True)
        visit(run, "G1_7", "G1_8", "G1_7")  # never met Draven
        visit(run, "G1_9")
        say(run, "Asinia, the Praetor's Consort")
        say(run, "Draven, the Eternal Praetor")  # she calls him, but this isn't his fight
        run.take(Event("name", run.played, "Me"))  # died
        visit(run, "G1_9", "G1_7")
        self.assertEqual(ticked(run, "Cemetery of the Eternals"), [])
        run = Run(here=place("Cemetery of the Eternals"))
        visit(run, "G1_7", ("G1_8", 10), "G1_7")
        self.assertEqual(ticked(run, "Cemetery of the Eternals"), [])

    def test_a_trip_to_town_does_not_finish_a_zone(self):
        run = Run()
        visit(run, "G1_1", "G1_town", "G1_2", "G1_4", "G1_5", "G1_town")
        self.assertEqual(len(ticked(run, "The Red Vale")), 3)
        visit(run, "G1_5")
        self.assertEqual((titles(run), ticked(run, "The Red Vale")), ("The Red Vale", []))
        visit(run, "G1_town", "G1_4")
        self.assertEqual((titles(run), run.here), ("The Grelwood", 6))  # the second time the route goes there

    def test_turning_back_soon_opens_a_zone_again(self):
        run = Run(here=place("The Matlan Waterways"), been={place("The Matlan Waterways")})
        visit(run, "G3_2_2", ("G3_7", 6), "G3_2_2")
        self.assertEqual((titles(run), ticked(run, "The Matlan Waterways")), ("The Matlan Waterways", []))

    def test_act_four_islands_and_act_six_dreams_in_any_order(self):
        run = Run(here=place("Kingsmarch"))
        visit(run, "G4_town", "G4_7")
        self.assertEqual(titles(run), "Shrike Island")
        visit(run, "G4_3_1")
        self.assertEqual(titles(run), "Whakapanu Island")
        run = Run(here=place("Corrupted Expanse"))
        visit(run, "G6_1", "G6_4", "G6_1", "G6_2", "G6_1")
        self.assertEqual(run.then().title, "Doryani's Dream")
        visit(run, "G6_3", "G6_1")
        self.assertEqual(run.section.steps[0].on, {"enter": ["G6_5"]})

    def test_varrics_battles_count_whenever_they_are_done(self):
        run = Run(here=place("Freythorn"))
        visit(run, "G1_town", "Conquerors_NobleCemetery", "G1_town")
        self.assertIn(know.LOGGED, [how for key, how in run.done.items() if "Crimson Cemetery" in know.steps()[key].plain])

    def test_every_event_is_one_the_game_has(self):
        areas = know._data()["areas"]
        for step in know.steps().values():
            self.assertLessEqual(set(step.on), {"enter", "visit", "clear", "talk", "fight", "inside"}, step)
            for kind in ("enter", "visit", "clear", "inside"):
                for area in step.on.get(kind, ()):
                    self.assertTrue(area in areas or area.startswith("Conquerors_"), step)
            if re.search(r"take WP|take Waypoint", step.plain, re.I) and "Enter" in step.text:
                self.assertIn("visit", step.on, step)

    def test_progress_from_an_older_version(self):
        run = Run.read({"here": 3, "area": "G1_4", "peek": 7, "closed": [0, 1, 2], "passed": [], "seen": ["G1_1", "G1_2"],
                        "done": {"3.0": "log"}, "played": START})  # fmt: skip
        self.assertEqual((titles(run), run.peek), ("The Grelwood", False))
        visit(run, "G1_5", ("G1_town", 20))
        self.assertEqual(run.here, 5)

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
        run.take(Event("speech", START, "Wounded Man"))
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

    def test_alts_leave_out_the_molten_vault(self):
        vault = next(i for i, section in enumerate(know.route()) if section.title == "The Molten Vault")
        runs = [Run(here=vault - 1, been={vault - 1}, closed=set(range(vault - 1)), alt=alt) for alt in (False, True)]
        for run in runs:
            run.take(Event("area", 0.0, "G3_8"))
            run.take(Event("area", 300.0, "G3_11"))
            run.take(Event("area", 310.0, "G3_8"))
        main, alt = ([step.plain for step in run.left(extra=False)] for run in runs)
        self.assertIn("Find The Molten Vault → take WP → return", main)
        self.assertFalse([step for step in alt if "Vault" in step])
        self.assertEqual([run.then().title for run in runs], ["The Molten Vault", "Ziggurat Encampment"])
        main, alt = runs
        alt.take(Event("area", 600.0, "G3_town"))
        self.assertEqual([step.plain for step in alt.left(extra=False)], ["TP to Apex of Filth"])
        alt.take(Event("area", 700.0, "G3_11"))
        self.assertEqual((alt.section.title, alt.then().title), ("Apex of Filth", "Ziggurat Encampment"))
        self.assertIn(vault - 1, alt.closed)
        main.take(Event("area", 600.0, "G3_9"))
        self.assertEqual(main.section.title, "The Drowned City")  # maybe only for the waypoint
        main.wait(700.0)
        self.assertEqual(main.section.title, "The Molten Vault")

    def test_act_4_names_every_island(self):
        sections = know.route()
        first = next(i for i, section in enumerate(sections) if section.title == "Kingsmarch")
        last = next(i for i, section in enumerate(sections) if section.title == "Arastas")
        for before, section in zip(sections[first:last], sections[first + 1:last + 1]):
            if section.area in know.TOWNS:
                continue
            name = section.title.removeprefix("The ").removeprefix("Trial of the ")
            named = " ".join(step.plain for step in (*before.steps, section.steps[0]))
            self.assertIn(name, named, section.title)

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


class MovedStepTests(unittest.TestCase):
    """Progress from before a step moved in the route keeps its ticks."""

    def test_every_tick_stays_with_its_step(self):
        before = {"46.0": "43.0", "43.0": "43.1", "43.1": "43.2", "43.2": "43.3", "46.1": "46.0", "46.3": "46.2"}
        for old, new in (before | {"45.0": "45.0", "47.3": "47.3"}).items():
            row = Run(here=43, been={43}, done={old: "you"}, undo={old}, since={old: 1.0}, told={old}).saved()
            del row["moves"]
            run = Run.read(row)
            self.assertEqual((run.done, run.undo, run.since, run.told), ({new: "you"}, {new}, {new: 1.0}, {new}))
            self.assertEqual(Run.read(run.saved()), run)
        row = Run(here=75, been={74, 75}, closed=set(range(75))).saved() | {"moves": 1}
        self.assertEqual(Run.read(row).done, {"69.2": "passed", "74.8": "passed"})
        for key in ("69.2", "74.8", "80.2"):
            self.assertIn("ail to", know.steps()[key].plain)
        self.assertIn("Alva", know.steps()["43.0"].plain)
        self.assertIn("Silverfist", know.steps()["43.1"].plain)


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

    def test_a_log_that_begins_mid_campaign(self):
        self.play(area("G3_town"), line(": Me (Witch) is now level 33"))
        self.assertTrue(self.journal.run.unsure)
        self.play(area("G3_6_1"))
        run = self.journal.run
        self.assertEqual((self.journal.current, titles(run)), ("Me", "Jiquani's Machinarium"))
        self.assertTrue(all(i in run.closed for i in range(run.here)))
        crowbell = next(step for step in run.missing() if step.where == "Hunting Grounds")
        self.assertFalse(run.sure(crowbell))  # the log can't say, so it's asked about
        self.assertTrue(run.sure(know.steps()[f"{place('Aggorat')}.1"]))

    def test_closing_the_app_during_a_guess(self):
        self.new("First")
        self.play(area("G1_town"), area("G1_2"))
        self.new("Second")
        self.play(area("G1_town"), line("[SCENE] Set Source [(unknown)]"), area("G1_2"), area("G1_4"))
        self.journal.save()
        self.journal = Journal(self.path)
        self.play(line(": First (Witch) is now level 4"))
        self.assertEqual({name: titles(run) for name, run in self.journal.runs.items()},
                         {"First": "The Grelwood", "Second": "The Riverbank"})  # fmt: skip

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

    def test_a_new_file_that_grew_past_the_old_one(self):
        self.log.write_text(area("G1_1") + area("G1_town"), "utf-8")
        self.make(20).step()
        self.assertEqual(self.got[0][0], ["G1_1", "G1_town"])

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
