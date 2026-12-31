"""The markets are real, from the hour starting 18:00 UTC on 30 December 2026."""

import gzip
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from poe2_companion import exchange, web  # noqa: E402
from poe2_companion.exchange import (  # noqa: E402
    CHAOS,
    DIVINE,
    EXALTED,
    HOUR,
    KEEP_HOURS,
    ExchangeStore,
    ExchangeSync,
    NotReady,
    exchange_ids,
    newest_hour,
    parse_hour,
)
from poe2_companion.itemparser import parse_item  # noqa: E402
from poe2_companion.quote import make_quote, number  # noqa: E402

LEAGUE = "Conquerors of Wraeclast"
START = 1798653600
WHITTLING = "Currency/OmenOnChaosLowestLevelMod"
ANNULMENT = "Currency/CurrencyRemoveMod"
EMBRACE = "Gem/SupportGemUulNetolsEmbrace"
LEASH = "Gem/SupportGemKurgalsLeash"
# item, item, traded, lowest ratio, highest ratio
MARKETS = [
    (CHAOS, DIVINE, (8787010, 547087), (31, 2), (17, 1)),
    (CHAOS, EXALTED, (96157, 2463338), (1, 27), (1, 20)),
    (DIVINE, EXALTED, (17379, 5960918), (1, 358), (1, 170)),
    (WHITTLING, CHAOS, (7659, 841645), (1, 114), (1, 107)),
    (WHITTLING, DIVINE, (17427, 121403), (1, 8), (1, 6)),
    (WHITTLING, EXALTED, (37, 59831), (1, 2681), (1, 1112)),
    (WHITTLING, "Currency/OmenOnAnnulRemoveAbyssMod", (5, 1), (5, 1), (5, 1)),
    (WHITTLING, "Currency/CurrencyFractureRare", (0, 0), (0, 0), (0, 0)),
    (DIVINE, EMBRACE, (36158, 145), (241, 1), (268, 1)),
    (CHAOS, LEASH, (5, 10), (1, 2), (1, 2)),
    (LEASH, EXALTED, (31, 65), (1, 3), (1, 1)),
]


def feed(markets=MARKETS, league=LEAGUE, hour=START):
    def pair(ids, values):
        return {"Metadata/Items/" + item: value for item, value in zip(ids, values)}

    return {
        "next_change_id": hour + HOUR,
        "markets": [
            {
                "league": league, "market_id": f"{a}|{b}",
                "market_pair": ["Metadata/Items/" + a, "Metadata/Items/" + b],
                "volume_traded": pair((a, b), traded),
                "lowest_ratio": pair((a, b), low), "highest_ratio": pair((a, b), high),
            }
            for a, b, traded, low, high in markets
        ],
    }  # fmt: skip


def currency(name, stack=1):
    return parse_item(f"Item Class: X\nRarity: Currency\n{name}\n--------\nStack Size: {stack}/20\n")


class ParseTests(unittest.TestCase):
    def setUp(self):
        self.rows = parse_hour(feed(), {LEAGUE})[LEAGUE]

    def test_average_uses_every_market(self):
        average, low, high, sold = self.rows[WHITTLING]
        self.assertAlmostEqual(average, 6.93, delta=0.02)
        self.assertEqual(sold, 7659 + 17427 + 37)
        # From chaos, which is finer than "6 to 8 divines".
        self.assertAlmostEqual(low, 107 / 16.06, delta=0.01)
        self.assertAlmostEqual(high, 114 / 16.06, delta=0.01)

    def test_either_side_of_a_market(self):
        average, low, high, sold = self.rows[EMBRACE]
        self.assertAlmostEqual(average, 36158 / 145)
        self.assertEqual((low, high, sold), (241, 268, 145))

    def test_odd_trades_are_left_out_of_the_range(self):
        average, low, high, _ = self.rows[EXALTED]
        self.assertAlmostEqual(1 / average, 343, delta=1)
        self.assertGreater(low, average * 0.6)
        self.assertLess(high, average * 1.6)

    def test_other_leagues_and_empty_hours(self):
        self.assertEqual(parse_hour(feed(), {"Standard"}), {})
        self.assertEqual(parse_hour({"next_change_id": 1, "markets": []}, {LEAGUE}), {})
        self.assertEqual(parse_hour(feed([MARKETS[3]]), {LEAGUE}), {})  # no divine rate

    def test_chaos_rate_through_exalted(self):
        rows = parse_hour(feed(MARKETS[1:4]), {LEAGUE})[LEAGUE]
        self.assertAlmostEqual(rows[CHAOS][0], 25.6 / 343, delta=0.001)


