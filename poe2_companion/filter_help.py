"""Shows how to make the game use your item filter in the Ritual window.

The game has no option for it, only a line in its settings file. The app never
touches that file itself. The button runs scripts/ritual-filter.ps1, a small
Windows script, and only after a warning.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from PySide6.QtCore import QProcess, QStandardPaths, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMessageBox, QVBoxLayout

from .widgets import button, label, px

log = logging.getLogger(__name__)
SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "ritual-filter.ps1"
WARNING = (
    "Grinding Gear Games' rules for tools forbid programs that interact with the game's files, "
    "and say an account can be closed for it. They don't say whether this settings file counts.\n\n"
    "If you go on, a small Windows script changes one line in that file, "
    "apply_item_filter_to_ritual, to true. It keeps a copy of the old file next to it. "
    "Changing it by hand avoids the question."
)


def game_folder() -> Path:
    documents = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    return Path(documents) / "My Games" / "Path of Exile 2"


def powershell() -> str:
    usual = Path(os.environ.get("SystemRoot", r"C:\Windows"), "System32/WindowsPowerShell/v1.0/powershell.exe")
    return str(usual) if usual.exists() else "powershell"


class FilterHelp(QFrame):
    """The steps, for inside the settings."""

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        self.process: QProcess | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(px(14), px(10), px(14), px(12))
        layout.setSpacing(px(8))
        for number, step in enumerate((
            "Close Path of Exile 2. Otherwise it can undo the change when it closes.",
            "Choose Open the folder, then open poe2_production_Config.ini in Notepad.",
            "Find apply_item_filter_to_ritual=false and change false to true.",
            "Save the file and start the game.",
        ), 1):  # fmt: skip
            row = QHBoxLayout()
            row.setSpacing(px(8))
            count = label(f"{number}.", "muted", wrap=False)
            row.addWidget(count, 0, Qt.AlignmentFlag.AlignTop)
            text = label(step)
            text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            row.addWidget(text, 1, Qt.AlignmentFlag.AlignTop)
            layout.addLayout(row)
        self.result: QLabel = label("", "warning")
        self.result.hide()
        layout.addWidget(self.result)
        actions = QHBoxLayout()
        actions.addWidget(button("Open the folder", self.open_folder))
        self.change_button = button("Change it for me", self.change)
        actions.addWidget(self.change_button)
        actions.addStretch(1)
        layout.addLayout(actions)

    def say(self, text: str) -> None:
        self.result.setText(text)
        self.result.setVisible(bool(text))

    def open_folder(self) -> None:
        folder = game_folder()
        if not folder.is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
            self.say(f"The folder couldn't be opened. It should be at {folder}")

    def accept_risk(self) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Item filter in the Ritual window")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText("This could break Grinding Gear Games' rules")
        box.setInformativeText(WARNING)
        go = box.addButton("Accept the risk and change it", QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.exec()
        return box.clickedButton() is go

    def change(self) -> None:
        self.say("")
        if self.process is not None or not self.accept_risk():
            return
        self.change_button.setEnabled(False)
        self.process = QProcess(self)
        self.process.finished.connect(self._finished)
        self.process.errorOccurred.connect(self._failed)
        self.process.start(
            powershell(),
            ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT), "-Accepted"],
        )

    def _finished(self, code: int, _status) -> None:
        answer = bytes(self.process.readAllStandardOutput()).decode("utf-8", "replace").strip()
        log.info("The Ritual filter script ended with %s", code)
        self._done(answer or "Windows didn't let the script run. Change it by hand with the steps above.")

    def _failed(self, error) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self._done("Windows didn't let the script run. Change it by hand with the steps above.")

    def _done(self, text: str) -> None:
        self.process.deleteLater()
        self.process = None
        self.change_button.setEnabled(True)
        self.say(text)
