# World dressing plan — every town and route, Pallet Town first

Written 9 Dec 2026 at the owner's request ("a full plan I can then have you do later"). Nothing here is built yet.
Read CLAUDE.md first (world pipeline: "The planet", "Kanto's towns", "Bigger Kanto", v0.4.98 yards, v0.4.104 x3 scale).

## 1. The problem, measured

From `game/assets/sv/world_layout.json` (v0.4.117), within 90 m of Pallet's middle:

| Thing | Count |
|---|---|
| Buildings | 3 (player house, rival house, Oak's lab) inside a 31 m x 16 m patch |
| Flowers | ~180 (4 kinds) |
| Hedge pieces | 4 |
| Trees | 2 |
| Fences, walls, lamps, benches, mailboxes, crates, wells, jetty, laundry | 0 |
| People spots / signs | 11 / 4 |

Why:
1. Let's Go bakes fences, ledges, garden edges and paths into its ground mesh; `tools/lge_kanto_towns.py` only converts
   placed objects (doors, people, flowers, grass, cut trees, lamps), so the town's "furniture" never arrives.
2. `tools/kanto_yards.py` adds hedges, two pots, shrubs, one tree and sometimes a table per house: no fences, no props.
3. Ground paint (`tools/lge_kanto.py`, splat) is one street layer (52) + lawn; no footpaths, soil beds or edging.
4. At x3 scale the town is small and nothing frames it (no tree line, shoreline detail or backdrop).
5. People stand or stroll 2.5 m; nothing else moves.

The Scarlet village the house models come from is dressed by hundreds of instanced props
(`world/scene/parts/field/unity_output/town_t01_field_streaming_s_/ins_root_<model>_NNN_X00_Z00.trins`,
read by `tools/sv_paldea.py`). We converted the houses, not the dressing.

### Every town has the same problem

Same file, per town (props converted from Let's Go's placed objects only; "other" is mostly route grass / cut trees):

| Town | Buildings | Flowers | Trees | Hedges / shrubs | Lamps | Pots / tables | Other |
|---|---|---|---|---|---|---|---|
| Pallet Town | 3 | 180 | 2 | 5 | 0 | 0 | 0 |
| Viridian City | 5 | 233 | 3 | 8 | 0 | 3 | 119 |
| Pewter City | 8 | 223 | 7 | 29 | 0 | 4 | 64 |
| Cerulean City | 11 | 318 | 5 | 45 | 0 | 2 | 27 |
| Lavender Town | 6 | 140 | 5 | 22 | 0 | 6 | 1 |
| Vermilion City | 8 | 130 | 2 | 12 | 0 | 1 | 58 |
| Celadon City | 12 | 424 | 10 | 23 | 0 | 4 | 82 |
| Fuchsia City | 10 | 162 | 4 | 34 | 0 | 6 | 246 |
| Cinnabar Island | 5 | 116 | 2 | 13 | 0 | 3 | 15 |
| Indigo Plateau | 1 | 175 | 0 | 0 | 0 | 0 | 30 |
| Saffron City | 9 | 80 | 4 | 41 | 17 | 8 | 121 |

No town has a fence, wall, bench, mailbox, well, stall, crate or jetty; only Saffron has street lamps. Cities with a
dozen buildings have ten trees or fewer. The 23 routes have no fences, ledges or landmarks either. So this is a WORLD
plan: one tool and one prop library, a recipe per town and per route, Pallet as the proof, then everything else, and
the same pipeline for each later region (section 8).

## 2. Goal and acceptance

Pallet reads as a lived-in village from every approach, in the Scarlet / Z-A look, with no Let's Go art shown.
Done means, checked on screenshots from 8 fixed cameras (4 approaches, 2 street level, 1 overhead, 1 evening) and then on
the owner's phone:

- Every house has a bounded yard (fence or wall line with a gate gap at the path).
- No 10 m x 10 m square inside the town boundary is bare lawn or bare paving.
- The town edge is closed on three sides by trees / rocks; the south reads as a shore with a jetty.
- At least 6 things move (people on routes, small Pokémon, birds, laundry or flags in the wind, smoke or lit windows).
- Walking: nothing blocks a door, a sign, a person's spot or the route exits; the player can't get stuck (flood-fill test).
- Frame rate on the phone in Pallet is no lower than before (measure before and after; prop budget in section 6).

## 3. Work, in order

### Step 0 — Baseline (half a day)
- Script `scratch/pallet_tour.gd` (xvfb, Vulkan mobile): the 8 cameras above → PNGs. Keep them as "before".
- Record fps and draw counts in Pallet on the phone's DBG log.

### Step 1 — Prop library from Scarlet's starting village (1 day)
- New tool `tools/sv_village_props.py <Scarlet romfs> <out>`:
  - List every model instanced in `town_t01_field_streaming_s_` (reuse `sv_paldea.py`'s instance reader) with counts and
    bounding boxes; also scan `field_graphic/terrain_model/objects_un_*` for village props not instanced there.
  - Convert each with `sv_model.convert` (MAX_TEX 512) to `build/sv/<model>.glb`; write
    `game/data/village_props.json`: {model, size [x,y,z], footprint radius, category, blocks (bool), snap (ground / wall)}.
  - Categories to fill (pick the real model names from the listing; don't guess names): fence straight / corner / gate,
    low stone wall, garden bed, mailbox, door lamp, street lamp, bench, table + chairs, barrel, crate, cart, well, notice
    board, laundry line, flower box, pot variants, woodpile, small boat, jetty planks, rope post, stepping stones.
  - Anything Scarlet lacks (picket fence, jetty) → look in Legends Z-A (`field/model/t1/...`, `tools/za_people.py`-style
    path recovery) and Legends Arceus (`tools/la_terrain.py` Models), then note what is still missing.
- Upload to R2 `sv/v4` (`tools/r2_upload.sh`); SvAssets loads them on demand like the existing decor.
- Output for review: one contact sheet per category (scratchpad `tm/sheet.gd` pattern).

### Step 2 — Town dressing tool (2–3 days)
New `tools/town_dress.py` (replaces `kanto_yards.py`; run after `lge_kanto_towns.py`, before `world_tiles.py`).
Input: layout houses / doors / people / signs, `build/world/kanto.npz` (heights, water, splat), `village_props.json`,
and a per-town recipe file `tools/town_recipes/<town>.json`. Output: layout `decor` (marked `dress`), `blocks`, splat edits.

Rules it applies, in this order:
1. **Lots.** For each house: a lot rectangle = footprint + front yard (6.5 m) + side margins (2 m) + back yard (4 m),
   clipped against other lots, streets (splat layer 52), water, slopes > 0.35 and a 2 m clear disc at every door,
   person spot and sign.
2. **Boundary.** Fence or low wall along the lot edge, corner pieces at corners, a gate gap centred on the door path
   (1.6 m). Fences are `blocks` (oriented, 0.3 m thick).
3. **Path.** Stepping stones / dirt strip from the door to the nearest street: paint a 1.2 m soil strip in the splat with a
   soft 0.6 m edge; stones every 1.1 m.
4. **Front yard set** (seeded by house key so it never changes between runs): mailbox at the gate, lamp by the door,
   two flower boxes, one bench or table set, 1–2 garden beds (soil layer + flowers).
5. **Back yard set:** laundry line or woodpile, crates / barrels against the wall, one fruit or shade tree.
6. **Commons.** Recipe lists town-level pieces by position relative to the town centroid: well or notice board, street
   lamps every ~14 m along streets, benches facing the commons, carts by the lab / shop.
7. **Edge.** Tree line 6–10 m outside the outermost lot on the sides the recipe names (dense: 1 tree / 4 m, two rows,
   bushes between), gaps at route exits; rocks + reeds within 3 m of water; tall grass belt toward the route.
8. **Water.** Where the recipe says `jetty`: planks from the shore outward (ray to the first water cell ≥ 0.6 m deep),
   rope posts, a small boat.
9. **Validation** (fails the run): flood fill from the spawn reaches every door, sign, person and route exit; no prop
   inside a blocker of another; prop count ≤ budget.

`tools/town_recipes/pallet.json` (hand-written): fence style, which sides get the tree line (W, N-with-gap, E), jetty at
the south shore, well in the middle, lab forecourt (cart, crates, notice board), two extra garden plots where Let's Go
has its fenced flower patches (positions from Let's Go's ground mesh, see Step 3).

### Step 3 — Recover Let's Go's baked fences and ledges (1–2 days, optional but improves fidelity)
- In `tools/lge_kanto.py`, when reading a town's ground mesh, detect thin vertical quads (height 0.3–1.2 m, thickness
  < 0.3 m) and long 0.3–0.6 m steps: export them as polylines in Let's Go coordinates → `build/world/kanto_lines.json`
  {town/route: {fences: [...], ledges: [...]}} through the same `warp()`.
- `town_dress.py` then lays Scarlet fence pieces along those polylines instead of the lot rectangles where they exist,
  and routes get their fences / jump ledges back (ledges as a low rock edge + `blocks` one-way later).

### Step 4 — Ground detail (1 day)
- In `lge_kanto.py` town pass: break up the single paved layer: 3–4 m paved street centre, worn dirt shoulders, grass
  tufts at edges; darker soil under garden beds; pebbles at the shore. Keep one base layer per area (no seams).
- Small scatter (clover, short flowers, stones) at low density across lawns via the existing plant grid.

### Step 5 — Life (2 days)
- **People routes:** `game/data/kanto/people.json` gains optional `route` [[x,z,wait_s]...] and `sit` (bench id); sv_field
  walks them (existing walk motion), sits on benches where a sit motion exists (check `motion_uq` names; else stand).
- **Yard Pokémon:** 2–3 small species per town from the town's nearby route table, wandering inside a lot (reuse the
  wild wander with `tame: true`: no battle, turns to look at you).
- **Birds:** a small flock that takes off when you come within 6 m (one mesh, GPU particles for the scatter).
- **Wind:** laundry and flags use `sv_wind.gdshader`.
- **Evening:** door lamps and windows glow from 18:00 (emission on the lamp models; `sv_tiled`/standard shader needs an
  emission term — small shader change), chimney smoke particles on two houses.

### Step 6 — Runtime (1 day)
- `sv_world.gd _decor()`: accept oriented box blockers (fences) in `_dblock`; group dressing into MultiMeshes per model
  per 64 m cell (already the pattern); draw-distance per category (small props 40 m, fences 80 m, trees 200 m).
- SvAssets VERSION bump; late-fetch the dressing models within 350 m like people (`late_models`).
- Save compatibility: none needed (layout only).

### Step 7 — Check, release (half a day)
- Re-run the 8 cameras → "after" sheet for the owner; flood-fill + stuck test (walk bot along streets for 2 minutes);
  phone build through `tools/build_android.sh --bump`; owner walks Pallet on the Fold; fps compared with Step 0.
- CHANGELOG / CLAUDE.md entry (tool order becomes: lge_kanto → world_tiles → lge_kanto_towns → town_dress →
  world_tiles → kanto_surf → lge_caves → kanto_story → lge_buildings → kanto_items → kanto_map).

### Step 8 — Roll out to the other towns (about 1 day each, hand pass included)
Order: Viridian, Pewter, Cerulean, Vermilion, Lavender, Celadon, Saffron, Fuchsia, Cinnabar, Indigo. Each gets a recipe
file (style per town already in `STYLE` in `lge_kanto_towns.py`): city towns use walls, street lamps, planters, market
stalls and paved plazas instead of picket fences; Lavender muted; Vermilion harbour set (crates, bollards, nets);
Cinnabar volcanic rock edges. Then the same tool with a "route" recipe for fences, signs and rest spots on routes.

## 4. Other problems found in this evaluation (separate from dressing)

| Area | Problem | Fix sketch |
|---|---|---|
| Towns | Same emptiness everywhere | Step 8 |
| Routes | No fences / ledges, few landmarks | Step 3 + route recipes |
| Interiors | Many stand-in rooms | Replace per building from Z-A / Scarlet rooms as found; furnish empties with the prop library |
| Battles | No per-move effects; attack motions only on Scarlet / Z-A models | Effect library keyed by move type + category |
| People | Idle only outdoors; 10 townsfolk looks reused a lot | Step 5 routes; widen `LOOK_MODEL` pools |
| Team Rocket | No uniform (businessman stand-in) | Owner's call: recolour a Z-A outfit via the colour tables, or commission |
| Shield / Ultra Moon models | Flatter shading than Scarlet's | Unify through one lit shader with per-source tuning |
| Phone checks | Several 0.4.9x–0.4.11x builds never confirmed on the Fold | One owner pass with a checklist after dressing ships |

## 5. Decisions the owner should make before work starts
1. Fence style for Pallet: white picket (classic Pallet) if a matching model exists in the three games, else Scarlet's
   wooden village fence.
2. Whether Step 3 (recovering Let's Go's own fence lines) is wanted, or the rule-based lots are enough.
3. Whether evening lighting (Step 5) should follow the phone clock like wild Pokémon do.
4. Mock-up review: the plan includes an "after" screenshot sheet before any update is released.

## 6. Budgets (so the phone doesn't slow down)
- Pallet dressing: ≤ 450 prop instances, ≤ 35 distinct models, ≤ 60 MB extra download (512-px textures), all instanced.
- Each later town: ≤ 900 instances; city towns may reuse one shared prop set.
- If fps drops more than 2 on the Fold in the Step 7 comparison, cut draw distances first, then instance counts.

## 7. Rough size
Pallet end to end (Steps 0–7): about 8–10 working days of session time including the optional Step 3.
Remaining ten towns + routes: about 10–12 more.

## 8. Beyond Kanto: the same pipeline for every region

The tool, prop library, validation and budgets are region-independent. A new region (Johto next, per WORLD_PLAN.md)
needs only: its layout from that region's source game, a `STYLE` per town, a recipe per town / route, and any props the
library lacks. Rules for all regions:

- **Three settlement kinds** drive the defaults: *village* (picket / wooden fences, gardens, wells: Pallet, Lavender,
  New Bark…), *city* (walls, planters, street lamps, plazas, stalls, awnings: Viridian, Celadon, Saffron, Goldenrod…),
  *special* (harbour, volcanic, plateau, snow, desert: Vermilion, Cinnabar, Indigo…). A recipe names its kind and
  overrides.
- **Route kit:** fence runs, jump ledges, signposts at junctions, a rest spot (bench + lamp) every ~250 m, one landmark
  per route (old tree, shrine stone, bridge, lookout), tall-grass belts kept clear of paths.
- **Order of work for the world:** Pallet (proof, Steps 0–7) → owner sign-off on the look → remaining Kanto towns
  (Step 8) → Kanto routes → interiors furnished from the same prop library → next region as it is built, dressed in
  the same pass as its towns are placed (never ship a new region undressed).
- **One checklist per place** (kept in `tools/town_recipes/STATUS.md`): recipe written, tool run clean, 8-camera sheet
  reviewed, phone fps checked, owner sign-off.