class NameTests(unittest.TestCase):
    def test_ids(self):
        self.assertEqual(exchange_ids(currency("Omen of Whittling")), [WHITTLING])
        self.assertEqual(exchange_ids(currency("Divine Orb")), [DIVINE])
        gem = parse_item("Item Class: Support Gems\nRarity: Gem\nKurgal's Leash\n--------\nSupport\n")
        self.assertEqual(exchange_ids(gem), [LEASH])
        uncut = currency("Uncut Skill Gem (Level 12)")
        self.assertEqual(exchange_ids(uncut), ["Gems/SkillGemUncut12"])
        ring = parse_item("Item Class: Rings\nRarity: Rare\nTest Item\nIron Ring\n--------\nItem Level: 60\n")
        self.assertEqual(exchange_ids(ring), [])


class StoreCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "exchange.db"
        self.store = ExchangeStore(self.path)
        self.now = START + HOUR + 45 * 60

    def fill(self, prices, sold=100, item=WHITTLING, chaos=0.0625):
        """One price per hour, the last one for the newest hour."""
        for back, price in enumerate(reversed(prices)):
            rows = {CHAOS: (chaos, chaos, chaos, 9), EXALTED: (0.0025, 0.0025, 0.0025, 9),
                    DIVINE: (1.0, 1.0, 1.0, 50)}  # fmt: skip
            if price:
                rows[item] = (price, price * 0.98, price * 1.02, sold)
            self.store.save(START - back * HOUR, {LEAGUE}, {LEAGUE: rows})

    def quote(self, ids=(WHITTLING,), stack=1, now=None):
        return make_quote(self.store, LEAGUE, list(ids), stack, now or self.now)


class QuoteTests(StoreCase):
    def test_steady_price(self):
        self.fill([7.0] * 72)
        quote = self.quote(stack=3)
        self.assertEqual((quote.price, quote.unit, quote.total), ("7", "divine", "21 divine"))
        self.assertEqual(quote.note, "each, about 112 chaos")
        self.assertIsNone(quote.warning)
        self.assertEqual(quote.facts, [
            ("Last hour", "6.86 to 7.14"), ("Past 6 hours", "0%"), ("Past 3 days", "0%"),
            ("Traded last hour", "100"),
        ])  # fmt: skip
        self.assertEqual((quote.loaded, quote.sparse, len(quote.points)), (72, False, 72))

    def test_swinging_price(self):
        self.fill([5.0] * 66 + [5.0, 5.2, 5.4, 5.8, 6.2, 7.0])
        quote = self.quote()
        self.assertEqual(quote.warning[0], "Price is swinging")
        self.assertIn("between 5 and 7", quote.warning[1])
        self.assertEqual(quote.facts[1][1], "+40%")

    def test_rarely_sold(self):
        self.fill([0] * 50 + [60] + [0] * 15 + [68] + [0] * 5, sold=1)
        quote = self.quote()
        self.assertEqual(quote.warning[0], "Few of these sell")
        self.assertEqual((quote.price, quote.note), ("68", "last trade was 6 hours ago"))
        self.assertTrue(quote.sparse)
        self.assertEqual(quote.facts[1:], [
            ("Past 6 hours", "no trades"), ("Past 3 days", "no trades"), ("Traded past day", "2"),
        ])  # fmt: skip

    def test_units(self):
        self.fill([0.5] * 3)
        self.assertEqual((self.quote().price, self.quote().unit), ("8", "chaos"))
        self.fill([0.01] * 3)
        self.assertEqual((self.quote().price, self.quote().unit), ("4", "exalted"))

    def test_the_currencies_prices_are_quoted_in(self):
        self.fill([7.0] * 3)
        divine, exalted, chaos = (self.quote([i], 10) for i in (DIVINE, EXALTED, CHAOS))
        self.assertEqual((divine.price, divine.unit, divine.total), ("16", "chaos", "10 divine"))
        self.assertEqual((exalted.price, exalted.unit), ("400", "per divine"))
        self.assertEqual((chaos.price, chaos.unit), ("1", "chaos"))

    def test_old_prices_say_so(self):
        self.fill([7.0] * 30)
        self.assertEqual(self.quote(now=self.now + 9 * HOUR).warning[0], "This price is old")

    def test_nothing_to_show(self):
        self.assertIsNone(self.quote())
        self.fill([0] * 5)
        self.assertIsNone(self.quote())

    def test_numbers(self):
        for value, text in ((1234.5, "1,234"), (99.96, "100"), (14.24, "14.2"), (9.999, "10"),
                            (8.5, "8.5"), (0.333, "0.33"), (0.001, "under 0.01")):  # fmt: skip
            self.assertEqual(number(value), text)


