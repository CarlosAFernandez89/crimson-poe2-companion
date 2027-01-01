"""Packs everything the crafting solver needs into poe2_companion/data/crafting.json.

    python tools/build_craft_data.py weights.json materials.json game.json

weights.json    modifier weights per item type (poe2db, CC BY-NC-SA 3.0)
materials.json  what each crafting material does, and its price
game.json       public/data/game.json of the crafted-exile project (MIT), for the modifier
                tags, the desecrated modifiers and what each essence gives
"""

import json
import re
import statistics
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "poe2_companion" / "data" / "crafting.json"
NUMBER = re.compile(r"\(-?[\d.]+--?[\d.]+\)|[\d.]*\d")
JEWELS = {"Ruby", "Emerald", "Sapphire", "Diamond"}
ARMOUR = ("Body_Armours", "Boots", "Gloves", "Helmets", "Bucklers", "Crest_Shields", "Targes", "Tower_Shields", "Foci")
CATALYSTS = {
    "Attribute": "attribute", "Armour, Evasion and Energy Shield": "defences", "Lightning": "lightning", "Life": "life",
    "Minion": "minion", "Attack": "attack", "Physical": "physical", "Caster": "caster", "Fire": "fire", "Chaos": "chaos",
    "Mana": "mana", "Speed": "speed", "Cold": "cold",
}
# The same modifier, worded differently for 1 and for more.
ONE_SERIES = {"AdditionalAmmo", "GrenadeCooldownUse"}
RUNES = ("Serle's Triumph", "Astrid's Creativity")  # the ones that change how many modifiers fit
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


def main(weights_file: str, materials_file: str, game_file: str) -> None:
    weights = json.loads(Path(weights_file).read_text("utf-8"))
    materials = json.loads(Path(materials_file).read_text("utf-8"))["materials"]
    game = json.loads(Path(game_file).read_text("utf-8"))
    tags = {mod["id"]: mod["tg"] for mod in game["mods"]}
    prices = {name: m["price_ex"] for name, m in materials.items()
              if m.get("price_ex") and (name in RUNES or m["group"] in ("Currency", "Ritual", "Abyss", "Essences", "Verisium", "Breach", "Forgemarks"))}
    items = {}
    for page, mods in weights["items"].items():
        group = kind(page)
        found: dict = {}
        known = [m["weight"] for m in mods if m["weight"]]
        guess = round(statistics.median(known)) if known else 1000
        kin: dict = {}  # a modifier of the same family is a better guess
        for m in mods:
            if m["weight"]:
                kin.setdefault((m["side"], m["family"]), []).append(m["weight"])
        for m in mods:
            key = m["family"] if m["family"] in ONE_SERIES else series(m["text"])
            entry = found.setdefault((m["side"], m["family"], key), {
                "side": 0 if m["side"] == "prefix" else 1, "family": m["family"], "tags": tags.get(m["id"], []), "tiers": []})
            source = "unknown" if not m["weight"] else m["source"].split("+")[0]
            entry["tiers"].append([m["level"], m["text"], m["weight"] or round(statistics.median(kin.get((m["side"], m["family"]), [guess]))), source])
        pool = list(found.values())
        for entry in pool:
            entry["tiers"].sort(key=lambda t: (-t[0], -size(t[1])))
        by_key = {(side == "suffix", series_): i for i, (side, _, series_) in enumerate(found)}
        # Desecrated modifiers
        for index, _ in game["pages"][page]["des"]:
            mod = game["mods"][index]
            lich = next((t[:-4].title() for t in mod["tg"] if t in ("amanamu_mod", "kurgal_mod", "ulaman_mod")), "")
            pool.append({"side": 0 if mod["g"] == "prefix" else 1, "family": mod["f"][0], "tags": [], "lich": lich,
                         "desecrated": True, "tiers": [[mod["l"], fill(mod), 0, "desecrated"]]})
        # Essences and alloys
        essences = []
        place = page.replace("_", " ")
        for name, m in materials.items():
            if name == "Essence of the Abyss" or name not in prices:
                continue
            for gives in m.get("gives") or []:
                if place not in gives["gear"] or not gives["mod"]:
                    continue
                suffix = gives["side"] == "suffix"
                swap = "Removes a random" in m["does"]
                index = game["pages"][page]["ess"].get(name)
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
        for entry in pool:
            if entry.get("only"):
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
        items[page] = entry
    data = {"game_version": weights["game_version"], "prices_from": "2026-12-31", "weights_from": weights["checked"], "divine": materials["Divine Orb"]["price_ex"],
            "credit": weights["credit"], "licence": weights["licence"], "prices": prices, "items": items}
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
