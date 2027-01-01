# Crimson PoE2 Companion

A helper for Path of Exile 2. It checks prices on the official
trade site and shows what Ritual rewards are worth.

This product isn't affiliated with or endorsed by Grinding Gear Games in any way.

## Install it

1. Download **Setup.exe** from the
   [newest release](https://github.com/CarlosAFernandez89/crimson-poe2-companion/releases/latest)
   and run it. Windows may warn about an unknown publisher, because the installer isn't signed.
   Choose **More info**, then **Run anyway**.
2. The app has no main window. It sits in the system tray, by the clock. Right-click its icon
   for settings or to quit.

It looks for a new version when it starts and every 30 minutes after that. When there is one,
a notice appears in the corner. Nothing is installed until you choose **Update**, which
restarts the app. Your settings are in `%LOCALAPPDATA%\poe2-companion` and stay, also when you
uninstall it. The `logs` folder there notes any problems.

### From the source

Install Python 3.11 or newer from python.org and double-click `start.bat`. The first run
downloads what it needs and builds the crafting solver, which takes a few minutes. Running it again replaces the copy that's running. `build.cmd` makes
the program without an installer. Copies made this way don't update themselves.

## Check a price

1. Set PoE 2 to Windowed Fullscreen, or the overlay can't appear over it.
2. The first time, choose **Sign in to the trade site** from the tray icon.
3. Hover over an item in game and press **Ctrl+D**. The overlay ticks the mods
   that matter on the left and shows the live trade site on the right.
4. To refine it, pick another build under **Best for**, tick other mods, or type or
   scroll to change a number. Then press Enter or choose **Search again**. If
   nobody sells one like it, the overlay offers ways to loosen the search.
   Every number has a least and a most. Empty means no limit.
5. To look for something your item doesn't have, choose one of the **Add** links. Type to
   search the list, and the cross removes a row again.
   - **Set base item:** any base of the same kind. **Only ...** keeps the search to one base.
   - **Add rune**, or **Add allocation** on an amulet: what runes do in that kind of item, and
     every passive an amulet can be anointed with.
   - **Add corruption:** what a Vaal Orb can add to that base. Adding one asks for corrupted
     items. With two or more, an item needs any one of them, or all if you say so.
   - **Add prefix** and **Add suffix:** what that base can have, with the best tier. The small
     word under each is its type: any, **fractured**, **crafted** or **desecrated**. Click it to
     change it. A fractured mod on your item is searched as fractured, and ticked if it's tier 1 or 2.
   - **Add total or count:** the trade site's pseudo modifiers, such as total resistance or empty
     prefixes. What your item has is filled in.
6. At the top, choose what you want to find. **White base** ignores the mods and searches white
   items with the same name by item level, quality and rune sockets. White gear opens with it
   on. Item level stops at 82, or 81 for wands and staves, because higher adds nothing. Quality
   above 20% and extra sockets are ticked for you.
   On blue gear, **Blue base** does the same for blue items and keeps the mods. Tier 1 and 2
   mods are ticked, and you can change that. Blue gear opens with it on. **Finished item**
   compares with every base and rarity.
7. **Buyout** sets the price and the currency it's given in. The app remembers the currency.
8. **More filters** opens the trade site's other filters. They keep working while the panel is
   closed, and each one that's on shows as a tag at the bottom. Click a tag to turn it off.
9. **Real value** writes under each price what it's worth at the in-game exchange's rates. The
   site sorts by its own rates, which can be old, so a dearer listing may come first. The label
   says when a listing costs more than one below it. The order stays the site's.
10. Click outside the overlay or press **Esc** to go back to the game. Until then
   your mouse and keyboard only affect the overlay.

A **unique** opens in a small window with its price from poe.ninja, without asking the
trade site. That price is for any rolls. To compare your own rolls, tick them and press
**Search the trade site** or Enter.

Ctrl+D is only taken while PoE 2 is in front, so it still works in other
programs. Close Exiled Exchange 2 first if you use it, because it also uses
Ctrl+D.

## Plan a craft

**This is work in progress.** Plans can be wrong, so check a step before you spend a lot on it.

Press **Ctrl+T**, or choose **Crafting (work in progress)** from the tray icon. Pick an item and the modifiers you want,
and the app works out the cheapest way to get them.

1. With the mouse over an item in game, Ctrl+T reads it. Or choose **Import item** and paste one you
   copied with Ctrl+Alt+C. **New item** starts from a white base.
2. Tick the modifiers you want, and the lowest tier that's good enough for each. Next to each one is its
   weight and its share: how often an orb that adds a prefix (or suffix) gives it. Click that to see
   every tier. **Weights with** shows them for Greater and Perfect orbs, and crosses out what those can't give. Weights are players' estimates, and the ones nobody has measured say so.
   The ones from special runes, Bloodvials and liquid emotions are in the list too, and say what they need.
   Set how many augment sockets the item has, and under **Finish with** the corruption you want on it.
3. The left side shows your item, what you still need, and what you've spent. The right side shows every
   way on: what it costs now, its chance, and what finishing costs on average if you use it. The cheapest
   is marked **Best**. Click a way to see everything that can come of it.
4. Crafting for real? Do the step in game, then click the result you got, or import the item again and
   choose **Go on with this item**. To try it out first, **Roll it** lets chance decide.
   **Plan it that way** keeps an item blue until two modifiers are on, with Augmentation and Annulment in
   turns. It shows what that costs next to the cheapest way.
5. **Steps to the end** lists the few steps that lead to the finished item when each one goes well: what you
   need from it, how likely that is, and what to do if it misses.
6. **Use something else** takes a step of your own. It says whether the game allows it, and what comes of it.

Steps that can cost you a modifier, the item, or a prefix for good say so. An option plans without them.
Prices come from the in-game exchange. Nobody outside Grinding Gear Games knows the real odds of each
modifier: these are players' estimates from [poe2db.tw](https://poe2db.tw), so treat costs as a guide.
The app says which odds are only a guess.

## Currency, omens and lineage gems

Anything the in-game Currency Exchange trades shows its price instead of
listings: the average for the last full hour, what your stack is worth, and a
graph of the past 24 hours or 3 days. Trade site listings are never used for
these, because most are bait.

Prices come from GGG's public exchange feed. The app downloads them itself when
it starts (3 days is about 17 MB the first time), then one file each hour while
it runs. It fills in missed hours the next time it starts. The feed has nothing
for the hour in progress, so check the in-game exchange before an expensive trade.

The feed also names every league people trade in, which fills the list in the settings. A new
league is there about an hour after it starts. When yours has ended, the app moves on to the
new one, softcore to softcore and hardcore to hardcore. You can type in a private league.

- **Price is swinging** means it moved 15% or more within 6 hours.
- **Few of these sell** means fewer than 10 were traded in the past day.
- Trades more than a third away from the hour's average are left out of the
  shaded range, because one odd trade says nothing about the price.

## Ritual rewards

Open the Favours window at an altar, then press **Ctrl+D** with the mouse away from any
item. Prices appear in about a second. After a reroll the new prices appear by
themselves, about a second and a half later, because the game needs a moment to show the
new rewards. If they weren't there yet, the app says so and waits longer from then on. Each reward gets its price in divine, chaos or exalted, whichever fits.
Esc or closing the window hides them.

A **jackpot** gets a border that glows and moves: a Headhunter, a Mageblood, or anything worth
at least 50 divine. The settings can change the amount, or turn it off with 0. Your item
filter never hides one.

The settings also have a button you can keep over the game.

- A **gold frame** marks the most valuable reward, and a **red frame** the others
  worth your minimum. Set the minimum in the settings.
- **?** means it wasn't recognized, or too few sell to trust a price.
- Rewards your item filter dims get no price. You can turn that off.
- Prices are for one item. Multiply for a stack.
- Uniques get the price of the normal version. Look closer if the base starts
  with Runeforged or Runemastered.
- To see a reward's own rolls, hover over it and press Ctrl+D.

Prices come from what's already on your computer, so there's nothing to wait for but the picture check.
Omens and currency use the exchange feed, uniques use poe.ninja, and both refresh
every hour. The first start downloads about 15 MB of official item pictures, which
the app compares with the screen to recognize rewards.

### Item filter in the Ritual window

The game can dim rewards your filter hides, but has no option for it. The **Ritual**
tab of the settings shows how to change it by hand. **Change it for me** runs `scripts/ritual-filter.ps1`, a small Windows script, after a warning about
GGG's rules. You can also double-click `scripts/ritual-filter.cmd` without the app.

## Guides

Press **Ctrl+G** in game to open or close the guides. Pick **Leveling**, **Ritual**,
**Expedition** or **Breach** at the top.

### Leveling

Turn it on in the guides window or the settings. An overlay then shows the steps for the
zone you're in and goes away once you reach maps. It follows the game's own log file:

- **Zones, level-ups and passive points** are logged, so those steps tick themselves.
  Do them in any order: each step waits for its own event, and the guide shows the steps of
  the zone you're in. Zones you leave early stay open for when you come back.
- **"Take the waypoint and return"** steps tick when you come back. If you stay longer than
  that takes, the guide moves on to the new zone.
- **Bosses** aren't logged when they die. One in a side area, such as the Tomb of the Consort,
  counts once you leave after the fight. Other steps without an event are ticked when you
  finish the zone.
- **Resistances, spirit, life and mana** aren't logged, so it asks. You answer in the
  guide, or with **Ctrl+N** while the warning about it is on screen.
- **Conversations** tick themselves if the game's option to output dialogue to chat is on.
  With it on, the guide also knows whether you met a side area's boss. The game doesn't log
  conversations you click through.
- **Ctrl+N** ticks the highlighted step and moves to the next one, for everything the game
  doesn't log. The overlay says under the step whether it needs the key or ticks itself.
- **Ctrl+M** goes back a step: it takes back the last tick or skip in the zone you're in.
- **Ctrl+B** skips a step you won't do, without ticking it. In the Trial of the Sekhemas and the
  Trial of Chaos it skips the whole trial, also when the trial is what comes next. The guide
  stops asking about skipped steps. They're marked in their act, and a skipped reward is under
  **Rewards**, where you can still say you have it.

If you leave a zone without a permanent reward, a warning shows up a minute later. **Check
for missing rewards** in the guide lists what a character lacks and how to get it, and
**Show me where to go** puts that on the game.

**Alt leveling** is remembered for each character. The steps an alt doesn't need are
hidden or shown in blue. The log only names a character when it levels up or dies, so
after logging in the app guesses who it is until then, and corrects itself.

You can turn the guide on at any point in the campaign, or close the app and play without it.
At each start it reads what the log has gained since. If the log was cleared, the guide picks
up at the next zone you enter and asks about the rewards it can't see.

Progress is kept in `%LOCALAPPDATA%\poe2-companion\leveling.json`. The steps come from
[domistae's leveling guide](https://github.com/domistae/poe2-leveling) (MIT License).

### Ritual

- **Tablets:** pick what you farm, or build your own three tablets. Each attribute has
  the lowest roll you'd accept. **Find it** opens the live trade site next to your
  choices. **Copy stash search** gives text for the game's own search box, which then
  lights up matching tablets. The row below adds up all three.
  **Find them in your stash** has two more: any tablet with something you need, and
  waystones with your lowest tier and pack size. The waystones are also under **Each map**.
- **Atlas:** the passives to take. GGG has no way for apps to read your PoE 2 Atlas, so
  tick them yourself, or choose **I have them all**.
- **The chain:** how a Head of the King chain works, with its current price.
- **Each map:** the steps, a map counter, and how many uses your tablets have left.
- **What to buy:** the belts, then the dearest omens Ritual offers, if
  they're worth at least your minimum.
- **Ritual types:** the hazards, and which uniques each type favors.

**Pin checklist** leaves the steps on the game while you play. Clicks go through it,
and **Ctrl+N** ticks the next step. After the last one it starts the next map.
**Ctrl+M** goes back a step, in case you pressed it by mistake. The
settings can make it clickable instead, and then you can also drag it.

Your ticks and tablets are kept in `%LOCALAPPDATA%\poe2-companion\ritual-guide.json`.

### Expedition

Hints open by themselves when you enter a Grand Expedition, and go away when you leave.
They show which runes to pass on, which lit runes to stop for and what's special on that
island. The app knows the island from the game's log file. Expeditions on normal maps
aren't logged, so there are no hints there. The switch is at the top of the guide and in
the settings, which also choose what the hints show.

- **Remnants:** pick the rune that's lit, its slot and the size, and see what you can pick,
  the runes you'd fight and what it's worth. The list below has every start worth a divine
  or more. "about" means too few sell for a live price, so it's one from December 2026.
- **Runes:** what each one does and whether to pass it on. Tick the ones your build can't
  do and they turn red everywhere.
- **Each island:** the steps, for farming Remnants or chests.
- **Islands:** how to get 8 or more slots, good modifiers, and where each rumour leads.
- **Setup:** waystones, tablets, Atlas Masters and Expedition passives. **Find these
  tablets** opens the live trade site for Irradiated Tablets.
  **Find them in your stash** has searches for waystones and for Irradiated Tablets.

### Breach

Pick what you farm at the top: Catalysts in cities, Catalysts in any map, or Hives. The
tablets, waystones and Atlas Master change with it.

- **Tablets and maps:** **Find it** opens the live trade site for each Breach Tablet.
  **Find them in your stash** has searches for waystones and for any useful tablet.
- **Each Breach:** the steps, and what to watch out for.
- **Genesis Tree:** the nodes for Catalysts, which ones to take away by today's prices, and
  what a Wombgift costs in Hiveblood.
- **What to sell:** every Catalyst worth at least your minimum, dearest first.
- **Atlas:** the Breach passives in order, the Atlas Master, and how to unlock it all.
- **Hives and bosses:** Ailith's defence, Tul and Esh, and Xesht.

The advice comes from guides for 1.0.1, mainly
[Farm of Exile](https://farmofexile.com/poe2/article/breach-catalyst-city-farm) and
[Conquest Capped](https://conquestcapped.com/guides/path-of-exile-2/breach-farming/).

## Chat commands

In the **General** tab of the settings, give a key to any chat command. **F5** is
`/hideout` to start with. The app opens the chat, pastes the command and sends it, then
puts back what was on your clipboard. If you were typing a message, that one gets sent, so
finish it first.

## Streaming

**In OBS:** turn on **Overlay window for OBS** in the General settings and follow the steps
there. It adds a see-through window named **Crimson PoE2 overlay**, exactly as big as the
game, with a live copy of whatever the app shows. Add it as a Window Capture on top of your
game. It stays behind the game, so you never see it. The settings and the sign-in window
are never in it.

**In Discord:** share your whole screen, or OBS's projector window. Sharing only the game
leaves the overlay out, because it's a window of its own.

**Show on streams and in screenshots** is on to start with, for when you share your whole
screen.

Turn it off and only you see the app, whatever you share, except in the window for OBS. It then also stays out of
your own screenshots. This needs Windows 10 version 2004 or newer.

## How it picks mods

It sorts each mod by what it affects (spell, attack, minion, crit and so on),
then finds every good mod that one popular build type wants together. There's no
limit: a fully rolled item is searched as one. The starting builds are in `poe2_companion/data/meta.json`.

It learns in two ways:

- **Your changes.** When you change the ticked mods and search, it remembers.
  Searching without changes teaches nothing, so it can't just agree with itself.
- **Listing prices.** Copy listings on the trade site, paste them into the
  settings window and choose **Learn from prices**. Pricing starts to count after four
  priced items for a slot. Items you check in game that show a price also count.

Lessons lose half their weight every 14 days, and count for a quarter in a new
league. **What it has learned** shows them and can erase them. They're stored
in `%LOCALAPPDATA%\poe2-companion\lessons.jsonl`.

## Notes

The right side is the official trade page itself, with its header and filters
hidden. The app only asks the page whether it found any listings. With **Real value** on, a
small script inside the page reads the prices it shows and writes a label under each. It sends
nothing, and the prices don't leave the page. The app's sign-in is separate from your
browser's.

Sometimes the trade site checks that you're human first. The app shows that check as it is, for
you to complete, and the search goes on after it. The app never answers it for you.

If PoE 2 runs as administrator, start this app as administrator too, or the
hotkey can't reach the game. Item text must come from an English game client.

## How it stays within GGG's rules

- One key press copies one item and reads the clipboard once.
- One press reads the screen at most once: Ctrl+D, the reroll button, or **Price
  rewards**. GGG's rule talks about key presses, so counting clicks is this app's
  reading of it.
- To notice the reroll click it checks the mouse and Esc while the game is in front. It
  never watches the screen, reads game memory or clicks for you.
- One key press sends one chat command.
- With the leveling guide or the Expedition hints on, it reads the game's log, Client.txt.
  It uses it only to know where your characters are, and nothing leaves your PC. GGG allows
  this if you know about it. The hints are on to start with, and the app says so once.
- The app doesn't change the game's files. Only the optional filter script does, and
  that may break GGG's rules, so it warns first.
- It doesn't call the trade site's internal API, which GGG's developer
  documentation doesn't permit. It shows the real trade page instead. The Real value labels
  use the prices already on that page, make no requests, and can be turned off.
- Prices for uniques come from poe.ninja's documented API, once an hour.
- To find updates it asks GitHub for the newest version. It sends nothing about you.

## Files

| File | Purpose |
|---|---|
| `poe2_companion/itemparser.py` | Reads copied item text and matches mods to trade filters |
| `poe2_companion/trade.py` | Picks default filters and builds the trade link |
| `poe2_companion/site_filters.py`, `filter_panel.py` | The trade site's other filters and their panel |
| `poe2_companion/price_widgets.py` | The rows and lists of the price check |
| `poe2_companion/smart.py` | Suggests mods and learns from your checks |
| `poe2_companion/ritual.py`, `art.py` | Recognize Ritual rewards from their pictures |
| `poe2_companion/ritual_view.py`, `worth.py` | Price button, labels and what a reward is worth |
| `poe2_companion/jackpot.py` | The moving border on a jackpot |
| `poe2_companion/ninja.py` | Prices of uniques |
| `poe2_companion/web.py` | Downloads, through curl when Python can't connect |
| `poe2_companion/ritual_guide.py`, `guide.py` | What the Ritual guide knows, and the guides' windows |
| `poe2_companion/leveling.py`, `leveling_view.py` | The leveling guide, and its overlay and pages |
| `poe2_companion/stash.py`, `stash_view.py` | Searches for the stash's own search box |
| `poe2_companion/expedition.py`, `expedition_view.py` | What the Expedition guide knows, and its hints and pages |
| `poe2_companion/breach.py`, `breach_view.py` | What the Breach guide knows, and its pages |
| `poe2_companion/pages.py` | Tables and steps that the guides share |
| `poe2_companion/game_log.py` | Follows the game's log |
| `poe2_companion/panels.py` | What windows over the game share, and the trade site inside them |
| `poe2_companion/stream_window.py` | The see-through window for OBS |
| `poe2_companion/updates.py`, `update_view.py` | Look for new versions, and the notice about them |
| `build.cmd`, `tools/build.py` | Make the program that runs without Python |
| `.github/workflows/release.yml` | Tests every change, and builds and publishes new versions |
| `poe2_companion/settings_window.py` | The settings, one tab per guide |
| `poe2_companion/filter_help.py`, `scripts/` | Item filter in the Ritual window |
| `poe2_companion/winhotkey.py` | Hotkey and item copy on Windows |
| `poe2_companion/app.py` | Price check, tray icon and hotkeys |
| `poe2_companion/exchange.py`, `quote.py`, `currency_view.py` | Currency Exchange prices and their view |
| `poe2_companion/leagues.py` | Which leagues are running |
| `poe2_companion/data/compact.js` | Hides everything but the listings on the trade page |
| `tools/update_data.py` | Refreshes item and mod data after a patch |

Run the tests with `python -m unittest discover tests`.

To publish a version, raise the number in `poe2_companion/__init__.py`, describe it in
`CHANGELOG.md` and push to `main`. GitHub does the rest.

## Next

1. Guides for more mechanics