class SyncTests(StoreCase):
    def sync(self, download):
        return ExchangeSync(self.store, LEAGUE, [], lambda: None, download, lambda: self.now)

    def test_newest_hour(self):
        self.assertEqual(newest_hour(self.now), START)
        self.assertEqual(newest_hour(START + 2 * HOUR), START)  # give the feed a moment
        self.assertEqual(newest_hour(START + 2 * HOUR + 200), START + HOUR)

    def test_newest_first_then_the_rest_then_only_new_hours(self):
        asked = []

        def download(hour):
            asked.append(hour)
            return feed(hour=hour)

        sync = self.sync(download)
        for _ in range(KEEP_HOURS + 3):
            wait = sync.step()
        self.assertEqual(asked, [START - back * HOUR for back in range(KEEP_HOURS)])
        self.assertGreater(wait, 60)
        self.now += HOUR
        sync.step()
        self.assertEqual(asked[-1], START + HOUR)
        self.assertEqual(len(asked), KEEP_HOURS + 1)

    def test_hour_that_is_late(self):
        ready = set()

        def download(hour):
            if hour == START and hour not in ready:
                raise NotReady
            return feed(hour=hour)

        sync = self.sync(download)
        for _ in range(5):
            sync.step()
        self.assertNotIn(START, self.store.hours(LEAGUE))
        self.assertEqual(len(self.store.hours(LEAGUE)), 4)  # older ones in the meantime
        ready.add(START)
        self.now += 130
        sync.step()
        self.assertIn(START, self.store.hours(LEAGUE))

    def test_trouble_waits_and_recovers(self):
        problems = [
            web.Refused(429, 600), OSError("offline"), ZeroDivisionError("a bug"),
        ]
        sync = self.sync(lambda hour: (_ for _ in ()).throw(problems.pop(0)) if problems else feed(hour=hour))
        self.assertEqual(sync.step(), 600)
        self.assertIn("error 429", sync.problem)
        self.assertGreaterEqual(sync.step(), 60)
        self.assertIn("offline", sync.problem)
        self.assertGreaterEqual(sync.step(), 60)
        sync.step()
        self.assertEqual(sync.problem, "")
        self.assertEqual(self.store.hours(LEAGUE), {START})

    def test_download(self):
        body = json.dumps(feed()).encode()
        for answer in (body, gzip.compress(body)):
            with mock.patch.object(web, "_fetch", return_value=(200, answer, 0)):
                self.assertEqual(exchange.download_hour(START), feed())
        for answer, problem in (((404, b"", 0), NotReady), ((403, b"", 0), web.Refused)):
            with mock.patch.object(web, "_fetch", return_value=answer):
                self.assertRaises(problem, exchange.download_hour, START)

    def test_windows_curl_steps_in_when_python_cannot_connect(self):
        with (
            mock.patch.object(web, "_fetch", side_effect=OSError("certificate")) as python,
            mock.patch.object(web, "_use_curl", False),
            mock.patch.object(web, "_fetch_with_curl", return_value=(200, json.dumps(feed()).encode(), 0)),
            mock.patch.object(web.sys, "platform", "win32"),
        ):
            for _ in range(3):
                self.assertEqual(exchange.download_hour(START), feed())
            self.assertEqual(python.call_count, 1)  # then straight to curl

    def test_thread_stops(self):
        done = threading.Event()
        sync = ExchangeSync(self.store, LEAGUE, [], done.set, lambda hour: feed(hour=hour), lambda: self.now)
        sync.start()
        self.assertTrue(done.wait(5))
        sync.stop()
        sync.join(5)
        self.assertFalse(sync.is_alive())

    def test_damaged_file_is_replaced(self):
        bad = self.path.with_name("bad.db")
        bad.write_bytes(b"not a database" * 100)
        self.assertEqual(ExchangeStore(bad).hours(LEAGUE), set())


if __name__ == "__main__":
    unittest.main()
