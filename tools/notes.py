"""Prints what CHANGELOG.md says about the current version, for the release page."""

import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))


def notes(version: str) -> str:
    text = (PROJECT / "CHANGELOG.md").read_text("utf-8")
    _before, found, after = text.partition(f"\n## {version}\n")
    if not found:
        raise SystemExit(f"CHANGELOG.md has nothing about {version}")
    return after.partition("\n## ")[0].strip()


if __name__ == "__main__":
    from poe2_companion import __version__

    print(notes(__version__))
