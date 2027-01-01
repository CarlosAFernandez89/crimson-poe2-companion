# Third-party data

`items.json`, `stats.json` and `art.json` are derived from Exiled Exchange 2
(https://github.com/Kvan7/Exiled-Exchange-2), a fork of Awakened PoE Trade.
The mod matching rules in `itemparser.py` follow the same project. The starts and
rewards of Verisium Remnants in `expedition.json` come from it too.

MIT License

Copyright (c) 2020 Alexander Drozdov

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

# Item names for the exchange, and mods

`exchange.json`, `rolls.json` (the mods each base can have) and `extras.json` (corruptions,
runes and bases) come from RePoE's data for Path of Exile 2
(https://github.com/repoe-fork/poe2), under the MIT License. The item names
themselves belong to Grinding Gear Games.

# Crafting planner

The modifier weights in `crafting.json` come from PoE2DB (https://poe2db.tw), which shares its
content under CC BY-NC-SA 3.0 (https://creativecommons.org/licenses/by-nc-sa/3.0/). They were
changed: gaps are filled from similar items, and changes from the 1.0.1 patch notes are applied.
Each tier says where its weight is from. `crafting.json` and `tools/poe2db_weights.json` are shared
under the same licence, for non-commercial use only.

The modifiers, tags, essences and desecrated modifiers in it come from RePoE (MIT, see above) by way
of Crafted Exile (https://github.com/XtremeBOSSNL/crafted-exile), and the prices from PoETool. Both
are under the MIT License.

# Leveling guide

The steps in `leveling.json` come from domistae's leveling guide
(https://github.com/domistae/poe2-leveling), changed to fit this app:

MIT License

Copyright (c) 2026 domistae

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

# Item pictures

`art.json` only lists where Grinding Gear Games publishes the item pictures. The app
downloads them from there for its own use. They belong to Grinding Gear Games and
aren't part of this project.

# Fonts

The fonts in `fonts/` are Alegreya Sans and Alegreya Sans SC by Juan Pablo del
Peral, Huerta Tipografica, under the SIL Open Font License in `fonts/OFL.txt`.
