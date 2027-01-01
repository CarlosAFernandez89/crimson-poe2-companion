"""Builds the crafting solver (C++, in solver/) into poe2_companion/bin.

Needs CMake and a C++20 compiler. On Windows, Visual Studio's build tools have both.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
NAME = "craft.exe" if os.name == "nt" else "craft"


def main() -> int:
    work = PROJECT / "build" / "solver"
    subprocess.run(["cmake", "-S", str(PROJECT / "solver"), "-B", str(work)], check=True)
    subprocess.run(["cmake", "--build", str(work), "--config", "Release"], check=True)
    made = next(path for path in (work / "Release" / NAME, work / NAME) if path.exists())
    target = PROJECT / "poe2_companion" / "bin"
    target.mkdir(exist_ok=True)
    shutil.copy(made, target / NAME)
    print(f"Built {target / NAME}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
