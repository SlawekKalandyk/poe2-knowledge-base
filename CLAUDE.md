# Path of Exile 2 knowledge base

Local, game-extracted PoE2 data as Markdown. Answer PoE2 questions from these files, not from memory or the web.
Data is current as of the game build and Path of Building commit in `SOURCE.md`.

## Lookup order

1. One thing by name: open its file. File names are slugs: `Frost Wall` → `skills/frost-wall.md`, `Heavy Stun` → `mechanics/glossary/heavy-stun.md`, `Ashrend` → `items/uniques/body-armours/ashrend.md`. Glob `**/*frost*` if unsure. These files are small; read them whole.
2. "Which X has Y": grep the folder or file for Y. Every large file is written so one matching line is a complete answer: one entry per line, or table rows that include the entry's name (and, in `mods/`, its type). In folders with one file per entry (`skills/`, `supports/`, `items/uniques/`, `mechanics/glossary/`), the file name of each hit is the entry; in `ascendancies/` and `world/campaign/` it names the ascendancy or act, so open that file.
3. Small `_index.md` files (`classes/`, `ascendancies/`, `items/bases/`, `mods/`, `world/campaign/`, `mechanics/glossary/`) can be read whole. The big ones (`skills/_index.md`, `supports/_index.md`, `items/uniques/_index.md`) are tables to grep (e.g. by tag, base or name).
4. Don't read files over ~15 KB whole; grep them: `passives/notables.md`, `skills/_index.md`, `supports/_index.md`, `items/uniques/_index.md`, `mods/*.md`, `items/bases/*.md` armour files, `items/currency.md`, `items/soul-cores-and-runes.md`, `world/endgame/maps.md`, `monsters/*.md`, `mechanics/buffs-and-ailments.md`. In `mods/*.md`, `grep "maximum Life"` returns complete rows; add `-B4` only if you need the group heading.

## Layout

