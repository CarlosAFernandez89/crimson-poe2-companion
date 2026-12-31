"""Where a character is in the campaign, worked out from the game's own log.

The log says which area you enter, when you level up and when you get passive
points. It never says that a boss died or that you got a resistance, so those
steps are ticked when you move on, or asked about.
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

# Areas inside another one, which has the steps.
INSIDE = {"G1_3": "G1_2", "G1_9": "G1_7", "G1_8": "G1_7", "G2_3a": "G2_3", "G3_10": "G3_10_Airlock"}
START, END = "G1_1", "G_Endgame_Town"
TOWNS = {"G1_town", "G2_town", "G3_town", "G4_town", "G5_town", "G6_town", END}
# Rewards that are handed over in town instead of where the step is.
PAID_IN = {"G1_13_1": "G1_town", "G2_8": "G2_town", "G4_2_2": "G4_town", "G5_6": "G5_town"}

LOGGED, SPOKEN, PASSED, TICKED = "log", "speech", "passed", "you"  # how a step got ticked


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
    league: bool = False
    permanent: str = ""  # points if the game logs it, other if it doesn't
    short: str = ""
    how: str = ""
    where: str = ""
    area: str = ""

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


@lru_cache(maxsize=1)
def _data() -> dict:
    return json.loads((DATA_DIR / "leveling.json").read_text("utf-8"))


@lru_cache(maxsize=1)
def route() -> tuple[Section, ...]:
    return tuple(
        Section(**(row | {"steps": tuple(Step(key=f"{place}.{count}", **step) for count, step in enumerate(row["steps"]))}))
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


def _name(text: str) -> str:
    """The part of a name that a guide and the game write the same way."""
    return re.split(r",| of the ", text.lower().removeprefix("the "))[0]


@lru_cache(maxsize=1)
def _names() -> frozenset[str]:
    """Everyone the guide mentions. Other lines in the log look like speech too."""
    return frozenset(_name(name) for step in steps().values() for name in re.findall(r"\[b\](.+?)\[/b\]", step.text))


@dataclass
class Run:
    """One character's way through the campaign."""

    level: int = 1
    here: int = 0  # the section with the steps to do
    area: str = ""  # where the character really is
    peek: int = -1  # a later section that was entered, maybe only for its waypoint
    done: dict[str, str] = field(default_factory=dict)  # step -> how it got ticked
    closed: set[int] = field(default_factory=set)  # finished sections
    passed: set[int] = field(default_factory=set)  # sections left for later
    seen: set[str] = field(default_factory=set)  # areas
    paid: set[int] = field(default_factory=set)  # left the town that hands over the reward
    since: dict[str, float] = field(default_factory=dict)  # when a reward became late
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
        if event.kind == "area":
            self._enter(event.text)
        elif event.kind == "level":
            self.level = event.number
            self._settle()
        elif event.kind == "points":
            self._settle()
            self._got_points()
        elif event.kind == "speech" and _name(event.text) in _names():
            self._settle()
            self._heard(event.text)

    def tick(self, key: str, how: str = TICKED) -> None:
        self.done.setdefault(key, how)

    def untick(self, key: str) -> None:
        self.done.pop(key, None)

    def _enter(self, area: str) -> None:
        was, self.area = self.area, area
        self.over |= self.finished and not in_campaign(area)
        sections = route()
        area, before = INSIDE.get(area, area), INSIDE.get(was, was)
        if before in TOWNS and area not in TOWNS:
            self.paid |= {i for i in self.closed if PAID_IN.get(sections[i].area) == before}
        if area == before:
            return
        if self.peek >= 0:
            if area == self.section.area or area in TOWNS:
                self.peek = -1
            elif area != sections[self.peek].area:
                self._settle()
        self.seen.add(self.section.area)
        if area == self.section.area:
            return
        still_open = [i for i, section in enumerate(sections) if section.area == area and i not in self.closed]
        ahead = next((i for i in still_open if i > self.here), None)
        if ahead is None and area not in TOWNS and still_open:
            ahead = still_open[0]  # one that was left for later
        if ahead is None:
            return
        skipped = [
            i for i in range(self.here + 1, ahead)
            if i not in self.closed and i not in self.passed
            and sections[i].area not in TOWNS and sections[i].area not in self.seen
        ]  # fmt: skip
        new_act = sections[ahead].act > self.section.act
        if ahead < self.here or not skipped or new_act:
            self._go(ahead)
            if new_act:
                for i in range(ahead):
                    self._close(i)
            return
        # Out of order. It may only be for the waypoint, so wait and see.
        self.peek = ahead
        title = _name(sections[ahead].title)
        for step in self.section.steps:
            if re.search(r"take WP|return", step.text, re.I) and title in step.plain.lower():
                self.tick(step.key, LOGGED)

    def _settle(self) -> None:
        """Something happened there, so it wasn't only for the waypoint."""
        if self.peek >= 0:
            area = route()[self.peek].area
            if area not in TOWNS and area not in self.seen:
                self._go(self.peek)
        self.peek = -1

    def _go(self, ahead: int) -> None:
        if ahead == self.here:
            return
        self._close(self.here)
        for i in range(self.here + 1, ahead):
            area = route()[i].area
            if area in TOWNS or area in self.seen:
                self._close(i)
            elif i not in self.closed:
                self.passed.add(i)
        self.here, self.peek = ahead, -1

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
            if step.permanent == "points" and step.key not in self.done
        ]  # fmt: skip
        if not still:
            return
        likely = [row for row in still if row[0] == self.here]
        likely += [row for row in still if sections[row[0]].area == here]
        likely += [row for row in still if PAID_IN.get(sections[row[0]].area) == here and sections[row[0]].area in self.seen]
        likely += [row for row in reversed(still) if row[0] < self.here and sections[row[0]].area in self.seen]
        self.tick((likely or still)[0][1], LOGGED)

    def _heard(self, speaker: str) -> None:
        name = _name(speaker)
        for count, step in enumerate(self.section.steps):
            if step.key in self.done or name not in step.plain.lower():
                continue
            for earlier in self.section.steps[:count]:
                if not earlier.permanent and not earlier.optional:
                    self.tick(earlier.key, SPOKEN)
            if re.match(r"(\[b\])?(talk|find|speak)", step.text, re.I) and not step.permanent:
                self.tick(step.key, SPOKEN)
            return

    # -------------------------------------------------------- rewards

    def missing(self) -> list[Step]:
        """Permanent rewards of finished sections that nobody has confirmed."""
        places = sorted(self.closed | ({self.here} if self.finished else set()))
        return [step for i in places for step in route()[i].steps if step.permanent and step.key not in self.done]

    def due(self) -> list[Step]:
        """The ones to bring up. One that's handed over in town isn't late until you've left that town."""
        found = []
        for step in self.missing():
            place = int(step.key.partition(".")[0])
            if place not in self.closed:
                continue
            section = route()[place]
            waits = step.permanent == "points" and section.area in PAID_IN and place not in self.paid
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
        return self.alt and step.optional

    def left(self, league: bool = True, extra: bool = True, place: int | None = None) -> list[Step]:
        """Steps still to do in a section."""
        section = self.section if place is None else route()[place]
        return [
            step for step in section.steps
            if step.key not in self.done and (league or not step.league) and (extra or not self.spare(step))
        ]  # fmt: skip

    def skipped(self, place: int, league: bool = True) -> list[Step]:
        """Optional rewards that weren't ticked. An alt doesn't need them."""
        if self.alt:
            return []
        return [step for step in self.left(league, place=place) if step.optional and step.reward]

    def under_leveled(self) -> bool:
        numbers = re.findall(r"\d+", self.section.levels)
        return bool(numbers) and int(numbers[0]) - self.level >= 4

    # -------------------------------------------------------- keeping

    def saved(self) -> dict:
        return {
            option.name: sorted(value) if isinstance(value := getattr(self, option.name), set) else value
            for option in fields(self)
        }

    @classmethod
    def read(cls, row: dict) -> Run:
        run = cls()
        for option in fields(cls):
            value, now = row.get(option.name), getattr(run, option.name)
            if isinstance(now, set) and isinstance(value, list):
                setattr(run, option.name, set(value))
            elif type(value) is type(now):
                setattr(run, option.name, value)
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
        self.runs[self.current] = Run(alt=self.run.alt, level=self.run.level, area=self.run.area, played=self.run.played)
        self._before = self._guessed = None

    # ------------------------------------------------------- keeping

    def _load(self) -> None:
        try:
            saved = json.loads(self.path.read_text("utf-8"))
            self.runs = {str(name): Run.read(row) for name, row in saved["characters"].items()}
            self.current = str(saved["current"])
            self.log, self.offset, self.last = str(saved["log"]), int(saved["offset"]), float(saved["last"])
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            log.warning("Couldn't read the leveling progress, so it starts from the log again: %s", error)
            self.runs, self.current, self.log, self.offset, self.last = {}, "", "", 0, 0.0

    def save(self) -> None:
        saved = {
            "current": self.current, "log": self.log, "offset": self.offset, "last": self.last,
            "characters": {name: run.saved() for name, run in self.runs.items()},
        }  # fmt: skip
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fresh = self.path.with_suffix(".new")
            fresh.write_text(json.dumps(saved), "utf-8")
            fresh.replace(self.path)
        except OSError as error:
            log.warning("Couldn't save the leveling progress: %s", error)
