"""Packs everything the crafting solver needs into poe2_companion/data/crafting.json.

    python tools/build_craft_data.py weights.json materials.json game.json repoe

weights.json    modifier weights per item type (poe2db, CC BY-NC-SA 3.0)
materials.json  what each crafting material does, and its price
game.json       public/data/game.json of the crafted-exile project (MIT), for the modifier
                tags, the desecrated modifiers and what each essence gives
repoe           a folder with mods.json of the game's own data (github.com/repoe-fork/poe2), for
                everything in special_mods.py
"""

import copy
import json
import re
import statistics
import sys
from pathlib import Path

import special_mods

OUT = Path(__file__).resolve().parent.parent / "poe2_companion" / "data" / "crafting.json"
NUMBER = re.compile(r"\(-?[\d.]+--?[\d.]+\)|[\d.]*\d")
JEWELS = {"Ruby", "Emerald", "Sapphire", "Diamond", *special_mods.TIME_LOST}
ARMOUR = ("Body_Armours", "Boots", "Gloves", "Helmets", "Bucklers", "Crest_Shields", "Targes", "Tower_Shields", "Foci")
CATALYSTS = {
    "Attribute": "attribute", "Armour, Evasion and Energy Shield": "defences", "Lightning": "lightning", "Life": "life",
    "Minion": "minion", "Attack": "attack", "Physical": "physical", "Caster": "caster", "Fire": "fire", "Chaos": "chaos",
    "Mana": "mana", "Speed": "speed", "Cold": "cold",
}
# The same modifier, worded differently for 1 and for more.
ONE_SERIES = {"AdditionalAmmo", "GrenadeCooldownUse"}
# The runes that change what an item can have
RUNES = ("Serle's Triumph", "Astrid's Creativity", *special_mods.MORE, *special_mods.ALDUR.values(), "Atziri's Soul Core of Inoculation")
# What each material is for, by the item it goes on.
KINDS = {
    "jewellery": ("Collarbone", ("Vermilion Gold", "Auric Gold", "Eternal Gold")),
    "belt": ("Collarbone", ("Scarlet Hide", "Incurable Hide", "Undying Hide")),
    "armour": ("Rib", ("Scarlet Hide", "Incurable Hide", "Undying Hide")),
    "weapon": ("Jawbone", ("Crimson Iron", "Sanguine Iron", "Sovereign Iron")),
    "jewel": ("Cranium", ("Raw Bloodstone", None, None)),
    "flask": (None, (None, None, None)),
}


def kind(page: str) -> str:
    if page in ("Rings", "Amulets"):
        return "jewellery"
    if page == "Belts":
        return "belt"
    if page in JEWELS:
        return "jewel"
    if page in ("Life_Flasks", "Mana_Flasks", "Charms"):
        return "flask"
    return "armour" if page.startswith(ARMOUR) else "weapon"


def series(text: str) -> str:
    """The text without its numbers, which every tier shares."""
    return NUMBER.sub("#", text)


def size(text: str) -> float:
    """How strong a modifier is, for comparing tiers of one series."""
    return sum(sum(map(float, re.findall(r"[\d.]*\d", part))) / (2 if "(" in part else 1) for part in NUMBER.findall(text))


def nice(page: str) -> str:
    for base in ARMOUR[:4]:
        if page.startswith(base):
            kinds = {"str": "Armour", "dex": "Evasion", "int": "Energy Shield"}
            return f"{base.replace('_', ' ')} ({', '.join(kinds[k] for k in page[len(base) + 1:].split('_'))})"
    return page.replace("_", " ")


