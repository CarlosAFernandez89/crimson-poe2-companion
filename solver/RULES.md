# What changes how crafting works

Made by `tools/build_craft_rules.py`. Change the lists in there, not this page.

## Lines on an item

| Line | What it means | Planner |
|---|---|---|
| `# (Prefix\|Suffix) Modifiers? allowed` | Changes how many prefixes or suffixes fit | follows it |
| `Can have # additional Crafted Modifiers?` | An item can have more modifiers from essences and alloys | follows it |
| `Can be modified while Corrupted` | Being corrupted doesn't matter | follows it |
| `Can have (# additional Instilled Modifiers\|a second Instilled Modifier)` | More enchantments, which take no prefix or suffix | nothing to do |
| `(#% to )?Maximum Quality.*` | More quality makes Omen of Catalysing Exaltation help more | follows it |
| `Catalysts can be applied to this item` | Catalysts work here too | follows it |
| `Can roll Ring Modifiers` | Grasping Mail. It can roll what rings can | follows it |
| `Can roll \w+ modifiers` | A special rune is in it, and more modifiers can roll | follows it |
| `(Transforms\|When socketed, transforms) all .* modifiers.*` | A rune of Aldur was in it, and turned its elemental modifiers | follows it |
| `Bears the Mark of the Abyssal Lord` | The next bone replaces this modifier | can't plan this item yet, and says so |
| `Can have up to # Crafted Modifiers` | An item can have more modifiers from essences and alloys | can't plan this item yet, and says so |
| `Gems (can be )?Socketed in .*\|Has no Sockets\|Has one socket of each colour` | Left over from the first game | nothing to do |
| `Corrupting will always result in change` | A Vaal Orb always changes something | follows it |
| `Has (#\|1) Sockets?\|# to maximum Sockets` | How many runes fit | follows it |
| `This item gains bonuses from Socketed .*` | This base can have a socket, so it can hold a rune | follows it |
| `Destroys all Augment Sockets on the item to create a Jewel Socket` | Sockets take no prefix or suffix | nothing to do |
| `Only (Runes\|Soul Cores) can be Socketed in this item` | Sockets take no prefix or suffix | nothing to do |

## Bases with their own rules

| Base | Prefixes and suffixes | Augment sockets | Can never roll |
|---|---|---|---|
| Absent Amulet | 2 and 2 | 0 |  |
| Ashen Staff | 3 and 3 | 2 | to Level of all Cold Spell Skills, to Level of all Lightning Spell Skills, to Level of all Chaos Spell Skills, to Level of all Physical Spell Skills, increased Freeze Buildup, increased chance to Shock, chance when you gain a Power Charge to gain an additional Power Charge, increased Withered Magnitude, increased Decay inflicted |
| Bone Wand | 3 and 3 | 1 | to Level of all Fire Spell Skills, to Level of all Cold Spell Skills, to Level of all Lightning Spell Skills, to Level of all Chaos Spell Skills, increased Flammability Magnitude, increased Freeze Buildup, increased chance to Shock, increased Withered Magnitude, increased Decay inflicted, increased Exposure Effect, to maximum number of Elemental Infusions |
| Breach Ring | 3 and 3 | 0 |  |
| Corona Amulet | 3 and 3 | 1 |  |
| Distorted Amulet | 3 and 2 | 0 |  |
| Druidic Staff | 3 and 3 | 2 | to Level of all Fire Spell Skills, to Level of all Cold Spell Skills, to Level of all Lightning Spell Skills, to Level of all Chaos Spell Skills, increased Flammability Magnitude, increased Freeze Buildup, increased chance to Shock, increased Withered Magnitude, increased Decay inflicted, increased Exposure Effect, to maximum number of Elemental Infusions |
| Dusk Amulet | 4 and 2 | 0 |  |
| Dusk Ring | 4 and 2 | 0 |  |
| Frigid Wand | 3 and 3 | 1 | to Level of all Fire Spell Skills, to Level of all Lightning Spell Skills, to Level of all Chaos Spell Skills, to Level of all Physical Spell Skills, increased Flammability Magnitude, increased chance to Shock, chance when you gain a Power Charge to gain an additional Power Charge, increased Withered Magnitude, increased Decay inflicted |
| Galvanic Wand | 3 and 3 | 1 | to Level of all Fire Spell Skills, to Level of all Cold Spell Skills, to Level of all Chaos Spell Skills, to Level of all Physical Spell Skills, increased Flammability Magnitude, increased Freeze Buildup, chance when you gain a Power Charge to gain an additional Power Charge, increased Withered Magnitude, increased Decay inflicted |
| Gelid Staff | 3 and 3 | 2 | to Level of all Fire Spell Skills, to Level of all Lightning Spell Skills, to Level of all Chaos Spell Skills, to Level of all Physical Spell Skills, increased Flammability Magnitude, increased chance to Shock, chance when you gain a Power Charge to gain an additional Power Charge, increased Withered Magnitude, increased Decay inflicted |
| Gloam Amulet | 2 and 4 | 0 |  |
| Gloam Ring | 2 and 4 | 0 |  |
| Grasping Ring | 3 and 3 | 1 |  |
| Kalguuran Forgehammer | 3 and 3 | 3 |  |
| Kalguuran Shortsword | 3 and 3 | 2 |  |
| Lament Amulet | 2 and 3 | 0 |  |
| Paralysing Staff | 3 and 3 | 2 | to Level of all Fire Spell Skills, to Level of all Cold Spell Skills, to Level of all Chaos Spell Skills, to Level of all Physical Spell Skills, increased Flammability Magnitude, increased Freeze Buildup, chance when you gain a Power Charge to gain an additional Power Charge, increased Withered Magnitude, increased Decay inflicted |
| Penumbra Amulet | 5 and 1 | 0 |  |
| Penumbra Ring | 5 and 1 | 0 |  |
| Portent Amulet | 3 and 2 | 0 |  |
| Pyrophyte Staff | 3 and 3 | 2 | to Level of all Cold Spell Skills, to Level of all Lightning Spell Skills, to Level of all Chaos Spell Skills, to Level of all Physical Spell Skills, increased Freeze Buildup, increased chance to Shock, chance when you gain a Power Charge to gain an additional Power Charge, increased Withered Magnitude, increased Decay inflicted |
| Reaping Staff | 3 and 3 | 2 | to Level of all Fire Spell Skills, to Level of all Cold Spell Skills, to Level of all Lightning Spell Skills, to Level of all Chaos Spell Skills, increased Flammability Magnitude, increased Freeze Buildup, increased chance to Shock, increased Withered Magnitude, increased Decay inflicted, increased Exposure Effect, to maximum number of Elemental Infusions |
| Refined Breach Ring | 3 and 3 | 0 |  |
| Rending Staff | 3 and 3 | 2 | to Level of all Fire Spell Skills, to Level of all Cold Spell Skills, to Level of all Lightning Spell Skills, to Level of all Physical Spell Skills, increased Flammability Magnitude, increased Freeze Buildup, increased chance to Shock, chance when you gain a Power Charge to gain an additional Power Charge, increased Exposure Effect, to maximum number of Elemental Infusions |
| Runeforged Kalguuran Forgehammer | 3 and 3 | 3 |  |
| Runemastered Spiritbone Crown | 3 and 3 | 3 |  |
| Runic Shortsword | 3 and 3 | 2 |  |
| Searing Wand | 3 and 3 | 1 | to Level of all Cold Spell Skills, to Level of all Lightning Spell Skills, to Level of all Chaos Spell Skills, to Level of all Physical Spell Skills, increased Freeze Buildup, increased chance to Shock, chance when you gain a Power Charge to gain an additional Power Charge, increased Withered Magnitude, increased Decay inflicted |
| Stalking Belt | 3 and 3 | 1 |  |
| Tenebrous Amulet | 1 and 5 | 0 |  |
| Tenebrous Ring | 1 and 5 | 0 |  |
| Trarthan Cannon | 3 and 3 | 2 | Loads  additional bolts |
| Twisted Amulet | 2 and 3 | 0 |  |
| Volatile Wand | 3 and 3 | 1 | to Level of all Cold Spell Skills, to Level of all Lightning Spell Skills, to Level of all Chaos Spell Skills, to Level of all Physical Spell Skills, increased Freeze Buildup, increased chance to Shock, chance when you gain a Power Charge to gain an additional Power Charge, increased Withered Magnitude, increased Decay inflicted |
| Voltaic Staff | 3 and 3 | 2 | to Level of all Fire Spell Skills, to Level of all Cold Spell Skills, to Level of all Chaos Spell Skills, to Level of all Physical Spell Skills, increased Flammability Magnitude, increased Freeze Buildup, chance when you gain a Power Charge to gain an additional Power Charge, increased Withered Magnitude, increased Decay inflicted |
| Withered Wand | 3 and 3 | 1 | to Level of all Fire Spell Skills, to Level of all Cold Spell Skills, to Level of all Lightning Spell Skills, to Level of all Physical Spell Skills, increased Flammability Magnitude, increased Freeze Buildup, increased chance to Shock, chance when you gain a Power Charge to gain an additional Power Charge, increased Exposure Effect, to maximum number of Elemental Infusions |

