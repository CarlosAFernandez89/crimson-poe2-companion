"""Makes the finished program in the dist folder. Run build.cmd instead of this."""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
NAME = "CrimsonPoE2Companion"
sys.path.insert(0, str(PROJECT))

VERSION_FILE = """VSVersionInfo(
  ffi=FixedFileInfo(filevers=({parts}, 0), prodvers=({parts}, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('FileDescription', '{title}'), StringStruct('ProductName', '{title}'),
      StringStruct('FileVersion', '{version}'), StringStruct('ProductVersion', '{version}'),
      StringStruct('OriginalFilename', '{name}.exe')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def close_running_copy() -> None:
    """Windows can't replace a program that's running."""
    from PySide6.QtCore import QCoreApplication

    from poe2_companion.app import close_other_copy

    app = QCoreApplication([])
    close_other_copy()
    del app
    time.sleep(2)  # until Windows has let go of its files


def trim(made: Path) -> None:
    """Leave out the web engine's other languages. The app is only in English."""
    for folder in made.rglob("translations"):
        for file in folder.rglob("*"):
            if file.is_file() and not file.stem.startswith(("en-US", "qtbase_en")):
                file.unlink()


def main() -> int:
    import PyInstaller.__main__

    from poe2_companion import APP_NAME, __version__

    work = PROJECT / "build"
    work.mkdir(exist_ok=True)
    subprocess.run([sys.executable, str(PROJECT / "tools" / "build_solver.py")], check=True)
    details = work / "version.txt"
    details.write_text(
        VERSION_FILE.format(parts=__version__.replace(".", ", "), version=__version__, title=APP_NAME, name=NAME),
        "utf-8",
    )
    close_running_copy()
    PyInstaller.__main__.run([
        str(PROJECT / "tools" / "start.py"),
        f"--name={NAME}",
        "--windowed",
        "--noconfirm",
        "--clean",
        "--log-level=WARN",
        f"--paths={PROJECT}",
        f"--icon={PROJECT / 'tools' / 'app.ico'}",
        f"--version-file={details}",
        f"--add-data={PROJECT / 'poe2_companion' / 'data'}{os.pathsep}poe2_companion/data",
        f"--add-data={PROJECT / 'poe2_companion' / 'bin'}{os.pathsep}poe2_companion/bin",
        f"--add-data={PROJECT / 'scripts'}{os.pathsep}scripts",
        "--collect-all=velopack",
        "--exclude-module=tkinter",
        f"--distpath={PROJECT / 'dist'}",
        f"--workpath={work}",
        f"--specpath={work}",
    ])  # fmt: skip
    made = PROJECT / "dist" / NAME
    trim(made)
    shutil.copy(PROJECT / "README.md", made)
    size = sum(file.stat().st_size for file in made.rglob("*") if file.is_file() and not file.is_symlink())
    print(f"\n{APP_NAME} {__version__} is ready in {made} ({size // 1_000_000} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