def main(weights_file: str, materials_file: str, game_file: str, repoe: str) -> None:
    weights = json.loads(Path(weights_file).read_text("utf-8"))
    materials = json.loads(Path(materials_file).read_text("utf-8"))["materials"]
    game = json.loads(Path(game_file).read_text("utf-8"))
    special = json.loads((Path(repoe) / "mods.json").read_text("utf-8"))
    types = json.loads((OUT.parent / "craft_rules.json").read_text("utf-8"))["types"]
    tags = {mod["id"]: mod["tg"] for mod in game["mods"]}
    prices = {name: m["price_ex"] for name, m in materials.items()
              if m.get("price_ex") and (name in RUNES or m["group"] in ("Currency", "Ritual", "Abyss", "Essences", "Verisium", "Breach", "Forgemarks", "Delirium")
                                   or name.endswith(" Flux") and name != "Perfect Flux")}
    items = {}
    desecrated = {}
    everything = dict(weights["items"])
    for page in special_mods.TIME_LOST:
        types[page], everything[page], desecrated[page] = special_mods.time_lost(page, special)
    for page, mods in everything.items():
        group, own = kind(page), set(types[page])
        mods = mods + special_mods.add_runes(mods, own, special)
        found: dict = {}
        known = [m["weight"] for m in mods if m["weight"]]
        guess = round(statistics.median(known)) if known else 1000
        kin: dict = {}  # a modifier of the same family is a better guess
        for m in mods:
            if m["weight"]:
                kin.setdefault((m["side"], m["family"]), []).append(m["weight"])
        for m in mods:
            key = m["family"] if m["family"] in ONE_SERIES else series(m["text"])
            entry = found.setdefault((m["side"], m["family"], key, m.get("rune", "")), {
                "side": 0 if m["side"] == "prefix" else 1, "family": m["family"], "tags": m["tags"] if "tags" in m else tags.get(m["id"], []), "tiers": []}
                | ({"rune": m["rune"]} if "rune" in m else {}))
            source = "unknown" if not m["weight"] else m["source"].split("+")[0]
            entry["tiers"].append([m["level"], m["text"], m["weight"] or round(statistics.median(kin.get((m["side"], m["family"]), [guess]))), source])
        for entry in found.values():
            entry["tiers"].sort(key=lambda t: (-t[0], -size(t[1])))
        pool = [entry for entry in found.values() if "rune" not in entry]
        by_key = {(side == "suffix", series_): i for i, (side, _, series_, _) in enumerate(key for key in found if not key[3])}
        # Desecrated modifiers
        pool += desecrated.get(page, [])
        for index, _ in game["pages"].get(page, {"des": []})["des"]:
            mod = game["mods"][index]
            lich = next((t[:-4].title() for t in mod["tg"] if t in ("amanamu_mod", "kurgal_mod", "ulaman_mod")), "")
            pool.append({"side": 0 if mod["g"] == "prefix" else 1, "family": mod["f"][0], "tags": [], "lich": lich,
                         "desecrated": True, "tiers": [[mod["l"], fill(mod), 0, "desecrated"]]})
        # Essences and alloys
        essences = []
        place = page.replace("_", " ")
        known_essences = game["pages"].get(page, {"ess": {}})["ess"]
        for name, m in materials.items():
            if name == "Essence of the Abyss" or name not in prices:
                continue
            for gives in m.get("gives") or []:
                if place not in gives["gear"] or not gives["mod"]:
                    continue
                suffix = gives["side"] == "suffix"
                swap = "Removes a random" in m["does"]
                index = known_essences.get(name)
                family = game["mods"][index]["f"][0] if index is not None else name
                at = by_key.get((suffix, series(gives["mod"])))
                if at is None and not swap:  # a few are worded for another kind of armour
                    same = [i for i, e in enumerate(pool) if e["family"] == family and e["side"] == suffix and "desecrated" not in e]
                    at = same[0] if len(same) == 1 else None
                if at is not None and pool[at].get("only"):
                    tier = [gives["mod_level"], gives["mod"], 0, "essence"]
                    if tier[1] not in [t[1] for t in pool[at]["tiers"]]:
                        pool[at]["tiers"].append(tier)
                elif at is not None:
                    if swap:
                        mine = size(gives["mod"])
                        tier = next((i for i, t in enumerate(pool[at]["tiers"]) if size(t[1]) <= mine + 1e-6), None)
                    else:
                        tier = next((i for i, t in enumerate(pool[at]["tiers"]) if t[0] <= gives["mod_level"]), None)
                    if tier is None:
                        tier = len(pool[at]["tiers"]) - 1
                else:
                    at, tier = len(pool), [gives["mod_level"], gives["mod"], 0, "essence"]
                    by_key[suffix, series(gives["mod"])] = at
                    pool.append({"side": int(suffix), "family": family, "tags": [], "only": True,
                                 "tiers": [tier]})
                essences.append({"name": name, "swap": int(swap), "mod": at, "tier": tier, "level": gives["mod_level"]})
                break
        for name, given, emotion in special_mods.gifts(page, own):
            first = len(essences)
            for suffix, text, level in given:
                at = by_key.get((bool(suffix), series(text)))
                if at is None:
                    at, tier = len(pool), [level, text, 0, "emotion" if emotion else "essence"]
                    by_key[bool(suffix), series(text)] = at
                    pool.append({"side": suffix, "family": name, "tags": [], "only": True, "tiers": [tier]})
                elif pool[at].get("only"):
                    tier = [level, text, 0, "essence"]
                    if text not in [t[1] for t in pool[at]["tiers"]]:
                        pool[at]["tiers"].append(tier)
                else:
                    tier = next((i for i, t in enumerate(pool[at]["tiers"]) if size(t[1]) <= size(text) + 1e-6), len(pool[at]["tiers"]) - 1)
                essences.append({"name": name, "swap": 1, "mod": at, "tier": tier, "level": level} | ({"emotion": True} if emotion else {}))
            if len(essences) > first + 1:  # it gives a prefix or a suffix
                essences[first]["either"] = True
                essences[first + 1]["either"] = True
        pool += [entry for entry in found.values() if "rune" in entry]
        pool += special_mods.blood(own, special) + special_mods.otherworldly(own, special)
        special_mods.add_kin(pool, bool(own & {"weapon", "wand", "staff", "sceptre"}))
        for entry in pool:
            if entry.get("only") and not entry.get("made"):
                entry["tiers"].sort(key=lambda t: -size(t[1]))
        for essence in essences:
            if isinstance(essence["tier"], list):
                essence["tier"] = [t[1] for t in pool[essence["mod"]]["tiers"]].index(essence["tier"][1])
        bone, forge = KINDS[group]
        entry = {"name": nice(page), "kind": group, "mods": pool, "essences": essences,
                 "cap": {"jewel": 2, "flask": 0}.get(group, 3), "bone": bone, "forge": forge,
                 "liches": int(group in ("jewellery", "belt", "weapon")), "catalysts": {}}
        if group in ("jewellery", "jewel"):
            for name, m in materials.items():
                hit = re.search(r"enhances (.+) modifiers on a (ring|jewel)", m.get("does") or "")
                if hit and (hit[2] == "jewel") == (group == "jewel") and name in prices:
                    entry["catalysts"][CATALYSTS[hit[1]]] = name
        entry["sockets"] = special_mods.sockets(own)
        entry["level_35"] = next((f"Sanguar {what}" for what, tags_ in (("Resin", {"weapon", "wand", "staff", "sceptre", "quiver"}), ("Thread", {"armour", "belt"}), ("Oil", {"amulet", "ring"})) if own & tags_), "")
        entry |= special_mods.corruption(page, own, special) if group != "flask" else {}
        items[page] = entry
    # Grasping Mail can roll what rings roll too, and takes their catalysts
    mail, ring = copy.deepcopy(items["Body_Armours_str_dex_int"]), items["Rings"]
    mail["name"] = special_mods.MAIL
    have = {(mod["side"], series(mod["tiers"][0][1])) for mod in mail["mods"]}
    mail["mods"] += [dict(mod) for mod in ring["mods"] if not any(mod.get(mark) for mark in ("desecrated", "only", "rune")) and (mod["side"], series(mod["tiers"][0][1])) not in have]
    mail["catalysts"] = dict(ring["catalysts"])
    items["Grasping_Mail"] = mail
    data = {"game_version": weights["game_version"], "prices_from": "2026-12-31", "weights_from": weights["checked"], "divine": materials["Divine Orb"]["price_ex"],
            "turns": {"resistance": special_mods.FLUXES, "damage": special_mods.ALDUR}, "credit": weights["credit"], "licence": weights["licence"], "prices": prices, "items": items}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(OUT, OUT.stat().st_size, len(items))


def fill(mod: dict) -> str:
    """The modifier's text with its numbers put in."""
    def one(hit: re.Match) -> str:
        low, high = (mod["r"][int(hit[1])] + [None])[:2] if isinstance(mod["r"][int(hit[1])], list) else (mod["r"][int(hit[1])],) * 2
        return f"({low}-{high})" if high is not None and low != high else f"{low}"
    return re.sub(r"\{(\d+)\}", one, mod["t"])


if __name__ == "__main__":
    main(*sys.argv[1:])
