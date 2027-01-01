"""The crafting planner: finds the cheapest way to make an item with the modifiers you pick.

The work is done by a program of its own (C++, in solver/), so the app never waits for it.
It reads a line of JSON and answers with one. solver/README.md lists what it understands.
"""

import functools
import json
import os
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data" / "crafting.json"
ENGINE = HERE / "bin" / ("craft.exe" if os.name == "nt" else "craft")

_NUMBER = re.compile(r"\(-?[\d.]+--?[\d.]+\)|[\d.]*\d")


class CraftError(Exception):
    """The solver can't do what was asked. The text says why."""


@functools.cache
def load() -> dict:
    """Item types, their modifiers with every tier, essences and prices."""
    return json.loads(DATA.read_text("utf-8"))


def one_line(text: str) -> str:
    return text.replace("\n", ", ")


def series(text: str) -> str:
    """A modifier's text without its numbers, which every tier shares."""
    return _NUMBER.sub("#", text)


class Engine:
    """The solver as a running program, for scripts and tests. The app uses a QProcess."""

    def __init__(self) -> None:
        if not ENGINE.exists():
            raise CraftError("The crafting solver isn't built. Run tools/build_solver.py first.")
        # Started in its data folder, so a folder name with special letters can't trip it.
        self._run = subprocess.Popen([str(ENGINE), DATA.name], cwd=DATA.parent, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, text=True, encoding="utf-8")

    def ask(self, **request) -> dict:
        self._run.stdin.write(json.dumps(request) + "\n")
        self._run.stdin.flush()
        answer = json.loads(self._run.stdout.readline() or '{"ok":false,"error":"The solver stopped"}')
        if not answer["ok"]:
            raise CraftError(answer["error"])
        return answer

    def close(self) -> None:
        self._run.stdin.close()
        self._run.wait(10)
        self._run.stdout.close()

    def __enter__(self) -> "Engine":
        return self

    def __exit__(self, *_) -> None:
        self.close()


# ---------------------------------------------------------------- in words


def odds(chance: float) -> str:
    """0.14 is "1 in 7"."""
    if chance >= 0.995:
        return "always"
    if chance >= 0.2:
        return f"{chance:.0%}"
    return f"1 in {1 / chance:,.0f}" if chance > 0 else "never"


def price(ex: float) -> str:
    divine = load()["divine"]
    if ex >= divine:
        div = ex / divine
        return f"{div:,.0f} div" if div >= 20 else f"{div:.1f} div"
    return f"{ex:,.0f} ex" if ex >= 10 else f"{ex:.1f} ex"


def names(item: str, mods: list[int]) -> str:
    """What the modifiers are called, short enough for a sentence."""
    known = load()["items"][item]["mods"]
    return ", ".join(one_line(series(known[mod]["tiers"][0][1])).replace("#", "").replace("+", "").replace("%", "").strip(" ,") for mod in mods)


def materials(move: dict) -> str:
    return " + ".join(f"{uses:.0f} {name}" if uses > 1 else name for name, uses in move["use"])


def have(item: str, state: dict) -> str:
    """An item in the solver's terms, in words."""
    parts = [names(item, state["good"])] if state["good"] else []
    if state["low"]:
        parts.append("too low " + names(item, state["low"]))
    for count, side in zip(state["junk"], ("prefix", "suffix")):
        if count:
            parts.append(f"{count} unwanted {side}{'es' if count > 1 else ''}")
    for mark in ("fractured", "desecrated"):
        if mark in state:
            what = state[mark]
            parts.append(f"{mark} " + (f"unwanted {what}" if isinstance(what, str) else names(item, [what])))
    return ("rare" if state["rare"] else "blue") + " with " + (", ".join(parts) or "nothing")


def report(plan: dict) -> str:
    """The plan as text."""
    item = plan["item"]
    info = load()["items"][item]
    sim = plan["simulated"]
    out = [f"{info['name']}, item level {plan['level']:.0f}"]
    for mod, tier in plan["want"]:
        entry = info["mods"][mod]
        out.append(f"  {'suffix' if entry['side'] else 'prefix'}  {one_line(entry['tiers'][0][1])}" + (f"  (tier {tier} or better)" if tier > 1 else ""))
    out += ["", f"Costs about {price(plan['cost'])} on average and {plan['clicks']:,.0f} clicks, with {plan['bases']:,.0f} bases.",
            f"Of {sim['runs']:,.0f} simulated crafts, half cost under {price(sim['half'])}, 1 in 10 under {price(sim['lucky'])}, 1 in 10 over {price(sim['unlucky'])}."]
    if plan["guessed"]:
        out.append(f"Nobody has measured how often these roll, so this is a guess: {names(item, plan['guessed'])}")
    if plan["borrowed"]:
        out.append(f"Odds taken from similar items: {names(item, plan['borrowed'])}")
    out += ["", f"Start: {plan['start']} on a white base."]
    for number, stage in enumerate(plan["stages"], 1):
        if not stage["moves"]:
            out.append(f"{number}. Finished.")
            continue
        title = "Blue" if not stage["rare"] else "Rare"
        out.append(f"{number}. {title} with {names(item, stage['good']) or 'none of them yet'}: {price(stage['left'])} left, {odds(stage['finish'])} to finish this one")
        for move in stage["moves"]:
            text = f"     {materials(move['move'])}  ({have(item, move['on'])}): "
            bits = []
            if move["up"] > 0.0005:
                bits.append(f"{odds(move['up'])} adds a wanted one")
            if move["down"] > 0.0005:
                bits.append(f"{odds(move['down'])} loses one")
            out.append(text + (", ".join(bits) or "clears the way") + f". Used {move['uses']:,.1f} times")
    out += ["", "Where the money goes:"]
    out += [f"  {price(ex):>9}  {uses:,.1f} x {name}" for name, uses, ex in plan["materials"][:10]]
    return "\n".join(out)


def report_next(item: str, answer: dict) -> str:
    """What to do with one item, as text."""
    out = [f"You have a {have(item, answer['have'])}."]
    if answer["do"] == "done":
        return out[0] + " It's finished."
    if answer["do"] == "start_over":
        return out[0] + " Start over with a new base."
    out.append(f"Use {materials(answer['move'])} ({price(answer['move']['cost'])}). From here it costs about {price(answer['left'])} more.")
    for one in answer["odds"]:
        what = [f"adds {names(item, one['gain'])}"] * bool(one["gain"]) + [f"loses {names(item, one['lose'])}"] * bool(one["lose"])
        then = {"done": "finished", "start_over": "start over", "use": materials(one["move"]) if "move" in one else ""}[one["then"]]
        out.append(f"  {odds(one['chance']):>10}  {' and '.join(what) or 'no wanted change'}, then {then}")
    return "\n".join(out)
