# Syncing the War Table to Discord

The Discord bot polls `snapshot.json` in this repo every 5 minutes. This is how Claude refreshes it.

1. Attach this repo with push access (`add_repo` texansfan1337/war-table-feed, access `push`) and clone it to `/home/claude/war-table-feed`.
2. Export **only** these War Table collections with ArtifactData `list` + `out_dir` into one empty folder (call it EXPORT):
   `quests`, `factions`, `regions`, `characters`, `pursuits`, `meta`.
   Artifact: https://claude.ai/artifact/A91a17n8TPbBPqft9QMrCx
   **Never export `dm` or `drafts`.** They are DM-only.
3. Run: `python3 -I tools/build_snapshot.py EXPORT snapshot.json`
   - Prints `NO CHANGE` when the board already matches: stop there, commit nothing.
   - Otherwise it writes a new snapshot with an automatic player-safe changelog (new, completed, updated and removed quest titles; date change). Pass `--changes-file` instead to supply your own changelog after an approved recap.
4. Check for leaks: `grep -ciE '"truth"|"trigger"|"pointsTo"' snapshot.json` must print 0.
5. Commit `snapshot.json` and push to `main`.

## Maps

`maps/` holds copies of the campaign's map pages, shown on the player board's Maps tab (`MAPS` list in `index.html`). When a map artifact changes, copy the new page over its file here (and into the War Table) so the copies don't go stale, then run `python3 tools/stamp_maps.py` and commit `index.html` too. The stamp adds a content hash to the map link; without it, browsers keep showing the old map. The hourly sync never touches `maps/`.

## Loot

The Loot tab reads `loot.json`. A GitHub Action (`.github/workflows/loot.yml`) runs every 15 minutes. It downloads the party loot Google Doc as text and rebuilds `loot.json` with `tools/build_loot.py`, committing only when something changed. The doc must stay shared as "Anyone with the link can view". Write one item per line. A line listing platinum/gold/silver/copper is the purse, and a heading line such as `Magic items:` puts the lines under it in that category. Without a heading, the parser sorts items by keyword. The Claude sync never touches `loot.json`. To sync right away, run the workflow from the repo's Actions tab ("Run workflow").

## Projects

The Projects tab reads `projects.json` (the Lithos Authority's ten projects). It is edited by hand and the snapshot sync never touches it.

- `started` is the in-game start date (3 Flamerule 1487 DR). The page works out the day count from it and from the board's calendar in `snapshot.json`.
- Progress is rolled every `rollEveryDays` days from the start: 13 Flamerule, 23 Flamerule, 2 Eleasis (Midsummer counts as a day). After each round of rolls, add 1 to `rollsDone`.
- When a step is finished, set its `done` from `null` to the in-game date, such as `"13 Flamerule"`.
- This file is public. Keep DCs, setbacks, payoffs and DM notes out of it.
