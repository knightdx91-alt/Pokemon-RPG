# Town dressing status (WORLD_DRESSING_PLAN.md section 8: one checklist per place)

| Place | Recipe written | Tool run clean | 8-camera sheet reviewed | Phone fps checked | Owner sign-off |
|---|---|---|---|---|---|
| Pallet Town (town001) | yes (`pallet.json`) | yes (254 props, 35 models, validation + walk-bot pass) | sent 10 Dec 2026, waiting | no | no |
| Viridian City … Indigo Plateau | no | | | | |

## Pallet Town + Pallet Coast — where they stand
- **0.4.118 is out** (published by the parent session, 10 Dec 2026): the dressed town, the relief, Pallet Coast.
- **0.4.119 (built, staged, NOT published)**: the owner's fix list. Pallet: smaller / fewer edge and yard trees, grass on
  the banks by the north path (rock only on real faces), wandering shorelines west / east / south-east, the flat rock
  tops north of town back to grass, lawn paint evened out. Pallet Coast: wreck half-buried on a levelled bed, more dune
  grass / driftwood / shells / rocks, a wavy mixed meadow-sand border, smoothed waterline + shallow shelf, campfire
  light + lighthouse beam at night, more moonlight, the seam at x -546 hidden, the ridge trail as dirt.
- **This session cannot upload to the public bucket.** A release is handed over by STAGING in the private bucket,
  `wayfarer/release/<version>/` = `props/` (models not yet public), `tiles/` (the re-cut .wt files), `manifest.json`
  (tile hashes = game/data/world.json), `NOTES.md`; the parent session publishes (r2_upload.sh props -> sv/v4, tiles ->
  world/v1, then tools/build_android.sh without --bump).
- Rebuild from scratch: `python3 tools/r2_private.py down wayfarer/world_base/v1 build/world/v1_base`,
  `python3 tools/dress_all.py`, `python3 tools/kanto_routines.py`. The run is deterministic: the four hashes
  (**123_0, 123_1, 124_0, 124_1**; 124_0 also holds Viridian City, undressed so far) come out as in world.json.
- Checks, all run before staging: `bash tools/check_scenes.sh` (every scene loads, as the build does),
  `tools/wild_recipes/pallet_playtest.gd` (scripted play test: jetty, head turn, yielding, banner, berry, camp, item
  balls, behaviours, the Kingler), `tools/town_recipes/pallet_walkbot.gd` (stuck test), the two tours
  (`pallet_tour.gd`, `tools/wild_recipes/pallet_coast_tour.gd`; xvfb, Vulkan mobile; `-- <out dir> [hour] [camera
  first characters]`). Sheets: private bucket `wayfarer/dressing/pallet/` (04_* = 0.4.119).
- Not done: sit / tend / fish motions (the people models only have idle / walk / run); the `again` / `night` lines
  (brief approved, see LINES_BRIEF.md); a phone fps check; Route 1's own square ledges north of z 236 (routes come
  after the towns).
