# Scarlet's battle rules (1 Dec 2026): what the code does, compared with Ultra Moon (our engine)

Read from the decompiled program (`Reverse Engineering/Pokemon Scarlet/decomp/cpp/` in the private Pokemon-Game repo). The
battle code is the `battleLogic` library linked into `main`. It keeps Gen 7's architecture: an event system where abilities,
items and field effects change values in flight (events raised by number, e.g. 0x57 / 0x58 around STAB), Q12 fixed-point
multipliers (4096 = 1.0x) and the same rounding (`x * mod >> 12`, +1 when the remainder is over 0x800).

## The pieces found
| What | Where | Scarlet | Ultra Moon | Same? |
|---|---|---|---|---|
| Type chart | data 0x3c6286c, 18x18 bytes (0 / 2 / 4 / 8) | read in full | decomp/data/type_chart.json | identical |
| Type effectiveness | FUN_014ade94 (attack type, 2 defender types, inverse-battle flag) -> level 0..13 (7 = 1x), damage shifted by powers of two | | TypeAffinity.cpp | same scheme |
| Base damage | FUN_028764e0: `floor(floor(2L/5+2) * Power * Atk / Def) / 50 + 2` | | DamageCalc.cpp | identical (Scarlet can swap in a hook object) |
| Damage pipeline | FUN_00f7c344 (3,000 lines) | base -> spread -> (events) -> x2 if target has condition 0x2d -> crit x150% -> random roll -> STAB -> type -> burn x50% -> final events -> at least 1 | base -> spread -> weather -> crit -> random -> STAB -> type -> burn -> final | same order; Parental Bond / Z gone, Tera and the 0x2d doubling new |
| Random roll | rand(15 + 1) -> `damage * (100 - r) / 100` | 85..100 % | 85..100 % | same |
| Crit | x 150 / 100 | 1.5x | 1.5x | same |
| Burn | physical moves x 50 / 100 unless a flag (Guts / Facade) | 0.5x | 0.5x | same |
| Weather defence | Snow: Ice types' Defense x1.5; Sandstorm: Rock types' Sp. Def x1.5 | both | sandstorm only (hail had no boost) | NEW: snow boost |
| STAB | FUN_02d0c404: 1.5x (event 0x57 lets Adaptability make it 2x) | | 1.5x | same |
| Tera STAB | same function: Tera into an original type 2x (2.25x with Adaptability); Stellar (Tera type 99): first use of each type 2x for original types, 1.2x (0x1333) for others, tracked in a bitmask at battler +0x71C | | none | NEW |
| Glaive Rush-like doubling | x 200 / 100 when the target has condition 0x2d (not confirmed which move sets it) | | none | NEW |

## Catching (FUN_0197e0f4, with FUN_0288a69c critical capture and FUN_0288a758 shake check)
| Step | Scarlet | Ultra Moon (CatchRate.cpp) | Same? |
|---|---|---|---|
| HP term | (3 x MaxHP - 2 x HP) in Q12 | same | same |
| Catch rate | species rate (FUN_01953b20); Heavy Ball by weight: < 100 kg -20, < 200 kg 0, < 300 kg +20, else +30, at least 1 | same brackets | same |
| X | HP term x rate x ball (FUN_01979ef8) x other (FUN_0288a5f0) / (3 x MaxHP) | same shape | same |
| Low-level bonus | level < 14: X x (36 - 2 x level) / 10 | none | NEW |
| Status | sleep / freeze x2.5, paralysis / poison / burn x1.5 | same | same |
| Final multiplier | X x a value passed in (+0x24 of the throw; likely the over-level penalty) | none | NEW (to confirm) |
| Dex-count curve | 0.3x (< 30 caught) .. 1.0x (600+) behind a flag (Gen 5 dark-grass style) | dark grass curve | kept, gated |
| Critical capture | caught count > 600 / 450 / 300 / 150 / 30 -> 2.5 / 2 / 1.5 / 1 / 0.5 (x2 with the Catching Charm); hit when rand(256) < mult x X / 6 | same thresholds | same |
| Shakes | b = 65536 / (255 / X)^0.1875 (Q12 floats); 4 checks (1 for a critical), rand(65536) < b; X >= 255 catches outright | same | same |