## Materials: the planner uses these (239)

| Material | Works on | Needs | Notes |
|---|---|---|---|
| Adaptive Alloy | gloves, sceptre, staff, wand | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Adaptive Catalyst | amulet, ring, ring_modifiers |  | Adds quality that enhances Attribute modifiers on a ring or amulet Replaces other quality types |
| Altered Collarbone | amulet, belt, ring | rare | Desecrates a Rare Amulet, Ring or Belt with a chance for otherworldly modifiers |
| Ancient Collarbone | amulet, belt, ring | rare | Desecrates a Rare Amulet, Ring or Belt |
| Ancient Concentrated Liquid Fear | dexjewel radius_jewel, intjewel radius_jewel, radius_jewel strjewel | rare | Removes a random modifer and Augments a Rare Time-Lost Jewel with a new guaranteed Crafted modifier |
| Ancient Concentrated Liquid Isolation | dexjewel radius_jewel, intjewel radius_jewel, radius_jewel strjewel | rare | Removes a random modifer and Augments a Rare Time-Lost Jewel with a new guaranteed Crafted modifier |
| Ancient Concentrated Liquid Suffering | dexjewel radius_jewel, intjewel radius_jewel, radius_jewel strjewel | rare | Removes a random modifer and Augments a Rare Time-Lost Jewel with a new guaranteed Crafted modifier |
| Ancient Diluted Liquid Greed | dexjewel radius_jewel, intjewel radius_jewel, radius_jewel strjewel | rare | Removes a random modifer and Augments a Rare Time-Lost Jewel with a new guaranteed Crafted modifier |
| Ancient Diluted Liquid Guilt | dexjewel radius_jewel, intjewel radius_jewel, radius_jewel strjewel | rare | Removes a random modifer and Augments a Rare Time-Lost Jewel with a new guaranteed Crafted modifier |
| Ancient Diluted Liquid Ire | dexjewel radius_jewel, intjewel radius_jewel, radius_jewel strjewel | rare | Removes a random modifer and Augments a Rare Time-Lost Jewel with a new guaranteed Crafted modifier |
| Ancient Jawbone | onehand, quiver, staff, weapon | rare | Desecrates a Rare Weapon or Quiver |
| Ancient Liquid Despair | dexjewel radius_jewel, intjewel radius_jewel, radius_jewel strjewel | rare | Removes a random modifer and Augments a Rare Time-Lost Jewel with a new guaranteed Crafted modifier |
| Ancient Liquid Disgust | dexjewel radius_jewel, intjewel radius_jewel, radius_jewel strjewel | rare | Removes a random modifer and Augments a Rare Time-Lost Jewel with a new guaranteed Crafted modifier |
| Ancient Liquid Envy | dexjewel radius_jewel, intjewel radius_jewel, radius_jewel strjewel | rare | Removes a random modifer and Augments a Rare Time-Lost Jewel with a new guaranteed Crafted modifier |
| Ancient Liquid Paranoia | dexjewel radius_jewel, intjewel radius_jewel, radius_jewel strjewel | rare | Removes a random modifer and Augments a Rare Time-Lost Jewel with a new guaranteed Crafted modifier |
| Ancient Potent Liquid Contempt | radius_jewel | rare | Removes a random modifer and Augments a Rare Time-Lost Jewel with a new guaranteed Crafted Fractured modifier |
| Ancient Potent Liquid Ferocity | radius_jewel | rare | Removes a random modifer and Augments a Rare Time-Lost Jewel with a new guaranteed Crafted modifier |
| Ancient Potent Liquid Melancholy | radius_jewel | rare | Removes a random modifer and Augments a Rare Time-Lost Jewel with a new guaranteed Crafted modifier |
| Ancient Rib | armour | rare | Desecrates a Rare Armour |
| Architect's Orb | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon |  | Modifies a Corrupted Equipment or Jewel item unpredictably or destroys it |
| Astrid's Creativity | amulet, armour, belt, onehand, quiver, ring, staff, weapon |  | All: Can have 1 additional Crafted Modifier |
| Atziri's Soul Core of Inoculation | boots |  | Boots: Corrupting will always result in change / +2% to Chaos Resistance for each Corrupted Item Equipped |
| Auric Gold | amulet, ring |  | Applies a Greater Forgemark in place of a modifier of your choice on an Amulet or Ring |
| Betrayal of Aldur | onehand, staff, weapon | rare | Martial Or Caster Weapon: Transforms all Fire, Cold and Lightning modifiers on the item into equivalent Chaos modifiers |
| Blazing Flux | amulet, armour, basic_jewel, belt, ring |  | Transforms a random Cold or Lightning Resistance modifier on an item to an equivalent Fire Resistance modifier |
| Bloodbound Essence | weapon | rare | Removes a random modifier and augments a Rare Martial Weapon with a new guaranteed modifier |
| Bloodvial of Eldra | armour |  | Applies a Bloodmark in place of a suffix modifier of your choice on an Armour Item |
| Bloodvial of Komaki | dagger, mace, ranged, sceptre, spear, staff, sword, talisman, wand, warstaff |  | Applies a Bloodmark in place of a suffix modifier of your choice on a Weapon |
| Bloodvial of Rithva | amulet, ring |  | Applies a Bloodmark in place of a suffix modifier of your choice on an Amulet or Ring |
| Bloodvial of Sevira | amulet, belt |  | Applies a Bloodmark in place of a suffix modifier of your choice on an Amulet or Belt |
| Breath of Aldur | onehand, staff, weapon | rare | Martial Or Caster Weapon: When socketed, transforms all Fire and Lightning modifiers to equivalent Cold modifiers |
| Carapace Catalyst | amulet, ring, ring_modifiers |  | Adds quality that enhances Armour, Evasion and Energy Shield modifiers on a ring or amulet Replaces other quality types |
| Celestial Alloy | axe, dagger, flail, mace, spear, sword, twohand, wand | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Chaos Orb | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon | rare | Removes a random modifier and augments a Rare item with a new random modifier |
| Chayula's Catalyst | amulet, ring, ring_modifiers |  | Adds quality that enhances Chaos modifiers on a ring or amulet Replaces other quality types |
| Chilling Flux | amulet, armour, basic_jewel, belt, ring |  | Transforms a random Fire or Lightning Resistance modifier on an item to an equivalent Cold Resistance modifier |
| Concentrated Liquid Fear | basic_jewel dexjewel, basic_jewel intjewel, basic_jewel strjewel | rare | Removes a random modifer and Augments a Rare Basic Jewel with a new guaranteed Crafted modifier |
| Concentrated Liquid Isolation | basic_jewel | rare | Removes a random modifer and Augments a Rare Basic Jewel with a new guaranteed Crafted modifier |
| Concentrated Liquid Suffering | basic_jewel dexjewel, basic_jewel intjewel, basic_jewel strjewel | rare | Removes a random modifer and Augments a Rare Basic Jewel with a new guaranteed Crafted modifier |
| Crackling Flux | amulet, armour, basic_jewel, belt, ring |  | Transforms a random Fire or Cold Resistance modifier on an item to an equivalent Lightning Resistance modifier |
| Crimson Iron | onehand, quiver, staff, weapon |  | Applies a Forgemark in place of a modifier of your choice on a Weapon or Quiver |
| Cyclonic Alloy | body_armour, boots, gloves, helmet | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Diluted Liquid Greed | basic_jewel dexjewel, basic_jewel intjewel, basic_jewel strjewel | rare | Removes a random modifer and Augments a Rare Basic Jewel with a new guaranteed Crafted modifier |
| Diluted Liquid Guilt | basic_jewel dexjewel, basic_jewel intjewel, basic_jewel strjewel | rare | Removes a random modifer and Augments a Rare Basic Jewel with a new guaranteed Crafted modifier |
| Diluted Liquid Ire | basic_jewel dexjewel, basic_jewel intjewel, basic_jewel strjewel | rare | Removes a random modifer and Augments a Rare Basic Jewel with a new guaranteed Crafted modifier |
| Esh's Catalyst | amulet, ring, ring_modifiers |  | Adds quality that enhances Lightning modifiers on a ring or amulet Replaces other quality types |
| Essence of Abrasion | axe, dagger, flail, mace, spear, sword, twohand weapon | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Essence of Alacrity | focus, staff, wand | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Essence of Battle | axe, dagger, flail, mace, spear, sword, twohand weapon | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Essence of Command | sceptre | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Essence of Delirium | body_armour | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Essence of Electricity | axe, dagger, flail, mace, spear, sword, twohand weapon | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Essence of Enhancement | armour | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Essence of Flames | axe, dagger, flail, mace, spear, sword, twohand weapon | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Essence of Grounding | amulet, armour, belt, ring | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Essence of Haste | axe, dagger, flail, mace, spear, sword, twohand weapon | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Essence of Horror | boots, gloves | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Essence of Hysteria | amulet, armour, belt, quiver, ring | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Essence of Ice | axe, dagger, flail, mace, spear, sword, twohand weapon | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Essence of Insanity | belt | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Essence of Insulation | amulet, armour, belt, ring | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Essence of Opulence | amulet, boots, gloves, helmet, ring | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Essence of Ruin | amulet, armour, belt, ring | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Essence of Seeking | axe, dagger, flail, focus, mace, spear, sword, twohand, wand | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Essence of Sorcery | focus, staff, wand | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Essence of Thawing | amulet, armour, belt, ring | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Essence of the Abyss | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Essence of the Body | amulet, belt, body_armour, boots, gloves, helmet, ring, shield | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Essence of the Breach | amulet, ring | rare | Removes a random modifier and augments a Rare item with a new guaranteed Fractured Crafted modifier |
| Essence of the Infinite | amulet, armour, axe, belt, bow, crossbow, dagger, flail, mace, quiver, ring, sceptre, spear, staff, sword, talisman, wand, warstaff | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Essence of the Mind | amulet, belt, boots, gloves, helmet, ring | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Essence of the Sanguar | staff, wand | rare | Removes a random modifier and augments a Rare Caster Weapon with a new guaranteed modifier |
| Eternal Gold | amulet, ring |  | Applies a Perfect Forgemark in place of a modifier of your choice on an Amulet or Ring |
| Exalted Orb | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon | rare | Augments a Rare item with a new random modifier |
| Expansive Alloy | body_armour, boots, gloves, helmet | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Flesh Catalyst | amulet, ring, ring_modifiers |  | Adds quality that enhances Life modifiers on a ring or amulet Replaces other quality types |
| Fracturing Orb | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon | rare | Fracture a random modifier on a rare item with at least 4 Fracturable modifiers,  locking it in place. |
| Gnawed Collarbone | amulet, belt, ring | rare | Desecrates a Rare Amulet, Ring or Belt |
| Gnawed Jawbone | onehand, quiver, staff, weapon | rare | Desecrates a Rare Weapon or Quiver |
| Gnawed Rib | armour | rare | Desecrates a Rare Armour |
| Greater Chaos Orb | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon | rare | Removes a random modifier and augments a Rare item with a new random modifier |
| Greater Essence of Abrasion | axe, dagger, flail, mace, spear, sword, twohand weapon | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Greater Essence of Alacrity | focus, staff, wand | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Greater Essence of Battle | axe, dagger, flail, gloves, mace, quiver, spear, sword, twohand weapon | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Greater Essence of Command | sceptre | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Greater Essence of Electricity | axe, dagger, flail, mace, spear, sword, twohand weapon | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Greater Essence of Enhancement | armour | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Greater Essence of Flames | axe, dagger, flail, mace, spear, sword, twohand weapon | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Greater Essence of Grounding | amulet, armour, belt, ring | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Greater Essence of Haste | axe, dagger, flail, mace, spear, sword, twohand weapon | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Greater Essence of Ice | axe, dagger, flail, mace, spear, sword, twohand weapon | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Greater Essence of Insulation | amulet, armour, belt, ring | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Greater Essence of Opulence | amulet, boots, gloves, helmet, ring | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Greater Essence of Ruin | amulet, armour, belt, ring | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Greater Essence of Seeking | axe, dagger, flail, focus, mace, spear, sword, twohand, wand | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Greater Essence of Sorcery | focus, staff, wand | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Greater Essence of Thawing | amulet, armour, belt, ring | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Greater Essence of the Body | amulet, belt, body_armour, boots, gloves, helmet, shield | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Greater Essence of the Infinite | amulet, armour, axe, belt, bow, crossbow, dagger, flail, mace, quiver, ring, sceptre, spear, staff, sword, talisman, wand, warstaff | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Greater Essence of the Mind | amulet, belt, boots, gloves, helmet, ring | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Greater Exalted Orb | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon | rare | Augments a Rare item with a new random modifier |
| Greater Orb of Augmentation | any | magic | Augments a Magic item with a new random modifier |
| Greater Orb of Transmutation | any | normal | Upgrades a Normal item to a Magic item with 1 modifier |
| Greater Regal Orb | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon | magic | Upgrades a Magic item to a Rare item, adding 1 modifier |
| Hinekora's Lock | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon |  | Allows an item to foresee the result of the next Currency item used on it Modifying the item in any way removes the ability to foresee |
| Incurable Hide | armour, belt |  | Applies a Greater Forgemark in place of a modifier of your choice on an Armour or Belt |
| Ire of Aldur | onehand, staff, weapon | rare | Martial Or Caster Weapon: Transforms all Fire and Cold modifiers on the item into equivalent Lightning modifiers |
| Kamasa's Orb of Sacrifice | amulet, belt, ring | rare | Upgrades a Corruption Enchantment on a Rare Amulet, Ring or Belt and removes a random Modifier |
| Katla's Gloom | gloves |  | Gloves: Can roll Decay modifiers |
| Kolr's Hunt | gloves |  | Gloves: Can roll Marksman modifiers |
| Kopec's Orb of Sacrifice | armour | rare | Upgrades a Corruption Enchantment on a Rare Armour and removes a random Modifier |
| Lesser Essence of Abrasion | axe, dagger, flail, mace, spear, sword, twohand weapon | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Lesser Essence of Alacrity | focus, staff, wand | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Lesser Essence of Battle | axe, dagger, flail, mace, spear, sword, twohand weapon | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Lesser Essence of Command | sceptre | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Lesser Essence of Electricity | axe, dagger, flail, mace, spear, sword, twohand weapon | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Lesser Essence of Enhancement | armour | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Lesser Essence of Flames | axe, dagger, flail, mace, spear, sword, twohand weapon | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Lesser Essence of Grounding | amulet, armour, belt, ring | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Lesser Essence of Haste | axe, dagger, flail, mace, spear, sword, twohand weapon | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Lesser Essence of Ice | axe, dagger, flail, mace, spear, sword, twohand weapon | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Lesser Essence of Insulation | amulet, armour, belt, ring | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Lesser Essence of Opulence | amulet, boots, gloves, helmet, ring | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Lesser Essence of Ruin | amulet, armour, belt, ring | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Lesser Essence of Seeking | axe, dagger, flail, focus, mace, spear, sword, twohand, wand | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Lesser Essence of Sorcery | focus, staff, wand | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Lesser Essence of Thawing | amulet, armour, belt, ring | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Lesser Essence of the Body | amulet, armour, belt, ring | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Lesser Essence of the Infinite | amulet, armour, axe, belt, bow, crossbow, dagger, flail, mace, quiver, ring, sceptre, spear, staff, sword, talisman, wand, warstaff | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Lesser Essence of the Mind | amulet, belt, boots, gloves, helmet, ring | magic | Upgrades a Magic item to a Rare item, adding a guaranteed modifier |
| Liquid Despair | basic_jewel dexjewel, basic_jewel intjewel, basic_jewel strjewel | rare | Removes a random modifer and Augments a Rare Basic Jewel with a new guaranteed Crafted modifier |
| Liquid Disgust | basic_jewel dexjewel, basic_jewel intjewel, basic_jewel strjewel | rare | Removes a random modifer and Augments a Rare Basic Jewel with a new guaranteed Crafted modifier |
| Liquid Envy | basic_jewel dexjewel, basic_jewel intjewel, basic_jewel strjewel | rare | Removes a random modifer and Augments a Rare Basic Jewel with a new guaranteed Crafted modifier |
| Liquid Paranoia | basic_jewel dexjewel, basic_jewel intjewel, basic_jewel strjewel | rare | Removes a random modifer and Augments a Rare Basic Jewel with a new guaranteed Crafted modifier |
| Medved's Tending | body_armour |  | Body Armour: Can roll Soul modifiers |
| Mystic Alloy | boots, gloves, helmet, quiver, sceptre, staff, wand | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Necrotic Catalyst | amulet, ring, ring_modifiers |  | Adds quality that enhances Minion modifiers on a ring or amulet Replaces other quality types |
| Neural Catalyst | amulet, ring, ring_modifiers |  | Adds quality that enhances Mana modifiers on a ring or amulet Replaces other quality types |
| Omen of Abyssal Echoes | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon |  | While this item is active in your inventory the next time you reveal Desecrated modifiers you can reroll the options once |
| Omen of Catalysing Exaltation | amulet, jewel, ring, ring_modifiers |  | While this item is active in your inventory your next Exalted Orb will consume all Catalyst Quality to increase the chance of the corresponding type of Modifier |
| Omen of Dextral Annulment | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon |  | While this item is active in your inventory your next Orb of Annulment will remove only suffix modifiers |
| Omen of Dextral Crystallisation | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon |  | While this item is active in your inventory your next  Alloy, Perfect or Corrupted Essence will remove only Suffix modifiers |
| Omen of Dextral Erasure | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon |  | While this item is active in your inventory your next Chaos Orb will remove only suffix modifiers |
| Omen of Dextral Exaltation | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon |  | While this item is active in your inventory your next Exalted Orb will add only suffix modifiers |
| Omen of Dextral Necromancy | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon |  | While this item is active in your inventory your next Desecration attempt will add only suffix modifiers |
| Omen of Greater Exaltation | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon |  | While this item is active in your inventory your next Exalted Orb will add two random modifiers |
| Omen of Light | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon |  | While this item is active in your inventory your next Orb of Annulment will remove only Desecrated modifiers |
| Omen of Putrefaction | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon |  | While this item is active in your inventory your next Desecration attempt will replace all modifiers on the item creating an item with up to 6 Unrevealed modifiers and Corrupting the item |
| Omen of Sinistral Annulment | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon |  | While this item is active in your inventory your next Orb of Annulment will remove only prefix modifiers |
| Omen of Sinistral Crystallisation | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon |  | While this item is active in your inventory your next  Alloy, Perfect or Corrupted Essence will remove only Prefix modifiers |
| Omen of Sinistral Erasure | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon |  | While this item is active in your inventory your next Chaos Orb will remove only prefix modifiers |
| Omen of Sinistral Exaltation | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon |  | While this item is active in your inventory your next Exalted Orb will add only prefix modifiers |
| Omen of Sinistral Necromancy | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon |  | While this item is active in your inventory your next Desecration attempt will add only prefix modifiers |
| Omen of Whittling | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon |  | While this item is active in your inventory your next Chaos Orb will remove the lowest level modifier |
| Omen of the Blackblooded | amulet, belt, onehand, quiver, ring, staff, weapon |  | While this item is active in your inventory your next Weapon or Jewellery Desecration attempt will guarantee a random Kurgal modifier |
| Omen of the Liege | amulet, belt, onehand, quiver, ring, staff, weapon |  | While this item is active in your inventory your next Weapon or Jewellery Desecration attempt will guarantee a random Amanamu modifier |
| Omen of the Sovereign | amulet, belt, onehand, quiver, ring, staff, weapon |  | While this item is active in your inventory your next Weapon or Jewellery Desecration attempt will guarantee a random Ulaman modifier |
| Orb of Alchemy | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon | normal or magic | Upgrades a Normal or Magic item to a Rare item with 4 random modifiers |
| Orb of Annulment | any |  | Removes a random modifier from an item |
| Orb of Augmentation | any | magic | Augments a Magic item with a new random modifier |
| Orb of Transmutation | any | normal | Upgrades a Normal item to a Magic item with 1 modifier |
| Passion of Aldur | onehand, staff, weapon | rare | Martial Or Caster Weapon: Transforms all Cold and Lightning modifiers on the item into equivalent Fire modifiers |
| Perfect Chaos Orb | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon | rare | Removes a random modifier and augments a Rare item with a new random modifier |
| Perfect Essence of Abrasion | axe, dagger, flail, mace, spear, sword, twohand weapon | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Perfect Essence of Alacrity | focus, staff, wand | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Perfect Essence of Battle | axe, dagger, flail, mace, spear, sword, twohand weapon | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Perfect Essence of Command | sceptre | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Perfect Essence of Electricity | axe, dagger, flail, mace, spear, sword, twohand weapon | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Perfect Essence of Enhancement | amulet | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Perfect Essence of Flames | axe, dagger, flail, mace, spear, sword, twohand weapon | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Perfect Essence of Grounding | gloves | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Perfect Essence of Haste | axe, dagger, flail, mace, spear, sword, twohand weapon | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Perfect Essence of Ice | axe, dagger, flail, mace, spear, sword, twohand weapon | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Perfect Essence of Insulation | belt | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Perfect Essence of Opulence | gloves | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Perfect Essence of Ruin | body_armour | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Perfect Essence of Seeking | body_armour | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Perfect Essence of Sorcery | staff, wand | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Perfect Essence of Thawing | helmet | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Perfect Essence of the Body | body_armour | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Perfect Essence of the Infinite | amulet | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Perfect Essence of the Mind | ring | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Perfect Exalted Orb | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon | rare | Augments a Rare item with a new random modifier |
| Perfect Orb of Augmentation | any | magic | Augments a Magic item with a new random modifier |
| Perfect Orb of Transmutation | any | normal | Upgrades a Normal item to a Magic item with 1 modifier |
| Perfect Regal Orb | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon | magic | Upgrades a Magic item to a Rare item, adding 1 modifier |
| Potent Liquid Contempt | basic_jewel | rare | Removes a random modifer and Augments a Rare Basic Jewel with a new guaranteed Crafted Fractured modifier |
| Potent Liquid Ferocity | basic_jewel | rare | Removes a random modifer and Augments a Rare Basic Jewel with a new guaranteed Crafted modifier |
| Potent Liquid Melancholy | basic_jewel dexjewel, basic_jewel intjewel, basic_jewel strjewel | rare | Removes a random modifer and Augments a Rare Basic Jewel with a new guaranteed Crafted modifier |
| Preserved Collarbone | amulet, belt, ring | rare | Desecrates a Rare Amulet, Ring or Belt |
| Preserved Cranium | jewel | rare | Desecrates a Rare Jewel |
| Preserved Jawbone | onehand, quiver, staff, weapon | rare | Desecrates a Rare Weapon or Quiver |
| Preserved Rib | armour | rare | Desecrates a Rare Armour |
| Prismatic Alloy | axe, dagger, flail, focus, gloves, mace, sceptre, spear, sword, twohand, wand | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Protective Alloy | axe, belt, dagger, flail, mace, sceptre, shield, spear, sword, twohand, wand | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Raw Bloodstone | jewel |  | Applies a Forgemark in place of a modifier of your choice on a Jewel |
| Reaver Catalyst | amulet, ring, ring_modifiers |  | Adds quality that enhances Attack modifiers on a ring or amulet Replaces other quality types |
| Refined Adaptive Catalyst | jewel |  | Adds quality that enhances Attribute modifiers on a jewel Replaces other quality types |
| Refined Carapace Catalyst | jewel |  | Adds quality that enhances Armour, Evasion and Energy Shield modifiers on a jewel Replaces other quality types |
| Refined Chayula's Catalyst | jewel |  | Adds quality that enhances Chaos modifiers on a jewel Replaces other quality types |
| Refined Esh's Catalyst | jewel |  | Adds quality that enhances Lightning modifiers on a jewel Replaces other quality types |
| Refined Flesh Catalyst | jewel |  | Adds quality that enhances Life modifiers on a jewel Replaces other quality types |
| Refined Necrotic Catalyst | jewel |  | Adds quality that enhances Minion modifiers on a jewel Replaces other quality types |
| Refined Neural Catalyst | jewel |  | Adds quality that enhances Mana modifiers on a jewel Replaces other quality types |
| Refined Reaver Catalyst | jewel |  | Adds quality that enhances Attack modifiers on a jewel Replaces other quality types |
| Refined Sibilant Catalyst | jewel |  | Adds quality that enhances Caster modifiers on a jewel Replaces other quality types |
| Refined Skittering Catalyst | jewel |  | Adds quality that enhances Speed modifiers on a jewel Replaces other quality types |
| Refined Tul's Catalyst | jewel |  | Adds quality that enhances Cold modifiers on a jewel Replaces other quality types |
| Refined Uul-Netol's Catalyst | jewel |  | Adds quality that enhances Physical modifiers on a jewel Replaces other quality types |
| Refined Xoph's Catalyst | jewel |  | Adds quality that enhances Fire modifiers on a jewel Replaces other quality types |
| Regal Orb | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon | magic | Upgrades a Magic item to a Rare item, adding 1 modifier |
| Runic Alloy | amulet, belt, ring | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Sanguar Oil | amulet, ring |  | Apply an Upgrading Forgemark to a modifier of your choice on an Amulet or Ring, allowing you to upgrade the tier of the modifier at the Reforging Bench |
| Sanguar Resin | onehand, quiver, staff, weapon |  | Apply an Upgrading Forgemark to a modifier of your choice on a Weapon or Quiver, allowing you to upgrade the tier of the modifier at the Reforging Bench |
| Sanguar Thread | armour, belt |  | Apply an Upgrading Forgemark to a modifier of your choice on an Armour or Belt, allowing you to upgrade the tier of the modifier at the Reforging Bench |
| Sanguine Iron | onehand, quiver, staff, weapon |  | Applies a Greater Forgemark in place of a modifier of your choice on a Weapon or Quiver |
| Scarlet Hide | armour, belt |  | Applies a Forgemark in place of a modifier of your choice on an Armour or Belt |
| Serle's Triumph | amulet, armour, belt, onehand, quiver, ring, staff, weapon |  | All: +1 Suffix Modifier allowed |
| Sibilant Catalyst | amulet, ring, ring_modifiers |  | Adds quality that enhances Caster modifiers on a ring or amulet Replaces other quality types |
| Skittering Catalyst | amulet, ring, ring_modifiers |  | Adds quality that enhances Speed modifiers on a ring or amulet Replaces other quality types |
| Sovereign Alloy | amulet, armour, axe, belt, dagger, flail, mace, ring, sceptre, spear, sword, twohand, wand | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Sovereign Iron | onehand, quiver, staff, weapon |  | Applies a Perfect Forgemark in place of a modifier of your choice on a Weapon or Quiver |
| Swift Alloy | focus, gloves, ring, shield | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| The Runebinder's Alloy | bow, crossbow, sceptre, staff, wand | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| The Runefather's Alloy | mace, spear, talisman, warstaff | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Thrud's Might | onehand, staff, weapon |  | Martial Or Caster Weapon: Can roll Destruction modifiers |
| Transcendent Alloy | axe, dagger, flail, focus, mace, spear, sword, twohand, wand | rare | Removes a random modifier and augments a Rare item with a new guaranteed modifier |
| Tul's Catalyst | amulet, ring, ring_modifiers |  | Adds quality that enhances Cold modifiers on a ring or amulet Replaces other quality types |
| Uhtred's Sidereus | boots |  | Boots: Can roll Chronomancy modifiers |
| Undying Hide | armour, belt |  | Applies a Perfect Forgemark in place of a modifier of your choice on an Armour or Belt |
| Uul-Netol's Catalyst | amulet, ring, ring_modifiers |  | Adds quality that enhances Physical modifiers on a ring or amulet Replaces other quality types |
| Vaal Orb | amulet, armour, belt, jewel, onehand, quiver, ring, staff, weapon |  | Modifies an item unpredictably and Corrupts it |
| Vaal Siphoner | amulet, ring | rare | Adds a kill threshold to a Corrupted Rare Jewellery item, when threshold is met Siphons a random modifier and improves the numeric values of other modifiers |
| Vermilion Gold | amulet, ring |  | Applies a Forgemark in place of a modifier of your choice on an Amulet or Ring |
| Void Flux | amulet, armour, basic_jewel, belt, ring |  | Transforms a random Fire, Cold or Lightning Resistance modifier on an item to an equivalent Chaos resistance modifier |
| Vorana's Carnage | helmet |  | Helmet: Can roll Berserking modifiers |
| Xoph's Catalyst | amulet, ring, ring_modifiers |  | Adds quality that enhances Fire modifiers on a ring or amulet Replaces other quality types |
| Yaomac's Orb of Sacrifice | onehand, quiver, staff, weapon | rare | Upgrades a Corruption Enchantment on a Rare Weapon or Quiver and removes a random Modifier |
| Yugul's Orb of Sacrifice | jewel | rare | Upgrades a Corruption Enchantment on a Rare Jewel and removes a random Modifier |

