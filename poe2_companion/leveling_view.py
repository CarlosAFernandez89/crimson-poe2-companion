"""The leveling guide's overlay, its warnings and its pages in the guides window."""

from __future__ import annotations

import time
from typing import Callable

from PySide6.QtCore import QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtWidgets import QComboBox, QFrame, QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from . import leveling as know
from .game_log import LogReader
from .panels import OnGame
from .settings import Settings
from .widgets import Switch, button, clear, label, px, rich, rule, tick

EXTRAS = {"hide": "Hide them", "color": "Show them in blue"}
WARN_ABOUT = {"permanent": "A permanent reward", "any": "Any reward", "none": "Never warn me"}
SHOWN = 3  # steps on the overlay
WARNING_STAYS = 12_000  # ms
HOW = {
    know.LOGGED: "Logged by the game", know.SPOKEN: "An NPC spoke",
    know.PASSED: "You moved on", know.TICKED: "You ticked it",
}  # fmt: skip


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


class LevelingGuide(QObject):
    """Ties the game's log to what the windows show."""

    changed = Signal()
    warned = Signal()
    _news = Signal(object, str, object, bool)  # from the log's own thread

    def __init__(self, settings: Settings, journal: know.Journal, find: Callable | None = None):
        super().__init__()
        self.settings, self.journal, self.find = settings, journal, find
        self.reader: LogReader | None = None
        self.ready = False  # caught up with the log
        self.active = False  # the overlay has something to show. Also read by the hotkey's thread
        self.viewed = ""  # the character in the guides window, or empty for the one being played
        self.alarm: list[know.Step] = []
        self.pressed: set[str] = set()  # steps ticked or skipped with a key
        self.pressed_in = -1  # and the section that was in
        self._news.connect(self._take)
        self.clock = QTimer(self, interval=5000)
        self.clock.timeout.connect(self._check)
        self.quiet = QTimer(self, singleShot=True, interval=WARNING_STAYS)
        self.quiet.timeout.connect(self._stop_warning)
        if settings.level_on:
            self.start()

    @property
    def run(self) -> know.Run:
        return self.journal.run

    @property
    def shown_run(self) -> know.Run:
        return self.journal.runs.get(self.viewed) or self.run

    @property
    def problem(self) -> str:
        return self.reader.problem if self.reader else ""

    def start(self) -> None:
        if self.reader is None:
            options = {"find": self.find} if self.find else {}
            self.reader = LogReader(self.journal.log, self.journal.offset, self._news.emit, **options)
            self.reader.start()
            self.clock.start()

    def stop(self) -> None:
        if self.reader is not None:
            self.reader.stop()
            self.reader = None
        self.clock.stop()
        self.ready = self.active = False
        self._stop_warning()

    # -------------------------------------------------------- the log

    def _take(self, events: list[know.Event], log: str, offset: int, live: bool) -> None:
        if self.reader is None:
            return
        for event in events:
            if event.at < self.journal.last:
                continue  # read before, from the same log
            if event.kind == "area" and self.run.hunting and not self.run.missing():
                self.run.hunting = False  # all fetched
            here, closed = self.run.here, self.run.here in self.run.closed
            self.journal.take(event)
            if live and not closed and here in self.run.closed and self.settings.level_warn == "any":
                self.warn(self.run.skipped(here, self.settings.level_league))
        self.journal.log, self.journal.offset = log, offset
        if live and not self.ready:
            self.ready = True
            self.journal.quiet(time.time())
        if live:
            self._check()
        self.keep()

    def keep(self) -> None:
        """After any change."""
        self.journal.save()
        self._update()
        self.changed.emit()

    def refresh(self) -> None:
        """After a setting changed."""
        if self.settings.level_warn == "none":
            self._stop_warning()
        self._update()
        self.changed.emit()

    def _update(self) -> None:
        run = self.run
        playing = know.in_campaign(run.area) and not run.over
        self.active = self.settings.level_on and self.ready and (playing or run.hunting)

    def _check(self) -> None:
        if not self.ready:
            return
        if self.run.wait(time.time()):
            self.keep()
        late = self.run.warnings(time.time())
        if late and self.settings.level_warn != "none" and not self.run.hunting:
            self.warn(late)
            self.changed.emit()

    def warn(self, about: list[know.Step]) -> None:
        if about:
            self.alarm = [step for step in self.alarm if step not in about] + about
            self.quiet.start()
            self.warned.emit()

    def _stop_warning(self) -> None:
        if self.alarm:
            self.alarm = []
            self.warned.emit()

    # --------------------------------------------------------- choices

    def question(self) -> know.Step | None:
        """A reward the game doesn't log, from a zone that was left not long ago."""
        if self.settings.level_warn == "none":
            return None
        recent = [step for step in self.run.due() if not self.run.sure(step)
                  and int(step.key.partition(".")[0]) >= self.run.here - 9]  # fmt: skip
        return recent[-1] if recent else None

    def owed(self) -> list[know.Step]:
        if self.settings.level_warn == "none":
            return []
        return [step for step in self.run.due() if self.run.sure(step)]

    def left(self) -> list[know.Step]:
        return self.run.left(self.settings.level_league, self.settings.level_extra == "color")

    def next_step(self) -> None:
        run = self.run
        asked = [step for step in self.alarm if not run.sure(step) and step.key not in run.done]
        left = self.left()
        needed = [step for step in left if not run.spare(step)]
        choice = run.to_fetch()[:1] if run.hunting else asked[:1] or needed[:1] or left[:1]
        if choice:
            self._press(choice[0].key)
            self.set_step(run, choice[0].key, True)

    def _press(self, key: str) -> None:
        if self.pressed_in != self.run.here:
            self.pressed, self.pressed_in = set(), self.run.here
        self.pressed.add(key)

    def alarmed(self) -> list[know.Step]:
        """What the warning is about."""
        return [step for step in self.alarm if step.key not in self.run.done]

    def to_skip(self) -> know.Step | None:
        """The highlighted step, or a trial that comes next."""
        run = self.run
        if run.hunting:
            return next(iter(run.to_fetch()), None)
        left = self.left()
        if left:
            return next((step for step in left if not run.spare(step)), left[0])
        then = run.then()
        return then.steps[0] if then and then.optional and not run.unsure else None

    def skip_step(self) -> None:
        step = next(iter(self.alarmed()), None) or self.to_skip()
        if step:
            self._press(step.key)
            self.run.skip(step.key)
            self._changed_steps()

    def last_step(self) -> str:
        """The step to go back to: the last one ticked here, or ticked with the key while here."""
        run = self.run
        shown = {step.key for step in run.section.steps if (self.settings.level_league or not step.league)
                 and (self.settings.level_extra == "color" or not run.spare(step))}  # fmt: skip
        if self.pressed_in == run.here:
            shown |= self.pressed
        return next((key for key in reversed(run.done) if key in shown), "")

    def undo_step(self) -> None:
        key = self.last_step()
        if key:
            self.set_step(self.run, key, False)

    def set_step(self, run: know.Run, key: str, on: bool) -> None:
        if on:
            run.tick(key)
        else:
            run.untick(key)
        self._changed_steps()

    def _changed_steps(self) -> None:
        if not self.alarmed():
            self._stop_warning()
        self.keep()

    def have_all(self, run: know.Run) -> None:
        for step in run.missing():
            if not run.sure(step):
                run.tick(step.key)
        self.keep()

    def set_alt(self, run: know.Run, on: bool) -> None:
        run.alt = on
        self.keep()

    def hunt(self, on: bool) -> None:
        self.run.hunting = on
        self._stop_warning()
        self.keep()

    def start_over(self) -> None:
        self.journal.start_over()
        self._stop_warning()
        self.keep()


