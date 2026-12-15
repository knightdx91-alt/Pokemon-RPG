# Borrowed pieces (the "Pokémon" app)

Owner's rule (11 Dec 2026): Let's Go Eevee is the base look. Where Let's Go has no piece, take one from another Switch game
in the private bucket (Sword / Shield first, then Legends Arceus, Scarlet, Legends Z-A, Mystery Dungeon DX), shaded with
Let's Go's toon look (shaders/lge_field.gdshader). Every borrowed piece is listed here.

| Game | File path in that game | Stands in for | Where used |
|------|------------------------|---------------|------------|
| (maps, buildings, people, Pokémon models, partner, music and field sounds are all Let's Go's own) | | | |
| Legends Z-A | ui pack field_action_help, msg/msg_00, main_menu, bag, box, status, pokedex ... (Wayfarer's assets/ui2d) | Let's Go's menus, talk window and talk prompt | the menu (Menu button), the talk window, the "Talk" prompt, the battle HUD: the owner's pick (Wayfarer's Z-A menus) |
| Pokémon Platinum (DS) | SDAT SEQ_SE_DP_* (game/assets/sound/se) | Let's Go's battle sounds (Battle_System_Common.bnk, not converted yet) | ball throw, hits, faint, EXP in Wayfarer's real-time battle |
| Legends Z-A / Scarlet / Ultra Moon | Wayfarer's models/v3 (ModelCache) | Let's Go Pokémon models not converted yet | only species outside game/data/lge_models.json (none in Pallet / Route 1) |
| Dodge roll (the trainer's roll in battles) | Legends Z-A | ik_chara/motion_pc/base/p0_00_00190_rolling01_000.tranm, frames 0-60 (name found by hashing guesses), moved onto Let's Go's hero / heroine skeleton by world rotation (tools/lge_ride.retarget_to_lge, tools/lge_chara.py) | Let's Go's hero has no roll or dodge motion |

## Region kit: what Let's Go lacks for Johto (tools/kit/compose_region.py report.json "missing")

New Bark / Route 29 / Cherrygrove (first proof, 13 Dec 2026). Left out for now, nothing borrowed yet:

| HGSS piece | What it is | Plan |
|------------|-----------|------|
| `wk_sp1` (New Bark) | the four wind turbines | BORROWED: Scarlet `field_graphic/terrain_model/objects_un_a_w09_windmill04/objects_un_a_w09_windmill04.trmdl` (Paldea's modern turbine, 51 m) scaled 0.13, blades spinning about the hub (tools/kit/kit_borrow.py); Let's Go and Shield's loose models have none (Galar's are baked into its area meshes) |
| `wind` (New Bark) | HGSS's spinning-blade overlay for those turbines | not needed (the borrowed turbine spins) |
| `yo_sp2` (Cherrygrove) | small yard flower boxes | left out (Let's Go's flower beds are whole-street pieces) |
| house doors | HGSS draws door models apart | DONE with Let's Go's own door models (kit_lge.py --doors: kit/door_*.glb at each building's door spot) |
| `ko_light` (Goldenrod, 19) | street lights | BORROWED (Johto part 7): Scarlet `objects_un_t01lamp01` (Cabo Poco's lamp post), fitted to HGSS's 3.1 m; Let's Go's lamps are one merged mesh per town |
| `kk_tourou` (Violet, 19), `en_light` (Ecruteak, 14) | stone lanterns / lamps | BORROWED: Scarlet `objects_un_dlc1_sllantern01` (Kitakami's stone lantern), fitted to HGSS's ~2 m |
| `ko_flag` (Goldenrod, 8) | flags | BORROWED: Scarlet `objects_un_base_flag01` (plain white cloth) |
| `as_hata` (Olivine, 3) | lines of flags | BORROWED: Scarlet `objects_a_w09_colorfulflag01` (bunting) |
| `hw_maki` (Azalea, 4) | firewood piles | BORROWED: Scarlet `objects_un_dlc1_t10firewoodset01` |
| `as_yacht` (Olivine, 2) | yachts | BORROWED: Scarlet `objects_un_far_yacht01` |
| `as_bench` (Olivine, 3) | benches | DONE with Let's Go's own bench `town004_bench01` |
| still left out | Azalea's well `hw_ido`, the Ruins of Alph shrines `ar_shrine*`, Cianwood's drying racks `tn_dried`, smoke, Ecruteak's bridges `kk_bridge` (the deck is drawn from the bridge tiles), Mahogany's lookout `ch_mihari` | (report.json "missing") |
| `SPRITE_BREAKROCK` (Johto, 27 placed) | Rock Smash rocks | BORROWED: Scarlet `field_graphic/terrain_model/objects_un_plan_rolling_rock01/objects_un_plan_rolling_rock01.trmdl` (a loose round boulder, 2 m) at 0.45 (tools/kit/kit_borrow.py `sv_rolling_rock01`, field_objects.py); Let's Go has no breakable rock (its only field rock is the Strength block) |
| `SPRITE_MONSTARBALL` (Johto, 117) | item balls | DONE with Let's Go's own ball object `chara/data/ob/ob0204_00_monsterball` (tools/kit/field_objects.py main), drawn 4x its real 8.5 cm (OURS) |
