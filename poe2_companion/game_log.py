"""Follows Path of Exile 2's own log file, Client.txt.

It only reads. GGG allows that as long as the player knows what the app does
with it, so nothing here runs unless the leveling guide or the Expedition hints
are on, and the app says so.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from pathlib import Path
from typing import Callable

from .leveling import Event, in_campaign
from .winhotkey import IS_WINDOWS, game_folder

log = logging.getLogger(__name__)
CHECK = 0.4  # seconds between looks at the file
LOOK = 5.0  # and between looks for the file
CHUNK = 4_000_000
SINCE = "2026/12/10"  # 1.0 changed the campaign, so older characters don't fit this guide

_LINE = re.compile(r"(\d{4}/\d\d/\d\d \d\d:\d\d:\d\d) \d+ [0-9a-f]+ \[(?:INFO|DEBUG) Client \d+\] (.+)")
_AREA = re.compile(r'Generating level (\d+) area "([^"]+)"')
_LEVEL = re.compile(r": (\S+) \([^)]+\) is now level (\d+)")
_NAME = re.compile(r": (\S+) has been slain")
_NEARBY = re.compile(r": (\S+) has (joined|left) the area")
_POINTS = re.compile(r": You have received \d+ Passive Skill Points?\.")
_SPEECH = re.compile(r"([^:#$&%@<\[\s][^:]{0,50}): .")


class Reader:
    """Turns lines into events."""

    def __init__(self):
        self.area = ""

    def read(self, line: str) -> Event | None:
        found = _LINE.match(line)
        if not found or found[1] < SINCE:
            return None
        text = found[2]
        kind, name, number = "", "", 0
        if match := _AREA.match(text):
            kind, name, number = "area", match[2], int(match[1])
            self.area = name
        elif text.startswith("[SCENE] Set Source [(unknown)]"):
            kind = "select"
        elif text.startswith(": "):
            if match := _LEVEL.match(text):
                kind, name, number = "level", match[1], int(match[2])
            elif match := _NAME.match(text):
                kind, name = "name", match[1]
            elif match := _NEARBY.match(text):
                kind, name = match[2], match[1]
            elif _POINTS.match(text):
                kind = "points"
        elif in_campaign(self.area) and (match := _SPEECH.match(text)):
            kind, name = "speech", match[1]
        if not kind:
            return None
        return Event(kind, time.mktime(time.strptime(found[1], "%Y/%m/%d %H:%M:%S")), name, number)


def _steam_folders() -> list[Path]:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            steam = Path(winreg.QueryValueEx(key, "SteamPath")[0])
    except OSError:
        return []
    found = [steam]
    try:
        text = (steam / "steamapps" / "libraryfolders.vdf").read_text("utf-8", "replace")
        found += [Path(path.replace("\\\\", "\\")) for path in re.findall(r'"path"\s+"([^"]+)"', text)]
    except OSError:
        pass
    return [folder / "steamapps" / "common" / "Path of Exile 2" for folder in found]


def find_log() -> Path | None:
    """The running game knows best where it lives."""
    if not IS_WINDOWS:
        return None
    running = game_folder()
    folders = [running] if running else []
    folders += _steam_folders()
    folders.append(Path(r"C:\Program Files (x86)\Grinding Gear Games\Path of Exile 2"))
    for folder in folders:
        path = folder / "logs" / "Client.txt"
        if path.is_file():
            return path
    return None


class LogReader(threading.Thread):
    """Hands over new events in batches, with how far it got.

    The first batches after a start hold everything that happened while the app
    was closed. Live says whether it has caught up. With a tail, it only starts that
    many bytes before the end.
    """

    def __init__(
        self,
        path: str,
        offset: int,
        news: Callable[[list[Event], str, int, bool], None],
        find: Callable[[], Path | None] = find_log,
        tail: int = 0,
    ):
        super().__init__(name="game log", daemon=True)
        self.path = Path(path) if path else None
        self.offset, self.news, self.find, self.tail = offset, news, find, tail
        self.reader = Reader()
        self.caught_up = False
        self._checked = not offset or bool(tail)
        self.problem = ""
        self._stopping = threading.Event()

    def stop(self) -> None:
        self._stopping.set()

    def run(self) -> None:
        while not self._stopping.wait(self.step()):
            pass

    def step(self) -> float:
        """Reads what's new. Returns how long to wait."""
        try:
            if self.path is None or not self.path.is_file():
                found = self.find()
                if found is None:
                    self.problem = "The game's log wasn't found. Start Path of Exile 2 and it will be."
                    return LOOK
                if found != self.path:
                    self.path = found
                    self.offset = max(0, found.stat().st_size - self.tail) if self.tail else 0
                    log.info("Reading the game's log")
            self.problem = ""
            more = self._read()
        except OSError as error:
            self.problem = f"The game's log couldn't be read: {error.strerror or error}"
            return LOOK
        if more:
            return 0
        if not self.caught_up:
            self.caught_up = True
            self.news([], str(self.path), self.offset, True)
        return CHECK

    def _ends_a_line(self) -> bool:
        """It always stops after a whole line, so anything else there is a different file."""
        with open(self.path, "rb") as file:
            file.seek(self.offset - 1)
            return file.read(1) == b"\n"

    def _read(self) -> bool:
        size = self.path.stat().st_size
        if size < self.offset or not self._checked and not self._ends_a_line():
            self.offset = 0  # the game started a new file
        self._checked = True
        if size == self.offset:
            return False
        with open(self.path, "rb") as file:
            file.seek(self.offset)
            data = file.read(CHUNK)
        end = data.rfind(b"\n") + 1  # the last line may still be on its way
        if not end:
            return False
        self.offset += end
        lines = data[:end].decode("utf-8", "replace").splitlines()
        events = [event for event in map(self.reader.read, lines) if event]
        live = self.caught_up
        if events:
            self.news(events, str(self.path), self.offset, live)
        return self.offset < size