## Materials: not in the game any more (9)

| Material | Works on | Needs | Notes |
|---|---|---|---|
| Omen of Corruption | any |  | It doesn't drop any more in this version of the game |
| Omen of Dextral Alchemy | any |  | It doesn't drop any more in this version of the game |
| Omen of Dextral Coronation | any |  | It doesn't drop any more in this version of the game |
| Omen of Greater Annulment | any |  | It doesn't drop any more in this version of the game |
| Omen of Homogenising Coronation | any |  | It doesn't drop any more in this version of the game |
| Omen of Homogenising Exaltation | any |  | It doesn't drop any more in this version of the game |
| Omen of Recombination | any |  | It doesn't drop any more in this version of the game |
| Omen of Sinistral Alchemy | any |  | It doesn't drop any more in this version of the game |
| Omen of Sinistral Coronation | any |  | It doesn't drop any more in this version of the game |

## Materials: for a finished item only (5)

| Material | Works on | Needs | Notes |
|---|---|---|---|
| Omen of Sanctification | any | rare | It sanctifies the item, and then nothing can be changed any more. Keep it for a finished item |
| Vaal Arcanist's Infuser | wand, staff, sceptre |  | It only raises the quality of a finished item, and can corrupt it |
| Vaal Armourer's Infuser | any |  | It only raises the quality of a finished item, and can corrupt it |
| Vaal Blacksmith's Infuser | weapon |  | It only raises the quality of a finished item, and can corrupt it |
| Vaal Catalysing Infuser | amulet, ring |  | It only raises the quality of a finished item, and can corrupt it |

