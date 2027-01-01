"""Builds the crafting solver (C++, in solver/) into poe2_companion/bin.

Uses CMake and a C++20 compiler if they're there. Without them it downloads a compiler into the
build folder (Zig, from pypi.org), so there's nothing to install. --if-needed skips it when the
solver is there and its source hasn't changed since.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
SOURCE = PROJECT / "solver"
BUILD = PROJECT / "build"
NAME = "craft.exe" if os.name == "nt" else "craft"
MADE = PROJECT / "poe2_companion" / "bin" / NAME
ZIG = "ziglang==0.17.1"


def is_new() -> bool:
    parts = [path for path in SOURCE.iterdir() if path.suffix in (".h", ".cpp", ".txt")]
    return MADE.exists() and MADE.stat().st_mtime >= max(path.stat().st_mtime for path in parts)


def with_cmake() -> Path | None:
    if not shutil.which("cmake"):
        return None
    work = BUILD / "solver"
    try:
        subprocess.run(["cmake", "-S", str(SOURCE), "-B", str(work)], check=True)
        subprocess.run(["cmake", "--build", str(work), "--config", "Release"], check=True)
    except subprocess.CalledProcessError:
        return None
    return next(path for path in (work / "Release" / NAME, work / NAME) if path.exists())


def with_zig() -> Path:
    folder = BUILD / "zig"
    if not (folder / "ziglang").exists():
        print("Getting a C++ compiler for the crafting solver. This happens once and takes a few minutes.", flush=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-q", "--target", str(folder), ZIG], check=True)
    print("Building the crafting solver", flush=True)
    made = BUILD / NAME
    places = {"PYTHONPATH": str(folder), "ZIG_GLOBAL_CACHE_DIR": str(BUILD / "zig-cache"), "ZIG_LOCAL_CACHE_DIR": str(BUILD / "zig-cache")}
    target = ["-target", "x86_64-windows-gnu"] if os.name == "nt" else []
    subprocess.run([sys.executable, "-m", "ziglang", "c++", *target, "-std=c++20", "-O3", "-march=x86_64_v3", "-ffast-math", "-DNDEBUG",
                    str(SOURCE / "main.cpp"), "-o", str(made)], check=True, env=os.environ | places)  # fmt: skip
    return made


def put(made: Path) -> None:
    """Windows can't replace a program that's running, but it can rename it."""
    MADE.parent.mkdir(exist_ok=True)
    old = MADE.with_name("old-" + NAME)
    try:
        old.unlink(missing_ok=True)
        if MADE.exists():
            MADE.rename(old)
    except OSError:
        pass
    shutil.copyfile(made, MADE)
    MADE.chmod(0o755)
    try:
        old.unlink(missing_ok=True)
    except OSError:
        pass  # the next build removes it


def main() -> int:
    if "--if-needed" in sys.argv[1:] and is_new():
        return 0
    made = None if "--zig" in sys.argv[1:] else with_cmake()
    put(made or with_zig())
    print(f"Built {MADE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
