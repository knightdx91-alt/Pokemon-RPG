# Pokémon RPG — Master Game Plan

> This is the single source of truth for the vision. It exists so the vision
> does not have to be re-explained every session. Read it first, every time.

## THE SACRED RULE (never change, never compromise)

**It must look and act EXACTLY like Pokémon Platinum — not an approximation.**
Every screen, every menu, every sub-menu, every message box, every font, every
transition, every sound must be pixel- and behavior-identical to the real DS
game. "Close enough" is a failure. When in doubt, extract the real asset from
the ROM and pixel-diff against ground truth — never hand-draw or approximate.

Everything else in this document is negotiable. This rule is not.

---

## ⚠️ Decision of 1 Dec 2026: the whole game in Scarlet / Violet's style (overrides "EXACTLY like Pokémon Platinum")
Owner, asked whether to build out Platinum Sinnoh or the Scarlet-style world: "Everything Scarlet style, menus and
everything. Plus figure out how they do single screen for everything, so you'll need to decomp their menus and everything."
- **Look:** the world, characters, Pokémon and every menu / screen are made in Scarlet's style from Scarlet's own assets
  and rules (the Paldea-land Twinleaf test, v0.4.35-0.4.43, is the starting point). The regions stay regions 1-7 (Sinnoh
  first); their layouts are rebuilt in Scarlet's look.
- **Maps** (owner, asked whose geography: "Every map like Scarlet"; read as): every region keeps its own layout (Sinnoh's
  towns, routes, mountains, lakes where Platinum has them), rebuilt as Scarlet-style open terrain - heightmap ground with
  Paldea's ground layers, trees, grass, water and buildings - one seamless region per world, as Scarlet does. Regions 1-7
  all the same way, Sinnoh first.
- **Screens:** one screen, laid out the way Scarlet does it; Scarlet's UI (layouts, menus, fonts, the single-screen
  structure) is to be decoded from its files and code and rebuilt in Godot.
- **Still in force:** world before battles; battle rules = Scarlet's (decision above); Tera = late-game unlock.
- The Platinum-exact work (boot, intro, Sinnoh overworld, scripts) stays in the repo as reference and for the layouts,
  events and story; the owner hasn't said to delete it.

## ⚠️ Decision of 1 Dec 2026: battle rules (overrides "Gen-7 mechanics under a Platinum skin" below)
Owner: use Scarlet / Violet's rules ("wouldn't running on the new engine be better and more up to date?"), add the Pokémon
Scarlet doesn't have, and keep every move ("Newest, bring moves back").
- **Rules:** Scarlet's battle maths and numbers (read from its decompiled program: `decomp/scarlet/BATTLE.md`). Its core is
  the same as Gen 7 (damage, stats, type chart, crit, random roll, catching); the Gen 8-9 changes come with it (snow Defense
  boost, low-level catch bonus, Dream / Lure Ball, data updates such as recovery moves at 5 PP).