### Ball multipliers (FUN_0197a0e4; balls identified by a hashed name, named here by behaviour)
Level Ball: own level >= 4x / 2x / more than the target's -> 8x / 4x / 2x · Love Ball: same species, opposite gender 8x ·
Beast Ball: 5x on Ultra Beasts, every other ball 0.1x on them (FUN_01979ef8) · Timer Ball: 1 + 0.3 per turn, max 4x ·
Quick Ball: 5x on the first turn · Nest Ball: level < 30: (41 - level) / 10, max 4x · Net Ball: Water or Bug 3.5x ·
Repeat Ball: already caught 3.5x · Fast Ball: base Speed >= 100 4x · Moon Ball: evolves by Moon Stone 4x · Dream Ball:
asleep 4x · Lure Ball: when fishing (battle flag bit 0) 4x · Great 1.5x · Ultra 2x · a ball 3.5x on battle flag bits 0-1
(Dusk Ball, likely) · a ball 3x on another battle condition (not identified; Dive Ball?) · Heavy Ball via the catch-rate
brackets above. Against Gen 7: Dream Ball (no effect in Gen 7) and Lure Ball (5x in Gen 7) changed; the rest match.

## Stats (0x00e1415c and four copies)
`(2 x base + IV + EV / 4) x level / 100 + 5` per non-HP stat: identical to Gen 7 (pml StatCalc.cpp).

## Move, ability and item effects (handler map)
The effects are event handlers, as in Gen 7. `tools/sv_battle_handlers.py` reads them from main's data (0x44f1000..0x4500000):
three lookups of (key, getter) - items keyed by a hash of their name (210), abilities by id (308), moves by id (431) - and each
getter returns a table of (event number, handler function). 253 abilities, 296 moves and 190 items have tables; the rest
are checked inline elsewhere (e.g. Levitate) or have no battle effect. Output: `battle_handlers.json` in the private repo
(Pokemon Scarlet/decomp/). Examples: Intimidate and Drizzle = events 114 + 180 (entering battle); Orichalcum Pulse = entry +
event 76 handler 0x14c7810 (sun + physical: attack x5461/4096); Hadron Engine = event 76 handler 0x285f620 (Electric
Terrain + special: same factor); Protosynthesis / Quark Drive = events 117 (weather / terrain changed) + 201 + 162 / 218.
Event numbers were named by who uses them (71 base power, 72 power modifier, 76 attack stat, 95 final damage, 19 speed,
42 type change, 58 absorb immunities, 100 after being hit, 110 switching out, 114 / 180 entering, 154 end of turn,
170 after a KO, 202 / 205 field / side effects ...); the full list is in the JSON. Each handler's code is in decomp/cpp
under its address. Reading the new (Gen 9) ones one by one is the remaining work.

## Built-in battle settings (data 0x3c60f80, 29 pairs of name hash -> value)
Scarlet reads some of these numbers through a settings object (FUN_011521a0, getter = its virtual function +0x68) instead of
hard-coding them. Names are hashed and not recovered; identified by use: 430b6491a6fe8b2c = 15 (random roll range),
b596afd929f4e32c = 150 (crit), 4e6a72b7e0a465d2 = 200 (condition 0x2d doubling), 1001f37d822b1bb5 / 4c3eeb14aece3235 = 150
(snow / sandstorm defence), 91f71d658c98c51d = 50 (burn). The other 23 (values 2, 4, 25, 50, 20, 8, 16, 16, 33, 40, 2, 4, 50, 4,
4, 5, 75, 25, 150, 50, 4, 8, 60) still need their users read. Full list: run the dump in this file's history or
`python3 tools/sv_code.py` on data 0x3c60f80 (16 bytes each: u64 hash, i32 value, i32 0).

## What this means for our game
The core damage maths, type chart, crit and random roll are the same as the Gen-7 engine we already have. Moving to Scarlet's
rules would mean adding: Terastallization (incl. Stellar), the snow Defense boost, the Gen 8/9 data changes already in
sv_species / sv_moves (recovery moves 5 PP, stat / ability updates), and the new moves / abilities' effects (event handlers
still to be read). Which rules to use is the owner's call (GAME_PLAN says Gen 7).

## Next
The final capture multiplier, the two unnamed balls, natures, the effect handlers of new abilities / moves, the 23
unnamed settings.
