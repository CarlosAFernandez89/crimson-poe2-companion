"""Ritual rewards, checked on a drawn window with made-up item pictures."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PySide6.QtGui import QImage

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from poe2_companion import art, ninja, ritual, worth  # noqa: E402
from poe2_companion.exchange import CHAOS, EXALTED, HOUR, ExchangeStore  # noqa: E402
from poe2_companion.ritual_view import make_tags, short_number  # noqa: E402

LEAGUE = "Test League"
START = 1_800_000_000 // HOUR * HOUR
CELL = ritual.CELL * 1080


def blobs(seed: int, width: int, height: int) -> np.ndarray:
    """A picture like an item: colored shapes on black, 47 pixels a cell."""
    random = np.random.default_rng(seed)
    tall, wide = height * 47, width * 47
    y, x = np.mgrid[:tall, :wide]
    picture = np.zeros((tall, wide, 3))
    for _ in range(9 * width * height):
        at = random.uniform(5, tall - 5), random.uniform(5, wide - 5)
        near = np.hypot((y - at[0]) / random.uniform(3, 11), (x - at[1]) / random.uniform(3, 11)) < 1
        picture[near] = random.uniform(30, 230, 3)
    return picture.astype(np.uint8)


def window(rewards, height=1080) -> np.ndarray:
    """A game picture with the Ritual window. rewards: (picture, column, row, dimmed)"""
    scale = height / 1080
    cell = CELL * scale
    random = np.random.default_rng(0)
    patches = random.uniform(5, 60, (height // 24 + 1, round(1920 * scale) // 24 + 1, 3))
    game = patches.repeat(24, 0).repeat(24, 1)[:height, : round(1920 * scale)].astype(np.float32)
    left, top = round(600 * scale), round(264 * scale)
    game[top : top + round(10 * cell), left : left + round(12 * cell)] = 9
    for picture, column, row, dimmed in rewards:
        tall, wide = round(picture.shape[0] / 47 * cell), round(picture.shape[1] / 47 * cell)
        small = ritual.Picture(picture).sample(0, 0, picture.shape[1], picture.shape[0], wide, tall)
        small = small * 0.2 + (4, 4, 28) if dimmed else small + 12
        y, x = top + round(row * cell), left + round(column * cell)
        game[y : y + tall, x : x + wide] = small
    for line in range(13):
        game[top : top + round(10 * cell), left + round(line * cell)] = 45
    for line in range(11):
        game[top + round(line * cell), left : left + round(12 * cell)] = 45
    return game.clip(0, 255).astype(np.uint8)


def library(*known) -> dict:
    """known: (name, picture)"""
    sizes = {}
    for name, picture in known:
        height, width = picture.shape[0] // 47, picture.shape[1] // 47
        samples = ritual.Picture(picture).sample(
            0, 0, picture.shape[1], picture.shape[0], width * ritual.DETAIL, height * ritual.DETAIL
        )
        sizes.setdefault((width, height), []).append((name, *ritual.describe(samples, width, height)))
    return {
        size: ritual.Art(
            np.stack([pattern for _, pattern, _ in rows]),
            np.array([strength for *_, strength in rows]),
            [(name,) for name, *_ in rows],
        )
        for size, rows in sizes.items()
    }


SWORD, BOOTS, BELT, OMEN, OTHER_OMEN, STRANGER = (
    blobs(seed, *size) for seed, size in enumerate([(2, 4), (2, 2), (2, 1), (1, 1), (1, 1), (2, 2)])
)


class RecognizeTests(unittest.TestCase):
    known = library(("Sword", SWORD), ("Boots", BOOTS), ("Belt", BELT), ("Omen", OMEN), ("Other", OTHER_OMEN))
    rewards = [(SWORD, 0, 0, True), (BOOTS, 2, 0, False), (BELT, 0, 4, True), (OMEN, 2, 2, False),
               (OTHER_OMEN, 0, 5, True)]  # fmt: skip

    def read(self, pixels):
        grid = ritual.find_grid(pixels)
        self.assertIsNotNone(grid)
        return {
            (reward.column, reward.row): (reward.names, reward.dimmed)
            for reward in ritual.recognize(pixels, grid, self.known)
        }

    def test_names_places_and_dimming_at_different_sizes(self):
        for height in (900, 1080, 1440, 2160):
            with self.subTest(height=height):
                self.assertEqual(
                    self.read(window(self.rewards, height)),
                    {(0, 0): (("Sword",), True), (2, 0): (("Boots",), False), (0, 4): (("Belt",), True),
                     (2, 2): (("Omen",), False), (0, 5): (("Other",), True)},
                )  # fmt: skip

    def test_unknown_reward_is_one_reward_without_a_name(self):
        for dimmed in (False, True):
            found = self.read(window([(STRANGER, 3, 3, dimmed), (OMEN, 0, 0, False)]))
            self.assertEqual(found, {(3, 3): ((), dimmed), (0, 0): (("Omen",), False)})

    def test_only_looking_near_a_place(self):
        pixels = window(self.rewards)
        for left, top in ((600, 264), (640, 230), (560, 300)):
            grid = ritual.find_grid(pixels, (left, top))
            self.assertLessEqual(abs(grid.left - 600) + abs(grid.top - 264), 4)
        self.assertIsNone(ritual.find_grid(pixels, (1100, 264)))

    def test_same_shape_in_another_color(self):
        shape = blobs(9, 1, 1)
        teal, violet = shape.copy(), shape.copy()
        teal[18:30, 18:30] = (20, 120, 110)
        violet[18:30, 18:30] = (100, 60, 170)
        known = library(("Teal", teal), ("Violet", violet))
        pixels = window([(teal, 0, 0, False), (violet, 1, 0, False), (teal, 3, 3, True), (violet, 5, 5, True)])
        found = ritual.recognize(pixels, ritual.find_grid(pixels), known)
        self.assertEqual([reward.names for reward in found], [("Teal",), ("Violet",), ("Teal",), ("Violet",)])

    def test_empty_window_has_no_rewards(self):
        self.assertEqual(self.read(window([])), {})

    def test_no_window(self):
        noise = np.random.default_rng(1).uniform(0, 90, (1080, 1920, 3)).astype(np.uint8)
        self.assertIsNone(ritual.find_grid(noise))
        self.assertIsNone(ritual.find_grid(np.zeros((1080, 1920, 3), np.uint8)))
        self.assertIsNone(ritual.find_grid(np.zeros((300, 200, 3), np.uint8)))


class ArtTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        self.source = self.folder / "art.json"
        self.pictures = {"a.png": SWORD, "b.png": OMEN}
        self.source.write_text(json.dumps(
            [["a.png", 2, 4, "unique", ["Sword"]], ["b.png", 1, 1, "trade", ["Divine Orb"]]]
        ))  # fmt: skip
        self.downloads = []

    def download(self, wanted):
        for url, path in wanted.items():
            name = url.removeprefix(art.URL)
            self.downloads.append(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            pixels = self.pictures[name]
            QImage(pixels.tobytes(), pixels.shape[1], pixels.shape[0], pixels.shape[1] * 3,
                   QImage.Format.Format_RGB888).save(str(path))  # fmt: skip

    def library(self, download=None):
        return art.ArtLibrary(self.folder / "art", lambda: None, self.source, download or self.download)

    def test_downloads_once_and_recognizes(self):
        first = self.library()
        self.assertTrue(first.prepare())
        self.assertTrue(first.ready)
        pixels = window([(SWORD, 0, 0, True), (OMEN, 5, 5, False)])
        again = self.library()
        self.assertTrue(again.prepare())
        for library in (first, again):
            found = ritual.recognize(pixels, ritual.find_grid(pixels), library.art)
            self.assertEqual([reward.names for reward in found], [("Sword",), ("Divine Orb",)])
        self.assertEqual(self.downloads, ["a.png", "b.png"])
        self.assertTrue(again.orbs["divine"].exists())

    def test_offline_and_damaged_files_are_tried_again(self):
        self.assertFalse(self.library(lambda _wanted: None).prepare())

        def damaged(wanted):
            for path in wanted.values():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"not a picture")

        self.assertFalse(self.library(damaged).prepare())
        self.assertTrue(self.library().prepare())
        (self.folder / "art" / "patterns.npz").write_bytes(b"broken")
        self.assertTrue(self.library().prepare())

    def test_edges_are_added_to_odd_shapes(self):
        self.assertEqual(art.pad(np.ones((141, 94, 3), np.uint8), 1, 4).shape, (376, 94, 3))
        self.assertEqual(art.pad(np.ones((94, 94, 3), np.uint8), 2, 2).shape, (94, 94, 3))


def line(name, price, listings=50, base="Plain Belt", **more):
    return {"name": name, "primaryValue": price, "listingCount": listings, "baseType": base, **more}


class PriceTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        self.store = ExchangeStore(self.folder / "exchange.db")
        self.now = START + 100
        self.uniques = ninja.UniquePrices(self.folder, LEAGUE, lambda: None, now=lambda: self.now)
        self.uniques.loaded = LEAGUE
        self.uniques.prices = {"Headhunter": (150.0, 40), "Rarely Sold": (9.0, 3), "Junk": (0.001, 90)}
        self.worth = worth.Worth(self.store, self.uniques, LEAGUE)

    def sold(self, **omens):
        names = worth._exchange_names()
        rows = {CHAOS: (0.1, 0.1, 0.1, 99), EXALTED: (0.002, 0.002, 0.002, 99)}
        for name, (price, count) in omens.items():
            for item in names[name.replace("_", " ")]:
                rows[item] = (price, price, price, count)
        self.store.save(START, {LEAGUE}, {LEAGUE: rows})

    def test_poe_ninja_format(self):
        lines = [
            line("Headhunter", 150), line("Headhunter", 9000, base="Runemastered Belt"),
            line("Headhunter", 20, corrupted=True), line("Mageblood", 300, listings=2), line("Mageblood", 350),
            {"name": "No price"},
        ]  # fmt: skip
        self.assertEqual(
            ninja.by_picture(ninja.read_lines({"core": {"primary": "divine"}, "lines": lines})),
            {"Headhunter": (150.0, 50), "Mageblood": (350.0, 50)},
        )
        in_exalted = {"core": {"primary": "exalted", "rates": {"divine": 0.01}}, "lines": [line("Belt", 200)]}
        self.assertEqual(ninja.read_lines(in_exalted)[0][2], 2.0)

    def test_a_price_check_gets_its_own_base(self):
        prices = ninja.UniquePrices(self.folder, LEAGUE, lambda: None)
        prices.loaded = LEAGUE
        prices._keep([
            ("Robe", "Silk Robe", 5.0, 900), ("Robe", "Runemastered Silk Robe", 12.0, 3),
            ("Gem", "Ruby", 1.0, 40), ("Gem", "Ruby", 6.0, 20), ("Gem", "Ruby", 0.1, 2),
        ], 7.0)  # fmt: skip
        self.assertEqual(prices.quote("Robe", "Silk Robe"), ninja.Quote(5.0, 5.0, 900, 7.0))
        self.assertEqual(prices.quote("Robe", "Runemastered Silk Robe"), ninja.Quote(12.0, 12.0, 3, 7.0))
        self.assertEqual(prices.quote("Gem", "Ruby"), ninja.Quote(1.0, 6.0, 60, 7.0))
        self.assertIsNone(prices.quote("Robe", "Rough Robe"))
        prices.set_league("Another")
        self.assertIsNone(prices.quote("Gem", "Ruby"))

    def test_uniques_are_fetched_hourly_and_kept(self):
        asked = []

        def download(url):
            asked.append(url)
            return json.dumps({"core": {"primary": "divine"}, "lines": [line("Belt", 2)]}).encode()

        def make(get):
            prices = ninja.UniquePrices(self.folder, LEAGUE, lambda: None, get, lambda: self.now)
            prices.wake.set()  # no waiting between downloads
            return prices

        first = make(download)
        self.assertEqual(first.step(), HOUR)
        self.assertEqual(len(asked), len(ninja.TYPES))
        self.assertIn("league=Test%20League", asked[0])
        self.now += 600
        second = make(download)
        self.assertEqual(second.step(), 3000)
        self.assertEqual((second.price("Belt"), len(asked)), (2.0, len(ninja.TYPES)))
        quote = second.quote("Belt", "Plain Belt")
        self.assertEqual((quote.low, quote.high, quote.at), (2.0, 2.0, self.now - 600))
        self.assertIsNone(second.quote("Belt", "Runemastered Belt"))
        self.now += HOUR

        def offline(_url):
            raise OSError("offline")

        third = make(offline)
        self.assertEqual(third.step(), ninja.RETRY)
        self.assertEqual(third.price("Belt"), 2.0)
        third.set_league("Another")
        self.assertIsNone(third.price("Belt"))

    def tags(self, *names, minimum=5.0, unit="exalted", skip=True, dimmed=()):
        rewards = [
            ritual.Reward(index, 0, 1, 1, (name,) if name else (), 0.9, name in dimmed)
            for index, name in enumerate(names)
        ]
        kinds = {
            (name,): "unique" if name in self.uniques.prices else "trade" for name in names
        }
        return [
            (tag.text, tag.unit, "best" if tag.best else "good" if tag.good else "")
            for tag in make_tags(rewards, kinds, self.worth, minimum, unit, skip)
        ]

    def test_units_and_frames(self):
        self.sold(Omen_of_Whittling=(1.52, 80), Omen_of_Bartering=(0.55, 80), Omen_of_Refreshment=(0.008, 80))
        names = ("Headhunter", "Omen of Whittling", "Omen of Bartering", "Omen of Refreshment", "Junk", "")
        self.assertEqual(
            self.tags(*names),
            [("150", "divine", "best"), ("1.5", "divine", "good"), ("5.5", "chaos", "good"),
             ("4", "exalted", ""), ("<1", "exalted", ""), ("?", "", "")],
        )  # fmt: skip
        self.assertEqual([frame for *_, frame in self.tags(*names, minimum=2, unit="divine")],
                         ["best", "", "", "", "", ""])  # fmt: skip
        self.assertEqual([frame for *_, frame in self.tags("Junk", "Omen of Refreshment")], ["", ""])

    def test_too_few_sales_gets_no_price(self):
        self.sold(Omen_of_Whittling=(1.5, 4))
        self.assertEqual(self.tags("Rarely Sold", "Omen of Whittling", "Omen of Bartering"), [("?", "", "")] * 3)

    def test_dimmed_rewards_can_be_skipped(self):
        self.sold()
        self.assertEqual(len(self.tags("Headhunter", "Junk", dimmed=("Junk",))), 1)
        self.assertEqual(len(self.tags("Headhunter", "Junk", dimmed=("Junk",), skip=False)), 2)

    def test_jackpots(self):
        self.sold(Omen_of_Whittling=(1.52, 80))

        def found(*names, least=50, dimmed=()):
            rewards = [ritual.Reward(index, 0, 1, 1, (name,), 0.9, name in dimmed) for index, name in enumerate(names)]
            kinds = {(name,): "unique" if name in self.uniques.prices else "trade" for name in names}
            tags = make_tags(rewards, kinds, self.worth, 5, "exalted", True, least)
            return [tag.reward.names[0] for tag in tags if tag.jackpot]

        self.uniques.prices |= {"Costly": (60.0, 50)}
        self.assertEqual(found("Headhunter", "Costly", "Omen of Whittling"), ["Headhunter", "Costly"])
        self.assertEqual(found("Headhunter", "Costly", least=400), ["Headhunter"])
        self.assertEqual(found("Headhunter", "Costly", least=0), [])
        self.assertEqual(found("Costly", dimmed=("Costly",)), ["Costly"])  # the item filter never hides one
        del self.uniques.prices["Headhunter"]
        self.assertEqual(found("Headhunter", "Costly"), ["Headhunter", "Costly"])  # too few listed for a price

    def test_same_picture_with_different_prices_gets_no_price(self):
        self.uniques.prices |= {"One": (1.0, 50), "Two": (1.1, 50), "Three": (4.0, 50)}
        self.assertEqual(self.worth.divines(("One", "Two"), "unique"), 1.0)
        self.assertIsNone(self.worth.divines(("One", "Three"), "unique"))

    def test_numbers(self):
        self.assertEqual([short_number(value) for value in (0.4, 1, 5.84, 9.96, 373.4, 1234)],
                         ["<1", "1", "5.8", "10", "373", "1,234"])  # fmt: skip


SHELL = shutil.which("powershell") or shutil.which("pwsh")


@unittest.skipUnless(SHELL, "needs PowerShell")
class FilterScriptTests(unittest.TestCase):
    """Only ever runs on a made-up settings file."""

    def run_on(self, content: bytes):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "settings.ini"
            file.write_bytes(content)
            script = Path(__file__).resolve().parent.parent / "scripts" / "ritual-filter.ps1"
            done = subprocess.run(
                [SHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
                 "-File", str(file), "-Accepted"], capture_output=True, check=False,
            )  # fmt: skip
            return done.returncode, file.read_bytes()

    def test_changes_one_word(self):
        text = "[UI]\r\nname=caf\xe9\r\napply_item_filter_to_ritual={}\r\nother=false\r\n"
        for encoding, mark in (("utf-8", b""), ("utf-8", b"\xef\xbb\xbf"), ("utf-16-le", b"\xff\xfe")):
            before, after = (mark + text.format(word).encode(encoding) for word in ("false", "true"))
            code, result = self.run_on(before)
            if code == 2:
                self.skipTest("Path of Exile is running")
            self.assertEqual((code, result), (0, after))
        self.assertEqual(self.run_on(b"[UI]\r\nother=1\r\n"), (4, b"[UI]\r\nother=1\r\n"))


if __name__ == "__main__":
    unittest.main()
