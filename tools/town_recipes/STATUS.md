# Town dressing status (WORLD_DRESSING_PLAN.md section 8: one checklist per place)

| Place | Recipe written | Tool run clean | 8-camera sheet reviewed | Phone fps checked | Owner sign-off |
|---|---|---|---|---|---|
| Pallet Town (town001) | yes (`pallet.json`) | yes (254 props, 35 models, validation + walk-bot pass) | sent 10 Dec 2026, waiting | no | no |
| Viridian City (town002) + Viridian Lowlands | yes (`viridian.json`, `tools/wild_recipes/viridian_lowlands.json`) | yes (validation passes; zone play test) | first sheets sent 10 Dec 2026 | no | no |
| Pewter City (town003) | yes (`pewter.json`) | yes (validation; walk-bot 33 of 33, 0 stuck) | first sheet sent 10 Dec 2026 | no | no |
| Cerulean City … Indigo Plateau | no | | | | |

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

## Viridian City + Viridian Lowlands — where they stand (built locally, NOT in the committed dressing order)
- Recipes, tours and the tools are committed. **Held back until 0.4.119 is published** (Viridian shares tile 124_0 with
  Pallet): `tools/town_recipes/ORDER.json` with the two new entries, `game/data/world.json`, the layout, the walk grid
  `game/data/kanto/walk/town002.json`, routines. A copy is in the private bucket `wayfarer/wip/viridian/` (put the files
  back, or just add `["town_dress", "town002"], ["wild_zone", "viridian_lowlands"]` to ORDER.json and run
  `tools/dress_all.py` + `tools/kanto_routines.py`: the run is deterministic).
- Tiles it re-cuts: 123_-1, 123_0, 124_0 (+ Pallet's 123_1, 124_1 unchanged from 0.4.119).
- Viridian: Let's Go's 1.5 m ledges inside the city softened into slopes, streets with kerbs and tall street lights, a
  natural pond where the square pit was (drawn by the game as its own water disc: layout `ponds`), hedged / fenced
  house lots, a park grove, benches, flower beds at Let's Go's flower spots, 15 day plans, a trail north-west through
  the grove to the Lowlands. Let's Go's own spots (lamps, benches, flowers, street trees, pond) are kept in the
  recipe's `lge` block (`tools/lge_kanto_lines.py` reads them).
- Viridian Lowlands: a made-up valley (x -607..-521, z -334..21) between Route 23's low ground and the Viridian Forest
  plateau: high shelf at the south end (the overlook), a winding river at sea level with two fords, meadow, water
  meadow, copse with a camp, the giant oak on a knoll, a standing rock, a Lv. 30 Nidoking on the west bank.
- Sheets: private bucket `wayfarer/dressing/viridian/`.
- Checks: `tools/town_recipes/town_walkbot.gd -- <report> town002` (any town): 42 of 42 stops, 0 stuck; zone play test 0 failed.
- Not done: the Gym tower glows as one white slab at night and the Pokémon Center stays dark; new models staged for a
  release, the Lowlands' straight east wall (the Forest plateau's own edge).

## Pewter City — where it stands (built locally, NOT in the committed dressing order; same hold-back as Viridian)
- Tile 124_-2. Let's Go paints Pewter's street grid in a grass layer (splat layer 1, so the streets read as lawn
  stripes): the recipe paves the grid (layer 52), repaints the leftovers as lawn (`lawn_over`, `lawn_mix`,
  `lawn_margin`), softens the ledges, adds street lights every 26 m (`lamp_every`), a fountain square, benches, the two
  hedged flower gardens where Let's Go has its planters, trees on the lawns, fenced lots for three houses.
- People: 16 plain day plans written by `tools/town_recipes/default_routines.py town003` (stroll by their Let's Go spot,
  home in the evening): to be hand-tuned like Pallet's and Viridian's.
- No wild zone yet (the plan's Moon Foothills sits by Routes 3-4). Sheets: `wayfarer/dressing/pewter/`.
- Tours for any town: `tools/town_recipes/town_tour.gd -- <out> <hour> <camera chars or ""> <cx> <cz> <radius>`.
