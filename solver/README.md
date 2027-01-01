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

A craft takes between a few milliseconds and about a second.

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
  for a fourth suffix or a second crafted modifier. `more_quality` is how far its quality can go
  over 20%, as on a Breach Ring. `crafting.base_rules()` gives all of these for a base.
  `"careful":true` plans only steps that can't lose a wanted modifier, ruin the item or give up a place
  for one. Essence of the Breach takes a prefix for good, so it's planned only with
  `"allow":["Essence of the Breach"]`.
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
  within a few percent, 7% at worst in the crafts tried.
- Bases that allow more or fewer prefixes and suffixes do so for blue items too.

[RULES.md](RULES.md) lists every material, item line and base that changes how crafting works, the
items it's for, and whether the planner can use it. `tools/build_craft_rules.py` makes it, and
`tests/test_rules.py` fails when something new isn't in it.

The plan never uses Omen of Whittling, but your own step can. Not modelled: Hinekora's Lock,
Bloodvials, Vaal Orbs, Putrefaction, and buying a half-finished item.
