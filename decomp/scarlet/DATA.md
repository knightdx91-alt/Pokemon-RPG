# Scarlet / Violet game data tables (1 Dec 2026)

`python3 tools/sv_data.py <romfs> <out>` -> sv_species / moves / items / trainers / encounters / names .json;
`python3 tools/sv_data_verify.py <out>` checks 25 values from the real game (PASS). The JSON is game data, so it lives in the
private Pokemon-Game repo (`data/pokemon/sv_*.json`), next to the Ultra Moon `usum_*.json`. The romfs comes from the private
R2 bucket (`tools/r2_private.py down scarlet/romfs /tmp/sv/romfs`).

All tables are FlatBuffers without a schema; fields were matched by known values. Fields equal to their default (0) are left
out of the buffer, so a missing field reads as 0 (e.g. Normal type, priority 0). Unidentified fields are exported under their
field number.

## Text: `message/dat/English/common/<name>.dat` (tools/sv_text.py)
u16 sections, u16 lines, u32 length, u32 key, u32 section offset; per line u32 offset, u16 length; XOR key 0x7C89 +
line * 0x2983, rotated left 3 per character. Used: monsname, wazaname, tokusei, itemname, typename, seikaku.

## Species: `avalon/data/personal_array.bin` (1,424 entries, 979 in the game)
f0 struct: u16 national dex, u16 form, u8 ?, u8 ?, u8 colour, u8 shape, u16 height (cm), u16 weight (0.1 kg) · f1 in game ·
f2 / f3 / f4 Paldea / Kitakami / Blueberry dex number · f5 / f6 types (same twice = single type) · f7 / f8 / f9 abilities
(1, 2, hidden) · f10 growth rate · f11 catch rate · f12 gender (group, ratio) · f13 / f14 egg groups · f15 hatch species
(u16 species, u16 form) · f16 hatch cycles · f17 base friendship · f19 evolution stage · f21 EV yield (6 bytes) · f22 base
stats (HP Atk Def SpA SpD Spe) · f23 evolutions, 16-byte records (u16 level, method, argument, 3 unused, species, form; e.g.
Eevee: method 8 + argument 3..6 / 52 = stones (an internal item code, not the item id), 2 / 3 = friendship day / night,
29 + 17 = affection with a Fairy move) · f24 TM moves (move ids) · f25 egg moves · f26 reminder moves · f27 level-up
learnset (u16 move, s16 level).
Checked: Bulbasaur (stats, types, abilities, catch 45, Sp. Atk EV, 0.7 m / 6.9 kg, Ivysaur at 16, learnset), Charizard,
Pikachu, Garchomp, Tinkatink, Sinistcha. Against Ultra Moon: 791 of 807 species identical; the 16 others are real later
changes (Neutralizing Gas, Wind Rider, Competitive Piplup line, Sharpness Gallade, Cresselia buff, Aegislash nerf, catch rate
changes for Rayquaza, Cosmog line, Necrozma, Basculin).

## Moves: `avalon/data/waza_array.bin` (920, 698 usable)
f0 id · f1 usable · f2 type (Normal 0 .. Fairy 17) · f3 quality · f4 category (0 status, 1 physical, 2 special) · f5 power ·
f6 accuracy (101 = never misses) · f7 PP · f8 priority · f9 / f10 most / fewest hits · f11 inflict (u16 condition, u8
chance, turn mode, min, max) · f12 crit stage · f13 flinch % · f14 effect id · f15 recoil (signed %) · f16 heal % · f17
target · f18 stat changes, 3 x (stat, signed stages, chance) · f19 not identified. Flags 20..59 (`MOVE_FLAGS` in the tool):
contact, charge, recharge, protect, reflectable, snatch, mirror, punch, sound, dance, gravity, defrost, long reach, heal,
bypasses substitute, fails in sky battles, animate ally, Metronome-callable, fails with Encore / Me First, future attack,
not usable by Sleep Talk / Assist / Copycat / Mimic / Instruct, powder, bite, ball / bomb, ignores type effectiveness,
slicing, wind; 41, 42, 51, 53, 56-59 not identified yet (kept as flag_N).
Checked: Flamethrower, Tackle, Quick Attack, Double Slap, Slash, Fake Out, Double-Edge, Recover, Swords Dance, Dragon Dance,
Shadow Ball, Sleep Powder ... Against Ultra Moon: 535 identical; the 10 others are real changes (recovery moves 5 PP,
Rapid Spin 50, Luster Purge / Mist Ball 95).

## Items: `world/data/item/itemdata/itemdata_array.bin` (1,148)
Mostly int32 fields: f0 id, f3 price, f7 Fling power, f24 stack limit (999); the rest kept as fields.fN.

## Trainers: `world/data/trainer/trdata/trdata_array.bin` (756)
f0 id string (gym_mushi_leader_01 = Katy), f1 name label, f2 class, f8..f13 party slots: f0 species, f1 form, f4 level,
f7..f10 moves (table, field 0 = move; none = default level-up moves), f15 IVs, f17 EVs; others kept by number.
Checked: Katy, Iono.

## Wild encounters: `world/data/encount/pokedata/{pokedata, pokedata_su1, pokedata_su2}/*_array.bin`
(Paldea 449, Kitakami 252, Blueberry 254 rows; one row = a species' spawn rule): f0 species, f1 sex, f2 form, f3 / f4 min /
max level, f5 weight, f6..f13 biome + weight pairs (biome numbers not named yet), f14 area numbers, f15 named locations,
f20 story flag needed (FSYS_SCENARIO_GAME_CLEAR ...), f26 band rate, f27 band type (ANIMAL, BIRD, INSECT ...), f29 band
partner. Checked: Lechonk 2-18, Pikachu 10-30.

Other tables found (not converted yet): raid_enemy_01..06 (Tera raids), fixed_symbol_table (fixed overworld Pokémon),
plib_item_conversion, wild_pokemon_common_data, shop / TM machine tables.
