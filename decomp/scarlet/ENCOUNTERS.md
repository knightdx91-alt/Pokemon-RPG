# Scarlet's wild encounters (1 Dec 2026)

Scarlet ships FlatBuffers schemas (.bfbs) next to many data tables (`<table>_array.bfbs` beside `<table>_array.bin`), so
these tables decode with the game's own field and enum names: `tools/sv_bfbs.py` (schema reader + generic decoder) and
`tools/sv_encounters.py <romfs> <out>` (all encounter data). Output (game data) in the private Pokemon-Game repo,
`data/pokemon/sv_encount_*.json`.

## The data
- **Spawn rules** (`EncountPokeData`, Paldea 449 / Kitakami 252 / Blueberry 254 rows): devid (internal species name,
  e.g. DEV_PIKATYUU), sex, formno, minlevel / maxlevel, lotvalue (weight), up to 4 x (biome, lotvalue), area (area numbers),
  locationName, minheight / maxheight, enabletable {land, up_water, underwater, air1, air2}, timetable {morning, noon,
  evening, night}, flagName (story flag needed), band* (spawns in a group with bandpoke at bandrate %), outbreakLotvalue,
  pokeVoiceClassification (ANIMAL, BIRD ...; my earlier "band type" label was this), versiontable {A = Scarlet, B = Violet},
  bringItem {itemID, bringRate} (held item, e.g. Pikachu: Light Ball 5 %).
- **Biomes** (enum `Biome` / `EncBiome`): 1 grass / prairie, 2 forest, 3 town, 4 desert, 5 mountain, 6 snow, 7 swamp, 8 lake,
  9 river, 10 ocean, 11 underground, 12 rocky, 13 cave, 14 beach, 15 flower, 16 bamboo, 17 wasteland, 18 volcano, 19 mine,
  20 olive, 21 ruins, 22 cave water, 23 electric stones. Ground types (`EncAttr`): kusamura (grass), umi (sea), sabaku, iwa,
  yuki, doro (mud), ... 28 values.
- **Spawn points** (`PointData`: position, level_range, biome, substance (ground type), area_no): Paldea 72,239, Area Zero
  36,276, Kitakami 8,653, Blueberry 13,732; outbreak points (`OutbreakPointData`, + area name, enable table) Paldea 72,410,
  Kitakami 8,662, Blueberry 13,732. Every point has its own level range (Cabo Poco's 1,208 points: mostly Lv 2-4 / 3-6 /
  4-7), so a wild Pokémon's level comes from where it spawns, within the species' min / max.
- **Settings**: SettingData.spawn_time = 1.0; OutbreakSetting: Paldea 23 areas, 4-8 outbreaks at once; Kitakami 11 areas,
  2-4; Blueberry 4 areas, 3-5. Raid gem / meteor settings and raid difficulty tables are in the same pack (not exported yet).
- In the program: `encounterCountMax`, `encounterCheckInterval` (used by 0x1513f24), `SpawnForbiddenAreaEnter`
  (0x109c08c), `minDistanceToSpawnPoints`.

## The logic (Lua, main.blua; names from decomp/scarlet/lua_names.tsv)
Spawner class with EnableSpawn / UpdateSpawn / SpawnMain / lotteryPokemon / SpawnFunc / CanSpawn / UpdatePokemonDespawn
(@fn 7615..7690); species picker LotteryMain / LotteryPokemon (@fn 7590-7591): for the chosen point's biome it walks the
candidate rows for that biome (a C++-side list), filters each with a condition check, special-cases devid 664-666
(Scatterbug line: Vivillon pattern), and handles a running outbreak first; outbreaks: LotteryArea / Lottery /
LotteryDelivery / CheckOutbreakPointNum / DispatchOutbreak (@fn 7750-7765). The row data is read through C++ accessors with
32-bit hashed names, so the filter details (time, version, height, flags, area) still need those accessors named.

## Next
Name the 32-bit accessor hashes the spawner calls (the C++ registers them; cracking that scheme opens most of the Lua), then
write the exact pick: point choice near the player, species weight (lotvalue x biome lotvalue?), level within point range
and species range, despawn rules.
