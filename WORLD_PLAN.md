# The world: one planet, every region on it, all connected

Owner's rules (2 Dec 2026): every region is open world like Paldea / Hisui; all regions sit on one planet, connected; regions
are scaled to Scarlet's size; each region sits where its real-world inspiration is, with the oceans shrunk so a flight is
minutes, and the map wraps east-west like a globe. Flying mixes Let's Go (ride your own large flying Pokémon, fly freely,
land anywhere) and Scarlet (glide, climb, dash; fly to a visited place from the map with a take-off and landing instead of a
loading screen).

## 1. Coordinates

- One world, metres. x east, z south, y up, sea level y = 0. Flat ground plane, not a sphere: a sphere breaks walking,
  physics and Scarlet's terrain shaders, and the "planet" is felt through the wrap and the horizon instead.
- **x wraps** at `world.width` (sail or fly far enough east and you come back from the west). z does not wrap: the far
  north and south are ice and open sea.
- The player never sees big numbers: a **floating origin** re-centres the scene whenever the player is more than 1 km from
  it (and folds x back into [0, width)). float32 then stays at millimetre precision everywhere.

## 2. Where the regions are (`game/data/world.json`, adjustable)

Real geography, oceans shrunk. Centres in km (x east, z south); sizes are after scaling to Scarlet's feel.

| Region | Source of layout | Inspiration | Centre (km) | Notes |
|---|---|---|---|---|
| Kanto | Let's Go (x3), FRLG/HGSS for gaps | Kantō, Japan | 0, 0 | one island with Johto |
| Johto | HGSS (scaled), maybe Let's Go style rebuild | Kansai, Japan | -2.6, 0.3 | joined to Kanto by Route 22/26/27, Mt Silver, Tohjo Falls |
| Hoenn | Omega Ruby | Kyūshū | -6, 4 | sea routes to Johto |
| Sinnoh | Platinum / BDSP; Hisui is its past | Hokkaidō | 1.5, -6 | Hisui (Legends Arceus) = the same land in another era (decide later: a time layer, not a second place) |
| Alola | Ultra Moon | Hawaii | 12, 3 | islands mid-ocean |
| Unova | Black / Black 2 | New York | 22, -2 | east across the ocean |
| Kalos | X | France | -22, -4 | reached west (or east past Unova via the wrap) |
| Galar | Shield | Britain | -22.5, -9 | north of Kalos across a strait |
| Paldea | Scarlet (its real terrain, 1:1) | Iberia | -26, 0.5 | beside Kalos, land border |

World width (wrap) 64 km, height 40 km. Ocean crossings: Kanto -> Alola ~12 km, Alola -> Unova ~10 km, Unova -> Kalos
~20 km (Atlantic, via the wrap), Kanto -> Kalos westward ~22 km over open sea and wild land. At a flying speed of 30 m/s that
is 6-12 minutes; map flying makes any trip short.

Between regions: open ocean (generated: depth from distance to land), small uninhabited islands for rest stops, and
wilderness strips where two regions share a landmass (Kanto-Johto, Kalos-Paldea). Nothing between regions is a wall.

## 3. Scale

Each region's source layout is stretched so a route feels like a Scarlet route: **Kanto x3 across** (Let's Go Kanto is
~545 m, becomes ~1.6 km), heights x2 (cliffs stay climbable slopes, not walls). Each region's factor goes in world.json.
Towns are rebuilt at Scarlet building size on their scaled spots; source art is never shown, only the layout is used.

## 4. Tiles (the data)

