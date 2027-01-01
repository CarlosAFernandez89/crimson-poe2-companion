"""The modifiers that no orb gives an ordinary item, for build_craft_data.py.

Runes that let an item roll more, Bloodvials, Altered Collarbone, liquid emotions, corruption, Time-Lost jewels, and
which modifiers fluxes and the runes of Aldur turn into each other. All of it is in the game's own data (RePoE),
except how often each one comes up: nobody has published that, so those odds are marked as a guess.
"""

import json
import re
from pathlib import Path

EXTRAS = json.loads((Path(__file__).parent / "jewel_extras.json").read_text("utf-8"))
NUMBER = re.compile(r"\(-?[\d.]+--?[\d.]+\)|[\d.]*\d")
# The runes that let an item roll more modifiers, and the tag each adds to the item
MAIL = "Grasping Mail"
MORE = {
    "Uhtred's Sidereus": ("chronomancy", ["boots"]), "Medved's Tending": ("soul", ["body_armour"]), "Vorana's Carnage": ("berserking", ["helmet"]),
    "Kolr's Hunt": ("marksman", ["gloves"]), "Katla's Gloom": ("decay", ["gloves"]),
    "Thrud's Might": ("destruction", ["weapon", "wand", "staff", "sceptre"]),
}  # fmt: skip
VIALS = {"Bloodvial of Eldra": "conquerors_ezomyte_mod", "Bloodvial of Komaki": "conquerors_karui_mod",
         "Bloodvial of Rithva": "conquerors_maraketh_mod", "Bloodvial of Sevira": "conquerors_vampire_mod"}  # fmt: skip
VIAL_PLACES = {"Bloodvial of Eldra": ["armour"], "Bloodvial of Komaki": ["weapon", "wand", "staff", "sceptre"],
               "Bloodvial of Rithva": ["amulet", "ring"], "Bloodvial of Sevira": ["amulet", "belt"]}  # fmt: skip
ESSENCES = {
    "Bloodbound Essence": (["weapon"], "suffix", 50, "Critical Hits with this weapon inflicts Corrupted Blood on Hit equal to (21-27)% of Damage Dealt"),
    "Essence of the Sanguar": (["staff", "wand"], "suffix", 50, "Empowered Spells inflict Corrupted Blood on Hit equal to (20-30)% of Damage Dealt"),
    "Essence of Delirium": (["body_armour"], "prefix", 0, "Allocates a random Notable Passive Skill"),
}
TIME_LOST = {"Time-Lost Ruby": ["str_radius_jewel"], "Time-Lost Emerald": ["dex_radius_jewel"], "Time-Lost Sapphire": ["int_radius_jewel"],
             "Time-Lost Diamond": ["str_radius_jewel", "dex_radius_jewel", "int_radius_jewel"]}  # fmt: skip
ELEMENTS = ("fire", "cold", "lightning", "chaos")
# What turns modifiers of the other elements into this one
FLUXES = {"fire": "Blazing Flux", "cold": "Chilling Flux", "lightning": "Crackling Flux", "chaos": "Void Flux"}
ALDUR = {"fire": "Passion of Aldur", "cold": "Breath of Aldur", "lightning": "Ire of Aldur", "chaos": "Betrayal of Aldur"}
SACRIFICE = (("jewel", "Yugul's"), ("armour", "Kopec's"), ("weapon", "Yaomac's"), ("wand", "Yaomac's"), ("staff", "Yaomac's"),
             ("sceptre", "Yaomac's"), ("quiver", "Yaomac's"), ("ring", "Kamasa's"), ("amulet", "Kamasa's"), ("belt", "Kamasa's"))  # fmt: skip
