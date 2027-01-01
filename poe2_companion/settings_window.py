"""The settings, with a tab for each part of the app and each game mechanic."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPainter, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from . import APP_NAME, __version__, updates
from .filter_help import FilterHelp
from .itemparser import NotAnItem, parse_item, split_items
from .breach import CHEAPEST, FARMS
from .expedition_view import MINIMUMS
from .jackpot import AROUND, EACH, is_jackpot
from .leveling_view import EXTRAS, WARN_ABOUT
from .ritual import Reward
from .ritual_view import CELL, Tag, draw_tag, short_number
from .settings import Settings
from .stream_window import TITLE
from .trade import LISTING_TYPES
from .widgets import KeyButton, Stepper, Switch, button, label, px, rich, rule
from .worth import in_best_unit

if TYPE_CHECKING:
    from .app import Companion

HOTKEYS = {"hotkey": "Check prices", "guide_key": "Open the guides", "craft_key": "Plan a craft",
           "next_key": "Tick the next step", "back_key": "Go back a step", "skip_key": "Skip a step"}  # fmt: skip
TABS = {
    "general": ("General", ["league", "scale", "on_stream", "stream_window", "stream_solid", "hotkey", "guide_key",
                             "craft_key", "next_key", "back_key",
                             "skip_key", "commands"]),
    "price": ("Price check", ["listing", "percent"]),
    "leveling": ("Leveling", ["level_all", "level_league", "level_cues", "level_warn", "level_extra",
                              "level_read_only", "level_x", "level_y"]),
    "ritual": ("Ritual", ["rescan", "skip_filtered", "ritual_min", "ritual_unit", "ritual_jackpot",
                          "keep_button",
                          "pin_read_only", "pin_x", "pin_y", "scan_x", "scan_y"]),
    "expedition": ("Expedition", ["exp_hints", "exp_note", "exp_pass", "exp_lit", "exp_min", "exp_avoid", "exp_order",
                                  "exp_read_only", "exp_x", "exp_y"]),
    "breach": ("Breach", ["breach_farm", "breach_min"]),
}  # fmt: skip
GUIDES = ("leveling", "ritual", "expedition", "breach")
# Commands the game knows. Any other one can be typed in.
COMMANDS = ["/hideout", "/guild", "/exit", "/leave", "/remaining", "/played", "/deaths"]
OBS_STEPS = (
    "Keep the source that shows your game, such as Game Capture.",
    "Under Sources, choose [b]+[/b], then [b]Window Capture[/b]. Drag it above your game in the list.",
    f"For [b]Window[/b], pick [b]{TITLE}[/b]. Set [b]Capture Method[/b] to [b]Modern (WGC)[/b] and turn off "
    "[b]Capture Cursor[/b].",
    "Select both sources, right-click the preview and choose [b]Transform[/b], then [b]Fit to Screen[/b]. They're the "
    "same size, so they line up.",
    "Open the guides in the game to check it. They should show up in OBS too.",
)
SAVED = "Changes are saved as you make them."
TOOL_WIDTH = 240


class RewardPreview(QWidget):
    """How the prices look with the current Ritual settings. The rewards are examples."""

    WARES = [("Headhunter", 298, False), ("Omen", 1.9, False), ("Belt", 0.42, False), ("Ring", 0.0121, False),
             ("Shield", 0.03, True)]  # fmt: skip

    def __init__(self, companion: Companion):
        super().__init__()
        self.app = companion
        self.cell = CELL * 1.25
        self.around = round(AROUND * self.cell / CELL)
        self.setFixedSize(round(self.cell * (len(self.WARES) + 1)) + 2 + 2 * self.around, round(self.cell) + 2 + 2 * self.around)
        self.timer = QTimer(self, interval=EACH)
        self.timer.timeout.connect(self.update)

    def showEvent(self, _event) -> None:
        self.timer.start()

    def hideEvent(self, _event) -> None:
        self.timer.stop()

    def tags(self) -> list[Tag]:
        settings, rates = self.app.settings, self.app.worth.rates()
        least = settings.ritual_min * rates.get(settings.ritual_unit, 0)
        tags = []
        for column, (name, value, dimmed) in enumerate(self.WARES):
            if dimmed and settings.skip_filtered:
                continue
            amount, unit = in_best_unit(value, rates)
            jackpot = is_jackpot((name,), value, settings.ritual_jackpot)
            place = Reward(column + (column > 0), 0, 1 + (not column), 1, ())  # the belt is two wide
            tags.append(Tag(place, short_number(amount), unit, value >= least, jackpot=jackpot))
        for tag in tags[:2]:  # the dearest one, and the dearest after a jackpot
            tag.best = tag.good
        return tags

    def paintEvent(self, _event) -> None:
        orbs = {unit: QPixmap(str(path)) for unit, path in self.app.art.orbs.items() if path.is_file()}
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        painter.translate(self.around, self.around)
        font = QFont("Alegreya Sans")
        font.setPixelSize(round(15 * self.cell / CELL / 1.25))
        for column, (name, _value, dimmed) in enumerate(self.WARES):
            box = QRectF((column + (column > 0)) * self.cell, 0, self.cell * (1 + (not column)), self.cell)
            painter.setPen(QColor("#3a2f28"))
            painter.setBrush(QColor("#0b0b2c" if dimmed else "#14151f"))
            painter.drawRect(box)
            painter.setFont(font)
            painter.setPen(QColor("#5d5a78" if dimmed else "#cfc3bc"))
            painter.drawText(box.adjusted(0, px(8 if column else 18), 0, 0),
                             Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, name)  # fmt: skip
        for tag in reversed(self.tags()):
            if tag.unit not in orbs:
                tag.text += {"divine": " div", "chaos": " ch", "exalted": " ex"}[tag.unit]
            draw_tag(painter, tag, self.cell, orbs)
        painter.end()


class SettingsWindow(QWidget):
    """Opened from the tray icon or a window over the game."""

    def __init__(self, companion: Companion):
        super().__init__()
        self.app, self.settings = companion, companion.settings
        self.setObjectName("overlay")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setWindowTitle(f"{APP_NAME} {__version__} settings")
        self.resize(px(820), px(660))
        self.tab = "general"
        self.steps_open = self.speech_open = self.obs_open = False
        self.running_scale = self.settings.scale  # what the windows were made with

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        middle = QHBoxLayout()
        middle.setSpacing(0)
        middle.addWidget(self._make_side())
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        middle.addWidget(self.scroll, 1)
        layout.addLayout(middle, 1)
        layout.addWidget(rule())
        foot = QHBoxLayout()
        foot.setContentsMargins(px(18), px(8), px(18), px(8))
        words = QVBoxLayout()
        words.setSpacing(0)
        self.status = label(SAVED, "small")
        words.addWidget(self.status)
        words.addWidget(
            label("This product isn't affiliated with or endorsed by Grinding Gear Games in any way.", "small")
        )
        foot.addLayout(words, 1)
        foot.addWidget(button("Reset this tab", self.reset))
        layout.addLayout(foot)
        self.quiet = QTimer(self, singleShot=True, interval=6000)
        self.quiet.timeout.connect(lambda: self._show_status(SAVED, "small"))
        self._later = QTimer(self, singleShot=True, interval=0)
        self._later.timeout.connect(self.draw)
        self.draw()

    def _make_side(self) -> QWidget:
        side = QFrame()
        side.setObjectName("item")
        side.setFixedWidth(px(180))
        column = QVBoxLayout(side)
        column.setContentsMargins(0, px(10), 0, px(10))
        column.setSpacing(0)
        self.tabs = QButtonGroup(self)
        for index, (key, (title, _)) in enumerate(TABS.items()):
            if key == GUIDES[0]:
                heading = label("Guides", "small")
                heading.setContentsMargins(px(18), px(14), 0, px(4))
                column.addWidget(heading)
            tab = button(title, lambda key=key: self.show_tab(key), "side")
            tab.setCheckable(True)
            self.tabs.addButton(tab, index)
            column.addWidget(tab)
        column.addStretch(1)
        return side

    # ------------------------------------------------------- behavior

    def show_tab(self, key: str) -> None:
        if key != self.tab:
            self.tab = key
            self.scroll.verticalScrollBar().setValue(0)
        self.redraw()

    def redraw(self) -> None:
        self._later.start()

    def say(self, text: str, role: str = "warning") -> None:
        self._show_status(text or SAVED, role if text else "small")
        self.quiet.start()

    def _show_status(self, text: str, role: str) -> None:
        self.status.setProperty("role", role)
        self.status.style().polish(self.status)
        self.status.setText(text)

    def reset(self) -> None:
        """Put this tab back to how it started."""
        fresh = Settings()
        title, names = TABS[self.tab]
        for name in names:
            value = getattr(fresh, name)
            if name in HOTKEYS:
                self.app.change_hotkey(name, value)
            elif name == "commands":
                self.app.reset_commands(value)
            elif getattr(self.settings, name) != value:
                self.app.set(name, value)
        self.say(f"{title} is back to its starting settings.", "good")
        self.redraw()

    # -------------------------------------------------------- drawing

    def draw(self) -> None:
        self.tabs.button(list(TABS).index(self.tab)).setChecked(True)
        place = self.scroll.verticalScrollBar().value()
        page = QWidget()
        self.column = QVBoxLayout(page)
        self.column.setContentsMargins(px(22), px(12), px(20), px(18))
        self.column.setSpacing(px(9))
        getattr(self, f"_draw_{self.tab}")()
        self.column.addStretch(1)
        self.scroll.setWidget(page)
        self.scroll.verticalScrollBar().setValue(place)

    def _heading(self, text: str) -> None:
        if self.column.count():
            self.column.addSpacing(px(8))
        self.column.addWidget(label(text, "strong"))

    def _row(self, title: str, detail: str, tool: QWidget, role: str = "small") -> QLabel:
        self.column.addWidget(rule())
        row = QHBoxLayout()
        row.setSpacing(px(20))
        words = QVBoxLayout()
        words.setSpacing(0)
        words.addWidget(label(title))
        small = label(detail, role)
        if detail:
            words.addWidget(small)
        row.addLayout(words, 1)
        if not isinstance(tool, Switch):
            tool.setFixedWidth(px(TOOL_WIDTH))
        row.addWidget(tool, 0, Qt.AlignmentFlag.AlignVCenter)
        self.column.addLayout(row)
        return small

    def _switch(self, title: str, detail: str, name: str) -> None:
        self._row(title, detail, Switch(title, getattr(self.settings, name), lambda on: self._change(name, on)))

    def _change(self, name: str, value) -> None:
        self.app.set(name, value)
        if self.tab == "ritual":
            self.preview.update()
        elif name in ("level_on", "exp_hints", "stream_window"):
            self.redraw()

    def _hotkey(self, name: str, detail: str) -> None:
        key = KeyButton(HOTKEYS[name], getattr(self.settings, name))

        def pressed(text: str) -> None:
            problem = self.app.change_hotkey(name, text)
            self.say(problem or f"{HOTKEYS[name]} is now {text}.", "warning" if problem else "good")
            if not problem:
                key.show_keys(text)

        key.pressed_keys.connect(pressed)
        self._row(HOTKEYS[name], detail, key)

    def leagues_changed(self) -> None:
        if not self.isVisible() or self.tab != "general" or self.league.hasFocus() or self.league.view().isVisible():
            return  # it's filled each time the tab is drawn
        names = self.app.leagues()
        if [self.league.itemText(row) for row in range(self.league.count())] != names:
            self.league.clear()
            self.league.addItems(names)
        if self.league.currentText() != self.settings.league:
            self.league.setCurrentText(self.settings.league)

    def update_changed(self) -> None:
        if self.isVisible() and self.tab == "general":
            self._show_update()

    def _show_update(self) -> None:
        updater = self.app.updater
        state = updater.state
        detail = {
            updates.OFF: "This copy doesn't update itself. The installed one does",
            updates.IDLE: "This is the newest version" if updater.checked else "Looking for a newer one",
            updates.FOUND: f"Version {updater.version} is out. Updating restarts the app",
            updates.LOADING: f"Getting version {updater.version}: {updater.percent}%",
            updates.READY: "Restarting",
        }[state]
        self.update_detail.setText(updater.problem or detail)
        self.update_button.setText({updates.OFF: "Open the download page", updates.IDLE: "Check now"}.get(state, "Update"))
        self.update_button.setEnabled(state not in (updates.LOADING, updates.READY))

    def _update(self) -> None:
        updater = self.app.updater
        if updater.state == updates.OFF:
            QDesktopServices.openUrl(QUrl(updater.page))
        elif updater.state == updates.FOUND:
            self.app.install_update()
        else:
            updater.checked, updater.problem = False, ""
            updater.check_now()
        self._show_update()

    def _draw_general(self) -> None:
        self.update_button = button("", self._update)
        self.update_detail = self._row(f"Version {__version__}", " ", self.update_button)
        self._show_update()

        self.league = league = QComboBox()
        league.setEditable(True)
        league.addItems(self.app.leagues())
        league.setCurrentText(self.settings.league)
        league.setAccessibleName("League")
        league.activated.connect(lambda _index: self.app.set("league", league.currentText().strip()))
        league.lineEdit().editingFinished.connect(lambda: self.app.set("league", league.currentText().strip()))
        self._row("League", "Used for prices and trade searches. New leagues show up by themselves", league)

        size = QWidget()
        line = QHBoxLayout(size)
        line.setContentsMargins(0, 0, 0, 0)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(12, 30)  # in steps of 5%
        slider.setValue(round(self.settings.scale / 5))
        slider.setAccessibleName("Text and window size")
        shown = label(f"{slider.value() * 5}%", "strong", wrap=False)
        shown.setFixedWidth(px(48))
        line.addWidget(slider, 1)
        line.addWidget(shown)
        slider.valueChanged.connect(lambda value: shown.setText(f"{value * 5}%"))
        slider.valueChanged.connect(lambda value: self._resize(value * 5))
        waiting = self.settings.scale != self.running_scale
        self._row("Text and window size",
                  "Restart the app to use the new size" if waiting else "For every window of the app",
                  size, "warning" if waiting else "small")  # fmt: skip
        self.restart = button("Restart now", self.app.restart, "search")
        self.restart.setProperty("due", True)
        self.restart.setVisible(waiting)
        self.column.addWidget(self.restart, 0, Qt.AlignmentFlag.AlignRight)

        self._heading("Streaming")
        self._switch("Show on streams and in screenshots", "When you share your whole screen. Turn it off so only you "
                     "see the app", "on_stream")  # fmt: skip
        self._switch("Overlay window for OBS", "Adds a see-through window that OBS can show on top of your game",
                     "stream_window")  # fmt: skip
        if self.settings.stream_window:
            self._draw_obs()

        self._heading("Hotkeys")
        self._hotkey("hotkey", "The item under the mouse, or the open Ritual window")
        self._hotkey("guide_key", "")
        self._hotkey("craft_key", "Work in progress. Reads the item under the mouse, if there is one")
        self._hotkey("next_key", "For the leveling guide and the Ritual checklist")
        self._hotkey("back_key", "Takes back the last tick or skip, for the same two")
        self._hotkey("skip_key", "For steps you won't do in the leveling guide, such as the trials")
        self._draw_commands()
        self._heading("Trade site")
        self._row("Your account", "A separate sign-in from your browser", button("Sign in", self.app.open_sign_in))

    def _draw_obs(self) -> None:
        self._row("Set it up in OBS", "Once. After that it's always there",
                  button("Hide the steps" if self.obs_open else "Show the steps", self.toggle_obs))  # fmt: skip
        if self.obs_open:
            for count, text in enumerate(OBS_STEPS, 1):
                line = QHBoxLayout()
                line.setSpacing(px(10))
                line.addWidget(label(str(count), "gold", wrap=False), 0, Qt.AlignmentFlag.AlignTop)
                line.addWidget(rich(text), 1)
                self.column.addLayout(line)
        self._choice("Background", "Change this only if you can't see the game through it in OBS", "stream_solid",
                     {False: "See-through", True: "Green, for a Color Key"})  # fmt: skip

    def _draw_commands(self) -> None:
        self._heading("Chat commands")
        self.column.addWidget(label("Press a key in the game to type a command in its chat and send it.", "small"))
        for index, (keys, command) in enumerate(self.settings.commands):
            self.column.addWidget(rule())
            row = QHBoxLayout()
            row.setSpacing(px(10))
            choice = QComboBox()
            choice.setEditable(True)
            choice.setAccessibleName(f"Command for {keys}")
            choice.addItems(COMMANDS)
            choice.setCurrentText(command)
            key = KeyButton(f"Key for {command}", keys)
            key.setFixedWidth(px(150))
            choice.activated.connect(lambda _n, i=index, box=choice: self._command(i, None, box.currentText()))
            choice.lineEdit().editingFinished.connect(
                lambda i=index, box=choice: self._command(i, None, box.currentText())
            )
            key.pressed_keys.connect(lambda text, i=index: self._command(i, text, None))
            remove = button("\u00d7", lambda i=index: self._remove_command(i), "remove")
            remove.setAccessibleName(f"Remove {command}")
            row.addWidget(key)
            row.addWidget(choice, 1)
            row.addWidget(remove)
            self.column.addLayout(row)
        self.column.addWidget(button("Add a command", self._add_command), 0, Qt.AlignmentFlag.AlignLeft)

    def _command(self, index: int, key: str | None, command: str | None) -> None:
        if index >= len(self.settings.commands):
            return  # it was just removed
        old_key, old_command = self.settings.commands[index]
        key, command = key or old_key, (command if command is not None else old_command).strip()
        if [key, command] == [old_key, old_command]:
            return
        problem = self.app.change_command(index, key, command)
        self.say(problem or f"{key} now sends {command}.", "warning" if problem else "good")
        self.redraw()

    def _add_command(self) -> None:
        rows = self.settings.commands
        used = {command for _key, command in rows}
        command = next((command for command in COMMANDS if command not in used), COMMANDS[0])
        problem = ""
        for number in range(5, 13):
            problem = self.app.change_command(len(rows), f"F{number}", command)
            if not problem:
                self.say(f"F{number} now sends {command}. Click either one to change it.", "good")
                self.redraw()
                return
        self.say("F5 to F12 are all in use. Remove a command first.")

    def _remove_command(self, index: int) -> None:
        self.app.remove_command(index)
        self.redraw()

    def _resize(self, scale: int) -> None:
        self.app.set("scale", scale)
        self.restart.setVisible(scale != self.running_scale)

    def _draw_price(self) -> None:
        listing = QComboBox()
        listing.setAccessibleName("Listings")
        for text, value in LISTING_TYPES.items():
            listing.addItem(text, value)
        listing.setCurrentIndex(max(0, listing.findData(self.settings.listing)))
        listing.currentIndexChanged.connect(lambda: self.app.set("listing", listing.currentData()))
        self._row("Listings", "Which sellers to show", listing)
        percent = Stepper("how much worse a roll may be", 0, 50, self.settings.percent, "%")
        percent.changed.connect(lambda value: self.app.set("percent", value))
        self._row("Allow worse rolls", "How far below your item a listing may be", self._left(percent))

        self._heading("Learning")
        lessons = len(self.app.lessons.events)
        show = button("Show", self.show_lessons)
        show.setEnabled(bool(lessons))
        self._row("What it has learned", f"{lessons} lessons from your searches and prices" if lessons else
                  "Nothing yet, so it uses the starting builds", show)  # fmt: skip
        self.column.addWidget(rule())
        self.column.addWidget(label("Paste items copied from the game or the trade site:"))
        self.text = QPlainTextEdit()
        self.text.setMinimumHeight(px(110))
        self.column.addWidget(self.text)
        actions = QHBoxLayout()
        actions.addWidget(button("Learn from prices", self.learn_from_text))
        actions.addWidget(button("Check this item", self.check_pasted))
        actions.addStretch(1)
        self.column.addLayout(actions)

    @staticmethod
    def _left(tool: QWidget) -> QWidget:
        tool.layout().addStretch(1)
        return tool

    def _choice(self, title: str, detail: str, name: str, options: dict) -> None:
        box = QComboBox()
        box.setAccessibleName(title)
        for value, text in options.items():
            box.addItem(text, value)
        box.setCurrentIndex(max(0, box.findData(getattr(self.settings, name))))
        box.currentIndexChanged.connect(lambda: self._change(name, box.currentData()))
        self._row(title, detail, box)

    def _draw_leveling(self) -> None:
        guide = self.app.leveling
        self._switch("Enable leveling guide", "Shows the steps for each zone on the game, and goes away once you "
                     "reach maps. It reads the game's own log file to know where you are", "level_on")  # fmt: skip
        if not self.settings.level_on:
            return
        if guide.problem:
            self.column.addWidget(label(guide.problem, "warning"))
        self._choice("Steps to show", "", "level_all", {False: "The next 3", True: "The whole zone"})
        self._switch("League steps", "Varric and his supplies this league", "level_league")
        self._switch("What to look for", "How to find the way in some zones", "level_cues")
        self._choice("Warn me when I leave a zone without", "Shows a warning over the game a minute after you leave",
                     "level_warn", WARN_ABOUT)  # fmt: skip
        self._switch("Read-only overlay", "Clicks go through to the game. Turn it off to tick steps with the mouse "
                     "and to drag it", "level_read_only")  # fmt: skip
        name = guide.journal.current or "your new character"
        self._row("Alt leveling", f"For {name}. Permanent rewards always stay required",
                  Switch("Alt leveling", guide.run.alt, lambda on: guide.set_alt(guide.run, on)))  # fmt: skip
        self._choice("Steps an alt doesn't need", "Used while Alt leveling is on", "level_extra", EXTRAS)
        self._row("NPC speech", "Lets it tick conversations too. The game only logs speech if its own option to "
                  "output dialogue to chat is on", button("Hide" if self.speech_open else "How to turn it on",
                                                          self.toggle_speech))  # fmt: skip
        if self.speech_open:
            self.column.addWidget(label(
                "Look in the game's options for the setting that outputs dialogue to chat, and turn it on. What NPCs "
                "say will also show in your chat window. The app only reads the log and never changes this for you.",
                "muted",
            ))  # fmt: skip
        self._row("Start over", f"Clears the ticks for {name}. A new character starts from the beginning by itself",
                  button("Start over", self.start_leveling_over))  # fmt: skip

    def _draw_ritual(self) -> None:
        self._heading("Reward prices")
        self.preview = RewardPreview(self.app)
        self.column.addWidget(self.preview)
        self.column.addWidget(label("Example rewards. Gold is the best one, and red is worth your minimum. A jackpot glows and moves.", "small"))
        least = QWidget()
        line = QHBoxLayout(least)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(px(6))
        amount = Stepper("lowest worth", 0, 9999, round(self.settings.ritual_min))
        amount.changed.connect(lambda value: self._change("ritual_min", float(value)))
        unit = QComboBox()
        unit.setAccessibleName("Currency of the lowest worth")
        for name in ("exalted", "chaos", "divine"):
            unit.addItem(name, name)
        unit.setCurrentIndex(max(0, unit.findData(self.settings.ritual_unit)))
        unit.currentIndexChanged.connect(lambda: self._change("ritual_unit", unit.currentData()))
        unit.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        line.addWidget(amount)
        line.addWidget(unit, 1)
        self._row("Frame rewards worth at least", "", least)
        jackpot = Stepper("jackpot from", 0, 999, self.settings.ritual_jackpot, "divine")
        jackpot.changed.connect(lambda value: self._change("ritual_jackpot", value))
        self._row("Jackpot border from", "Headhunter and Mageblood always get it. 0 turns it off", jackpot)
        self._switch("Skip rewards my item filter dims", "", "skip_filtered")
        self._switch("Price the new rewards after a reroll", "", "rescan")
        self._switch("Keep a Price rewards button over the game", f"{self.settings.hotkey} does the same", "keep_button")

        self._heading("Ritual checklist")
        self._switch("Read-only when pinned", "Clicks go through to the game", "pin_read_only")
        self._row("Start the Ritual guide over", "Clears your ticks and the map counter",
                  button("Start over", self.start_over))  # fmt: skip

        self._heading("In the game")
        self._row("Item filter in the Ritual window", "Dims the rewards your filter hides",
                  button("Hide the steps" if self.steps_open else "How to turn it on", self.toggle_steps))  # fmt: skip
        if self.steps_open:
            self.filter_help = FilterHelp()
            self.column.addWidget(self.filter_help)

    def _draw_expedition(self) -> None:
        self._switch("Show hints on Expedition islands", "A small window that opens when you enter a Grand Expedition "
                     "and goes away when you leave. It reads the game's own log file to know where you are",
                     "exp_hints")  # fmt: skip
        if not self.settings.exp_hints:
            return
        if self.app.islands.problem:
            self.column.addWidget(label(self.app.islands.problem, "warning"))
        self._heading("What the hints show")
        self._switch("What's special on this island", "", "exp_note")
        self._switch("Runes to pass on", "Only when farming Remnants", "exp_pass")
        self._switch("Lit runes to stop for", "", "exp_lit")
        self._choice("Only list lit runes that pay at least", "By the best reward you could pick, at today's prices",
                     "exp_min", MINIMUMS)  # fmt: skip
        self._switch("Runes my build can't do", "Tick them on the Runes tab of the guide", "exp_avoid")
        self._switch("What order to do things in", "", "exp_order")
        self._heading("Window")
        self._switch("Read-only", "Clicks go through to the game. Turn it off to drag the window somewhere else",
                     "exp_read_only")  # fmt: skip

    def _draw_breach(self) -> None:
        self._choice("I'm farming", "The guide shows the tablets, waystones and Atlas Master for it", "breach_farm",
                     {key: title for key, (title, _about) in FARMS.items()})  # fmt: skip
        self._choice("Only list Catalysts worth at least", "On the What to sell tab, at today's prices", "breach_min",
                     CHEAPEST)  # fmt: skip

    # --------------------------------------------------------- actions

    def toggle_steps(self) -> None:
        self.steps_open = not self.steps_open
        self.redraw()

    def toggle_obs(self) -> None:
        self.obs_open = not self.obs_open
        self.redraw()

    def toggle_speech(self) -> None:
        self.speech_open = not self.speech_open
        self.redraw()

    def start_leveling_over(self) -> None:
        name = self.app.leveling.journal.current or "your new character"
        if self._ask(f"Start the leveling guide over for {name}?",
                     "This clears its ticks and goes back to the first zone.", "Start over"):  # fmt: skip
            self.app.leveling.start_over()
            self.say(f"The leveling guide starts over for {name}.", "good")

    def _ask(self, title: str, text: str, yes: str) -> bool:
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(title)
        box.setInformativeText(text)
        go = box.addButton(yes, QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.exec()
        return box.clickedButton() is go

    def start_over(self) -> None:
        if self._ask("Start the Ritual guide over?",
                     "This clears your ticks and sets the map counter to 1. Your tablets stay.", "Start over"):  # fmt: skip
            self.app.guide_start_over()
            self.say("The Ritual guide starts over.", "good")

    def check_pasted(self) -> None:
        self.app.overlay.game_window = 0
        self.say(self.app.check_text(self.text.toPlainText()))

    def learn_from_text(self) -> None:
        learned = total = 0
        for part in split_items(self.text.toPlainText()):
            try:
                item = parse_item(part)
            except NotAnItem:
                continue
            total += 1
            learned += self.app.learn_price(item)
        if total:
            self.say(f"Learned from {learned} of {total} items. Only new rares with a price count.")
        else:
            self.say("Paste one or more items copied from the trade site first.")

    def show_lessons(self) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("What it has learned")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(self.app.lessons.summary())
        close = box.addButton("Close", QMessageBox.ButtonRole.RejectRole)
        forget = box.addButton("Forget everything", QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(close)
        box.exec()
        if box.clickedButton() is forget:
            self.app.lessons.forget()
            self.say("Forgotten. Suggestions are back to the starting builds.", "good")
            self.redraw()

    def sizeHint(self) -> QSize:
        return QSize(px(820), px(660))


def project_folder() -> Path:
    return Path(__file__).resolve().parent.parent
