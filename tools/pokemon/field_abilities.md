# Field abilities (the "Pokémon" app): design note

Owner's rule (11 Dec 2026): **HOW = Let's Go's** (its obstacles, motions, effects and sounds), **WHEN = ours**: any party
Pokémon able to do it can, not only the partner. Status 12 Dec 2026: ledges, Chop Down, Strong Push, Sea Skim, Light Up, Sky Dash and riding are built (pk_field.gd).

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

## WHEN (owner's answers, 12 Dec 2026; the per-technique rules and sizes are OURS)

**Open from the start, no story gates**: a technique works as soon as a party Pokémon with HP qualifies. **No move needed:
right type (+ size where it matters).** Size = the species' real height in metres (BattleRules species "h", the same number
Wayfarer's size code uses; the individual's size roll is ignored so a species either qualifies or doesn't).

| Technique | Qualifies (OURS) | Size (OURS) |
|---|---|---|
| Chop Down (cut a small tree) | Grass, Bug, Steel or Dark type, or a bladed species: Sandshrew / Sandslash (27, 28), Paras / Parasect (46, 47), Farfetch'd (83), Krabby / Kingler (98, 99), Scyther (123), Pinsir (127), Kabutops (141) | any |
| Strong Push (shift / smash a boulder) | Fighting, Rock or Ground type | 0.5 m or more |
| Rock Smash (break a small rock; Johto: HGSS's breakrocks) | Fighting, Rock, Ground or Steel type (or the partner) | any |
| Light Up (light a dark cave) | Electric, Fire or Fairy type | any |
| Climb (Johto: HGSS's Rock Climb walls, walked up and down; not a Let's Go technique, so not the partner) | Rock, Ground or Fighting type | 1.0 m or more |
| Sea Skim (ride on water) | Water type | 1.0 m or more |
| Sky Dash (fly) | Flying type, 1.2 m or more; or a Dragon type 2.0 m or more (Dragonite, Gyarados' line isn't Dragon) | as stated |
| Ride on land | any type that isn't only at home in water | 1.2 m or more |

- Who does it: the partner if it qualifies, else the first qualifying party Pokémon (sent out of its ball).
- Animation: Pikachu / Eevee play Let's Go's own technique motions (tailswing, rush, searide, float). **Any other Pokémon plays its
  own attack motion** (attack_00 for physical-looking techniques, attack_01 otherwise; its battle idle if it has neither), then
  the tree falls / the rock breaks / the light comes on with Let's Go's own effects and sounds.
- Sea Skim / Sky Dash / riding with another Pokémon = riding that Pokémon (its own model at its real size, the hero's ri motion
  when Let's Go has one for that species, else the closest one: Lapras' for swimmers, Charizard's / Aerodactyl's for flyers,
  Rapidash's / Tauros' on land).
- No HM moves taking up move slots (Let's Go doesn't either).
- Ledges aren't a technique: anyone hops down them.

## Build order (each checked in the play test)
1. Ledges (`col_jump`: hop down, never up) — needed on Route 1 already.
2. Chop Down + Strong Push (obstacles placed by Let's Go: trees from placement decor, boulders from the zone's objects).
3. Sea Skim (open water across the world; the col_sea floor is already walkable-tagged in the walk grids).
4. Sky Dash (the town list + a take-off / landing instead of a loading screen, like Wayfarer's Kanto).
5. Light Up (needs Rock Tunnel's darkness first).
6. Riding (any of the 18, then "any big enough Pokémon" by the same rule as Sea Skim / Sky Dash).

## Settled questions
Owner, 12 Dec 2026: type + size, not "can learn the move"; no story gates; non-Pikachu / Eevee Pokémon use their own attack
motion followed by Let's Go's effect and sound.
