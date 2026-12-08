# Source

- Game data: Steam build 26744644, exported 2026-12-08 (`../game-data`, schema github.com/poe-tool-dev/dat-schema).
- Path of Building PoE2 commit 85a2b8dbe 2026-12-07 (`../pob2`): live gem list, passive tree 0.5, stat description texts.

Regenerate: `node ../tools/export_game_data.mjs`, `git -C ../pob2 pull`, then `python build_kb.py`.
