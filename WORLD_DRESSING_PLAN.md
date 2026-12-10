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

## 5. Decisions (owner, 10 Dec 2026: "do your best judgement")
1. **Pallet's fence:** white picket if one of the three source games has a matching model; otherwise Scarlet's wooden
   village fence. Other villages take the wooden fence; cities take walls and planters.
2. **Let's Go's own fence and ledge lines (Step 3): yes.** Use them wherever they can be detected, so yards and routes
   sit where the original has them; fall back to the rule-based lots where detection finds nothing.
3. **Evening lighting follows the phone's clock,** the same buckets people and wild Pokémon use (lamps and windows on
   from 18:00, people indoors from 20:00).
4. **The owner reviews the "after" screenshot sheet before any town is released** in an update. Pallet's sheet sets the
   look; later towns are released in batches after their sheets are reviewed.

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

## 9. People (NPCs) — the full plan

Step 5 only gave people walking routes. This section is the complete people plan; it runs alongside the dressing of
each town (a town is not "done" until both are).

### 9.1 Where we are (from `game/data/kanto/people.json`, v0.4.117)
- 442 people outdoors (231 of them trainers) and 263 in 58 rooms, 136 different looks. Towns have 15–29 people each.
- Every one of them stands at Let's Go's spot. Outdoors a non-trainer strolls within 2.5 m; nobody has a routine,
  a job to do, a place to sit, or a different place at night. Lines change with story progress (StoryState) but a
  person says the same pages every time within one story state.
- Looks repeat (one model is used 25 times), and nobody reacts to you, your Pokémon, the weather or the time.

### 9.2 What "alive" means here (acceptance, per town)
- At any moment at least a third of the town's people are doing something visible: walking somewhere with a purpose,
  sitting, tending a garden bed, sweeping, carrying, fishing off the jetty, chatting in pairs, watching a Pokémon.
- Day and night differ: shopkeepers behind counters by day, lamps and people at home by night, a few night walkers.
- Talking to the same person twice in a row gives a second line; coming back later in the story gives new ones.
- People notice you: turn their head within 4 m, step aside instead of blocking, greet a following Pokémon.
- No look appears more than twice in one town.

### 9.3 Work
1. **Anchors from the dressing** (needs Step 2): `town_dress.py` writes named anchors into the layout: `bench:<id>`,
   `bed:<id>` (garden bed), `gate:<id>`, `well`, `board`, `jetty_end`, `door:<house>`, `stall:<id>`, `lamp:<id>`.
   People routines refer to anchors, not coordinates, so re-dressing a town never breaks them.
2. **Routines** (`game/data/kanto/routines.json`, new; `tools/kanto_routines.py` generates defaults, hand-edits win):
   per person a day plan of blocks `{from, to, do, at}` with `do` ∈ stand, stroll, walk_to, sit, tend, sweep, carry,
   fish, chat(with), watch(pokemon), counter, home. Defaults by role (child: play near the commons, runs; elder:
   bench + garden; shopkeeper: counter by day; trainer: unchanged, keeps line of sight rules) and by the house they
   belong to (nearest door = home; at night `home` = inside, removed from the street).
   Clock = phone time, same buckets as wild Pokémon (morning 4–9, day 10–16, evening 17–19, night 20–3).
3. **Movement** (`sv_field.gd` people step): walk along the town's walk grid (A* on the 1 m grid the dressing
   validation already builds; cache paths), yield to the player (side-step, never push), stop for talk, resume.
   Speeds from the motion clips; no sliding (root-motion speed already stored per model).
4. **Motions:** list every motion each people model family has (Scarlet `motion_uq`, Z-A `motion_cc_base`, Shield
   field packs, Legends Arceus): sit, sit-talk, sweep, carry, wave, look-around, listen, laugh. `tools/` converters
   export the ones found; a `do` without a matching motion falls back to stand (never a broken pose). Record the table
   in `game/data/people_motions.json` so routines only assign what exists.