| Path | Contents |
|---|---|
| `skills/` | Every live active skill: skill gems (have a Tier) and granted skills (from ascendancies, items, other skills). Each file: tags, attribute split, weapon, description, cast time/cooldown/Spirit, constant effects, a level 1–20 table (required character level, cost, every value that changes), extra stat sets as `##` sections (e.g. `Lightning-Infused`), 20% quality bonus. `## Also grants: X` = a second skill the gem gives (minion commands, totem slams, a gem's built-in support effect) with its own stats and table |
| `supports/` | Every live support gem: tags, which skill types it supports, family, lineage flag, flavour, full effect text |
| `classes/` | The 8 playable classes: description, base attributes, shared tree start, ascendancies |
| `ascendancies/` | One file per ascendancy: every notable with its full text, the shortest path of small passives to reach it, multiple-choice options, linked granted skills, main-tree nodes only that ascendancy can take |
| `passives/keystones.md` | Keystones with stats, flavour, location |
| `passives/notables.md` | Main-tree notables, one line each: stats · near · anoint recipe |
| `passives/jewel-sockets.md` | Jewel sockets with location and notables within 4 passives |
| `passives/timeless-jewels.md` | Each timeless jewel: its mods, which passives in radius get replaced, the replacement keystones/notables/small passives and additions with roll ranges |
| `items/bases/` | One table per item class: requirements, damage/attacks per second/crit/reload, armour/evasion/energy shield/block/movement penalty, Spirit, charm slots, flask and charm stats, augment sockets, implicit |
| `items/uniques/` | One file per unique in a folder per item class (`body-armours/ashrend.md`): base, source, league, variants, implicits, mods with roll ranges. `_index.md` lists every unique with its base and file |
| `items/currency.md` | Currency by stash tab (Currency, Ritual, Abyss, Breach, Delirium, Expedition, Fragments) plus uncut gems, one table row per item: what it does, how to use it, stack size |
| `items/essences.md` | One row per essence and item category: tier, the item category, the guaranteed mod it adds |
| `mods/` | One file per item class (plus `waystones.md`): every prefix and suffix that can roll there, one table per mod group (`### +# to maximum Life (prefix)`); each row has tier, type (prefix, suffix, desecrated prefix/suffix, corrupted implicit), affix name, minimum item level, roll range and the base types it's limited to |
| `items/soul-cores-and-runes.md` | Runes, soul cores, idols, abyssal eyes, congealed mists, one table row per item: level, limits and where it can't be socketed, effect per item type (`Helmet: … · Gloves: …`), bonded effects |
| `mechanics/glossary/` | In-game keyword tooltips (Ignite, Heavy Stun, Spirit, Infusion …), one file per term; `_index.md` lists the terms |
| `mechanics/buffs-and-ailments.md` | Visible buffs and debuffs with their tooltip text, one line each |
| `mechanics/character.md` | Character constants (life/mana/accuracy per level, resistance and block caps, charges …), starting attributes, experience table |
| `world/campaign/` | One file per act and interlude: areas in order with area level, town/waypoint, bosses, connections; quests with rewards (class-specific rewards marked). Also `act-5.md`, `endgame.md` and `other-quests.md`, which hold quests only: the data has no campaign areas for Act 5, and Trial quests have no act |
| `world/endgame/maps.md` | Atlas maps (what waystones open), one table row per map: area level, unique map, biome, boss, map content, objective, special rules, flavour |
| `world/endgame/tablets.md` | Each tablet: its effect and the prefixes and suffixes it can roll |
| `monsters/bosses.md` | Bosses by act, Trial of the Sekhemas, pinnacle and other endgame bosses, map bosses: area, area level, life and damage multipliers, named skills |
| `monsters/spectres-and-companions.md` | Monsters that can become spectres (and, for Beasts, companions): category, life/damage multipliers, defences, resistances, Spirit cost, where they're found, named skills |
| `builds/` | The user's own builds and notes. Hand-written; the only folder you should edit |

## Reading the data

- **Tier** = the uncut gem level needed to cut that gem. No tier = not cut from an uncut gem: granted skills (the file says what grants it if a passive does), lineage supports and other special gems.
- **Skill level tables** show gem levels 1–20. The data goes to 40 (reachable only with +levels from gear); those rows aren't here. Column headers are the in-game line with `#` for the numbers; cells hold those numbers in order (`7 / 11` under `Deals # to # Cold Damage` = 7 to 11). A blank required level means no requirement. `—` = the line isn't shown at that level.
- **Attack damage: N% of base** = the skill's damage effectiveness with weapon damage (game "Attack Damage: N% of base"). **Attack speed N% of base** likewise. Attacks have no cast time; spells list theirs.
- **Supports skills of type**: game skill-type logic. `A + B` = needs both, `not A` = excludes, `or` = any. `Can't support` and `Adds skill types` work the same way.
- **Support family** is the game's grouping field; the data has no text saying what it restricts. Don't state a rule for it.
- **Near (passives)** = the closest class start on the main tree and how many passives from it (shortest path). Some starts are shared by two classes (`Witch/Sorceress`); PoE1 leftover classes (Marauder, Duelist, Shadow, Templar) are hidden. It's a location hint, not a build path.
- **Ascendancy Path** = the shortest route of passives from the ascendancy start. Other routes may exist. Abyssal Lich is a variant of Lich: half of its notables are the same nodes as Lich's, the other half are its own. Each file lists its full set.
- **Granted by** lists passive tree and ascendancy nodes, base item implicits (`Sceptres bases (implicit)`) and uniques. About 48 granted skills have no traced source (granted by other skills, shapeshift forms and the like); their files say so.
- **Items**: `( )` = roll range. In uniques, a line starting `(Boots)` exists only on that variant; `(desecrated)` at the end marks a desecrated modifier. Older versions of a unique (`Pre 0.x` in Path of Building) are left out. `Requires` on bases uses Path of Building's rule on game data: the drop level (or 80% of an implicit's level, if higher) and the game's attribute requirements. `Sockets` on bases = the augment sockets listed in the base's item type file (1 or 2); other sources can add more, and the overall cap isn't in this data. Skill-granting bases with several possible skills list each as `One variant: Grants Skill: …`.
- **Mods**: T1 = highest tier (highest item level needed), the same numbering Path of Building uses for its tooltip tier. Tiers are counted across the whole group on that item class. If rows differ in "Only on" (e.g. jewel types), compare only the rows for your base. Mod weights in the game data are all 1, so the data doesn't say how common a mod is; don't claim rarities. Grep the effect (`grep "maximum Life" mods/helmets.md`) for complete rows, or the heading template (`grep -A12 "^### .*maximum Life"`) for whole tier tables. "Desecrated modifiers" are the game's veiled-domain mods. Armour "Only on" labels (Armour/Evasion …) follow the base's attribute tag, which is what mods are restricted by; a few bases' defence values differ from their tag (Runeforged variants).
- **Essences**: `shown as:` = the text the essence displays; `adds one of:` = the mods it can actually add. The data gives no weights for most of them, so don't say how one is picked (Mark of the Abyssal Lord: 50/50).
- **Timeless jewels**: keystones are numbered by the data's conqueror index. Pairing them with variant names (Vorana, Medved …) follows Path of Building's variant order, which the data doesn't confirm. Say so if asked which variant gives which keystone. "Notable replacement weight" is the raw data value.
- **Monsters**: life/damage ×N = multiplier over a normal monster of that level. Bosses list only named skills; most boss abilities have no name in the data. A boss appears only where the area data names it. Pinnacle bosses the area data doesn't link (the Arbiters) come from the game's atlas boss monster list. Resistances for bosses aren't shown: the data has several difficulty columns and which one applies isn't documented.
- **Campaign**: areas are listed in data order, which roughly follows progression. `[DNT]` placeholder areas and quests are left out.
- **Companions**: only Beasts get companion values, because the Companion skill text says "Summon a Reviving Beast Companion". The data has companion values for every monster.
- **Atlas passive tree** isn't covered: the game files keep its nodes but not which are on the current tree.
- **Bonded** socketable effects apply only with the Shaman's Wisdom of the Maji notable (`mechanics/glossary/bonded-modifiers.md`).
- Skill names that occur more than once get the gem's internal id in the title and file name (`Mace Strike (PlayerDefault2HMace)`, `Lightning Bolt (UniqueBreachLightningBolt)`): different versions of the same skill (weapon defaults, an item-granted copy).

