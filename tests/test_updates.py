import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from poe2_companion import updates  # noqa: E402


class FakeManager:
    def __init__(self):
        self.newest, self.error, self.done = "", None, []

    def check_for_updates(self):
        if self.error:
            raise self.error
        return SimpleNamespace(TargetFullRelease=SimpleNamespace(Version=self.newest)) if self.newest else None

    def download_updates(self, info, progress):
        if self.error:
            raise self.error
        for percent in (10, 10, 80):
            progress(percent)
        self.done.append(info.TargetFullRelease.Version)

    def wait_exit_then_apply_updates(self, info, silent, restart):
        self.done.append(("apply", restart))


class UpdaterTests(unittest.TestCase):
    def setUp(self):
        self.manager, self.seen = FakeManager(), []
        self.updater = updates.Updater(lambda: self.seen.append((self.updater.state, self.updater.percent)))
        self.updater.manager = self.manager

    def test_nothing_is_downloaded_until_asked(self):
        self.updater.step()
        self.assertEqual((self.updater.state, self.updater.checked), (updates.IDLE, True))
        self.manager.newest = "9.0.0"
        for _ in range(3):
            self.updater.step()
        self.assertEqual((self.updater.state, self.updater.version, self.manager.done), (updates.FOUND, "9.0.0", []))
        self.assertTrue(self.updater.page.endswith("/releases/tag/v9.0.0"))

    def test_install(self):
        self.manager.newest = "9.0.0"
        self.updater.step()
        self.seen.clear()
        self.updater.install()
        self.updater.install()  # a second click changes nothing
        self.updater.step()
        self.assertEqual(self.manager.done, ["9.0.0", ("apply", True)])
        self.assertEqual(self.seen, [("loading", 10), ("loading", 80), ("ready", 80)])

    def test_install_does_nothing_without_an_update(self):
        self.updater.step()
        self.updater.install()
        self.assertEqual((self.updater.state, self.updater.wanted), (updates.IDLE, False))

    def test_no_connection(self):
        self.manager.error = RuntimeError("offline")
        self.updater.step()
        self.assertEqual((self.updater.state, self.updater.checked), (updates.IDLE, False))
        self.assertTrue(self.updater.problem)
        self.manager.error, self.manager.newest = None, "9.0.0"
        self.updater.step()
        self.assertEqual((self.updater.state, self.updater.problem), (updates.FOUND, ""))
        self.manager.error = RuntimeError("offline")
        self.updater.install()
        self.updater.step()  # it can be tried again
        self.assertEqual((self.updater.state, bool(self.updater.problem)), (updates.FOUND, True))

    def test_a_withdrawn_update_goes_away(self):
        self.manager.newest = "9.0.0"
        self.updater.step()
        self.manager.newest = ""
        self.updater.step()
        self.assertEqual((self.updater.state, self.updater.version), (updates.IDLE, ""))

    def test_a_copy_that_was_not_installed(self):
        updater = updates.Updater(lambda: None)
        updater.run()  # the real one, which refuses here
        self.assertEqual(updater.state, updates.OFF)


if __name__ == "__main__":
    unittest.main()
