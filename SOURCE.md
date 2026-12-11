# Source

- Game data: Steam build 27312575, exported 2026-12-11 (`../game-data`, schema github.com/poe-tool-dev/dat-schema): every table, stat description file, the passive tree graph, item type files and Character.ot.
- Path of Building PoE2 commit d6633d642 2026-12-11 (`../pob2`): which gems are live, and uniques.

Regenerate: `node ../tools/export_game_data.mjs`, `git -C ../pob2 pull`, then `python build_kb.py`.