5. **Awareness:** head-turn toward the player within 4 m (bone look-at on the head/neck, clamped ±60°), a one-line
   bark near a notable following Pokémon or a new Badge (from `barks` in the Books repo text plan; short, never
   blocking), umbrellas / shelter-seeking only if weather is added later.
6. **Lines:** each person gets `again` (second talk in a row) and optional `night` lines; the private Books repo's
   `research/kanto/lines/*.json` gains those fields (REWRITE_BRIEF rules: ≤ 2 lines x 40 chars a page, tokens
   {P} {R} {S}), `check_lines.py` extended, `tools/kanto_story.py` carries them through. Owner approves the brief for
   the extra lines before they are written.
7. **Look variety:** `tools/kanto_story.py` picker gets a per-town "at most 2 of a look" rule and widens pools from the
   Z-A person presets already converted (64 outfits x up to 4 colour presets); report any town that still repeats.
8. **Population:** add ambient walkers with no dialogue tree (a greeting only) in the cities so streets aren't empty
   between Let's Go's fixed spots: target 1 person per ~120 m² of street in cities, 1 per ~200 m² in villages,
   capped by the budget below. They enter and leave through doors and route exits.
9. **Shops and services:** clerks behind counters use `counter`; the nurse idles between heals; Gym guides greet at
   the door.
10. **Trainers on routes:** keep fixed spots and sight rules, but give idle variety (look around, turn 90° on a timer
    as in the originals) and a defeated state (relaxed pose, different line; already keyed by `beaten`).

### 9.4 Budgets and loading
- At most 14 people animated at full rate within 40 m; others update at 5 Hz or freeze beyond 80 m (already how late
  models stream: `LATE_RANGE` 350 m; add an animation LOD).
- Ambient walkers share at most 8 looks per town so the download doesn't grow per walker.
- Phone check with the Step 0 / Step 7 comparison; if fps drops, cut ambient walkers first.

### 9.5 Order
Pallet (11 people: routines for all, 2 ambient walkers, evening at-home) with the Pallet dressing → owner review →
then per town with its dressing pass → routes' trainers → rooms (people sit at tables, cook, read: needs interior
anchors from the furniture pass).

### 9.6 Owner's decisions (10 Dec 2026)
1. **Night:** most people go indoors (`home` block from 20:00; a few night walkers stay out; lamps and windows lit).
2. **Ambient walkers:** yes. Cities should feel busy: aim for the top of the range in 9.3 item 8 (about 1 person per
   ~80–120 m² of street in cities), cut only if the phone check in 9.4 says so.
3. **Extra `again` / `night` lines:** towns first (outdoor town people + town rooms); route trainers and caves later.

## 10. Wild areas (owner, 10 Dec 2026): open zones modelled on how Legends Arceus and Sword / Shield build theirs

