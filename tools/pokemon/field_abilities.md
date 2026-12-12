# Field abilities (the "Pokémon" app): design note

Owner's rule (11 Dec 2026): **HOW = Let's Go's** (its obstacles, motions, effects and sounds), **WHEN = ours**: any party
Pokémon able to do it can, not only the partner. Nothing here is built yet; this note comes first, as asked. Status 12 Dec 2026.

## What Let's Go has (found in its files; nothing below is guessed unless marked OURS)

Let's Go's "Secret Techniques" are its HMs, done by the partner. Their unlock flags are strings in the program (exefs main):

| Let's Go flag (FSYS_HIDEN_OPEN_*) | Technique | Obstacle / use in the field | Motions on disk | Sounds / effects on disk |
|---|---|---|---|---|
| IAIGIRI | Chop Down (Cut) | small trees: placement decor `iaigiri_tree` (Wayfarer's lge_kanto_towns already reads them) | partner `fi0135_tailswing01` / `02` (Eevee's tail swing) | particle `bin/field/effect/particle/ef_poke_iaigiri/ef_poke_iaigiri.ptcl` |
| KAIRIKI | Strong Push (Strength) | boulders: model `bin/field/model/buildmodel/kairiki_rock.gfbmdl`; the program has `KairikiRaycast` (pushed by a ray along the push) | partner `fi0130_rush01`; hero `fi0130_rush01` | particles `ef_poke_kairiki_aura(_loop)`, `_hit`, `_move` |
| NAMINORI | Sea Skim (Surf) | water edges (col_sea floor / col_water walls in the .gfbcol collision) | hero + partner `fi0100..0105_searidejump01..03_start / _end` (jump on / off), `fi0122_searide01_loop`, `fi0123_searidewalk01_loop` | `Play_SE_field_hiden_006_wave` / `Stop_` (a loop while skimming); program symbol `sd9090_naminori` |
| SORAWOTOBU | Sky Dash (Fly) | fly to a visited town | hero + partner `fi0160_float01_loop` (OUR reading: the float while taking off / landing) | `Play_SE_field_hiden_005_sky`, `_009_sky`, `_010_sky_jump` |
| HURASSYU | Light Up (Flash) | dark caves (Rock Tunnel) | (none named; the program has `ExecuteHidenFlash_`) | `Play_SE_park_007_poke_flash` |

Also in Let's Go and part of the same idea:
- **Riding** (no unlock: any of 18 species): hero motions `ri<dex>_wait01_loop` / `ri<dex>_walk01_loop` (+ `ri0085_jump01`)
  for 6 Charizard, 53 Persian, 59 Arcanine, 68 Machamp, 78 Rapidash, 85 Dodrio, 93 Haunter, 95 Onix, 111 Rhyhorn,
  112 Rhydon, 115 Kangaskhan, 121 Starmie, 128 Tauros, 130 Gyarados, 131 Lapras, 142 Aerodactyl, 143 Snorlax, 149 Dragonite;
  `de<dex>_move` pieces; footsteps `Play_Footstep_ride%04d_walk/run_sex00`; a cry-like `Play_SE_ride_<dex>_<name>` per mount.
  (Wayfarer already retargets these ri motions onto Scarlet's player: tools/lge_ride.py.)
- **Ledges**: `col_jump` walls in the collision + hero `fi0051_stepjump01_start` / `fi0052_stepjump01_end` + `Play_SE_field_001_jump`
  (already converted: sound/lge_jump.ogg). Not a technique, but the same "obstacle -> motion" machinery, so build it first.
- **Poké Flute** (`fi0150..0152_flute01`) for the sleeping Snorlax; **Silph Scope** (`fi0155..0157_scope01`) in Pokémon Tower.

## WHEN (OURS: the owner's rule, made concrete)

A technique can be used when a party Pokémon with HP **can learn the matching move** (the move's Gen-7 learnset / TM-HM
compatibility, data already in Pokemon-Game `data/pokemon/usum_*.json`), and its story point is reached:

| Technique | Able Pokémon | Story point (Let's Go's flag; the places are from memory of its story, NOT yet checked in its scripts) |
|---|---|---|
| Chop Down | can learn Cut | after Let's Go's flag IAIGIRI (S.S. Anne captain) |
| Strong Push | can learn Strength | KAIRIKI (Fuchsia, Safari Zone) |
| Sea Skim | can learn Surf **and** is 1 m or taller (OURS: something you can sit on) | NAMINORI (Fuchsia) |
| Sky Dash | can learn Fly **and** is 1.2 m or taller, or a Dragon that can learn Fly | SORAWOTOBU (Celadon) |
| Light Up | can learn Flash | HURASSYU (Route 2 aide) |

- Who does it: the partner if able (Let's Go's own motions above exist only for Pikachu / Eevee), else the first able party
  Pokémon, sent out of its ball, using its own battle motion as the "move" (attack for Chop Down, a push-walk for Strong Push).
  Their HOW stays Let's Go's: the same obstacle, particle, sound and timing; only the actor changes.
- Sea Skim / Sky Dash with another Pokémon = riding that Pokémon (its own model at its real size, the hero's ri motion when
  Let's Go has one for that species, else the closest one: Lapras' for swimmers, Charizard's / Aerodactyl's for flyers).
- No HM moves taking up move slots (Let's Go doesn't either).

## Build order (after Pallet + Route 1 are signed off)
1. Ledges (`col_jump`: hop down, never up) — needed on Route 1 already.
2. Chop Down + Strong Push (obstacles placed by Let's Go: trees from placement decor, boulders from the zone's objects).
3. Sea Skim (open water across the world; the col_sea floor is already walkable-tagged in the walk grids).
4. Sky Dash (the town list + a take-off / landing instead of a loading screen, like Wayfarer's Kanto).
5. Light Up (needs Rock Tunnel's darkness first).
6. Riding (any of the 18, then "any big enough Pokémon" by the same rule as Sea Skim / Sky Dash).

## Open questions for the owner
1. Is "can learn the move" the right test for "able", or should size / type alone also count (e.g. any Fire type for Light Up)?
2. Keep Let's Go's story points for unlocking, or have every technique open from the start once a Pokémon can do it?
3. The partner's own Secret-Technique motions only exist for Pikachu / Eevee: when another Pokémon is the partner, use its
   battle motions (as above), or keep Pikachu / Eevee as the only shoulder partner?
