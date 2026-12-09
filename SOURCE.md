# Source

- Game data: Steam build 26744644, exported 2026-12-08 (`../game-data`, schema github.com/poe-tool-dev/dat-schema): every table, stat description file, the passive tree graph, item type files and Character.ot.
- Path of Building PoE2 commit 85a2b8dbe 2026-12-07 (`../pob2`): which gems are live, and uniques.

Regenerate: `node ../tools/export_game_data.mjs`, `git -C ../pob2 pull`, then `python build_kb.py`.