- The world is cut into **512 m tiles** `(tx, tz)`, tx wrapping. A tile that has no file is open ocean.
- Per tile, in R2 `wayfarers-road/world/v<N>/<tx>_<tz>/`:
  `h.bin` heights 513 x 513 float16 (1 m), `splat.png` 512 x 512 (two of Scarlet's 60 ground layers + weights, as now),
  `water.bin` 256 x 256 float16 (2 m, NaN = none), `obj.bin` placed models (name table + 4x4 matrices), `plants.bin`
  (density grids at 0.5 m, zlib), `lod1.bin` 129 x 129 and `lod2.bin` 33 x 33 heights (for distance / flying).
- `world.json`: width, tile size, regions (id, name, centre, scale, source), the tile index (which tiles exist + version
  hash, so phones re-download only changed tiles), fly points (every town / landmark: name, position, region, unlock flag),
  connections (land routes, sea routes).
- `world_map.png` + `world_lod3.bin`: the whole world at 64 m a pixel, for the horizon, the map screen and flying.
- Built by **`tools/world_tiles.py`**: each region exporter (`tools/lge_kanto.py`, later Johto / Hoenn / ...) produces a
  region grid in its own metres; world_tiles stamps it into the tiles at the region's centre and scale, blends its edges into
  the ocean (or into the neighbouring region's land along shared borders), and fills empty tiles' neighbours with seabed.
  Regions are written one at a time, so adding a region never touches the others' tiles.

## 5. Runtime (the game)

- **WorldStreamer** (replaces sv_land's single grid): keeps the tiles around the player loaded. Walking: the 3 x 3 tiles
  around you at full detail, the next ring at lod1. Flying high: 5 x 5 at lod1, 9 x 9 at lod2, beyond that world_lod3.
  Trees / props per tile as MultiMeshes (as now), plants grown near the player (as now).
- Tiles download in the background, nearest first, into `user://world/v<N>/` (like models). Moving faster than tiles
  arrive is impossible on foot; when flying the streamer looks ahead along the flight path.
- Floating origin + x wrap as in §1. Collision = heights + water + per-tile blockers (as now, per tile).
- Wild Pokémon, people, signs, music areas and towns come from per-tile data, so every region works the same way.

## 6. Flying

**Who can carry you:** your own party Pokémon that are Flying type and at least 1.5 m tall, plus a list of large Dragons
(Charizard, Pidgeot, Aerodactyl, Dragonite, Salamence, Altaria, Flygon, Staraptor, Togekiss, Noivern, Corviknight,
Flygon...). A "Fly" chip shows when one is in the party (or it's your partner).

**Moves:**
- Take off: tap Fly anywhere outdoors. The rider appears, you climb onto it, it lifts off (about 2 s).
- Free flight (Let's Go): the joystick steers, Up / Down chips climb and dive, speed by species (about 20-35 m/s). Height
  limit 400 m over the ground below, minimum 2 m.
- Dash (Scarlet): a Dash chip boosts speed x1.8 while a stamina ring lasts (recharges while gliding or on the ground).
- Glide (Scarlet): jump off any height while on foot with a flyer in the party: a slow, steerable descent; also what flying
  becomes when stamina is out.
- Climb (Scarlet): on foot, push into a slope too steep to walk; with a flyer in the party you climb it (slower), and from
  the top you can glide.
- Land anywhere: Down near the ground, or the Land chip: on flat dry ground you step off; over water you hover (later:
  surf with a Water rider).
- **Map fly (no loading screen):** pick a visited fly point on the map -> take-off: the rider climbs fast into the cloud
  layer; while you're above the clouds the target's tiles stream in (looking ahead), then you dive through the clouds and
  land at the fly point. It's one continuous flight, compressed: the clouds hide the jump, not a black screen.
- Camera: third-person behind the rider, pulling back and widening with speed; cloud layer at ~350 m.

**Motions:** Shield / Let's Go packs carry field walk / run; flying motions come from the battle set (Let's Go's ba01_jump /
landing and Ultra Moon's fly motions where Shield has none). Checked per species when riders are converted.

## 7. Order of work

1. world.json + tools/world_tiles.py + Kanto (x3) as world tiles, uploaded to R2. (Kanto's towns as Scarlet buildings next.)
2. WorldStreamer in the game: Kanto walkable from Pallet, tiles streaming, floating origin, ocean tiles beyond.
3. Flying: riders, free flight, dash, glide, climb, land anywhere, map fly through the clouds.
4. Kanto's towns, people, wild Pokémon, signs, music; then Johto beside it; then the other regions one by one, each placed
   by world.json.
