"""The Breach guide's pages in the guides window."""

from __future__ import annotations

from typing import Callable

from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout

from . import breach as know
from .pages import Tables
from .ritual_view import short_number
from .settings import Settings
from .stash_view import TIER, StashSearch, heading
from .widgets import button, label, px, rich
from .worth import Worth, in_best_unit


class BreachPages(Tables):
    TABS = [("gear", "Tablets and maps"), ("breaches", "Each Breach"), ("genesis", "Genesis Tree"),
            ("sell", "What to sell"), ("passives", "Atlas"), ("hives", "Hives and bosses")]  # fmt: skip

    def __init__(self, settings: Settings, worth: Worth, change: Callable[[str, object], None],
                 find: Callable[[str], None], copy: Callable[[str, str], None]):  # fmt: skip
        self.settings, self.worth = settings, worth
        self.change, self.find, self.copy = change, find, copy

    @property
    def farm(self) -> str:
        return self.settings.breach_farm if self.settings.breach_farm in know.FARMS else "cities"

    def price(self, name: str, count: int = 1) -> str:
        divines = self.worth.divines([name], "trade")
        return "" if divines is None else self._shown(divines * count)

    def _shown(self, divines: float) -> str:
        amount, unit = in_best_unit(divines, self.worth.rates())
        return f"{short_number(amount)} {unit}"

    def add_choices(self, row: QHBoxLayout) -> None:
        """Above the page, so they stay in sight."""
        row.addWidget(label("I'm farming", wrap=False))
        for key, (title, _about) in know.FARMS.items():
            farm = button(title, lambda key=key: self.change("breach_farm", key), "choice")
            farm.setCheckable(True)
            farm.setChecked(self.farm == key)
            row.addWidget(farm)
        row.addSpacing(px(6))
        row.addWidget(label(know.FARMS[self.farm][1], "muted"), 1)

    def draw(self, tab: str, layout: QVBoxLayout) -> None:
        getattr(self, f"_draw_{tab}")(layout)

    def _title(self, layout: QVBoxLayout, title: str, about: str = "") -> None:
        if layout.count():
            layout.addSpacing(px(6))
        layout.addWidget(label(title, "strong"))
        if about:
            layout.addWidget(label(about, "muted"))

    # ------------------------------------------------------------ tabs

    def _draw_gear(self, layout: QVBoxLayout) -> None:
        farm, settings = self.farm, self.settings
        self._title(layout, "Tablets")
        grid = self._grid([], [1, 4, 12, 4])
        line = 0
        for key, tablet in know.TABLETS.items():
            count = tablet.count.get(farm)
            if not count:
                continue
            line += 1
            self._rule(grid, line, 4)
            grid.addWidget(label(f"{count} \u00d7", "gold", wrap=False), line * 2, 0)
            grid.addWidget(label(tablet.title, "strong"), line * 2, 1)
            grid.addWidget(label(tablet.about), line * 2, 2)
            find = button("Find it", lambda key=key: self.find(key), "search")
            find.setAccessibleName(f"Find a {tablet.title}")
            find.setProperty("due", True)
            grid.addWidget(find, line * 2, 3)
        layout.addLayout(grid)
        for note in (*((know.CITY_NOTE,) if farm == "cities" else ()), *know.TABLET_NOTES):
            layout.addWidget(rich(note))
        self._title(layout, "Waystone")
        layout.addWidget(label(know.WAYSTONE[farm]))
        layout.addSpacing(px(6))
        heading(layout)
        layout.addWidget(StashSearch(
            "Waystones", "Leaves out less recovery and lower maximum resistances.",
            lambda: know.waystone_search(settings.stash_tier, settings.stash_effect), self.copy, "good waystones",
            settings, self.change, (TIER, ("Monster effectiveness at least", "stash_effect", 0, 80, "%"))))  # fmt: skip
        layout.addWidget(StashSearch(
            "Any useful tablet", "50% or more Hiveblood, 40% or more Wombgifts, or 2 extra rares.",
            know.any_stash_search, self.copy, "useful tablets", settings, self.change))  # fmt: skip

    def _draw_breaches(self, layout: QVBoxLayout) -> None:
        self._title(layout, "Kills keep a Breach open, so speed is everything")
        self._steps(layout, know.STEPS)
        self._title(layout, "Watch out")
        self._table(layout, [], know.WATCH_OUT, [2, 13], ["strong", ""])

    def _draw_genesis(self, layout: QVBoxLayout) -> None:
        self._title(layout, "Currency womb, for Lavish Wombgifts",
                    "Take these first. Changing them is free, so you can follow the prices.")  # fmt: skip
        self._table(layout, ["Node", "What it does"], know.WOMB, [6, 11], ["strong", ""])
        if (self.worth.divines([know.NECROTIC], "trade") or 0) >= know.DEAR:
            layout.addWidget(rich(f"Refined Catalysts are worth birthing for [b]{know.NECROTIC}[/b], now "
                                  f"{self.price(know.NECROTIC)}."))  # fmt: skip
        blocks = know.to_block(self.worth)
        if blocks:
            self._title(layout, "With points left over, take away the cheapest Catalysts",
                        "By today's prices. Each of these nodes stops one Catalyst, so you get more of the others.")  # fmt: skip
            self._table(layout, ["Node", "Set it to"], blocks, [6, 11], ["strong", "gold"])
        self._title(layout, "What a Lavish Wombgift costs")
        rows = [[level, f"{cost}", f"{know.CAP // cost}"] for level, cost in know.COSTS]
        self._table(layout, ["Wombgift level", "Hiveblood", f"From {know.CAP:,} Hiveblood"], rows, [6, 4, 7],
                    ["strong", "", ""])  # fmt: skip
        for note in know.WOMB_NOTES:
            layout.addWidget(label(note))

    def _draw_sell(self, layout: QVBoxLayout) -> None:
        self._title(layout, "Catalysts", "Sell them in bulk on the Currency Exchange.")
        shown, hidden = know.catalysts(self.worth, self.settings.breach_min * self.worth.rates()["chaos"])
        if shown:
            half = (len(shown) + 1) // 2
            sides = QHBoxLayout()
            sides.setSpacing(px(40))
            for part in (shown[:half], shown[half:]):
                side = QVBoxLayout()
                rows = [[name, self._shown(price)] for name, price in part]
                self._table(side, ["Catalyst", "Worth"], rows, [3, 1], ["strong", "gold"])
                side.addStretch(1)
                sides.addLayout(side, 1)
            layout.addLayout(sides)
        elif not hidden:
            layout.addWidget(label("No prices yet. They come from the Currency Exchange and show up here on their own."))
        if hidden:
            least = know.CHEAPEST.get(self.settings.breach_min, "your minimum")
            layout.addWidget(label(f"{hidden} more {'is' if hidden == 1 else 'are'} worth less than {least}. You can "
                                   "change that in the settings.", "small"))  # fmt: skip
        self._title(layout, "Everything else")
        stack = self.price(know.SPLINTER, know.STACK)
        rows = [
            [know.SAC, (self.price(know.SAC) or "No price", "gold"), "Sell it, unless you need Xesht for passive points"],
            [know.STONE, (self.price(know.STONE) or "No price", "gold"), "Keep it if you want to run Hives"],
            [f"{know.STACK} Breach Splinters", (stack or "No price", "gold"),
             "They make one Breachstone, which also costs Hiveblood"],
        ]  # fmt: skip
        self._table(layout, ["Item", "Worth", "Advice"], rows, [5, 3, 10], ["strong", "", ""])
        layout.addWidget(label("Ring, amulet and belt Wombgifts are a gamble. Leave them until Catalysts have paid for it.",
                               "muted"))  # fmt: skip

    def _draw_passives(self, layout: QVBoxLayout) -> None:
        self._title(layout, "Breach passives, in this order")
        rows = [[name, (option, "gold") if option else ("No option", "muted"), why]
                for name, option, why in know.PASSIVES]  # fmt: skip
        self._table(layout, ["Passive", "Set it to", "Why"], rows, [5, 4, 12], ["strong", "", ""])
        layout.addWidget(label(know.LATER[self.farm]))
        master, why, picks = know.MASTERS[self.farm]
        self._title(layout, f"Atlas Master: {master}", why)
        self._table(layout, ["Take", "Row", "What it does"], [[name, str(row), text] for name, row, text in picks],
                    [5, 1, 14], ["strong", "muted", ""])  # fmt: skip
        self._title(layout, "How to unlock it all")
        self._steps(layout, know.UNLOCK)

    def _draw_hives(self, layout: QVBoxLayout) -> None:
        sac = self.price(know.SAC)
        self._title(layout, "Breach Hive", "Tul and Esh drop the Breachlord Sac" + (f", now {sac}." if sac else "."))
        self._steps(layout, know.HIVE)
        self._title(layout, "Bosses")
        self._table(layout, [], know.BOSSES, [2, 13], ["strong", ""])
