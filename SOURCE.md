# Source

- Game data: Steam build 27643583, exported 2026-12-24 (`../game-data`, schema github.com/poe-tool-dev/dat-schema): every table, stat description file, the passive tree graph, item type files and Character.ot.
- Path of Building PoE2 commit cce19dded 2026-12-24 (`../pob2`): which gems are live, and uniques.

Regenerate: `node ../tools/export_game_data.mjs`, `git -C ../pob2 pull`, then `python build_kb.py`.
