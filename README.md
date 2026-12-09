# PoE2 knowledge base

Markdown knowledge base for Path of Exile 2, generated from the game's own data files (plus Path of Building PoE2 for which gems are live and for uniques), for answering questions with Claude. See `CLAUDE.md` for the layout and how to read it, `SOURCE.md` for the data version.

Regenerate: `node ../tools/export_game_data.mjs`, `git -C ../pob2 pull`, `python build_kb.py`.

Done: skills, supports, classes, ascendancies, passives (keystones, notables, jewel sockets, timeless jewels), items (bases incl. flasks and charms, uniques, currency, essences, soul cores and runes), mods (per item class, waystones), campaign (acts, quests), endgame (maps, tablets), bosses, spectres and companions, buffs and ailments, character basics, glossary.
Not covered: atlas passive tree, hand-written mechanics formulas.
