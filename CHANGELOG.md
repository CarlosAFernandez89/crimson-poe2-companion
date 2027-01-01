# What's new

The app shows these notes with each update. A new version here and in
`poe2_companion/__init__.py` makes GitHub build and publish it.

## 0.9.5

- **Leveling guide:** every trip between the islands of Act IV names where to sail. Added for Shrike
  Island, Eye of Hinekora, Plunder's Point and Arastas.

## 0.9.4

- **Leveling guide:** talking to Alva and taking the waypoint next to her is now the first step
  of Jungle Ruins, before Mighty Silverfist. It was in Infested Barrens. Your ticks are kept.
- **Alt leveling** leaves out The Molten Vault and the steps around it. Only your first
  character needs the Forgemaster's Bench.
- In Aggorat, the Sacrificial Altar can be at the top left or the top right of the map, and the way
  to The Black Chambers is at the top.
- Act IV names the island to sail to next: Whakapanu Island first, and the Abandoned Prison after
  Shrike Island.

## 0.9.3

- New key: **Ctrl+B** skips a step of the **leveling guide** that you won't do. In the two
  Ascendancy trials it skips the whole trial. **Ctrl+M** takes a skip back, and skipped rewards
  stay listed under **Rewards**. You can change the key in the settings.

## 0.9.2

- The **leveling guide** shows under the highlighted step whether it ticks itself or needs
  **Ctrl+N**. The game doesn't log conversations you click through, for example.
- **Ctrl+N** always moves to the next step. Before, an open question about an earlier reward
  took the key. You answer those in the guide, under **Rewards**.
- New key: **Ctrl+M** goes back a step, in the leveling guide and the Ritual checklist. You can
  change it in the settings.

## 0.9.1

- The **leveling guide** follows you in any order. Each step now waits for its own event in the
  game's log, so doing the Tomb of the Consort before the Mausoleum no longer ticks both.
- "Take the waypoint and return" steps tick when you come back, and a short look at the next
  zone no longer moves the guide ahead.
- Going to town or turning back doesn't finish a zone, and zones you leave early keep their steps.
- If the game's log was cleared, the guide picks up at the next zone you enter and asks about
  earlier rewards instead of calling them missing.
- Closing the app right after switching characters no longer mixes up their progress.
- Act IV's islands, Act VI's dreams and Varric's battles count whenever you do them.

## 0.9.0

- New **Breach** guide, next to Leveling, Ritual and Expedition. Pick what you farm, Catalysts
  or Hives, and it shows the tablets, waystones, Atlas passives and Atlas Master for it.
- **Find it** opens the trade site for the right Breach Tablets, and there are searches for your
  stash too.
- **What to sell** and **Genesis Tree** follow today's prices, down to which Catalysts to take
  away from the tree.
- **Settings** has a **Breach** tab.
- **Crafting planner (work in progress):** press **Ctrl+T**, pick an item and the modifiers you
  want, and it looks for the cheapest way to make it, with the price and chance of every step.
  It's an early version. Plans can be wrong, and the odds are players' estimates, so check a
  step before you spend a lot on it. You can change the key in **General**.

## 0.8.1

- When the trade site wants to check that you're human, the app shows the check
  instead of saying the site didn't load. Once you pass it, the search goes on.
- Other trade site errors say what went wrong, such as too many searches.
- Settings: the key that ticks the next step moved to **General**, under Hotkeys. The leveling guide
  and the Ritual checklist share it.
- Clearer names for the checklist settings on the **Ritual** tab.

## 0.8.0

The price check can now search for everything the trade site can.

- **Fractured** mods are searched as fractured, and a tier 1 or 2 one is always ticked. Each
  prefix and suffix has a type under it: any, fractured, crafted or desecrated.
- New links to **set the base item** and to **add runes, allocations, corruptions** and the site's
  **totals and counts**, such as total resistance or empty prefixes.
- Every number has a least and a most.
- **Buyout** price with its currency, always in sight.
- **More filters** opens the rest of the site's filters. They keep working while it's closed, and
  tags show which ones are on.
- **Real value** writes what each listing's price is worth at today's rates, and says when it
  costs more than one listed below it. You can turn it off above the listings.
- **Finished item**, **White base** and **Blue base** at the top take the place of the two switches.

## 0.7.5

- Price check: a **Magic item** switch finds blue items with the same base and the same one or
  two good mods, to craft on. Blue gear opens with it on.

## 0.7.4

- Price check: a **Base item** switch finds white items to craft on. It searches by name, item
  level, quality and rune sockets, and ignores mods. White gear opens with it on.

## 0.7.3

- When your league ends, the app no longer mistakes the old Early Access league for a new one.

## 0.7.2

- The list of leagues comes from GGG's exchange feed, so a new league shows up by itself, about
  an hour after it starts. When your league has ended, the app moves on to the new one and says so.

## 0.7.1

- Ritual: a jackpot, such as a Headhunter or a Mageblood, gets a border that glows and moves.
  Any reward worth 50 divine or more counts, and the Ritual settings can change that.

## 0.7.0

- The app has an installer and keeps itself up to date. It tells you when a new version is
  out, and one click installs it.
- Ritual and Expedition guides: searches that find good waystones and tablets in your own stash.
- A see-through overlay window for OBS.