class LevelingOverlay(OnGame):
    """What to do in this zone, always on the game while leveling."""

    step = Signal(str, bool)

    def __init__(self, settings: Settings, guide: LevelingGuide):
        super().__init__(settings, "level", 375)
        self.guide = guide
        guide.changed.connect(self.redraw)
        self.set_read_only(settings.level_read_only)

    def wanted(self) -> bool:
        return self.guide.active

    def draw(self) -> None:
        clear(self.column)
        if self.guide.run.hunting:
            self._draw_hunt()
        else:
            self._draw_zone()
        self.fit()

    def _head(self, title: str, right: str, role: str = "small") -> None:
        row = QHBoxLayout()
        row.setSpacing(px(10))
        row.addWidget(label(title, "strong"), 1)
        row.addWidget(label(right, role, wrap=False), 0, Qt.AlignmentFlag.AlignTop)
        self.column.addLayout(row)

    def _draw_zone(self) -> None:
        run, settings = self.guide.run, self.settings
        section, sections = run.section, know.route()
        zone = section.levels.replace("\u2013", " to ")
        if run.unsure:
            self._head(know.area_name(run.area) or "Leveling guide", "")
            self.column.addWidget(label("The game's log doesn't show how far you are. "
                                        "The guide picks up at the next zone you enter.", "muted"))  # fmt: skip
            return
        level = f"Level {run.level}" if run.level_known else ""
        self._head(section.title, ", ".join(filter(None, (level, f"zone {zone}" if zone else ""))).capitalize(),
                   "late" if run.under_leveled() else "small")  # fmt: skip
        self.column.addSpacing(px(6))
        act = [i for i, other in enumerate(sections) if other.act == section.act]
        self.column.addWidget(_Bar(sum(i in run.closed for i in act), len(act)))
        self.column.addSpacing(px(3))
        away = know.INSIDE.get(run.area, run.area) != section.area
        if away:
            place = know.area_name(run.area)
            self.column.addWidget(label(f"You're in {place}. Still to do:" if place else "Still to do:", "small"))
        left = self.guide.left()
        needed = [step for step in left if not run.spare(step)]
        now = needed[0] if needed else None
        if settings.level_all:
            shown = [step for step in section.steps if (settings.level_league or not step.league)
                     and (settings.level_extra == "color" or not run.spare(step))]  # fmt: skip
        else:
            last = left.index(needed[SHOWN - 1]) + 1 if len(needed) >= SHOWN else len(left)
            shown = left[: min(last, SHOWN + 2)]
        for step in shown:
            self._add_step(run, step, step is now)
            if step is now:
                key, itself = settings.next_key, run.ticks_itself(step)
                hint = f"Ticks itself, or press {key}" if itself else f"Press {key} when it's done"
                hint += f", {settings.skip_key} to skip {'it' if run.trial_of(step.key) is None else 'the whole trial'}"
                self.column.addWidget(label(hint, "small" if itself else "gold"))
                self.column.addSpacing(px(4))
        if not shown:
            self.column.addWidget(label("Nothing left here.", "muted"))
        if not left and self.guide.to_skip():
            self.column.addWidget(label(f"{settings.skip_key} skips the next trial", "gold"))
        if self.guide.last_step():
            self.column.addWidget(label(f"{settings.back_key} goes back a step", "small"))
        if settings.level_cues and section.cue and not away:
            self.column.addSpacing(px(4))
            self.column.addWidget(label(section.cue, "small"))
            self.column.addSpacing(px(4))

        self.column.addWidget(rule())
        self.column.addSpacing(px(5))
        for step in self.guide.owed():
            self.column.addWidget(label(f"Not collected: {step.short.lstrip('+')} from {step.where}", "late"))
        question = self.guide.question()
        if question:
            self.column.addWidget(label(f"Did you get {question.short} in {question.where}? "
                                        f"Tick it in the guide, {settings.guide_key}.", "small"))  # fmt: skip
        then = run.then()
        if then and not settings.level_all:
            self.column.addWidget(label(f"Then: {then.title}", "small"))

    def _add_step(self, run: know.Run, step: know.Step, now: bool) -> None:
        spare, done = run.spare(step), run.got(step)
        role = "spare" if spare else "" if now else "muted"
        words = step.text + _notes(run, step)
        if self.settings.level_read_only:
            self.column.addSpacing(px(4))
            self.column.addWidget(rich(words, "muted" if done else role, done))
            if step.reward:
                self.column.addWidget(label(step.reward, "spare" if spare else "reward"))
            self.column.addSpacing(px(4))
        else:
            self.column.addWidget(tick(words, done, lambda on: self.step.emit(step.key, on), step.reward, True, role))

    def _draw_hunt(self) -> None:
        run = self.guide.run
        steps = run.to_fetch()
        if not steps:
            self._head("Missing rewards", "")
            self.column.addWidget(label("You have all of them.", "good"))
            self.column.addWidget(label("This goes away when you change zones.", "small"))
            return
        self._head("Missing rewards", f"{len(steps)} left")
        first = steps[0]
        self.column.addSpacing(px(4))
        self.column.addWidget(label(first.short, "gold"))
        self.column.addWidget(label(know.place_of(first), "strong"))
        if first.area == know.INSIDE.get(run.area, run.area):
            self.column.addWidget(label("You are here", "good"))
        self.column.addWidget(label(first.how))
        for step in steps[1:4]:
            self.column.addSpacing(px(6))
            self.column.addWidget(label(f"{step.short}\n{know.place_of(step)}", "muted"))
        self.column.addSpacing(px(6))
        self.column.addWidget(rule())
        self.column.addSpacing(px(5))
        if len(steps) > 4:
            self.column.addWidget(label(f"And {len(steps) - 4} more.", "small"))
        logged = first.permanent == "points"
        self.column.addWidget(label("Ticks itself when the game logs it" if logged else
                                    f"{self.settings.next_key} once you have it", "small"))  # fmt: skip
        self.column.addWidget(label(f"{self.settings.skip_key} if you don't want it", "small"))


