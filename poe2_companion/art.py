"""The official item pictures, downloaded once and kept, for recognizing rewards."""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from pathlib import Path
from typing import Callable

import numpy as np
from PySide6.QtGui import QImage

from . import ritual, web
from .itemparser import DATA_DIR

log = logging.getLogger(__name__)
URL = "https://web.poecdn.com/gen/image/"
BATCH = 60
RETRY = 300
ORBS = {"divine": "Divine Orb", "chaos": "Chaos Orb", "exalted": "Exalted Orb"}


def to_pixels(image: QImage) -> np.ndarray:
    """height x width x 3, with transparent parts black."""
    image = image.convertToFormat(QImage.Format.Format_RGBA8888_Premultiplied)
    rows = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())
    return rows[:, : image.width() * 4].reshape(image.height(), image.width(), 4)[..., :3].copy()


def pad(pixels: np.ndarray, width: int, height: int) -> np.ndarray:
    """Add black edges until the picture has the shape of its width x height cells."""
    tall, wide = pixels.shape[:2]
    cell = max(wide / width, tall / height)
    full = np.zeros((max(tall, round(cell * height)), max(wide, round(cell * width)), 3), np.uint8)
    top, left = (full.shape[0] - tall) // 2, (full.shape[1] - wide) // 2
    full[top : top + tall, left : left + wide] = pixels
    return full


class ArtLibrary(threading.Thread):
    """Gets the pictures ready in the background, a batch at a time."""

    def __init__(
        self,
        folder: Path,
        updated: Callable[[], None],
        source: Path = DATA_DIR / "art.json",
        download: Callable[[dict[str, Path]], None] = web.fetch_files,
    ):
        super().__init__(name="art", daemon=True)
        self.folder, self.updated, self.source, self.download = Path(folder), updated, source, download
        self.art: dict[tuple[int, int], ritual.Art] = {}
        self.kinds: dict[tuple[str, ...], str] = {}
        self.orbs: dict[str, Path] = {}
        self.pictures: dict[str, Path] = {}  # by the item's name. The file may not be there yet
        self.done = self.total = 0
        self.ready = False
        self.stopping = threading.Event()

    @property
    def percent(self) -> int:
        return 100 * self.done // max(1, self.total)

    def stop(self) -> None:
        self.stopping.set()

    def run(self) -> None:
        while not self.stopping.is_set():
            try:
                if self.prepare():
                    return
            except Exception:
                log.warning("Couldn't get the item pictures ready", exc_info=True)
            self.stopping.wait(RETRY)

    def prepare(self) -> bool:
        """Returns whether everything is there."""
        text = self.source.read_bytes()
        rows = json.loads(text)
        files = {row[0]: self.folder / f"{hashlib.md5(row[0].encode()).hexdigest()}.png" for row in rows}
        for _url, _width, _height, kind, names in rows:
            self.kinds[tuple(names)] = kind
        self.pictures = {name: files[row[0]] for row in rows for name in row[4]}
        for orb, name in ORBS.items():
            self.orbs[orb] = next((files[row[0]] for row in rows if name in row[4]), Path())

        version = hashlib.md5(text + bytes([ritual.DETAIL])).hexdigest()
        saved = self.folder / "patterns.npz"
        if self._load(saved, version):
            return True

        missing = [(URL + url, path) for url, path in files.items() if not path.exists()]
        self.total, self.done = len(files), len(files) - len(missing)
        if missing:
            log.info("Downloading %s item pictures", len(missing))
        for start in range(0, len(missing), BATCH):
            if self.stopping.is_set():
                return False
            batch = dict(missing[start : start + BATCH])
            self.download(batch)
            got = sum(path.exists() for path in batch.values())
            if not got:
                log.warning("No item pictures arrived. Trying again in a few minutes")
                return False
            self.done += got
            self.updated()

        found: dict[tuple[int, int], list] = {}
        lost = 0
        for url, width, height, _kind, names in rows:
            image = QImage(str(files[url]))
            if image.isNull():
                files[url].unlink(missing_ok=True)  # damaged, so get it again next time
                lost += 1
                continue
            picture = ritual.Picture(pad(to_pixels(image), width, height))
            samples = picture.sample(
                0, 0, picture.width, picture.height, width * ritual.DETAIL, height * ritual.DETAIL
            )
            pattern, strength = ritual.describe(samples, width, height)
            found.setdefault((width, height), []).append((pattern, strength, names))
        self.art = {
            size: ritual.Art(
                np.stack([pattern for pattern, _, _ in known]),
                np.array([strength for _, strength, _ in known], np.float32),
                [tuple(names) for _, _, names in known],
            )
            for size, known in found.items()
        }
        self.ready = True
        size = sum(path.stat().st_size for path in files.values() if path.exists())
        log.info("Item pictures ready, %s missing, %.1f MB", lost, size / 1e6)
        self.updated()
        if lost > len(files) // 50:
            return False  # usable, but try for the rest
        self._save(saved, version)
        return True

    def _load(self, path: Path, version: str) -> bool:
        try:
            with np.load(path) as saved:
                if str(saved["version"]) != version:
                    return False
                names = json.loads(str(saved["names"]))
                self.art = {
                    tuple(map(int, size.split("x"))): ritual.Art(
                        saved[f"patterns {size}"].astype(np.float32),
                        saved[f"strengths {size}"],
                        [tuple(each) for each in known],
                    )
                    for size, known in names.items()
                }
        except (OSError, ValueError, KeyError, EOFError):
            return False
        except Exception:  # a damaged file can fail in many ways, and can be made again
            log.warning("The saved item pictures were damaged", exc_info=True)
            return False
        self.ready = True
        self.updated()
        return True

    def _save(self, path: Path, version: str) -> None:
        parts = {"version": np.array(version)}
        names = {}
        for (width, height), known in self.art.items():
            size = f"{width}x{height}"
            names[size] = known.names
            parts[f"patterns {size}"] = known.patterns.astype(np.float16)
            parts[f"strengths {size}"] = known.strengths
        parts["names"] = np.array(json.dumps(names))
        temp = path.with_name("patterns-new.npz")
        np.savez(temp, **parts)
        temp.replace(path)
