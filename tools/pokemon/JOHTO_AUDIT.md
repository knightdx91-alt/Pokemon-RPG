# Johto audit (Pokémon app) — HGSS against what is built

Story is left out (owner). Made by `tools/kit/johto_audit.py` from HGSS's own data; visual findings by hand.

## Totals

- Apricorn tree: 23
- Cut tree: 13
- Kanto Gym copy: 11
- NOT BUILT: 72
- Rock Smash rock: 33
- Strength boulder: 20
- built: 258
- headbutt trees: 490
- hidden items: 149
- item ball: 189
- maps: 341
- trainers: 228
- trainers placed: 182

## Gaps

1. **Trainers**: 182 of 228 HGSS trainers placed (missing ones are in Gyms, towers, caves and maps not built).
2. **Item balls**: 189 in HGSS, none placed (the Pokémon app has no item pick-up yet).
3. **Hidden items**: 149 HGSS hidden-item spots, none placed.
4. **Cut trees** 13, **Strength boulders** 20, **Rock Smash rocks** 33: none placed (paths open on foot).
5. **Apricorn trees**: 23, none placed. **Headbutt trees**: 490 (HGSS headbutt.json), none.
6. **Wild tables**: outdoors use HGSS land (day) + surf; morning / night land, fishing, rock smash and headbutt tables unused; caves have no surf tables.
7. **Gyms**: 11 use Kanto Gym copies.
8. **Maps not built**: 72 (list below).
9. **Music**: Let's Go songs by feel; 142 chunks / rooms on the default (lge_masara). Song use: lge_masara 142, lge_road4 54, lge_pokecen 36, lge_otsukimi 31, lge_shion 22, lge_road2 18, lge_gym 8, lge_nibi 8, lge_road1 8, lge_kuchiba 6, lge_tamamushi 6, lge_go_park 4, lge_tokiwa 3, lge_labo 2.
10. **Missing pieces** (HGSS models with no kit piece): antena_tree x1, ar_shrine1 x1, ar_shrine1_2 x1, ar_shrine1_3 x1, ar_shrine1_4 x1, ar_shrine1_5 x1, ar_shrine2 x2, ar_shrine3 x4, as_bench x3, as_hata x3, as_yacht x2, ch_mihari x2, en_light x14, en_sp1 x1, fu_mon x2, fu_rock x1, hw_ido x1, hw_kemuri x1, hw_maki x4, kk_bridge x2, kk_tourou x19, ko_flag x8, ko_flower x1, ko_funsui x2, ko_light x19, sg_door_op x1, snap_camera x1, tn_dried x4, yo_sp2 x3.
11. **Doors**: every door can be walked to from the spawn (113 of 145: johto/rooms/lake_of_rage_hidden_power_house, johto/rooms/dragons_den_entrance, johto/rooms/sprout_tower_1f, johto/rooms/ss_aqua_olivine_port_interior, johto/rooms/mount_silver_cave_1f, johto/rooms/mount_silver_pokecenter_1f, johto/rooms/safari_zone_entrance_interior, johto/rooms/safari_zone_gate_pokecenter_1f, johto/rooms/cliff_edge_gate, johto/rooms/cianwood_north_house, johto/rooms/whirl_islands_1f, johto/rooms/whirl_islands_1f, johto/rooms/cliff_cave, johto/rooms/cianwood_gym, johto/rooms/cianwood_pokecenter_1f, johto/rooms/cianwood_pharmacy, johto/rooms/cianwood_kirks_house, johto/rooms/cianwood_central_house, johto/rooms/cianwood_camerons_house, johto/rooms/whirl_islands_1f, johto/rooms/whirl_islands_1f, johto/rooms/cliff_edge_gate, johto/rooms/cliff_cave, johto/rooms/cliff_cave, johto/rooms/route_28_house, r022g01, r022g01, johto/rooms/route_26_north_house, johto/rooms/route_26_week_siblings_house, johto/rooms/tohjo_falls, johto/rooms/tohjo_falls, johto/rooms/route_27_house)
12. **look**: Cave walls are boxy, with black slivers at corners; cave floors are bare (one texture).
13. **look**: Mountain border cells (MAP_EVERYWHERE filler, incl. round Routes 26 / 28) are flat brown squares.
14. **look**: Sevii-style rocky plateaus / cliffs read as boxy terraces (the region kit's cliff columns).
15. **look**: Wind turbines are Scarlet's stand-ins; HGSS yard decorations (benches, flags, lamps, shrines...) are missing (report `missing`).
16. **look**: Towers (Sprout / Bell / Burned) are plank floors between cave-rock walls; HGSS's are wooden halls (walls, pillars, roofs). Ice Path looks like a brown cave (no ice / snow textures).
17. **gyms**: All eight Gyms are copies of Kanto Gym rooms in turn: no HGSS layout, puzzle, leader or Gym trainers.
18. **links**: Ilex Forest, Bell Tower and Dragon's Den shrine links that go through other rooms are not joined.
19. **floors**: Ice Path has no ice (slide) floors; the Ice Path / Ilex Forest are open on foot (no Strength / Cut).

## Places HGSS has that aren't built (from the "NOT BUILT" rows; unused / event-only maps left out)
- Goldenrod Radio Tower 2F-5F (1F is built; the upper floors hold its trainers).
- Johto Safari Zone: entrance (outside + inside) and its 14 areas (Route 48 side).
- Pokéathlon Dome and its rooms (Route 35 side).
- Battle Frontier, its facilities and the Route 40 Battle Frontier gatehouse.
- Left out on purpose: Sinjoh Ruins / Embedded Tower / Ruins of Alph Sinjoh event rooms (story events), Wi-Fi / Union / Battle
  Tower unused rooms, "UNUSED" maps, the Underground (DS Wireless).

## Checks run for this audit
- route_check (tools/kit/route_check.py): 30 / 30 HGSS town-to-town walks and gated links pass.
- Play test from step 187 (Johto, Magnet Train, land link, sea voyage): every Johto step passes.
- Region report: every door leads into a room with a way back out; doors not reachable on foot from the spawn are the ones
  HGSS gates behind Surf / Whirlpool / Waterfall (Sea Skim reaches them).

## Plan (parts, each staged on its own)
1. Looks: cave walls rounded like the overworld (no black corner slivers, floor variety), mountain border cells as real
   rounded mountains, plateau cliffs.
2. Field objects: Cut trees, Strength boulders, Rock Smash rocks at HGSS's spots (our type + size rule); item balls +
   hidden items with pick-up; Apricorn trees; headbutt trees (headbutt wild tables).
3. Wild tables: land by time of day, fishing, rock smash, headbutt; cave surf tables.
4. Ice Path ice floors; Ilex Forest / Bell Tower / Dragon's Den shrine links.
5. Gyms: each Gym from HGSS's own layout and puzzle, its own leader and trainers.
6. Places not built: Radio Tower 2F-5F, Safari Zone, Pokéathlon Dome, Battle Frontier (buildings + trainers; facilities'
   minigames are out of scope unless the owner says otherwise).
7. Wind turbines and yard decorations; music per place from HGSS's own songs where Let's Go lacks one.

## Per map

| Map | Kind | Status | Trainers (HGSS / placed) | Items | Cut | Boulders | Rock Smash | Apricorn | Hidden | Headbutt | Wild |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AZALEA | outdoor | built (outdoor) | 0 / 0 | 0 | 0 | 0 | 0 | 1 | 1 | 15 |  |
| AZALEA_GYM | gym | Kanto Gym copy | 5 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| AZALEA_GYM_ENTRANCE | gym | Kanto Gym copy | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| BATTLE_FRONTIER | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| BATTLE_FRONTIER_BATTLE_ARCADE | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| BATTLE_FRONTIER_BATTLE_CASTLE | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| BATTLE_FRONTIER_BATTLE_FACTORY | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| BATTLE_FRONTIER_BATTLE_HALL | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| BATTLE_FRONTIER_BATTLE_TOWER_UNUSED | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| BATTLE_FRONTIER_FRONTIER_ACCESS | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 |  |
| BATTLE_FRONTIER_FRONTIER_ACCESS_GATEHOUSE | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| BATTLE_PARK_UNUSED_1 | outdoor (not in layout) | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| BATTLE_PARK_UNUSED_2 | outdoor (not in layout) | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| BATTLE_TOWER | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| BATTLE_TOWER_ELEVATOR | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| BATTLE_TOWER_PARTNER_ROOM | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| BATTLE_TOWER_UNUSED_1 | outdoor (not in layout) | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| BATTLE_TOWER_UNUSED_2 | outdoor (not in layout) | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| BATTLE_TOWER_UNUSED_3 | outdoor (not in layout) | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| BATTLE_TOWER_UNUSED_4 | outdoor (not in layout) | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| BELLCHIME_TOWER | interior | built (shell room) | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 5 | 0 |  |
| BELL_TOWER_10F | dungeon | built (dungeon) | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | land, surf, rock_smash, fishing |
| BELL_TOWER_2F | dungeon | built (dungeon) | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | land, surf, rock_smash, fishing |
| BELL_TOWER_3F | dungeon | built (dungeon) | 0 / 0 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | land, surf, rock_smash, fishing |
| BELL_TOWER_4F | dungeon | built (dungeon) | 0 / 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | land, surf, rock_smash, fishing |
| BELL_TOWER_5F | dungeon | built (dungeon) | 0 / 0 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | land, surf, rock_smash, fishing |
| BELL_TOWER_6F | dungeon | built (dungeon) | 0 / 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | land, surf, rock_smash, fishing |
| BELL_TOWER_7F | dungeon | built (dungeon) | 0 / 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | land, surf, rock_smash, fishing |
| BELL_TOWER_8F | dungeon | built (dungeon) | 0 / 0 | 3 | 0 | 0 | 0 | 0 | 1 | 0 | land, surf, rock_smash, fishing |
| BELL_TOWER_9F | dungeon | built (dungeon) | 0 / 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | land, surf, rock_smash, fishing |
| BLACKTHORN | outdoor | built (outdoor) | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | land, surf, rock_smash, fishing |
| BLACKTHORN_GYM | gym | Kanto Gym copy | 5 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| BURNED_TOWER_1F | dungeon | built (dungeon) | 2 / 2 | 2 | 0 | 0 | 3 | 0 | 2 | 0 | land, surf, rock_smash, fishing |
| BURNED_TOWER_B1F | dungeon | built (dungeon) | 0 / 0 | 1 | 0 | 5 | 2 | 0 | 2 | 0 | land, surf, rock_smash, fishing |
| CHERRYGROVE | outdoor | built (outdoor) | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 2 | 11 | land, surf, rock_smash, fishing |
| CIANWOOD | outdoor | built (outdoor) | 0 / 0 | 0 | 0 | 0 | 5 | 0 | 2 | 0 | land, surf, rock_smash, fishing |
| CIANWOOD_GYM | gym | Kanto Gym copy | 4 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| CLIFF_CAVE | interior | built (shell room) | 0 / 0 | 0 | 0 | 0 | 6 | 0 | 1 | 0 | land, surf, rock_smash, fishing |
| CLIFF_EDGE_GATE | interior | built (shell room) | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | land, surf, rock_smash, fishing |
| DARK_CAVE_ROUTE_31_SIDE | dungeon | built (dungeon) | 0 / 0 | 5 | 0 | 1 | 4 | 0 | 2 | 0 | land, surf, rock_smash, fishing |
| DARK_CAVE_ROUTE_45_SIDE | dungeon | built (dungeon) | 0 / 0 | 2 | 0 | 0 | 0 | 0 | 3 | 0 | land, surf, rock_smash, fishing |
| DRAGONS_DEN | dungeon | built (dungeon) | 4 / 3 | 3 | 0 | 0 | 0 | 0 | 3 | 0 | land, surf, rock_smash, fishing |
| ECRUTEAK | outdoor | built (outdoor) | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 4 | 18 | land, surf, rock_smash, fishing |
| ECRUTEAK_GYM | gym | Kanto Gym copy | 4 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| EMBEDDED_TOWER_GROUDON_ROOM | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| EMBEDDED_TOWER_KYOGRE_ROOM | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| EMBEDDED_TOWER_RAYQUAZA_ROOM | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| FIGHT_AREA_UNUSED_1 | outdoor (not in layout) | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| FIGHT_AREA_UNUSED_2 | outdoor (not in layout) | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| FIGHT_AREA_UNUSED_3 | outdoor (not in layout) | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| FIGHT_AREA_UNUSED_4 | outdoor (not in layout) | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| FIGHT_AREA_UNUSED_5 | outdoor (not in layout) | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| FIGHT_AREA_UNUSED_6 | outdoor (not in layout) | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| FIGHT_AREA_UNUSED_7 | outdoor (not in layout) | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| FIGHT_AREA_UNUSED_8 | outdoor (not in layout) | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| FIGHT_AREA_UNUSED_9 | outdoor (not in layout) | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| GOLDENROD | outdoor | built (outdoor) | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 |  |
| GOLDENROD_DEPARTMENT_STORE_BASEMENT | interior | built (shell room) | 0 / 0 | 4 | 0 | 0 | 0 | 0 | 3 | 0 |  |
| GOLDENROD_GAME_CORNER_JP | interior | built (shell room) | 0 / 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| GOLDENROD_GYM | gym | Kanto Gym copy | 4 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| GOLDENROD_RADIO_TOWER_2F | interior | NOT BUILT | 4 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| GOLDENROD_RADIO_TOWER_3F | interior | NOT BUILT | 4 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| GOLDENROD_RADIO_TOWER_4F | interior | NOT BUILT | 3 / 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| GOLDENROD_RADIO_TOWER_5F | interior | NOT BUILT | 1 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| GOLDENROD_TUNNEL_B1F | interior | built (shell room) | 4 / 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| GOLDENROD_TUNNEL_B2F | interior | built (shell room) | 6 / 6 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| GOLDENROD_TUNNEL_WAREHOUSE | interior | built (shell room) | 3 / 3 | 3 | 0 | 0 | 0 | 0 | 2 | 0 |  |
| ICE_PATH_1F | dungeon | built (dungeon) | 0 / 0 | 3 | 0 | 0 | 0 | 0 | 2 | 0 | land, surf, rock_smash, fishing |
| ICE_PATH_B1F | dungeon | built (dungeon) | 0 / 0 | 1 | 0 | 5 | 0 | 0 | 1 | 0 | land, surf, rock_smash, fishing |
| ICE_PATH_B2F | dungeon | built (dungeon) | 0 / 0 | 3 | 0 | 4 | 0 | 0 | 1 | 0 | land, surf, rock_smash, fishing |
| ICE_PATH_B3F | dungeon | built (dungeon) | 0 / 0 | 1 | 0 | 0 | 1 | 0 | 0 | 0 | land, surf, rock_smash, fishing |
| ILEX_FOREST | dungeon | built (dungeon) | 0 / 0 | 4 | 1 | 0 | 0 | 0 | 9 | 56 | land, surf, rock_smash, fishing |
| LAKE_OF_RAGE | outdoor | built (outdoor) | 4 / 4 | 6 | 3 | 0 | 0 | 0 | 3 | 22 | land, surf, rock_smash, fishing |
| MAHOGANY_GYM_LEADER_ROOM | gym | Kanto Gym copy | 3 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| MAHOGANY_GYM_ROOM_1 | gym | Kanto Gym copy | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| MAHOGANY_GYM_ROOM_2 | gym | Kanto Gym copy | 2 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| MOUNT_MORTAR_1F_BACK | dungeon | built (dungeon) | 2 / 2 | 9 | 0 | 1 | 0 | 0 | 5 | 0 | land, surf, rock_smash, fishing |
| MOUNT_MORTAR_1F_ENTRANCE | dungeon | built (dungeon) | 0 / 0 | 2 | 0 | 0 | 0 | 0 | 2 | 0 | land, surf, rock_smash, fishing |
| MOUNT_MORTAR_2F | dungeon | built (dungeon) | 1 / 1 | 6 | 0 | 0 | 0 | 0 | 4 | 0 | land, surf, rock_smash, fishing |
| MOUNT_MORTAR_B1F | dungeon | built (dungeon) | 0 / 0 | 5 | 0 | 1 | 0 | 0 | 2 | 0 | land, surf, rock_smash, fishing |
| MOUNT_SILVER | outdoor | built (outdoor) | 0 / 0 | 1 | 0 | 0 | 0 | 0 | 1 | 5 | land, surf, rock_smash, fishing |
| MOUNT_SILVER_CAVE_1F | dungeon | built (dungeon) | 0 / 0 | 1 | 0 | 0 | 0 | 0 | 3 | 0 | land, surf, rock_smash, fishing |
| MOUNT_SILVER_CAVE_2F | dungeon | built (dungeon) | 0 / 0 | 4 | 0 | 0 | 5 | 0 | 2 | 0 | land, surf, rock_smash, fishing |
| MOUNT_SILVER_CAVE_3F | dungeon | built (dungeon) | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | land, surf, rock_smash, fishing |
| MOUNT_SILVER_CAVE_EXPERT_BELT_CHAMBER | dungeon | built (dungeon) | 0 / 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | land, surf, rock_smash, fishing |
| MOUNT_SILVER_CAVE_LOWER_MOUNTAINSIDE | dungeon | built (dungeon) | 0 / 0 | 2 | 0 | 0 | 0 | 0 | 0 | 3 | land, surf, rock_smash, fishing |
| MOUNT_SILVER_CAVE_MOLTRES_CHAMBER | dungeon | built (dungeon) | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | land, surf, rock_smash, fishing |
| MOUNT_SILVER_CAVE_UPPER_MOUNTAINSIDE | dungeon | built (dungeon) | 0 / 0 | 2 | 0 | 0 | 0 | 0 | 3 | 0 | land, surf, rock_smash, fishing |
| NATIONAL_PARK | interior | built (shell room) | 4 / 4 | 3 | 0 | 0 | 0 | 0 | 2 | 27 | land, surf, rock_smash, fishing |
| NATIONAL_PARK_BUG_CATCHING_CONTEST | interior | built (shell room) | 0 / 0 | 3 | 0 | 0 | 0 | 0 | 2 | 0 | land, surf, rock_smash, fishing |
| NEW_BARK | outdoor | built (outdoor) | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 1 | 11 | land, surf, rock_smash, fishing |
| NOTHING | outdoor (not in layout) | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| OLIVINE | outdoor | built (outdoor) | 0 / 0 | 1 | 0 | 0 | 0 | 0 | 2 | 0 | land, surf, rock_smash, fishing |
| OLIVINE_GYM | gym | Kanto Gym copy | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| OLIVINE_LIGHTHOUSE_2F | interior | built (shell room) | 2 / 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| OLIVINE_LIGHTHOUSE_3F | interior | built (shell room) | 3 / 3 | 1 | 0 | 0 | 0 | 0 | 1 | 0 |  |
| OLIVINE_LIGHTHOUSE_4F | interior | built (shell room) | 2 / 2 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| OLIVINE_LIGHTHOUSE_5F | interior | built (shell room) | 2 / 2 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| OLIVINE_LIGHTHOUSE_EXTERIOR | interior | built (shell room) | 0 / 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| OLIVINE_LIGHTHOUSE_LIGHT_ROOM | interior | built (shell room) | 0 / 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| POKEATHLON_DOME | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 |  |
| POKEATHLON_DOME_INTERIOR_1F | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| POKEATHLON_DOME_INTERIOR_2F | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| POKEATHLON_DOME_INTERIOR_2F_ENTRANCE | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| POKEATHLON_DOME_INTERIOR_B1F_FRIENDSHIP_ROOM | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| POKEATHLON_DOME_INTERIOR_B1F_POTENTIAL_ROOM | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| POKEATHLON_DOME_INTERIOR_B1F_SOLIDARITY_ROOM | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| POKEATHLON_DOME_INTERIOR_B1F_TRUST_ROOM | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| ROUTE_29 | outdoor | built (outdoor) | 0 / 0 | 1 | 2 | 0 | 0 | 1 | 1 | 35 | land, surf, rock_smash, fishing |
| ROUTE_30 | outdoor | built (outdoor) | 3 / 3 | 2 | 1 | 0 | 0 | 2 | 2 | 30 | land, surf, rock_smash, fishing |
| ROUTE_31 | outdoor | built (outdoor) | 1 / 1 | 2 | 2 | 0 | 0 | 1 | 0 | 15 | land, surf, rock_smash, fishing |
| ROUTE_32 | outdoor | built (outdoor) | 8 / 8 | 4 | 1 | 0 | 1 | 0 | 3 | 35 | land, surf, rock_smash, fishing |
| ROUTE_33 | outdoor | built (outdoor) | 1 / 1 | 0 | 0 | 0 | 0 | 2 | 0 | 4 | land, surf, rock_smash, fishing |
| ROUTE_34 | outdoor | built (outdoor) | 6 / 6 | 2 | 0 | 0 | 0 | 0 | 3 | 15 | land, surf, rock_smash, fishing |
| ROUTE_35 | outdoor | built (outdoor) | 9 / 9 | 2 | 1 | 0 | 0 | 1 | 1 | 14 | land, surf, rock_smash, fishing |
| ROUTE_36 | outdoor | built (outdoor) | 2 / 2 | 1 | 0 | 0 | 0 | 1 | 1 | 26 | land, surf, rock_smash, fishing |
| ROUTE_37 | outdoor | built (outdoor) | 5 / 4 | 0 | 0 | 0 | 0 | 3 | 0 | 13 | land, surf, rock_smash, fishing |
| ROUTE_38 | outdoor | built (outdoor) | 5 / 5 | 2 | 0 | 0 | 0 | 1 | 1 | 14 | land, surf, rock_smash, fishing |
| ROUTE_39 | outdoor | built (outdoor) | 4 / 4 | 1 | 0 | 0 | 0 | 1 | 4 | 3 | land, surf, rock_smash, fishing |
| ROUTE_40 | outdoor | built (outdoor) | 4 / 4 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | land, surf, rock_smash, fishing |
| ROUTE_40_BATTLE_FRONTIER_GATEHOUSE | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| ROUTE_41 | outdoor | built (outdoor) | 10 / 10 | 0 | 0 | 0 | 0 | 0 | 5 | 0 | land, surf, rock_smash, fishing |
| ROUTE_42 | outdoor | built (outdoor) | 3 / 3 | 3 | 1 | 0 | 0 | 3 | 1 | 10 | land, surf, rock_smash, fishing |
| ROUTE_43 | outdoor | built (outdoor) | 6 / 6 | 1 | 1 | 0 | 0 | 1 | 0 | 17 | land, surf, rock_smash, fishing |
| ROUTE_44 | outdoor | built (outdoor) | 7 / 7 | 3 | 0 | 0 | 0 | 1 | 1 | 14 | land, surf, rock_smash, fishing |
| ROUTE_45 | outdoor | built (outdoor) | 7 / 7 | 5 | 0 | 0 | 0 | 1 | 2 | 3 | land, surf, rock_smash, fishing |
| ROUTE_46 | outdoor | built (outdoor) | 3 / 3 | 1 | 0 | 0 | 0 | 2 | 1 | 10 | land, surf, rock_smash, fishing |
| ROUTE_47 | outdoor | built (outdoor) | 6 / 4 | 4 | 0 | 0 | 0 | 0 | 2 | 14 | land, surf, rock_smash, fishing |
| ROUTE_48 | outdoor | built (outdoor) | 0 / 0 | 1 | 0 | 0 | 0 | 0 | 0 | 6 | land, surf, rock_smash, fishing |
| RUINS_OF_ALPH | outdoor | built (outdoor) | 1 / 1 | 2 | 0 | 0 | 5 | 0 | 5 | 0 | land, surf, rock_smash, fishing |
| RUINS_OF_ALPH_HALL_ENTRANCE_SINJOH_EVENT | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | land, surf, rock_smash, fishing |
| RUINS_OF_ALPH_NORTHEAST_ENTRANCE_SECOND_ROOM | interior | built (shell room) | 0 / 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| RUINS_OF_ALPH_NORTHWEST_ENTRANCE_SECOND_ROOM | interior | built (shell room) | 0 / 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| RUINS_OF_ALPH_SOUTHEAST_ENTRANCE_SECOND_ROOM | interior | built (shell room) | 0 / 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| RUINS_OF_ALPH_SOUTHWEST_ENTRANCE_SECOND_ROOM | interior | built (shell room) | 0 / 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| RUINS_OF_ALPH_UNDERGROUND_HALL | interior | built (shell room) | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | land, surf, rock_smash, fishing |
| RUINS_OF_ALPH_UNDERGROUND_HALL_SINJOH_EVENT | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | land, surf, rock_smash, fishing |
| RUINS_OF_ALPH_UNDERGROUND_HALL_SINJOH_EVENT_2 | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | land, surf, rock_smash, fishing |
| RUINS_OF_ALPH_UNUSED | outdoor (not in layout) | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| RUINS_OF_ALPH_UNUSED_2 | outdoor (not in layout) | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SAFARI_ZONE_01 | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SAFARI_ZONE_02 | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SAFARI_ZONE_03 | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SAFARI_ZONE_04 | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SAFARI_ZONE_05 | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SAFARI_ZONE_06 | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SAFARI_ZONE_07 | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SAFARI_ZONE_08 | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SAFARI_ZONE_09 | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SAFARI_ZONE_10 | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SAFARI_ZONE_11 | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SAFARI_ZONE_12 | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SAFARI_ZONE_13 | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SAFARI_ZONE_14 | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SAFARI_ZONE_ENTRANCE_EXTERIOR | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | land, surf, rock_smash, fishing |
| SAFARI_ZONE_ENTRANCE_INTERIOR | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SAFARI_ZONE_GATE | outdoor | built (outdoor) | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 3 | 17 |  |
| SINJOH_RUINS_CABIN | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SINJOH_RUINS_EXTERIOR | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SINJOH_RUINS_MYSTRI_STAGE | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SLOWPOKE_WELL_B1F | dungeon | built (dungeon) | 3 / 3 | 1 | 0 | 1 | 0 | 0 | 2 | 0 | land, surf, rock_smash, fishing |
| SLOWPOKE_WELL_B2F | dungeon | built (dungeon) | 0 / 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | land, surf, rock_smash, fishing |
| SLOWPOKE_WELL_ENTRANCE | dungeon | built (dungeon) | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 |  |
| SPROUT_TOWER_1F | dungeon | built (dungeon) | 1 / 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SPROUT_TOWER_2F | dungeon | built (dungeon) | 2 / 2 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | land, surf, rock_smash, fishing |
| SPROUT_TOWER_3F | dungeon | built (dungeon) | 3 / 3 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | land, surf, rock_smash, fishing |
| SS_AQUA_1F_NORTHEAST_ROOMS | interior | built (shell room) | 4 / 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SS_AQUA_1F_NORTHWEST_ROOMS | interior | built (shell room) | 7 / 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SS_AQUA_1F_SOUTHEAST_ROOMS | interior | built (shell room) | 2 / 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SS_AQUA_1F_SOUTHWEST_ROOMS | interior | built (shell room) | 4 / 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SS_AQUA_B1F | interior | built (shell room) | 10 / 10 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| SS_AQUA_OLIVINE_PORT_EXTERIOR | interior | built (shell room) | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 |  |
| TEAM_ROCKET_HEADQUARTERS_B1F | interior | built (shell room) | 2 / 2 | 3 | 0 | 0 | 0 | 0 | 1 | 0 |  |
| TEAM_ROCKET_HEADQUARTERS_B2F | interior | built (shell room) | 3 / 3 | 1 | 0 | 0 | 0 | 0 | 2 | 0 |  |
| TEAM_ROCKET_HEADQUARTERS_B3F | interior | built (shell room) | 4 / 4 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| UNDERGROUND | outdoor (not in layout) | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| UNION | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| UNION_CAVE_1F | dungeon | built (dungeon) | 5 / 5 | 4 | 0 | 0 | 0 | 0 | 3 | 0 | land, surf, rock_smash, fishing |
| UNION_CAVE_B1F | dungeon | built (dungeon) | 4 / 4 | 2 | 0 | 1 | 0 | 0 | 2 | 0 | land, surf, rock_smash, fishing |
| UNION_CAVE_B2F | dungeon | built (dungeon) | 3 / 3 | 2 | 0 | 0 | 0 | 0 | 2 | 0 | land, surf, rock_smash, fishing |
| UNUSED | outdoor (not in layout) | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| VIOLET | outdoor | built (outdoor) | 0 / 0 | 2 | 0 | 0 | 1 | 1 | 2 | 27 | land, surf, rock_smash, fishing |
| VIOLET_GYM | gym | Kanto Gym copy | 2 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| WHIRL_ISLANDS_1F | dungeon | built (dungeon) | 0 / 0 | 2 | 0 | 0 | 0 | 0 | 1 | 0 | land, surf, rock_smash, fishing |
| WHIRL_ISLANDS_B1F | dungeon | built (dungeon) | 0 / 0 | 5 | 0 | 1 | 0 | 0 | 4 | 0 | land, surf, rock_smash, fishing |
| WHIRL_ISLANDS_B2F | dungeon | built (dungeon) | 0 / 0 | 3 | 0 | 0 | 0 | 0 | 1 | 0 | land, surf, rock_smash, fishing |
| WHIRL_ISLANDS_B3F | dungeon | built (dungeon) | 0 / 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | land, surf, rock_smash, fishing |
| WIFI_MULTI_BATTLE_AREA | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| WIFI_SINGLE_BATTLE_AREA | interior | NOT BUILT | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
