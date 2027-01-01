# Crafting solver

Finds the cheapest way to make an item with the modifiers you pick, and what to do with any
item you end up with on the way. Written in C++20 without libraries.

    python tools/build_solver.py                              builds it into poe2_companion/bin
    python tools/craft.py solve Rings "rarity suffix" 14:2    a plan in words

## How it works

1. **Every item the craft can lead to** is listed: which wanted modifiers it has, how many
   unwanted ones, and what is fractured, desecrated or crafted. Six wanted modifiers make about
   68,000 items, 2.2 million moves and 15 million outcomes. All processor threads but one share
   the work.
2. **The cheapest move for each** comes from policy iteration: price the plan, switch every item
   to its best move, repeat until nothing changes. Starting over with a new base is always one
   of the choices. Pricing a plan means solving one equation per item, which GMRES does.
3. **A check plays the plan** a few thousand times on single items, with every modifier kept
   apart. It shares only the plan with the steps above. It also gives the spread of the cost.

A craft takes between a few milliseconds and about a second. Six wanted modifiers on an item with many
special ones can take a few seconds, and seven (with Serle's Triumph) about half a minute.

## Talking to it

`craft crafting.json` reads one JSON request per line and answers each with a line of JSON.
Answers carry the request's `id`.

- `{"cmd":"solve","item":"Rings","want":[[14,2],[23,1]],"level":82}` `want` holds a modifier's
  place in the item's list and the worst tier that's good enough. Words work too:
  `"want":["rarity suffix"]`. Also: `base` (the price of a base, in Exalted Orbs), `effort` (what
  a click is worth), `prices`, `without` (materials not to use), `threads`, `runs` and `seconds`
  for the check.
  `"from":{"rare":true,"mods":[{"mod":14,"tier":1,"fractured":true},{"side":"prefix"}]}` plans from an
  item you already have. The costs are then from that item, and `from` in the answer says what it's worth.
  `crafting.read_item()` makes this from the text the game copies.
  `"limits":[1,-1]` is an item with one more prefix and one less suffix, `never` lists modifiers its
  base can't roll, and `"runes":["Serle's Triumph","Astrid's Creativity"]` lets the plan socket those
  for a fourth suffix or a second crafted modifier. Runes like Uhtred's Sidereus are used without asking when a
  wanted modifier needs one, and a rune of Aldur in `runes` may turn damage into a wanted one. `sockets` is how
  many augment sockets the item has for them, if not the usual number. `more_quality` is how far its quality can go
  over 20%, as on a Breach Ring. `crafting.base_rules()` gives all of these for a base.
  `"careful":true` plans only steps that can't lose a wanted modifier, ruin the item or give up a place
  for one. Essence of the Breach takes a prefix for good, so it's planned only with
  `"allow":["Essence of the Breach"]`, and `"Omen of Putrefaction"`, which corrupts the item, works the same way.
  `"blue":true` keeps an item blue, with Augmentation and Annulment in turns, and never gives it up until as
  many wanted modifiers are on as fit there, two at most. `stay` in the answer says how many that is.
  `"finish"` is what comes after the last modifier: `{"enchant":2,"upgraded":true}` for a corruption
  enchantment by its place in the item's list, `{"siphon":true}` for a Vaal Siphoner, or
  `{"rune":"Passion of Aldur"}`. The wanted modifiers are then the ones before it.
- `{"cmd":"compare"}` takes what `solve` does, and only says what the craft costs. The solved craft stays as it
  is, and any other command stops this one.
- `{"cmd":"next","rare":true,"mods":[{"mod":14,"tier":1},{"side":"prefix","desecrated":true}]}`
  lists every way on from that item in the last solved craft, the cheapest first: its cost, each
  outcome with its chance, and `left`, what finishing costs on average if you use it now. `left` counts your clicks too (`effort`) and
  decides the order; `spend` is the same plan in currency alone.
  `"have"` takes an item the way answers describe it, so an outcome can be asked about next.
  `do` is `use`, `start_over` or `done`, and `then` names what the plan uses next.
  A way that puts the item at risk says so: `loses` is the chance to lose a wanted modifier or the
  whole item, and `takes` the chance that an unwanted one stays for good on `takes_side`.
  `"fresh":true` asks about a white base, and `"ways"` limits the list (12).
  `"use":["Exalted Orb","Omen of Dextral Exaltation"]` tries a step of your own. `yours` in the answer
  has its outcomes like the others, or `"possible":false` and `why`. Items the plan never leads to
  are worked out then. `"use":"all"` answers for every step there is.
- `{"cmd":"route"}` takes an item like `next` does, and lists the few steps that lead from it to the
  finished item when each goes well: the plan's likeliest way through, without doing anything twice.
  Each step has the item before it (`have`), its `move`, its `outcomes`, and the one it needs (`goal`).
  `over` says that the item isn't worth finishing, so the steps start from a white base.
  An item is described by `good`, `low`, `like` (one of another element, which can be turned), `near` (one
  tier too low), the unwanted ones in `junk`, its marks and runes, and `end` once it's corrupted.
- `{"cmd":"steps"}` lists every set of materials that makes a step on the solved item, the main one first.
- `{"cmd":"stop"}` stops solving. A new `solve` does too.

## What it assumes

The rules are in `model.h`. These aren't certain:

- Modifier weights are community estimates from poe2db, mostly from before 1.0. Where nobody has
  measured one, it's taken from similar items or guessed, and the answer says so (`borrowed`, `guessed`).
- A bone offers one desecrated-only modifier for sure, and each other choice is one 8% of the time.
- Full quality with an Omen of Catalysing Exaltation makes matching modifiers 5 times as likely
  (Craft of Exile's estimate, 20% for each 1% quality and 12% above 20%), and takes 20 catalysts.
- A bone without a Necromancy omen goes to a side with room, 50/50 when both have some.
- Essence of the Breach lets the item's quality go 20% higher, and its modifier counts as fractured and crafted.
- A Forgemark gives one random modifier of the same side, not a choice of three.
- Essence of the Abyss leaves its mark on a random side with room.
- Unwanted modifiers are only counted, not told apart. The check does tell them apart. They agree
  within a few percent for most crafts. In the worst ones tried the plan's cost was 11% too high.
- Bases that allow more or fewer prefixes and suffixes do so for blue items too.

[RULES.md](RULES.md) lists every material, item line and base that changes how crafting works, the
items it's for, and whether the planner can use it. `tools/build_craft_rules.py` makes it, and
`tests/test_rules.py` fails when something new isn't in it.

- Runes go into an item at any stage, a white base included. Serle's Triumph gives a rare item 3 prefixes and
  4 suffixes, and a blue one 1 and 2, as a player saw in the game. The plan waits with Astrid's Creativity
  until the item is rare, because it does nothing before that.

Guessed, because nobody has published the odds. The window says so next to these steps:

- Modifiers from special runes, Bloodvials and liquid emotions are as likely as an ordinary one, or as each other.
- An otherworldly modifier from an Altered bone is as likely as any other desecrated one.
- A Vaal Orb does nothing, rolls new modifiers, adds an enchantment or adds a socket, a quarter each.
- An Architect's Orb destroys half of the items and gives the rest one of the other enchantments.
- Omen of Putrefaction gives six modifiers with three choices each.
- A flux, a sacrifice or a Vaal Siphoner picks one of the modifiers it can change, all equally likely.
- Hinekora's Lock shows one result, and each look takes a new Lock.

The plan never uses Omen of Whittling, but your own step can. Not modelled: buying a half-finished item.
