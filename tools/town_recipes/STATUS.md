# Town dressing status (WORLD_DRESSING_PLAN.md section 8: one checklist per place)

| Place | Recipe written | Tool run clean | 8-camera sheet reviewed | Phone fps checked | Owner sign-off |
|---|---|---|---|---|---|
| Pallet Town (town001) | yes (`pallet.json`) | yes (254 props, 35 models, validation + walk-bot pass) | sent 10 Dec 2026, waiting | no | no |
| Viridian City … Indigo Plateau | no | | | | |

## Pallet Town + Pallet Coast — where they stand (v0.4.118, built, NOT released)
- Second pass (10 Dec 2026): white-painted picket, terrain relief, natural inlet, south garden, walkable jetty, street
  edging, the west trail to Pallet Coast; the wild zone `pallet_coast` (tools/wild_recipes/).
- Everything is committed, but nothing public changed. The re-cut tiles are only in `build/world/v1` on the machine
  that ran `tools/dress_all.py`: **123_0, 123_1, 124_0, 124_1** (124_0 also holds Viridian City, undressed so far).
- **Release order (after the owner's "release"):**
  1. Base tiles: `python3 tools/r2_private.py down wayfarer/world_base/v1 build/world/v1_base`, then
     `python3 tools/dress_all.py` and `python3 tools/kanto_routines.py`. The four hashes must come out as the ones in
     `game/data/world.json` (the run is deterministic).
  2. Props: `python3 tools/sv_village_props.py <Scarlet romfs>`, copy the `objects_un_*` / `plants_un_*` models the
     layout's `dress` / `zone` decor names that aren't in R2 yet into a folder, `bash tools/r2_upload.sh <folder> sv/v4`
     (about 3 MB; every `la_*` piece and the lighthouse are already there).
  3. Tiles: `bash tools/r2_upload.sh <folder with the four .wt> world/v1`. Phones on older versions download them too
     (new land west of Pallet, no props until they update).
  4. `tools/build_android.sh` WITHOUT `--bump` (the version is already 0.4.118).
- Screenshots: `tools/town_recipes/pallet_tour.gd`, `tools/wild_recipes/pallet_coast_tour.gd` (xvfb, Vulkan mobile;
  `-- <out dir> [hour] [camera first characters]`); stuck test `tools/town_recipes/pallet_walkbot.gd`.
  Sheets: private bucket `wayfarer/dressing/pallet/`.
- Not done: sit / tend / fish motions (the people models only have idle / walk / run); the `again` / `night` lines
  (brief approved, see LINES_BRIEF.md; written after the sheet); a phone fps check.
