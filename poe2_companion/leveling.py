"""Where a character is in the campaign, worked out from the game's own log.

The log says which area you enter, when you level up, when you get passive points
and, with dialogue on, who speaks. Each step in the guide names the events that
finish it, so steps and zones can be done in any order. The log never says that a
boss died or that you got a resistance. Those steps are ticked when you leave after
the fight, when you move on, or asked about.

What a step waits for, in leveling.json:
  enter   going into one of these areas
  visit   going there and coming back, such as for a waypoint
  clear   leaving this side area after its boss spoke, or after a while without dialogue
  talk    all of these have spoken
  fight   they spoke, and then you left alive. Inside says in which side area
A skipped step is out of the way like a finished one, but the log can still finish it.
Skipping any part of an optional section, which the trials are, skips all of it.
A section's "after" lists areas that come first, for a zone the route visits twice.
"""

from __future__ import annotations

import copy
import json
import logging
import re
from dataclasses import dataclass, field, fields
from functools import lru_cache
from pathlib import Path

from .itemparser import DATA_DIR

log = logging.getLogger(__name__)
ACTS = ("", "I", "II", "III", "IV", "V", "VI")
GRACE = 60  # seconds, because the reward book is often read just after leaving
QUICK = 25  # seconds. A shorter stay was only for the waypoint
FIGHT = 45  # seconds. Less than this in a side area isn't enough for its boss
DEAD_END = 60  # seconds. Less than this in a zone that leads nowhere isn't enough to finish it
TURN_BACK = 60  # seconds in the next zone after which the last one counts as finished

# Areas inside another one, which has the steps.
INSIDE = {"G1_3": "G1_2", "G1_9": "G1_7", "G1_8": "G1_7", "G2_3a": "G2_3", "G3_10": "G3_10_Airlock"}
START, END = "G1_1", "G_Endgame_Town"
TOWNS = {"G1_town", "G2_town", "G3_town", "G4_town", "G5_town", "G6_town", END}
# Rewards that are handed over in town instead of where the step is.
PAID_IN = {"G1_13_1": "G1_town", "G2_8": "G2_town", "G4_2_2": "G4_town", "G5_6": "G5_town"}

LOGGED, SPOKEN, PASSED, TICKED = "log", "speech", "passed", "you"  # how a step got ticked
SKIPPED = "skipped"  # not done, and not going to be

# Steps are saved by their place in the route, so moving or adding one in leveling.json needs a line
# here. Each is one change: where a step was, or nothing if it's new, and where it is now.
MOVES = (("46.0", "43.0"), ("", "69.2"), ("", "74.8"), ("", "80.2"))


@dataclass(frozen=True)
class Event:
    kind: str  # select, area, level, points, speech, name, joined or left
    at: float
    text: str = ""  # an area's id, or somebody's name
    number: int = 0


@dataclass(frozen=True)
class Step:
    key: str
    text: str  # with [b] around names
    reward: str = ""
    optional: bool = False
    main: bool = False  # only a league's first character does it
    league: bool = False
    permanent: str = ""  # points if the game logs it, other if it doesn't
    short: str = ""
    how: str = ""
    where: str = ""
    area: str = ""
    on: dict[str, list[str]] = field(default_factory=dict, hash=False)  # the events that finish it

    @property
    def plain(self) -> str:
        return self.text.replace("[b]", "").replace("[/b]", "")


@dataclass(frozen=True)
class Section:
    act: int
    title: str
    area: str
    levels: str
    cue: str
    steps: tuple[Step, ...]
    after: tuple[str, ...] = ()
    optional: bool = False  # the campaign goes on without it


@lru_cache(maxsize=1)
def _data() -> dict:
    return json.loads((DATA_DIR / "leveling.json").read_text("utf-8"))


@lru_cache(maxsize=1)
def route() -> tuple[Section, ...]:
    return tuple(
        Section(**(row | {
            "after": tuple(row.get("after", ())),
            "steps": tuple(Step(key=f"{place}.{count}", **step) for count, step in enumerate(row["steps"])),
        }))
        for place, row in enumerate(_data()["route"])
    )


@lru_cache(maxsize=1)
def steps() -> dict[str, Step]:
    return {step.key: step for section in route() for step in section.steps}


def area_name(area: str) -> str:
    return _data()["areas"].get(area, "")


def in_campaign(area: str) -> bool:
    return bool(re.match(r"G\d+_", area)) or area == END


def place_of(step: Step) -> str:
    act = next(section.act for section in route() if section.area == step.area)
    return f"{step.where}, Act {ACTS[act]}"


