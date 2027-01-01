"""Runs the crafting solver beside the app, so the app never waits for it."""

from __future__ import annotations

import json
import logging
from typing import Callable

from PySide6.QtCore import QObject, QProcess

from . import crafting

log = logging.getLogger(__name__)
Then = Callable[[dict], None]


class CraftEngine(QObject):
    """Takes requests and calls back with each answer. solver/README.md lists them."""

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.process: QProcess | None = None
        self._waiting: dict[int, Then] = {}
        self._number = 0
        self._solved: dict | None = None  # the last craft that worked out, to go back to after a crash

    def ask(self, then: Then, **request) -> None:
        self._number += 1
        number = self._number
        if request["cmd"] == "solve":
            self.forget()

            def solved(answer: dict, then: Then = then) -> None:
                if answer["ok"]:
                    self._solved = request
                then(answer)

            self._waiting[number] = solved
        else:
            self._waiting[number] = then
        if not self._start():
            self._stopped("The crafting solver is missing. From the source, tools/build_solver.py builds it.")
            return
        self._write(request | {"id": number})

    def forget(self) -> None:
        """Answers that are still to come don't matter any more."""
        self._waiting.clear()

    def stop(self) -> None:
        self.forget()
        process, self.process = self.process, None
        if process is not None:
            process.blockSignals(True)
            process.kill()
            process.waitForFinished(2000)
            process.deleteLater()

    def _start(self) -> bool:
        if self.process is not None:
            return True
        if not crafting.ENGINE.exists():
            return False
        self.process = QProcess(self)
        # Started in its data folder, so a folder name with special letters can't trip it
        self.process.setWorkingDirectory(str(crafting.DATA.parent))
        self.process.readyReadStandardOutput.connect(self._read)
        self.process.finished.connect(self._ended)
        self.process.errorOccurred.connect(self._failed)
        self.process.start(str(crafting.ENGINE), [crafting.DATA.name])
        if self._solved:
            self._write(self._solved | {"id": 0, "runs": 1})
        return True

    def _write(self, request: dict) -> None:
        self.process.write(json.dumps(request).encode() + b"\n")

    def _read(self) -> None:
        while self.process is not None and self.process.canReadLine():
            line = bytes(self.process.readLine()).decode("utf-8")
            try:
                answer = json.loads(line)
            except ValueError:
                log.warning("The crafting solver said something odd: %.200s", line)
                continue
            then = self._waiting.pop(answer.get("id", 0), None)
            if then is not None:
                then(answer)

    def _failed(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            log.warning("The crafting solver didn't start: %s", self.process.errorString())
            self._ended()

    def _ended(self, *_) -> None:
        if self.process is None:
            return
        log.warning("The crafting solver stopped with code %s", self.process.exitCode())
        self.process.deleteLater()
        self.process = None
        self._stopped("The crafting solver stopped. Try again.")

    def _stopped(self, why: str) -> None:
        waiting, self._waiting = self._waiting, {}
        for then in waiting.values():
            then({"ok": False, "error": why})