- **Data:** `tools/merge_battle_data.py` -> `battle_species.json` / `battle_moves.json` (private Pokemon-Game repo,
  data/pokemon/): Scarlet's entry for every Pokémon it has (733 species), Ultra Moon's verified entry for the rest (266:
  Caterpie, Pidgey, Alakazam ...), all 919 moves with Scarlet's own records, the 222 it disabled brought back (Return,
  Pursuit, Hidden Power ...). Not covered: Meltan / Melmetal (Let's Go) and Sword / Shield-only species; none are in
  regions 1-7.
- **Effects:** Scarlet's event handlers (`decomp/scarlet/BATTLE.md`, handler map) are the spec for what each move / ability
  / item does; Ultra Moon's for the restored moves Scarlet no longer handles.
- **Terastallization: a late-game unlock** (owner, 1 Dec 2026).
- **Order: the world is built before battles** (owner, 1 Dec 2026: "let's get the world built before the battles"). The
  battle system (GDScript, from this data and Scarlet's rules) comes after the world.

## ⚠️ Decisions of 30 Nov 2026 (override anything below that disagrees)

- **It's a personal game, played on the owner's Android phone.**
- **Platform: a real native Android APK built with Godot 4.** It is NOT a browser game or a web wrapper.
  The sections below that say "browser / GitHub Pages / plain HTML" are superseded. What carries over:
  the Python extraction tools, the extracted Platinum assets, the map data, and the USUM battle math and
  data (ported to GDScript). The JS boot slice in this repo is a reference, to be redone in Godot.
- **Auto-updating, the same way as the Website-Business Android apps** (`knightdx91-alt/Website-Business`,
  `android/build.sh`, `android/signing-key.sh`, `update/Updater.kt`), **with the same keys**:
  - The **same signing key**: `website-business.jks`, restored from its Cloudflare R2 backup by
    `signing-key.sh`. It is never committed and never regenerated: a new key would mean reinstalling.
  - The **same Cloudflare account and token** (`CLOUDFLARE_API_TOKEN` / `CLOUDFLARE_ACCOUNT_ID`) upload
    the signed APK plus a `version.json` (`versionCode`, `versionName`, `uploadedAt`) to R2.
  - In the game: check `version.json` at launch and every 15 minutes in the background. If it's newer,
    show an "Update available" notification and pop-up, then download and hand the APK to Android's
    package installer. The business apps work the same way.
  - Every release bumps the version code. The game needs no login, so the game's files are served
    publicly (no business data), never through the business app's login-gated `/api/android.apk`.
- **Balancing: everything scales to the player's level.** One difficulty. A harder tier unlocks with
  **New Game+**. The scaling rules are still being discussed (see "Balancing" below).
- **Story: "the missing parent + the ancient migration"** (decided 30 Nov 2026; see Story below).
  Designed with the book pipeline: `knightdx91-alt/Books`, folder `books/pokemon-ancient-route/`
  (premise.md, foundation.md, outline.md, character-bible.md). That folder is the story's source of truth.
- **Pokémon after #807 (Galar, Paldea…): added someday**, after regions 1–7.

## Device, controls & features (decided 30 Nov 2026)

- **Phone:** Galaxy Z Fold 8 today, other phones later. Layouts follow the **window size and aspect
  ratio, not the device model**: folded (tall, narrow) and unfolded (near-square) get different
  layouts, and the game reflows live when the phone is folded or unfolded mid-play. Any other phone
  falls into whichever layout fits its screen. This replaces the fixed "4 orientations" idea as the
  base; orientation still picks portrait vs landscape layouts.
- **Controls:** touch (floating joystick + context buttons, see "Touch controls") **and** Bluetooth
  controllers. Using a controller hides the touch drawing.
- **3D camera (approved 30 Nov 2026):** a fixed DS angle that follows the player,
  the way Platinum and HGSS do, including the original games' scripted camera changes in specific
  places. No player-controlled rotation. The 2D toggle is the alternate view.
- **No fast-forward** for now.
- **Automatic cloud backup to Cloudflare** (same account as the business apps): the save uploads on
  its own after saving and at intervals, keeps a few past versions, and restores on a new phone. Local
  save stays the main copy, so the game works offline.
- **Wild Pokémon from all regions** can appear (all 807 in the data). Each route's pool mixes its
  original Pokémon with others.
- **No HMs.** Gen-7 style Ride Pokémon (summoned, not team members) handle Surf, Cut, Strength, Fly
  and the others.
- **Multiplayer moves up: other players appear on screen, and trading works between them.** The
  owner's first use is trading with themself from a second phone, which covers trade evolutions.
  Server: Cloudflare (Workers + Durable Objects), same account. **Players: friends and family
  too, not just the owner. Features: see each other in the world, battle, trade and chat.** This changes the build order: the
  game is designed for multiplayer from the start (tile-locked, serializable state), and players
  appearing + trading arrive once Sinnoh is playable, not after all regions.
- **Mega Evolution and Z-Moves unlock through the story.**
- **Starter: a personality quiz** (our own questions) right after Rowan's speech, framed as how his lab
  matches every new trainer with a partner; it **suggests three compatible Pokémon and the player picks one**
  (owner, 30 Nov 2026). It can be any
  non-legendary, **non-mythical** Pokémon (first stage, no baby Pokémon). **Mythicals appear nowhere until New Game+.**
- **Shinies:** the real odds (USUM's 1/4096), **no Shiny Charm**.
- **Music and sound:** extracted from the games: Platinum's in Sinnoh and the UI, each region's own
  music in that region.

## How the regions connect: the war roads (owner, 30 Nov 2026; replaces the hidden gates)

- **No set path.** The roads between the regions were built in the war (the Coronet stairs, the Seafoam bridges, the raft
  line to Hoenn, the sea forts), and every one has a **border post** where Pokémon left by the war still stand guard.
  The roads are on the map from the first hour; you reach them on foot, by Surf or by the ferry, in any order.
- **Relieving a post** (with your partner) opens that road both ways for you, and also for the villain teams (the
  reviewer's fix: every road you free is one the villains can now use, which drives the escalation).
- **The story follows how many posts and other milestones you've reached, not which.** The finale ("the last night")
  opens at a progress count plus 6 of 7 regions reached.
- **Regions stay open once reached**; each region's league and villain arc can be done whenever. Gyms in any order;
  fly back to visited places.
- **Rowan's intro is rewritten for this story, with the personality quiz inside it.** Story files: Books repo
  `books/pokemon-ancient-route/forge-v5/` (variant-1 = The Last Order + evaluation.md).

## Pokémon look: Ultra Moon's 3D models (owner, 30 Nov 2026)

- Every Pokémon (all 807) is shown as its **real 3D model from Ultra Moon**, animated, in battle, the partner quiz
  and anywhere else a Pokémon appears, like Brilliant Diamond. Not 2D sprites (the owner chose this over DS-style
  renders). The rest of the game keeps Platinum's look (screens, text, menus, overworld).
- Source: the Ultra Moon ROM in the owner's Drive -> Pokémon model GARC -> a from-spec converter to glTF (geometry,
  skin, textures, animations) based on SPICA's GFL2 format code (public domain, The Unlicense).

## World, legendaries, time & battles (decided 30 Nov 2026)

- **Region order:** SUPERSEDED by "How the regions connect: the war roads" above (no fixed order; one guarded post per crossing).
- **Legendaries: every one is catchable in one playthrough** (no version exclusives; both halves of
  each pair are in the game).
  - **Story legendaries** are met in the plot: Giratina (Sinnoh, Distortion World), Dialga and Palkia
    (Spear Pillar), Lugia and Ho-Oh (Johto), Groudon, Kyogre, Rayquaza (Hoenn), Solgaleo, Lunala,
    Necrozma (Alola), Reshiram, Zekrom, Kyurem (Unova), Xerneas, Yveltal, Zygarde (Kalos). The one the
    original game's plot centered on is the story encounter; its counterpart waits at a side location
    in the same region.
  - **Roaming and hidden legendaries** (the birds, beasts, Regis, lake trio, Swords of Justice, Tapus,
    Ultra Beasts and the rest) are found in the world as in their original games.
  - Each is **one encounter**, at the champion offset (team average +4, floor applies). One that
    faints or is fled from comes back after the next league win, so none can be lost for good.
  - **Mythicals:** nowhere until New Game+.
- **Time: a real clock everywhere** (the phone's time; morning/day/evening/night, with time-of-day
  Pokémon and events as in the games that had them). **Seasons only in Unova**, changing monthly as in
  Black/White.
- **Battles:**
  - Single and double battles in the story, as each region's original game used them.
  - **Multi battles with friends:** two players team up against trainers or each other.
  - **Triple and Rotation battles** at Unova's Battle Subway.
  - **The Battle Frontier** (post-game): one facility from each region (Battle Tower, Factory
    with rentals, Arcade, Castle, Pyramid, Maison, Battle Tree), at Holdfast, the causeway village of the last night (location to confirm).
  - **Gym rematches** with stronger teams and a **champions' tour** around the ring after the ending.
  - **Friend tournaments:** brackets for family and friends, run on the Cloudflare server.
- **The partner always stays** and always follows you.

## ONE SCREEN, like Brilliant Diamond (decided 30 Nov 2026 — replaces the DraStic dual-screen layout)

- **Gameplay uses a single screen**, the way Brilliant Diamond / Shining Pearl does: the world (Platinum's
  top screen) fills the display in every orientation and on both Fold screens. The graphics stay exact
  Platinum; only the layout changes.
- **Everything that lived on Platinum's bottom screen becomes an overlay** on that one screen:
  - the menu (X): an overlay panel, Platinum's real menu graphics;
  - the **Poketch**: toggled on and off in a corner, like Brilliant Diamond's (on the unfolded Fold it can
    stay docked at the side, where there's room);
  - the battle command menu (FIGHT / BAG / POKéMON / RUN, moves): overlaid along the bottom of the battle
    screen;
  - touch-only screens (Pokédex, PC boxes, bag): full-screen overlays.
- **Everything is one screen, title and cutscenes included** (owner, 30 Nov 2026). The title shows
  Platinum's top screen (the logo); the bottom screen is not shown.
- On-screen buttons overlay the game (transparent), hidden when a Bluetooth controller is connected.
- The screen-nudge buttons and the "dual screens in portrait" layout are dropped.
- The 2D/3D toggle stays.

## Porting every two-screen feature to ONE screen (owner, 30 Nov 2026)

Platinum (DS) and the 3DS games (X/Y, ORAS, Sun/Moon/USUM) were designed for two screens. **Everything in
this game is ported to one screen**, from both families, always keeping each screen's own graphics exact
and only changing where things sit. How each kind of feature is ported:

| Two-screen original | One-screen port |
|---|---|
| Title: logo top, Giratina bottom | Opening plays the bottom screen, then the logo screen (done) |
| Story scenes / cutscenes drawn on both screens | The screen with the action; the other screen's content (text, prompts) moves onto it |
| Message boxes, Yes/No, choices | On the one screen; choices become tappable rows/buttons over the scene |
| "Touch the Touch Screen" prompts (e.g. Rowan's Poké Ball) | Tap the thing on the one screen (the Poké Ball itself) |
| Overworld (top) + Pokétch (bottom) | Overworld fills the screen; Pokétch is a corner overlay (docked at the side on the unfolded Fold) |
| Start menu (top) | Same menu, on the one screen |
| Bag, party, summary, PC boxes, Pokédex, naming keyboard (bottom / touch) | Full-screen panels on the one screen, laid out from the originals' own graphics |
| Battle: scene top, command touch screen bottom | Battle scene fills the screen; FIGHT / BAG / POKéMON / RUN and the move list as a bottom overlay |
| Underground, contests, Pokémon-Amie / Refresh, PSS, PokéNav Plus, Rotom Dex (3DS bottom screens) | Full-screen panels or overlays reached from the menu, or a corner button where they were always-on |
| Two-screen maps (the Town Map / region map on the bottom) | Full-screen map panel |

Rules: never shrink two screens into one view; never show a blank half; if a bottom-screen element was
always visible (Pokétch, Rotom Dex, PSS), it becomes a small corner button or docked panel, not a second
screen. Text that refers to "the Touch Screen" or "the lower screen" is reworded to point at what is on
the one screen.

## Choices are separate buttons (owner, 30 Nov 2026, "like Brilliant Diamond")

- Every choice in the game (YES / NO, menus, quiz answers, name lists, and later the shop, the bag, battle moves...)
  is shown as one button per choice, apart from each other, never as lines in one list window, so a tap can't land
  on the wrong one. The tapped button lights up briefly before the game moves on.
- Drawn in Platinum's own option-window style (the main menu's framed windows: grey when not chosen, white with the
  cycling border when chosen). `game/scripts/choice_box.gd`.

## Rowan's intro: Control Info removed (owner, 30 Nov 2026)

The DS-button "Control Info" part of Prof. Rowan's intro is left out (it describes buttons the phone
doesn't have). The rest of the intro is rewritten for this game's story (owner, 30 Nov 2026), keeping
Platinum's own lines wherever they fit; the new lines are written in the Books repo story pipeline.

## Touch controls (decided 30 Nov 2026 — replaces on-screen GBA/DS buttons)

- **No A / B / X / Y / Start buttons on screen.** Built like Marrowmark's controls
  (`knightdx91-alt/Marrowmark`, `prototype/town_player.gd`):
  - **Free-floating joystick** (refined 30 Nov 2026): nothing is drawn until a finger touches; the stick
    appears wherever it lands (anywhere but on a button) and follows a thumb that drifts past the ring;
    let go and it disappears.
  - **Omnidirectional movement** (owner, 30 Nov 2026): smooth 360° movement, speed by how far the stick is
    pushed; full push = Platinum's walking speed (1 tile / 16 frames), pushed past 85% = running (double).
    The world stays Platinum's tile data: walls, doors, warps, grass and ledges are checked against the
    tile grid from the player's continuous position (sliding along walls); NPCs stand on tiles; "in
    front" = the facing direction. Character sprites show the nearest of their 4 (or 8) directions.
  - **Context buttons** on the right appear only when possible ("Talk", "Check", later "Surf", etc.);
    tapping the person or thing itself does the same.
  - **Menu** button top right; Android's back gesture is B; dialogue advances with a tap anywhere;
    choices are tapped.
  - A controller or keyboard drives the same actions and hides the touch drawing (follows whatever was
    used last, like Marrowmark's InputMode).
- Code: `game/scripts/input_mode.gd`, `game/scripts/touch_controls.gd` (autoloads); test area
  `scenes/controls_test.tscn` (Start on the title leads there until Rowan's intro exists).

## Name, screens, online, saves (decided 30 Nov 2026)

- **Game name: The Wayfarer's Road.** **App icon: a Master Ball.**
- **New screens** that Platinum never had (personality quiz, notebooks, chat, friends list, online
  menus) are designed in Platinum's exact style: its real fonts, window frames and palettes from the
  ROM. This is approved as consistent with the sacred rule.
- **Online: one open server for everyone, no chat limits.** The design must allow **more servers
  later**: the server address is a setting, not hard-coded; a save is tied to an account, not to one
  server; server state lives behind one interface so a second server is a deploy, not a rewrite.
- **One save file** (one slot, like the real games), backed up automatically to Cloudflare.

## Story: The Last Order (owner's pick, 30 Nov 2026; replaces "the missing parent + the ancient migration")

- **The war** (Lt. Surge's war): about fifteen years ago, between "the two commands", never a region against a region.
  It ended with a treaty that left Pokémon guarding every road between the regions until someone came to relieve
  them. Nobody ever did. Surge's own Electabuzz still stand on the Seafoam bridge.
- **You and your partner relieve the Watch** post by post, while the villain teams try to take the posts over with the
  war's old command signal (Rocket's broadcast). Every road you free is one the villains can use. Zygarde, the
  oldest guard (of every peace since AZ's war), starts closing the roads itself.
- **The last night:** at the oldest post, everyone you've met sits with the guards until dawn so they can go home.
  Central question: who keeps the peace when the guards go home?
- **Built in from the reviewer:** the opening is Surge's Raichu on the TV news the morning you leave; free Pokémon
  Centers come from the treaty (the old guard posts became the Centers); the partner always follows you.
  Fix before scripts: the Gregory (Crystal) / Tucker (FRLG) gentleman mix-up, the extra Kanto–Hoenn post, villains
  never use war words (only veterans do).
- **Family rule:** losses only in the past and off-screen, told by people who grieve them.
- Decided (owner, 30 Nov 2026): every recommended default D1-D27 in the Books repo foundation.md: the canon additions, Isa with a Bronzor as the new
  friend, the finale at progress 90 + 6 of 7 regions + 10 of 14 posts, the last night ends by resting or at real dawn. Text plan: text-plan.md.

## Balancing (decided 30 Nov 2026)

- **Opponents scale to the player's team average level** (all party members), so one over-levelled
  Pokémon can't break it.
- **Offsets from that average:** regular trainers about −2, gym leaders about +2, champions / Elite
  Four about +4. These are starting values, tuned in one table.
- **Floors:** every gym, trainer and route has a minimum level, so staying low doesn't make it easy.
- **Wild Pokémon scale too**, with the same team-average rule plus a small random spread.
- **No maximum level.** Levels go past 100 with no cap:
  - The stat formula is linear in level, so it keeps working unchanged.
  - EXP curves are extended past 100 by continuing each growth group's formula. Erratic and
    Fluctuating continue their last segment.
  - Level-up moves and evolutions are unchanged (all are at or below 100).
  - Use 64-bit integers for EXP and stats (Godot ints already are).
  - The Platinum UI shows "Lv" with up to 3 digits. Wider numbers need a level field that fits 4+
    digits, the only planned stretch of the Platinum skin besides the Fairy type icon.
- **What still makes the player stronger** when levels are relative: evolutions, better moves,
  EVs/IVs, held items. Gym leaders' teams also get bigger and smarter as the badge count grows.
- **EXP formula:** the scaled formula (less EXP from weaker foes). USUM already uses it (Gen 5 and 7
  scale, Gen 6 doesn't), so it comes from the decomp unchanged. **Exp Share:** optional (a setting).
- **One difficulty.** **New Game+** raises the offsets, gives every boss a full team of 6 with
  competitive movesets and held items, and carries over the Pokédex, money and some Pokémon.

## The vision (in one paragraph)

A browser-based Pokémon game, hosted on **GitHub Pages**, covering **regions
1–7** (Kanto, Johto, Hoenn, Sinnoh, Unova, Kalos, Alola). You walk the real
maps in **3D** (DS/3DS-style), with a **button to toggle to 2D**, as **one
seamless world with zero transition/loading screens** between maps. It plays like
**Pokémon Platinum with the other regions bolted on** — the full Platinum
feature set, UI, and feel. Single-player first, done to the "exact Platinum"
bar above. **Then** it becomes multiplayer with additional features. We do not
move on to multiplayer, or even to region 2, until the current target looks
exactly right.

## Build order (do not reorder)

0. **The boot experience FIRST.** Before any overworld/battle work, the game's
   **loading screen and the New Game intro must be exact Platinum** — the DS
   boot/copyright screens (as a placeholder loading screen for now is fine, but
   styled exactly Platinum), the Platinum title sequence, and Professor Rowan's
   new-game intro (his narration, the Turtwig/Chimchar/Piplup era intro flow,
   name entry, gender select) — pixel- and flow-identical. This is the first
   thing the user sees, so it is the first thing we make exact.
1. **Prove each region's map pipeline on its starting town, one at a time.**
   Build a single starting town, get it looking *right* (3D solid at DS quality,
   the prominent always-available 2D toggle, exact Platinum feel), sign it off,
   then move to the next. This validates that each region's 3D-map extraction/
   rendering path is correct before we pour effort into full regions.
   1. **Twinleaf Town (Sinnoh)** — first. Get it looking right, then →
   2. **New Bark Town (Johto)** — this is the one that rendered wrong before
      (see-through buildings, sub-DS quality); getting it right here fixes the
      known 3D bug. Then →
   3. **Pallet Town (Kanto)** — then →
   4. (Hoenn starting town — Littleroot — once Omega Ruby 3D assets are pulled.)
2. **Then build out the first four regions in full**: Sinnoh, Johto, Kanto,
   Hoenn — each with the prominent 2D/3D toggle, exact Platinum UI, seamless
   world, USUM battles.
3. Then regions **5–7**: Unova, Kalos, Alola.
4. Only after single-player is exactly right: **multiplayer** + extra features.

**Do not build anything else until each stage is signed off.** As of this plan,
nothing is greenlit to build — this document is the agreed spec to build
*against* next.

---

## What we already have (assets & prior work to reuse)

All of the following lives in the **Pokemon-Game** repo (`knightdx91-alt/Pokemon-Game`)
and its sibling decomp repos in scope. This project pulls from them; it does not
re-derive them.

### 3D map assets & the 3D/2D toggle — already prototyped
- **`unleashed.html`** (Pokemon-Game) is a working proof-of-concept: a **three.js**
  3D overworld render of a Sinnoh/Johto map (New Bark) with a live **3D ⇄ 2.5D
  toggle** (`#b3d` / `#b2d` buttons), player billboard sprite, and a pre-baked
  `data/unleashed/newbark_2d.png` for the 2D view. `src/vendor/three.min.js` +
  `OrbitControls.js` are vendored. **This is the seed of the 3D/2D system** — the
  toggle the user asked for already exists here.
- **`platinum-ui.html`** — a Platinum two-screen (256×192) UI prototype
  ("Pokémon Unleashed — Platinum UI"), integer-scaled, Poketch-style bottom
  screen. Reference for the exact-UI layout work.
- **3D model pipeline (built & proven):** `tools/nitro_g3d.py` (from-spec Nitro
  G3D / BMD0/NSBMD decoder — game-agnostic), `tools/render_platinum_maps.py`
  (rasterizer + textured top-down bake). These decode DS map geometry + textures
  and already produced pixel-real Sinnoh renders and a pixel-real Unova (Nuvema)
  render using the **same unchanged rasterizer**.

### Map data — extracted and walkable
- **Sinnoh** (from `pret/pokeplatinum`): 533 maps, real per-map textured
  top-down renders, walkable + warp-connected. Pipeline: `extract_platinum_maps.py`
  → `generate_platinum_tileset.py` → `render_platinum_maps.py` →
  `extract_platinum_npcs.py` → `add_map_tilesets.py`. Region `sinnoh` wired into
  the engine.
- **Johto + Kanto** (from Pokémon Heart & Soul, GBA 2D): 420 maps, 419 layouts,
  107 tilesets, pixel-perfect. `tools/extract_hns_johto.py`. Region `johto`.
- **Hoenn** (pokeemerald, GBA 2D): extracted layouts present.
- **Unova** (Pokémon Black, blind-RE from ROM): zone table + textured render
  path solved (`tools/bw_common.py`, `extract_bw_maps.py`); real Nuvema render
  verified. Region `unova` wired, walkable.
- **The 3D DS map data we HAVE:** Sinnoh (Platinum), Johto+Kanto (HGSS via HnS
  is 2D, but HGSS ROM is available for true 3D), Unova (Black).

### The battle engine — Ultra Moon TRUE DECOMP (this is what we use)
Verified, numerically-checked C++ + data in `Pokemon-Game/decomp/`:
- **`decomp/src/pml/battle/`**: `DamageCalc.cpp`, `TypeAffinity.cpp`,
  `BattleAI.cpp`, `CatchRate.cpp`, `MoveEffects.cpp`, `BattlePokemon.h` — each
  with a passing `decomp/verify/verify_*.py`.
- **Core math:** stat calc, exp/level curves, shiny, hidden power, RNG (SFMT/WELL).
- **Data (complete, 807 species):** `data/pokemon/usum_*.json` — base stats,
  types, abilities, names, learnsets, evolutions, egg moves, TM compat, and
  **moves fully** (power/type/acc/pp/category/priority/effectId/status/
  statChanges/flags/weather). Plus `decomp/data/type_chart.json` (18×18 exact
  Gen-7) and `nature_table.json`.
- **Effect→sequence dispatch RESOLVED** (category dispatch in the `0x45a0`
  table; per-effect specifics are data-driven from `usum_moves.json`).
- **CoreParam** (encrypted mon blob) decompiled + validated; **save system**
  fully mapped (39/39 blocks named).

**DECIDED: use the USUM (Gen-7) engine as-is — "Gen-7 mechanics under a Platinum
skin."** The game *looks* exactly like Platinum, but the battle math/data is the
modern, already-verified Ultra Moon ruleset. This is the "updated stuff" and
avoids maintaining a second Gen-4 data fork. Consequences we accept:
- **Fairy type exists**, 807 species, modern move/ability/weather/terrain data.
  Physical/Special split is unchanged (Gen 4 already had it).
- **The only visible "tell":** the Platinum UI must now be able to display a
  **Fairy type** (Platinum never had one) — so we produce/extract a
  **Platinum-style Fairy type icon**. This is the single place the skin gets
  extended; it does not violate the sacred rule.
- Species beyond #493 and modern numbers can appear — fine and intended.

**Still to decide later (not blocking):** which **encounter tables** each Sinnoh
route uses — Platinum's original wild lists (authentic Sinnoh feel) vs. an
expanded modern pool. Sinnoh encounter data exists in `data/encounters/`.

### UI extraction — the "exact Platinum" pipeline (in progress)
- **`tools/extract_platinum_ui.py`** — exact DS 2D UI decoder (NCLR/NCGR/NSCR).
- Extracted **exact Platinum party-screen assets** from the ROM
  (`src/assets/platinum/party_menu/`, `bag/`, `summary/`) with a **pixel-diff
  verification loop** against real captured frames. This is the template for
  *every* menu: extract real NARC assets → composite by the game's own layout →
  pixel-diff vs ground truth → repeat until diff == 0.
- Ground-truth capture exists via the emulator (`emulator.html` DS touch works;
  Frame→Shot→Repo captures the real bottom screen).

### Seamless world — ZERO transition screens (non-negotiable, already built)
**Hard requirement:** every overworld map connects seamlessly. **No black
screens, no "loading", no transition wipes** when crossing between maps — you
just keep walking and the next area is already there. This is second only to the
sacred Platinum-look rule.

Already implemented in `Pokemon-Game` (`src/main.js` + `src/engine/map.js`),
port it into this repo:
- `seamlessConnectionStep()` (GBA-style edge connections) and
  `seamlessMatrixStep()` (DS matrix seams) **prefetch neighbor maps** and step
  the player across the seam by shifting into the new map's local frame
  **mid-walk**, so the walk interpolation continues with no black screen.
  `switchToNeighbor()` / `switchToMap()` do the frame swap.
- The async `transitionToConnection()` / `transitionToMatrix()` exist ONLY as a
  fallback for the first few frames before prefetch completes — the goal is that
  prefetch always wins so the fallback never shows.

**Extension work (not invention):**
- Widen prefetch from immediate neighbors to a **ring** (keep the player's chunk
  + all chunks within N tiles loaded) so fast movement never outruns prefetch.
- **Regions connect via land bridges / sea routes authored as normal connected
  maps** — "walk from Sinnoh to Johto" is just more chunks streaming in, no
  special-casing, no region-select screen.
- **Interiors** (buildings, caves) may stay as discrete door-fade loads — that's
  fine and matches the real games; only the **overworld must be seamless**.
- Keep movement **tile-locked and state serializable** so it ports cleanly to the
  later multiplayer server.

*(Full prior write-up: `Pokemon-Game/docs/OPEN_WORLD_PLAN.md` — an "OSRS but
Pokémon" seamless 7-region world; multiplayer is its final phase, matching our
build order.)*

### Ground-truth capture — how "exact" is ENFORCED (the emulator bin-dump pipeline)
This is the backbone of the sacred rule. We do not eyeball fidelity; we measure
it against the live game. Built in `Pokemon-Game` (`emulator.html` +
`emulator-debug.js`, builds 55→63; `docs/DS_HEAP_REGIONS.md`):
- A DS screen is composited from **three memory layers**: **palette RAM**
  (colors), **VRAM** (BG tilemaps + tile gfx), **OAM** (sprite cells). A frame
  PNG alone can't be rebuilt exactly — we need those layers.
- **SOLVED:** all three are contiguous fields of one desmume2015 `MMU_struct` in
  the Emscripten heap. Live-anchor the **palette** by color-signature scan, then
  `VRAM = palette+0x800` (len 0xA4000), `OAM = palette+0xC4800` (len 0x800).
  Verified byte-exact against a full 184 MB Platinum heap dump.
- **`⛁ Drive` button** (build 62): a full heap dump exceeds GitHub's 100 MB cap,
  so it resumable-uploads to the user's Google Drive; we pull it and map all DS
  regions offline in one pass.
- **The verification loop for every screen:** open the real Platinum screen in
  the emulator → auto-capture dumps frame + palette + VRAM + OAM (same seq #) →
  reconstruct the screen from the game's own layers/NARC assets → **pixel-diff
  vs the captured frame → fix → repeat until diff == 0.** This is the only
  acceptable definition of "exact." Already proven on the party screen.

### Other reference implementations to mine (look, don't merge)
- **`crater.html` + `src/crater/`** — a full turn-based battle/catch/party/box/
  dex/gym engine (DOM), engine-agnostic modules reusable for battle logic.
- **`game.html` + `src/engine/`** — the walkable overworld engine (`GameMap`,
  `GameRenderer`, `GameCamera`, `GameInput`), `game.html?map=X&region=Y` loads
  all four extracted regions today. This is the movement/collision/warp base.
- **`unleashed.html`** — the 3D path (above).

---

## Architecture direction (proposed — to confirm before building)

- **Host:** GitHub Pages, plain HTML/CSS/JS, no build system (matches Pokemon-Game
  conventions). three.js vendored for the 3D view.
- **World:** two renderers over one shared game state:
  - **3D:** three.js scene built from the DS NSBMD map models (via `nitro_g3d.py`
    export → glTF/JSON mesh) + billboard sprites, bounded/snap camera (the DS
    games use a fixed-ish camera; free orbit exposes un-textured back faces).
  - **2D:** the pre-baked top-down textured PNG per map (already produced by
    `render_platinum_maps.py`) drawn on canvas — exactly the `unleashed.html`
    toggle model, scaled to every Sinnoh map.
  - **The 2D/3D toggle is a PROMINENT, first-class, always-available control**
    (not buried in a menu) — the player can flip back and forth freely at any
    time during overworld play, instantly, staying on the exact same tile with
    the same game state. Both renderers share one collision/warp/NPC/state model,
    so nothing changes but the visuals. This is a headline feature, treat it as
    such in the UI. (Prototyped as the `#b3d`/`#b2d` toggle in `unleashed.html`.)
- **UI layer:** a faithful **two-screen 256×192** Platinum shell (top = overworld,
  bottom = Poketch/menus), integer-scaled, using **only ROM-extracted assets**
  and the exact Platinum font. Every menu built via the extract→composite→
  pixel-diff loop.
- **Battle:** the USUM-decomp engine architecture, fed Gen-4 data (pending the
  Gen-4-vs-Gen-7 decision above), rendered in the exact Platinum battle UI.
- **Save:** localStorage for single-player now; design the save schema so it can
  sync to a server later (multiplayer prep).

## Decisions locked

- **Repo home:** `knightdx91-alt/Pokemon-RPG`, branch `main`. All game code AND
  any assets we end up using live here. (Shared extraction tools/decomp can be
  copied/vendored in from Pokemon-Game as needed.)
- **Battle engine:** USUM (Gen-7) as-is — Gen-7 mechanics under a Platinum skin
  (see above). Add a Platinum-style Fairy type icon.

## Controls & layout (DraStic-style, orientation-aware) — ⚠️ SUPERSEDED by "ONE SCREEN" above

An **orientation toggle** lets the player swap between the **4 orientations**
(portrait, reverse-portrait, landscape, reverse-landscape). The layout changes
per orientation — model it on **DraStic's** DS layouts:

- **Portrait / reverse-portrait → dual screens, just like Platinum.** Both DS
  screens shown (top render screen + bottom touch screen, stacked, DraStic
  style), **plus on-screen GBA-style buttons** below/around them. Those buttons
  should be **styled like DraStic's** (not the current EE/GBA look) — DraStic's
  translucent d-pad + face-button aesthetic.
- **Landscape / reverse-landscape → SINGLE screen** (one screen only, NOT dual —
  dual screen is portrait-only) with **regular GBA-style buttons** overlaying the
  world, like the current RPG controls. The bottom/touch-screen content (menus,
  Poketch) is surfaced another way in this mode (e.g. as an overlay), since only
  one screen is shown.
- **Screen-nudge buttons (port from `emulator.html`):** the ▲ / ▼ / ⌖ move-up /
  move-down / reset controls (`.emu-nudge` → `nudgeGame(±16)`) that shift the
  game screen vertically so the player can position it comfortably behind the
  controls. Bring this exact feature over.

The repo already has an orientation system to build on (`src/ui/layout.js` in
Pokemon-Game: real `transform: rotate()` on `<body>` for all 4 orientations,
plus a controls-opacity slider in landscape) and an on-screen controls layer
(`src/ui/controls.js`). Extend these: add the dual-screen Platinum layout for
portrait modes, restyle the buttons to DraStic's look, and add the nudge buttons.

## Open decisions to settle before the relevant stage (not blocking Sinnoh start)

1. **3D fidelity target for movement/camera:** fixed DS camera angle vs. a small
   set of snap angles. (Free orbit is ruled out — DS assets have low-detail back
   faces.)
2. **Sinnoh encounter tables:** authentic Platinum wild lists vs. expanded modern
   pool (only matters once wild encounters are wired).
3. **Omega Ruby (Hoenn 3D):** user still needs to back up the ROM to Drive.
   Sinnoh/Johto/Kanto 3D assets are already obtainable; Hoenn 3D waits on that.

## Known issues to fix (carried over from prototypes)

### 3D building rendering — see-through faces + sub-DS quality (New Bark, Johto)
Observed in the 3D prototype: New Bark Town buildings rendered wrong — **parts
were see-through even from the front**, and overall quality looked **worse than
the real DS**. Root-cause candidates to work through (in likely order):
- **Transparency / alpha handling:** the prototype materials use
  `transparent:true` + `alphaTest` + `depthWrite:false` on some meshes. Wrong
  alphaTest or a texture whose transparent color key is mis-detected will punch
  holes in solid walls. Fix: only building **billboard/foliage** planes should be
  alpha-tested; solid building geometry must be **opaque with depth-write on**.
- **Backface culling / winding:** everything was forced `THREE.DoubleSide`. DS
  models rely on correct per-polygon culling; double-siding some faces + wrong
  draw order makes interior/back polys show through the front. Respect the
  model's real face-culling flags from the NSBMD material instead of blanket
  double-siding.
- **Depth sorting:** disabling `depthWrite` on opaque meshes lets far faces paint
  over near ones — the classic "see-through from the front." Keep real depth
  buffering for solid geometry.
- **Quality gap vs DS:** likely (a) texture filtering/wrap not matching the DS
  (DS uses nearest + specific S/T wrap+flip per material — must read the NSBMD
  tex params, not assume), (b) missing DS toon/vertex lighting, (c) low bake/
  render resolution. Match the DS material params from `nitro_g3d.py` output.
- **Correct reference:** the Nuvema Town (Unova) render came out **pixel-real**
  through the same rasterizer, so the pipeline is capable — New Bark's breakage
  is a per-model material/culling handling gap, not a fundamental limitation.

## Milestones (in build order)

- [ ] **Boot + New Game are exact Platinum FIRST** — loading screen, title
      sequence, Prof. Rowan intro, name/gender entry, flow into the world.
- [ ] **Twinleaf Town (Sinnoh)** looks right — 3D solid at DS quality, prominent
      2D/3D toggle flips freely mid-play with no state loss, exact Platinum feel.
      Sign off before moving on.
- [ ] **New Bark Town (Johto)** looks right — fixes the see-through / sub-DS
      quality bug. Sign off.
- [ ] **Pallet Town (Kanto)** looks right. Sign off.
- [ ] Only then: walk a full Sinnoh region seamlessly (no transition screens).
- [ ] 2D/3D toggle button flips the same map, same position, instantly.
- [ ] Cross every Sinnoh map boundary with **zero transition/loading screens** —
      walk continues uninterrupted (seamless prefetch, no black frames).
- [ ] Exact Platinum overworld HUD + start menu + every sub-menu, pixel-diff clean.
- [ ] A wild encounter triggers the exact Platinum battle screen; a full battle
      resolves correctly on the decomp engine with Gen-4 data.
- [ ] Poketch, Bag, Party, Summary, PC Boxes, Pokédex, save — all exact.
- [ ] Deployed and playable on GitHub Pages.

Sign-off on this list (and it looking *exactly* like Platinum) is required before
starting region 2.

---

*This plan captures the vision as stated. Nothing here is built yet; building
begins only after the open decisions above are settled.*