class _Bar(QWidget):
    """How far along the act is."""

    def __init__(self, done: int, total: int):
        super().__init__()
        self.setObjectName("plain")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        for name, share in (("progress", done), ("line", total - done)):
            part = QWidget(self)
            part.setObjectName(name)
            part.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            part.setFixedHeight(2)
            row.addWidget(part, share)
            part.setHidden(not share)
        self.setFixedHeight(2)


class LeftBehind(OnGame):
    """Says what a zone still had, soon after leaving it."""

    def __init__(self, settings: Settings, guide: LevelingGuide):
        super().__init__(settings, "warning", 540)
        self.guide = guide
        self.setObjectName("alarm")
        self.setWindowOpacity(0.97)
        guide.warned.connect(self.redraw)
        guide.changed.connect(self.redraw)
        self.set_read_only(True)

    def _about(self) -> list[know.Step]:
        return self.guide.alarmed()

    def wanted(self) -> bool:
        return self.guide.active and bool(self._about())

    def place_in(self, box: QRect) -> QPoint:
        return QPoint(box.center().x() - self.width() // 2, box.top() + round(box.height() * 0.14))

    def draw(self) -> None:
        clear(self.column)
        about = self._about()
        places = list(dict.fromkeys(_zone(step) for step in about))
        where = places[0] if len(places) == 1 else f"{len(places)} zones"
        sure = any(self.guide.run.sure(step) for step in about)
        asked = any(step.permanent and not self.guide.run.sure(step) for step in about)
        askable = next((step for step in about if not self.guide.run.sure(step)), None)
        what = "a reward" if sure else "ticking a reward" if asked else "an optional reward"
        self.column.addWidget(label(f"You left {where} without {what}", "alarm"))
        for step in about[:3]:
            self.column.addSpacing(px(6))
            title = step.short or step.reward
            self.column.addWidget(label(f"{title}, {_zone(step)}" if len(places) > 1 else title, "gold"))
            self.column.addWidget(rich(step.how or step.text))
            # Each key goes for the first one it can.
            keys = [f"{self.settings.next_key} if you have it"] if step is askable else []
            keys += [f"{self.settings.skip_key} to skip it"] if step is about[0] else []
            if keys:
                self.column.addWidget(label(", ".join(keys) + ".", "muted"))
        if len(about) > 3:
            self.column.addSpacing(px(6))
            self.column.addWidget(label(f"And {len(about) - 3} more in the guide.", "muted"))
        self.fit()


def _zone(step: know.Step) -> str:
    return step.where or know.route()[int(step.key.partition(".")[0])].title


def _notes(run: know.Run, step: know.Step) -> str:
    notes = ["not needed" if run.spare(step) else "optional"] if step.optional else []
    notes += [] if not step.main else ["not needed"] if run.spare(step) else ["first character"]
    notes += ["league"] if step.league else []
    notes += ["skipped"] if run.done.get(step.key) == know.SKIPPED else []
    return "".join(f" ({note})" for note in notes)


class LevelingPages:
    """The leveling guide's tabs in the guides window."""

    TABS = [*((f"act{number}", f"Act {know.ACTS[number]}") for number in range(1, 7)), ("rewards", "Rewards")]

    def __init__(self, settings: Settings, guide: LevelingGuide, change: Callable[[str, object], None],
                 show_tab: Callable[[str], None], close: Callable[[], None]):  # fmt: skip
        self.settings, self.guide = settings, guide
        self.change, self.show_tab, self.close = change, show_tab, close
        self.hide_done = False
        self.here: QWidget | None = None  # the zone the character is in

    def first_tab(self) -> str:
        return f"act{self.guide.shown_run.section.act}"

    def add_tools(self, row: QHBoxLayout, tab: str) -> None:
        """At the end of the row of tabs."""
        if self.settings.level_on and tab != "rewards":
            row.addWidget(button("Check for missing rewards", lambda: self.show_tab("rewards"), "small"))
            row.addSpacing(px(6))
            row.addWidget(tick("Hide finished", self.hide_done, self._hide_done))

    def _hide_done(self, on: bool) -> None:
        self.hide_done = on
        self.guide.changed.emit()

    def draw(self, tab: str, layout: QVBoxLayout) -> None:
        self.here = None
        if not self.settings.level_on:
            self._draw_off(layout)
            return
        if self.guide.problem:
            layout.addWidget(label(self.guide.problem, "warning"))
        if tab == "rewards":
            self._draw_rewards(layout)
        else:
            self._draw_act(layout, int(tab[-1]))
        layout.addWidget(label("Steps from domistae's leveling guide, github.com/domistae/poe2-leveling", "small"))

    def _draw_off(self, layout: QVBoxLayout) -> None:
        layout.addWidget(label("The leveling guide is off", "heading"))
        layout.addWidget(label(
            "It shows the steps for each zone on the game and ticks them as you go. To know where you are, it reads "
            "the game's own log file, Client.txt. It never changes that file, and nothing leaves your PC."
        ))  # fmt: skip
        turn_on = button("Turn on the leveling guide", lambda: self.change("level_on", True), "search")
        turn_on.setProperty("due", True)
        layout.addWidget(turn_on, 0, Qt.AlignmentFlag.AlignLeft)

    def add_character(self, row: QHBoxLayout) -> None:
        """Above the page, so it stays in sight."""
        if not self.settings.level_on:
            return
        run, journal = self.guide.shown_run, self.guide.journal
        who = QComboBox()
        who.setAccessibleName("Character")
        who.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if not journal.current:
            who.addItem("New character", "")
        for name in journal.names():
            who.addItem(name, name)
        who.setCurrentIndex(max(0, who.findData(self.guide.viewed or journal.current)))
        who.activated.connect(lambda _index: self._view(who.currentData()))
        row.addWidget(who)
        row.addWidget(label(f"Level {run.level}" if run.level_known else "", "muted", wrap=False))
        row.addStretch(1)
        row.addWidget(label("Alt leveling", wrap=False))
        row.addWidget(Switch("Alt leveling", run.alt, lambda on: self.guide.set_alt(run, on)))
        row.addSpacing(px(8))
        row.addWidget(label("Steps an alt doesn't need", wrap=False))
        extra = QComboBox()
        extra.setAccessibleName("Steps an alt doesn't need")
        extra.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for value, text in EXTRAS.items():
            extra.addItem(text, value)
        extra.setCurrentIndex(max(0, extra.findData(self.settings.level_extra)))
        extra.activated.connect(lambda _index: self.change("level_extra", extra.currentData()))
        row.addWidget(extra)

    def _view(self, name: str) -> None:
        self.guide.viewed = "" if name == self.guide.journal.current else name
        self.guide.changed.emit()

    def _draw_act(self, layout: QVBoxLayout, act: int) -> None:
        run, settings = self.guide.shown_run, self.settings
        for place, section in enumerate(know.route()):
            if section.act != act:
                continue
            steps = [step for step in section.steps if (settings.level_league or not step.league)
                     and (settings.level_extra == "color" or not run.spare(step))
                     and not (self.hide_done and run.got(step))]  # fmt: skip
            if not steps:
                continue
            box = QFrame()
            here = place == run.here and not run.over
            box.setObjectName("here" if here else "plain")
            column = QVBoxLayout(box)
            column.setContentsMargins(px(12), px(8), px(12), px(6))
            column.setSpacing(0)
            top = QHBoxLayout()
            top.setSpacing(px(10))
            top.addWidget(label(section.title, "strong", wrap=False))
            if section.levels:
                top.addWidget(label("Level " + section.levels.replace("\u2013", " to "), "small", wrap=False))
            if here:
                top.addWidget(label("You are here", "here", wrap=False))
                self.here = box
            top.addStretch(1)
            column.addLayout(top)
            if settings.level_cues and section.cue:
                column.addWidget(label(section.cue, "small"))
            column.addSpacing(px(4))
            for step in steps:
                column.addWidget(rule())
                column.addWidget(tick(
                    step.text + _notes(run, step), run.got(step),
                    lambda on, key=step.key: self.guide.set_step(run, key, on), step.reward, True,
                    "spare" if run.spare(step) else "",
                ))  # fmt: skip
            layout.addWidget(box)

    def _draw_rewards(self, layout: QVBoxLayout) -> None:
        run = self.guide.shown_run
        every = [step for step in know.steps().values() if step.permanent]
        missing = run.missing()
        sure = [step for step in missing if run.sure(step)]
        ask = [step for step in missing if not run.sure(step)]
        got = [step for step in every if run.got(step)]
        skipped = [step for step in every if run.done.get(step.key) == know.SKIPPED]
        later = [step for step in every if step.key not in run.done and step not in missing]

        top = QHBoxLayout()
        title = f"{len(sure)} missing" if sure else "No passive points missing" if ask else (
            "Nothing missing so far" if later else "Nothing missing"
        )
        top.addWidget(label(title, "heading", wrap=False))
        if ask:
            top.addSpacing(px(8))
            top.addWidget(label(f"{len(ask)} to check yourself", "muted", wrap=False))
        top.addStretch(1)
        if missing and run is self.guide.run:
            show = button("Stop showing them on the game" if run.hunting else "Show me where to go", self._hunt, "search")
            show.setProperty("due", not run.hunting)
            top.addWidget(show)
        layout.addLayout(top)

        if sure:
            layout.addWidget(label("Missing", "strong"))
            layout.addWidget(label("The game logs passive points, and these never showed up.", "muted"))
            for step in sure:
                self._add_missing(layout, run, step)
        if ask:
            layout.addWidget(label("Check these yourself", "strong"))
            early = any(step.permanent == "points" for step in ask)
            why = "The log doesn't go back far enough to tell" if early else "The game doesn't log these"
            layout.addWidget(label(f"{why}. Open your passive tree: the ring around your class "
                                   "portrait shows the bonuses you have.", "muted"))  # fmt: skip
            layout.addWidget(button(f"I have all {len(ask)} of these" if len(ask) > 1 else "I have it",
                                    lambda: self.guide.have_all(run)), 0, Qt.AlignmentFlag.AlignLeft)  # fmt: skip
            for step in ask:
                self._add_missing(layout, run, step)
        if skipped:
            layout.addWidget(label("Skipped", "strong"))
            for step in skipped:
                self._add_missing(layout, run, step)
        self._add_list(layout, f"Collected, {len(got)} of {len(every)}", got, lambda step: HOW[run.done[step.key]])
        self._add_list(layout, f"Still ahead, {len(later)}", later, lambda _step: "")

    def _hunt(self) -> None:
        on = not self.guide.run.hunting
        self.guide.hunt(on)
        if on:
            self.close()

    def _add_missing(self, layout: QVBoxLayout, run: know.Run, step: know.Step) -> None:
        layout.addWidget(rule())
        row = QHBoxLayout()
        row.setSpacing(px(16))
        words = QVBoxLayout()
        words.setSpacing(0)
        top = QHBoxLayout()
        top.setSpacing(px(10))
        top.addWidget(label(step.short, "gold", wrap=False))
        top.addWidget(label(know.place_of(step), "strong", wrap=False))
        top.addStretch(1)
        words.addLayout(top)
        words.addWidget(label(step.how, "muted"))
        row.addLayout(words, 1)
        row.addWidget(button("I have it", lambda: self.guide.set_step(run, step.key, True), "small"),
                      0, Qt.AlignmentFlag.AlignVCenter)  # fmt: skip
        layout.addLayout(row)

    def _add_list(self, layout: QVBoxLayout, title: str, steps: list[know.Step], note: Callable) -> None:
        if not steps:
            return
        layout.addSpacing(px(8))
        layout.addWidget(label(title, "strong"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(px(18))
        grid.setVerticalSpacing(px(5))
        for column, stretch in enumerate((5, 4, 3)):
            grid.setColumnStretch(column, stretch)
        for line, step in enumerate(steps):
            grid.addWidget(rule(), line * 2, 0, 1, 3)
            for column, text in enumerate((step.short, know.place_of(step), note(step))):
                grid.addWidget(label(text, "muted" if column else ""), line * 2 + 1, column)
        layout.addLayout(grid)