## Materials: these only change the numbers (2)

| Material | Works on | Needs | Notes |
|---|---|---|---|
| Divine Orb | any |  | It only rolls the numbers again. The modifiers and their tiers stay |
| Omen of the Blessed | any |  | It only rolls the numbers again. The modifiers and their tiers stay |

## Materials: these don't change an item's modifiers (238)

| Material | Works on | Needs | Notes |
|---|---|---|---|
| Adept Rune | any |  | It doesn't change the item's modifiers |
| Aldur's Legacy | any |  | It doesn't change the item's modifiers |
| Amanamu's Gaze | any |  | It doesn't change the item's modifiers |
| Ancient Rune of Animosity | any |  | It doesn't change the item's modifiers |
| Ancient Rune of Blades | any |  | It doesn't change the item's modifiers |
| Ancient Rune of Control | any |  | It doesn't change the item's modifiers |
| Ancient Rune of Decay | any |  | It doesn't change the item's modifiers |
| Ancient Rune of Detonation | any |  | It doesn't change the item's modifiers |
| Ancient Rune of Discovery | any |  | It doesn't change the item's modifiers |
| Ancient Rune of Dueling | any |  | It doesn't change the item's modifiers |
| Ancient Rune of Extraction | any |  | It doesn't change the item's modifiers |
| Ancient Rune of Mechanism | any |  | It doesn't change the item's modifiers |
| Ancient Rune of Prowess | any |  | It doesn't change the item's modifiers |
| Ancient Rune of Retaliation | any |  | It doesn't change the item's modifiers |
| Ancient Rune of Shattering | any |  | It doesn't change the item's modifiers |
| Ancient Rune of Splinters | any |  | It doesn't change the item's modifiers |
| Ancient Rune of Witchcraft | any |  | It doesn't change the item's modifiers |
| Ancient Rune of the Horde | any |  | It doesn't change the item's modifiers |
| Ancient Rune of the Titan | any |  | It doesn't change the item's modifiers |
| Arcanist's Etcher | wand, staff, sceptre |  | Quality doesn't change which modifiers the item has |
| Armourer's Scrap | armour |  | Quality doesn't change which modifiers the item has |
| Artificer's Orb | weapon, armour |  | It only adds a socket. The planner counts on as many as the item can have |
| Artificer's Shard | any |  | It only adds a socket. The planner counts on as many as the item can have |
| Atmohua's Soul Core of Retreat | armour |  | It doesn't change the item's modifiers |
| Atziri's Soul Core of Alacrity | any |  | It doesn't change the item's modifiers |
| Atziri's Soul Core of Devotion | any |  | It doesn't change the item's modifiers |
| Atziri's Soul Core of Vitality | armour |  | It doesn't change the item's modifiers |
| Bat Idol | any |  | It doesn't change the item's modifiers |
| Bear Idol | any |  | It doesn't change the item's modifiers |
| Blacksmith's Whetstone | weapon |  | Quality doesn't change which modifiers the item has |
| Boar Idol | any |  | It doesn't change the item's modifiers |
| Body Rune | any |  | It doesn't change the item's modifiers |
| Cadigan's Epiphany | any |  | It doesn't change the item's modifiers |
| Carved Cunning | any |  | It doesn't change the item's modifiers |
| Carved Majesty | any |  | It doesn't change the item's modifiers |
| Carved Mischief | any |  | It doesn't change the item's modifiers |
| Carved Tenacity | any |  | It doesn't change the item's modifiers |
| Cat Idol | any |  | It doesn't change the item's modifiers |
| Charging Rune | any |  | It doesn't change the item's modifiers |
| Cholotl's Soul Core of War | any |  | It doesn't change the item's modifiers |
| Citaqualotl's Soul Core of Foulness | weapon |  | It doesn't change the item's modifiers |
| Citaqualotl's Thesis | any |  | It doesn't change the item's modifiers |
| Countess Seske's Rune of Archery | any |  | It doesn't change the item's modifiers |
| Courtesan Mannan's Rune of Cruelty | any |  | It doesn't change the item's modifiers |
| Craiceann's Rune of Recovery | armour |  | It doesn't change the item's modifiers |
| Craiceann's Rune of Warding | armour |  | It doesn't change the item's modifiers |
| Desert Rune | any |  | It doesn't change the item's modifiers |
| Emergent Instinct | any |  | It doesn't change the item's modifiers |
| Emergent Possibility | any |  | It doesn't change the item's modifiers |
| Emergent Protection | any |  | It doesn't change the item's modifiers |
| Emergent Vigour | any |  | It doesn't change the item's modifiers |
| Estazunti's Soul Core of Convalescence | any |  | It doesn't change the item's modifiers |
| Farrul's Rune of Grace | any |  | It doesn't change the item's modifiers |
| Farrul's Rune of the Chase | any |  | It doesn't change the item's modifiers |
| Farrul's Rune of the Hunt | weapon |  | It doesn't change the item's modifiers |
| Fenumus' Rune of Agony | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Fenumus' Rune of Draining | any |  | It doesn't change the item's modifiers |
| Fenumus' Rune of Spinning | any |  | It doesn't change the item's modifiers |
| Fox Idol | armour |  | It doesn't change the item's modifiers |
| Gemcutter's Prism | any |  | Quality doesn't change which modifiers the item has |
| Glacial Rune | any |  | It doesn't change the item's modifiers |
| Glassblower's Bauble | flask |  | Quality doesn't change which modifiers the item has |
| Greater Adept Rune | any |  | It doesn't change the item's modifiers |
| Greater Body Rune | any |  | It doesn't change the item's modifiers |
| Greater Charging Rune | any |  | It doesn't change the item's modifiers |
| Greater Desert Rune | any |  | It doesn't change the item's modifiers |
| Greater Glacial Rune | any |  | It doesn't change the item's modifiers |
| Greater Inspiration Rune | any |  | It doesn't change the item's modifiers |
| Greater Iron Rune | any |  | It doesn't change the item's modifiers |
| Greater Mind Rune | any |  | It doesn't change the item's modifiers |
| Greater Rebirth Rune | any |  | It doesn't change the item's modifiers |
| Greater Resolve Rune | any |  | It doesn't change the item's modifiers |
| Greater Robust Rune | any |  | It doesn't change the item's modifiers |
| Greater Rune of Alacrity | any |  | It doesn't change the item's modifiers |
| Greater Rune of Leadership | any |  | It doesn't change the item's modifiers |
| Greater Rune of Nobility | any |  | It doesn't change the item's modifiers |
| Greater Rune of Tithing | any |  | It doesn't change the item's modifiers |
| Greater Stone Rune | any |  | It doesn't change the item's modifiers |
| Greater Storm Rune | any |  | It doesn't change the item's modifiers |
| Greater Ward Rune | any |  | It doesn't change the item's modifiers |
| Guatelitzi's Soul Core of Endurance | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Guatelitzi's Thesis | any |  | It doesn't change the item's modifiers |
| Hawk Idol | armour |  | It doesn't change the item's modifiers |
| Hayoxi's Soul Core of Heatproofing | any |  | It doesn't change the item's modifiers |
| Hedgewitch Assandra's Rune of Wisdom | any |  | It doesn't change the item's modifiers |
| Idol of Alira | any |  | It doesn't change the item's modifiers |
| Idol of Eeshta | any |  | It doesn't change the item's modifiers |
| Idol of Egrin | any |  | It doesn't change the item's modifiers |
| Idol of Eramir | armour |  | It doesn't change the item's modifiers |
| Idol of Greust | any |  | It doesn't change the item's modifiers |
| Idol of Grold | any |  | It doesn't change the item's modifiers |
| Idol of Kraityn | any |  | It doesn't change the item's modifiers |
| Idol of Maxarius | armour |  | It doesn't change the item's modifiers |
| Idol of Oak | any |  | It doesn't change the item's modifiers |
| Idol of Ralakesh | any |  | It doesn't change the item's modifiers |
| Idol of Silk | any |  | It doesn't change the item's modifiers |
| Idol of Sirrius | any |  | It doesn't change the item's modifiers |
| Idol of Thruldana | weapon |  | It doesn't change the item's modifiers |
| Idol of Yeena | any |  | It doesn't change the item's modifiers |
| Idol of the Martyr | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Idol of the Pharisee | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Idol of the Sycophant | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Inspiration Rune | any |  | It doesn't change the item's modifiers |
| Iron Rune | any |  | It doesn't change the item's modifiers |
| Jiquani's Soul Core of Abundance | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Jiquani's Soul Core of Automation | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Jiquani's Soul Core of Malediction | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Jiquani's Soul Core of Munitions | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Jiquani's Soul Core of Quaking | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Jiquani's Soul Core of Radiance | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Jiquani's Soul Core of Rallying | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Jiquani's Soul Core of Rippling | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Jiquani's Soul Core of Severing | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Jiquani's Soul Core of Snares | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Jiquani's Soul Core of Squalls | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Jiquani's Soul Core of Targeting | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Jiquani's Soul Core of Thundering | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Jiquani's Thesis | any |  | It doesn't change the item's modifiers |
| Kurgal's Gaze | any |  | It doesn't change the item's modifiers |
| Lady Hestra's Rune of Winter | weapon |  | It doesn't change the item's modifiers |
| Lesser Adept Rune | any |  | It doesn't change the item's modifiers |
| Lesser Body Rune | any |  | It doesn't change the item's modifiers |
| Lesser Desert Rune | any |  | It doesn't change the item's modifiers |
| Lesser Glacial Rune | any |  | It doesn't change the item's modifiers |
| Lesser Inspiration Rune | any |  | It doesn't change the item's modifiers |
| Lesser Iron Rune | any |  | It doesn't change the item's modifiers |
| Lesser Mind Rune | any |  | It doesn't change the item's modifiers |
| Lesser Rebirth Rune | any |  | It doesn't change the item's modifiers |
| Lesser Resolve Rune | any |  | It doesn't change the item's modifiers |
| Lesser Robust Rune | any |  | It doesn't change the item's modifiers |
| Lesser Stone Rune | any |  | It doesn't change the item's modifiers |
| Lesser Storm Rune | any |  | It doesn't change the item's modifiers |
| Lesser Ward Rune | any |  | It doesn't change the item's modifiers |
| Masterwork Rune | any |  | It doesn't change the item's modifiers |
| Mind Rune | any |  | It doesn't change the item's modifiers |
| Mirror of Kalandra | any |  | It copies an item. The copy can't be changed |
| Omen of Chance | any |  | It makes a unique item or destroys the item |
| Omen of the Ancients | any |  | It makes a unique item or destroys the item |
| Opiloti's Soul Core of Assault | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Orb of Chance | any | normal | It makes a unique item or destroys the item |
| Orb of Extraction | any |  | It destroys the item |
| Owl Idol | any |  | It doesn't change the item's modifiers |
| Ox Idol | any |  | It doesn't change the item's modifiers |
| Panther Idol | armour |  | It doesn't change the item's modifiers |
| Perfect Adept Rune | any |  | It doesn't change the item's modifiers |
| Perfect Body Rune | any |  | It doesn't change the item's modifiers |
| Perfect Charging Rune | any |  | It doesn't change the item's modifiers |
| Perfect Desert Rune | any |  | It doesn't change the item's modifiers |
| Perfect Glacial Rune | any |  | It doesn't change the item's modifiers |
| Perfect Inspiration Rune | any |  | It doesn't change the item's modifiers |
| Perfect Iron Rune | any |  | It doesn't change the item's modifiers |
| Perfect Mind Rune | any |  | It doesn't change the item's modifiers |
| Perfect Rebirth Rune | any |  | It doesn't change the item's modifiers |
| Perfect Resolve Rune | any |  | It doesn't change the item's modifiers |
| Perfect Robust Rune | any |  | It doesn't change the item's modifiers |
| Perfect Stone Rune | any |  | It doesn't change the item's modifiers |
| Perfect Storm Rune | any |  | It doesn't change the item's modifiers |
| Perfect Ward Rune | any |  | It doesn't change the item's modifiers |
| Primate Idol | any |  | It doesn't change the item's modifiers |
| Quipolatl's Soul Core of Flow | any |  | It doesn't change the item's modifiers |
| Quipolatl's Thesis | any |  | It doesn't change the item's modifiers |
| Rabbit Idol | armour |  | It doesn't change the item's modifiers |
| Raven-Touched Shard | any |  | It doesn't change the item's modifiers |
| Rebirth Rune | any |  | It doesn't change the item's modifiers |
| Resolve Rune | any |  | It doesn't change the item's modifiers |
| Robust Rune | any |  | It doesn't change the item's modifiers |
| Rune of Accumulation | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Rune of Confrontation | any |  | It doesn't change the item's modifiers |
| Rune of Consistency | any |  | It doesn't change the item's modifiers |
| Rune of Culmination | any |  | It doesn't change the item's modifiers |
| Rune of Foundations | armour |  | It doesn't change the item's modifiers |
| Rune of Liberation | any |  | It doesn't change the item's modifiers |
| Rune of Reach | any |  | It doesn't change the item's modifiers |
| Rune of Renown | wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Rune of Vital Flame | any |  | It doesn't change the item's modifiers |
| Rune of Vitality | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Rune of the Blossom | armour |  | It doesn't change the item's modifiers |
| Rune of the Hunt | any |  | It doesn't change the item's modifiers |
| Rune of the Prism | armour |  | It doesn't change the item's modifiers |
| Saqawal's Rune of Erosion | any |  | It doesn't change the item's modifiers |
| Saqawal's Rune of Memory | any |  | It doesn't change the item's modifiers |
| Saqawal's Rune of the Sky | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Snake Idol | any |  | It doesn't change the item's modifiers |
| Soul Core of Atmohua | any |  | It doesn't change the item's modifiers |
| Soul Core of Azcapa | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Soul Core of Cholotl | any |  | It doesn't change the item's modifiers |
| Soul Core of Citaqualotl | any |  | It doesn't change the item's modifiers |
| Soul Core of Jiquani | weapon, wand, staff, sceptre, armour |  | It doesn't change the item's modifiers |
| Soul Core of Opiloti | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Soul Core of Puhuarte | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Soul Core of Quipolatl | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Soul Core of Tacati | any |  | It doesn't change the item's modifiers |
| Soul Core of Ticaba | weapon, wand, staff, sceptre, armour |  | It doesn't change the item's modifiers |
| Soul Core of Topotante | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Soul Core of Tzamoto | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Soul Core of Vizoma | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Soul Core of Xopec | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Soul Core of Zalatl | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Soul Core of Zantipi | any |  | It doesn't change the item's modifiers |
| Stag Idol | any |  | It doesn't change the item's modifiers |
| Stoat Idol | armour |  | It doesn't change the item's modifiers |
| Stone Rune | any |  | It doesn't change the item's modifiers |
| Storm Rune | any |  | It doesn't change the item's modifiers |
| Tacati's Soul Core of Affliction | any |  | It doesn't change the item's modifiers |
| Tecrod's Gaze | any |  | It doesn't change the item's modifiers |
| Thane Girt's Rune of Wildness | any |  | It doesn't change the item's modifiers |
| Thane Grannell's Rune of Mastery | any |  | It doesn't change the item's modifiers |
| Thane Leld's Rune of Spring | weapon |  | It doesn't change the item's modifiers |
| Thane Myrk's Rune of Summer | weapon |  | It doesn't change the item's modifiers |
| The Greatwolf's Rune of Claws | any |  | It doesn't change the item's modifiers |
| The Greatwolf's Rune of Willpower | armour |  | It doesn't change the item's modifiers |
| Topotante's Soul Core of Dampening | any |  | It doesn't change the item's modifiers |
| Tzamoto's Soul Core of Ferocity | any |  | It doesn't change the item's modifiers |
| Ulaman's Gaze | any |  | It doesn't change the item's modifiers |
| Uromoti's Soul Core of Attenuation | any |  | It doesn't change the item's modifiers |
| Vaal Cultivation Orb | any |  | It only works on unique items |
| Ward Rune | any |  | It doesn't change the item's modifiers |
| Warding Rune of Annihilation | any |  | It doesn't change the item's modifiers |
| Warding Rune of Armature | any |  | It doesn't change the item's modifiers |
| Warding Rune of Bodyguards | any |  | It doesn't change the item's modifiers |
| Warding Rune of Courage | any |  | It doesn't change the item's modifiers |
| Warding Rune of Desperation | any |  | It doesn't change the item's modifiers |
| Warding Rune of Disintegration | any |  | It doesn't change the item's modifiers |
| Warding Rune of Equinox | any |  | It doesn't change the item's modifiers |
| Warding Rune of Glancing | any |  | It doesn't change the item's modifiers |
| Warding Rune of Heart | any |  | It doesn't change the item's modifiers |
| Warding Rune of Hollowing | any |  | It doesn't change the item's modifiers |
| Warding Rune of Nourishment | any |  | It doesn't change the item's modifiers |
| Warding Rune of Obsession | any |  | It doesn't change the item's modifiers |
| Warding Rune of Protection | any |  | It doesn't change the item's modifiers |
| Warding Rune of Reinforcement | any |  | It doesn't change the item's modifiers |
| Warding Rune of Salvaging | any |  | It doesn't change the item's modifiers |
| Warding Rune of Stability | any |  | It doesn't change the item's modifiers |
| Warding Rune of Symbiosis | any |  | It doesn't change the item's modifiers |
| Wolf Idol | any |  | It doesn't change the item's modifiers |
| Xipocado's Soul Core of Dominion | any |  | It doesn't change the item's modifiers |
| Xopec's Soul Core of Power | weapon, wand, staff, sceptre |  | It doesn't change the item's modifiers |
| Zalatl's Soul Core of Insulation | any |  | It doesn't change the item's modifiers |