## Data quirks

- Stat texts are built from the game's stat values with the game's own `.csd` stat description files (`../game-data/StatDescriptions`, skill-specific ones in `specific_skill_stat_descriptions/`), parsed as Path of Building's stat describer does. Switching to them from Path of Building's Lua copies changed no page.
- The passive tree is read from the game: `PassiveSkills` plus the tree graph file `metadata/passiveskillgraph.psg` (node connections), with the node rules of Path of Building's tree export (released nodes and ascendancies only, anoint recipes, ascendancy-only nodes, Abyssal Lich's swapped nodes). Checked against GGG's official export (github.com/grindinggear/poe2-skilltree-export, 0.5.5): the same 4,914 nodes and 5,832 connections; texts match line for line except two nodes that export leaves blank.
- Critical hit chance is shown only when the data has a positive value. Secondary stat sets carry a `-200` placeholder, which is ignored.
- Some skills have effects the stat descriptions don't print (hidden stats, mechanics in the skill's code). If a number isn't in the file, say it's not in the data; never guess it.
- Which gems are live comes from Path of Building PoE2 (`Gems.lua`): the game data has no released flag, and filtering out `[DNT]`/unused gems would add about 100 removed or unreleased ones. Everything on a gem's page comes from the game tables.
- Bases come from the game tables (port of Path of Building's base export: implicit text, weapon damage conversion, defences, flask/charm stats, tags inherited through `.it` item type files). Path of Building hides some bases by hand; this list keeps them, so it has a few bases found only on uniques or not dropping (Golden Plate, Timeless Jewel, Keyblade, Energy Blade).
- Uniques come from Path of Building PoE2: the game files list unique names but not which mods each unique has. Compared with the game's unique collection, 12 uniques have no mods here (7 that Path of Building generates in code, such as Megalomaniac; the 3 element versions of Sekhema's Resolve; 2 Path of Building doesn't have). They're named at the end of `items/uniques/_index.md`; say their mods aren't in the data here. Heart of the Well (also generated) has a file, `items/uniques/jewels/heart-of-the-well.md`, with its possible mod pools. 5 uniques here aren't in the game's collection list (Reverie, Eshtera's Path, Safrin's Resolve, The Road Warrior, Zaida's Longevity). They may be new or removed, so mention that when citing them.
- Socketables: all 305 match Path of Building's rune and soul core list.
- Mods come from the game's Mods table, split into item, flask, charm, jewel, desecrated and corrupted lists by Path of Building's rules (mod domain and generation type). Jewel-domain mods with the `default` spawn tag count as `jewel`-only, as the game restricts them by domain. Compared with Path of Building's mod lists, every tier, item level and text is the same, except 5 desecrated mods whose game text reads "Spirit Reservation Efficiency of Skills".
- Spectres come from the game: monsters whose `NotSpectre` flag is off (a column the community schema leaves unnamed; the exporter names it from Path of Building's table spec), filtered by Path of Building's spectre-list rules. It covers all 619 versions Path of Building imports by hand (2 of them under the version the game's `SpectreOverrides` swaps in) and about 560 more; versions that show the same values share one row (672 rows). The Spirit costs are Path of Building's formulas on the experience multiplier, not game data.
- Granted-skill name clashes: when two skill versions share a name and neither has a tier (Lightning Bolt), item and passive grants are attached to the first one. The data can't tell which version an item grants.
- Currency is taken from the game's own stash tab layouts, so PoE1 leftovers in the game files (Heist, Delve, Blight, …) are excluded.

## Maintenance

- Everything except `README.md`, `CLAUDE.md`, `builds/` and `build_kb.py` is generated; never edit it by hand. Fix `build_kb.py` instead.
- Refresh after a game patch: `node ../tools/export_game_data.mjs`, `git -C ../pob2 pull`, then `python build_kb.py`. Check `../game-data/manifest.json` for tables marked `skipped-schema-wider` (schema not yet updated for the patch), and that `MonsterVarieties` still has a `NotSpectre` column (the exporter names it by position).
- Raw sources: `../game-data/tables/*.json` (every game table), `../game-data/StatDescriptions/**/*.csd`, `../game-data/files/` (passive tree graph, `.it` item type files, Character.ot) and `../pob2/src/Data` (Gems.lua, Uniques). Don't read them unless a field is missing here; if so, extend `build_kb.py`.
- Cross-check references (not read by the build): `../poe2-skilltree-export` (GGG's official tree export) and `../poe2-toolkit` (the `.psg` parser and tree rules `build_kb.py` ports).