@lru_cache(maxsize=1)
def _names() -> frozenset[str]:
    """Everyone a step waits for. Other lines in the log look like speech too."""
    return frozenset(
        name.casefold() for step in steps().values() for name in step.on.get("talk", []) + step.on.get("fight", [])
    )


def _moved(key: str, moves: tuple[tuple[str, str], ...]) -> str:
    """What a step saved before these moves is called now."""
    for source, target in moves:
        if key == source:
            key = target
            continue
        place, count = map(int, key.split("."))
        (out, out_count), (into, into_count) = (map(int, (end or "-1.0").split(".")) for end in (source, target))
        count -= place == out and count > out_count
        count += place == into and count >= into_count
        key = f"{place}.{count}"
    return key


def _place(key: str) -> int:
    return int(key.partition(".")[0])


@dataclass
class Run:
    """One character's way through the campaign."""

    level: int = 1
    here: int = 0  # the section with the steps to do
    area: str = ""  # where the character really is
    peek: bool = False  # somewhere a step sends you and back, so maybe only for the waypoint
    done: dict[str, str] = field(default_factory=dict)  # step -> how it got ticked
    closed: set[int] = field(default_factory=set)  # finished sections
    been: set[int] = field(default_factory=set)  # sections that were started, finished or not
    spent: dict[str, float] = field(default_factory=dict)  # seconds in each area
    came: float = 0.0  # when this area was entered
    heard: set[str] = field(default_factory=set)  # who spoke here since then
    voices: bool = False  # the game logs dialogue, which is a setting
    unsure: bool = False  # the log began after this character did, and its first zone isn't known yet
    joined: int = 0  # the log says nothing about the sections before this one
    last: int = -1  # the section before this one, in case of turning back
    left_at: float = 0.0
    undo: set[str] = field(default_factory=set)  # steps that leaving it ticked
    paid: set[int] = field(default_factory=set)  # left the town that hands over the reward
    since: dict[str, float] = field(default_factory=dict)  # when a reward became late
    given_up: set[int] = field(default_factory=set)  # optional sections that were skipped
    told: set[str] = field(default_factory=set)  # already warned about
    alt: bool = False
    hunting: bool = False  # show the missing rewards on the game
    over: bool = False  # reached maps
    played: float = 0.0

    @property
    def section(self) -> Section:
        return route()[self.here]

    @property
    def finished(self) -> bool:
        return self.section.area == END

    # -------------------------------------------------------- the log

    def take(self, event: Event) -> None:
        self.played = event.at
        self.wait(event.at)
        if event.kind == "area":
            self._enter(event.text, event.at)
        elif event.kind == "level":
            self.level = event.number
        elif event.kind == "points":
            self._got_points()
        elif event.kind == "speech" and event.text.casefold() in _names():
            self._heard(event.text.casefold())
        elif event.kind == "name":
            self.heard.clear()  # died, so the boss is still there

    def wait(self, now: float) -> bool:
        """Someone who stays wasn't only there for the waypoint."""
        if not self.peek or self.area in TOWNS or now - self.came < QUICK:
            return False
        self.peek = False
        self._came_back(self.area)
        target = self._section_in(INSIDE.get(self.area, self.area))
        if target is not None:
            self._go(target, now)
        return True

    def tick(self, key: str, how: str = TICKED) -> None:
        if self.done.get(key) == SKIPPED and how != PASSED:
            del self.done[key]
        self.done.setdefault(key, how)

    def untick(self, key: str) -> None:
        """Also takes back a skip, with everything that was skipped along with it."""
        place = self.trial_of(key)
        if self.done.pop(key, None) == SKIPPED and place in self.given_up:
            self.given_up.discard(place)
            self.closed.discard(place)
            for step in route()[place].steps:
                if self.done.get(step.key) == SKIPPED:
                    del self.done[step.key]

    def skip(self, key: str) -> None:
        place = self.trial_of(key)
        if place is not None and place not in self.closed:
            self.given_up.add(place)
            self.closed.add(place)
            for step in route()[place].steps:
                self.tick(step.key, SKIPPED)
        self.tick(key, SKIPPED)

    def trial_of(self, key: str) -> int | None:
        """The optional section that a step is in, or that it's the way to."""
        for place, section in enumerate(route()):
            if section.optional and (place == _place(key) or section.area in steps()[key].on.get("visit", ())):
                return place
        return None

    def got(self, step: Step) -> bool:
        return self.done.get(step.key, SKIPPED) != SKIPPED

    def _enter(self, area: str, now: float) -> None:
        was, self.area = self.area, area
        self.over |= self.finished and not in_campaign(area)
        stayed, self.came = max(0.0, now - self.came), now
        if not was and not self.been and not self.here:
            self.unsure = area != START
        if self.unsure and area.startswith("Map"):
            self.over = True
        if was:
            self.spent[was] = self.spent.get(was, 0.0) + stayed
        if area == was:
            self.heard.clear()  # back at the checkpoint
            return
        self._leave(was, stayed)
        self.heard.clear()
        raw, area, before = area, INSIDE.get(area, area), INSIDE.get(was, was)
        if before in TOWNS and area not in TOWNS:
            self.paid |= {i for i in self.closed if PAID_IN.get(route()[i].area) == before}
        self.peek = False
        if area == before or not in_campaign(raw):
            return
        if area != self.section.area and any(raw in step.on.get("visit", ()) for step in self._open(self.here)
                                                if step.key not in self.done):  # fmt: skip
            self.peek = True
            return
        target = self._section_in(area)
        if target is None:
            self._arrived(raw)
            target = self._turned_back(area, now)
        if target is not None:
            self._go(target, now)

    def _open(self, place: int) -> list[Step]:
        """Steps the log can still finish."""
        return [step for step in route()[place].steps if not self.got(step)]

    def _started(self) -> list[int]:
        return sorted((self.been | {self.here}) - self.closed)

    def _leave(self, area: str, stayed: float) -> None:
        """What leaving an area finishes."""
        self._came_back(area)
        for step in steps().values():
            if area in step.on.get("clear", ()) and self.done.get(step.key) in (None, PASSED, SKIPPED):
                if self._fought(step) if "fight" in step.on and self.voices else stayed >= FIGHT:
                    self.done[step.key] = LOGGED
        for step in self._open(self.here):
            if "clear" not in step.on and self._fought(step) and area == self._fight_area(step):
                self.tick(step.key, SPOKEN)

    def _came_back(self, area: str) -> None:
        for place in self._started():
            for step in self._open(place):
                if area in step.on.get("visit", ()):
                    self.tick(step.key, LOGGED)

    def _arrived(self, area: str) -> None:
        for place in self._started():
            going = self._open(place)
            if any(area in step.on.get("visit", ()) for step in going if step.key not in self.done):
                continue  # first only for the waypoint
            for step in going:
                if area in step.on.get("enter", ()):
                    self.tick(step.key, LOGGED)

    def _fought(self, step: Step) -> bool:
        return any(name.casefold() in self.heard for name in step.on.get("fight", ()))

    def _fight_area(self, step: Step) -> str:
        return step.on.get("inside", step.on.get("clear", [route()[_place(step.key)].area]))[0]

    def _section_in(self, area: str) -> int | None:
        """The section to do in an area. The route visits some areas more than once."""
        found = None
        for place, section in enumerate(route()):
            if section.area == area and place not in self.closed and self._is_due(place):
                found = place
        return found

    def _is_due(self, place: int) -> bool:
        """Whether the character can have got this far."""
        section, sections = route()[place], route()
        if section.act < self.section.act:
            return False
        if section.area not in TOWNS:
            return place <= self.joined or all(self.spent.get(area, 0) >= QUICK for area in section.after)
        zones = (i for i in range(place - 1, -1, -1) if sections[i].area not in TOWNS and not self._pointless(i))
        before = next(zones, 0)
        if place in self.been or sections[before].act < section.act or section.area == END:
            return True
        if section.act > self.section.act:  # straight to a later act's town
            return all(other.area != section.area for other in sections[:place])
        return before in self.closed or self.spent.get(sections[before].area, 0) >= QUICK

    def _turned_back(self, area: str, now: float) -> int | None:
        """The zone just left wasn't finished after all, such as after a trip to town."""
        last = self.last
        if last not in self.closed or route()[last].area != area:
            return None
        if self.section.area not in TOWNS and now - self.left_at >= TURN_BACK:
            return None
        self.closed.discard(last)
        self.paid.discard(last)
        for step in route()[last].steps:
            self.since.pop(step.key, None)
            if step.key in self.undo and self.done.get(step.key) != TICKED:
                self.untick(step.key)
        return last

    def _go(self, target: int, now: float) -> None:
        """Moves to a section. The others are finished if nothing in them leads somewhere new."""
        was, sections = self.here, route()
        if self.unsure and sections[target].area not in TOWNS:
            self.unsure, self.joined = False, target
            for place in range(target):
                self._close(place)
        if target == was:
            self.been.add(was)
            return
        before = set(self.done)
        self.been |= {was, target}
        self.here = target
        self._arrived(self.area)
        section = sections[target]
        for place in range(target):
            if sections[place].act < section.act:
                self._close(place)
        for place in self._started():
            if place != target and self._is_finished(place, target):
                self._close(place)
        if section.area not in TOWNS:
            # A town's errands can wait for one more zone.
            zones = [i for i in range(target) if sections[i].area not in TOWNS]
            for place in range(zones[-1] if zones else 0):
                if sections[place].area in TOWNS and self._is_due(place):
                    self._close(place)
        self.last, self.left_at = was, now
        self.undo = {step.key for step in sections[was].steps if step.key in self.done and step.key not in before}

    def _is_finished(self, place: int, target: int) -> bool:
        section = route()[place]
        if section.area == route()[target].area:
            return place < target
        if section.area in TOWNS:
            if target < place:
                return False
            return True
        ways = [step for step in section.steps if set(step.on.get("enter", ())) - TOWNS]
        if self.spent.get(section.area, 0) < (QUICK if ways else DEAD_END):
            return False
        return all(step.key in self.done for step in ways)

    def _close(self, place: int) -> None:
        """Rewards the log can't confirm stay open, so they can be asked about."""
        if place in self.closed:
            return
        self.closed.add(place)
        for step in route()[place].steps:
            if not step.permanent and not step.optional:
                self.tick(step.key, PASSED)

    def _got_points(self) -> None:
        sections, here = route(), INSIDE.get(self.area, self.area)
        still = [
            (i, step.key) for i, section in enumerate(sections) for step in section.steps
            if step.permanent == "points" and not self.got(step)
        ]  # fmt: skip
        if not still:
            return
        still.sort(key=lambda row: row[1] in self.done)  # skipped ones last
        been = self.been | self.closed | {self.here}
        likely = [row for row in still if sections[row[0]].area == here]
        likely += [row for row in still if PAID_IN.get(sections[row[0]].area) == here and row[0] in been]
        likely += [row for row in still if row[0] == self.here]
        likely += sorted((row for row in reversed(still) if row[0] in been), key=lambda row: row[1] in self.done)
        self.tick((likely or still)[0][1], LOGGED)

    def _heard(self, name: str) -> None:
        self.voices = True
        self.heard.add(name)
        if self.section.area != INSIDE.get(self.area, self.area):
            return
        for count, step in enumerate(self.section.steps):
            if step.permanent or name not in map(str.casefold, step.on.get("talk", []) + step.on.get("fight", [])):
                continue
            if "fight" in step.on:
                if self._fight_area(step) != self.area:
                    continue
                if self.done.get(step.key) in (LOGGED, SPOKEN):
                    self.untick(step.key)  # left without winning
            elif self.got(step) or not all(other.casefold() in self.heard for other in step.on["talk"]):
                continue
            else:
                self.tick(step.key, SPOKEN)
            if self.area == self.section.area:
                self._got_past(count)

    def _got_past(self, count: int) -> None:
        """Ticks earlier steps that no event of their own will ever finish."""
        for step in self.section.steps[:count]:
            if step.permanent or step.optional or step.league or step.key in self.done:
                continue
            if not step.on or self._fought(step):
                self.tick(step.key, SPOKEN)

    # -------------------------------------------------------- rewards

    def missing(self) -> list[Step]:
        """Permanent rewards of finished sections that nobody has confirmed."""
        places = sorted(self.closed | ({self.here} if self.finished else set()))
        return [step for i in places for step in route()[i].steps if step.permanent and step.key not in self.done]

    def sure(self, step: Step) -> bool:
        """Whether the log would have said so if the character had this reward."""
        return step.permanent == "points" and _place(step.key) >= self.joined

    def due(self) -> list[Step]:
        """The ones to bring up. One that's handed over in town isn't late until you've left that town."""
        found = []
        for step in self.missing():
            place = _place(step.key)
            if place not in self.closed:
                continue
            section = route()[place]
            waits = self.sure(step) and section.area in PAID_IN and place not in self.paid
            if not waits or self.section.act > section.act:
                found.append(step)
        return found

    def warnings(self, now: float) -> list[Step]:
        """What to warn about now. Each reward comes up once."""
        found = []
        for step in self.due():
            if step.key not in self.told and now - self.since.setdefault(step.key, now) >= GRACE:
                self.told.add(step.key)
                found.append(step)
        return found

    def to_fetch(self) -> list[Step]:
        """What's missing, starting with what is right here."""
        here = INSIDE.get(self.area, self.area)
        return sorted(self.missing(), key=lambda step: step.area != here)

    # -------------------------------------------------------- showing

    def spare(self, step: Step) -> bool:
        """A step an alt can leave out."""
        return self.alt and (step.optional or step.main)

    def _pointless(self, place: int) -> bool:
        """Whether an alt can leave out the whole section, and it's not for side content."""
        steps_here = route()[place].steps
        return all(self.spare(step) for step in steps_here) and any(step.main for step in steps_here)

    def left(self, league: bool = True, extra: bool = True, place: int | None = None) -> list[Step]:
        """Steps still to do in a section, starting with the ones for the side area you're in."""
        section = self.section if place is None else route()[place]
        steps_left = [
            step for step in section.steps
            if step.key not in self.done and (league or not step.league) and (extra or not self.spare(step))
        ]  # fmt: skip
        return sorted(steps_left, key=lambda step: not any(
            self.area in step.on.get(kind, ()) for kind in ("clear", "inside", "visit")
        ))  # fmt: skip

    def skipped(self, place: int, league: bool = True) -> list[Step]:
        """Optional rewards that weren't ticked. An alt doesn't need them."""
        if self.alt:
            return []
        return [step for step in self.left(league, place=place) if step.optional and step.reward]

    def ticks_itself(self, step: Step) -> bool:
        """Whether the log will say that it's done. Conversations you click through aren't in there."""
        if step.permanent:
            return self.sure(step)
        if "fight" in step.on:
            return self.voices or "clear" in step.on
        return bool({"enter", "visit", "clear"} & set(step.on)) or step.plain.startswith(("TP to town", "TP back to town"))

    def then(self) -> Section | None:
        """The section after this one. Ones that wait for a skipped section come after it."""
        sections = route()
        later = [i for i in range(self.here + 1, len(sections)) if i not in self.closed and not self._pointless(i)]
        if not later:
            return None
        first = later[0]
        seen = {sections[i].area for i in self.been | self.closed | {self.here}}
        if not set(sections[first].after) <= seen:
            waits = sections[first].after
            first = next((i for i in range(self.here) if sections[i].area in waits and i not in self.closed), first)
        return sections[first]

    @property
    def level_known(self) -> bool:
        """A log that began late hasn't said it until the next level-up."""
        return self.level > 1 or not (self.unsure or self.joined)

    def under_leveled(self) -> bool:
        numbers = re.findall(r"\d+", self.section.levels)
        return bool(numbers) and self.level_known and int(numbers[0]) - self.level >= 4

    # -------------------------------------------------------- keeping

    def saved(self) -> dict:
        return {
            option.name: sorted(value) if isinstance(value := getattr(self, option.name), set) else value
            for option in fields(self)
        } | {"moves": len(MOVES)}

    @classmethod
    def read(cls, row: dict) -> Run:
        run = cls()
        if "been" not in row:  # saved before steps had events
            row = {name: value for name, value in row.items() if name != "peek"}
            row["been"] = [*row["closed"], row["here"]]
            row["spent"] = dict.fromkeys(row["seen"], float(QUICK))
            row["came"] = row["played"]
        moves = MOVES[row.get("moves", 0):]
        for name in ("done", "since"):
            row = row | {name: {_moved(key, moves): value for key, value in row.get(name, {}).items()}}
        for name in ("undo", "told"):
            row = row | {name: [_moved(key, moves) for key in row.get(name, ())]}
        for option in fields(cls):
            value, now = row.get(option.name), getattr(run, option.name)
            if isinstance(now, set) and isinstance(value, list):
                setattr(run, option.name, set(value))
            elif type(value) is type(now):
                setattr(run, option.name, value)
        for done, (source, target) in enumerate(moves, 1):
            if not source and _place(target) in run.closed:
                run.tick(_moved(target, moves[done:]), PASSED)  # new in a zone that's finished
        known = steps()  # the guide can change between versions
        run.done = {key: how for key, how in run.done.items() if key in known}
        if not 0 <= run.here < len(route()):
            raise ValueError("a section that isn't in the guide")
        return run