## Materials: not for items at all (82)

| Material | Works on | Needs | Notes |
|---|---|---|---|
| Aldur's Saga |  |  | While this item is active in your inventory your next Logbook adds special modifiers to revealed Grand Expedition areas |
| An Audience with the King |  |  |  |
| Ancient Crisis Fragment |  |  |  |
| Ancient Infuser |  |  | Modifies a Tablet unpredictably and Corrupts it |
| Azmeri Reliquary Key |  |  |  |
| Breach Splinter |  |  |  |
| Breachlord Sac |  |  |  |
| Breachstone |  |  |  |
| Call of the Shadows |  |  |  |
| Chance Shard |  |  |  |
| Core Destabiliser |  |  | Modifies a Soul Core unpredictably, with a chance to destroy it |
| Cowardly Fate |  |  |  |
| Cryptic Key |  |  | Opens an unopened Strongbox allowing it to be opened an additional time |
| Crystallised Corruption |  |  | Modifies a Corrupted Skill Gem unpredictably or destroys it |
| Deadly Fate |  |  |  |
| Exceptional Verisium |  |  |  |
| Expedition Logbook |  |  | Reveals an Ocean Biome on the Atlas |
| Faded Crisis Fragment |  |  |  |
| Greater Jeweller's Orb |  |  | Sets a Skill Gem to have 4 Support Gem Sockets |
| Head of the King |  |  |  |
| Kulemak's Invitation |  |  |  |
| Lesser Jeweller's Orb |  |  | Sets a Skill Gem to have 3 Support Gem Sockets |
| Liquid Verisium | any |  | Immediately start a Runic Remnant Encounter with a random Runic Inscription |
| Medved's Crest of the Circle |  |  |  |
| Medved's Saga |  |  | While this item is active in your inventory your next Logbook guarantees a Medved encounter in the revealed Biome |
| Olroth's Crest of the Sun |  |  |  |
| Olroth's Reliquary Key |  |  |  |
| Olroth's Saga |  |  | While this item is active in your inventory your next Logbook guarantees an Olroth encounter in the revealed Biome |
| Omen of Amelioration |  |  | While this item is active in your inventory prevent 75% of Experience loss when you die |
| Omen of Answered Prayers |  |  | While this item is active in your inventory the next Shrine you click on will grant an additional Effect |
| Omen of Bartering |  |  | While this item is active in your inventory your next sold item's Gold value will be incorrectly assessed by the Vendor |
| Omen of Chaotic Effectiveness |  |  | While this item is active in your inventory your next Chaos Orb will replace all Modifiers on a Waystone with Modifiers that do not grant Monster Effectiveness |
| Omen of Chaotic Monsters |  |  | While this item is active in your inventory your next Chaos Orb will replace all Modifiers on a Waystone with Modifiers that do not grant Monster Rarity |
| Omen of Chaotic Quantity |  |  | While this item is active in your inventory your next Chaos Orb will replace all Modifiers on a Waystone with Modifiers that do not grant Pack Size |
| Omen of Chaotic Rarity |  |  | While this item is active in your inventory your next Chaos Orb will replace all Modifiers on a Waystone with Modifiers that do not grant Item Rarity |
| Omen of Gambling |  |  | While this item is active in your inventory your next Gamble purchase will have a 50% chance of costing no Gold and not consuming this Omen |
| Omen of Refreshment |  |  | While this item is active in your inventory fully recover your flask and charm charges when you reach Low Life |
| Omen of Reinforcements |  |  | While this item is active in your inventory the next Rogue Exile you encounter will summon an ally |
| Omen of Resurgence |  |  | While this item is active in your inventory fully recover your Life, Mana and Energy Shield when you reach Low Life |
| Omen of Secret Compartments |  |  | While this item is active in your inventory the next Strongbox you click on will be reopenable |
| Omen of the Hunt |  |  | While this item is active in your inventory the next Possessed monster you kill will Release and manifest all Azmeri Spirits |
| Origin Core |  |  |  |
| Origin Cradle |  |  |  |
| Origin Spark |  |  |  |
| Perfect Flux | any |  | Upgrades the Skills on an item to Level 20 |
| Perfect Jeweller's Orb |  |  | Sets a Skill Gem to have 5 Support Gem Sockets |
| Raven's Reflection |  |  |  |
| Regal Shard |  |  |  |
| Revered Starlit Ore |  |  |  |
| Ritualistic Reliquary Key |  |  |  |
| Scroll of Wisdom |  |  | Identifies an item |
| Sevira's First Signet |  |  |  |
| Sevira's Second Signet |  |  |  |
| Sevira's Third Signet |  |  |  |
| Shattered Triskelion |  |  |  |
| Simulacrum |  |  | Adds the Simulacrum to a Map |
| Simulacrum Splinter |  |  |  |
| Tangmazu's Reliquary Key |  |  |  |
| Thaumaturgic Flux (Level 13) |  |  | Upgrades a Kalguuran Skill Gem to level 13 |
| Thaumaturgic Flux (Level 15) |  |  | Upgrades a Kalguuran Skill Gem to level 15 |
| Thaumaturgic Flux (Level 16) |  |  | Upgrades a Kalguuran Skill Gem to level 16 |
| Thaumaturgic Flux (Level 17) |  |  | Upgrades a Kalguuran Skill Gem to level 17 |
| Thaumaturgic Flux (Level 18) |  |  | Upgrades a Kalguuran Skill Gem to level 18 |
| Thaumaturgic Flux (Level 19) |  |  | Upgrades a Kalguuran Skill Gem to level 19 |
| Thaumaturgic Flux (Level 20) |  |  | Upgrades a Kalguuran Skill Gem to level 20 |
| The Arbiter's Reliquary Key |  |  |  |
| The Trialmaster's Reliquary Key |  |  |  |
| The Triskelion Reforged |  |  |  |
| Transmutation Shard |  |  |  |
| Twilight Reliquary Key |  |  |  |
| Uhtred's Crest of the Chalice |  |  |  |
| Uhtred's Saga |  |  | While this item is active in your inventory your next Logbook guarantees an Uhtred encounter in the revealed Biome |
| Venerable Starlit Ore |  |  |  |
| Veridical Starlit Ore |  |  |  |
| Verisium |  |  |  |
| Victorious Fate |  |  |  |
| Vorana's Crest of the Scythe |  |  |  |
| Vorana's Saga |  |  | While this item is active in your inventory your next Logbook guarantees a Vorana encounter in the revealed Biome |
| Warding Starlit Ore |  |  |  |
| Weathered Crisis Fragment |  |  |  |
| Xesht's Reliquary Key |  |  |  |
| Zarokh's Reliquary Key: Against the Darkness |  |  |  |