# Modifiers that the runes of Aldur know how to turn into another element, without their numbers and with the element left out
DAMAGE = {
    "gain #% of damage as extra element damage", "#% increased element damage", "+# to level of all element spell skills",
    "adds # to # element damage", "allies in your presence deal # to # added attack element damage",
    "hits with this weapon penetrate #% element resistance", "attacks with this weapon penetrate #% element resistance", "element ailment",
}
RESISTANCE = {"+#% to element resistance", "+#% to maximum element resistance"}
AILMENT = {"#% increased flammability magnitude": "fire", "#% increased freeze buildup": "cold", "#% increased chance to shock": "lightning"}
# The steps of elemental resistance, the lowest first, that a Void Flux turns into each step of chaos resistance
CHAOS_STEPS = [1, 2, 3, 4, 6, 8]
# What a Betrayal of Aldur makes of added fire damage
ADDED_CHAOS = {
    "(1-2) to (3-5)": "(1-3) to (3-5)", "(4-6) to (7-10)": "(3-5) to (7-11)", "(7-11) to (13-19)": "(5-11) to (13-19)", "(13-19) to (21-29)": "(11-19) to (23-29)",
    "(20-24) to (32-37)": "(19-23) to (31-37)", "(25-33) to (38-54)": "(23-31) to (41-53)", "(35-44) to (56-71)": "(31-43) to (59-71)",
    "(47-59) to (74-97)": "(43-59) to (73-97)", "(62-85) to (101-129)": "(59-83) to (101-131)", "(88-101) to (133-154)": "(83-101) to (137-157)",
    "(2-4) to (5-7)": "(2-3) to (5-7)", "(5-9) to (9-15)": "(5-9) to (11-17)", "(10-16) to (17-26)": "(11-17) to (19-29)", "(17-25) to (27-39)": "(19-29) to (31-41)",
    "(27-34) to (41-52)": "(31-37) to (43-53)", "(36-49) to (54-74)": "(41-53) to (59-79)", "(51-64) to (77-98)": "(59-71) to (83-107)",
    "(67-89) to (102-137)": "(73-97) to (113-149)", "(93-119) to (142-182)": "(101-131) to (151-197)", "(123-143) to (187-216)": "(137-157) to (199-239)",
}  # fmt: skip
ALLIES_CHAOS = {
    "(1-2) to (3-4)": "(1-2) to (3-5)", "(3-5) to (6-9)": "(3-5) to (6-7)", "(6-8) to (10-13)": "(6-7) to (11-13)", "(9-11) to (14-17)": "(8-11) to (14-17)",
    "(12-13) to (18-20)": "(12-13) to (19-23)", "(14-16) to (21-26)": "(14-17) to (21-29)", "(17-19) to (27-30)": "(17-19) to (30-31)",
    "(20-24) to (31-38)": "(20-23) to (32-37)", "(25-29) to (39-45)": "(24-29) to (38-47)",
}  # fmt: skip

def plain(text: str | None) -> str:
    """The game's text without its links, and with the lower number first."""
    text = re.sub(r"\[(?:[^\]|]*\|)?([^\]]*)\]", r"\1", text or "").replace("Legacy of Legacy of &lt;Utility Flask&gt;", "Legacy of a Utility Flask")
    return re.sub(r"\(([\d.]+)-([\d.]+)\)", lambda m: m[0] if float(m[1]) <= float(m[2]) else f"({m[2]}-{m[1]})", text)


def series(text: str) -> str:
    return NUMBER.sub("#", text)


def weight(mod: dict, tags: set) -> float:
    """Whether an item with these tags can have it: the first tag that fits counts."""
    return next((one["weight"] for one in mod["spawn_weights"] if one["tag"] in tags or one["tag"] == "default"), 0)


def side(mod: dict) -> str:
    return mod["generation_type"]


def add_runes(mods: list, tags: set, game: dict) -> list:
    """What an item can roll with one of the six runes in it, as weights.json lists modifiers."""
    out = []
    for rune, (tag, places) in MORE.items():
        if not tags & set(places):
            continue
        for key, mod in game.items():
            if mod["domain"] != "item" or side(mod) not in ("prefix", "suffix") or not any(one["tag"] == tag for one in mod["spawn_weights"]):
                continue
            if weight(mod, tags | {tag}) and not weight(mod, tags) and mod["text"]:
                out.append({"id": key, "side": side(mod), "family": mod["groups"][0], "level": mod["required_level"], "text": plain(mod["text"]),
                            "weight": None, "source": "unknown", "rune": rune, "tags": mod["implicit_tags"]})
    return out


def blood(tags: set, game: dict) -> list:
    out = []
    for key, mod in game.items():
        if mod["domain"] != "conquerors" or not weight(mod, tags) or not mod["text"]:
            continue
        vials = [name for name, tag in VIALS.items() if tag in mod["implicit_tags"] and tags & set(VIAL_PLACES[name])]
        if vials:
            out.append({"side": 1, "family": (mod["groups"] or [key])[0], "tags": [], "only": True, "blood": vials,
                        "tiers": [[mod["required_level"], plain(mod["text"]), 0, "blood"]]})
    return out


def otherworldly(tags: set, game: dict) -> list:
    """What only an Altered Collarbone reveals."""
    return [{"side": int(side(mod) == "suffix"), "family": mod["groups"][0], "tags": [], "lich": "", "desecrated": True, "other": True,
             "tiers": [[mod["required_level"], plain(mod["text"]), 0, "desecrated"]]}
            for mod in game.values()
            if mod["domain"] == "desecrated" and tags & {"amulet", "ring", "belt"} and mod["text"]
            and any(one["tag"] == "breach_desecration" and one["weight"] for one in mod["spawn_weights"]) and weight(mod, tags | {"breach_desecration"})]  # fmt: skip


def gifts(page: str, tags: set) -> list:
    """The materials that give a modifier and aren't in the other list: (name, [(side, text, level)], the emotion isn't an essence)."""
    out = [(name, [(1 if where == "suffix" else 0, text, level)], False) for name, (places, where, level, text) in ESSENCES.items() if tags & set(places)]
    for name, jewels in EXTRAS["emotions"].items():
        if page in jewels:
            out.append((name, [(int(text[0] == "S"), text[2:], 1) for text in jewels[page]], True))
    return out


