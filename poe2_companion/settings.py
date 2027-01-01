"""User settings, stored as one small JSON file."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path


def app_dir() -> Path:
    root = os.environ.get("LOCALAPPDATA")
    return (Path(root) if root else Path.home() / ".local" / "share") / "poe2-companion"


def is_built() -> bool:
    """Running as the finished program, not from its source with Python."""
    return bool(getattr(sys, "frozen", False))


def log_dir() -> Path:
    return app_dir() / "logs" if is_built() else Path(__file__).resolve().parent.parent / "logs"


@dataclass
class Settings:
    league: str = "Conquerors of Wraeclast"
    listing: str = "securable"
    hotkey: str = "Ctrl+D"
    percent: int = 10  # how much worse than your item a listing may be
    price_currency: str = ""  # what a buyout price is given in, by the trade site's name for it
    real_values: bool = True  # write what each listing's price is worth beside it
    scale: int = 80  # size of text and windows, in percent
    on_stream: bool = True  # include the app in streams, recordings and screenshots
    stream_window: bool = False  # a window for OBS with a copy of the overlay
    stream_solid: bool = False  # on green instead of see-through
    keep_button: bool = False  # always show a button that prices Ritual rewards
    skip_filtered: bool = True  # no prices on rewards the item filter dims
    rescan: bool = True  # price rewards when they are rerolled
    reroll_wait: int = 1000  # ms from letting go of the button, raised when that's too soon
    ritual_x: float = -12.4  # where the rewards last were, in cells from the middle
    ritual_y: float = 5.0  # and from the top
    ritual_min: float = 5.0  # rewards worth less get no frame
    ritual_unit: str = "exalted"
    ritual_jackpot: int = 50  # divines from which a reward gets the moving border, or 0 for never
    scan_x: float = 0.53  # the button's place, as a share of the game's size
    scan_y: float = 0.955
    guide_key: str = "Ctrl+G"  # opens the guides
    next_key: str = "Ctrl+N"  # ticks the next step of the pinned checklist
    back_key: str = "Ctrl+M"  # takes back the last tick
    skip_key: str = "Ctrl+B"  # passes over a step without ticking it
    craft_key: str = "Ctrl+T"  # opens the crafting window
    pin_read_only: bool = True  # clicks go through the pinned checklist to the game
    pin_x: float = 0.006  # its place, as a share of the game's size
    pin_y: float = 0.13
    commands: list = field(default_factory=lambda: [["F5", "/hideout"]])  # key, chat command
    level_on: bool = False  # the leveling guide, which reads the game's log
    level_all: bool = False  # the whole zone instead of the next steps
    level_league: bool = True  # steps that only this league has
    level_cues: bool = True  # how to find the way
    level_warn: str = "permanent"  # what to warn about after leaving a zone: permanent, any or none
    level_extra: str = "hide"  # steps an alt doesn't need: hide or color
    level_read_only: bool = True
    level_x: float = 0.006
    level_y: float = 0.13
    exp_hints: bool = True  # on Grand Expedition islands, from the game's log
    exp_farm: str = "remnants"  # or chests
    exp_avoid_runes: list = field(default_factory=list)  # the ones this build can't do
    exp_note: bool = True  # what the hints show
    exp_pass: bool = True
    exp_lit: bool = True
    exp_min: float = 1.0  # divines. Lit runes that pay less aren't listed
    exp_avoid: bool = True
    exp_order: bool = True
    exp_read_only: bool = True
    exp_x: float = 0.006
    exp_y: float = 0.13
    breach_farm: str = "cities"  # or maps or hives
    breach_min: float = 1.0  # chaos. Catalysts worth less aren't listed
    stash_tier: int = 15  # the lowest to look for in the stash, and the least of each bonus
    stash_pack: int = 20
    stash_effect: int = 25
    stash_rarity: int = 25
    log_told: bool = False  # said once that the hints read the game's log
    version: int = 3

    @classmethod
    def load(cls, path: Path | None = None) -> Settings:
        settings = cls()
        try:
            saved = json.loads((path or app_dir() / "settings.json").read_text("utf-8"))
        except (OSError, ValueError):
            return settings
        if isinstance(saved, dict):
            for option in fields(cls):
                value = saved.get(option.name)
                if type(value) is type(getattr(settings, option.name)):
                    setattr(settings, option.name, value)
            settings.commands = [
                row for row in settings.commands
                if isinstance(row, list) and len(row) == 2 and all(isinstance(part, str) for part in row)
            ]  # fmt: skip
            settings.exp_avoid_runes = [rune for rune in settings.exp_avoid_runes if isinstance(rune, str)]
            # Two hotkeys used to come with Alt. A key chosen later on stays.
            before = saved.get("version", 1)
            if before < 2 and settings.hotkey == "Alt+D":
                settings.hotkey = "Ctrl+D"
            if before < 3 and settings.next_key == "Alt+N":
                settings.next_key = "Ctrl+N"
            keys = ("hotkey", "guide_key", "craft_key", "next_key", "back_key", "skip_key")
            for new in {"back_key", "skip_key"} - saved.keys():  # the player may use those keys already
                used = {getattr(settings, name).lower() for name in keys if name != new}
                used |= {key.lower() for key, _ in settings.commands}
                free = (key for key in (getattr(cls, new), "Ctrl+J", "Ctrl+K", "Ctrl+U") if key.lower() not in used)
                setattr(settings, new, next(free, getattr(cls, new)))
            settings.version = cls.version
        return settings

    def save(self, path: Path | None = None) -> None:
        path = path or app_dir() / "settings.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), "utf-8")
