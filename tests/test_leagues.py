import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from poe2_companion.exchange import HOUR, ExchangeStore, ExchangeSync  # noqa: E402
from poe2_companion.leagues import next_league, public, running  # noqa: E402
from tests.test_exchange import START, feed  # noqa: E402

OLD, NEW = "Conquerors of Wraeclast", "The Next One"
DAY = 24 * HOUR


class LeagueTests(unittest.TestCase):
    def test_order_and_ended_leagues(self):
        seen = {"Standard": (START, 90), "HC " + NEW: (START, 300), NEW: (START, 700), "Event": (START - HOUR, 40),
                OLD: (START - DAY, 800)}  # fmt: skip
        self.assertEqual(running(seen), [NEW, "Event", "HC " + NEW, "Standard", "Hardcore"])
        self.assertEqual(running({}), ["Standard", "Hardcore"])

    def test_early_access_is_not_a_new_league(self):
        # As in the real feed on 30 December 2026.
        seen = {"Early Access": (START, 94), "Standard": (START, 26), OLD: (START, 684), "HC " + OLD: (START, 340)}
        self.assertEqual(running(seen), [OLD, "HC " + OLD, "Standard", "Hardcore", "Early Access"])
        for ended in (OLD, "HC " + OLD):
            del seen[ended]
            self.assertEqual(next_league(ended, seen), "")
        self.assertEqual(next_league("Early Access", seen | {NEW: (START, 700)}), "")

    def test_private_leagues_stay_out(self):
        markets = [{"league": name} for name in (NEW, NEW, "My friends (PL12345)", "Standard")] + [{}]
        self.assertEqual(public(markets), {NEW: 2, "Standard": 1})

    def test_moving_on(self):
        seen = {"Standard": (START, 90), NEW: (START, 700), "HC " + NEW: (START, 300), OLD: (START - 30 * DAY, 800)}
        self.assertEqual(next_league(OLD, seen), NEW)
        self.assertEqual(next_league("HC " + OLD, seen), "HC " + NEW)
        for stays in (NEW, "Standard", "Hardcore", "My friends (PL12345)"):
            self.assertEqual(next_league(stays, seen), "")
        self.assertEqual(next_league(OLD, {"Standard": (START, 90)}), "")  # nothing new has started yet
        self.assertEqual(next_league(OLD, {}), "")
        # A quiet hour isn't the end of a league.
        self.assertEqual(next_league("HC " + OLD, seen | {"HC " + OLD: (START - 5 * HOUR, 3)}), "")


class FeedTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = ExchangeStore(Path(folder.name) / "exchange.db")

    def test_a_new_league_appears_with_its_prices(self):
        def download(hour):
            both = feed(hour=hour)
            both["markets"] += feed(league=NEW, hour=hour)["markets"] + feed(league="Us (PL1)", hour=hour)["markets"]
            return both

        sync = ExchangeSync(self.store, OLD, lambda: None, download, lambda: START + HOUR + 600)
        for _ in range(3):
            sync.step()
        self.assertEqual(self.store.seen(), {OLD: (START, 11), NEW: (START, 11)})
        self.assertEqual(self.store.hours(NEW), self.store.hours(OLD))
        self.assertTrue(self.store.history(NEW, "Currency/CurrencyRerollRare"))
        self.assertEqual(self.store.hours("Us (PL1)"), set())

    def test_a_file_from_before(self):
        self.store.save(START, {OLD, "Standard"}, {})
        self.assertEqual(running(self.store.seen()), [OLD, "Standard", "Hardcore"])


if __name__ == "__main__":
    unittest.main()
