"""Downloads. Falls back to the curl that comes with Windows when Python can't connect."""

from __future__ import annotations

import gzip
import logging
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from . import __version__

log = logging.getLogger(__name__)
USER_AGENT = f"crimson-poe2-companion/{__version__} (personal use)"
_JSON = {"User-Agent": USER_AGENT, "Accept": "application/json", "Accept-Encoding": "gzip"}
_HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_use_curl = False  # set once Python has failed where curl worked


class Refused(Exception):
    """The server answered, but not with what was asked for."""

    def __init__(self, status: int, wait: float = 0):
        super().__init__(f"The server answered with error {status}.")
        self.status, self.wait = status, wait


def _fetch(url: str) -> tuple[int, bytes, float]:
    """Returns the status, the body and how long the server asks to wait."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=_JSON), timeout=30) as response:
            return response.status, response.read(), 0
    except urllib.error.HTTPError as error:
        wait = error.headers.get("Retry-After", "") if error.headers else ""
        return error.code, b"", float(wait) if wait.isdigit() else 0


def _fetch_with_curl(url: str) -> tuple[int, bytes, float]:
    """The same request through curl.

    Python can trip over an old certificate that Windows still keeps. curl lets
    Windows check the certificates, so it works where Python doesn't.
    """
    headers = [part for name, value in _JSON.items() for part in ("--header", f"{name}: {value}")]
    done = subprocess.run(
        ["curl", "--silent", "--show-error", "--max-time", "60", "--write-out", "%{stderr}%{http_code}",
         *headers, url],
        capture_output=True, check=False, creationflags=_HIDDEN,
    )  # fmt: skip
    words = done.stderr.decode("utf-8", "replace").strip()
    if done.returncode:
        raise OSError(words.splitlines()[0] if words else f"curl stopped with {done.returncode}")
    return int(words[-3:]), done.stdout, 0


def fetch(url: str) -> bytes:
    """The body of a page. Raises Refused or OSError."""
    global _use_curl
    if _use_curl:
        status, body, wait = _fetch_with_curl(url)
    else:
        try:
            status, body, wait = _fetch(url)
        except OSError as error:
            if sys.platform != "win32":
                raise
            log.warning("Python couldn't download (%s), so trying curl", error)
            status, body, wait = _fetch_with_curl(url)
            _use_curl = True
    if status != 200:
        raise Refused(status, wait)
    return gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body


def fetch_files(wanted: dict[str, Path]) -> None:
    """Download many small files, a few at a time. The ones that fail are left out."""
    lines = []
    for url, path in wanted.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        lines += [f'url = "{url}"', f'output = "{path.as_posix()}"']
    with tempfile.TemporaryDirectory() as folder:
        config = Path(folder) / "files.txt"
        config.write_text("\n".join(lines), "utf-8")
        subprocess.run(
            ["curl", "--silent", "--fail", "--parallel", "--parallel-max", "6", "--max-time", "120",
             "--user-agent", USER_AGENT, "--config", str(config)],
            capture_output=True, check=False, creationflags=_HIDDEN,
        )  # fmt: skip