Not copies of their maps: the same *design rules*, applied to our own Kanto land. The routes stay Let's Go's roads
(owner's x3 decision, v0.4.104); wild areas are the open country BESIDE and BETWEEN them, where today the generator
fills seams with plain hills (`tools/lge_kanto.py` made-up land).

### 10.1 What makes those games' wild areas work (the rules we take)
1. **A bowl, not a corridor:** you enter on high ground and see the whole zone and its landmarks before walking in.
2. **Sub-biomes with clear edges** inside one zone (meadow, wood, wetland, rock field, shore, lake), each 80–200 m
   across, each with its own ground, plants, light and its own Pokémon.
3. **One landmark per sub-biome** visible from far (giant tree, waterfall, ruin, rock arch, island in a lake) that you
   navigate by; paths are faint trails between landmarks, not fenced roads.
4. **Pokémon are placed by habitat and behaviour:** herds grazing in meadows, fliers circling a cliff, swimmers in the
   lake, sleepers under trees, a few that only come out at night or in rain; some flee, some charge, some ignore you.
5. **A strong one** (far above the zone's level) roams or guards a spot, visible from a distance, avoidable.
6. **Verticality and shortcuts:** ledges to glide from, a cliff path, a cave through a ridge, water to surf across.
7. **Things to find:** item sparkles in corners, berry trees, ore / dig spots, a hidden grotto, a camp to rest at.
8. **Levels rise with distance from the entrance,** so the far side is a reason to come back later.
9. **Time and weather change who is out** (our spawners already take time of day; weather is new).

### 10.2 Where they go in Kanto (first list; each sits on land that is filler today, checked against kanto.npz first)
| Zone | Between / beside | Sub-biomes | Landmark idea |
|---|---|---|---|
| Pallet Coast | south and west of Pallet, Route 21 shore | shore, dunes, tide pools, sea meadow | old lighthouse rock |
| Viridian Lowlands | west of Route 1–2, toward Route 22 | meadow, river bend, copse | giant oak |
| Moon Foothills | around Route 3–4 below Mt. Moon | rock field, scree, alpine meadow, tarn | fallen meteor stones |
| Cerulean Cape Wilds | north of Cerulean, Routes 24–25 | river, cliffs, flower plain | sea arch |
| Eastern Marsh | Routes 12–15 inland | wetland, reed lake, boardwalk ruins | drowned tower |
| Cycling Plains | beside Routes 16–18 | open grassland, wind ridge | standing stones |
| Safari Zone | Fuchsia (already a zone in canon) | savanna, jungle, watering hole | the big tree |
| Seafoam Shores | Routes 19–20 coast | beach, sea caves, ice-cold inlet | twin islands view |

### 10.3 Build (reuses the pipeline; new tool `tools/wild_zone.py`, recipe per zone in `tools/wild_recipes/`)
1. **Land:** carve the bowl in `lge_kanto.py`'s made-up land from the recipe (rim height, floor shape, lake / river
   masks, ledges ≥ 4 m for gliding), keep 3 m-wide gaps where it meets a route; splat per sub-biome (existing 60
   Scarlet layers); never touch Let's Go's own ground.
2. **Plants and rocks** per sub-biome from the Scarlet / Legends Arceus sets already converted (tree mixes, grass
   density grids, reeds, boulders), landmark model from the prop library or built from rocks + trees.
3. **Spawns:** per sub-biome tables (species from the neighbouring routes' FireRed tables + habitat-fitting Kanto
   species the routes lack), level band by distance from the entrance, behaviours `graze / flock / swim / sleep /
   skittish / aggressive`, time-of-day (existing `la_time.json`), one roaming strong Pokémon. Uses the existing
   spawner system (`use_spawners`), with spawner positions written by the tool instead of the 22 m cell hash.
4. **Finds:** item balls, berry trees (new: pick once a day), a camp (heal + save + rest until morning / night).
5. **Readability:** entrance viewpoint, a zone name banner on entry, landmarks on the map screen.
6. **Checks:** walkable-reachability flood fill, glide test from each ledge, spawn counts ≤ the phone budget
   (same cap as today: 26 at once), before/after sheets (overlook, each sub-biome, night).

### 10.4 Order and review (owner, 10 Dec 2026: "do it now as you build Pallet", and Pallet itself built to the same rules)
- First zone = **Pallet Coast**, built together with Pallet's dressing, as the proof; sheet for the owner with Pallet's.
- **Pallet Town follows the same rules:** an approach viewpoint from Route 1 (the whole town, the lab and the sea in one
  view), one landmark visible from far, corners with their own character (garden corner, shore corner with the jetty,
  lab forecourt), small finds (an item or two, a berry tree), and no hard edge between the town and Pallet Coast.
  Every later town gets the same treatment in its recipe (viewpoint, landmark, distinct quarters, finds).
- Then each town in order with the wild zone beside it (Viridian + Viridian Lowlands next).
- A weather system is a separate decision (not required for the first zone).
