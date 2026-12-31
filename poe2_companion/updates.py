"""Looks for new versions on GitHub. Nothing is downloaded or installed until the user asks.

Only the installed app can update itself. Velopack replaces its files after it quits,
and downloads only what changed.
"""

from __future__ import annotations

import logging
import threading
from typing import Callable

from . import __version__

log = logging.getLogger(__name__)
REPOSITORY = "https://github.com/CarlosAFernandez89/crimson-poe2-companion"
EVERY = 30 * 60  # seconds between looks
OFF, IDLE, FOUND, LOADING, READY = "off", "idle", "found", "loading", "ready"


def github_manager():
    """Raises when this copy wasn't installed, such as one run from its source."""
    import velopack

    return velopack.UpdateManager(velopack.GithubSource(REPOSITORY))


class Updater(threading.Thread):
    """Everything that waits for the network happens in this thread."""

    def __init__(self, changed: Callable[[], None], make: Callable[[], object] = github_manager):
        super().__init__(name="updates", daemon=True)
        self.changed, self.make = changed, make
        self.manager = None
        self.info = None
        self.state = IDLE
        self.version = ""  # the new one
        self.percent = 0
        self.problem = ""
        self.checked = False  # at least one look worked
        self.wanted = False  # the user asked for the update
        self.wake = threading.Event()
        self.stopping = False

    # ----------------------------------------------- from the windows

    def check_now(self) -> None:
        self.wake.set()

    def install(self) -> None:
        """Download it. The state becomes READY once the app should quit."""
        if self.state == FOUND:
            self.wanted = True
            self.state, self.percent, self.problem = LOADING, 0, ""
            self.wake.set()

    def stop(self) -> None:
        self.stopping = True
        self.wake.set()

    @property
    def page(self) -> str:
        return f"{REPOSITORY}/releases" + (f"/tag/v{self.version}" if self.version else "/latest")

    # ------------------------------------------------- in this thread

    def run(self) -> None:
        try:
            self.manager = self.make()
        except Exception as error:  # whatever it is, the app works without updates
            log.info("This copy doesn't update itself: %s", error)
            self.state = OFF
            self.changed()
            return
        while not self.stopping:
            self.wake.clear()
            self.step()
            self.wake.wait(EVERY)

    def step(self) -> None:
        self.load() if self.wanted else self.look()
        self.changed()

    def look(self) -> None:
        try:
            info = self.manager.check_for_updates()
        except Exception as error:
            log.warning("Couldn't look for updates: %s", error)
            self.problem = "Couldn't reach GitHub. It tries again by itself."
            return
        self.problem, self.checked = "", True
        if info is None:
            self.info, self.version = None, ""
            self.state = IDLE
            return
        version = info.TargetFullRelease.Version
        if version != self.version:
            log.info("Version %s is out, this is %s", version, __version__)
        self.info, self.version, self.state = info, version, FOUND

    def load(self) -> None:
        self.wanted = False
        try:
            self.manager.download_updates(self.info, self._progress)
            self.manager.wait_exit_then_apply_updates(self.info, silent=False, restart=True)
        except Exception as error:
            log.warning("Couldn't update to %s: %s", self.version, error)
            self.state, self.problem = FOUND, "The update didn't download. Try again."
            return
        log.info("Quitting to install %s", self.version)
        self.state = READY

    def _progress(self, percent: int) -> None:
        if percent != self.percent:
            self.percent = percent
            self.changed()