def kin(text: str, weapon: bool) -> tuple[str, str] | None:
    """The modifier without its element, and that element, if something can turn it into another element."""
    low = series(text).lower()
    if weapon and low in AILMENT:
        return "element ailment", AILMENT[low]
    found = re.findall(r"\b(fire|cold|lightning|chaos)\b", low)
    if len(found) != 1:
        return None
    key = re.sub(r"\b(fire|cold|lightning|chaos)\b", "element", low)
    return (key, found[0]) if key in RESISTANCE or weapon and key in DAMAGE else None


def add_kin(mods: list, weapon: bool) -> None:
    """Marks the modifiers that can turn into each other: what is the same about them, their element, and each tier's step."""
    groups: dict = {}
    for mod in mods:
        if mod.get("desecrated") or mod.get("only") or mod.get("rune"):
            continue
        if what := kin(mod["tiers"][0][1], weapon):
            key, element = what
            count = len(mod["tiers"])
            steps = [count - at for at in range(count)]  # the lowest tier is step 1
            if element == "chaos" and key == "+#% to element resistance" and count == len(CHAOS_STEPS):
                steps = CHAOS_STEPS[::-1]
            mod["kin"], mod["element"], mod["steps"] = key, element, steps
            groups.setdefault((mod["side"], key), {})[element] = mod
    # What no orb gives a weapon, but a Betrayal of Aldur makes out of the others
    for (side_, key), have in groups.items():
        if not weapon or "chaos" in have or "fire" not in have or key in RESISTANCE or key == "element ailment":
            continue
        tiers = []
        for at, (level, text, *_) in enumerate(have["fire"]["tiers"]):
            swap = ADDED_CHAOS if text.startswith("Adds ") else ALLIES_CHAOS if text.startswith("Allies ") else {}
            new = text.replace("Fire Damage", "Chaos damage") if text.startswith("Adds ") else text.replace("Fire", "Chaos")
            if swap:
                was = next(one for one in sorted(swap, key=len, reverse=True) if f" {one} " in text)
                new = new.replace(was, swap[was])
            tiers.append([min(one["tiers"][at][0] for one in have.values() if at < len(one["tiers"])), new, 0, "rune"])
        mods.append({"side": side_, "family": f"Chaos {key}", "tags": [], "only": True, "made": ALDUR["chaos"],
                     "kin": key, "element": "chaos", "steps": have["fire"]["steps"], "tiers": tiers})  # fmt: skip


def corruption(page: str, tags: set, game: dict) -> dict:
    """What a Vaal Orb can add, and the orb that upgrades it."""
    jewel = "jewel" in tags
    out = []
    for key, mod in game.items():
        if side(mod) != "corrupted" or mod["domain"] != ("misc" if jewel else "item") or not mod["text"] or not weight(mod, tags):
            continue
        better = game.get(key.replace("Corruption", "CorruptionUpgrade", 1))
        out.append({"text": plain(mod["text"]), "group": mod["groups"][0]} | ({"upgraded": plain(better["text"])} if better else {}))
    orb = next((who for tag, who in SACRIFICE if tag in tags), None)
    return {"enchants": out, "sacrifice": f"{orb} Orb of Sacrifice"} if out and orb else {}


def sockets(tags: set) -> int:
    """How many runes an ordinary one has room for."""
    if tags & {"weapon", "wand", "staff", "sceptre", "armour"}:
        return 2 if tags & {"two_hand_weapon", "staff", "body_armour"} else 1
    return 0


def time_lost(page: str, game: dict) -> tuple[set, list, list]:
    """A Time-Lost jewel's tags, its modifiers as weights.json lists them, and its desecrated ones."""
    tags = {"jewel", "radius_jewel", *TIME_LOST[page]}
    mods, desecrated = [], []
    notable = {one.lower() for one in EXTRAS["notable"]}
    for key, mod in game.items():
        if side(mod) not in ("prefix", "suffix") or not mod["text"]:
            continue
        text = plain(mod["text"])
        if mod["domain"] == "misc" and weight(mod, tags) and any("radius_jewel" in one["tag"] for one in mod["spawn_weights"]):
            if "Radius" not in text:
                # Read both ways round: the game's data sometimes has the higher number first
                text = ("Notable" if series(text).lower() in notable else "Small") + " Passive Skills in Radius also grant " + text
            mods.append({"id": key, "side": side(mod), "family": mod["groups"][0], "level": mod["required_level"], "text": text,
                         "weight": None, "source": "unknown", "tags": mod["implicit_tags"]})
        elif mod["domain"] == "desecrated" and "AbyssRadiusJewelMod" in mod["groups"]:
            if "Radius" not in text:
                text = "Notable Passive Skills in Radius also grant " + text
            desecrated.append({"side": int(side(mod) == "suffix"), "family": "AbyssRadiusJewelMod", "tags": [], "lich": "", "desecrated": True,
                               "tiers": [[mod["required_level"], text, 0, "desecrated"]]})
    return tags, mods, desecrated
