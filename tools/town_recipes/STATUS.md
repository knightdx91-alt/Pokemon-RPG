# Town dressing status (WORLD_DRESSING_PLAN.md section 8: one checklist per place)

| Place | Recipe written | Tool run clean | 8-camera sheet reviewed | Phone fps checked | Owner sign-off |
|---|---|---|---|---|---|
| Pallet Town (town001) | yes (`pallet.json`) | yes (254 props, 35 models, validation + walk-bot pass) | sent 10 Dec 2026, waiting | no | no |
| Viridian City … Indigo Plateau | no | | | | |

## Pallet Town — where it stands (v0.4.118, built, NOT released)
- Everything is committed, but nothing public changed: the re-cut world tile `124_0.wt` and the new prop models are
  only in `build/` on the machine that ran the tools.
- **Release order (after the owner's "release"), in this order:**
  1. `python3 tools/sv_village_props.py <Scarlet romfs>` (if `build/sv` is gone) and upload the props the layout uses:
     copy the `objects_un_*` / `plants_un_*` files named in the layout's `dress` decor into a folder and
     `bash tools/r2_upload.sh <folder> sv/v4` (3.1 MB; the Legends Arceus pieces `la_*` are already there).
  2. `python3 tools/town_dress.py town001` (re-creates `build/world/v1/124_0.wt` from the live tiles: put the 16 live
     tiles in `build/world/v1` first; the hash must come out as the one in `game/data/world.json`), then upload that one
     tile: `bash tools/r2_upload.sh <folder with 124_0.wt> world/v1`.
     Phones on older versions will download the new tile too (new streets and trees, no fences until they update).
  3. `tools/build_android.sh` WITHOUT `--bump` (the version is already raised to 0.4.118).
- Screenshots: `tools/town_recipes/pallet_tour.gd` (xvfb, Vulkan mobile; `-- <out dir> [hour] [camera digits]`),
  stuck test: `tools/town_recipes/pallet_walkbot.gd` (`--headless ... -- <report file>`).
  Sheets are in the private bucket under `wayfarer/dressing/pallet/`.
- Not done for Pallet: sit / tend / fish motions (the converted people only have idle / walk / run), the people's
  `again` / `night` lines (the owner approves the brief first), a phone fps check, a white picket fence (no game has one).