class Journal:
    """Every character's run. The log doesn't say who logged in, only who levels up
    or dies, so until then it's a guess that can be taken back.
    """

    def __init__(self, path: Path):
        self.path = path
        self.runs: dict[str, Run] = {}
        self.current = ""  # a new character has no name until it levels up
        self.log, self.offset, self.last = "", 0, 0.0  # how far the log has been read
        self._before: Run | None = None  # as it was before the guess
        self._guessed: list[Event] | None = None  # what happened since
        self._choosing = False
        self._others: set[str] = set()  # players nearby
        self._load()

    @property
    def run(self) -> Run:
        return self.runs.setdefault(self.current, Run())

    def names(self) -> list[str]:
        """Most recently played first."""
        return sorted((name for name in self.runs if name), key=lambda name: -self.runs[name].played)

    def take(self, event: Event) -> None:
        self.last = max(self.last, event.at)
        if event.kind == "select":
            self._choosing = True
            self._others.clear()
        elif event.kind == "joined":
            self._others.add(event.text)
        elif event.kind == "left":
            self._others.discard(event.text)
        elif event.kind in ("level", "name"):
            if event.text not in self._others:
                self._is(event.text)
                self._pass_on(event)
        else:
            if event.kind == "area" and self._choosing:
                self._guess(event.text)
            self._pass_on(event)

    def _pass_on(self, event: Event) -> None:
        self.run.take(event)
        if self._guessed is not None:
            self._guessed.append(event)

    def _guess(self, area: str) -> None:
        self._choosing = False
        inside, names = INSIDE.get(area, area), self.names()
        there = [name for name in names if INSIDE.get(self.runs[name].area, self.runs[name].area) == inside]
        leveling = [name for name in names if not self.runs[name].over] if in_campaign(area) else []
        likely = [name for name in there if name in leveling] or (leveling if area != START else [])
        if area == START and not likely:
            self.runs.pop("", None)
            self.current = ""
        elif likely or there or names:
            self.current = (likely or there or names)[0]
        self._before, self._guessed = copy.deepcopy(self.run), []

    def _is(self, name: str) -> None:
        """Now it's known who this is. If the guess was wrong, take it back."""
        guess, events = self.current, self._guessed
        if name != guess:
            unnamed = self.runs.pop("", None) if not guess else None
            if events is None:
                if unnamed and name not in self.runs:
                    self.runs[name] = unnamed  # the log began in the middle of a run
            elif guess:
                self.runs[guess] = self._before
            self.current = name
            if unnamed and name not in self.runs:
                self.runs[name] = Run(alt=unnamed.alt)
            for event in events or ():
                self.run.take(event)
        self._before = self._guessed = None
        self._choosing = False

    def quiet(self, now: float) -> None:
        """Old news isn't worth a warning."""
        for run in self.runs.values():
            for step in run.due():
                run.since.setdefault(step.key, now)
                run.told.add(step.key)

    def start_over(self) -> None:
        old = self.run
        self.runs[self.current] = Run(
            alt=old.alt, level=old.level, area=old.area, came=old.came, voices=old.voices, played=old.played
        )
        self._before = self._guessed = None

    # ------------------------------------------------------- keeping

    def _load(self) -> None:
        try:
            saved = json.loads(self.path.read_text("utf-8"))
            self.runs = {str(name): Run.read(row) for name, row in saved["characters"].items()}
            self.current = str(saved["current"])
            self.log, self.offset, self.last = str(saved["log"]), int(saved["offset"]), float(saved["last"])
            self._choosing, self._others = bool(saved.get("choosing")), set(saved.get("others", ()))
            if guess := saved.get("guess"):
                self._before, self._guessed = Run.read(guess["before"]), [Event(*row) for row in guess["events"]]
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            log.warning("Couldn't read the leveling progress, so it starts from the log again: %s", error)
            self.runs, self.current, self.log, self.offset, self.last = {}, "", "", 0, 0.0
            self._before, self._guessed, self._choosing, self._others = None, None, False, set()

    def save(self) -> None:
        saved = {
            "current": self.current, "log": self.log, "offset": self.offset, "last": self.last,
            "characters": {name: run.saved() for name, run in self.runs.items()},
            "choosing": self._choosing, "others": sorted(self._others),
        }  # fmt: skip
        if self._guessed is not None:
            events = [(event.kind, event.at, event.text, event.number) for event in self._guessed]
            saved["guess"] = {"before": self._before.saved(), "events": events}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fresh = self.path.with_suffix(".new")
            fresh.write_text(json.dumps(saved), "utf-8")
            fresh.replace(self.path)
        except OSError as error:
            log.warning("Couldn't save the leveling progress: %s", error)
