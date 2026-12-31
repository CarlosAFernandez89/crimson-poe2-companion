"""Nothing personal belongs in these files, because everyone can read them."""

import re
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
SKIP = {".git", ".venv", "__pycache__", "build", "dist", "logs", "Releases", "fonts"}
NEVER = {
    "a folder with someone's name": r"[a-z]:[\\/]+users[\\/]+(?!%|\$|<|\{|public\b)\w+|/(?:home|Users)/\w+",
    "an email address": r"[\w.+-]+@(?!users\.noreply\.github\.com|example\.)[a-z0-9-]+\.(?:com|net|org|io|dev|gg)\b",
    "a key or token": r"\bgh[opsu]_\w{20,}|\bgithub_pat_\w{20,}|\bsk-[\w-]{20,}|BEGIN [A-Z ]*PRIVATE KEY|POESESSID=\w{8,}",
}


class PrivateTests(unittest.TestCase):
    def test_nothing_personal(self):
        files = [path for path in PROJECT.rglob("*") if path.is_file() and not SKIP & set(path.parts)]
        self.assertGreater(len(files), 30)
        for path in files:
            if path == Path(__file__).resolve():
                continue
            text = path.read_bytes().decode("utf-8", "ignore")
            for what, pattern in NEVER.items():
                found = re.search(pattern, text, re.IGNORECASE)
                self.assertIsNone(found, f"{path.relative_to(PROJECT)} has {what}: {found and found[0]}")


if __name__ == "__main__":
    unittest.main()
