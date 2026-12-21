# CLAUDE.md — Pokémon RPG

Guidance for Claude Code working in this repo. Read `GAME_PLAN.md` first — it is
the agreed vision and must not be re-litigated.

## Repo rules
- **Work on `main` only. No PRs, no feature branches. Push directly to `main`.**
- This repo (`knightdx91-alt/Pokemon-RPG`) is the home for the game code AND any
  assets we use.
- **Superseded 30 Nov 2026: a native Android APK built in Godot 4. Auto-updates like the
  Website-Business apps and uses the same signing key and Cloudflare keys.** See the "Decisions of
  30 Nov 2026" section at the top of GAME_PLAN.md. (It was originally GitHub Pages with plain HTML/JS.)

## The vision in one line (full detail in GAME_PLAN.md)
A browser Pokémon game, regions 1–7, **3D with a prominent always-available 2D
toggle**, **one seamless world with ZERO transition screens**, that looks and
acts **EXACTLY like Pokémon Platinum** (the sacred, non-negotiable rule). (SUPERSEDED 1 Dec 2026 by the owner: everything in
Scarlet / Violet's style, menus included, single screen as Scarlet does it; see the top of GAME_PLAN.md.)
Single-player exact first; multiplayer last. Uses the verified **USUM (Gen-7)
battle engine** from `Pokemon-Game/decomp/` ("Gen-7 mechanics under a Platinum
skin"). (SUPERSEDED 1 Dec 2026: Scarlet / Violet rules + Ultra Moon data for the Pokémon Scarlet lacks, every move kept; see the
top of GAME_PLAN.md.) (SUPERSEDED 30 Nov 2026: ONE screen like Brilliant Diamond, bottom-screen features as overlays; see GAME_PLAN.md.) Old: DraStic-style controls: dual screens in portrait/reverse-portrait,
single screen + GBA buttons in landscape/reverse-landscape, plus screen-nudge
(up/down/reset) buttons ported from `Pokemon-Game/emulator.html`.

## Build order (do not reorder)
0. **Exact-Platinum boot + New Game intro FIRST** (loading screen, title
   sequence, Prof. Rowan intro, name/gender entry).
1. **Prove each region's map pipeline on its starting town, one at a time, with
   sign-off between each:** Twinleaf (Sinnoh) → New Bark (Johto, the one that
   rendered wrong before) → Pallet (Kanto) → Littleroot (Hoenn, needs Omega
   Ruby 3D assets).
2. Full first four regions. 3. Regions 5–7. 4. Multiplayer.

## ✅ BLOCKER RESOLVED (2026-07-04)
**Drive egress now works** in this session — the Platinum ROM (US, gamecode
**CPUE**, 128 MB) downloads fine:
```
curl -sSL "https://drive.usercontent.google.com/download?id=17pbLDu1VxBpO9Jf3AbWO9ZEH9O1ecVcc&export=download&confirm=t" -o /tmp/pokemon-platinum.nds
# verified: header "POKEMON PL", bytes 12-16 == "CPUE", size == 134217728
```
**But we didn't need to extract from the ROM for the boot art.** The
`pokeplatinum` decomp (cloned at `/home/user/pokeplatinum`) already ships the
EXACT decoded title/intro assets in `res/graphics/title_screen/` — `logo.png`,
`copyright.png`, `gf_presents.png` (all ground truth), plus the Giratina 3D
models (`giratina*.nsbmd/.nsbca`) and the intro NARCs in
`res/prebuilt/demo/{title,intro}/`. The boot flow/order is `titledemo.order`;
the PRESS START string is `res/text/title_screen.json`. Prefer these decoded
assets over re-extracting the ROM. (ROM stays ephemeral in /tmp — never commit
ROM bytes.)

## ⛔ EXACT-GRAPHICS RULE (learned the hard way — 2026-07-04)
**Graphics/UI must be reconstructed from ground truth and pixel-verified —
NEVER hand-cropped, recoloured, repositioned, or eyeballed.** (Timing/behaviour
code may be approximated; graphics may not.) An earlier pass violated this:
it cropped `gf_presents` by eye, blacked out "artifacts" in `copyright`, guessed
the title red, invented the "GAME FREAK presents." centering, and put the logo
on the wrong screen. All wrong. The correct method:

- The decomp ships the exact tile sheet (`*.png`), palette (`*.pal`/NCLR) and,
  crucially, the **`*.NSCR` tilemap** that says exactly which 8×8 tile (index +
  H/V flip + palette bank) goes at each screen cell. Reconstruct each frame by
  placing tiles per the NSCR and applying the BG scroll from
  `src/applications/title_screen.c`. This is deterministic and exact.
- `tools/reconstruct_title.py` does this. Re-run it to regenerate boot frames.
- **Verify** against the emulator heap dump (pixel-diff → 0). The user's dump is
  in Drive: `...heap_2026-07-04T10-10-22-380Z.bin` (id
  `1DidqjHrvqf4H1dm1dnuVXlW26Vl36pbd`, 193,331,200 bytes — the emulator's whole
  process heap; DS palette/VRAM/OAM live inside it). `curl` it to /tmp (egress
  works); the MCP download would base64 it into context.

### Ground-truth title architecture (from title_screen.c) — CORRECTED 30 Nov 2026
GXLayers_SwapDisplay with whichScreenIs3D = SUB -> GX_DISP_SELECT_SUB_MAIN, so:
- TOP screen = SUB engine: logo (BG2), top border (BG3), border 2 (BG1, blended 10/10 over BG3),
  PRESS START (BG0). Logo scroll Y=1 only in the Start-pressed blur effect.
- BOTTOM screen = MAIN engine: 3D Giratina (BG0) + the "Developed by GAME FREAK inc." line (BG1, the
  decomp's gf_presents assets) + bottom border (BG3).
- **Done in the Godot app (v0.2.0):** `tools/compose_title.py` composes every layer exactly (top, PRESS
  START, blur, bottom); the title scene shows both screens stacked with the decomp's timings. Godot's
  render pixel-diffs to 0 against the composed layers. Not yet diffed against a real DS capture.

## ✅ Step 0 — exact frames reconstructed
`index.html`/`styles.css`/`src/boot.js` show the opening on a DS dual-screen
stack: **GAME FREAK → copyright → title (logo on the BOTTOM screen)**. All three
frames are whole 256×192 images produced by `tools/reconstruct_title.py` —
exact, not approximated. The title top screen is left BLANK on purpose (Giratina
3D not ported yet — not faked), and PRESS START is intentionally absent (pending
exact extraction from the title NARC/font — not faked).

**Remaining step-0 work (all from ground truth, never approximated):**
1. Pixel-diff the reconstructed frames vs the heap dump until diff==0.
2. Port the animated 3D Giratina (`giratina*.nsbmd/.nsbca`) for the title top.
3. Extract the exact PRESS START graphic from the title NARC / message font.
4. Port the title_screen.c state machine for exact frame counts/scroll/fades.
5. Prof. Rowan's new-game intro — reconstruct the exact message box (NCLR/NCGR/
   NSCR), the real font (`res/fonts/font_message.*` + charmap
   `tools/msgenc/charmap.txt`), the exact naming_screen + gender select, driving
   the unaltered dialogue in `res/text/rowan_intro.json`.

## Assets & tools to reuse (in the sibling `Pokemon-Game` repo, cloned at /home/user/Pokemon-Game)
- **USUM battle engine + data:** `decomp/src/pml/battle/*`, `decomp/data/*`,
  `data/pokemon/usum_*.json` (807 species, moves/learnsets/evos/etc., verified).
- **3D map pipeline:** `tools/nitro_g3d.py` (NSBMD/BMD0 decoder), 
  `tools/render_platinum_maps.py` (rasterizer). Sinnoh maps already extracted.
- **3D/2D toggle prototype:** `unleashed.html` (three.js `#b3d`/`#b2d`).
- **Exact-UI pipeline:** `tools/extract_platinum_ui.py`; already-extracted exact
  assets in `src/assets/platinum/` (party_menu, bag, summary).
- **Ground-truth capture (fidelity enforcement):** `emulator.html` +
  `emulator-debug.js` heap-dump of palette/VRAM/OAM (`docs/DS_HEAP_REGIONS.md`)
  → reconstruct → pixel-diff until diff==0. This is how "exact" is proven.
- **Seamless world:** `src/main.js` `seamlessConnectionStep()`/`seamlessMatrixStep()`
  + `src/engine/map.js` `switchToNeighbor()`/`switchToMap()`.
- **Orientation/controls:** `src/ui/layout.js` (4 orientations via body rotate),
  `src/ui/controls.js`; screen-nudge `.emu-nudge`/`nudgeGame()` in `emulator.html`.

## What's built
- `tools/reconstruct_title.py` — deterministic NSCR→256×192 frame reconstructor.
- `assets/boot/` — exact reconstructed frames (gf_presents, copyright, logo).
- `index.html` / `styles.css` / `src/boot.js` — opening/title display.
- `GAME_PLAN.md` + `README.md` + this file.

DS screen facts: each screen is **256×192**.

## 📱 The Android app (Godot 4.5) — build & release (since 30 Nov 2026)
- Project: `game/` (Godot 4.5.1, Mobile renderer). Start screen `scenes/main.tscn` + `scripts/main.gd` is a
  placeholder until the Platinum boot is ported. Autoloads: `Version` (`scripts/version.gd`), `Updater`
  (`scripts/updater.gd`).
- **Release = `tools/build_android.sh --bump`** (every release raises the version, or phones see no update).
  It restores the signing key if missing, writes the version from `game/version.cfg` into `version.gd` and
  the export preset, exports a signed arm64 APK to `build/`, uploads it and then `version.json` to R2.
- **Same keys as the Website-Business apps:** signed with `website-business.jks` (restored from R2
  `website-business-sites/_keys/android-signing.tar` by Website-Business's `android/signing-key.sh` into
  `~/.website-business-keys`; never committed, never regenerated). Cert SHA-256 `68:E9:18:B2:…:F1:23:BC:BE`.
  Uploads use the env `CLOUDFLARE_API_TOKEN` / `CLOUDFLARE_ACCOUNT_ID`.
- **Hosting:** public R2 bucket `wayfarers-road`, https://pub-dfcaaedee0214c4c9d3110a38de815f8.r2.dev
  (`wayfarers-road.apk`, `version.json`). Package `com.knightdx91.wayfarersroad`.
- **Updates verified on the owner's Fold 8 (30 Nov 2026):** 0.1.2 → 0.1.3 in-game update worked end to end.
- **Updates in the game:** check at launch, every 15 min while open, on resume (≥5 min apart) → "Update
  available" → download into `user://` → Godot's FileProvider opens Android's installer. Not yet: the
  check + notification while the game is closed (needs an Android plugin, like the business app's WorkManager).
- **Session setup (tools live outside the repo):** Godot 4.5.1 at `~/tools/godot` + export templates in
  `~/.local/share/godot/export_templates/4.5.1.stable/` (from the godotengine GitHub release), Android SDK at
  `~/tools/android-sdk` (cmdline-tools → `platform-tools`, `build-tools;35.0.1`, `platforms;android-35`).
- Gotchas: Android export needs `textures/vram_compression/import_etc2_astc=true` and a (throwaway) debug
  keystore in the editor settings even for release builds, or the export fails with a blank
  "configuration errors" message.
- The install permission is NOT in Godot's permission list: it goes in
  `permissions/custom_permissions=PackedStringArray("android.permission.REQUEST_INSTALL_PACKAGES")`. Without
  it (0.1.0 / 0.1.1) the download finishes and Android's installer silently refuses to open. Check with
  `aapt2 dump permissions build/wayfarers-road.apk`.
- Screenshot a scene here: `xvfb-run -a ~/tools/godot --rendering-driver opengl3 --path game -s <script>.gd`
  (a SceneTree script that instantiates the scene and saves `get_viewport().get_texture().get_image()`).

## ⚠️ Boot-frame finding (30 Nov 2026, from title_screen.c `TitleScreen_Load2DGfx`)
The decomp's `gf_presents.*` assets are loaded into the title's **copyright layer** (main BG1, bottom
screen), not shown as a separate "GAME FREAK presents" boot frame. The web boot slice's frame order and
labels (gf_presents → copyright → title) are therefore unverified and probably wrong. The real title is:
top = logo (sub BG2) + borders (sub BG3) + grayscale logo (sub BG1, from op_demo NARC members 12-14) +
PRESS START (sub BG0, text bank TEXT_BANK_TITLE_SCREEN through the font); bottom = Giratina 3D (main BG0)
+ border (main BG3) + the gf_presents/copyright layer (main BG1). The intro before it is a 267-frame
Giratina portal animation, two white flashes, a white fade, a 48-frame fade-in, a 60-frame camera move,
then the top screen fades in from white. Decomp sparse-cloned at /home/user/pokeplatinum
(`git clone --depth 1 --filter=blob:none --sparse https://github.com/pret/pokeplatinum`; codeload 403s,
git works).

## 🐉 Title 3D (Giratina) — started 30 Nov 2026
- Models + animations converted with **apicula** (github.com/scurest/apicula, 0BSD; built from source at
  `~/tools/apicula`, `cargo build --release`): `apicula convert giratina.nsbmd giratina.nsbca giratina.nsbta -o <dir> -f glb`
  (each model with its own files; it can't read `.nsbma` material-colour animations). Output in `game/assets/title3d/`.
- `scripts/giratina_view.gd`: 256x192 transparent SubViewport, title camera/hover numbers from title_screen.c, layered
  between the bottom screen's BG3 and BG1. Apicula exports unlit materials, so the DS lighting isn't applied yet.
- Owner's pick: the opening plays the DS bottom screen full screen (portal + face via `scripts/intro_view.gd`, then
  Giratina), switching to the logo screen at frame 480 (the DS's top-screen fade from white). Tap / A / Start skips.
  Timeline + camera maths are documented in title.gd / intro_view.gd. Face fade = `scripts/face_alpha.gd` (alpha table
  read from giratina_face.nsbma by hand). The dark column above the portal ring is in the model (checked: not far-clip,
  not blend order). DS look (v0.3.1): `shaders/ds_lit.gdshader` (+ `_blend`, shared `.gdshaderinc`) does the NitroSDK per-vertex
  lighting with the NSBMD's own diffuse/ambient/emission/light mask (`tools/ds_materials.py` -> materials.json), DS
  texture modulation, alpha-0 cut, 5-bit vertex / 6-bit output colour; `scripts/ds_look.gd` swaps materials and
  drives lights + texture SRT animations (`tools/ds_texanim.py` -> texanims.json; apicula drops these). Per the
  decomp's values Giratina/portal/face are lit to full brightness (ambient 1.0 or light 1 at 31/31), so shading is
  subtle by design. Still Godot's rasterizer (edges), and specular isn't implemented (0 on all title materials).
- ⚠️ Taps (0.4.2 fix): Godot 4 GUI Controls with the default mouse filter swallow InputEventScreenTouch before
  `_unhandled_input`, so the title's full-screen layers ate every tap in 0.4.0/0.4.1. Rule: picture layers
  (DsScreen, TextureRects, ColorRects, message boxes) get `MOUSE_FILTER_IGNORE`, and scenes that act on "a tap
  anywhere" read it in `_input` (title.gd; skips while the update pop-up is open). Test taps with
  `Input.parse_input_event(InputEventScreenTouch…)` in an xvfb SceneTree script before publishing.

## ▶ NEXT: Prof. Rowan's New Game intro (research notes, 30 Nov 2026)
- Code: `src/applications/rowan_intro/rowan_intro_app.c` (3,003 lines) + `tv_app.c`; text `res/text/rowan_intro.json`
  (45 messages, unaltered); graphics in the intro NARC (`res/prebuilt/demo/intro/`, needs NARC/NCGR decoding);
  naming screen `res/graphics/naming_screen/` + its own app; main menu `src/main_menu/main_menu.c` comes first.
- Build order: (1) Platinum message box + FONT_MESSAGE text printer (every later dialogue needs it),
  (2) main menu, (3) the intro scenes, (4) naming screen + gender + rival name.
- Message box facts: frame = `res/graphics/windows/message_box_00.png` (6x3 tiles = 18 tiles, frame style 0),
  drawn by `DrawMessageBoxFrame` (render_window.c:278) around the window; the intro's text window is BG main 0,
  tilemap (2, 19), 27x4 tiles, palette 6 (screen_indicators palette: fill colour 15 = white, text fg 1 =
  (82,82,90), shadow 2 = (164,164,172)), frame palette 4. Scroll cursor = `scroll_cursor.png` blitted over frame
  tiles 10/11 (render_window.c:361). Text speeds: frame delay 8 / 4 / 1 (slow / normal / fast; default normal).
  Glyphs: `res/fonts/font_message.png` 16x16 cells (index = charcode - 1, `tools/msgenc/charmap.txt`), widths in
  `font_message.json`; pixel 1 = letter, 2 = shadow.
- **Owner's call (30 Nov 2026): remove Control Info.** The intro's info menu offers only ADVENTURE INFO and NO INFO
  NEEDED (drop RowanIntro_Text_ControlInfo0-3, ControlInfoDsIcon, ControlInfoUnderstood, ControlInfoUseTouchscreen and
  the CONTROL INFO choice); every other line stays word for word.

## 💬 Message box + text printer (v0.4.4)
- `tools/compose_msgbox.py` rebuilds frame style 0, the ▼ arrow's 3 frames and FONT_MESSAGE (fg/shadow colours) from the
  decomp into `game/assets/msgbox/`; `game/scripts/message_box.gd` (class MessageBox) prints like RenderText:
  `\n` new line, `\r` wait + clear (CHAR_CONTROL_CLEAR 0x25BC), `\f` wait + scroll 16 px at 4 px/frame (0x25BD; fixed in 0.4.6, they were swapped); one char every `speed` frames (normal 4);
  a new tap prints the next char and sets speedUp, holding then prints a char a frame; arrow bobs {0,1,2,1} every 9
  frames at tiles (30..31, 21..22). Not yet: colour codes, {STRVAR} placeholders, sounds, frame styles 1-19.
- ⚠️ New `class_name` scripts need `godot --headless --path game --import` before they resolve; the build's script
  check now loads EVERY scene in game/scenes, not just the title (a hang in an xvfb screenshot = a script error).

## 📋 Main menu (v0.4.5)
- `tools/compose_mainmenu.py` rebuilds the option frames (standard_system unfocused / standard_field focused, both on the
  standard_system palette; colour 1 of the unfocused palette = GX_RGB(26,26,26); colour 6 of the focused one cycles through
  sFocusedOptionBorderColors every frame, drawn as a white mask layer modulated per frame) and FONT_SYSTEM (font.NCLR =
  font_special_chars.png's palette) into `game/assets/mainmenu/`. `game/scripts/main_menu.gd`: windows at tile x 3, 26 wide,
  CONTINUE 10 tiles (PLAYER / TIME / BADGES / POKéDEX, red for a girl, blue for a boy), NEW GAME 2; fade 6 frames.
- Title Start -> main menu -> (NEW GAME / CONTINUE) controls test until Rowan's intro / the overworld exist.
- Port choices: the menu shows even without a save (Platinum skips it); Mystery Gift / Ranger / GBA / Wii / WFC left out;
  NEW GAME over a save shows the warning, rewritten for one save. Save file read: `user://save.json` (name, gender,
  play_seconds, badges, pokedex_obtained, pokedex_seen) until the real save system exists.

## 🎓 Rowan's intro, part 1 (v0.4.6)
- `tools/nitro2d.py` (NCGR / NCLR / NSCR decoders + tilemap renderer for the decomp's prebuilt NARCs) and
  `tools/compose_intro.py` -> `game/assets/intro/` (room, info window, Rowan, boy / girl run frames + their 6/16 dimmed
  blends, Barry, the choice-box frame), all from `res/prebuilt/demo/intro/intro.narc` (member map in the script).
- `game/scripts/rowan_intro.gd`: the opening through the boy / girl confirmation, with the text-plan changes (Control
  Info removed, LiveAlongside with Rowan alone); `ds_font.gd` (FONT_SYSTEM into an Image), `choice_box.gd` (Platinum's
  list window, tap an entry). Main menu NEW GAME -> intro -> controls test (gender saved in user://intro.json).
- NEXT: the quiz + three partners + Poké Ball (after "about yourself"), naming screen, friend's name, send-off, shrink.
- Testing taps in xvfb: set `Input.emulate_mouse_from_touch = false` in the SceneTree script, or each simulated touch
  also arrives as a mouse click (desktop has no touchscreen) and counts twice.

## 🐉 Pokémon = Ultra Moon 3D models (owner's pick, 30 Nov 2026) + the partner quiz (v0.5.0)
- `tools/usum_models.py`: Ultra Moon romfs a/0/9/4 (unpack the ROM from Drive with Pokemon-Game's `tools/3ds_decomp.py`
  into /tmp, never commit it) -> per species/form `<dex>_<form>[s].glb` + `.json`. From-spec port of SPICA's GFL2 readers
  (The Unlicense): GFModel, bones (SPICA euler order = q_z*q_y*q_x), PICA command lists -> vertex layout (shorts/floats
  2-byte aligned), GFTexture + PICA decoder (texture row 0 = v 0 in both GL and glTF: do NOT flip V), GFMotion (Hermite
  keys, axis-angle when flags bit 31 = 0) baked to glTF animations at 30 fps. The sidecar JSON carries what glTF can't:
  per-material UV transform per frame (eyes/mouths are atlases chosen by UV animation), mesh visibility tracks, which
  materials use sphere/cube env mapping. Godot has no mirrored-repeat for 3D, so mirror-wrapped textures are baked as
  double-size images and the UV factors halved. Colour-masked (stencil-only) meshes are skipped; blend factors
  SrcAlpha/OneMinusSrcAlpha -> BLEND, alpha test -> MASK. Species table: member 0000, 4 bytes per species (u16 first
  model entry, u8 forms, u8 flags); entry m = members 1+9m..9+9m (model pack, textures, shiny textures, extra, motion
  packs at +4..+6 (+4 = battle), ...). Mesh names / bone root names carry an internal pm number, not the dex number.
- 3DS shading (v0.4.14): the sidecar's `pica` block per material = the 6 TexEnv stages + buffer (GFShader entries in
  model pack 2 / 3), GF's constant assignment + 6 constants, material colours, up to 3 texture units (UV set from the
  vertex-shader float uniform 0, transform, wrap, sphere map), the bump unit, reflection LUTs (LUT0/1/2 = R/G/B,
  register fields 24/20/16; `luts` holds the tables), alpha test, blend, cull, stencil (0x105 / 0x106), depth (0x107),
  layer + priority. `scripts/pica_material.gd` (PicaMaterial) writes one Godot shader per combiner setup: Citra's
  TexEnv rules, everything in the transparent pass ordered by layer * 16 + priority (GF draws its stencil shells first,
  e.g. Gastly's gas), Godot 4.5 `stencil_mode`. Two engine-driven inputs aren't in the files; since 0.4.16 both are FITTED to the real game's renders
  (pokemondb.net USUM model images: Pyukumuku, Lapras, Eevee, Pikachu, Mimikyu; main-colour error ~10/255): specular1
  (GF's bytes are flags) -> reflection LUTs at full strength for R (edge mask) and B (facing ramp), half for G (sheen;
  full = ~15% too bright); the combiners' "primary colour" alpha (GF's vertex shader output) = 0 (raw vertex alpha
  turned Lapras white; 0.4.14's rim guess gave Pyukumuku's spikes a glow the game doesn't have). Raw bytes in, ALBEDO = raw
  result: this pipeline does no linear conversion on the way out (a sRGB->linear step made everything muddy).
  GF's bump ("Nor") textures are MODEL-space normals with grey (no data) between islands, not tangent-space (0.4.15:
  read as tangent-space they blotched Mimikyu); PokemonModel copies rest normals into CUSTOM0 so the shader can turn
  the texel by the skinning rotation. Not yet: outlines (GF's edge pass), the real vertex-shader programs.
- Delivery: models live in R2 `wayfarers-road/models/v2/` (public), downloaded on demand by `scripts/model_cache.gd`
  (autoload ModelCache, cache user://models/v2/; raise `VERSION` whenever converted files change, older caches are
  deleted at start). Uploaded: the 348 partner-eligible species, normal + shiny.
- `scripts/pokemon_model.gd` (PokemonModel: runtime glTF load, motion, UV + visibility tracks, env shader
  `shaders/pokemon_env.gdshader`, posed bounds), `scripts/pokemon_stage.gd` (3D layer inside a DsScreen at 4x res).
- Partner quiz: `game/data/partner_eligible.json` (348), `partner_tags.json` (+ notes for owner review),
  `partner_quiz.json` (24 questions, 12 from the text plan word for word + 12 new; `tools/measure_quiz_text.py` checks
  widths), `scripts/partner_quiz.gd`. Intro: quiz after "tell me about yourself" -> three Pokémon (two top temperament,
  one second, different primary types, one OTHERS re-roll) -> confirm -> Platinum's Poké Ball screen (was the lower
  screen; tools/compose_intro.py builds ball + button frames) -> flashes -> partner hops out -> Rowan's new lines ->
  "Now, a little more about you." -> boy / girl. Shiny partner 1/4096.

## ⌨️ Naming screen (v0.4.9)
- `tools/compose_naming.py` -> `game/assets/naming/`: bg, the three letter pages (sheet NSCR + the keyboard window drawn
  as NamingScreen_InitializeCharsGraphics does; character rows parsed from naming_screen.c's sCharCodes* tables and the
  CHAR_* enum), every sprite sequence used (via `tools/ncer.py`, a decoder for the decomp's *_cell.json / *_anim.json).
  Port change (owner's touch rule): the "(B) BUTTON" / "START" labels above BACK / OK are filled with their strip colour.
- `game/scripts/naming_screen.gd` (class NamingScreen): the phone's own keyboard types (owner: the game keyboard is NOT shown,
  only the name bar + OK; Platinum's letters appear only with a controller); the prompt moves from the DS top-screen message
  box into the name bar. Tap keys / tabs / BACK / OK; arrows + A / B show the red cursor. start(prompt, icon seq, max)
  then await `finished`, close().
- Intro now: gender -> "Tell me, what is your name?" -> naming -> confirm -> Rowan "So, you're..." -> Barry, friend name
  list (New name! / Barry / Nolan / Roy / Gavin) -> confirm -> Rowan's send-off -> controls test (intro.json has
  gender, name, rival, partner, shiny).

## 📺 End of the intro: shrink + TV comment screen (v0.4.17)
- Shrink (RowanIntro_AnimateAvatarShrink): 30 frames, the standing avatar (tiles 9 / 14, tilemap 23) fades in at offset 0,
  30 frames, then tiles 42-45 (boy) / 46-49 (girl) one every 9 frames = white silhouettes shrinking (compose_intro.py ->
  `<g>_shrink_<1..4>.png`).
- TV (tv_app.c, `tools/compose_tv.py` -> tv_bg / tv_text / tv_crt / tv_frame): intro_tv.narc BG0 bezel (1/4), BG1
  scanlines (2/5, blended 4/16 over BG2+BG3, Y offset (frame*4)>>4), BG3 Sandgem Town (256 colours, 8/7; palette 6
  + 9's entries 32-255, darkened 7/16 toward black), BG2 the comment (rowan_intro_tv_app.json, FONT_SYSTEM font-palette
  colours 15/2, centred), shown after the fade-in. Black 60 + 90 frames, fade in, 240 frames before a tap counts, fade
  out. `nitro2d.render(..., bpp8=True)` for 256-colour BGs.
- Testing a scene in xvfb: load scripts that use autoloads (ModelCache) on the first physics frame, not in the
  SceneTree's `_init` (autoload names don't resolve yet), and write logs to a file (a piped grep buffers until exit).
- NEXT: the morning in the player's room (TV lines + the news, text-plan §2.6) needs the overworld: Twinleaf Town.

## 🏡 The overworld: Twinleaf Town (v0.4.18, build order step 1 — SIGNED OFF by the owner 30 Nov 2026: "It looks good")
- `tools/compose_field.py <pokeplatinum> <platinum.nds> game/assets/field <map>`: header.json -> area_data (map texture
  set, prop set = prop_texture_set with the same number) -> ROM map matrix 0 (`fielddata/mapmatrix/map_matrix.narc`,
  header IDs = order of MAP_HEADER_* in include/constants/fieldmap.h; Twinleaf = row 27 col 3, land 0, model
  `map03_27c`) -> decomp land data `res/field/mapmodels/data/map_data_NNN.bin` (attrs 32x32, props, NSBMD, BDHC).
  Land + props converted with apicula (glb + sibling PNGs, imported by Godot). Props: model index into
  `props/models/map_prop_models.order`; positions in map units (16 per tile, cell origin at its centre), rotations
  0..65535 -> degrees. BDHC plates exported as [x1, z1, x2, z2, nx, ny, nz, d], height y = -(nx x + nz z + d) / ny.
  Player sprites: ROM `data/mmodel/mmodel.narc` 90 (pl_boy01c) / 91 (pl_girl01c), 32 frames 32x32 (walk N S W E,
  run N S W E, 4 each), decoded by `tools/nsbtx.py` (TEX0 dict: the info block starts at dict + the unknown block's
  size field, read at dict + 6).
- `game/scripts/field.gd` (scenes/field.tscn): SubViewport 192 px tall (width follows the window; tall screens keep
  256 and letterbox), nearest upscale. Camera = field_camera.c CAMERA_TYPE_DEFAULT (dist 666.92, pitch 59.05, vertical
  FOV 2 x 8.09 because NitroSDK takes the half angle, near 150, far 900), target lags 6 frames (FIELD_CAMERA_DELAY).
  Player = Sprite3D billboard, pixel_size 1, feet on the ground. Touch movement per the plan (TouchControls.vector(),
  running = TouchControls.running()), collision on attr bit 15 with a 5-unit foot radius, sliding per axis; height
  from BDHC (plate closest to the current height). Spawn outside the player's house door. Intro end + main menu
  CONTINUE go here.
- Snow-looking white patches and speckled trees ARE in Twinleaf's model data (materials s_snow* with Platinum palettes
  s_snow*_pl decode white); kept per the exact-graphics rule.
- Not yet: DS lighting on map materials (area light, materials' diffuse 0.806 as vertex colour; apicula's unlit
  output is drawn as-is), texture animations (water), NPCs, doors / warps / interiors, signs, the town's music,
  neighbouring maps (Route 201) and seamless streaming, 2D toggle.

## 🌾 New Bark Town (Johto, HGSS) — v0.4.19, build order step 1, SIGNED OFF by the owner 30 Nov 2026 ("It works")
- `tools/compose_field.py --hgss "<Pokemon-Game>/Reverse Engineering/Pokemon HeartGold/johto" /home/user/pokeheartgold
  game/assets/field MAP_NEW_BARK new_bark`: the committed HGSS extraction (MANIFEST.json maps -> land cells + texset;
  New Bark = land 0, texset 2) + pokeheartgold events (sparse clone at /home/user/pokeheartgold, zone_event/057_T20.json;
  world tiles: col 21, row 12). HGSS land data has an extra block (u16 0x1234, u16 size) so sections start at 0x14 + size
  (0x6C); HGSS buildings (bm_field) carry their own TEX0, so they convert without a texture set. The old top-down render's
  "white streaks / black diagonals" were the four wind turbines (prop 27) seen from above: correct in 3D.
- Same camera (Platinum's CAMERA_TYPE_DEFAULT; HGSS's table isn't decompiled, field_take_photo uses the same 666.92) and the
  Platinum player (Lucas / Dawn) in every region. Menu button -> pick Twinleaf / New Bark (pipeline preview until the real
  menu). `Field.next_map` (static) selects the map; ChoiceBox now only processes while open.
- Not yet: the turbines' spin (bm animations), HGSS map lighting, multi-cell HGSS towns placed by the matrix.

## 🏘️ Pallet Town (Kanto, HGSS) — v0.4.20, SIGNED OFF by the owner 30 Nov 2026 ("Pallet town looks good")
- Same `--hgss` path with the Kanto extraction: `compose_field.py --hgss ".../Pokemon HeartGold/kanto" /home/user/pokeheartgold
  game/assets/field MAP_PALLET pallet_town` (land 201, texset 18; events zone_event/046_T01.json; world col 32, row 11).
  Spawn falls back to the REDS_HOUSE_1F warp. Menu lists Twinleaf / New Bark / Pallet.
- Skipping the intro while testing: the intro now writes user://save.json at its end, and the main menu builds a save
  from user://intro.json when there is no save.json yet, so CONTINUE (-> the overworld) shows once the intro has been
  played. The title's opening already skips with a tap.

## 🌳 Littleroot Town (Hoenn, Omega Ruby) — v0.4.21–0.4.23, SIGNED OFF by the owner 1 Dec 2026 ("Looks good")
- ROM: Drive id `1_amuM3N1RISg2bk7J0M_7f7jwUBPijb_` (zip, 1.6 GB) -> unzip the .3ds -> Pokemon-Game `tools/3ds_decomp.py`
  -o /tmp/or (6.7 GB, ephemeral; delete the zip / .3ds after). Background: Pokemon-Game "Reverse Engineering/Pokemon Omega
  Ruby/RECON.md" (earlier sessions' findings).
- `tools/oras_map.py /tmp/or/unpacked 6 game/assets/field littleroot`: a/0/3/9 "GR" member 6 = world01_02_04 (Littleroot);
  offset [0] = the terrain BCH (Pokemon-Game `tools/bch.py` for the container + SPICA-exact relocation). Meshes decoded
  per SPICA's H3DMesh / H3DSubMesh exactly (EnableCommands -> attribute layout, uniforms 6/7/8 = position offset / scales,
  fixed attributes such as the constant up-normal; SubMesh commands -> index buffer, count, primitive mode). 16-bit index
  buffers are the ones relocated against H3D section 7 (bch.py's pass drops bit 31): `index16_targets()`.
- Materials: H3DMaterial (0x2C) -> H3DMaterialParams (texture coords +0x0C x3 of 24 B, colours +0x58.., constant
  assignment +0xC0, FragmentShaderCommands pointer +0xC8 / count +0xCC: TexEnv stages, update buffer, blend 0x101, alpha
  test 0x104, stencil, depth, cull; float uniform 10 = each unit's UV set). Exported into the same `pica` block as the Ultra
  Moon Pokémon (land.json), units name their PNG ("file"), `vcol: raw` (maps keep vertex colours; maps are lit from
  overhead, not the camera). PicaMaterial.build(p, luts, images, dir) loads "file" units and puts unit 0's static UV
  transform in uv_scale / uv_offset. Textures: the town's own textures are in its area pack (a/0/1/4 'AD' containers with
  embedded BCHs; Littleroot's roofs in 0008), the shared ones in a/1/5/2: best-matching file first, then fill the rest.
- Field: map.json `game: oras`, scale 16/18 (ORAS tiles are 18 units, a cell 720), spawn in ORAS units. Collision is from
  the geometry for now: opaque meshes get trimesh bodies, a ray down gives the ground; anything >10 units above the feet
  blocks. The map's own 'coll' block (2D polygons, offset [1] of the GR container) isn't decoded yet.
- 30 Nov 2026 fix after "Close but not enough": H3D textures need V flipped (`FLIPV`, uv * [1,-1] + [0,1]; without it
  walls showed roof tiles), and map.json carries a per-map `camera` {pitch, fov, dist, lift, near, far} that field.gd's
  `_apply_map_camera()` uses (ORAS: pitch 38, fov 32, dist 300, lift 10, fitted to a Serebii in-game shot; Platinum / HGSS
  keep CAMERA_TYPE_DEFAULT). Spawn [0, -135] between the two houses.
- Doors + placed models (v0.4.23): GR offset [2] = placements (u32 count, 0x2C each: u32 model = a/0/2/3 member, scale,
  rotation, position in world units; the terrain is centred on its cell, world<NN>_<col>_<row> * 720 + 360). a/0/2/3 =
  'MM' containers with a BCH at 0x80 (doors `t101_bm_door01/02`, the grass tufts `t101_bm_trees`, the moving truck,
  skipped via SKIP_PROPS). Their meshes are rigid-skinned: vertices in their bone's space, skeleton at H3DModel +0x70
  (H3DBone stride 0x64: flags, parent, scale, rotation, translation, ..., name @+0x5C); a bone scaled to 0 = hidden
  (door night lights). Map lighting (`vcol: raw`) now comes from above and in front ((0,1,0.6), ambient 0.5, diffuse
  0.7): the ground's fixed up-normal stays at full light, the doors' front-facing windows aren't black. Zone a/0/1/3/0006
  = Littleroot (ZO: section 1 = signs 20 B, NPCs 48 B, warps 24 B, triggers 24 B; warp positions in world units).
- Player shadow (all maps): Platinum's field_effects/shadow.nsbmd via apicula -> assets/field/player/kage.glb.
- Measured 30 Nov 2026: our Littleroot grass and shadow colours match the in-game shot within a few levels.
- Not yet: the real collision, the zone table (a/0/1/3) for warps / people / multi-cell towns, trees / props outside the
  terrain model, animated water, the north road cells.

## 🏙️ Nuvema Town (Unova, Pokémon Black) — v0.4.24, SIGNED OFF 1 Dec 2026 (owner, 1 Dec 2026: "do the other
## starting towns too, up to Ultra Moon")
- ROM: Drive id `1uog4J8pUbTiNYptaoWAbdrY0E5HMEqwD` -> Pokemon-Game `tools/nds_decomp.py` -o /tmp/bw (ephemeral).
- `SPAWN=-24,-40 LANDS=0 python3 tools/bw_field.py /tmp/bw/unpacked 389 game/assets/field nuvema_town`: zone 389 -> matrix 0,
  texset a/0/1/4/0002, land cell a/0/0/8/0000 (model map24_23), building set a/2/2/9/0000 (+ textures a/1/7/6/0000). Each
  building header carries its door model + offset (house 5 -> door 164 at z +20, lab 6 -> door 165 at (8, 16)).
- ⚠️ Prop z runs the other way: proved with the town's warps (a/1/2/5/<zone>: u32 size, counts furniture / NPCs / warps /
  triggers, then 20 / 36 / 20 B records; warp x / z in units of 1/16 tile, world tiles): with prop z NEGATED every door tile
  sits just south of its building and the houses + lab land on the grid's blocked tiles (lab north by the Route 1 exit,
  sea south). The 32x32 grid itself runs north to south like Platinum's. The earlier session's "rotation not calibrated"
  was this mirror.
- field.gd: `height: "ray"` maps (no BDHC) take heights from the land model (trimesh + ray) and also block drops > STEP;
  `spawn` in map.json overrides the warp-based spawn. Same Platinum camera.
- Not yet: Route 1 (the cell north), the matrix decode (bw_common's cell columns are off: Nuvema is col 24 row 23 by its
  model name, the matrix read says 26, 11), doors / warps, NPCs, seasons.

## 🗼 Vaniville Town (Kalos, Pokémon X) — v0.4.25–0.4.28, SIGNED OFF 1 Dec 2026
- ROM: Drive id `1ABu0vDdYt8juhWxiFpP8vWBbtBHaos5d` (zip) -> 3ds_decomp -o /tmp/x (6.2 GB, ephemeral). Archives: terrain 'GR'
  a/0/4/1 (Vaniville = members 12 + 14, models map01_11_14 / map01_11_15), placed models 'BM' a/0/2/4 (BCH at 0x80; 1 = street
  lamp, 2 = a house front, 5 = doors, 10 = map stand), area packs a/0/1/3, textures a/1/6/5, zones 'ZO' a/0/1/2.
- `GAME3DS=xy python3 tools/oras_map.py /tmp/x/unpacked 12,14 game/assets/field vaniville_town` (several cells: each terrain
  is centred on its own cell, placements are world units; the town sits at height 144 -> map.json `spawn_ray`).
- X's BCHs are BackwardCompatibility 7 (Pokemon-Game bch.py handles it): no dataExtended, relocation source 1 = the GPU
  section, H3DMaterial records 0x58 long with the texture names at +0x48..+0x54 (`material_layout()`), TEXUNIT_DIM with the
  width in the high half. No V flip for X (FLIPV defaults to 0 for xy; flipped, planters sampled the magenta corner of
  ts_kabe02). Map texture units carry their sampler filter (`linear`, TEXUNIT_PARAM bits 1-2): Kalos maps are nearest,
  no mipmaps. Additive blending (src alpha, one: the wind-in-the-grass overlays) = `blend_add`.
- Same ORAS camera. Not yet: Route 1 / the cells around, warps / people (ZO a/0/1/2), the lamps' glass, collision from the
  game's own data.

## 🌺 Iki Town (Alola, Pokémon Ultra Moon) — v0.4.26–0.4.27, SIGNED OFF 1 Dec 2026 ("That's perfect")
- ROM: Drive id `1T9i0ItuNp8Ba0--MZhr5nna2rDswdren` (zip) -> 3ds_decomp -o /tmp/um (11 GB, ephemeral).
- Field areas: a/0/8/3, 11 members per area (ED, BG models, TR, AC, AS, aa, AE, ZS, ZI, EA, BG small = collision: sub 2 starts
  00 05 12 14 + count + vec4 vertices). Model BG: [0] GFTextures, [1] GFShaders, [2] extra GFModels, [3]/[4] the low-detail
  terrain GFModel, [5]/[6] animations. Melemele Island = areas 0-12 (prefix f0102); area 1 = Iki Town; area 29 (f0102r0101) =
  the player's house inside.
- Detail chunks a/0/8/6: world-positioned, a grid of 4200-unit squares, member = column * 7 + row (Melemele). Each BG: [0] props
  / buildings / plants (GFModel), [1] 'blcNN' finer ground blocks, [6] collision, [7] more. They use the area's textures and
  shaders. `tools/um_map.py /tmp/um/unpacked 1 game/assets/field iki_town` takes the area terrain + every chunk overlapping it.
- Scale 0.16 (UM units ~ cm; Platinum tile ~ 1 m). Same ORAS camera. Spawn in front of the stage. `spawn_ray` 400.
- Fixes it needed: (1) PicaMaterial's combiner buffer ran a stage early (Citra: a stage's output reaches the buffer read two
  stages later); the grass material read its own mask and drew black. Checked: none of 96 sample Pokémon materials changes.
  (2) usum_models sidecars carry `blend_add` (the light-shaft overlay is additive). (3) A third UV set (TEXCOORD_2) is exported
  and read from CUSTOM0.xy on map materials (striped ground otherwise).
- 0.4.27 fixes after the owner's screenshots (stage looked wrong, black bridge / arch edges, magenta lines): field textures
  need V flipped (um_map flips each unit's xf; unflipped, the stage sampled the bottom of f0102_r01matome02, the town's object
  atlas); units are nearest without mipmaps (`linear: false`); material shader names are stored cut to 16 characters
  (usum_models matches the one shader starting with it); textures missing from the area's own set are looked up in the other
  areas (`other_texture`).
- Not yet: Route 1 / the other Melemele areas, warps / people, the camera, collision from the game's own data.

## 🔍 Town audit after Iki's sign-off (owner, 1 Dec 2026: "go back through the rest of the towns and make sure they look just
## as good") — v0.4.28
- Toured every town (6 views each). Twinleaf, New Bark, Pallet, Nuvema: clean. Littleroot: same. Vaniville: lamps broken, bushes
  with black bars, roofs teal.
- ⚠️ Root cause: our ETC1 / ETC1A4 decoder gives images upside down compared with the raw formats (RGB565, RGBA4...). Littleroot
  and Iki Town are all ETC (flipping everything was right); Vaniville mixes both. Rule now, in oras_map (`ETC_FORMATS`) and um_map
  (`FORMATS`): flip V per texture unit (xf) only when that texture is ETC; no geometry flip (FLIPV is debug-only, default off).
  Vaniville now shows terracotta roofs, flower beds, black lampposts with lanterns, a legible map board.
- Littleroot re-converted with its sampler filters (all nearest).

## ✅ Build order step 1 COMPLETE (1 Dec 2026): all seven starting towns signed off ("They all look good, move on to step 2").
## ▶ Step 2: full regions, Sinnoh first. Owner's call: the APK loads a whole region at once (no streaming, no loading screens).

## 🗺️ Sinnoh, whole overworld (v0.4.29, step 2 begins)
- `python3 tools/compose_field.py --region /home/user/pokeplatinum /tmp/pokemon-platinum.nds game/assets/field sinnoh twinleaf_town`
  (ROM Drive id `17pbLDu1VxBpO9Jf3AbWO9ZEH9O1ecVcc` -> /tmp/pokemon-platinum.nds): all 468 cells of map matrix 0 (30x30; land 65535 =
  empty, as in the game) + 222 prop models, 42 MB. Each cell uses its matrix header's area data (texture set t<N>/, prop texture set
  p<N>/); 'everywhere' cells (forest / sea borders) take the nearest named cell's. Cell height = matrix altitude * 8
  (land_data.c); field.gd puts the cell at that y and BDHC plates are relative to it (height_at adds the cell's y). Twinleaf's cells
  come first (spawn / warps work from cells[0]).
- Loaded all at once (owner's call): ~0.8 s, ~970 nodes, 120-150 fps here. `Field.next_map` defaults to "sinnoh", so CONTINUE and
  the intro's end land in the whole region; the menu still lists the single towns.
- Checked: Twinleaf -> Route 201 -> Sandgem -> Route 202 -> Jubilife join up with the right heights.
- Not yet: doors / interiors, people, signs, grass encounters, water / ledges behaviour, the 2D toggle, seasonless Platinum
  details (texture animations), checking the north (Mt Coronet altitudes, Snowpoint).

## 🚪 Doors and interiors (v0.4.30, step 2 item 2)
- `python3 tools/compose_field.py --interiors /home/user/pokeplatinum game/assets/field all` converts every room the
  Sinnoh overworld's warps lead to (crawled through warps, 395 maps -> `game/assets/field/interiors/<map>/`): a header's
  `mapGroup` -> res/field/maps/groups.json -> map_data_NNN.bin; events in LOCAL tiles; map.json `interior: true` and, for
  CAMERA_TYPE_INTERIOR_ORTHOGRAPHIC, `camera.ortho` = 2 tan(3.52°) x 1563.54 = 192.4 (dist 1563.54, pitch 50.09, near 150,
  far 1735). `--region` now also writes every overworld map's warps into sinnoh/map.json (WORLD tiles, `map` = the map
  they belong to; 293 warps).
- field.gd: `_stepped()` (a new tile with a warp) and `_bumped()` (walking into a blocked door, or off a door mat into the
  wall) -> `_go_through()`: 0.25 s fade to black, `next_map` = interiors/<dest> or sinnoh, `next_warp` / `next_warp_map`,
  reload the scene; `_spawn_at_warp()` puts you on the matching warp (inside: on it, facing north; outside: one tile south,
  facing south), `_arrival` keeps that tile from firing until you step off, then fades in. `_apply_map_camera` handles
  `ortho` (PROJECTION_ORTHOGONAL). Checked: Twinleaf -> player house 1F -> stairs -> 2F -> back out.
- v0.4.31 (owner: "the opening doors animations and fading screens… the timing seems off"): now Platinum's own sequences
  and timings, every count in DS field frames (30/s = 2 of ours). Warps fire only as Field_CheckMapTransition fires them:
  pushing into a door tile (behaviour 0x69) that is a warp; pushing off the exit you stand on in its direction (0x62/63/65,
  0x6C/6D/6F); pushing from a stairs landing toward the stairs (0x5E east / 0x5F west: WALK_SLOW onto them); stepping on a
  north entrance (0x64/0x6E) or warp panel (0x67). Door in (ov5_021D433C): door opens (anim 0), walk in (WALK_NORMAL, 8
  frames, camera stops following, FOV -12/frame x8), hidden, door closes (anim 1), 6-step fade to black. Door out
  (ov5_021D453C): hidden on the door tile, FOV -96, the screen opens from the middle (fade type 9, 6 steps) while the
  door opens (anim 2), walk out south, close (anim 3), FOV back +16/frame. Transition index per map kinds (sub_02056C18:
  building/cave/outdoors), arrivals per Unk_020EC544 (brightness in; ov5_021D5020 wipes by facing 3/5/7/39; circle into
  caves). Door props + animations: `compose_field.py --doors <pokeplatinum> <field dir>` re-converts the door props with
  their NSBCAs (DOOR_ANIMS from ROM arc/bm_anime_list.narc); Godot plays them at speed 0.5 (apicula times frames at 60/s,
  map prop animations step once per field frame). Fade = a full-screen shader ColorRect (field.gd FADE_SHADER).
  Measured here: door in 59 frames (~1 s), door out 39.
- Sounds (v0.4.32): `tools/sdat_render.py <rom.nds> <out> NAME...` renders SSEQ sound effects from the ROM's SDAT to
  WAV (a software DS sequencer: 192 Hz updates, tempo/240 ticks, NitroSDK attack / fall / square-law dB tables, pitch
  bend = ndspy's "portamento" 0xC4 x range 0xC5, sweep pitch, vibrato, PCM8/16/IMA-ADPCM, PSG square + noise). Not checked
  by ear here (no audio out): checked as waveforms / spectrograms. In `game/assets/sound/se/`: door open (creak), door
  close, sliding door (DOOR10), Veilstone store chime (PL_DOOR_OPEN5), stairs / exit footsteps (KAIDAN2), played as
  DoorAnimation_GetSoundEffectType picks them. Sound players live on the tree root so a sound outlives the map change.
- Elevator door (model 75): its open / close are texture patterns (prop_animation_051 / 052.nsbtp); compose_field passes
  them to apicula, which writes the four frames ele_door_1..4.png; field.gd swaps them (ELEVATOR_PATTERN keys).
- Not yet: people outdoors and signs, warps on the single-town preview maps, other regions, music.

## 🌅 The morning (v0.4.33, step 2 item 2 finished)
- New game ends in the bedroom (location.c sPlayerStartLocation: house 2F tile (4, 6), facing up); `Field.next_spawn`.
  CONTINUE resumes where `Story` (scripts/story.gd, user://story.json: VAR_* / FLAG_* / location) last saved you
  (`Field.resume`; saved on arrival, after scripts and every 2 s of walking).
- People: `tools/compose_npcs.py` -> assets/field/npc/ (decomp field_sprites PNGs as RGBA strips, gfx.json from
  OBJ_EVENT_TEXTURE, the "!" = field_effects trainer_see "sisen_ef"). `scripts/field_object.gd` (FieldObject): billboard,
  tile moves with the movement actions' frame counts (WalkSlow/Normal/Fast 16/8/4, WalkOnSpot*, Face*, Delay*,
  EmoteExclamationMark = ov5_021F5A10.c's bounce + 30 frames + DECIDE ding). Objects load inside buildings only for now
  (map.json objects; hide flags hide until a script clears them); they block walking; the Talk chip talks.
- `scripts/field_script.gd` (FieldScript): the map scripts ported by hand onto scrcmd-named calls (message,
  apply_movement / wait_movement, add_object, play_fanfare...). Triggers: OnFrame (`on_frame`), coord events (map.json
  `coord_events`, now written by compose_field for interiors), talking. Ported: house 2F (TV "special program" + the
  news flash from the Books repo text plan §2.6 + Barry's whole visit with his four approach routes and the Raichu box)
  and 1F (Mom notices you and tells you Barry left; her talk lines for these states). Text: `tools/compose_text.py`
  copies decomp banks to game/data/text/; new lines in data/text/the_last_order_morning.json.
- Sounds added: SEQ_SE_DP_DECIDE ("!"), SEQ_TV_END (the program's end fanfare). The TV program music and the house BGM
  wait for the music system.
- CUT (owner, 1 Dec 2026): Mom's door-mat warning ("It would be OK if you had your own Pokémon, but you don't"; coord
  event DontGoIntoTallGrass) contradicts the intro's partner. Never port it. Also not yet: the partner following you (GAME_PLAN), talk sound SE_CONFIRM (in a
  sequence archive the renderer doesn't read yet), objects outdoors.

## 🎵 Music, the partner, people and signs (v0.4.34, step 2 item 3)
- Music: `tools/sdat_render.py --ogg` renders looping songs (loop found at a track's first jump back; the file is the intro +
  the SECOND pass of the loop, so the jump back is seamless; loop start in `<seq>.json`). Numpy-vectorised mixer; vibrato as
  SSEQPlayer (counter += speed << 6, sine(counter >> 8) * depth * range, << 6 pitch / * 60 volume, >> 14). All 86 songs the
  maps use (+ TV program, rival, follow-me) are in R2 `wayfarers-road/music/v1/` (76 MB; `tools/r2_upload.sh <dir> <prefix>`
  uploads through Cloudflare's REST API, 8 at a time). Autoload `Music` (scripts/music.gd) downloads on first play into
  user://music/v1/, 0.5 s fades, pause for fanfares, DS square-law volume. field.gd `update_music()`: the map header's day /
  night song (rtc.c IsNight: 20:00-3:59, phone clock); outdoors by the map of the cell under you (sinnoh map.json cells carry
  `map`, `maps` has every overworld header). Scripts: set_bgm (rival theme...) / play_default_music. Not checked by ear here.
- Talk sound: SE_CONFIRM_sseq_3 = SEQ_SE_DP_SELECT (pl_sound_data.json: the 4th sequence using SE_CONFIRM.sseq).
- Partner follows you (GAME_PLAN): its Ultra Moon model (ModelCache v3 = models re-converted with field motions from pack +6:
  field_00 standing, field_02 walking, field_03 running; Minior has none), on your trail 18 units behind, height from its real
  size (~21 units a metre) clamped to 18..36. Placed behind you after warps; hidden with you in doorways.
- People everywhere: `--region-events` adds every overworld map's objects / signs / coord events to sinnoh/map.json (world
  tiles, `map` tag; `clone` objects resolved to the copied object's script / picture, `script_map`). Objects keyed
  "<map>:<id>" outdoors. Hide flags: Platinum's InitNewGame list (data/new_game.json from init_new_game.s) is applied by
  Story.reset(); visible = flag not set. Simple idle life (LOOK_AROUND turns, WANDER_* steps inside their range).
- `tools/compose_scripts.py` compiles every map's scripts.s + common.s to data/scripts/*.json and copies 405 text banks.
  `scripts/script_vm.gd` (ScriptVM) runs them: flow (GoTo/Call/If*/Return), vars / flags (temps VAR_0x80xx, VAR_RESULT),
  Message / NPCMessage / EventMessage, names, sounds, music, movements, objects, waits, yes / no, player pos / dir /
  gender, signs. Unsupported commands (battles, items, menus...) end the script cleanly, logged. Talking to anyone without a
  hand port runs Platinum's script. Overworld coord events run only for `VM_COORD_MAPS` (Twinleaf for now; Route 201's start
  Lake Verity, which needs battles and the text plan's reworded briefcase).
- Signs (`tools/compose_signs.py` -> assets/signs/): signpost_frame + signpost.pal (rows: 0 map brown, 1 arrow green, 2
  landmark grey, 3 scrolling blue), laid out as DrawSignpostFrame / DrawMessageBoxFrame, window (9,19) 20x4 for map / arrow
  (picture = the object's `signpost` NCGR, 6x4 tiles at x-7) else (2,19) 27x4, fill colour 15, text 1 / 2. MessageBox
  `set_style()` + `instant`; FieldScript.signpost() slides it up 48 px at 16 a frame, instant text (scrolling signs print),
  tap, slides out.

## 🎮 Scarlet / Violet (Switch) — exploring a Scarlet/Violet-style world (owner's question, 1 Dec 2026)
- Owner asked whether the whole world could be built in Scarlet/Violet style; I proposed proving it first on Twinleaf +
  Route 201 before any plan change (GAME_PLAN's "exactly like Platinum" rule stands until the owner decides).
- Sources: GoFile folders (owner's uploads) — base XCIs https://gofile.io/d/Zv5pDN (Scarlet + Violet, v0, US) and the 4.0.0
  updates https://gofile.io/d/JQZfAv (.rar of the update NSPs). GoFile hides its listing behind obfuscated JS: open the
  link in Playwright, read the api.gofile.io/contents response + the `accountToken` cookie, then curl the file link with
  that cookie (~55 MB/s). The rars are RAR5: Debian's 7zip can't, the official 7-Zip `7zz` (github ip7z/7zip release)
  can. Keys: prod.keys / title.keys in the owner's Drive (link-shared on request; set back to private after) ->
  ~/.switch/ (chmod 600), cleaned copy prod_clean.keys (hactool rejects some newer key lines). NEVER print hactool's
  stderr (it echoes key values; it happened once on 1 Dec, disclosed to the owner).
- hactool + `tools/hactool_bktr_newer_updates.patch` reads the 4.0.0 update over the base (see the patch header).
  Result: romfs/arc/data.trpfs (8.0 GB, "ONEPACK") + data.trpfd (20 MB, FlatBuffer index naming every pack, e.g.
  arc/worldscenepartsfield...town_t07...plants..._garden_tulip01_yellow.trins.trpak). Packs are Oodle-compressed.
- Readers (all in tools/, v0.4.35): Oodle = github powzix/ooz built for Linux as a shared library (`~/tools/ooz/libooz.so`,
  stdafx.h replaced by a small shim, the Windows DLL test harness cut off, `extern "C" ooz_decompress` added; env OOZ_LIB
  overrides the path). `sv_trinity.py` (Romfs): trpfd = FlatBuffer {0 file hashes, 1 pack names, 2 file infos {0 pack
  index}, 3 pack infos {0 size}}; trpfs = "ONEPACK" + u64 offset of a FlatBuffer {0 pack hashes, 1 offsets}; trpak =
  {0 file hashes, 1 files {1 compression (3 = Oodle), 3 size, 4 bytes}}. Hash = FNV-1a 64 with Game Freak's basis
  0xCBF29CE484222645 (not ...2325). A pack is named "arc/" + its main file's path without slashes + ".trpak";
  `recover_path()` puts the slashes back; `rf.file(path)` reads any file by path. `sv_fb.py` = schema-less FlatBuffer reader.
- Models (`sv_model.py`): trmdl {1 meshes per LOD, 2 skeleton, 3 materials}; trmsh {1 meshes {0 name, 2 index type, 3 layouts
  (layout 0 = mesh, the rest are BLEND SHAPES), 4 parts {0 count, 1 first, 3 material}}, 2 trmbf}; trmbf {1 [{0 index, 1 vertex
  buffers}]}; trmtr {1 [{0 name, 1 shaders {0 name, 1 key/values}, 2 textures {0 slot, 1 file}, 4 floats, 7 float4}]}.
  Attribute ids 1 pos 2 nrm 3 tan 5 col 6 uv 7 joints 8 weights; formats 20/22 RGBA8, 39 RGBA16 unorm, 43 RGBA16F, 48 RG32F,
  51 RGB32F. V runs UP the image (flip it). Paths in a model are relative to the trmdl's folder (`../../share/..`). Colour
  layers (LayerMaskMap R,G,B -> BaseColorLayer1..3, linear colours): the layer colour replaces the hue, the albedo's
  brightness is kept. Shadow / Decal materials are skipped, Transparent -> BLEND. MAX_TEX caps texture size.
  `sv_bntx.py`: BRTI at "BRTI" (format 0x1C, size 0x24, layout 0x34 = block height log2, array count 0x30, image size 0x50,
  mip pointers 0x70); Tegra block-linear deswizzle; BCn through Pillow's bcn decoder; array layers.
- Characters (`sv_skel.py`, `sv_anim.py`, `sv_character.py`): trskl nodes {0 name, 1 {scale, euler, translate}, 4 parent,
  5 bone}, bones {2 inverse bind 4x3 rows}; Euler applied Z*Y*X (matches all 72 bind matrices). The player = base skeleton
  chara/model_pc_base/model/p0_base.trskl + parts chara/model_pc/<part>/<file>.trmdl (face, hair, outfit drs, shoes ftw,
  hands glv). Vertex joints: 0..71 = base bones; a part's own bones from a per-type slot (hair 72, face 93). tranm {0 info
  {loop, frames, fps 60}, 1 {0 tracks {0 bone, 1/2 scale, 3/4 rot, 5/6 pos}}}, track unions 1 fixed / 2 per frame /
  3,4 keyed (u16 / u8 frames), rotations = 48-bit smallest-three quaternions (bits 0-1 = index of the largest
  component, which is always positive; bit 2 is NOT a sign: reading it as one flipped arms / feet 180 degrees mid-run, v0.4.37). Player motions are chara/motion_pc/base/
  p0_00_<n>_<name>.tranm (00000 defaultwait01_loop, 00030 walk01_loop, 00070 run01_loop, ...; names found by hashing
  guesses). Root motion (track "origin") is stripped and kept as speed: walk 1.9, run 6.0 m/s.
- Paldea pieces: houses field_graphic/terrain_model/objects_un_<t01house01 ...>/, trees plants_me_tree_*, encounter grass
  plants_me_main_grass* (tiny clumps meant for instancing), ground = field_graphic/terrain_splat_tex global_color_layer_array
  (60 layers). Paldea's own terrain is tiled heightmaps (field_graphic/terrain/ter_XX_YY.trtrr + splat maps), not decoded.
- The test (v0.4.35, extended v0.4.36): `python3 tools/sv_town.py /tmp/sv/romfs game/assets/sv build/sv` writes twinleaf.json +
  ground PNGs into the game and the models into build/sv; `bash tools/r2_upload.sh build/sv sv/v2` uploads them; autoload
  `SvAssets` (scripts/sv_assets.gd) downloads them on first use into user://sv/v2/ and loads them at run time (GLTFDocument;
  raise VERSION when converted files change). Material extras (sv_model `extras`, read from Godot's material meta "extras"):
  {"sv": "layered"} -> shaders/sv_layered.gdshader (base on UV0, weathering layer on UV0, mask on UV1 x LayerMaskScale1),
  {"wind": leaves | trunk | grass} -> shaders/sv_wind.gdshader. Terrain: corner heights (flat where you walk, hills from the
  distance to walkable tiles, a dip under the pond) in twinleaf.json `heights` / `pad`. Players: `sv_character.LOOKS` boy
  (short hair hrs0001, long trousers drs00) / girl (hrs0000, shorts drs01 + legs lgw0000), picked from intro.json gender;
  part bone slots hair 72, face 93, outfit 114; skin layers 1 (+3 when equal) take SKIN_TONE. Scarlet has ONE face model and
  no face blend shapes (eyelashes / teeth have them; the face swaps mesh variants), so no blinking yet. Interiors:
  sv_field INTERIORS (player = field_graphic/common_model/a_t01_i01, Cabo Poco's real room, 120k tris / 24 MB; others
  a_com_house_a01..03), "Go in" / "Go out" chips, trimesh collision from the room's meshes. People: sv_town maps Platinum
  graphics ids to Paldea townsfolk (`NPC_MODELS`, chara/model_uq/<trNNNN_name>/trNNNN_00.trmdl + motion_uq idle / walk via
  `sv_character.townsperson`; `extra_mesh` drops masks, props and alternative hair) and pulls each person's / sign's new-game
  lines statically from data/scripts (`script_lines`); "Talk" / "Read" chips and a speech box.
  Not yet: the owner's verdict, blinking, the people walking about, sounds / music in the test.
- Real Paldea land (owner's pick, 1 Dec 2026: "build the terrain the way it's supposed to be" -> "Real Paldea land"; v0.4.38):
  `python3 tools/sv_paldea.py /tmp/sv/romfs game/assets/sv/paldea build/sv` (then `--layout` alone redoes cabo.json) +
  scenes/sv_paldea.tscn (scripts/sv_paldea.gd extends sv_field.gd), field Menu -> "Twinleaf on Paldea land". Format facts (all
  checked): terrain tile (x, z) = 500 x 500 m, x from 500x, z from -500(z+1); texel row 0 = the tile's NORTH edge (neighbouring
  513-wide heightmaps share edge rows exactly; instance heights match within 5 cm). _heightmap.bntx R16 (format 0x0A01) / 65535 *
  1000 m; _splat_alpha.bntx (texture "splatmap") RGBA: R, G = layers of the 60-layer global_color_layer_array, B / A = their weights
  (sum 255); every layer repeats every 5 m (global_splatST_params row 0, RGBA32F); the terrain shader also projects from the side
  on steep ground (Scarlet's triplanar). .trtrr: 4 = trees {model, [instance files]}, 6 = ground plants {model, ..., 8 params:
  [0] density 15..43, [1] [2] scale}, 8 = detail maps (_detailmap_N.trtbf root field 1 = 1024 x 1024 x 4 density bytes, one channel
  per ground plant, row 0 north). Instance files (.trins SrtInstanceBuffer): 2 = count, 4 = {0 = count x 4x4 float matrices,
  column-major, world coordinates}. Cabo Poco = tile (4, 1), its plants / props in world/scene/parts/field/unity_output/
  town_t01_field_streaming_s_/ins_root_<model>_<NNN>_X00_Z00.trins (names found by hashing every known model name). The houses'
  own placements weren't found: your house (t01house01) and Barry's (Nemona's real house t01house02) are set on Cabo Poco's two
  house sites by hand (SITES), Twinleaf's other two on flat, open, reachable pads (walk-grid flood fill from your door). People /
  signs keep their Twinleaf offsets from the nearest house door (3 m a Platinum tile). Sea surface 1.5 m (beach slope). Walking:
  slope <= 1.1, above the sea, not into houses or trunks. Region 640 x 640 m (X 2120..2760, Z -1210..-570): heights.bin
  (float16 corners at 1 m), splat.png + layers.png (imported lossless: the splat holds layer numbers), instances.bin (170 trees,
  ~600 town plants / props as matrices; ~137k ground-plant clumps as x y z yaw scale); chunked MultiMeshes, 64 m.
- Lighting fix (v0.4.39, owner: "Fix the lighting"). Preview with the phone's renderer: `apt-get install -y mesa-vulkan-drivers`, then
  `xvfb-run -a ~/tools/godot --rendering-driver vulkan --rendering-method mobile --path game -s <script>.gd` (opengl3 previews hid all
  of this). Found on Forward Mobile: (1) `VISIBILITY_RANGE_FADE_SELF` MultiMeshes drew only their shadows (trees, grass invisible):
  no fade now; (2) StandardMaterial3D surfaces got no sunlight (dark blue, sky light only): SvAssets now swaps every glTF material
  for its own shader (`standard()`, STD_CODE; water = `water_material()`); (3) `BACKLIGHT` turned leaves and blades black: removed
  from sv_wind.gdshader. (2) may be the software driver's alone, but custom shaders render right on both. Grass is lit with the
  ground's normal (`ground_normal`, `root_dark`) and casts no shadow. Paldea environment: ACES 0.9, ambient 0.75, sun 1.15 warm,
  sky deeper blue, fog kept off the sky (`fog_sky_affect` 0.1), shadow distance 80. Leaving a house puts back the outdoor ambient.
- What the test lacked (v0.4.40, owner: "Finish what it lacks"). Blinking: Scarlet DOES have face blend shapes: eyelash meshes
  name theirs in trmsh mesh field 11 ({0 layout number, 1 name}; later layouts hold the shape's absolute positions), and the
  face's are in its trmbf entry field 2: regions m1 mouth / m2, m3 eyes / m4 brows, each [vertex numbers u32 ending
  0xFFFFFFFF, then per shape 28-byte records: position offset 3 x f32 + normal / tangent offsets 8 x f16], in the eyelashes'
  order. sv_model `blink_delta()` exports "eye_close" (number 8) as the glTF morph target "blink" (player + all townsfolk);
  sv_field blinks it every 2-5.5 s (0.15 s). People: stroll within 2.5 m of home (Platinum wanderers 4.5 m), stop for you,
  each other and talking. Music: Platinum's (Scarlet's Cabo Poco track can't be found: Wwise event names are hashes, the
  clubroom names aren't Wwise IDs, no exefs) SEQ_TOWN01 within 55 m of a house or indoors, SEQ_ROAD_A beyond, night 20:00-3:59;
  door / stairs / text SEs. Wild Pokemon (sv_paldea): Route 201's table (Starly 50, Bidoof 40, Kricketot 10 %, Lv 2-3),
  Ultra Moon models (ModelCache), real height, up to 6, spawned 12-35 m away in 4 m cells with >= 6 main_grass clumps, wander,
  turn to face you within 6 m, touching one = "A wild X appeared!" + "battles aren't in the game yet" and it runs off.
  SvAssets VERSION 3 (R2 sv/v3). Software-renderer tests are slow (a few fps): print progress, keep frame counts short.
- v0.4.41 (owner's phone shots: "pokemon too light coloured, the plants are floating, is the sky supposed to be that light?"):
  Ultra Moon materials are `unshaded` with raw 3DS colours (right for the DS field / intro, pale in sunlit Paldea): sv_paldea
  `_lit()` swaps each wild Pokemon's shader in place (PokemonModel keeps animating its UVs) for a lit copy with ALBEDO =
  pow(raw, 2.2). Floating props: small plants / pots placed > 0.3 m above our ground (they stood on walls / terraces / sills
  we don't have) are put on the ground (`_settles()`), except inside the raised garden beds (2.2 m from a `_farm` instance).
  Sky: `shaders/sv_sky.gdshader` (deep blue overhead, pale haze at the horizon, the far sea's colour below it so no band,
  fbm clouds, sun; no TIME so the sky renders once). Local tests: SvAssets VERSION changes mean copying build/sv/*.glb into
  user://sv/v<N>/ first, or the scene sits on "Downloading the Scarlet models".
- Grass as Scarlet draws it (v0.4.42, owner: "Is that the way the grass looks in Scarlet?" -> "Fix them"). The blade
  shape IS Scarlet's (main_grass = 3 diamond leaves, 0.33-0.45 m, a 16 px gradient texture). Fixed: (1) the trtrr ground-plant
  params are [0] density, [3..5] an editor colour, [6] [7] the scale range (tall grass 1.9-2.1, level_grass 2.1-2.5, flowers
  0.9-1.1); [1] [2] (read before) aren't scale: main_grass02 came out 4x and main_grass01 1x. (2) sv_model exports the Grass
  material's settings as extras "grass" (BillboardType, GrassMin/MaxScaleXZ, GrassWindShade color / power / scale / threshold /
  heights, wind noise scale) and sv_wind.gdshader uses them: clump turned to face the camera, widened at random, lightened by
  passing gusts in its height band; the made-up dark roots are gone. SvAssets VERSION 4 (R2 sv/v4). Density is still capped at
  1 clump / m2 x the density map (GRASS_CAP, phone budget); the game's own unit for params[0] isn't known.
- Grass density as the game does it (v0.4.43, owner: "Can you figure out how the game does it" -> "Find one online"). The
  .trtrr ground-plant entries are ~20 vtable fields, not a float list (the old reader ran past their end): 9 = draw distance
  (int; grass 64 m, bushes 50-60, flowers 32), 10 density, 11 / 12 = most / fewest clumps per detail-map texel (~0.49 m) at
  full density (main_grass01 2/1, main_grass02 4/4, level_grass 3/2.5, flowers 3/1), 13-15 an editor colour, 16 / 17 scale,
  18 a spacing (`plant_fields()`). Checked against thonky.com's in-game Poco Path screenshot (a wall of blades to Nemona's
  hip): 11 / 12 as clumps per texel matches; the old 1 / m2 cap was ~10x too thin. Like the game, the plants are no longer a
  list: tools/sv_paldea.py writes each plant's density grid over the region (1311 x 1311 bytes, zlib, plants.bin, 186 KB) +
  settings in paldea.json `plants`, and sv_paldea.gd grows them in 16 m chunks inside each plant's draw distance (nearest
  first, ~3 ms a frame; everything within 40 m before the first picture), every clump within 30 m and a third beyond (the
  rest in a MultiMesh hidden past 30 m). ~13k clumps in view on Poco Path, ~125k built. Wild Pokemon's tall grass = main_grass
  density > 0.45. Saturation boost removed; wind-lit tips back up (matched to the screenshot).
- Scarlet's program decrypted (1 Dec 2026, owner: "decrypt the files because we will need the code ... like Ultra Moon").
  Steps: keys from the owner's Drive (prod.keys 15vXkYPq1MD7q1MDiVPoZv_FWzjvoyvZA, title.keys 1pFhkzp6w-v6_hq976FY_7sZLJIvOC5tS,
  still link-shared) curl'd into ~/.switch (chmod 600, never printed) -> prod_clean.keys (only 32/64-hex keys + eticket/
  modulus lines); the 4.0.0 update .rar from GoFile JQZfAv (gf.js gets the token; 5.2 GB, 57 MB/s) -> 7zz -> the NSP is a plain
  PFS0 (split in Python) -> program NCA 7e5b9bbf... -> `hactool -k prod_clean.keys --titlekey=<ticket bytes 0x180..0x190>
  --exefsdir=exefs <nca>` (title.keys has no entry for the update; without --titlekey the exefs reads "corrupted") ->
  `hactool -t nso --uncompressed=main.raw exefs/main` (no keys needed). Keys and NCAs deleted afterwards; the program stays
  ephemeral in /tmp/svx (never commit it). exefs: main (the game, NSO build id 421C5411B487EB4D, .text 0x0-0x3440000 = 52 MB
  ARM64, .rodata 0x3440000-0x4383000, .data to 0x46eb868), sdk (Nintendo SDK), subsdk0 (a middleware library), rtld.
  Unlike Ultra Moon (CRO modules kept C++ names) main is STRIPPED: 68 exported symbols, all libc++ / nn. What survives:
  ~44.5k rodata strings (material / shader setting names such as GrassNearBegin / GrassHealthyColorThreshold, data file paths),
  ~1.5k RTTI class names (Havok hk*, gfl / trinity classes). So the way in is string and RTTI cross-references
  (ADRP + ADD to a string -> the function using it), not names. First payoff: audio/fb/bgm/{bgm_layer, bgm_transition_rule,
  bgm_transition_override}_array.bin (romfs) carry real Wwise event names (PLAY_BGM_FIELD, PLAY_BGM_D030, PLAY_BGM_TI_VS_*...);
  FNV-1 32 of the lower-cased name finds them in BGM.bnk (checked: PLAY_BGM_FIELD, _FIELD_SDC01, _D030, _TI_VS_GYM_LEADER), so
  Scarlet's own music can now be traced event -> HIRC -> streamed .wem.
- What the code does (1 Dec 2026, owner: "we need to be able to know what all the code does, like we did for Ultra Moon"):
  `tools/sv_code.py` (index / find / func / callers / callees / class) + tables in decomp/scarlet/ (README there). Functions from
  .eh_frame_hdr FDEs (exact starts + sizes), R_AARCH64_RELATIVE relocs applied, PLT stubs named from JMPREL (`imp:`), vectorised
  BL / B / ADRP+ADD|LDR scan (792k calls, 779k address uses), RTTI typeinfo (name ptr at +8, si base at +16, vmi entries) +
  vtables ([offset_to_top][typeinfo][fns]) -> `Class::vfN`, assert calls (nn::diag::detail::AbortImpl: x0 condition, x1
  __FUNCTION__, x2 file, w3 line). Index cache: <main.raw>.index.pkl (5 s to rebuild). The GAME LOGIC is Lua 5.4 bytecode
  (Haxe output) in romfs script/lua/bin/release/{main,main_dynamic,dll_*}.blua: stripped, identifiers hashed (64-bit = FNV-1a 64
  with Game Freak's basis; 32-bit f/c names: scheme unknown); the C++ exposes ~10k functions to it by those names.
- Decompiled everything (1 Dec 2026, owner: "Decompile everything"): the output is game code and this repo is public, so it
  lives in the PRIVATE Pokemon-Game repo, `Reverse Engineering/Pokemon Scarlet/decomp/` (lua/*.lua.gz: all six scripts,
  37,843 functions, each `-- @fn <path> [ok]  Class.method`; cpp/NNNNNN.c.gz: all 178,465 C++ functions from Ghidra, 14
  failed). Tools here: tools/sv_luasplit.py (one chunk per function, wrapped in a synthetic main, through
  tools/unluac/UnluacBatch.java; unluac alone aborts main.blua), tools/sv_luanames.py (labels + names from
  decomp/scarlet/lua_names.tsv, 3,821 names, ~22% of uses), tools/fnv_gf_crack.c (prefix x suffix FNV hasher for more
  names), tools/ghidra/SvDecompileAll.java (~1.7 h headless). Steps in decomp/scarlet/README.md. The battle rules are in the
  linked `battleLogic` library (asserts name nuget_battleLogic_build_s2; functions roughly 0xe0f040..0x2d3f17c); the Lua only
  starts battles / throws balls. Script classes are full Haxe paths (main.battle.BattleManager).
- Saved (1 Dec 2026, owner: "save everything since my repos are private"; NOTE this repo, Pokemon-RPG, is PUBLIC, so game files
  go only to the private Pokemon-Game repo): `Reverse Engineering/Pokemon Scarlet/` there now holds the decrypted exefs
  (`exefs/main|sdk|subsdk0`, compressed NSOs: `hactool -t nso --uncompressed=main.raw exefs/main`, no keys), the Lua bytecode
  (`lua_bytecode/*.blua`), and every decompile (decomp/lua, decomp/cpp, decomp/sdk, decomp/subsdk0; all failures resolved:
  11 by SvRetry, 5 kept as annotated disassembly). Code work no longer needs the keys or the GoFile download.
  The romfs (9.3 GB: arc/data.trpfs + trpfd, audio, demo...) is in the PRIVATE R2 bucket `wayfarers-private` (public access
  off; owner's pick 1 Dec 2026, ~$0.15/month) under `scarlet/romfs/`: `python3 tools/r2_private.py down scarlet/romfs
  /tmp/sv/romfs` (pip install boto3; S3 credentials derived from CLOUDFLARE_API_TOKEN; resumable, skips files already the
  right size). Never put game files in the public `wayfarers-road` bucket.

## 🏔️ Legends Arceus (Hisui) as a second source (1 Dec 2026, owner's upload)
- v0 XCI from the owner's pixeldrain link (https://pixeldrain.com/api/file/Xmxq1HeM?download, zip); a cartridge image, so
  hactool needs only prod.keys (no title key): `-t xci --securedir`, then the 6.4 GB program NCA `--romfsdir --exefsdir`.
  Keys deleted afterwards. romfs (6.1 GB) + exefs saved in the PRIVATE bucket: `python3 tools/r2_private.py down
  legends_arceus/romfs /tmp/la/romfs`. Never in this public repo.
- Same Trinity file formats as Scarlet, in a different container: `.gfpak` ("GFLXPACK"), read by `tools/la_gfpak.py`
  (`Pack(path).file(full path)`: files are keyed by FNV-1a 64 of the FULL path with Game Freak's basis, e.g.
  `bin/pokemon/pm0025/pm0025_00_00/mdl/pm0025_00_00.trmdl` in `bin/archive/pokemon/pm0025_00_00.gfpak`; folders key file
  names too). `sv_model.convert(pack, path, out.glb)` works unchanged: Pikachu converts with its colours.
- Fixed in sv_model.bake_layers: PIL premultiplies RGBA by alpha when resizing, and the colour-layer masks' alpha is 0 in
  Legends Arceus (and Pokémon in general), so every Pokémon came out white; channels are resized one by one now.
- Terrain DECODED (`tools/la_terrain.py`, its docstring has the formats): each area (area00 Jubilife, 01 Obsidian Fieldlands,
  02 Crimson Mirelands, 03 Cobalt Coastlands, 04 Coronet Highlands, 05 Alabaster Icelands) = one 1024 x 1024-unit tile:
  `<area>_0_0_heightmap.bntx` (R32 float 0x1405, or R16 FLOAT 0xa05 in area00 / area05; the Icelands' is 2049 wide) x the
  trtrr's height scale (table 1 field 2), splat = 2-layer BC7 array of 8 weights for the 8 SplatColor layers of the
  `<area>_0_0.trmtr` Terrain material, water = the mesh `ground_<area>_water01` in bin/archive/field/model/pack/ha_<area>.gfpak
  (lakes and rivers at several heights). `--game` writes the Scarlet-land scene's formats into game/assets/sv/hisui_<area>/;
  scenes/la_hisui.tscn (scripts/la_hisui.gd extends sv_paldea.gd, whose PDIR is now a var, layer count and per-layer repeats
  come from paldea.json) shows them; field Menu -> "Hisui: ..." (v0.4.44).
- Objects (v0.4.45): placements are in bin/archive/field/resident_release.gfpak: member 81 = object catalogue (id = FNV-1a 64
  of the model base name -> model / collision paths), per area one object list + one resource-object list (ore crystals,
  shakeable trees): `PLACEMENTS` in la_terrain.py (members found by decoding every one). Entry: 2 = catalogue id, 4 (or 3)
  = [transform {7 position, 8 rotation degrees, 9 scale}]. Trees: trtrr field 4 {0 model, 1 [SrtInstanceBuffer .trins]}.
  Ground plants: trtrr field 6 (Scarlet's plant fields, tools/sv_paldea.plant_fields) + 5 detail maps of 2048 x 2048 x 4
  (0.5 unit a texel). Models: area terrain pack, area model pack, resident_bg_parts_model.gfpak (resource objects), loose
  bin/field/model/pack, other areas' packs (la_terrain.Models). Rivers and ponds are PLACED objects (ground_<area>_waterNN)
  besides the big water sheet; their normals hold flow data, so la_hisui.gd draws all water with a straight-up normal.
  LA's Grass shader cuts out by texture alpha without EnableAlphaTest (sv_model: MASK when the texture has see-through
  pixels). Walking: oriented boxes per solid object (paldea.json `blockers`; none for landforms > 40 m), trunks, and
  water.bin (512 x 512 water surface heights, 2 units a cell; deeper than 0.3 = blocked). Models: build/la/la_<name>.glb ->
  `bash tools/r2_upload.sh build/la sv/v4` (507 files, 306 MB). The reddish dirt in the Fieldlands is the game's own soil01
  texture (sRGB, checked); it reads mauve only through distance haze.
- Legends Z-A (1 Dec 2026): base v0 NSP (owner's GoFile YGKK0a, with a newer prod.keys in its "22.5.0 keys" folder) +
  update v2.0.2 (GoFile 4q1sgl; 2.0.0 also sent, cl7LBb). Z-A's updates use the COMPRESSED patch storage: hactool (even
  patched) writes scrambled data (data.trpfd breaks at byte 13216). `tools/libhac_merge/` (C#, LibHac 0.19.0 from NuGet,
  `apt-get install dotnet-sdk-8.0`; `dotnet build -c Release`) merges them correctly:
  `merge ~/.switch/prod.keys ~/.switch/title.keys <base.nsp> <update program .nca> <out dir>` (title.keys = "rights id =
  title key" lines built from each .tik: rights id at 0x2A0, key at 0x180). Result: romfs 5.6 GB, same trpfs / trpfd layout
  as Scarlet, so sv_trinity.Romfs + sv_model work unchanged (Pikachu converts; Lumiose models under field/model/t1/...:
  t1_b buildings (Prism Tower t1_b_prism_ed3), t1_ar, t1_pl, t1_g, t1_i interiors). Pokémon at
  `ik_pokemon/data/pmNNNN/pmNNNN_FF_00/pmNNNN_FF_00.trmdl`. Prism Tower renders with washed-out colours (materials to check).
  Private bucket `legends_za/`: za_base_v0.nsp, za_romfs_v2.0.2.tar (romfs + base exefs), update_v2.0.2/ (NCAs + exefs).
- Legends Arceus' backup is one tar: `legends_arceus/la_romfs.tar` (romfs + exefs; the per-file copy under
  legends_arceus/romfs is partial, ignore it).
- ⚠️ 1 Dec 2026: hactool run WITHOUT `-k` on a romfs image loaded ~/.switch/prod.keys and its warnings (key names AND values)
  were grepped into the chat; a later `--listromfs` output also showed the update's title key. Always send hactool's
  stdout AND stderr to files and filter hex before showing any line.

## 🧭 Menus exactly like Legends Z-A (v0.4.46, owner 1 Dec 2026: "the menus need to be exactly like ... Legends Z-A")
- `tools/ui2d.py`: Nintendo ui2d (BFLYT v9 / BFLAN) -> JSON + PNG. Z-A's UI packs hold SEVERAL SARCs (one per view): extract
  every SARC in a pack (`rf.pack(i)`, magic SARC), export each into the same archive dir, then `python3 tools/ui2d.py --index
  game/assets/ui2d` (keeps each texture once, drops unreferenced ones, writes tex_index.json {texture: archive}). Archives:
  main_menu, bag, box, status, pokedex_list / pokedex_top, map, option_top, option, title_menu, player_select, common_bg,
  information, msg_itemget, opguide (23 MB). BRTI +0x58 = channel selectors (BC4 ^s = white + red as alpha, BC5 ^t = grey R +
  alpha G): `sv_bntx.apply_channels`. ali1 extra = u8 align_h (0 left, 1 centre, 2 right, inside the pane's box), u8 align_v,
  f32 spacing, u8 flags[2] (flags[1] = vertical). Part property usage byte 1: 8 translate, 16 size, 32 scale, 64 rotate,
  128 alpha; a replacement pane's material indices point into the OUTER layout. Text: `tools/za_text.py` -> game/data/za_text
  (Z-A's English common tables; text_id "table.mstxt:label"; "ダミー" = empty).
- Runtime `game/scripts/ui2d.gd` (Ui2d: make, part, pane, play(name, loop, at, hold), settle, clone_part for list rows,
  msg, texture via the index) + `ui2d_pane.gd` (Ui2dPane: canvas shader lerp(black, white, texel) x corner colours, gauge
  masks as a slid edge (tex2_mode 1), blend add / mul; windows lay children out from their left edge; long text shrinks to its
  box; "dummy" textures are runtime placeholders; force_hidden / force_shown / tex_lock for menu code). Godot's fragment COLOR
  already holds the texel: use the vertex colour (varying) or textures apply twice.
- `game/scripts/za_menu.gd` (ZaMenu, opened by sv_field `_open_menu`, Menu / Back closes or goes back): screen stack
  {L, rows, tap, lr, touch, drag, bg, scroll}; backdrop pages use common_bg with a blurred capture of the field (Z-A's
  C_capture). Main menu (6 buttons: Pokémon, Bag, Pokédex, Trainer Card, Map, Settings with Z-A icons; party strip with HP /
  EXP gauges; money; info panel = location / play time / dex / badges), Help & Settings (Settings, Save Progress, Back to
  Title), Settings (option_gamesetting rows cloned; choices + 0..10 gauges), Bag (satchel: 9 tabs carry our pockets, item
  list scrolls, use Potions on a party slot), Summary (status_top: party row, 3D model in a SubViewport via ModelCache, info /
  moves / stats radar from base stats / memo), Pokédex (pokedex_list 7x5 cards over Kanto 151, seen / caught, 3D model of the
  selected one), Map (map frame over assets/sv/pallet/map.png, Z-A player marker, drag), Trainer Card (player_select_confirm
  with the Scarlet player model).
- Title (`sv_title.gd`): Z-A's title_menu_00 glows over title_bg.jpg; Z-A's logo is NOT used (trademark): "The Wayfarer's
  Road" drawn in its place; the list window = option_top layout (Continue / New Game / Test areas).
- Gaps: Pokémon icons only for species Scarlet has (others show a Poké Ball; Ultra Moon's a/0/6/2 holds all icons as FLIM
  RGBA5551 64x32, two per file, index != dex: not decoded yet); boxes; item detail art; the info popups.
- Test scripts: /tmp/la/gt/zmenu.gd (args out w h [down|help|settings|bag|status0-3|dex|map|card]), tshot.gd (title).
- v0.4.47 fidelity pass (owner: "perfect replicas of how they act and look"): Z-A's fonts per pane (`tools/za_fonts.py` ->
  Univers Next Pro Cond / BoldCond + or_font_eng, `tools/za_bmpfont.py` -> DIN bitmap sheets in assets/fonts/za_din; BFFNT v4
  sheets are a BNTX stored bottom row first; system*.fcpx = Univers, bmp_din_* / bmp_num = DIN; `scripts/za_font.gd`), never
  committed. Z-A's menu sounds (`tools/za_ui_sounds.py`: UI.bnk HIRC event -> action -> sound -> embedded WEM, vgmstream built
  from source at /tmp/vgmstream, -> assets/sound/za_ui/*.ogg; cursor move = PLAY_UI_COMMON_SELECT, found by hashing names,
  FNV-1 32 of the lower-cased event name). ZaMenu.sfx(event). Cursor part pinned to the focused button's N_cursor anchor,
  layout + button "keep" loops, key_select + DECIDE before an action, scissor panes clip (CLIP_CHILDREN_ONLY).
  The .truiv view files (FlatBuffers of UIKit Body / GridPanel / Button / Cursor / Gauge / Shortcut / OptionGuide + sound
  event names) describe each screen's controls; not parsed field by field yet.
- v0.4.48: window panes drawn as ui2d does (window flags bits 2-3 = frame mode: 0 around, 1 horizontal caps + content, 2 caps
  with the left cap's inner edge stretched; one frame = mirrored for the other corners / the right cap; flips 0 none, 1 H,
  2 V, 3/4/5 = 90/180/270; frames are child "frame" panes with their own materials, animated through the material
  tracks). Part properties: usage byte 2 says what a replacement pane brings (pictures 1 / 2 = material + colours + UVs;
  text 1 = the line); text replacements always bring their colours. Button-guide bars (cmn_opguide_parts_00, animations
  button_a / b / x / plus / minus pick the glyph) shown on Help & Settings and Settings and tappable; the main menu's bar
  (A_opguide_00) stays hidden as the layout has it. `tools/za_truiv.py` dumps .truiv views (grid sizes, cells, per-panel
  sounds); buttons are bound to parts by the screen code, not in the file.
- v0.4.49 (owner's Z-A screenshots as ground truth): (1) ui2d child placement: with no parent-origin bits a pane is placed from
  its parent's own origin point, not the parent's centre (icon drop shadows, the header's icon box, scissor fillings; it also
  removed a stray glow block on the main menu). (2) Window flag bit 1 = the frames take the window's vertex colours (the green
  pocket bubble). (3) ZaMenu `_apply_bar`: Z-A's shared opguide/cmn_opguide_00 over every page from sc["bar"] {title = ptn_title
  frame (4 ITEMS, 7 SUMMARY ...), money, items [[button anim, label, cb]] packed to the right edge}; main menu L Help & Settings /
  R Save Progress / B Close, satchel ITEMS + money + Favorite / Back + bottom-left "Type order" (N_sort). (4) Satchel: only
  Medicines, Key Items and pockets you carry something in, centred at 66 px; bubble fits its word; L / R button marks; empty
  pocket = "This pocket is empty.", no cursor, no white header; + Favorite stars an item (Save.data.favorites). (5) Text: boxes
  tall enough for two lines word-wrap at their width (others shrink); Univers drawn at 0.89 width, lines 1.25 heights apart
  (measured on the screenshots); bitmap DIN glyphs drawn only within their cell; glyphs missing from the DIN sheets (₽ = U+E300)
  come from or_font. Money shows "\ue300" + number. (6) MENU title lit via main_menu_top_00 ptn_menu frame 0; no party = no
  party strip / title. Not done: Y Swap Held Items (no held items yet), the status page's Poké Ball fallback icons draw white.

- Decoding pass (2 Dec 2026, owner: "do all 4"): (1) `tools/za_truiv.py --all <romfs> game/data/za_views` = all 83 .truiv views
  as JSON (components {type, name, class, settings, children}; empty strings kept = default sounds). There are only 83: the save
  card (view_main_menu_report_00), tips_top, option_controlsetting, status_top, pokedex_bg, message windows, transitions, shop, hud;
  the main menu, bag, box and Pokédex list have NO view file (their behaviour is in the C++). (2) Menu code: Z-A's four Lua
  scripts are story events only (decompiles in the PRIVATE Pokemon-Game repo, `Reverse Engineering/Pokemon Legends Z-A/`); the
  menus are C++ in exefs main (text 0x0-0x2fc7250, rodata to 0x39e1000, pointers packed as RELR with base 0, so they read as-is;
  UI names sit in data pointer tables). Ghidra headless decompiles it into that private folder. (3) `tools/za_ui_export.py <romfs>
  game/assets/ui2d <app> <folder> ...` exports every SARC of a UI pack (`arc/uidata<app>.arc.trpak`, or a view pack ending
  .truiv); 15 more folders (tips, msg, shop, hud, transition, money_window, quest_info, battle ...), then `ui2d.py --index`.
  (4) `tools/usum_icons.py /tmp/um game/assets/sv_ui/um_icons.png` = all 807 Ultra Moon box icons by dex (64 x 32 cells, figure in
  the middle 40 x 32). Icon files are NOT in dex order: the game's table (read by app::tool::PokeIcon::GetResourceIndex, VA
  0x5bdd50, file = VA - 0x100000, 16 B per species: icon, female icon, form table, female form table, counts) says which file is
  which. BFLIM footer byte imag+0x0F = 4 means stored rotated. ZaMenu.poke_icon uses them where Scarlet has no icon.

## 🟡 Let's Go Eevee as a source (2 Dec 2026, owner's upload; Oak's lab, v0.4.51)
- v0 NSP from the owner's pixeldrain link (rar, stored) -> PFS0 split in Python -> program NCA with hactool, prod_clean.keys +
  `--titlekey` from the .tik (bytes 0x180..0x190, never printed). romfs 4.3 GB + exefs in the PRIVATE bucket:
  `python3 tools/r2_private.py down lets_go_eevee/romfs /tmp/lge/romfs`. Keys deleted afterwards. (⚠️ 2 Dec 2026: the first
  "backups" of Let's Go, Mystery Dungeon and Shield uploaded NOTHING: `up` was given a .tar file and only walked folders. Fixed:
  `up` now takes a file too and refuses an empty source. Redone as folders: lets_go_eevee/romfs, mystery_dungeon_dx/romfs,
  pokemon_shield/romfs_v1.3.2.)
- Field maps: romfs/bin/field/model/<map>/<map>NN_00.gfbmdl (+ _floor/_wall/_zone .gfbcol collision), textures in
  romfs/bin/archive/field/<map>.gfpak (GFLXPACK, BNTX; la_gfpak reads it, needs `pip install lz4`). Pallet Town = town001
  (area02), its rooms t001r01 (player house), t001r02 (rival), t001r03 (Oak's lab, model t001r0301_00).
- `tools/lge_model.py <gfbmdl> <gfpak> <out.glb>`: the GFBMDL FlatBuffer (fields in its docstring; Sword / Shield use the same
  format), groups placed at their bone's world transform, output in metres (the files are cm), base texture from sampler
  Texture01 / TextureMap01 (Reflection_tex / HighlightMap / lightToonTable are the game's shader inputs, not the colour), drop
  shadows (shadow01) as black alpha, light cones (bm_comlight) as faint glows. Uploaded as R2 `sv/v4/lge_t001r0301.glb`.
- The lab replaces the Area Zero stand-in: room floor x 1..11, z 1..12, door mat (6, 11.4), Poke Ball table x 7.7..10 z 3..4.
  sv_pallet spawn (6, 0, 10.3), field Oak (8.7, 0, 4.7); sv_intro SPOT (6, 0, 5) in the aisle between the bookshelves.
  Indoor collision skips blended meshes (`_see_through`). Let's Go's look is flatter than Scarlet's; the room is used as is
  for now (owner to judge). Emission maps aren't drawn yet (SvAssets' standard shader has no emission).

## 🦊 Mystery Dungeon Rescue Team DX as a source (2 Dec 2026, owner's upload; not used in the game yet)
- Base v0 NSP (pixeldrain) decrypted like Let's Go; the 1.0.2 update was not applied (assets only). romfs 2.1 GB + exefs in the
  PRIVATE bucket: `python3 tools/r2_private.py down mystery_dungeon_dx/romfs /tmp/mdx/romfs`.
- It is a Unity game: romfs/Data/StreamingAssets/ab/*.ab are asset bundles (`pip install UnityPy`). Names are Japanese romaji
  (pikachuu, fushigidane, rizaadon). Per species (~496 incl. Unown letters and Megas): `<name>.ab` = the face portrait sheet
  (1024 x 1024, 6 x 6 cells of 160 px, ~20 expressions, the rest placeholders marked 特殊NN), `<name>_00.ab` = the 3D model
  (SkinnedMesh, body / eye / mouth textures, event animations), `_10` = an alternate. `pegawde_cNNN_<name>.ab` = small pixel
  sticker sprites (a few frames, ~250 species; NNN is not the dex number).
- Portraits in the game (v0.4.52): `python3 tools/mdx_portraits.py /tmp/mdx/romfs <out>` -> <dex>.webp (960 x 640, 6 x 4 cells of
  160 px) for 413 species, uploaded to R2 `portraits/v1/` (`bash tools/r2_upload.sh <out> portraits/v1`). Bundle -> dex comes from
  the names (Game Freak romaji of the Japanese names; katakana from PokeAPI's pokemon_species_names.csv converted once, 11 by hand)
  in tools/mdx_dex.json: DX's pokemon_data_info.bin numbers species in its own order, NOT the dex. Autoload `Portraits`
  (scripts/portraits.gd): `await Portraits.face(dex, "joyous")` -> AtlasTexture or null (no portrait / offline), cached in
  user://portraits/v1/; EXPRESSIONS lists the 20 cells. Used in sv_intro: the candidate's face (normal) at "Is that your choice?"
  and the partner's (joyous) at "has chosen you as well!". 180 of the 348 partner species have one.

## 🛡️ Pokémon Shield as a source (2 Dec 2026, owner's upload)
- Base v0 NSP + update 1.3.2 (pixeldrain; the Expansion Pass download is only the unlock ticket, the DLC areas are in the update)
  merged with tools/libhac_merge (title.keys built from both .tik files) -> romfs 13 GB, backed up in the PRIVATE bucket:
  `python3 tools/r2_private.py down pokemon_shield/romfs_v1.3.2 /tmp/swsh/romfs`. Keys deleted after.
- Pokémon: romfs/bin/archive/pokemon/pmNNNN_FF.gfpak (875 packs): GFBMDL models (normal + `_rare` = shiny textures), BNTX
  textures (_col colour, _amb, _nor, _emi), animations. `tools/lge_model.py` converts the model with its colours (material
  sampler Col0Tex; vertex colours of Poke* shaders are data and are left out; vertex format 8 = u8 unorm weights).
- Pokémon in the game (v0.4.53): `python3 tools/swsh_models.py /tmp/swsh/romfs <out> [dex...]` writes `<dex>_0[s].glb` + `.json`
  in the Ultra Moon pipeline's shape, uploaded to R2 `models/v3/sw/` (`bash tools/r2_upload.sh <out> models/v3/sw`); the list of
  converted species is game/data/swsh_models.json (488 of the 809; Galar-only species and forms left out). `ModelCache.key_for`
  returns `sw/<dex>_0[s]` for those, the old Ultra Moon key otherwise. Findings (each checked on renders against Pokémon HOME,
  which uses these models): skinned joints = bones with field 1 type 1, in bone order; bone euler applied Z*Y*X; centimetres
  (positions + translations scaled 0.01, NOT a scaled root node: Godot's skinned bounds ignore it); .gfbanm = the Trinity
  .tranm layout (sv_anim reads it; material tracks at field 2); colour UV = uv * ColorUVScale + ColorUVTranslate + ColorBase
  (the eyes' ColorBaseU -0.5 puts both eyes on one atlas column), V running up the image, sampler params field 1 / 2 = U / V
  wrap (2 = mirror: baked as double-size images); eye01 / mouth01 are TABLES (8 cells of 20 frames), not clips: cell 0 = open
  (what the game's idle sets), blink = cells 3, 1, 3 (sidecar 'blink', PokemonModel._blink every 2-5 s); Layer1Enable + LyCol0Tex
  = an iris under the eye where the base alpha is 0 (sidecar 'layers', shaders/swsh_layer.gdshader); PokeFire* shaders (Charizard's
  flame) have no texture: drawn as an orange glow; materials double-sided (wing membranes are single surfaces). Motions:
  battle_00 / field_00 = ba10_waitA01, field_02 = fi20_walk01, field_03 = fi21_run01, happy = kw32_happyA01 (Pokémon Camp emotes
  kw* are all there for later). Not yet: the eyes' iris look-around tracks, emission maps, the outline pass.

## 🌍 OWNER'S RULE (2 Dec 2026): every region is OPEN WORLD, like Paldea / Hisui
- Kanto first (all of it), then every other region we build: one continuous, seamless land per region (no town / route maps
  joined by screens), built the way Paldea is: a height-map terrain with Scarlet's ground layers, Scarlet / Legends Arceus trees,
  grass, rocks and water, towns at their real places with Scarlet-style buildings. Layout comes from the region's own games
  (Kanto: Let's Go's field models and collision for where every town, route, building, fence and tree line goes; HGSS / FRLG for
  anything Let's Go lacks), rebuilt in the Scarlet / Z-A look (Let's Go's own art is never shown directly). The land around the
  player streams in as they move (a phone can't hold a whole region), no loading screens.
- Flying = the mix the owner picked: ride your own large flying Pokémon and fly freely over the land, landing anywhere
  (Let's Go); glide off heights, climb and dash on the ride, and tap a visited place on the map to fly there with a short take-off
  / landing instead of a loading screen (Scarlet). Riders: Flying types over a size threshold plus some Dragons.

## 🪐 The planet: every region on one world (owner, 2 Dec 2026) — read WORLD_PLAN.md
- Owner's picks: regions scaled to Scarlet's size (Kanto x3 across, heights x2), each region where its real-world inspiration is
  with the oceans shrunk, the map wrapping east-west (64 x 40 km, `game/data/world.json` holds the region centres, also the
  planned ones). WORLD_PLAN.md = coordinates, tiles, streaming, flying, order of work.
- Kanto layout: `tools/lge_kanto_layout.py` fits Let's Go's 10 areas (bin/archive/field/areaNN + forest) together from their gate /
  dungeon connections (split routes road002_1/_2 etc.; loops close within ~10-20 m) -> `game/data/kanto_layout.json`.
- `tools/lge_kanto.py <Let's Go romfs>` -> `build/world/kanto.npz` (2048 m grid = 4 x 4 tiles): Let's Go meshes sorted by shader
  (FieldGround = ground + layer from the material's ground texture by vertex brightness; Cliff / Rock; Water; Tree canopy -> Scarlet
  trees ~6 m apart; Grass = tall grass), seams and edges filled with hills (or ocean where most real ground nearby is under water),
  edge sloping into the sea. Let's Go art is never shown.
- `tools/world_tiles.py` -> `build/world/v1/<tx>_<tz>.wt` (one file per 512 m tile: heights + lod1/lod2, water, splat PNG, trees,
  grass) + `game/data/world.json` (tile index with hashes, fly points = towns) + `game/assets/sv/world_layout.json`; upload with
  `bash tools/r2_upload.sh build/world/v1 world/v1` (public R2). Bump VERSION when the format changes.
- `scripts/sv_world.gd` (scenes/sv_world.tscn; title "Kanto (open world)", field Menu): extends sv_paldea.gd, streams tiles within
  1.1 km (cache user://world/v1, hash-checked), ground pieces 128 m (2 m detail within 260 m, else 8 m), sea plane + floor following
  the player, grass from the tile grids, Kanto wild table. Flying: Fly chip (party Flying type >= 1.5 m or a big Dragon, else a
  borrowed Charizard), Rise / Dive (held chips, TouchControls.chip_held) / Dash (stamina), Land on flat dry ground, glide off drops,
  climb steep slopes, "Fly to..." visited towns (within 90 m = visited, Save flags visited_<town>) through a cloud layer at 350 m while
  the target tiles stream in. Not yet: floating origin + x wrap (needed past ~8 km), towns' buildings, people, signs, per-route wild
  tables, the Z-A map screen for flying, flying motions per species.
- Kanto's towns (v0.4.56): `python3 tools/lge_kanto_towns.py <Let's Go romfs> <Scarlet romfs>` reads Let's Go's
  bin/archive/field/placement.gfpak (per zone: section 4 doors (field 9 = destination t001r01 / pc / fs / gym, field 10 = door
  model), 1 people, 17 look-at spots, 5 decor; transform = .table(0).table(0) fields 0-8 position cm / rotation deg / scale) and
  the town scripts' text (bin/message/English/script/townNNN.dat + .tbl labels; Gen 7 cipher, 0x0010 commands, 0x000A / 0xE000
  line breaks), and writes houses / people / signs / models / rooms + the spawn (player's doorstep) into
  game/assets/sv/world_layout.json (tools/world_tiles.py keeps them): one Scarlet building per Let's Go door (STYLE per town,
  lab = t01house02, Pokemon Center = Scarlet's open-air stand + machine / tablet props), placed door - facing x model depth,
  turned with the door (`rot`, radians, front = +z); houses get a Paldea room (player a_t01_i01, others a_com_house_a01..03);
  people = townsfolk by role from the label, with the town's own lines; signs at the look-at spots. 93 buildings, 155 people,
  51 signs (Indigo Plateau has none yet). sv_world.gd: rotated buildings, oriented boxes in blocked_at (`_in_building`, 16 m
  cells; trees inside / within 3 m skipped), INTERIORS from the rooms, doors only for buildings with rooms, `_exit_at` (new
  hook in sv_field) leaves along the door's facing, streaming and the sea pause indoors. Models in R2 sv/v4.
- Kanto rooms, staff and routes (v0.4.57): Gyms enter Scarlet's gym lobby (`a_com_building_a01..a04`, tinted per type; Pewter
  gets `a_t03_g01`, the League-crest lobby: GYM_ROOM), Poké Marts and the Indigo Plateau building Scarlet's store room `a_t10_i01`;
  house rooms get their residents from Let's Go's own room scripts (tNNNrMM*.dat), Gyms a guide (gym_01 + gym_03 advice), the leader
  (name from the statue line; "battles aren't in the game yet") and a receptionist, the statue as a sign inside (signs and people
  take `room` = the building key, placed at IN_AT + room coordinates; ROOMSPEC holds each room's spawn / heading / staff spots).
  Pokémon Centers (v0.4.59, owner's pick: Legends Z-A's): `python3 tools/za_pokecen.py <Z-A romfs>` -> build/sv/za_pokecen.glb =
  Z-A's corner Center (field/model/t1/t1_b/t1_b_pokemon_center/: out facade, in shell, komono counter + shelves, machine placed
  behind the counter at MACHINE_AT; found through the model paths listed in Z-A's world/ik_obj_template files, not the trpfd pack
  names). The same model stands in town (rotated a - 45°: its arch faces (1, 1); `face` = the door's real facing for _exit_at; walls-only
  bounds PC_BOUNDS so the arch corner stays reachable) and is the room (spawn inside the arch, floor y 0.5, nurse tr1510_villagerf
  behind the counter, Let's Go's tNNNpc01 visitors). Z-A's romfs (data.trpfs/trpfd) streams out of the private tar with
  scratchpad za_get.py pattern (tarfile r| over boto3 get_object).
  People with `action`: "heal" (party HP / status /
  PP restored, Platinum's SEQ_ASA jingle, then `after` lines) and "shop" (clerk tr1380_villagefs: a buy list from `shop` item ids,
  MART stock per town, ₽ from Save.data.money, SEQ_SE_DP_REGI till sound); sv_field `_run_action` / `_npc_action` / `_say`.
  Routes: layout `routes` {road001..: {name, pts (sample points of everything Let's Go placed in that zone), wild (FireRed's land
  table: pokefirered slots 20 20 10 10 10 10 5 5 4 4 1 1, levels, real heights from Pokemon-Game data/pokemon/pokedex.json)}};
  sv_world `route_here()` = nearest sample point within 250 m, `_wild_pick` uses its table; towns (circles around their doors +
  15 m) have no tall grass and no wild Pokémon.
- Legends Z-A camera + rooms + town decor (v0.4.60, owner: "use Z-A's camera", "pull missing interiors from Z-A, Violet,
  Arceus", "fix prop placements"). Camera: Z-A's own numbers from world/ik_data/field/camera/field_camera (pack
  `arc/worldik_datafieldcamerafield_camerakillCamera.bin.trpak`: 4 BFBS schemas + 4 FieldCamera FlatBuffers; read them with
  the schema's field order, scratchpad zacam.py pattern; the 772-byte file is the player's camera): look-at 1.5 m
  (collision.trackingTargetOffset), turn 120 / 75 deg/s, pitch -60..60, auto-turn behind 67.5 deg/s after 0.35 m and 0.7 s,
  pull-in speed 10, 0.3 m over water. The base distance / FOV are in code, not data: ZA_DIST 4.6, ZA_FOV 50 (sv_field.gd
  ZA_* consts, `pitch` var, drag turns pitch too, `water_at` hook). Rooms: Z-A's t1_i rooms come furnished (props baked in);
  `field/model/t1/t1_i/<r>/<r>.trmdl` exists for t1_i001(_2.._6), 003, 004a-d, 005, 006_1-3, 007a, 008_1, 011, 012_1/2,
  014_1/2, 015 (found by hashing guesses). Used: t1_i015 = Poké Marts + Indigo (counter right, clerk at (3.1, 2.0)),
  t1_i006_2 = Oak's lab (world, sv_pallet, sv_intro: the Let's Go lab is gone), t1_i005 / t1_i001_3 / t1_i001_5 mixed with
  Scarlet's three house rooms (ROOMS). All floors y 0, entrance gap in the +z wall; spawns found with a floor probe
  (raycast grid, scratchpad za/probe.gd). `lge_kanto_towns.py <lge> <sv> <za>` converts them (MAX_TEX 512, ~9-15 MB each).
  Decor: Let's Go zone sections 2 / 5 (flowers*, grass0N, iaigiri_tree, town011_lamp) -> layout "decor" (flower patch = 5
  Scarlet flowers, grass -> pampas / bush, cut tree -> bushtree (blocks 0.8 m), lamp -> Z-A t1_b_justice_lamp01 (za_lamp01,
  blocks)); never within 2 m of a door; sv_world `_decor()` = MultiMeshes via `_instance`, blockers in `_dblock` (kept when
  tiles stream out). Most of a Let's Go town's fences / ledges are baked into its map mesh, not placed, so they aren't props.
- Bigger Kanto (v0.4.60, owner: "routes and towns too small, like Sword and Shield"): tools/lge_kanto.py `warp()` maps Let's
  Go cm to grid metres at SCALE 9 (0.4.61: towns too, TOWN_SCALE 9; with towns smaller than routes the land between two wide routes pinched into a bow tie at Fuchsia; the warp code and the per-town rounded rectangles in kanto_warp.json stay for a later per-town scale) (town middle + mean half extent of its
  Ground, cosine blend over BLEND 30 Let's Go m; written to build/world/kanto_warp.json and read by lge_kanto_towns.py's
  to_world, so run lge_kanto -> world_tiles -> lge_kanto_towns -> world_tiles). N 6144 (144 tiles), VSCALE 3. Big blurs go
  through `blur()` (downsampled) and the made-up land's distances are divided by SCALE / 3. Extra houses (`add_extras`):
  Scarlet houses of the town's style on flat dry ground off tall grass within max door distance + 12 m, clear of buildings,
  doors and Let's Go's street people / signs, front toward the town's middle, each with a room and two residents (town
  lines). Town ground is paved / soil almost everywhere, so the splat can't tell streets apart. 144 buildings in all.
  Z-A's t1_i015 is a café, so the Marts stay in Scarlet's a_t10_i01.
- Interior lighting (v0.4.61): rooms used the outdoor sun (through the roof) + ambient 0.9, so white floors blew out.
  sv_field `_light_inside(on)`: sun off, a soft shadowless DirectionalLight from above (0.55), warm ambient 0.62, exposure
  0.85, all restored on leaving. Z-A's BuildingTilingColorAdjust materials (Center walls / floor / ceiling) have no
  BaseColorMap: colour = BaseColorMap1 x `Tiling` on UV0, baked shading = GrayAlbedoMap's RED channel on UV1 (G / B hold
  other data: using RGB gave a rainbow floor). sv_model exports extras {"sv": "tiled", tiling, gray, gray_strength};
  shaders/sv_tiled.gdshader. Room tour script: scratchpad kanto/tour.gd (goes into one building per room model, screenshots).
- Cameras (v0.4.62): indoors the camera stays under the ceiling (ray up from the head; rooms with no ceiling, Scarlet's
  a_com_house_*, count 1.4 m over the head) by lowering the pitch, and the background is a warm indoor colour, not sky.
  a_com_house_* rooms: enter at (0, -1.3) facing -z. Outdoors the pull-in steps 0.25 m from 0.3 m behind the head, minimum
  0.45 m, through the virtual `cam_blocked(q)` (sv_world: building boxes + 0.75 m margin up to 14 m over the ground), so the
  camera no longer sits inside a wall showing a building's hollow inside.
- Rides and Shield Pokémon look (v0.4.64): Shield (swsh) models kept glTF StandardMaterial3D, which gets no sunlight on the
  phone's Mobile renderer (dull brown-grey, sky light only); PokemonModel now gives their plain surfaces
  shaders/swsh_base.gdshader (uv_scale / uv_offset driven by the eye / mouth tracks; emissive, unshaded and blended ones
  stay). The ride: drawn 1.5x real size, always its battle_00 stance (walk / run fold the wings), leaned forward TILT 20 deg,
  seat point SEAT 0.65 of its height and SEAT_BACK 0.05 of its length behind the middle (models face +z), your feet
  SEAT_SINK 0.5 under it (`_place_flyer` builds the transform). Kanto's fog 0.0005 (Paldea's 0.0012 washed the air out).
- ⚠️ Update pop-up taps (0.4.59): sv_title read `UpdateUI.get("open")`, a property update_ui.gd never had, so the title's _input took
  every tap and "Download and install" / "Later" never worked on the Z-A title. update_ui.gd now has `open` (shade visible) and every
  _input that grabs taps (sv_title, touch_controls, za_menu, sv_field, message_box, field, sv_intro) returns while it's open.
- Shield idle: 273 of our 488 species have Pokemon Camp's kw01_wait01; the other 215 have only the battle idle in Shield AND Let's
  Go (Let's Go's kw01/fi01 for them are the battle idle byte for byte), so swsh_models eases it 65 % toward the rest pose on body
  and legs (CALM) for field_00. Models in R2 models/v3/sw3.
- Pokémon from Scarlet and Legends Z-A (v0.4.65, owner: "don't use Let's Go animations"; Shield's motions ARE Let's Go's, byte for
  byte): `tools/sv_pokemon.py <romfs> <out> [dex]` (env SV_PREFIX=ik_pokemon/data for Z-A, WANT_FILE / SKIP_FILE / PART k/n) builds
  pokemon/data/pmNNNN/pmNNNN_00_00/pmNNNN_00_00.trmdl on its own .trskl with Scarlet's motions (00000_defaultwait01_loop = field_00,
  00001_battlewait01_loop = battle_00, 00030_walk01_loop, 00100_run01_loop; names listed in the base pack), shiny = the _rare.trmtr,
  via sv_character.build; sidecar source "sv" (PokemonModel gives it swsh_base like Shield). 259 species from Scarlet (models/v3/sv1,
  game/data/sv_models.json), 63 more from Z-A (za1, za_models.json); ModelCache.key_for tries sv1, za1, sw3, then Ultra Moon. 28 Kanto
  species are in neither and keep Shield (Caterpie / Spearow / Rattata lines, Nidorans, Paras, Ponyta, Lickitung, Tangela, fossils...);
  Legends Arceus could cover some (its romfs isn't on the disk here).
- Kanto ground (v0.4.65, owner: "make the ground look better"), tools/lge_kanto.py: real ground rolls ~1 m (fbm 40 + 12, none in town
  boxes or near water), ledge edges blurred 1.3 m, Let's Go's x9-wide dirt cut to a 6-8 m track along each path's middle (distance
  inside the path vs its smoothed local maximum), base grass = layer 11 everywhere (one base: no seams), second layer = meadow 5 /
  bright 0 / worn 21 patches faded to 0 at patch borders and near paths, cliff faces 42 + 43, short grass density by noise, groves +
  bushes (plants_me_bush01*) 3-16 m inside the walkable edge. ⚠️ world_tiles.py used to keep only some layout keys and dropped routes /
  decor / room_props (0.4.60-0.4.64 shipped without route wild tables, flowers and lamps); it now keeps everything lge_kanto_towns wrote.
  Testing new tiles locally: copy build/world/v1/*.wt into user://world/v1/ AND write each <key>.wt.v with world.json's hash, or the
  game silently downloads the old tiles from R2.
- ⚠️ Taps count twice on Android (v0.4.66, owner: "Clicking new game doesn't do anything"): Godot's emulate_mouse_from_touch sends a
  mouse click (device InputEvent.DEVICE_ID_EMULATION) after every touch. On the title with a save, the touch opened "Start over / Go
  back" and the mouse copy hit "Go back" (same spot as New Game). sv_title, za_menu, sv_intro and sv_field's speech box now ignore
  emulated mouse events; sv_title also ignores a second choice within 350 ms. Any new screen reading both touch and mouse must do
  the same. Test: parse a ScreenTouch AND a MouseButton with device = DEVICE_ID_EMULATION (scratchpad ng2.gd pattern).
- v0.4.67 (owner's phone shots: "town ground bland, I'm standing on Charizard, his wings don't flap, should sit / straddle like
  Let's Go, the land is empty, no roaming Pokémon like Arceus"): (1) Rides: `tools/sv_pokemon.py` adds fly_00 / fly_02 / fly_03 =
  Scarlet's in-air set (20000_defaultwait01_loop hover with wings beating, 20030_walk01_loop, 20100_run01_loop); FLYERS_ONLY=1
  converts only species that have them -> models/v3/sv1f (42 species, game/data/sv_fly.json) and za1f (10, za_fly.json), first in
  ModelCache.SOURCES. sv_world uses fly_00 / fly_02 (moving) / fly_03 (dash), no forward tilt for those (_rider_tilt). (2) The
  rider straddles: Scarlet's player has no riding motion (Koraidon's is in code), Let's Go's hero has one per ride
  (tr0001_00_ri<dex>_wait01_loop in bin/archive/chara/data/tr/tr0001_00_hero.gfpak: ri0006 Charizard, ri0142, ri0149...);
  `tools/lge_ride.py` moves it onto Scarlet's skeleton by world rotation per mapped bone (MAP), the waist's 1.69 m height dropped;
  sv_character.build takes a ready animation dict. Player models are now player2_boy / player2_girl (sv/v4, anims + "ride" + "sit");
  hips 0.82 m up = SIT_SINK. (3) Wild Pokémon roam: sv_paldea `_spawn_ok` / `_roam_ok` hooks, wild_max / wild_near / wild_far /
  wild_keep vars; sv_world 12 Pokémon, 15-60 m, half anywhere dry and walkable outside towns, wandering anywhere. (4) Land:
  lge_kanto groves + lone trees + bushes on open middles, town trees / bushes, flower patches (npz `flowers` -> lge_kanto_towns decor,
  capped 20k patches); towns keep 6 m paved streets (layer 52) with lawns; lge_kanto_towns paints a paved disc before every door and a
  footpath to the nearest street straight into kanto.npz's splat (then world_tiles cuts the tiles).
- v0.4.68 (owner's phone shots): (1) Oak's lab (Z-A t1_i006_2) arrival moved to (3.1, 0, 4.2) (the old (-2.6, 4.6) touched the
  entrance desk: stuck; z 5.7 put the camera behind the south wall's blinds); `_unstick()` after every room arrival steps to the
  nearest free floor (0.25 m rings) if the spot touches furniture. (2) Indoors STEP_UP 0.45 -> 0.32: sofas, TV stands and the loft's
  low brick wall can't be climbed any more (stairs are 0.25). (3) See-through room meshes (glass, blinds, glows) get collision on
  layer 2: the camera ray hits them, the walking tests (`_floor_at`, `_free_in`, mask 1) don't. (4) Pallet's garden hedges
  (objects_un_t01hedge01, 4.35 x 3.4 m) are `_blockers` (sv_paldea instance loader). (5) Intro SPOT (0.4, 0, 0.3), the open middle
  of the lab (the old (-5, 1.4) put the camera inside the blinds). (6) Rides: Godot's skinned mesh box doesn't follow the pose, and
  Scarlet's hover lifts Charizard's body 0.7 m, so the rider floated in front of it: the seat now follows the ride's back bone
  (spine_02, else spine_01 / waist / hips) every frame (`_update_seat`, 0.12 x height behind the bone), and the ride is placed
  so your origin is `_sink()` BELOW the seat (it was added above: you stood a leg-length over the ride).
- v0.4.69 (owner: "Oak lip syncing", "rival male or female", "the black area in rooms, see outside"): (1) Professor Oak =
  `npc_oak` (sv/v4; new name so phones download it): Scarlet's researcher TRAINER model chara/model_tr/tr0350_researcher (not
  model_uq) with the adult man's common motions chara/motion_cc_base/cc0004_adl_m (idle 00000_defaultwait01_loop, speak
  00531_speak01_loop, glad 00551, laugh 00571, think 00567, walk 00030; names found by hashing), built by `sv_character.oak()`.
  sv_model exports face shapes as morph targets (`FACE_SHAPES`: blink + mouth_a / i / u / o): the teeth / tongue name the mouth
  shapes (field 11, "mouth_a_m1_..." = number 7), and the face's own offsets are in the trmbf region whose record count - 1 equals
  that name count (region 3 on Oak, not region 0). sv_intro `_say`: Oak plays "speak" while a page types and his mouth follows the
  letters (`_mouth_target` vowel -> shape, ~12 a second, eased), closes and goes back to idle after. (2) Rival: Oak asks grandson or
  granddaughter (names Blue / Gary / Trace or Daisy / Green / Leaf), "{their}" in his lines; Save / intro.json `rival_gender`.
  (3) Rooms: beyond a Paldea / Lumiose room's walls is bare ground a step below the floor, drawn black, and you could walk onto it.
  `_dress_room()` hides every room surface lying wholly below the arrival floor, puts a lawn (`_yard`, procedural shader, fades to haze)
  at that height, keeps the sky as the background, and `_free_in` refuses floors below the arrival floor.
- v0.4.70 (owner's phone shots: "choices / text box cover the Pokémon and the girl", "no door in Oak's lab, Go out in front of blinds",
  "inside the Charizard", "Oak makes the same fast movement"): (1) sv_intro frames whoever is on stage (`_subj` centre / width / height)
  inside the screen part the speech box, the choice buttons and the portrait leave free (`_free_rects`: left of the buttons or the band
  above them, whichever shows the group bigger), reframed whenever buttons / a portrait appear or go (`_reframe`). The shift is an
  off-centre lens (`cam.set_frustum`, `_set_lens`): Camera3D h_offset / v_offset MOVE the camera (it went into walls / under the floor).
  Camera at most 3.3 m back and at eye height: the lab's desk chairs stand ~3.9 m south of SPOT (the camera sat inside one). The picked
  partner steps to the middle alone before "Is that your choice?". (2) Oak = `npc_oak2` with Scarlet's five speaking motions (cc0004_adl_m
  00531 / 00534 / 04015 / 04232 / 04024) + yes / listen / glad / laugh / think / surprise; each page picks a different one, played at 70 %.
  (3) Oak's lab (t1_i006_2) has no doorway (Z-A enters labs by loading screen): you arrive in front of the X-framed door in the north alcove,
  (0.4, 0, -3.2) facing +z, and "Go out" is there. (4) Rides: the seat is 0.1 x the ride's height above its back bone (`_seat_up`).
- v0.4.71 (owner: "still can't see every pokemon, maybe scroll between them", "use the motions from the Let's Go Eevee one"):
  (1) The partner suggestion shows ONE Pokémon at a time in the middle (`_carousel` in sv_intro.gd): a bar at the top "‹ Name
  1 / 3 ›", arrows, a sideways swipe of 80 px or ui_left / ui_right go to the next (it slides in from that side); buttons
  "Choose <Name>" + "Show me others"; `_free_rects` keeps the camera's picture below the bar. (2) Oak = `npc_oak3`: the Scarlet
  researcher model with LET'S GO's own Oak motions (`sv_character.oak_lge`, `LGE_OAK_MOTIONS`: tr0004_00_doctor.gfpak
  fi0001_wait01_loop, fi0010_walk01_loop, fi0024/25/26_speak01_start/loop/end, ev9999_yes01 / no01 / get01 /
  surprised01_start/loop/end, zz9999 eye / mouth). Let's Go trainer motion names are listed as strings in the pack's
  animation-state file (member 18 of the doctor pack; hash `tr0004_00_<name>.gfbanm`). `lge_ride.retarget(lge, sv, pack,
  motion, target_skel, seated=False)` generalises the ride retarget: standing motions keep the waist's rise and fall (scaled by
  hip height, relative to Origin) and map the fingers (Let's Go finger A..E = thumb..pinky). `_oak_anim("speak")` plays speak
  start into the loop, `"idle"` plays speak end back into the wait, as Let's Go does per line; mouth shapes as before.
- v0.4.72 (owner's screen recording: the intro showed Hawlucha labelled "Bounsweet"): Scarlet's and Z-A's model folders are NOT
  dex numbers from Gen 6 on (Scarlet pm0761 = Hawlucha 701, Bounsweet 761 = pm0753...). The game's own table
  `<data root>/catalog/catalog/poke_resource_table.trpmcatalog` (pokemon/... in Scarlet, ik_pokemon/... in Z-A; entries {0 info
  {0 species, 1 form, 2 gender}, 1 .trmdl path, ...}) says which folder holds each species: `sv_pokemon.catalog()` reads it and
  `base(dex)` goes through it. The 48 Scarlet + 31 Z-A species whose folder differs were re-converted to R2 models/v3/sv2 / za2
  (game/data/sv2_models.json, za2_models.json, first in ModelCache.SOURCES); the wrongly numbered entries were taken out of
  sv_models / sv_fly / za_models / za_fly. Species whose right folder has no standing motion fall back to Shield / Ultra Moon.
  Intro: after "Show me others" Oak stays on screen with "Getting them ready…" while the new three download.
- v0.4.73 (owner: "Oak's animations kept repeating fast"): Oak no longer starts / stops talking on every page. `_say` starts
  the speak motion and `_oak_quiet()` returns him to standing only when no new line follows within 1.5 s, so a conversation
  is one long talking motion as in Let's Go; the speak loop plays at 0.85 speed.
- v0.4.74 (owner: Oak's motion "repeating every second"): sv_intro `_idle()` set EVERY animation to loop, so Oak's
  half-second speak_start looped forever and the queued speak / idle never started. One-shot pieces (`*_start`, `*_end`,
  yes / no / give) now stay LOOP_NONE. Rule: never loop all of a model's animations blindly when it has one-shot pieces.
- v0.4.75 (owner's recording: black patches on tree leaves; whole leaf cards black on the phone, never in the software
  renderer here): sv_wind.gdshader `foliage` (SvAssets sets it for wind "leaves"): the normal is mirrored into the upper
  hemisphere and leaned 60 % toward the sky (the usual foliage lighting), so no leaf card faces away from the sky light; ALBEDO
  is clamped and the gust pow() guarded so no NaN reaches the lighting. Not verified on the phone's GPU from here.
- v0.4.76 (owner: "get the pokemon roaming around too"): Pallet (sv_pallet.gd) had Route 1's table (paldea.json wild: Pidgey 55,
  Rattata 45) but no grass dense enough for `_is_tall`, so nothing ever spawned. Now as in the open-world Kanto: up to 8, 8-40 m
  away, half in tall grass, the rest anywhere dry and walkable outside the town (`_in_town` = the houses' centre + farthest house
  + 22 m) and inside the land's region; they wander anywhere they can walk outside town. Checked here: 8 appear north of town.
- ⚔️ Real-time battles like Legends Z-A (v0.4.77, owner's pick 3 Dec 2026: "Real time (Z-A)", then "exactly the same, menus,
  UI, GUI and everything"). Rules: `scripts/battle_rules.gd` (BattleRules, pure logic: Scarlet's damage formula, crits, STAB,
  type chart, stages, status, accuracy, catch formula with the low-level bonus + 4 shake checks, the scaled EXP formula,
  EVs, level-ups, move learning; real time = a "turn" is TURN_S 3 s, poison / burn / seeds / binding tick every 4 s, flinch
  stuns, paralysis halves Speed). Data: `python3 tools/battle_data.py [/home/user/Pokemon-Game]` -> game/data/battle/
  {moves,species,types}.json (move effects from battle_moves.json, catch rate / base EXP / EVs / real height from
  battle_species.json + pokedex.json, the 18x18 chart). Fight: `scripts/rt_battle.gd` (RtBattle): walking into a wild
  Pokémon (sv_paldea `_wild_meet`) starts it on the spot, the first able party member is thrown out, follows you between you
  and the foe and runs in to use the move you tap (contact moves 1.1 m reach, others 8 m); cooldowns grow with power, Speed
  shortens them; the wild one closes in and uses random moves on its own cooldowns; walk 30 m away to escape; the camera eases
  behind you facing the foe. Lunge / glowing type-coloured shots stand in for attack motions (models carry none yet).
  Catching: the ball picker (or the field's "Throw ball" chip before a battle, x2 back-strike bonus from behind, a failed
  throw starts the battle). Win = whole party EXP + EVs (Scarlet's EXP. Share), level-ups, learn moves (a sheet asks which
  to forget). Faint = tap the next Pokémon on the party row; none left = home (L.spawn), healed, half the money. Platinum
  sounds (sdat_render: NAGERU, BOWA4, SUIKOMU, KON, GETTING, KOUKA_M/L/H, KAIFUKU, EXP, NIGERU, POKE_DEAD3) and music
  SEQ_BA_POKE / SEQ_WINPOKE (R2 music/v1).
  HUD = Z-A's own layouts (`scripts/za_battle_hud.gd`, ZaBattleHud; exported with `tools/za_ui_export.py` from every
  btl_app_* and hud_* pack into assets/ui2d/battle + hud, then `ui2d.py --index`): btl_app_pokeplate_00 (bottom-left card,
  Mystery Dungeon face portrait, falling back to the box icon), hud_pokelist_00 (party row: tap = switch), btl_app_waza_00
  (move diamond; per part "set" / "type" frame = type index / "lock" during cooldown + "gauge_cd" 0..100), the first
  L_pokeplate_00 of btl_app_pokeplate_enemy_00 over the foe (the layout is moved so that plate's anchor sits over its head;
  don't hide N_chance_* / N_lockon_* / N_last_00, they're the ancestors of everything), btl_app_skill_name_parts_00 banners
  ("ptn" 0 blue yours / 1 red theirs), btl_app_announce_parts_00 log rows on the right ("ptn_base" 0 blue, 2 red, 1 green;
  "ptn_type" is the line kind, not the side; rows sit on the layout's right edge), hud_ball_00 (◀ ball ▶). Each 1920x1080
  layout is scaled by short side / 1080 and pinned to its corner. Box icons drawn into Z-A panes need tex_srt reset and
  tex2_mode 0 (their masks are named "...mask..." and read as gauges otherwise). The field Menu (Z-A bag) opens mid-battle
  and pauses it. Not yet: attack motions / effects per move, Plus moves and the Plus gauge, dodge roll, trainer battles,
  evolution, the waza_remember screen for forgetting moves.
- v0.4.78 (owner: "Do all this": attack motions, foe level, Z-A move screen, dodge, Plus, trainers, evolution, pale models,
  every menu Z-A's): (1) Pokémon from Scarlet / Z-A re-converted WITH battle motions (tools/sv_pokemon.py MOTIONS: attack_00 =
  00400_attack01 physical, attack_01 = 00410_attack02 special/status, damage_00 = 00500_damage01, down_00 = 00520 down01_start,
  roar_00 = 00300_roar01, glad_00 = 00550_glad01; one-shot set ONCE, loop off) -> R2 models/v3/sva (292) + zaa (59), first in
  ModelCache.SOURCES. RtBattle `_once()` plays a one-off motion and holds `_anim` until it ends; ranged moves land ~40 % in.
  (2) Foe plate "Lv. N" + gender mark placed by hand after the text (`_after_text`: the mark was inside the alignment row).
  (3) `scripts/za_move_screen.gd` (ZaMoveScreen.ask) = Z-A's waza_remember_00 when a 5th move is offered: tap a move, tap again.
  (4) Evolution: tools/battle_data.py writes species `evo` [[method, level, argument, target]] (Gen 7 table, form 0); after a
  battle every party member that levelled (`_levelled`) and meets a level-up method (`BattleRules.level_evolution`: 1/2/3
  friendship 160 any/day/night, 4 level, 9-13 Tyrogue / Wurmple, 21 knows move, 23/24 gender, 29 Sylveon, 32/33 day/night;
  day = 4:00-19:59; stones / trades not yet) evolves in the field (`_evolve`: glow, old / new model swapping faster, burst,
  roar, Platinum SEQ_SHINKA + SEQ_FANFA5, moves learnt on evolving = Scarlet learnset level 0 or >= 253). Friendship +5 a level
  (+3 from 100). Z-A has no evolution UI layout (only demo / vsdemo).
  (5) Wild Pokémon attack you too (Z-A): 30 % of damaging moves aim at the trainer; Z-A's red-eye banner
  (battle/btl_app_warning_00, dir_left / center / right by the foe's screen side), a red ring on the ground, the move lands
  there 0.9 s later; hit = 20-45 of your 100 HP, red screen edges (hud `hurt_amount`, shader), recover after 3 s; 0 = knocked
  down -> blackout. "Dodge" chip (TouchControls) = a 2.6 m roll the way the stick points (sideways otherwise), 0.45 s of
  safety, 0.9 s cooldown. (6) Plus Moves: hits landed (+14) / taken (+9) fill `plus`; at 100 the move diamond plays each
  part's "plus" / "plus_0N" and the next damaging move is a Plus Move (power x1.5). Z-A's own gauge (btl_app_gauge_00) is the
  Mega gauge with radial-masked panes our Ui2dPane can't draw, so it isn't shown. (7) Trainer battles: the eight Kanto Gym
  Leaders battle (FireRed's teams in tools/kanto_gym_teams.json; world_layout people `action: "battle"`, `trainer` {name, id,
  badge, team [[dex, level]], prize, win, again}; lge_kanto_towns.py writes them). RtBattle.begin_trainer: "You are challenged
  by...", the trainer throws each Pokémon from where they stand, Z-A's ball row (btl_app_trainer_ball_00) at the top, no
  running, no catching, prize money, SEQ_BA_GYM / SEQ_BA_TRAIN + SEQ_WINTRAIN; win -> Save "beaten" + "badges".
  (8) Menus: the field speech box is Z-A's msg_00 (`scripts/za_msg_box.gd` ZaMsgBox: paginate() into two-line pages that fit);
  the Poké Mart is Z-A's shop_top_00 (ZaMenu.open_shop: tap to look, tap again / A to buy); sv_world `_pick` (fly-to list) is
  ZaMenu.open_list on the same layout without prices / icons (`await m.closed`, `m.picked`). Still not Z-A: the intro (SvUi),
  the title's list. (9) Pale Pokémon: the albedo textures are Scarlet's own (Charmander
  body avg 215,162,119, Pikachu 213,183,90; no layer masks on these): the paleness is our sun / tonemap, not the conversion.
  Testing a battle here: opengl3 + Engine.time_scale 3 + root.scaling_3d_scale 0.35 (llvmpipe does ~1 frame / 3 s otherwise).
- v0.4.79 (owner: "the menu showing the pokemon when you pause exactly the same as in ZA, like the strip; words don't overlap"):
  main menu strip icons = `ZaMenu.poke_icon_big` (cropped to the Pokémon, filling the layout's 130 px P_icon_00 box), level as
  "Lv.%d" (the layout's own "Lv.123"; "Lv. 100" ran past T_lv_num_00's 126 px). Summary page party row: cloned buttons need
  "active" + `ZaMenu.set_icon` (tex_lock, no mask / tex_srt, tex2_mode 0) or they draw white squares. Pokédex: T_sort_00 sits in an
  alignment row with the sort icons (right-aligned, 298 px): it holds Z-A's "Sort by number" again; the picked Pokémon's number +
  name go in Z-A's pokedex_race_00 plate over the left half. Check pages at Fold sizes: scratchpad pm/z6.gd (6-mon party) with
  args <out> <w> <h> [status0..3|bag|dex|card|help|settings].
- v0.4.80 (owner's intro shots: Gastly a solid white egg, "Getting them ready…" written over Oak): Shield models' "Smoke*"
  materials (Gastly's SmokeMask / SmokeCore; untextured, Game Freak's smoke shader isn't in the files, the converter had made
  SmokeCore an orange fire glow) now use shaders/pokemon_gas.gdshader (unshaded see-through purple gas, thickest facing you,
  fading at the rim; core denser) via PokemonModel. sv_intro's status line is a dark pill above the speech box, hidden when empty.
- v0.4.81 (owner: "in Z-A isn't your lead Pokémon supposed to follow you all the time?"): sv_field `_buddy_step` / `_buddy_load`:
  the first party Pokémon with HP > 0 (shiny too) follows a step behind and to the side of you in every Scarlet / Z-A-style
  scene (Pallet, Kanto, Hisui, rooms), real height (BattleRules species h, 0.3-3 m), field_00 / field_02 / field_03 by its speed,
  jumps to you after a door or more than 14 m; hidden during battles, flying, gliding. Re-checks the lead every 0.5 s (faint,
  evolution, party order).
- v0.4.82 (owner: "Onix cut off", "do away with the top strip", "focus on the chosen gender", "the following Pokémon is above
  the ground", "the battle camera keeps snapping back and my Pokémon follows me while it fights"): (1) `PokemonModel.mesh_floor()`
  = lowest point of the visible meshes in bind pose; rigs carry helper bones below the feet (Pikachu's dip 9 cm once posed), and
  `visible_aabb()` expands to bones, so ground offsets (buddy, wild Pokémon, intro partners) now use mesh_floor, measured before
  any motion plays. (2) Intro carousel: no top bar, swipe / left-right only; `_car_frame()` frames each Pokémon by its posed box
  (bones included) so tall ones keep their heads. (3) Gender confirmation shows and frames only the chosen model; "No" brings both
  back. (4) Battles: the camera turns toward the foe only for the first 1.5 s (and when a trainer's next Pokémon comes out),
  touching it ends that; the field's auto-swing behind you is off during battles. Your Pokémon holds its ground near the foe
  (closes in past 5 m, backs off when crowded) and only comes back when you're 14 m from it. This is our reading of Z-A's
  play, not its code (Z-A's battle logic is in its stripped C++; lock-on is a held button there). (5) `pokemon_icons.png` was built
  from Scarlet folder numbers (Oranguru showed Goodra): `tools/sv_ui_data.py pokemon_icons()` maps dex -> folder through the
  poke_resource_table like the models.
- v0.4.83 (owner: "Is there supposed to be cool down timers on the moves?"): the gauge never showed. In btl_app_waza_parts_*,
  "lock" is the padlock state for an unusable move (it never shows N_passive_01, the parent of the cooldown gauge); the
  cooling-down look is "passive": grey diamond refilling from the bottom (gauge_cd 0..100 slides P_cd_gauge_01's half-white mask,
  rotated -135, plus the sweep line P_cd_line_00). ZaBattleHud.show_cooldowns plays passive during a cooldown now. Test:
  scratchpad cd/t.gd renders the move diamond at chosen gauge values.
- v0.4.84 (owner's shots: "colours wrong" (Magmar pale, Aerodactyl), "Aerodactyl standing off the ground", "the inside of that
  house in Pallet isn't showing", "I can't get to the next town"): (1) Colours: sv_model.mat_gltf painted layer 1 of every SSS
  material with the player's SKIN_TONE and bake_layers replaced the albedo's hue with each layer colour; Pokémon bodies use SSS
  too and Scarlet's Pokémon layers are often white (= as painted), so Magmar came out cream. `sv_model.POKEMON` (set by
  sv_pokemon.convert): no skin tone, layers only multiply the albedo (`bake_layers(tint=True)`). All 292 Scarlet + 59 Z-A
  species re-converted -> R2 models/v3/svb + zab (game/data/svb_models.json, zab_models.json); ModelCache.SOURCES = svb, zab,
  sw3 (sva / zaa / sv2 / za2 / sv1f / za1f / sv1 / za1 retired; their cached folders are deleted at start). Z-A's IkCharacter
  layers are real colours over a white albedo (Aerodactyl's lavender), unchanged by the fix; its salmon is the mouth.
  ⚠️ Measuring a mask by resizing it as RGBA in PIL zeroes it (premultiplied alpha): split channels first. (2) Feet:
  `PokemonModel.posed_floor()` skins the visible meshes on the CPU (every 3rd vertex) in the current motion's pose; bind poses
  aren't always standing (Aerodactyl's is mid-flight: mesh_floor said -0.32, posed -0.006). Used for the buddy, wild Pokémon,
  intro partners and both battle Pokémon (after playing field_00 / battle_00). (3) sv_field's Pallet rooms a_com_house_a01..03
  spawned at (0, 0, -5), outside the room: now (0, 0, -1.3) facing PI like Kanto's ROOMSPEC. (4) The main game is the open-world
  Kanto: the intro's end, the title's Continue and Save.new_game go to sv_world (static `start`: {"inside": "player"} = your room
  town001_t001r01; a saved {"scene": "sv_world", pos / inside}; old sv_pallet saves start on your doorstep); Professor Oak is added
  to the lab room (town001_t001r03) by sv_world.people_models. Land check (2 m flood fill of kanto.npz heights / water / slope
  from Pallet): every town and route connects except Cinnabar and Routes 20 / 21 (sea, as in the originals: fly there).
- v0.4.85 (owner: "make the wild Pokémon bigger, they're way too small"): `BattleRules.shown_height(h)` = 1.5 x real height, at
  least 0.65 m, at most 5 m, used for wild Pokémon (spawn scale + touch distance), the buddy, and both battle Pokémon, so they
  all match. Rides keep their own 1.5 x.
- v0.4.86 (owner: "raise the spawn rate of Pokémon in the wild, like it is in Arceus"): sv_paldea `wild_every` (seconds between
  spawns) and `herd_chance` (a spawn brings 1-2 more of the same species 1.5-4 m away, `_herd`); sv_world: up to 26 Pokémon,
  8-50 m away, one every 0.4 s, herds 35 %; sv_pallet 16, 0.6 s, 30 %. Measured here on Route 1: 26 out within ~25 s.
- v0.4.87 (owner: "get the actual formula from the game" for Pokémon size): Scarlet / Z-A models are authored at the official
  height (model / official height median 1.02 over 188 Scarlet species, 1.00 over 34 Z-A) and drawn at that size x the
  individual's size: each species' .trpokecfg root fields 1 / 2 = its range (Pikachu 0.96-1.44, Charizard 0.88-1.32, Z-A Pidgey
  1.62-1.98, Aerodactyl 0.675-0.825; Snorlax / Gyarados have none = 1.0). The other fields are the menu camera's framing (bounding
  box, rotation limits ±20). The names MinScale / MaxScale exist in main's strings, but the code using them reads generic
  property maps, so the field meaning is read from the data, not proved from code. `tools/sv_poke_scale.py` -> data/poke_scale.json
  (Scarlet first, Z-A for the rest); `BattleRules.size_factor(dex, roll)` = lerp(min, max, roll / 255), `world_scale(pm, dex, roll,
  bb)` (source "sv": the factor; Shield / Ultra Moon models: official height x factor / box height). Each wild Pokémon rolls 0..255
  (w.roll, w.h), a caught one keeps it as mon.size (buddy, battles and evolution use it; old party members = 128).
  `shown_height` (0.4.85's 1.5x guess) is gone.
- v0.4.88 (owner: "the spawn formula in Legends Arceus and Shield"): Legends Arceus' own spawn rules, read from
  bin/archive/field/resident_release.gfpak (pkNX PlacementSpawnerData / EncounterTable schemas; spawner members 1107 / 1169 /
  1386 / 1541 / 1696, encounter tables 49 / 51 / 58 / 63 / 68): fixed spawners a median 17-29 m apart, radius 3-15 m, Min/Max
  count mostly 1/1 or 1/2, 4/4 for groups; slots weighted by BaseProbability (100 common, 2 = the rare alpha copy) times a
  time-of-day multiplier (Eligibility fields 7-10 morning / day / evening / night; -1 = not set). sv_paldea `use_spawners`:
  a spawner per 22 m cell (80 %, seeded by the cell), radius 4-12, count 1 (65 %), 1-2 (32 %), a group of 4 of one species
  (3 %); fills when 12-60 m from you, stays empty once its Pokémon are caught / beaten until you're 90 m away; its Pokémon
  wander within radius + 3 m. Species = the route table's weights x `game/data/la_time.json` (19 species LA limits to night,
  e.g. Zubat, Drifloon, Hoothoot, or to daytime, e.g. Starly). Morning 4-9, day 10-16, evening 17-19, night 20-3.
  sv_world and sv_pallet use it (herds replaced by the groups). Shield's spawn data isn't in the private backup
  (pokemon_shield/romfs_v1.3.2 holds 3.7 of 13 GB, no bin/archive, no exefs), so nothing from Shield yet.
- v0.4.89 (owner re-sent Shield: base v0 + update 1.3.2 NSPs on pixeldrain, + the Expansion Pass ticket zip): merged with
  tools/libhac_merge, which now takes path prefixes + "exefs" (`merge <prod.keys> <title.keys> <base.nsp> <update.nca> <out>
  exefs /bin/archive/field /bin/field`), so only what's needed is written (the disk holds ~26 GB). Title keys from each NSP's .tik
  (rights id 0x2A0, key 0x180) into ~/.switch/title.keys; keys deleted afterwards. Private bucket: pokemon_shield/source/
  (base_v0.nsp, update_1.3.2_program.nca; the update's ticket is in the owner's NSP), exefs_v1.3.2/, romfs_v1.3.2/bin (field part).
  Shield's spawning, decoded: bin/archive/field/resident/data_table.gfpak = encount_k / encount_symbol_k (Sword), encount_t /
  encount_symbol_t (Shield) = pkNX EncounterArchive {1 [EncounterTable {0 zone hash u64, 1 [SubTable {0 lv min, 1 lv max,
  2 [Slot {0 percent, 1 species, 2 form}]}]}]}, sub-tables 0-8 = the nine weathers, slots sum to 100. placement.gfpak (254 members)
  root field 0 = [PlacementZone], zone field 20 = symbol spawners {0 transform (cm), 1 kind 0-3, 2-5 four F20 sub-tables whose float
  4 = radius / appear / despawn / radius again (cm), 6 = how many (1: 1371, 2: 674, 3: 8), 7 = encounter table hash (all 2,088 match
  a table)}. Radii mostly 8 m (5-6 m and 30 m common), appear 18 m (also 12 / 20 / 40), despawn = appear + 4 m, spawners a median
  8.8 m apart. sv_paldea's spawners now take Shield's radius and count histograms (SHIELD_RADIUS, SHIELD_COUNT) + Legends Arceus'
  3 % groups of 4, appear within wild_far (Shield's 18 m is a Switch draw range, too short for this open world) and go 4 m further
  out (keep), refilling next time. Checked on Route 1: 12 spawners, 14 Pokémon.
- v0.4.90 (owner, 3 Dec 2026: "get the story and npcs talk and everything within for kanto"; picks: the Last Order plan as written,
  every trainer battles, "everyone's lines need written again for the new story", HGSS-era Rocket, Pallet + Oak opening, Cinnabar
  stands = Books repo foundation.md D28-D31). Pipeline: `tools/lge_kanto_people.py <Let's Go romfs> <books>/research/kanto/
  kanto_people_canon.json` = every Let's Go person spot (placement.gfpak section 1, transform e.table(0).table(0)) and trainer
  (section 15, one level deeper; field 1 sight cm, field 2 trainer hash -> trainer_id_hash_table.tbl order = trainer_data_i /
  trainer_poke_i (0x28 a Pokémon, level 0x16, species 0x18) / trname_i) with Let's Go's text: PRIVATE Books repo only. The rewrite
  (REWRITE_BRIEF.md, states, pages <= 2 lines x 40 chars, tokens {P} {R} {S} {their}) is in research/kanto/lines/A..I.json (10
  batches, all of Kanto, `check_lines.py` 0 errors each; a copy check found 24 short stock lines equal to Let's Go's and replaced
  them) + leaders.json (Gym Leaders the writers wrote as talk spots: lose lines, Janine's team, Viridian's unnamed Leader).
  `python3 tools/kanto_story.py <books>/research/kanto` -> game/data/kanto/people.json: outdoor people + trainers at their Let's Go
  spot through lge_kanto.warp (swimmers on the water), room people (replace the visitors' looks and lines, staff keep their job),
  Gyms (leader's lines/name, trainers in two rows door -> leader; an empty-team writer leader keeps the Gym's own team), "waiting"
  = 88 zones with no building or cave in the world yet (gates, caves, Seafoam, Victory Road, the S.S. Anne cabins, Silph floors,
  Indigo's Elite Four rooms, the Underground). Now 208 outdoor people + 231 trainers, 58 rooms (430 people), 8 Gyms.
  `scripts/story_state.gd` (StoryState): Save.data.story {sites, flags, extra}, progress = badges + sites + extra, `pick(lines)`
  (after > nightbefore > fog > powerplant > seafoam > tohjo > treaty > signal > highest badges:N > default), trainer_lines (same,
  variants per moment), fill() for the tokens. sv_world: `_kanto_people` replaces the layout's town people; trainers see you
  (`_watch_trainers`: within sight, in front, dot > 0.85), "!" ding, walk up, start lines, `trainer_battle(_scaled)` (levels =
  max(own, party average - 2; leaders + 2)); Lt. Surge on Route 20 until Seafoam is relieved; a Rocket grunt by the Power Plant
  door (show_if signal, hide_if powerplant). The Watch (`WATCH`): the Seafoam bridge post (Electabuzz x2, Magneton, Raichu at
  (-558, 2092) on the water between the Seafoam entrances) and the Power Plant outpost (Electrode at (1790, -1318)); sentries
  appear within 120 m, first-sight lines at 14 m, "Approach" at 5 m -> a test battle; win = relief lines, StoryState site set, they
  walk home. The morning news (text-plan §2.6, Kanto-adapted) plays the first time you're in your room. Checked in xvfb: a
  Viridian Forest Bug Catcher sees you, walks up, speaks, battles; the Seafoam post spawns, speaks, battles. Open for the owner:
  Viridian's Leader (HGSS's Blue = the rival's role, D29), the Magnet Train's destination (Johto not built), trainer looks (10
  townsfolk models only), the Tohjo post (Johto side).
- v0.4.91 (owner, 3 Dec 2026: "Viridian is still your rival, the Magnet Train will lead to Johto once it's built, yes for number 3, we
  need the models for Arceus, Z-A and Shield"; Books foundation.md D32-D34): (1) The rival is Viridian's Gym Leader: leaders.json
  t002gym01 name "{R}" with their own team and lines; sv_world fills "{RIVAL}" in trainer names and gives the rival the brother /
  sister model; StoryState.trainer_lines takes the highest active badges:N variant. The Magnet Train goes to Goldenrod once Johto
  exists (D33); the rival battle in Victory Road (D34) waits for Victory Road (a "waiting" zone). (2) Trainer and townsfolk models
  from three games, all plain glTF with idle / walk (+ run where the game has one) in R2 sv/v4 as npc_<id>.glb (96 used by Kanto):
  * Shield (`tools/swsh_trainers.py <dir with bin/archive/chara/data/tr> <out>` -> npc_sh_<name>.glb): mdl/trNNNN_VV_<name>.gfpak
    (GFBMDL + BNTX) merged with anm/<name>_trNNNN_VV_field01.gfpak (fi0001_wait01_loop / fi0060_walk01_loop / fi0070_run01_loop) via
    `Merged`; swsh_models.convert(bake_uv, tint). Findings: vertex joints index ALL bones (not only skinned ones) once any index passes
    the skinned count; material field 14 = colours {name, 3 floats} (Col0Skin / Primary / SecondaryColor) applied through the _msk
    texture's R / G / B; groups whose bone name ends _vis with group field 3 = 1 are hidden face parts; generic townsfolk carry white
    tints (the game picks them per person), so three looks each (_a / _b / _c) are baked from SKIN / HAIR / CLOTH. Eye / mouth atlas
    cells baked as KHR_texture_transform (SvAssets.standard keeps uv1 scale / offset). Left out: models whose skin shows through the
    clothes (gentleman, officelady, railroadman, middleF, madam, businessman, reporter, postman, clerkM, seabread, mother) and named
    characters (doctor = Magnolia, assistant = Sonia, gym leaders). Shield's chara files backed up in private pokemon_shield/chara_v0/.
  * Legends Z-A (`tools/za_people.py <Z-A romfs> <out> [look ...]` -> npc_za_<body>_<role>[_VV].glb, all 64 outfits): people are
    parts on a body base, like Scarlet's player: ik_chara/model_cc_base/<b>/<b>_base.trskl (bu child, dm / df adult, em heavy, fm / ff
    muscled, gm / gf tall; df / ff / gf have no skeleton of their own and hang on dm / fm / gm) + model_cc_vr/{face,hrs,drs}/<folder>/
    <stem>.trmdl, folders recovered from pack names (`catalogue`, `looks`: an outfit's own face / hair by number, else by role). Each
    part's own bones start at the lowest weighted joint past the base's 74 (`part_slot`; the dm face starts at 164), so
    sv_character.build takes part_slot per kind. Motions: ik_chara/motion_cc_base/<b>/<ccNNNN_xxx_x>/; only the idle hashes
    (<cc>_00_00001_defaultwait01_loop.tranm), walk / run are the looping clips whose root moves 1.2-2.2 / 3.5-7 m/s; children use
    cc0001_kid_m / cc0002_kid_f, ff the fm pack. Shader IkCharacter = white albedo x ColorTableMap (8-px colour blocks, row 0 lit) per
    LayerMaskMap layer: sv_model.bake_table with ZA_PICK (skin / hair / cloth blocks; eye materials skipped; some tables are a single
    4-px block). The blocks are our pick, not read from the game's per-person palette files. Named characters (hope, jua, nu, sleeves,
    nu_member, boy, girl) are built but not used. face_parts* (blush / sweat) and eyw_* (eyewear) are skipped.
  * Legends Arceus (`tools/la_trainers.py <dir with bin/archive/chara/data/tr> <out> trNNNN_VV_<name> ...` -> npc_la_<name>.glb): one
    gfpak per trainer with a Trinity model (bin/chara/data/tr/<name>/<name>.trmdl + .trskl, read through `PackFs`); motion names don't
    hash, so idle = longest looping clip whose root stays put, walk = shortest looping clip moving 0.5-2.2 m/s, skipping clips that
    scale the waist to ~0 (hide / additive clips: picked first, they threw the body away). Used: miko (Channelers), ninja1 / ninja2
    (Fuchsia's Jugglers, Koga / Janine). Others are Hisui's named wardens / bosses.
  `tools/kanto_story.py` picks models: `CLASS_MODEL` (trainer class -> male / female lists, gender from the writer's look),
  `LOOK_MODEL` (the writers' looks), `LEADER_MODEL` (Gym Leaders by name); one of several by an md5 of zone + index, so a person keeps
  their look. People's textures are 256 px (all three converters): 96 looks at 512 / 1024 were 184 MB, now ~117 MB. They no longer
  hold the world back: sv_field `late_models()` (sv_world: every npc_sh_ / npc_za_ / npc_la_) are left out of the start download and
  `_fetch_late()` brings them in after the world opens, the model of the nearest waiting person first, adding each person
  (`_add_person`) as their model lands (checked: the world opened with 291 of 903 people, the rest arriving). The loading label's
  progress handler is disconnected after the start download (it was freed and later downloads crashed into it). Shield's youngF
  also shows skin through the trousers and is left out. libhac_merge takes "-" for no update and a "list" prefix (writes paths.txt). Contact sheets: scratchpad tm/sheet.gd
  (run from game/ with --path .; NOANIM=1 for bind poses).
  Spots: Let's Go stands several story-dependent people on one spot; kanto_story's `spread()` puts the second and later ones in a ring 1.6 m around it (six had stood inside each other at the Rock Tunnel exit).
- v0.4.92 (owner: "The textures need to be exact"): people's textures at the games' own sizes (no 256 cap) and the games' own
  colours, nothing picked by us. (1) Legends Z-A people = the game's own person records: ik_chara/sav_cc_vr/<tr>/<tr>.ccdata (all in
  pack ik_charasavm_cc_vr...; root 0 = entries {0 kind default / face / hrs / drs, 2 trmdl, 3 trmmt, 5 variation}, 3 = presets [{0
  name ra00..ra03 (+ _on with eyewear, holo), 1 [{0 part, 2 [{0 group, 1 u32 index}]}]}]); `za_people.records / looks` take, per
  outfit, the record that dresses it with its own face and hair, and build each of its (up to 4) colour presets as npc_zx_<look>_<k>
  (game/data/za_people.json = presets per look). trmmt = material variations {variation: {group: table {0 count, 1 materials [{3 vec
  params, 4 int params: u32 count + values per variant}], 2 meshes (vis groups)}}}; the preset's index picks each BaseColorIndex /
  BaseColorLayer. Colour (decompiled ik_character.bnsh pixel shader, sv_model.ik_bake): m_k = LayerMaskMap channel k x
  LayerMaskScale_k, w = clamp(1 - sum m), c = albedo x BaseColor x w, then c += m_k (L_k - c); L_k = albedo x colour_k
  (BaseColorMultiply) or the flat colour_k (hair); colour_k = ColorTableMap entry BaseColorIndex_k (1-based, DivideNumber entries,
  top half lit) when EnableColorTableMap, else BaseColorLayer_k; linear maths, sRGB textures. Baked into the albedo per preset
  (lighting, rim and the ShadowingColor tints aren't reproduced); OcclusionMap goes into the glTF occlusion slot and SvAssets'
  standard shader uses it (AO). The old ZA_PICK / bake_table guess is gone. (2) Shield: the generic townsfolk are dropped (their
  colours are picked by the game at run time from data not decoded; our _a/_b/_c tints were made up); class models keep their own
  painted textures at full size (npc_sh2_*); their look is paler than in Shield because its toon shading isn't reproduced. (3) Legends
  Arceus trainers are plain painted albedos: rebuilt at full size (npc_la2_*). kanto_story `expand()` turns za_ / sh_ / la_ pool ids
  into the built names (a person keeps one preset by spot). 177 models used (711 MB in R2 sv/v4, 2-6 MB each): sv_field._fetch_late
  now fetches only within LATE_RANGE 350 m (room people by their building's door, `room_door` hook in sv_world; the room you're in
  first) and looks again every 2 s.
- v0.4.93 (owner: "Do everything we are missing" for Kanto; first batch): (1) **Caves** (`tools/lge_caves.py <Let's Go romfs>`):
  Mt. Moon, Rock Tunnel, Diglett's Cave, Seafoam Islands, Victory Road and Cerulean Cave are Let's Go's own cave floors (FieldGround /
  Cliff / Rock meshes of bin/archive/field/<area>/<area>NN_00.gfpak, x2 scale, welded on a 0.4 m grid) drawn with Scarlet's rock
  and earth layers (`shaders/sv_cave.gdshader`: world-space three-sided projection, floor texture by slope, vertex shade from Let's
  Go's own colours) -> build/sv/cave_<area>.glb (R2 sv/v4, downloaded the first time you go in) + data/kanto/caves.json. All a cave's
  floors sit side by side in one room (Let's Go lays them out that way); ladders / holes are ROOM_WARPS (a chip "Go down to B1F"
  within 2.4 m), mouths lead out to the matching outdoor door. Each floor has FireRed's own wild table (map_wild), up to 5 Pokémon
  within 6-18 m of you on the floor you're on; height_at / blocked_at / _roam_ok read the cave floor by ray while you're inside, so
  battles work there. Outside, a cave mouth = a rough rock arch with a dark opening at each Let's Go door, turned toward the most
  level open ground (built once its tile has streamed in). Cave people and trainers stand at their Let's Go spots (people.json
  "caves"). (2) **Buildings** (`tools/lge_buildings.py <Let's Go romfs>` -> data/kanto/buildings.json, after kanto_story.py): 103
  floors with no house of their own (route gates and their 2F, rest houses, the route Centers (nurse heals), the Underground Path,
  the Safari Zone gate, the S.S. Anne's corridors / galley / deck / 18 cabins, the Game Corner basement, Saffron's gates, the upper
  floors of your house, Pewter Museum, Pokémon Tower, Celadon Department Store and Mansion, Pokémon Mansion, Cinnabar Lab and Silph
  Co., and the Elite Four rooms + the Champion + Hall of Fame) as Scarlet / Z-A stand-in rooms (plain hall a_com_building_b01, the
  houses and Z-A flats, the gym lobbies for the Elite Four, a_t03_g01 for the Champion, Z-A's café for the galley, za_pokecen).
  Doors are Let's Go's (placement section 4: destination + arrival point resolved to the floor whose doors lie nearest);
  ROOM_EXITS at a room's way in = one chip, or "Where to?" + a list ("Go out to Route 12 (north side)", "Go up to 4F", "Go to
  Will's room"); `_go_room` moves room to room without going outside; town houses with upper floors get those as extra exits
  (house_exits). People per floor: kanto_story's "zones" (upper floors now get their own people, not the ground floor's), placed
  on the room's spots facing the way in; Nurse Joy at the counter heals, the League clerks sell. (3) **Kanto music**: HeartGold's
  own Kanto themes (`/tmp/hg.nds` from Drive id 1hvHYAXor7UuDIXEUIt55j4FLNEc7rWuP; sdat_render now skips a song it can't play, and a
  jump into the middle of an event ndspy doesn't list ends that track; Mt. Moon / Victory Road songs have no loop point, so their
  json loops the whole file; the Indigo theme TAIKAIMAE renders 7.8 s and isn't used) in
  R2 music/v1: each town's theme near its doors, the four route families, Viridian Forest, Mt. Moon cave theme in caves, Victory
  Road, Center / Gym / Mart / Oak's lab / Indigo; Kanto wild / trainer / Gym Leader battle themes (`KANTO_SONGS` in sv_world,
  read by rt_battle). The field's 1 s music check no longer overrides a battle's song. Route-song families are our reading of
  HGSS's names, not checked by ear.
- v0.4.94 (owner: "Keep going", second batch): (1) **Surfing** (sv_world `surfing`): a "Surf" chip when water deeper than 0.6 m
  (`water_surface`: rivers / lakes from water.bin, or the sea at y 0 below -0.6 m ground) is 2.2 m ahead; your own Water type of
  1 m or more, else a borrowed Lapras (`_surfer_pick`), drawn 1.3x life, your seat at 0.62 of its height (`_mount(..., seat_frac)`:
  swimmers' back bones sit low in the body, so the box gives the seat); 7 m/s (Dash x1.8), field_00 / field_02 motions, gentle
  bob; "Get off" when walkable land is 2.2 m ahead. No wild Pokémon or trainers start a battle while surfing; the buddy hides.
  `_mount()` is the ride loading shared with flying. Not yet: Surf encounters (FireRed's water tables). (2) **Evolution by item**
  (BattleRules `STONE_TARGET` = stone item id -> the targets it makes (the usum table's item arguments don't match our ids),
  `LINKING_CORD` 9001 = trade evolutions (methods 5-7, Legends Arceus' way), `item_evolution(mon, item)`); the bag uses stones /
  the Cord on a party member (za_menu `_bag_use_on`) -> `RtBattle.evolve_now(field, mon, to)`: the field evolution scene with a
  caption strip in place of the battle HUD (move learning too). Linking Cord added to data/sv/items.json; the Celadon
  Department Store's clerks (t007r05xx; Let's Go's t007r01 is Celadon Mansion, the names were swapped) sell the nine stones +
  the Cord (lge_buildings STONES). (3) **Items in the world** (`tools/kanto_items.py <pokefirered>` -> data/kanto/items.json,
  86 balls): FireRed's item balls (map.json object events with OBJ_EVENT_GFX_ITEM_BALL + data/scripts/item_ball_scripts.inc
  `finditem`), placed by their fraction of the FireRed map over our route (snapped to the route's points), town (doors' box),
  cave floor (its box, height by ray) or stand-in room (around its middle); TMs and key items left out (no TM system; Silph
  Scope / Card Key aren't needed), Scarlet has no Repel. A red-and-white ball with a sparkle; "Pick up" within 1.6 m ->
  Platinum's SEQ_FANFA1 + "You found a X!", Save flag item_<id>. Pokefirered: sparse clone in the scratchpad (git sparse-checkout
  add data/maps data/layouts data/scripts). (4) Battle **lock-on** (rt_battle `locked`, chip "Lock on" / "Lock off"): the
  camera keeps the foe in front of you. (5) **Indigo Plateau** signs (outside the League, a name plate in each Elite Four room),
  all eight Badges needed to go in, and each Elite Four room's door stays shut until its Trainer is beaten
  (`_exit_blocked`). (6) Shield people (npc_sh2_*) get Godot's toon lighting (diffuse_toon / specular_toon) for Shield's cel look;
  their own lightToonTable ramp isn't exported. Still open: the Plus gauge picture, Surf encounters, Rocket grunt outfit, the Z-A
  fly-to map.
- v0.4.95 (owner: "Keep going", third batch): (1) **Surf encounters** (`python3 tools/kanto_surf.py`, run after lge_kanto_towns /
  world_tiles, which rewrite world_layout.json): FireRed's water tables (slots 60 30 5 4 1 %, one entry per slot so Route 21's
  Tentacool keep their own level ranges; `lge_kanto_towns.map_wild(map, 'water_mons')`) as world_layout `routes[*].surf`, `surf_towns`
  {at, wild} (7 towns with water) and `surf_sea` (Route 21: Routes 19-21 are open sea, no route of their own). sv_world `_surf_wild`:
  while you surf up to 4 Pokémon surface 10-28 m off on the water, half under it, bob and swim within 9 m of where they came up
  (`_surf_swim`; sv_paldea skips `water` Pokémon in its own steps); swim into one = a battle right there with `water_battle` on
  (height_at = the water surface, blocked_at = land), so RtBattle needs no change; they dive when you get off. Swimmers out on the
  water now battle you while you surf (`_watch_trainers` only looks at trainers on water then). Caves have no water surface, so
  FireRed's Seafoam / Cerulean Cave surf tables aren't used. (2) **Victory Road rival (D34)**: Let's Go's TRID_NULL spot (r023d0102)
  has no team; kanto_story gives it the rival's Viridian team (leaders.json t002gym01) 3 levels up, name {RIVAL}, id
  `rival_victory_road`; sv_world gives the brother / sister model and `show_if: badges:8`. Show / hide rules now run in the room or
  cave you're in too, and hidden trainers don't challenge. (3) Vermilion harbour's people (t006r0301) stand outdoors (kanto_story:
  any zone of an open-world area). (4) **Plus gauge** = Legends Z-A's ring gauge (battle/btl_app_gauge_00, its Mega gauge) pinned
  bottom right by the moves, `ZaBattleHud.show_plus(0..100)` plays its "gauge" animation held at the charge; R-stick prompt and the
  equip state's plates hidden; "ready" not played (its flash is a 400 px white square we can't cut to shape). Ui2dPane learnt what
  it needed: tex2_mode 3 = map 0 a turning mask x map 1 the shape (the half rings), and map 0's wrap modes 5 repeat / 6 mirrored
  repeat (`wrap0`; panes whose UVs run 0..2 draw quarter glows as whole circles, Z-A's dotted page backgrounds now tile). Checked
  main menu, bag, summary, Pokédex, help before / after: only those backgrounds changed. (5) **Fly-to map**: "Fly to..." opens
  Z-A's map screen (`ZaMenu.open_fly(field, points)`, `m.picked`) on `assets/sv/kanto/map.png` (`python3 tools/kanto_map.py`: drawn
  from build/world/kanto.npz, 4 m a pixel, height shading, roads from splat layers 52 / 21, rivers, sea; + map.json region) with a
  marker per visited town; tap one to fly. sv_world `map_info()` also makes the menu's Map page show Kanto. (6) In battle the chip
  column moves to the left above your card (`TouchControls.chips_left`): Lock on had sat on the move diamond. (7) The Power Plant
  grunt wore the rival's model: now Z-A's suited businessman. No Rocket uniform exists in the games on disk (Z-A's generic outfits
  have none, Scarlet's tribem / tribef are Team Star) — still the owner's call.
- v0.4.96 (owner: "when a battle starts, you can control your pokemon ... the player steps back", real-time, and "keep" the Z-A
  attacks on the trainer): **Battle Style** setting (Save.settings `battle_pilot`, default on; Settings row "Battle Style: Command /
  Control"; the settings list packs its rows into Z-A's 7-row space when there are more). Control (RtBattle `pilot`): after the
  send-out the trainer steps back 3 m (`_step_back`); the stick drives your Pokémon relative to the camera (`_pilot_mine`,
  `_stick_dir`; a tapped move still runs in on its own unless you steer, and fires in reach); the trainer walks / runs after it past
  10 m, stopping 6 m away, and otherwise turns to watch (`_trainer_follow`; not while surfing); escape = your Pokémon 30 m from the
  foe; the camera follows the Pokémon (sv_field `piloting()` / `cam_point()`, target height from its size, `cam_dist` 4.6 + 1.1 x
  height up to 10, back to 4.6 at the end) and lock-on aims from it. Wild Pokémon still go for the trainer: while the red eye is up
  (`_incoming`) Dodge rolls the trainer, otherwise it rolls your Pokémon 2.6 m (`_pokemon_roll`, 0.45 s in which the foe's moves
  miss it: "<name> dodged the attack!"). sv_field / sv_world skip the player's own walking while piloting. Battle chips (Lock on) now
  sit top left (`TouchControls.chips_left`), off the fight.
- v0.4.97 (owner: "have an option to switch back and forth between trainer and pokemon"): in any battle a chip next to Lock on swaps
  who the stick moves (`_pilot_chip` / `_toggle_pilot`: "Move trainer" while you control the Pokémon, "Move Pokémon" otherwise);
  Battle Style only picks how a battle starts.
- v0.4.98 (owner's phone shots: "there shouldn't be two floors in the player house, the world seems empty, the Fly and Talk
  buttons don't disappear when other menus should be on top"): (1) `TouchControls.cover(on)` (counted) hides the stick, the
  chips and Menu and ignores their keys while a full-screen menu is up; ZaMenu and ZaMoveScreen call it in _ready / _exit_tree.
  Any new full-screen menu over the field must do the same. (2) Your house is one floor: tools/lge_buildings.py `DROP`
  {t001r0102} (the bare hall "Your house, 2F"; Scarlet's room has its own stairs). (3) The house's resident spots
  (ROOMSPEC a_t01_i01) were (2, -4.5) = inside the stairs: now (-2.5, -3) facing you, (3.5, -2), (-4, -6) (checked with the
  floor probe, scratchpad za/probe.gd); sv_world drops a room's spare layout spots beyond its written residents, so your house
  holds Mom alone (no strangers). (4) `tools/kanto_yards.py` (run after lge_kanto_towns, before world_tiles): a Scarlet front
  yard for every town house (hedges down the sides and along the front with a gap at the path, geranium pots by the door,
  shrubs at the front corners, a fruit / shade tree at a back corner, a garden table in about half), skipping streets, water,
  slopes, other buildings, doors and people's spots; decor marked `yard`, hedge walls as layout `blocks` [x, z, r, 1] read
  into `_dblock`. (5) ZaFont loads its fonts as imported resources (`_otf`): the APK packs only the imported font, so reading
  the raw .otf failed on phones and the system font drew ₽ (U+E300) as 締. Satchel "streaks": not reproduced here (opengl3
  and Vulkan mobile both clean at 2000x1510).
- v0.4.99 (owner: "None of them have a talk thing, also is that the way the talk thing is supposed to be in Legends Z-A or how
  the fly or go out buttons are supposed to be?"): (1) sv_field `_update_chips` returned before `_update_talk()` in rooms without
  ROOM_WARPS (every house), so nobody indoors could be talked to; fixed. (2) TouchControls chips now look like Z-A's field guide
  (hud_guide_00's lines = hud cmn_opguide_parts_02: button mark + word on a soft dark shadow, bottom right): `_style_chip` puts a
  Ui2d in each (still a Button, transparent, so taps work), scaled short side / 1080; marks by order GLYPHS (A, Y, R, L, ZR, ZL;
  pad A / Y / RB / LB press chips 0-3), Menu = X. A "talk" chip goes first (A / Enter). Battle chips on the left align left.
- v0.4.100 (owner: "Yes do that" = doors as in Legends Z-A, no Go in / Go out buttons): sv_field `_update_chips` no longer shows a
  "door" chip. Outdoors `_walks_in(key)`: a house door when you're within 2 m in front of it and 1.1 m of its middle line, pushing
  against its facing (`_exit_at`'s heading); a cave mouth / gate within 2.5 m, pushing toward it -> `_go_in`. Indoors: pushing back the
  way you came in (opposite the room's arrival heading, dot > 0.6), on the arrival spot (1.5 m) or past it toward the doorway (within
  2 m of the line through it) -> `_room_exit` (a list still asks "Where to?" when a room has several ways on). `_move_dir` = the
  stick's world direction (zero when standing). Ladders / holes in caves (ROOM_WARPS) keep their chips. Also: sv_world's
  `_near_door` never looked at `cave_doors`, so Kanto's cave mouths, gates and rest houses had no way in; it does now. Checked in
  xvfb: into your house from the doorstep in 5 frames, out again by walking back in 6.
- v0.4.101 (owner: "Is talk prompts the same as the games?"): no, it was a corner button. Z-A's own talk prompt is ui pack
  `arc/uidatafield_action_helpfield_action_help_00.arc.trpak` (exported to assets/ui2d/field_action_help): field_action_help_00 =
  L_icon_00 (quest / map-jump markers, not used) + L_interact_00 at (39, -68) from the target's point = field_action_help_interact_00
  (button mark P_btn_key_00 + T_action_00; T_name_00 / W_bg_01 hidden), words from field_action_help.mstxt (Talk, Investigate, Pick Up,
  Enter, Leave, Climb Up...). sv_field `action_help(slot, key, label, world_point, cb)` / `action_help_off(slot)`: one prompt at a time,
  projected from the person's head (+1.75 m) / the sign / the item ball each frame (`_ah_place`, hidden behind the camera, under menus,
  in battle), scale short side / 1080, a transparent Button over it to tap, and a hidden TouchControls chip (`show_chip(..., hidden)`)
  so A / Enter still work. Used for Talk (people), Investigate (signs) and Pick Up (sv_world item balls).
- v0.4.102 (owner: "Since we don't have buttons what would be the best way to do that then? Also, is there no back button when you are
  in menus"): (1) Doors get Z-A's floating prompt as a tappable button (sv_field `_door_prompt` / `_door_prompt_off`, slot "door"):
  "Ⓐ Enter" 2 m over a house door / cave mouth while you're within `_near_door` range, "Ⓐ Leave" at the way out of a room (near the
  arrival spot or between it and the doorway), and cave ladders / holes (ROOM_WARPS) as "Climb Down" / "Climb Up" (`_warp_word`; other
  labels kept, e.g. "Go to Will's room"); they replace the old corner chips. Walking in / out still works. A person in front of you takes
  the one prompt (Talk wins). (2) Every ZaMenu page has a B guide in the bottom bar: Summary, Pokédex, Map and Trainer Card gained
  "Ⓑ Back" (sc "bar" items ["button_b", "Back", _pop]); the main menu has "Ⓑ Close", the bag / shop / help / settings already had theirs.
  The phone's back gesture also goes back one page.
- v0.4.103 (owner: "Instead of showing the B just show the words"): ZaMenu's guide bars (the bottom bar `_apply_bar` and the in-page
  guides `_guides`) hide each guide's button mark (cmn_opguide_parts_00 P_option_ds_00) unless a controller is connected
  (`ZaMenu.pad_marks()` = Input.get_connected_joypads() not empty); words-only guides sit BAR_GAP_WORDS 44 apart (76 with marks).
- v0.4.104 (owner: "would it be better to stick to the layout of Let's Go, how big it is and the way the terrain was" -> "Yes go back"):
  Kanto is back to x3 (tools/lge_kanto.py SCALE = TOWN_SCALE = VSCALE = 3, N 2048 = 4 x 4 tiles, region origin -1024; Kanto ~1.6 km
  across). At x9 Let's Go's pieces were stretched and the land between them invented. Now Let's Go's own ground is kept as drawn:
  no dirt-track cut (its paths keep their width), the roll noise is a faint 0.25 / 0.1 m, no invented groves or lone trees on the
  routes (a few bushes at the edges, town trees / bushes stay), and the made-up land (seams, the border) ends in a ragged coast
  beyond 150 m (+-45 m noise) from real ground instead of filling the grid to a square edge (EDGE 120). Since SCALE == TOWN_SCALE
  the warp is linear, so every old world coordinate is exactly / 3 (the Watch posts in sv_world.WATCH were divided). kanto_map.py
  draws 2 m a pixel (1024 x 1024). Rebuilt in order: lge_kanto -> world_tiles -> lge_kanto_towns -> kanto_yards -> world_tiles ->
  kanto_surf -> lge_caves -> kanto_story -> lge_buildings -> kanto_items -> kanto_map, then tiles uploaded to R2 world/v1 (new
  hashes, so phones re-download). Let's Go's field / message / trainer / chara tr folders come from the private bucket
  (`r2_private.py down lets_go_eevee/romfs/bin/archive/field ...`); /tmp/lge had only the caves. The x9 build is kept in
  build/world/v1_x9 (not uploaded). Towns: Let's Go paints whole towns as path, so the street cut stays in towns only (half
  width 4.5 m, lawns between); routes keep Let's Go's paths as drawn.
- v0.4.105: saved locations from the x9 world are moved onto the x3 land (sv_world `_x3_save`: pos x / z divided by 3 once,
  marked `kanto_x3`; za_menu / sv_menu write the mark); the Seafoam guard and the Power Plant grunt in `people_models` were still at
  x9 coordinates.
- v0.4.106 (owner: menus to draw and behave exactly like Legends Z-A, from the Z-A decompilation; notes with addresses are in the
  PRIVATE Pokemon-Game repo, `Reverse Engineering/Pokemon Legends Z-A/catalogue/code/systems/ui_ui2d_port.md`). nn::ui2d as Z-A runs it:
  (1) Placement: a pane's translate is from its parent's own point, plus +-half the parent's CURRENT size when its parent-relative
  bits (origin byte bits 4-5 / 6-7: 1 left / top, 2 right / bottom) ask for it, whatever the parent's own origin is
  (`Ui2dPane.PARENT_REL`). The old "(child fraction - parent origin fraction)" maths and the window-children hack are gone.
  (2) Alpha / visibility: matched what we had (own alpha x the alpha handed down; only panes with the influence flag hand theirs
  down; a hidden pane skips its children; an influencing pane at alpha 0 skips its subtree too).
  (3) Windows: frames are drawn FIRST and the content over them (`show_behind_parent`); window flag bit 4 = no content (27 Z-A
  windows: flags 18 / 19 / 27); modes 1 / 2 force the pane's height to the top frame size; mode 2's left cap spans W - right;
  content = the inner rect grown by the content inflation (s16 in 1/16 px; all 0 in Z-A's files). File flag bit 1 = frames take
  the vertex colours (as before), bit 0 = one material for all.
  (4) Text: the block of lines is placed by the text position, each line in the block by its line alignment (0 follows the
  text position, 1 left, 2 centre, 3 right); FLVC on a text pane sets top (LT / RT) or bottom (LB / RB) colour.
  (5) Animations: hermite / step evaluation already matched Nintendo's (duplicate-frame keys jump); playback now starts at the tag's
  start frame and loops inside the tag range (no Z-A file uses a non-zero start).
  (6) FLPS = procedural-shape animation; target 8 = outline width. The shape lives in the pane's ui2dsys user data (not exported),
  so panes with FLPS draw as a circle (square) / pill outline (`_draw_ring`). The Plus gauge's "ready" (btl_app_gauge_00 P_eff_00:
  104 -> 400 px, outline 50 -> 0) now plays as an expanding ring when the gauge fills (za_battle_hud.show_plus).
  Bag (BagPage / BagUi in the decomp): an empty pocket shows T_noitem_00 and plays the page state "noitem_bag" (list, party and info
  sections away, empty-list plates in); a pocket with items plays "ptn_item" back; Favorite re-selects the focused entry after the
  list refresh (it lost its highlight) and asks for PLAY_UI_BAG_FAVORITE / _REMOVE (not rendered yet: DECIDE stands in, `sfx_or`).
  Checked unchanged (pixel diff, Vulkan mobile, 2176x1812 and 2520x1080): main menu, bag list, summary. Not found in the decomp
  this pass: key-repeat timing and cursor wrap rules (UikitGridPanel / UikitCursor create callbacks aren't read yet).
  Godot for previews here: the 4.5.1 release zip into ~/tools/godot, `apt-get install -y mesa-vulkan-drivers`, then
  `godot --headless --path game --import` once. APK not released this session (no Android SDK / export templates installed):
  run `tools/build_android.sh` WITHOUT --bump to ship the raised version.
- v0.4.107 (owner: "do the ui toolkit"): Z-A's UI kit navigation, from its code (addresses in the PRIVATE Pokemon-Game repo,
  catalogue/code/systems/ui_uikit.md). (1) `ui/system/bin/uvc_project_setting.bin` (loaded by UikitManager::Initialize) = the kit's
  two enums: input actions 1-21 (LEFT RIGHT UP DOWN DECIDE CANCEL SP_1 SP_2 L R ZL ZR .. PLUS MINUS .. STICK_R_*) and default sounds
  1-14 (DECIDE CANCEL SELECT OPEN CLOSE CATCH RELEASE BEEP CURSOR_RETURN PAGE_SCROLL TAB SELECT_END PAGE_SWTICH [sic] CURSOR_PAUSE);
  the .truiv views' empty sound strings = these defaults. (2) Grid panel (`scripts/za_ui_grid.gd`, ZaUiGrid): cells row- or
  column-major; per-axis loop mode 0 stop / 1 wrap in the row or column / 2 carry into the next row, wrapping at the grid's end;
  a step skips empty, disabled and same-button cells; sounds: move, + return on a wrap, end when blocked with room the other way,
  and a HELD repeat that would wrap stops and plays pause once (first press wraps). ZaMenu `_nav` / `_process` use it: screen keys
  "cols", "loop" [h, v], "usable"; one-column lists keep "lr" and "scroll"; OS key echo is ignored, the kit repeats itself.
  Repeat timing (REPEAT_DELAY 0.4 s / REPEAT_EVERY 0.1 s) is OURS: system/hid/Setting/HidInputSetting.bin holds bindings only and the
  pad classes' repeat check wasn't traced to its numbers. (3) Element defaults from the create callbacks: Button active / passive /
  select / unselect / key_select / cancel / keep (+ bounding pane), Cursor normal / loop / catch / decide, Body in / keep / out /
  f_in / f_in_keep / f_out, ContextMenuItem plate / text / select / unselect / key_select / keep, ScrollPanel frame / barStart / barEnd
  / barBody / barBounding, Gauge body / gauge / number / green / yellow, Switch select00/01 + arrow00/01, Tooltip bg / text / in / out.
  (4) Sounds added from Z-A's UI.bnk (`tools/za_ui_sounds.py` EVENTS): CURSOR_RETURN, SELECT_END, CURSOR_PAUSE, PAGE_SWTICH, CATCH,
  RELEASE, SORT_COMPLETION, BAG_FAVORITE(_REMOVE); PLAY_UI_COMMON_ERROR doesn't exist in Z-A (the shop's "can't afford" now BEEP).
  (5) `tools/za_romfs_get.py <out> <path>...` reads single files from the private Z-A romfs tar with ranged requests (index cached in
  ~/.cache); Oodle needs ~/tools/ooz/libooz.so (build: CLAUDE.md Scarlet section). Checked in xvfb: presses step and wrap, a held
  key walks to the end and pauses, the bag still pages.
- v0.4.108 ("Keep going" on the UI kit): (1) `scripts/za_context_menu.gd` (ZaContextMenu.open(parent, point, labels, pattern),
  `await chosen` -> index or -1) = Z-A's pop-up choice menu on context/cmn_context_00: rows cloned from cmn_context_item_00 (78 px,
  window + scissor resized to the row count, at most 8), "pattern" frames 0-3 = the opening direction (only pattern 0 is used: in the
  upward patterns the layout flips just the window and the game's code moves the rows, so we open down-right and shift up to fit),
  "in" / "out", rows select / unselect / key_select, cursor on N_cursor_00, UI kit grid movement with wrap + return sound, A / tap
  picks (DECIDE), B / tap outside backs out (CANCEL). ZaMenu `_ctx` holds input while it's open. (2) Bag: A / a second tap on an item
  opens Z-A's item pop-up beside its row: "Use this item" (msg_ui_bag_03_01, usable items only), "Favorite" (03_08), "Cancel" (03_09);
  Z-A's "Give to Pokémon" (03_02) is left out until Pokémon hold items. (The decomp catalogue's "OpenItemMenu" / "OpenTossMenu" are the
  party guide setup and the Rotom appliance list.) (3) Pokédex list = a 7-wide grid ("cols" 7, loop STOP / STOP, "usable" = visible
  cards); past the bottom / top row the page turns keeping the column (`_dex_scroll`). Checked in xvfb + a Vulkan picture of the pop-up.
- v0.4.109 ("Keep going"): (1) Bag sorting as Z-A (BagUi::OpenSortMenu / ApplySort): − (key minus / pad Back) or a tap on the
  bottom-left sort label (T_option_00, which now shows the current order) opens a ZaContextMenu of msg_ui_bag_sort_01..05 (Type /
  Name / Numerical / Newest first / Favorites first); applying plays PLAY_UI_COMMON_SORT_COMPLETION and shows msg_ui_bag_sort_msg_0N
  in the detail panel; Save.data.bag_sort. Our items have no category, so Type order = number; Newest = the bag dict's insertion order.
  (2) Main menu party strip: tapping a Pokémon opens Z-A's party pop-up (static table _GLOBAL__sub_I_0171: main_menu_03_01 Check
  summary, 03_02 Swap Pokémon, 03_03 Change moves, 03_04 Restore health, 03_06 Cancel, 03_07 Give an item to hold; shown: summary,
  swap (2+ Pokémon), restore health (hurt + a healing item), cancel). Swap = Z-A's lift / release: the slot's L_base_NN and button
  play "lift" + PLAY_UI_COMMON_CATCH, the next tapped slot swaps, both "release" + PLAY_UI_COMMON_RELEASE; B / the same slot puts it
  back (`_swap_from`). Restore health uses the bag's potion that covers the missing HP with least to spare (`_best_potion`).
- v0.4.110 ("Keep going with all those"): (1) **Boxes**: the main menu's first button opens Z-A's box screen (box/box_*; 8 boxes
  x 30, Save.data.boxes; caught Pokémon go to the first free box slot when the party is full): tap / A lifts a Pokémon
  (PLAY_UI_COMMON_CATCH_POKE), tap another slot or a party slot to swap / place (RELEASE_POKE); the party must keep one able
  Pokémon (else BEEP); the status panel shows the focused one (name, level, nature, moves with type frames, shiny mark only when
  shiny); moving past the box's left / right edge turns the box (ZaMenu's new screen key "edge": Callable(sel, dir) -> handled,
  the grid panel's edge hand-off) with PLAY_UI_BOX_LIST_IN / OUT. (2) **Change moves** (party pop-up main_menu_03_03): Z-A's
  waza_remember screen (ZaMoveScreen, now drawn one layer over the menu, menu stage hidden while it's open) lists moves the
  Pokémon learnt by its level and doesn't know; picking one asks which to replace, PLAY_UI_COMMON_WAZA_ACQUIRE. (3) **Held items**:
  bag pop-up "Give to Pokémon" (03_02) for Berries / Battle Items / Other Items / Medicine, then tap a party slot (an old held item
  goes back to the bag); party pop-up "Put away held item" (03_11); party slots show Z-A's held-item mark (item_on). Effects in
  BattleRules (`held`, `berry`): Oran / Sitrus at half HP, cure berries + Lum + Persim, Leftovers (1/16 a tick), Life Orb (x1.3,
  1/10 recoil), Choice Band / Specs x1.5, Muscle Band / Wise Glasses x1.1, type-boosting items x1.2, Shell Bell, Everstone (no
  level evolution), Lucky Egg (EXP x1.5). Checked in xvfb. Still ours: key-repeat timing (0.4 s / 0.1 s; not found in Z-A's data).
- v0.4.111 ("Keep going"): the main menu's two panels, as Z-A's MainMenu::SwitchMenuPokelistPattern does it: Right off the
  button list moves the cursor onto the party row and plays the layout's "ptn_pokelist" (party title lit, menu list dimmed to
  102, N_poke_info_00 replaces the place / play-time panel); Left off the first Pokémon or B goes back ("ptn_menu"); A / tap on a
  Pokémon opens the party pop-up; a tap on a menu button while on the party goes back and presses it. The panel shows name,
  level, gender, shiny mark, HP gauge + numbers, held item and the four moves (cmn_skill_button_00's text pane is T_00), and
  its pointer follows the slot (cmn_window_00 "ptn_tail", frame = slot). `_nav` now calls a screen's "edge" for left / right
  on one-column lists too. Found: our main_menu export lacked six main_menu_top_00 animations (ptn_pokelist, ptn_power,
  ptn_progress, ptn_quest_icon / _parts / _text); re-exported from arc/uidatamain_menumain_menu_report_00_eng.arc.trpak (other
  archives may have the same gap). The type labels in this panel (cmn_type_text_00) take a run-time picture
  "grptxt_icon_type_text_NN_00" that isn't in any exported pack, the eng UI packs or the uitex packs (only the dummy is), so
  they stay hidden; the status page's type icons are the 60 px grptxt_icon_type_* symbols, not these labels.
- v0.4.112 ("Keep going"): (1) Audit: every exported ui2d archive compared against all 173 Z-A UI packs (non-language copies;
  scratchpad audit.py pattern: per SARC, its bflans vs our anims for layouts we have, missing ones exported and copied). Only the
  main menu had missing animations (fixed in 0.4.111); the check was proved by hiding one bag animation and seeing it restored.
  (2) The party panel's guide (A_opguide_00), read from Z-A's code + program strings: MainMenu::SetupOptionGuides builds entry 0
  "Auto Heal" (main_menu_02_08, input CAMERA_ANGLE), 1 "Swap" (02_03, UI_SP_2), 2 "Swap Held Items" (02_09, UI_SP_1);
  MenuWindow::SetOpGuide shows 1 while the party has the focus (or during a swap), 2 when the Pokémon holds an item (or during
  a held swap), 0 on a condition deep in the save code (ours: someone hurt + a healing item in the bag). Tap a guide, or Y / X /
  right-stick press with a controller (marks only then; SP_1 = Y, SP_2 = X, CAMERA_ANGLE = R3 is our reading of the names).
  Auto Heal uses the best-fitting potions until each hurt Pokémon is full; Swap Held Items lifts the item (button "item_lift")
  and trades with the next slot picked ("item_release"); B puts it back. Z-A program strings: the exefs main NSO unpacks with
  Python + lz4 (segment headers at 0x10, compressed sizes at 0x60, flags 0x0C), no hactool needed; its string records are
  {u64 hash, char* ptr, u64 length} (private bucket legends_za/update_v2.0.2/exefs_v2.0.2/main; decompiles in the PRIVATE
  repo decomp/cpp_v202, index cpp_v202_index.tsv.gz maps address -> file).
- v0.4.113 ("Keep going"): Z-A's type and status labels found: they're in the "dummy_icon" UI pack
  (arc/uidatadummydummy_icon_sick_eng.arc.trpak, two SARCs: dummy_icon_type + dummy_icon_sick; the program builds the names from
  "grptxt_icon_type_text_" / "grptxt_icon_sick_text_" + number / name). Exported to game/assets/ui2d/dummy_icon (68 textures, ^q =
  full colour): grptxt_icon_type_NN_<name>_00 (+ _color_00), grptxt_icon_type_text_NN_<name>_00 (150 x 36 = cmn_type_text_00's
  picture: icon + English name), grptxt_icon_sick_<s>_00 and grptxt_icon_sick_text_<s>_00 (172 x 36 = cmn_sick_text_00; s = doku,
  dokudoku, mahi, nemuri, yakedo, koori, hinshi). ZaMenu.type_text_tex(type) / sick_text_tex(status code or "faint"): the party
  panel shows both type labels and the status label (fainted / PAR / SLP / PSN / BRN / FRZ), the summary page's type labels now use
  them too (it had the 60 px type symbols). Key-repeat timing: the UI kit's repeat check is a virtual on the pad (vtable 0x3beb700
  slot 17) that asks two device objects reached through a handle table; not traced to numbers, REPEAT_DELAY / REPEAT_EVERY stay ours.
- v0.4.114: battle status marks. Our card's L_sick_00 (btl_app_pokeplate_sick_00) picks its picture with the "switch" pattern
  (frame 0 PAR, 1 PSN, 2 bad PSN, 3 FRZ, 4 BRN, 5 SLP, 6 fainted: the order of its texture keys, btl_app_sick_*), shown only while
  the Pokémon has a status (ZaBattleHud._sick_mine); the foe plate's L_sick_00 (cmn_sick_00) gets the dummy_icon picture
  grptxt_icon_sick_<s>_00 (ZaMenu.sick_icon_tex, ZaBattleHud._sick_foe). Checked in a Vulkan render (PAR Pikachu vs PSN Rattata).
- v0.4.115 (screen audit against the decomp, parent session's list; notes in the private repo ui_uikit.md "Summary page"):
  (1) Summary (StatusPage): Pokémon change plays PLAY_UI_COMMON_TAB_POKE (was SELECT_POKE); the size row (P_base_height_00,
  "Size classification") is shown with L_size_height_00 "size_change" frame from the height roll mon.size (Z-A's buckets: < 16
  -> 2, 16-47 -> 1, 48-207 -> 0, 208-239 -> 3, >= 240 -> 4); the markings row shows (no marks yet) without its edit window
  L_mark_window_00; P_icon_ball_00 = the ball it was caught in (mon.ball item icon); held item as SetHeldItem: name + icon +
  description (T_item_02), or "—" (status equip_02) with icon / description hidden. (2) Pokédex list: Z-A's sort menu (+ / pad
  Start / tap on the sort corner; msg_ui_pokedex_list_sort_00..05: number, name, weight heavy / light, height tall / short;
  Save.data.dex_sort; SORT_COMPLETION; A_sort_00 re-laid out after the text changes as RefreshSortAlignment does). Unseen
  entries keep number order after the known ones (ours). (3) ui2d alignment rows: only wide PICTURES keep their place (a
  backdrop such as the HP numbers' plate); holder panes and parts now pack with the text, as Nintendo's alignment pane does
  (the sort icon group no longer sits under a long sort label; the party panel's status label now sits right after the name).
  Not audited yet: map, trainer card, Help & Settings / Settings, shop, move relearner; Pokédex detail / map pages not built.
- v0.4.116 (rest of the screen audit + the Pokédex pages; notes in the private repo ui_uikit.md "Move relearner"):
  (1) Shop = Z-A's ShopBuyUi / ShopSellUi: the clerk's Buy / Sell / Leave choice (shop_00..02, ZaContextMenu), count selector
  (cmn_numselect: ±1 / ±10, wraps, ITEM_COUNT), bulk list (X: BULKBUY_ON / OFF, REGISTER / REGISTER_OUT) + summary pop-up
  (checkpop), sell view (half price, no Key Items), MONEY_MINUS / PLUS. ZaMenu screen key "grab" = an input interceptor run first.
  (2) Move screen (ZaMoveScreen) = WazaRemember: `ask()` (level-up: list_switch_01 + skill_switch_01) and `change()` (party pop-up
  Change moves: relearnable list on the left, list_switch_00; picking one = ShowForgetList: list_off 1 dims it, skill_switch_00).
  Slots select / key_select / selecting / release / setting + WAZA_ACQUIRE; Z-A's system window (msg/msg_sys_00) asks
  msg_ui_omoidashi_waza_msg_05 with Yes / No at its N_context, then msg_ui_oshie_waza_msg_10. Don't play list_off in the
  single-move state (its FLVI keys force the list visible). Status boxes L_status_00..05 aren't in reading order (0 2 4 / 3 5 1).
  (3) ui2d: window flag bit 0 (one material for all) = frames 1+ take frame 0's colours (their materials are texture-only; the
  system window drew white). Materials whose map 0 is Z-A's plain white sheet (common_wt_*) draw map 1 as the picture
  (`map1_is_main`, FLTP / FLTS index 1 then drive it): the map icons, pokedex_top, hud.
  (4) Map (MapUi): fly points = clones of map_icon_center_00 (fly_onoff 1 shows the wing + T_name_00), the map_cursor_00 in the
  middle, tap / pad picks a town (it slides to the middle, select + key_select), a second tap or A = Travel Here / Cancel
  (map_03_04 / 03_08) + MAP_WARP; player marker rotate_icon = 360 - heading°, rotate_camera = 90 + camera bearing.
  (5) Settings (OptionUi): Gameplay / Camera / Sound tabs (msg_option_setting_tab_01..03; L / R, Q / E or tap), Z-A's row labels
  and explanations in T_explanation_00 (ptn_text 0), volume rows play CONFIG_BGM / SE / PM_VOL, Restore Defaults asks
  msg_ui_option_select_03, leaving with changes asks msg_option_10_01 (No puts the old values back). New setting key "cries"
  (stored, not used yet). ZaMenu screen key "back" = what _pop does for that page.
  (6) Trainer Card: Z-A has none (its menu has no profile page); ours stays on player_select_confirm_00 as a port addition.
  (7) Pokédex: A / tap on a registered card opens the entry page (pokedex_detail, PokedexDetailPage::RefreshEntry): number,
  name, gender marks, type labels, height (species.json height is cm; species Scarlet lacks fall back to BattleRules h) / weight,
  entry, the 3D model on the right, L / R or the arrows step through registered species; Y / the Habitat guide opens
  pokedex_distribution: our region map in L_map_00's P_mbase_00 with pokedex_distribution_zone_00 marks ("active") at each route,
  town water and cave the species lives in (world_layout routes / surf_towns, data/kanto/caves.json), day / night / only_day /
  only_night from la_time.json, "Habitat unknown." when nowhere. Shield-only species show "— kg" and no entry.
- v0.4.117 (owner: "finish the UI work"): (1) Intro (sv_intro.gd) on Z-A's layouts: the talk window is ZaMsgBox (msg/msg_00:
  typed two-line pages from `paginate`, speaker on the name tab, ▼ cursor while waiting, MESSAGE_ON on each tap), choices are
  ZaContextMenu opened from the window's N_context (a choice must be made: backing out reopens it), the partner carousel's
  "Choose X" / "Show me others" go through the same menu (a swipe still changes the Pokémon; its label updates in place),
  Adventure info = pages in the talk window, the name entry = Z-A's settings card player_select/player_select_confirm_00
  (heading = the prompt, Name row = what's typed, an OK button; the phone keyboard types into an off-screen LineEdit; a tap
  on the name row brings the keyboard back). `_box` / `_choices` are now invisible Controls holding the window's / menu's
  screen rectangles for the camera framing. ZaMsgBox: ptn_name frame 1 SHOWS the name tab (it was reversed), `cursor(on)`,
  `show_partial`, `window_rect()`, `context_point()`; msg_00 replaces the cursor picture with an untextured procedural
  shape, drawn as a ▼ (`Ui2dPane.shape = "tri_down"`). Title: Z-A fonts for "Tap to start", the version line and our logo;
  Z-A's "Press A" picture shows only with a controller. Z-A's title goes straight into the game; our list stays on
  option_top_top_00. (2) Godot-drawn leftovers: the update pop-up = caution/caution_00 (white card, its text block) + a
  ZaContextMenu "Download and install" / "Later" (B / tap outside = Later) + transition/cmn_timer_00 while downloading
  (`open` still = the tap-blocking shade); ZaContextMenu ignores input while the update pop-up is up unless it belongs to it.
  Loading / download lines (sv_field start, room loads, sv_intro's model downloads) = `ZaLoading` (scripts/za_loading.gd:
  transition/loading_timer_00, title + text in its tips band, the spinning timer). The evolution caption (RtBattle.evolve_now)
  = ZaMsgBox. rt_battle's unused choice sheet and button styling removed. Kept as Godot drawing, on purpose: the touch stick
  (Z-A has no on-screen stick), the transparent hit buttons over Z-A prompts, the Mystery Dungeon portrait frame in the intro
  (Z-A has no portraits), SvMenu (unreachable now: every main-menu button opens a Z-A page), and the Platinum-era DS scenes.
  (3) Key repeat = Z-A's own: the pad device's repeater (constructor 0x12d6fc4: delay 0.3333 s, interval 0.1 s, real seconds;
  notes in the private repo ui_uikit.md "Key repeat"): ZaMenu.REPEAT_DELAY 0.3333, REPEAT_EVERY 0.1. (4) Species Scarlet lacks:
  `python3 tools/za_dex_fill.py <shield zukan_comment_A.json> <Pokemon-Game data/pokemon/pokedex.json>` fills species.json's
  height (cm) / weight (100 g) from Z-A's zkn_height / zkn_weight (every species) and the entry from Z-A's zukan_comment_A,
  then Shield's, then Platinum's (1..493). Still without an entry (no game on hand has it): 494, 641, 642, 645, 785-788,
  793-799, 803-806, 1022-1025.

## 🏡 Town dressing, Pallet Town first (v0.4.118, 10 Dec 2026; WORLD_DRESSING_PLAN.md steps 0-7 + section 9 for Pallet).
## BUILT, NOT RELEASED: the owner reviews the "after" sheet first (tools/town_recipes/STATUS.md has the release order).
- **Prop library** `tools/sv_village_props.py <Scarlet romfs>` -> `build/sv/<name>.glb` + `game/data/village_props.json`
  (118 pieces: size, footprint, category, blocks). Every name is a real model under field_graphic/terrain_model/. Scarlet
  instances 181 models across its ten towns (`--list` scans unity_output/town_tNN_field_streaming_s_; Cabo Poco 50 models,
  422 instances), but many of its fences / walls / flower beds / boardwalks are ONE mesh per town (60-200 m): unusable as
  pieces. Used: picket fence objects_un_t01fence02 (2.4 m, brown), lamp post t01lamp01, mailbox01, bench01, tableset,
  raised bed t01house01_farm02 + carrot01 / cabbage01 / cherrytomatoes01, barrel, crates, sacks, wheelbarrow (t03farmtools03),
  laundry01, scenicboard01, stone fountain pobjdrinkingfountain01, steppingstone01, bollard. Legends Arceus fills gaps
  (already in R2 sv/v4 as la_*): hand cart objects_area00_obj19, firewood rack obj21, hay obj15, rowing boat
  objects_area03_ship01, pier objects_area00_seaside01, a white birch RAIL fence obj11. Legends Z-A has nothing for a
  village. No game has a white PICKET fence or a well (fountain stands in). LA props: `tools/la_terrain.Models` +
  sv_model.convert; its catalogue (resident_release member 81) names them.
- **Let's Go's fence lines** `tools/lge_kanto_lines.py <Let's Go romfs> [piece]` -> build/world/kanto_lines.json: a town's
  fences are their own material in its map model (fence01_01_area02 in Pallet), read back as straight runs on a 0.5 m
  grid (23 runs, 216 m in Pallet). A recipe keeps a copy (`lines`) so the dresser runs without Let's Go's files.
- **The dresser** `tools/town_dress.py <town>` + `tools/town_recipes/<name>.json` (townNNN.json links to it) +
  `tools/world_land.py` (Land: the ground as arrays, from kanto.npz or from cut tiles). Default = PATCH mode: it edits the
  town's entries in world_layout.json and re-cuts only the world tiles the town touches (new hash in world.json), so no
  other town changes; `--npz` is the full-rebuild mode (lge_kanto -> world_tiles -> lge_kanto_towns -> town_dress --npz ->
  world_tiles -> kanto_surf ...). It replaces kanto_yards.py for that town. Checked: a fresh lge_kanto.py run gives the
  live tile's heights and splat again (only lge_kanto_towns' door paint differs), so the pipeline is repeatable.
  Order inside: streets from the recipe (paved middle layer 52, worn shoulders 21, lawn 11 elsewhere) -> Let's Go fence
  runs -> a lot per house (front yard to the street, fence with a 2.1 m gate gap, stepping-stone path, mailbox + lamp at
  the gate, pots, bench or table, raised beds with crops, back yard: laundry or woodpile, barrel, crates, a tree) ->
  commons (recipe: fountain, benches, board, cart, carrot patch, jetty + boat) + lamps every 14 m -> tree line on the
  recipe's sides (written into the TILE's own trees; remembered in layout `dress_trees` so a re-run removes them) ->
  shore sand / reeds -> scatter -> validation (0.5 m flood fill reaches every door, sign, anchor, exit; budget).
  Layout additions: decor entries `dress` + `cat` + `sx` (a fence piece stretched along its length), `walls`
  [x1, z1, x2, z2, half thickness, town] (sv_world `_wblock` / `_in_wall`, in blocked_at), `anchors` {town: {name: [x, y,
  z, heading]}}, and game/data/kanto/walk/<town>.json (the walk grid people path-find on).
  Pallet: 254 props in 35 models (budget 450 / 35), 3.1 MB of new models, 47 edge trees, 6 lamps. The garden south of the
  1.5 m bank isn't dressed (not part of the walk grid).
- **Runtime**: sv_world `_decor` draw distances by kind (scatter / crops 40 m, props 70, fences / lamps 90, trees /
  jetty 160). `scripts/day_clock.gd` (DayClock: hour(), bucket(), lamps_on() from 18:00, home_time() from 20:00, look();
  `force_hour` for tests). sv_world `_daylight()`: outdoor light by the clock for ALL of Kanto (day 7-17 = the old look;
  dusk, night, dawn change sun, ambient, sky colours, fog; sv_sky `cloud_light`). SvAssets.night_glow: surfaces whose
  part name (last word of the material name) has glass / lamp / interior, plus GLOW_FULL exact names (the t02 houses'
  panes are "..._02"), get warm emission (`emission`, `emission_alpha` in the standard shader).
- **People** `scripts/town_life.gd` (TownLife, made by sv_world after the build) + `tools/kanto_routines.py` ->
  data/kanto/routines.json (from the recipe's `routines` + `life`; checks anchors, 24 h cover, two people on one fixed
  spot) and data/people_motions.json. Each of Pallet's 11 people has a day plan of blocks {from, to, do, at}: do = stand /
  stroll / walk (to and fro) / sit / tend / fish / watch / home (walk to `home` = a door or the north exit, then off the
  street). Matched to the field's people by `who` + zone. Walking = AStarGrid2D on the walk grid; they wait, then path
  round you; stop while talked to; heads turn to you within 4 m (head bone, at most 60 degrees, set after the
  AnimationPlayers: process_priority 1000). Two ambient walkers (looks nobody in town wears; greeting only) come and go
  between doors / the north exit / the jetty. Yard Pokémon (2 Rattata, 1 Pidgey: tame, look at you), 3 Pidgey that fly
  off within 6 m and come back, chimney smoke, up to 4 lamp lights near you after 18:00. Animation budget: 14 nearest
  within 40 m every frame, to 80 m at 5 Hz, beyond frozen (all outdoor people). ⚠️ The converted people only have idle /
  walk / run (children: idle / run), so sit / tend / fish are played standing at the right place.
  ⚠️ Baseline finding: five of Pallet's people stood in a ring on the west hill (Let's Go event spots); routines put them
  in town.
- **Checks**: tools/town_recipes/pallet_tour.gd = 8 fixed cameras (its own Camera3D: the field's camera code overrides
  transforms set from outside; count rendered frames in `_process`, not physics ticks) -> sheets in the private bucket
  `wayfarer/dressing/pallet/` (00_before, 01_props_*, 02_after). pallet_walkbot.gd = flood fill with the player's own
  collision + 2 minutes of random runs: 29 of 29 stops reachable, 0 stuck. Software renderer (not the phone): draw calls
  171-414 -> 295-620 a camera, triangles 0.5-1.2 M -> 1.0-1.9 M, 2-4 fps -> 1-3 fps.
- Environment for this work: Godot can't download through the session proxy, so models / tiles are fetched with curl into
  `~/.local/share/godot/app_userdata/The Wayfarer's Road/{sv/v4, world/v1 (+ .v hash stamps), models/v3}`. libooz.so:
  powzix/ooz with a small Linux stdafx.h shim, kraken.cpp cut before the DLL test harness, `extern "C" ooz_decompress`.

## ⛰️ Relief, Pallet's second pass and the first wild zone, Pallet Coast (10 Dec 2026, still v0.4.118, BUILT, NOT RELEASED)
- Owner (10 Dec 2026): terrain is in scope ("not just flat stuff"), towns open into wild areas (WORLD_DRESSING_PLAN.md
  section 10), Pallet's picket is Scarlet's painted white, the day / night light for all of Kanto stays.
- **Who owns the land**: `tools/lge_kanto.py` now saves `own` in the npz (1 = Let's Go's own ground, 0 = made up). Round
  Pallet, Let's Go's piece is x -545..-305, z 160..400: the stepped hills W / E / N of town are ITS terraces, not filler;
  south is its Route 21 sea. Filler is only west of x -546 (it was a made-up sea) and a made-up hill to the north-west.
- **`tools/land_relief.py`** (ops on a world_land.Land, from a recipe's `relief`): tilt (a town sloping to its shore),
  soften (terraces -> rounded slopes; land-only blur), bump, cut, level, shore (a straight-edged inlet gets a ragged
  shoreline + beach + sand), rock (steep ground painted rock layers 42 / 43). town_dress `relief()` runs them, gives every
  building a level pad at its own height (house `pos` y follows), re-snaps signs / the town's decor / the tiles' trees.
  Pallet: +2.6 m from the shore up to the north end, banks softened (sigma 3 near town, 9 further out), a rise behind
  the lab, the inlet's west shore natural, a notch through the south bank into the garden (now dressed).
- ⚠️ **Heights change, so recipes can't be re-run on dressed tiles, and towns share tiles** (Pallet and Viridian are both
  in 124_0). `tools/dress_all.py` = copy the undressed BASE tiles (private bucket `wayfarer/world_base/v1`, 16 tiles ->
  build/world/v1_base), then run `tools/town_recipes/ORDER.json` ([["town_dress", "town001"], ["wild_zone",
  "pallet_coast"]]) once each. Tiles carry `dress: [names]` in their header; a tool refuses tiles it already dressed.
  A town's land window covers everything its relief reaches (Pallet also re-writes 123_0). Decor a run removes is kept
  in layout `decor_off` and restored at the next run. `tools/land_preview.py <x0 z0 x1 z1> out.png [--plain]` = a quick
  top-down picture (ground layers, height shading, props, walls, anchors) for tuning recipes without the game.
- **More in town_dress**: `fence_wash` [r, g, b, cover] -> decor `wash` (SvAssets.meshes_washed: the standard shader's
  `wash` uniform paints over the texture, keeping its shading; sv_world groups washed pieces as "<model>|r,g,b,a");
  `fence_runs` (extra runs, e.g. Legends Arceus' birch rail round a plot); `flower_beds` (the town's own flower models
  on soil); street `edge` (kerb pieces along both sides: ground paint is 1 m a texel, so paint alone can't be crisp);
  `signs` (put a sign's text right by nearest spot) and `new_signs`; commons `deck` [x0, z0, x1, z1, y] -> layout
  `decks` (sv_world `_deck_at`: height_at / blocked_at treat it as ground, so you walk the jetty). The model budget
  doesn't count the town's own flowers or the eight standard trees every phone loads at the start.
  Pallet's signs: lge_kanto_towns pairs sign texts with spots by order, and Let's Go's second mailbox text (the
  rival's) had its name token decoded as {PLAYER}; the recipe sets "{RIVAL}'s House" by the rival's door and the lab's
  name on the sign south of the lab.
- **Wild zones** `tools/wild_zone.py <zone>` + `tools/wild_recipes/<zone>.json` -> layout `wild_zones` {zone: {name,
  bounds, polygon, entrance, spawners, swimmers, strong, berries, camp, landmarks}}, decor (`zone`), items
  (data/kanto/items.json ids zone_<zone>_N). Land only where the recipe's `filler` boxes say so: a coast polygon made
  ragged by noise, a beach profile rising inland and pulled up toward the real land it joins, `hills`, per-biome relief
  (dunes = ridged noise, flats = a level shelf with tide pools), the old made-up hill kept where higher (cliffs to glide
  from), splat by biome and slope, faint trails. Biomes = nearest centre / radius with noise. Spawners: per biome, at
  most one per 22 m cell (the game's spawner cell), each with its biome's table + levels by distance from the entrance.
  **Pallet Coast**: x -775..-506, z 330..612 (5.9 ha) west / south-west of Pallet, sea kept west of it; sea meadow,
  dunes, shore, tide pools, a copse with a camp; landmarks: the lighthouse rock (Scarlet's lighthouse on a 9 m rock),
  the great tree, the wreck (Legends Arceus), the tide stack; 34 spawners, levels 2-4 at the entrance to about 9 on
  the far side, a Lv. 28 Kingler patrolling the beach, 6 items, 3 berry trees. Reached by a trail from Pallet's
  south-west corner over the west ridge (gap in the fence, signpost): the ridge top is the overlook.
- **Zones in the game** (sv_world): `_spawner_at` gives a zone cell its own spawner (and none of the default ones
  inside a zone's polygon); sv_paldea `_pick_for(spawner)` hook, sv_world picks from the spawner's table by time of
  day; `_wild_step` behaviours: skittish (bolts within 7 m), aggressive (comes for you within 11 m), sleep (doesn't
  stir beyond 2.5 m), graze / flock (the usual wander); `_strong_keep` / `_strong_walk` (the patrol; a table entry with
  behave "strong"); `_show_banner` (zone name on the way in); `_finds` (berry trees once a day, camp "Rest" = party
  healed) through sv_field's action_help prompt; swimmers = the zone's table while you surf there (`_surf_table`).
  Not done: weather, a glide test per ledge, the zone on the map screen, "rest until morning / night" (the clock is the
  phone's), sleeping / grazing motions (models have none).
- ⚠️ Check every new script with autoloads loaded (scratch chk2.gd: load the scripts on the second physics frame): a
  type-inference parse error in sv_world.gd went out in one push before the scene was run.

## 🔧 0.4.119: Pallet + Pallet Coast fix pass (10 Dec 2026, owner: "Fix what needs to be fixed"; STAGED, the parent publishes)
- ⚠️ **This lane session can't upload to the public bucket** (the permission check refuses it). Releases are handed over
  by staging in the private bucket: `wayfarer/release/<version>/{props,tiles,manifest.json,NOTES.md}`
  (`python3 tools/r2_private.py up <dir> wayfarer/release/<version>`); the parent session publishes. STATUS.md has the list.
- land_relief: `shore` takes `wave` / `wave_size` (a slow wander of the waterline, metres: bays and points; the rect must
  cover the LAND to be eaten, not only the water); `rock` takes `grassy` rects + `grassy_slope` (banks that stay grass
  unless steeper than that), `regrass` now also clears rock in the second layer, `regrass_to` [a, b, wa, wb] +
  `regrass_to_rect` = the lawn mix to repaint with inside the town (Let's Go's town lawn is 11 / 52 at 222: the old
  11 / 5 regrass drew grey-green rectangles along softened terrace edges).
- town_dress: `yard_tree_scale` (Pallet 0.6-0.72: yard oaks at 1.0 walled off the north approach).
- wild_zone: `lights` [{kind fire | beacon, at, up, range, energy, color}] -> layout wild_zones[zone].lights; sv_world
  `_zone_lights_make` / `_zone_lights_step`: after 18:00, a flickering OmniLight at the camp within 90 m, the lighthouse
  lamp + a SpotLight turning once every ~14 s within 400 m. `seam_band`, the shallow shelf, the mixed biome band and
  the half-buried wreck (`sink` on a `level` disc) are recipe keys; shells = Legends Arceus la_ground_area03_shells01/02.
- Checks before any push of script changes: `bash tools/check_scenes.sh` (loads every scene in game/scenes with the
  autoloads, as tools/build_android.sh does). `tools/wild_recipes/pallet_playtest.gd` = the scripted play test
  (`godot --path game -s ../tools/wild_recipes/pallet_playtest.gd -- <report file>` under xvfb; it clears the zone's
  save flags first; in a SceneTree script reach autoloads as root.get_node("Save"); a battle's foe level is
  `battle.foe.mon.level`). Tours that need lights / spawners near the camera must move `w.pos` there (the zone tour does).
- `again` / `night` lines (LINES_BRIEF.md, approved): the game side is in. tools/kanto_story.py carries a person's optional
  `again` / `night` ({state: pages}) into people.json; sv_field `_talk`: a second talk in a row to the same person
  (`_last_talk`, reset by a sign or anyone else) says `again`, a first talk in the night bucket says `night`, else their
  lines; trainers keep their own before / after lines. No text exists yet (private Books repo, not reachable from the lane).

## 🌳 Viridian City + Viridian Lowlands (10 Dec 2026; recipes committed, NOT yet in the dressing order — see STATUS.md)
- `tools/lge_kanto_lines.py` also reads fences named roadfence* and WHERE Let's Go stands lamps, benches, flower
  patches, planters, street trees, boards and ponds (`spots()`: one [x, z, w, d] per connected patch) -> kanto_lines.json;
  a recipe keeps them in `lge` and its commons / flower beds are written from them.
- land_relief `pond` {at, rx, rz, surface, depth, ragged, beach, clear, ground}: a bowl in place of a square pit; the
  tile's water cells take the surface and the pond is listed in layout `ponds` [x, z, r, y, town]. ⚠️ The game only
  drew the sea plane (y 0): inland water above sea level was invisible everywhere. sv_world `_ponds_make()` now draws a
  water disc per layout pond. Rivers cut down to sea level (the Lowlands') need nothing: the sea plane is their water.
- town_dress: `lamp` (street-light model), street `lamps: false`, tile trees within a street's width + 1.8 m are removed
  (a trail through a grove), `yard_tree_scale`. A recipe's relief rects pull the land window 16 m past them: keep them
  off z < 16 or the window re-writes the _-1 tiles for nothing (a re-written tile gets a new hash from its header).
- wild_zone `"land": "valley"` (inland): `floor`, `shelves` [{rect, y, fade, warp}], `river` {pts (rounded by Chaikin),
  width, bank, pools [[x, z, r]], fords [[x, z, r]]}, `edge` (metres over which the zone eases into the made-up land
  outside its polygon); the old trees inside the zone are removed; "shore" = within beach x 0.7 of the river.
- The made-up / own mask: `python3 tools/lge_kanto.py <Let's Go romfs> <scratch.npz>` (2.5 min) saves `own`; the
  committed pipeline's kanto.npz may predate it. Filler west of Viridian: x -608..-520, z -335..20.
- `tools/wild_recipes/zone_playtest.gd -- <report> <zone>` = the zone part of the Pallet play test for any zone.
- ⚠️ Don't `git stash` while a Godot render is starting: the game reads world.json / the layout at start.

## 🟡 The "Pokémon" app (11 Dec 2026, a second app in the same Godot project; step 1 = Pallet Town + Route 1)
- Owner: a separate Android app "Pokémon" (package com.pokemon.world) installed beside The Wayfarer's Road. Kanto in Let's Go
  Eevee's OWN look (its maps, buildings, colours), ONE open world (no screens between towns / routes; buildings are rooms through
  doors), reusing Wayfarer's systems later (Z-A menus, real-time battles, Pokémon models, intro). Johto etc. later from their own
  games' layouts in Let's Go's kit. Pieces Let's Go lacks may come from other Switch games: list them in tools/pokemon/borrowed.md.
  Field abilities (Secret Techniques, surf, ride, fly) = Let's Go's own HOW + animations, our WHEN (any Pokémon able to do it):
  design note tools/pokemon/field_abilities.md BEFORE building them (not written yet).
- App shell: export preset "Android Pokemon" (custom feature `pokemon`); project.godot `.pokemon` overrides (main scene
  scenes/pk_title.tscn, name, own desktop user dir); game/pokemon_version.cfg; scripts/version.gd has CODE_WR / CODE_PK and picks by
  OS.has_feature("pokemon"); updater.gd's channel = public bucket pokemon/ (pokemon/version.json, pokemon/pokemon.apk).
  `tools/build_android.sh --app pokemon [--bump]` builds it with the same signing key. Wayfarer's build is unchanged (default).
- Assets (NEVER in this repo): `python3 tools/lge_field.py <Let's Go romfs> <out> area02` + `python3 tools/lge_chara.py <romfs> <out>`
  -> <out>/{tex/*.png, world/<chunk>/{ground.glb, door_N.glb, decor_N.glb, enc_grass0N.glb, chunk.json}, world/index.json,
  t001r0N/ (rooms), chara/lge_hero|lge_heroine.glb, manifest.json}. Published under the public bucket's pokemon/assets/v1/ (a lane
  session can't upload there: stage in the private bucket pokemon/release/<version>/ and the parent publishes). The app downloads
  them into user://pk/v1 (scripts/pk_assets.gd, by manifest size). Let's Go files needed (private bucket lets_go_eevee/romfs/):
  bin/archive/field/{area02.gfpak, area02/*, placement.gfpak, buildmodel.gfpak, t001r0N.gfpak}, bin/field/model/{area02,t001r0N},
  bin/field/draw_env, bin/archive/chara/data/tr/tr000{1,2}_*.gfpak (`r2_private.py down` for folders, `get` for single files).
  Oodle: ~/tools/ooz/libooz.so (built from powzix/ooz with a stdafx.h shim, kraken.cpp cut before `#define SAFE_SPACE`).
- Formats found: a field piece pack = 0 GFBMDL, 1 material colour anim, 2 anim cfg, 3 floor .gfbcol (col_ground / grass / sea /
  sand / tile), 4 wall .gfbcol (col_wall, col_sky = invisible walls round houses / edges, col_water, col_jump = ledges, col_safety).
  GFBCOL = FlatBuffer {0 attribute names, 2 meshes {0 parts {0 attribute, 1 u16 indices}, 2 BYTE vector of floats (xyz, or xyzw in
  encounter areas)}, 3 bbox}. Tall grass: placement zone section 5 entries carrying an `_encNN.gfbcol` + enc_grassNN.gfbmdl = one
  clump per 1 m square of that area (the converter writes chunk "grass" cell lists; MultiMesh at run time). Lights:
  bin/field/draw_env/<kind>/EnvDirLight1.gfblt (sun direction 0.537 -0.769 -0.348). Let's Go has no exefs in the private backup, so
  its camera is FITTED to a real screenshot (pk_field.gd CAM_*), not read.
- Look: shaders/lge_field.gdshader + scripts/pk_material.gd per Let's Go shader family (FieldGround/Cliff/Rock/Default/Object/Tree/
  Grass/EncGrass/Window/Water): ShadowToonTable ramp over N.L lerps Shadow_Color (teal) -> lit, lightToonTable highlight, rim,
  cloud shadows (LightProjMap). Ground: GrassBlendTex on UV set 2, BlendTex alpha (edge-strip atlas) on UV set 3 (uv set 3 reaches
  Godot as CUSTOM0, read in vertex()). The BNSH shader code isn't decoded: the combine is read from the data and fitted by eye.
  Characters: Let's Go's L0ColTex (+ eye iris L1ColTex over it, AmbientTex G channel softened as AO), converted through
  tools/swsh_models.convert (Sword/Shield's format).
- Runtime: scenes/pk_title.tscn (Wayfarer's Z-A title, "POKéMON"), scenes/pk_field.tscn (scripts/pk_field.gd: chunks streamed
  within LOAD_R of the player, walk grids from Let's Go's collision, doors north into rooms / south out, stairs). Save
  user://pk_save.json. Pictures: `xvfb-run -a -s "-screen 0 1280x720x24" ~/tools/godot --rendering-driver vulkan --rendering-method
  mobile --path game -s ../tools/pk_tour.gd -- <out> 1280 720 [room]` (needs the assets copied into user://pk/v1 first).

- Pallet + Route 1 life (0.1.0 re-stage, 12 Dec 2026): `python3 tools/lge_people.py <romfs> <out>` = people / trainers at Let's Go's
  spots (placement sections 1 / 15) with their zone's own text (msg_<zone>_<role>_NN labels; which spot gets which role is OUR
  order, the person scripts aren't decoded), Mom / the rival's sister / Oak + aides in the rooms, Route 1's Youngster (trainer
  table team, sight from the placement), chunk "wild" tables from encount_data_e.bin (levels: OUR reading of its fields), NPC
  models chara/npc_<pack>.glb (idle / walk / speak). pk_field.gd: Z-A talk prompt + ZaMsgBox, trainers see you (sight + facing),
  walk up, talk, Wayfarer's RtBattle.begin_trainer; wild Pokémon in the tall grass cells (RtBattle.begin on touch); Z-A menus
  (ZaMenu) + Save.data.location {scene "pk_field", inside, pos} = the title's Continue. Bare spots without a model are skipped.
- Pokémon models: Let's Go's own (bin/archive/pokemon/pmNNNN_00.gfpak through `tools/swsh_models.py <romfs> <out>/models`: same
  format as Shield) -> pokemon/assets/v1/models/<dex>_0[s].glb, list game/data/lge_models.json. `ModelCache.prefer = "lge"`
  (set by pk_field) makes key_for return "lge/<dex>_0" fetched from that base; Wayfarer never sets it.
- Partner (`tools/lge_chara.py` also writes chara/lge_partner_133 / _025 from bin/archive/chara/data/bd/bd0002_00_eievui /
  bd0001_00_pikachu, idle = gg0050_shoulderwait01_loop): rides the hero's loc_bd_02 (head, Eevee) / loc_bd_01 (left shoulder,
  Pikachu) via BoneAttachment3D when it's the lead with HP. Let's Go's attachment code isn't decoded: its motion leaves Eevee
  11 cm aside / 5 cm behind the point, so PARTNER_NUDGE (OURS, from renders) puts it on the cap.
- Character colours fixed: CharaEyeShader's L1ColTex (irises on white) MULTIPLIES L0 at UV x (L1ScaleU, L1ScaleV) (2 x 4);
  AmbientTex G is a nose / ear / hand mask, not occlusion (as occlusion it greyed all skin). swsh_models.lge_chara_albedo.
- Music `tools/lge_music.py` (BGM_Common.bnk field / battle switch states -> music/lge_*.ogg, Music autoload fetches lge_* from
  pokemon/assets/v1/music/), zones: Pallet + its houses masara, Route 1 road1, lab labo; battles vs_wild / vs_trainer /
  eye_shisen01 / win_*; segment order and loop split are OUR reading, not checked by ear.
- Sounds `tools/lge_sounds.py <dir with System_Common.bnk> <out>`: event names are strings in exefs main (Play_SE_System_Message,
  Play_SE_field_door_001_open_wood, Play_SE_boy_walk_007_grass ...; FNV-1 32) -> sound/lge_*.ogg (embedded media). Used: talk
  page, menu open, doors, stairs, the grass rustle loop while walking / running in tall grass. Battle sounds stay Platinum's.
- Camera: Let's Go's romfs has no field camera file (only battle / move cameras) and the program only names the classes
  (pikachuFieldCamera / eeveeFieldCamera), so pk_field's CAM_* stay fitted to a screenshot.
- 0.1.0 PUBLISHED by the parent 11 Dec 2026 10:02 PM Central (APK from 5ad778f; the talk camera + tree see-through of
  b7edde4 wait for 0.1.1). Publishing a staged release: `bash tools/r2_upload.sh -r <stage>/assets pokemon/assets/v1` (-r =
  recursive, manifest.json last; without -r only top-level files go, as before).
- Field abilities (tools/pokemon/field_abilities.md; owner 12 Dec 2026: right type + size, no move, no story gates; non-partner
  Pokémon use their own attack motion). `scripts/pk_abilities.gd` (PkAbilities.qualifies / who; partner Pikachu / Eevee do
  every technique but Surf / Fly). Ledges: lge_field.walk_grid marks col_jump walls 2; pk_field `_try_hop` hops down to the
  first walkable cell beyond (never up), hero hop_start / hop_end = Let's Go's fi0051 / fi0052 stepjump. Chop Down: placement
  decor iaigiri_tree01 / 02 block 0.75 m until cut (`_trees`), the "Chop Down" prompt, `_technique_actor` (partner hops off
  with hop_off = fi0250_bdoff01, plays cut = fi0135_tailswing01, hops back; others: PokemonModel attack_00). Let's Go's
  boulders (kairiki_rock) are only in caves. Technique sounds (lge_sounds.py): hiden_001 kairiki_move, 002 kairiki_fall,
  004 kairiki_push, 005 / 009 sky, 006 wave, 007 flash, 008 cut_in, 010 sky_jump (cracked by hashing; 003 unnamed).
- Trees between the camera and the player dither out (lge_field.gdshader see_*, radius 1.3 m, OURS); talking frames the pair
  side by side (`_talk_camera`, OURS). Tests set `PkAssets.offline = true` (Godot here CAN reach the public bucket, and the
  published files would replace fresh local conversions).
- Download screen (0.1.1, owner's ask): main scene for the pokemon feature = scenes/pk_download.tscn (scripts/pk_download.gd):
  total size + free space, "Wi-Fi only" (user://pk_download.cfg), Pause / Continue, 4 files at a time, each checked against
  its sha1 (all files re-hashed once per new manifest, then a .verified stamp), resume = files already there are kept; later
  starts fetch only changed files, else go straight to the title. Screen kept on while downloading. NOT done: background
  download + progress notification (needs an Android service plugin; no Android SDK here). Files live in PkAssets.dir():
  Android = getObbDir() + pk/v1/ (Android/obb/com.pokemon.world/), else getExternalFilesDir, else user://pk/v1/ (via
  AndroidRuntime + JavaClassWrapper; old user://pk/v1 moved over on first start); ModelCache's "lge/" models and Music's
  lge_* songs come from there too. Not run on a phone yet. Tests: PkAssets.use_dir(<folder>) to download elsewhere.
- Owner's screenshot fixes (0.1.1): CharaEyeShader L1 layer weighted by its alpha (townsfolk use the blank chara_d_alpha:
  black faces before); characters use Let's Go's own per-material ShadowColor / RimColor (glTF extras "lge", half strength)
  and a wider lit band (OURS); bm_signboard03 boards flip V; lawn / strip overlays (modes 4, 6) blend by their mask
  (PkMaterial.soft); `<area>_reduction` decor (a neighbour's distant stand-in) is dropped; the strip mask reads UV set 2
  flipped.
- Mt. Moon / Cerulean (0.1.3): door targets are Let's Go's own (placement door entry table(0) fields 2-4 cm in the
  destination's space, field 9 = destination; lge_caves.door_target) -> every door's `to`; pk_field `_door_to` adds the
  area's kanto_layout offset for outdoor targets. Caves = rooms whose floors are piece packs (bin/archive/field/<cave>/
  <cave>NN_00.gfpak: 0 model, then floor / wall collision); all floors share one space (map.json `cave`, `floors` with
  bounds + each floor's wild table from encount_data_e.bin zone <cave>NN); ladders (dest == the cave) go to their `to`.
  Cave wild Pokémon spawn on the walkable floor you're on. Song names: Mt. Moon = Wwise state "otukimi", Cerulean "hanada"
  (also known: kuchiba, shion, tamamushi, cycling, naminori, ajito); streamed wems fetched from the private bucket
  lets_go_eevee/romfs/bin/sound/NX64/wwise/bank/<id>.wem. Staging = only files whose sha1 differs from the published
  pokemon/assets/v1/manifest.json, + the new manifest.
- Player camera (owner's ask, 0.1.3): Let's Go's view stays the default; pk_field static cam_yaw / cam_tilt / cam_zoom
  (survive door reloads): drag the right half (TouchControls.stick_left_only) or a second finger to turn / tilt, pinch to
  zoom, double tap resets; pad right stick turns / tilts, R3 resets. Limits OURS (outdoors tilt 15-70 deg, zoom 0.5-1.6;
  rooms tilt +-15, zoom 0.65-1.1, yaw +-34 deg). The stick follows the camera. Pull-in (`_cam_room`): the line from the
  player is shortened where it would pass under the ground or lower than 2.6 m over a blocked walk-grid cell (no physics
  bodies in this scene). The battle's `_cam_touch` (int) is a separate stub RtBattle reads.
- 0.1.4-0.1.8 (12 Dec 2026): all of Kanto's land, rooms and caves are converted (484 doors, every one leads somewhere: the
  play test's door check). Walk grid values: 1 ground, 2 ledge, 3 water, 4 shore (Sea Skim crosses 3 / 4; PkAbilities "surf").
  Caves that need light: pk_field DARK_ROOMS (Rock Tunnel) + Light Up. Rooms can lead to rooms (Underground Path tunnels;
  lge_field ROOM_FLOORS / ROOM_SRC / ROOM_DEST give the Route 7-8 tunnel its own room "com_chika2").
  Character fixes: Let's Go's skin atlas is mirror-wrapped in U, baked double-width, so its UVs must be halved for EVERY
  material (swsh_models `wraps` reads L0ColTex); CharaEyeShader = the iris sheet (L1, x L1Scale, mirrored) UNDER the eye
  texture's holes, not multiplied. Decoration cards (FieldGrassShader01/02 with green_hikari grassdecoration* and a grass
  colour map) cut out by the atlas alpha on UV set 1; the forest's floor01_forest surfaces stay solid. Battles use
  Wayfarer's RtBattle through field hooks (piloting, cam_point, yaw <-> cam_yaw, roll_motion, face_foe_always). Dodge =
  Legends Z-A's p0_00_00190_rolling01_000 (za_romfs_get.py) retargeted onto the hero by lge_ride.retarget_to_lge.
  Staging: restore re-encoded music / sound from the public bucket before diffing (vorbis output isn't byte-stable).
- Mounts (0.1.10): Let's Go's 17 mount pairs line up EXACTLY at the models' own size with both origins together (rendered:
  Charizard, Lapras, Tauros): the mount plays its pmNNNN_00_ri<dex>_wait01_loop / walk01_loop (swsh_models main adds them as
  ride_00 / ride_02), the hero its tr0001_00_ri<dex>_* (lge_chara RIDES -> ride_<dex> / ridew_<dex>, + float = fi0160). Arcanine
  (59) has no ri motions in its pack. pk_field `_mount(mon, kind)` is shared by Sea Skim, riding ("Ride" / "Get off" guide
  outdoors, PkAbilities "ride" = 1.2 m+, not pure Water) and Sky Dash ("Sky Dash" guide when a flyer qualifies and another
  visited town exists: Save.data.pk_visited, list on ZaMenu.open_list, rise 30 m, white fade, stream the target, come down by
  the town's Pokémon Center / your house; `fly_to(town)`). Other Pokémon: real size, nearest Let's Go pose (water 131, air 6,
  land 128) lifted by their top minus RIDE_HIP / RIDE_SEAT (OURS). Hero glb grew 3.2 -> 7.6 MB.
- Story (0.1.11): `python3 tools/lge_story.py <romfs> <out>` -> story.json (+ leader / villain models). From Let's Go: teams
  (trainer tables: TRID_GYM0N_01, BIGFOUR0N_01, P/ERIVAL_NN (PRIVAL = the rival who took Eevee, faced when your partner is
  Pikachu), WROCKETM/K (Jessie / James), ROCKETLEADER (Archer), ROCKETBOSS (Giovanni)), lines (main_event_8000-8200 Gyms /
  League, 0184-0950 Rocket scenes, 1300 / 1500 / 1510; labels picked by hand per scene), leader spots (each Gym / League
  floor's first section-1 spot; Giovanni 1 m nearer the door). Story scenes' spots are OURS (the floor's walkable cell
  farthest from its doors). Battle themes: Wwise states vs_gymleader / vs_champ (cracked); trainer.music picks the
  kind. Locks: Viridian Gym 7 Badges (ours), the League 8, each Elite Four room's far door until beaten. pk_field
  `_add_story_people` (needs / leaves / if_partner), `_door_locked`, `_story_win` (Save.data.badges names), Hall of
  Fame -> home. Not yet: outdoor rival scenes (Route 22 / 24, S.S. Anne), Blue, Lorelei's Celadon scene, rematch teams.
- GO Park (0.1.12): Fuchsia's GO Park building door leads to its lobby s001r01 (Let's Go's own door); Let's Go moves you
  from the reception into the park (gogo_park) and the play area (gogo_play) by script, so lge_field `EXTRA_DOORS` adds
  OUR doors (lobby north wall (0, -15.3) -> park, (8, -15.3) -> play area; gates back at (33, 63.1) / (30, 48.2), clear of
  the blocked middle of the park's south edge and inside the play area's fence) and `EXTRA_WILD` an OUR table of Kanto
  favourites (Lv. 20-30 / 15-25), spawned like a cave floor. Music: Wwise state go_park. Placement section 5 flowers
  of the two parks aren't drawn (rooms don't read decor). lge_people now skips NPC models already converted (REBUILD=1).
- New game (0.1.13): title New Game -> scenes/pk_intro.tscn (scripts/pk_intro.gd): Let's Go's opening word for word
  (common/opening_demo: Oak's welcome, look, name, rival's name, "Let's go!"; strinput prompts; story.json "intro"),
  Oak's Let's Go model on a bright stage (ours), Z-A talk window + ZaContextMenu, names on Z-A's settings card typed with
  the phone keyboard (empty = Let's Go's defaults Chase / Elaine / Trace), a partner pick Pikachu / Eevee (ours: Let's Go
  is one game per partner). Then you wake in your room (t001r01 upstairs (64, 4.5)) and the rival's main_event_0010
  lines play (pk_field start "say"). pk_field `gendered()` picks Let's Go's paired words (boygirl, hiser, manlady,
  fellowlady, pallady, boyschildren). Test: `tools/pk_intro_test.gd -- <report> [<shots>]` (6 checks).
- Rival + Blue (0.1.14): lge_story RIVAL_SCENES (battles P/ERIVAL_01 Oak's lab, 02 Route 22 by the League gate, 03 Pewter's
  forest side, 04 S.S. Anne corridor, 06 Silph lobby, 09 post-game outside your house), RIVAL_TALKS (talk-only, `once`:
  0300 Bill's house, 0355 the Underground Path, 1110 Cinnabar, 1200 the Viridian Gym door; `badges` gate), BLUE_SCENES
  (GREEN_01 Silph lobby test battle; GREEN_02 = Blue takes the Viridian Gym after Giovanni, who leaves: talks until you're
  Champion (`battle_if`), then `ready` lines + battle). Spots OURS (`near()` = closest walkable cell with room round it);
  story.json "world" {chunk: people} for outdoor scenes. The S.S. Anne: t006r0302..26 converted (lge_field EXTRA_ROOMS; its
  own doors, people and trainers), boarded by OUR gangway door on Vermilion's dock (`EXTRA_WORLD_DOORS`, `side` = entered
  walking sideways, pk_field door check). Its Let's Go music state isn't named yet (Vermilion's plays).
- Play test: `xvfb-run -a ~/tools/godot --rendering-driver opengl3 --path game -s ../tools/pk_playtest.gd -- <report>` (talk, the
  Route 1 trainer battle, a wild battle, music town -> route -> lab, ledges, Chop Down, menu save, title Continue; 26 checks). Needs the assets in
  user://pk/v1 and the models in user://models/v3/lge (Godot can't download through this environment's proxy).

- Owner's 0.1.14 shots fixed (0.1.15): the Pokémon app's field has NO ambient light (Let's Go's toon shader carries its own
  shadow colour), so Pokémon models (swsh_base / swsh_layer) drew black away from the sun: both shaders have a `fill` uniform
  (default 0 = Wayfarer unchanged) that pk_field `_lit()` sets to POKE_FILL 0.45 for battle and wild Pokémon. Size: pk_field
  `display_boost(h)` = clamp(1.8 - 0.4 h, 1, 1.7) (OURS: Pikachu 0.48 -> 0.77 m), asked by RtBattle (`f.has_method`) and wild /
  technique Pokémon; rides keep life size. Wake-up spot pk_intro BED (65.5, 0, 6.0). Name card: Z-A's P_off_screen_00 is a
  run-time blurred capture our ui2d can't fill: a dark ColorRect stands in (pk_intro + sv_intro). Partner choice uses the standing
  Let's Go Pokémon models (PokemonModel via ModelCache, not the head / shoulder riders) framed by `_frame()` in the screen part the
  talk window and list leave free (h_offset / v_offset: an empty stage, nothing to clip). Blackout = the last Pokémon Center you
  entered (Save pk_last_pc), on open floor in front of the nurse (`open_spot(map, near)`), else your house; the move waits for the
  battle to close (`_after_battle`). Play test 186 (blackout), 187 (Johto).

## 🧰 Region kit (13 Dec 2026, owner's ask: "one command per region, then only hand fixes")
- `python3 tools/kit/kit_lge.py <Let's Go romfs> <kit out>` -> kit/<id>.glb + kit/index.json (257 Let's Go pieces cut from its town
  / route models by bone subtree, with size + door spot; materials). `python3 tools/kit/hgss_layout.py "<Pokemon-Game>/Reverse
  Engineering/Pokemon HeartGold/johto" /home/user/pokeheartgold <layout.json> [MAP_...]` -> per cell: tile behaviours / blocked /
  heights (BDHC) / the HGSS land model's texture at each tile middle (tex_top / tex_floor, through apicula: build it at
  ~/tools/apicula, `cargo build --release`), buildings by model name; per map warps / people / signs / wild. pokeheartgold sparse
  checkout now also has files/fielddata/script + files/msgdata (people's and signs' own words).
- `python3 tools/kit/compose_region.py <layout.json> <kit dir> <assets (pk/v1)> johto [--preview=out.png]` -> pk/v1/johto/: index.json
  (chunks, spawn, light, offsets {"area_johto": [0, 0]}, rooms, songs), one chunk per HGSS cell (ground.glb built from the heights:
  Let's Go's FieldGround material, grass vs soil via BlendTex alpha on UV set 3 = what Let's Go's own ground does; sand, sea, cliff
  walls at drops > 0.6 m), trees as `instances` (road009_tree006 per 2 x 2 HGSS tree block), tall grass on TALL_GRASS tiles (Let's
  Go's enc_grass01), kit buildings by RULES (turned to the HGSS door's side, kit door on the HGSS warp; footprint blocks walking up
  to the door line), doors into copies of Let's Go rooms (ROOMS: player house t001r01, lab t001r03, rival t001r02, Center t003pc01,
  Mart t003fs01, gate r002g02, other houses in turn; only staff with an action stay; the exit leads back to the warp), people and
  `signs` with HGSS's own text (story people left for the story pass), HGSS land wild slots (day, HeartGold levels), report.json
  (door / walk / reach checks + missing pieces -> tools/pokemon/borrowed.md). New Bark = world 0, 0; 1 HGSS tile = 1 m.
- pk_field: `static var region` ("world" = Kanto; "johto" ...) picks <region>/index.json + chunks; saved in Save location `region`
  (ZaMenu `_store_location` asks `region_name()`); chunk decor `at` / `rot` / `scale` place shared kit pieces; `instances` {glb:
  [[x, y, z, yaw, scale]]} = MultiMeshes; `signs` [{pos, lines}] -> Z-A "Investigate"; index `songs` {chunk / room: song}. Sky Dash
  is Kanto-only for now. Title: "Visit Johto (preview)" / "Back to Kanto" when johto/index.json is on the phone.
- First proof: New Bark + Route 29 + Cherrygrove (6 cells, 10 doors, 9 people, 8 signs; all doors reachable, 1 person on a
  sandbar = Sea Skim). Missing: the wind turbines, small yard decorations, house door models (borrowed.md).
- All of Johto (0.1.16): `hgss_layout.py` without map names reads all of matrix 0 that the Johto extraction has (390 cells);
  compose_region keeps MAP_EVERYWHERE filler cells only next to a named area (237 cells, 131 doors, 113 people, 77 MB). Doors are
  made per HGSS warp GROUP (neighbouring warp tiles into one interior: a gate's two tiles), outside = the walkable neighbour tile;
  each kit building takes the nearest free group within 6 tiles, turns its kit door toward that group's outside and shrinks to the
  HGSS model's own size (hgss_layout `size` via apicula; scale 0.6..1). Rooms: ROOMS by HGSS interior name (gyms = the Kanto gym
  rooms in turn, gatehouses r002g02, caves r010d01, the rest Let's Go houses in turn); a room's exits pair with the doorway groups
  sorted by (z, x). Water bodies flattened to their lowest tile, bridges = path, single raised tiles on flat ground flattened
  (BDHC plates of something standing there). Cliff walls: CliffTex on UV set 2, BorderTex alpha on set 3. Door models: `kit_lge.py
  <romfs> <kit> --doors`. Borrowed pieces: `kit_borrow.py <Scarlet data.trpfd> <kit>` reads Scarlet's packs out of the private
  bucket with ranged requests (`tools/kit/sv_ranged.py`: pack offset = trpfs field 0 hash of the trpfd pack NAME); decor `own` keeps a
  model's textures (PkMaterial.chara), `spin` turns one surface about a pivot (pk_field `_spin_part`). Reach check follows rooms
  (a room joins the outdoor areas its doors open on); 99 of 131 doors on foot, the rest need Surf / Ice Path floors / HMs as in
  HGSS. Songs per town in SONGS (OURS). Not yet: Johto story / trainers, caves' own floors, Kanto <-> Johto link (title entry only).
- People from the game's own data (0.1.17, owner via parent: "someone battled him inside a Pokémon Center"): a Let's Go person
  placement's object table field 2 = FNV-1a 64 (Game Freak basis) of its model ROLE word ("guard", "youngf", "pc", "clerkm"),
  the word its model pack ends with and usually its text labels' speaker (msg_<zone>_<role>_NN). lge_people.py: model and lines
  by that role (staff by role: "pc" = nurse, "clerkm/f" = clerk); a spot whose role has no text takes a spare speaker label
  that isn't a model word ("sister") = `lines_by_order` (OURS); story spots (flags 0 outdoors) and TRID_NULL trainers left out.
  The PC battle was a Let's Go Master Trainer (TRID_MASTER_*, 66 of them in Centers / houses / gates): `champion_only`, sight 0
  (talk to challenge). Every trainer carries `source` (its placement). AMX scripts (bin/archive/script_amx.gfpak, compact AMX,
  hashed natives, no publics) not decoded. Play test 188 checks it. Johto's title entry is off (pk_title JOHTO_PREVIEW) until the
  owner signs off its look; the region build lives in /tmp/lge/johto_build (not in the assets / manifest).
- Johto look pass (0.1.18, owner's 0.1.15 shots; JOHTO_PREVIEW back on): (1) Kit buildings take every mesh group lying wholly
  inside their footprint even when another building's bones carry it (Pallet's two-storey house lost its middle band), and
  street-wide groups are cut to the footprint (lge_field Writer.model `clip_groups`); `ground_groups` / skip filters match
  shader names by substring (they all start "Field": the old prefix test never matched). (2) Single trees keep only their own
  canopy material + trunk (`skip_shaders` callable); before, map ground, cliffs, fences and neighbours' cards came along (the
  floating green blocks / black shards), and the `--trees` cut boxes were in the wrong coordinates. (3) compose_region copies
  a kit piece again when the kit's copy changed (it kept the first copy forever). (4) Trees = `plant_trees`: dart throwing over
  HGSS tree tiles, Let's Go's 4 m+ single trees at 5-6.2 m (Kanto size), trunks TREE_GAP x canopy radii apart, canopy overhang
  <= OVERHANG 1.6 m over walkable ground (narrow strips get smaller trees, min 3 m), none over building footprints or doorway
  fronts. (5) lge_field.gdshader tree mode: FieldTreeShader02 colour = Texture01 x Texture02 shading (`tree_colour`); 04/05 =
  the Texture02 ramp's opaque top half indexed by Texture03 (the old lookup used vertex red, 0 on those trees: grey-teal
  canopies, Kanto too). (6) Ground: 2 x 2 sub-quads a tile, grass weight blurred + noise through the BlendTex ramp (solid rows
  for all-grass / all-soil: the ramp's ends have seams); BDHC slopes only where neighbours follow them; cliff walls lean out
  (foot up to 0.5 m) in jittered 0.5 m columns + corner wedges. (7) HGSS's board_a / board_b sign models -> Let's Go's town /
  post sign at their spots; HGSS `wind` overlay skipped (it kept trees out of New Bark); turbines 0.105 (HGSS's 5.5 m);
  gatehouses = Let's Go's Route 22 gatehouse (has a door model); facing from the side of the footprint the kit door is on;
  buildings scaled 0.6-1.3 to HGSS's footprint; flower tiles -> Pallet's flowers01, fence tiles -> town001_fence011.
  (8) Johto trainers: pokeheartgold type-1 objects `std_trainer(TRAINER_X)`, team / name / intro / lose / after from
  files/poketool/trainer/trainers.json (sparse-checkout add), sight = param0, prize OURS; report.json `trainers`.
  (9) pk_field hides a person between the camera and you or within 1.8 m of the lens. HGSS reference renders: Pokemon-Game
  (cloned at /home/user/pokemon-game) "Reverse Engineering/Pokemon HeartGold/johto/renders/<TOWN>.png". Kit build: kit_lge main
  -> --doors -> --trees (KIT_ONLY=<regex> limits the pieces for tests); Johto composes into pk/v1/johto (delete it first).
- Let's Go's own lines per person (owner's ask, after Johto): `tools/lge_amx.py` reads bin/archive/script_amx.gfpak (705 Pawn
  AMX, compact, 64-bit cells, Pawn 3 opcodes). Each person spot (placement section 1) carries a u64 at transform-table
  field 11; the zone script's main SWITCHes on it, the case CALLs that person's function, which pushes the u64 hashes of the
  message labels it shows (.tbl: u64 hash, u16 length, label). lge_people uses them first: default line = the speaker's own
  (not system / menu / item text), those naming the spot's role first, lowest number; quest scripts (msg_sub / msg_main) start
  at that speaker's first line of the conversation; other labels kept as `alt`; scripts with menus only (the Name Rater) fall
  back to the role's lines; spare labels already shown by some script, or naming things (THINGS: statues, bins, exhibits)
  are never handed out. Result: 386 scripted people, spare guesses 65 -> 1 (Daisy, her own line), 95 people added.
- Johto routes pass (owner: "routes don't read as routes"): compose_region now (1) treats an HGSS tree-textured tile left
  UNBLOCKED as open ground when its unblocked patch also holds non-tree ground (the canopy drawn over a corridor's edge);
  pure-tree unblocked patches (HGSS's unreachable map borders) stay trees and are blocked (walk 0); trees only on blocked tree
  tiles, OVERHANG 0.6, TREE_MIN_H 2 (narrow HGSS tree rows get small trees instead of none); (2) road tiles by their TOP
  texture too (road01_r over a grass floor); (3) HGSS ledges (JUMP_SOUTH / NORTH / EAST / WEST, flat on both sides in HGSS)
  = walk values 5 / 6 / 7 / 8 (LEDGE_DIR) and a 0.5 m lip in the ground mesh only (`vcorners`: drop edge raised LEDGE_H, a
  leaning cliff face down the drop side); pk_field `_try_hop` hops a 5-8 cell only its own way (`ledge_way`), no height check,
  arc 0.75; (4) bridge tiles (tex_top bridge*) = path with Let's Go's bridge01_area02 plank deck + the river under it, no walls;
  (5) HGSS rock / plateau tiles (cliff class) take Let's Go's soil ground (cliff04_com_soil09_com, its ground half) on top.
- Route tools: `tools/kit/route_check.py <pk/v1> johto [report]` = directed on-foot search over the merged walk grids (ledges
  one way, rooms join their doors), HGSS's town-to-town walks (PAIRS) + the one-way check (ONE_WAY) + gated links listed
  (GATED: Cut / Surf / Strength / Rock Smash). Town start = the walkable area holding most of its doors and people.
  HGSS reference pictures: `tools/kit/hgss_render.py <HGSS johto extraction> <layout.json> /tmp/lge/hgss_glb` (apicula per land
  cell, ephemeral) + `tools/kit/hgss_top.gd`; ours: `tools/kit/region_top.gd`; side by side per 96 m window:
  `tools/kit/route_sheets.py <pk/v1> johto /tmp/lge/hgss_glb/cells.json <out> [route_29 ...]` (xvfb screen 1400x1100: at
  1280x720 the 1024 px pictures are squashed).
- Johto shores + ground borders (0.1.19 + after): compose_region `_shelve` = a shore band (land within SHORE_BAND 4 tiles of water,
  <= SHELF_MAX 1.3 m above it, + the water beside it) drawn from a 0.25 m height grid (`fine`, `fwl`): the waterline is the 0.5 line
  of a blurred, noise-stirred land mask (signed distance, itself blurred), land eases down over SHELF 2.5 m and keeps sloping under
  the water to 0.6 m; the water over the band (`sea_com_shore`, material key `shore`) carries its shallowness in UV set 1 and
  lge_field.gdshader mode 8 tints it toward sand + foam (`shore` uniform). Walk grid / heights / people placement follow the band
  (`fine_height`, `under_water`, `nearest_land` checks dryness); non-swimmers on water tiles are moved (report `off_water`). Sand /
  rock / grass borders: `_class_fields` (blurred noisy class masks) and each 0.25 m sub-quad is CUT along the 0.5 lines (`_split`,
  `_fan`), so borders are smooth curves, lone tiles melt away.
- Johto's caves / forest / towers from HGSS's own maps: `python3 tools/kit/hgss_rooms.py <HGSS johto extraction> <pokeheartgold>
  <kit> <pk/v1> johto [MAP_...]` BEFORE compose_region (which reads <region>/rooms/built.json). Each dungeon map (DUNGEONS: Union
  Cave, Dark Cave, Slowpoke Well, Ilex Forest, Mt. Mortar, Ice Path, Whirl Islands, Dragon's Den, Mt. Silver, Burned / Bell / Sprout
  Tower; 48 maps) is read from its own map matrix (pokeheartgold map_matrix_NNNN, NNNN = MANIFEST `matrix`; cells = MANIFEST
  `cells`) with hgss_layout's per-tile data, then Region draws it with a style: cave = blocked tiles raised WALL 2 m as Let's Go
  Mt. Moon rock (r004d01's own materials via Region.matset {g, c, r}), tower = plank deck floors (bridge tiles), forest / mountain =
  the overworld look with trees. Rooms = map.json in pk_field's room format (pieces g_<col>_<row>.glb, walk, floors + HGSS wild
  table, people / trainers with HGSS text, cave / dark flags); doors between built floors joined by HGSS warp anchors; compose_region
  pairs each outdoor doorway with the room exit whose anchor is that map's warp (groups carry `warps`). Not yet: Ilex Forest /
  Bell Tower / Dragon's Den Shrine links that go through other rooms (gatehouses, corridor, shrine), surf tables in caves, ice
  floors, HGSS's own interiors (houses, Centers, Gyms) — those are still Let's Go room copies. `tools/pk_tour.gd` takes TOUR_POS.
- Johto interiors from HGSS's own layouts (`INTERIORS=1` or `--interiors` on hgss_rooms.py; 186 maps: houses, Centers, Marts,
  Gyms, labs, gatehouses): the room = HGSS's tiles with geometry (`tex_top` non-empty; HGSS leaves the rest of the 32 x 32 cell
  unblocked but empty) + its own furniture placements (land data props = bm_room models, named via the extraction's rooms/NNNN.nsbmd),
  each mapped by kind (FURN) onto Let's Go's own furniture: `python3 tools/kit/kit_lge.py <romfs> <kit> --furniture` cuts every
  bm_<thing>_<n> bone of every Let's Go room model (141 pieces, kind 'furniture', id furn_<thing>). Floor / wall materials from a
  Let's Go room of the same kind. REVISED after the parent's review (the bare boxes read worse than the copies): rooms are built in
  a Let's Go room SHELL (`build_shell_room`): Centers / Marts = the Let's Go room's own model (counter, machine, shelves, staff);
  houses / labs = the shell's floor-0 model with its loose furniture (bm_* nodes except KEEP_BM: windows, pictures, clocks...)
  left out (`strip_glb`, one stripped copy per template in <region>/shells/), and HGSS's furniture + people + stairs mapped from
  HGSS's room rectangle onto the shell's floor rectangle; outdoor warps = the shell's own front door; Mom / Prof. Elm added as
  people with lines. Gyms keep the Kanto gym copies until HGSS's walkways / puzzles are rebuilt (own task).
- Gated routes pass (johto_gated): `route_check.py` now walks every room on its own grid (doors jump to where they let you
  out, a dungeon's floors are walked one by one), which showed that every Johto gatehouse was a dead end: the shell rooms
  sent all outdoor warps to one door. hgss_rooms: gatehouses use Let's Go's two-door gates (GATE_NS r002g02 / GATE_EW r016g01,
  by the way HGSS's doorways run, whole model kept), and each group of HGSS outdoor warps takes its own shell door (best
  match by position). compose_region: `tile_class` lets a road / grass / tree top beat a pond FLOOR texture (Route 44's road
  off its bridge was water, so Mahogany -> Ice Path was cut); the shore band keeps bridges, their ends and land strips of 3
  tiles or less dry. GATED links checked with Sea Skim where HGSS needs Surf (Route 42, Routes 40-41, Dark Cave, Mt. Silver);
  Cut trees, Strength boulders and Rock Smash rocks aren't placed, so Ilex Forest and the Ice Path are open on foot. ONE_WAY
  keeps its search to the listed places (the long way round through Mt. Mortar and the Ice Path is allowed).
- Magnet Train (Kanto <-> Johto): `python3 tools/kit/magnet_train.py <pk/v1> <kit> /home/user/pokeheartgold`, run AFTER the Kanto
  world (lge_field) and Johto (hgss_rooms + compose_region) are built; safe to run again. Let's Go's Saffron has no station: the
  doorless office between t011r01 and the north gate (x 242.6, front z -169.1) gets Let's Go's Route 22 gatehouse door
  (decor at world/town011/door_station.glb) into `saffron_station` (a copy of the gate room r002g02). Goldenrod's station 1F
  is built in the same gate room (hgss_rooms TEMPLATE). Each has an attendant (staffm) with HGSS's own station lines (msg
  T25R0501 / T11R0601: ticket gate, leaving, "Enjoy the attractive and magnetic journey!", the other station's arrival call);
  talking gives pk_field action "train" {city, region, map, at, heading, depart, arrive}: Z-A list "Ride to X" / "Not now",
  then `_go(map, at, heading, arrive)` with `region` switched (_go's new `say` argument plays lines on arrival). OURS: the
  station's spot, its room, no Magnet Train Pass. Play test 190 (189 -> 190 -> 11). pk_tour TOUR_CAM outdoors now streams
  the chunks round the point it looks at.
- Sevii Islands (14 Dec 2026, owner: all seven + Navel Rock, Birth Island, Trainer Tower; no passes): `python3 tools/kit/frlg_sevii.py
  <pokefirered> /home/user/pokeheartgold <kit> <pk/v1> [--preview=out.png]` (pokefirered = pret's decomp, sparse: data/maps,
  data/layouts, data/tilesets, data/scripts, data/text, src/data, include/constants/metatile_behaviors.h). FireRed's maps ->
  the HGSS-shaped layout: map.bin u16 = metatile 10 bits / collision 2 / elevation 4, behaviours from metatile_attributes.bin
  (bits 0-8), tile colour from metatiles.bin + tiles.png + palettes (blocked green = tree, blocked other = rock 1.2 m over its
  neighbours, blocked behind a door warp = a kit building; walkable tan = path, sandy / MB_SAND = sand), heights 1 m a FireRed
  level above 3 (OURS). An island's town + routes join by FireRed's connections; islands sit at FireRed's region-map squares
  (24 m each) on three pages placed in Kanto's sea (PAGES, OURS) with open-sea lanes from Kanto's Route 21 sea (Sea Skim).
  Caves / mountains / forests and every room go through hgss_rooms (`LAYOUTS` / `STYLES` overrides, `finish()`); people,
  signs, trainers (trainers.h + trainer_parties.h) and wild tables are FireRed's own, given pre-resolved on the objects
  (compose_region `object_words`, `o['model']`). compose_region builds region "sevii", then `merge()` moves its chunks into
  world/ (area "area_sevii", offsets, rooms, songs): Sevii is part of Kanto's one world. compose_region takes `origin_map` /
  `origin` from a layout. Seagallop ferry = pk_field action "train" with a `ferry` list: every harbour sailor + one on
  Vermilion's pier (VERMILION_DOCK) go to any other stop (FireRed's lines). Re-run order after a Kanto rebuild: lge_field ->
  frlg_sevii (it removes and re-adds its own chunks).

- Land link to Kanto (`tools/kit/land_link.py`, steps in its docstring): HGSS's Routes 26 / 27 / 28 (Kanto extraction,
  `hgss_layout.py` -> link.json, merged into Johto's layout by `land_link.py layout`; Route 22 left out, it's Let's Go's),
  Tohjo Falls (+ hidden room) and the routes' four houses (hgss_rooms `LINK_EXT=<kanto extraction>`, LINK_MAPS). The
  Reception Gate is Kanto's own League gate hall r022g01: `land_link.py rooms` (after compose_region + magnet_train) gives it
  two west-wall doors (Let's Go's gatehouse door) out to Johto's Route 28 / Route 26; Johto's two fronts (HGSS kn_gate and
  its unnamed west wing, model 308 -> kn_gate_w; RULES -> Let's Go's League gate front) lead in. Doors carry `region`:
  compose_region writes layout `links` {HGSS dest: {map: {room, region, to, face}}}; pk_field switches region on such doors
  (outdoors: walking into the front; in a room: a `side` door walking away from the room's middle x; `to` is already in the
  other region's coordinates, `to_rot` = facing outside). route_check follows rooms another region's doors lead into.
  Route 27 / Tohjo Falls and Route 28 need Sea Skim (Surf in HGSS). Re-run `land_link.py rooms` after any Kanto rebuild
  (lge_field rewrites r022g01). Play test 191. pk_tour TOUR_REGION=johto renders a composed region.
- Sea voyage (`tools/kit/sea_voyage.py <pk/v1> <pokeheartgold>`, after compose_region + frlg_sevii + land_link): the S.S.
  Aqua (Olivine's port receptionist + a new sailor on Vermilion's pier, HGSS msg P01R0101 / P01R0103 without the Ticket
  lines), Olivine on every Seagallop list (the port offers Vermilion + the nine Seagallop stops; person `title` names the
  list), and Sea Skim across: index `sea_links` [{rect, region, move}] in both regions (Johto's Route 41 sea at its south
  edge x -352..-320 <-> frlg_sevii's lane from Six Island to JOHTO_SEA; Kanto (x, z) = Johto (x + 319, z - 47)). pk_field
  `_check_sea_links` swaps region and you carry on on the water (`start_surf` remounts). ⚠️ `_go(to == key)` used to just
  move you when only the REGION changed: it now reloads when region != `_loaded_region`. `_see_through` cast a freed person
  node (an error every frame, movement froze): validity is checked before the cast. Play test 192.

## 🌐 WORLD_PLAN for the Pokémon app (owner's answers, 14 Dec 2026: LOCKED; nothing built yet)
- `tools/pokemon/world_plan.json` (numbers + decisions) and `tools/kit/world_plan_map.py <pk/v1> <out.png> [<json>]` (the map).
  Frame: metres, x east, z south, origin = the middle of Kanto (Let's Go world); wraps east-west at 19.2 km, 12 km north-south.
  It is Wayfarer's WORLD_PLAN.md planet at 300 m per Wayfarer km (the two games share one geography; move a region in both).
- Built: Kanto (0, 0), Johto (-621, 16; its own frame = Kanto + (319, -47)), Sevii (-430, 625). Planned centres: Hoenn (-1800, 1200),
  Sinnoh (450, -1800; Hisui = Sinnoh's time layer), Alola (3600, 900), Unova (6600, -600), Kalos (-6600, -1200), Galar (-6750, -2700),
  Paldea (-7800, 150; land border with Kalos).
- Travel (owner): ships on every lane between port towns; planes: one airport per region, flying to every other region; Sky Dash
  to visited towns; and every lane is also a Sea Skim / flying route with rest islands every ~500 m. Region borders at sea work
  like sea_voyage's `sea_links` (each region keeps its own files and frame; the open sea between = generated water + islands).

## 📜 Kanto story events, blackout spawn, the follower (Pokémon app, 14 Dec 2026, owner's three fixes)
- Story events: `python3 tools/lge_events.py <Let's Go romfs> <pk/v1>` (after tools/lge_story.py; it keeps lge_story's output as
  story_base.json and always starts from it) -> story.json "events" + "rules" and `after` gates on the story people. Lines =
  Let's Go's main_event_NNNN banks with their tokens kept (0x100:0 player, 0x100:1 / 0x1CD rival, 0x101:2 / 0x102:3 partner,
  0x101:4 the rival's Pokémon -> {PLAYER} {RIVAL} {PARTNER} {RIVALMON}). Let's Go runs each event from its own standalone AMX
  script with no place in it, so each event's place / trigger / spots are OURS. `scripts/pk_events.gd` (PkEvents): progress =
  Save.data.story_marks ("ev_<id>", "key:<item>") + beaten trainer ids + "badges:N" + "champion"; a person / event with `need`
  waits for all its marks, `gone` = gone once any is there; story.json "rules" {place: [{role, at?, need, gone}]} gate a
  place's own people (one person per role: the lab's own rival until 0030, Oak after it; the rooms whose own rival / Blue /
  Archer the story's stand in for are off). Steps: say, sayg (boy / girl lines), choose, ask, if, walk, player, face, battle
  (soft = losable, Let's Go's first rival battle), give (id or key-item name), mark, leave, remove, go, wait, sound.
  Event casts skip the rules. All of Let's Go's Kanto events are in (71 with the partner copies; list + places + the
  "text says it, screen doesn't show it" audit in the private stage pokemon/release/kanto_events/NOTES.md). Steps also:
  take (item leaves the bag), any [marks], repeat (the tower ghost sends you back every time until Giovanni is beaten).
  Gifts that are items go into the bag: story.json "items" = Let's Go's item names / descriptions, ids + 20000
  (Save.extra_items, Save.item falls back to it); the give step also marks key:<name>. Gift sound = lge_item_get.
  Playtest 196 plays every event to its end (marks given, battles won, menus answer 0: PkEvents.auto_pick).
- Blackout with no Center visited: your house just inside the front door; `open_spot` only takes floor joined to a door
  (`_reachable`): Let's Go's grids leave a table's middle walkable inside its blocked outline.
- Follower: `scripts/pk_follower.gd` (PkFollower). The partner rides whenever it's in the party and able; any other lead walks
  your trail (gap 0.9 + 0.6 x height), field_00 / 02 / 03, turns to you, a "happy" now and then, talkable (person role
  "follower"); land ride = alongside; Sea Skim: Water types / swimmers swim beside, others ride behind you (real height
  <= 1 m) or float; flying: Flying / Levitate fly beside (their own walk / run motions), others ride behind; hidden in
  battles and when it IS your ride (`_ride_dex`). Let's Go's follow code is in its exefs (not backed up): numbers OURS.
- On-screen actions (kanto_actions, 14 Dec 2026): event steps poke (a Pokémon on stage: sleep / ghost (gas shader) / up
  options), hop, reveal (white flash, gas cleared), fall (a person tips over flat: OURS, no faint motion), vanish, partner
  (the rider hops off / back on), together (steps at once). Cast spots stay 2.4 m+ from an `at` trigger unless 'free'.
  pk_field SOLID_RE: floor / tile / bridge / roof / cliff materials are never cut out (Bill's floor: a wear mask).
  A room with no outside door arrives by its first door. PkMaterial MODES must list every Let's Go shader family: an unknown
  one draws MAGENTA (FieldRockShader02 / FieldCliffShader02 were missing in caves).
- Centers (center_hotfix): people with action heal / shop / train talk from COUNTER_REACH 2.9 m; `_ensure_nurse` adds
  t003pc01's nurse to any Center room without one (route / Johto / Sevii Centers had none). Playtest 197.
- Party ribbon (both apps): `scripts/field_party_hud.gd` (FieldPartyHud) = Z-A's hud/hud_pokelist_00 bottom left, always on
  in the field; ▲ / ▼ marks, L / R, Q / E or a tap on a slot change the lead (and the follower); hidden while the field's
  `hud_hidden()` is true (menus, talk, scenes, battles, fades). Playtest 198. `tools/check_scripts.gd` (run by
  check_scenes.sh) compiles every script: scripts loaded late (PkEvents) slipped past the scene check once.
- Johto looks (johto_looks, 14 Dec 2026): compose_region relief (caves, Ice Path, towers, rock-only border cells) =
  `_relief_fields` / `relief_ground` on a fine vertex grid; cliff UVs pick ONE projection per triangle (top-down on
  shallow faces), or rounded walls draw stretched streaks. Johto grew 375 -> 525 MB with it. Ground masks: Let's Go's
  rock pebble decals (FieldGrassShader02 with green_hikari rockmask*) are blended by the shapes' alpha on UV set 2, V
  flipped (deco_set2); a rock BlendTex with an opaque border (rockmask03) is read inverted (blend_invert). The lge
  shader writes ALPHA only when a cut value is set, soft() just drops the scissor.
- Opening set (opening_fix): Let's Go's own new-game backdrop is demo/res/effect/sd9030_gamestart/sd9030_BG01 (dome +
  floor disc, effect shader FxMulti01 not decoded); pk_intro rebuilds it from its ConstantColor values (DOME_SHADER /
  FLOOR_SHADER), lit like the field (no ambient). `_frame(ids, _free_rect(opts))` frames whole bodies above the talk
  window (and above a choice menu of `opts` rows). pk_intro_test.gd saves a picture of each choice.
- Offline copy (offline_copy): `scripts/pk_transfer.gd` (PkTransfer) + `pk_transfer_ui.gd` (title: "Copy the game to another
  device") write Download/PokemonTransfer/pokemon.apk + pokemon_game_partN.pkg (OURS: "PKGAME1\n" + records [u16 path,
  path, u64 size, bytes]; "A/" = PkAssets.dir(), "U/" = user://; part 1 starts with index.json; parts < 1.5 GB), after
  prefetching models 1-251, portraits and jingles. The download screen's "Load game files from a file" asks for All files
  access (MANAGE_EXTERNAL_STORAGE in the Android Pokemon preset; Godot's picker returns a path, not the URI), imports and
  checks sha1s; offline with files complete it goes straight to the title. Test: tools/pk_transfer_test.gd (export /
  import / offline under `unshare -n`).
- Multiplayer (owner, 14 Dec 2026; design tools/pokemon/multiplayer.md): server/pokemon-mp = Worker + Durable Object "World"
  per "<server>:<region>" (servers family / open), hibernating WebSockets, protocol v1 JSON (hello / st / block; welcome /
  join / st / leave / error), family code checked against secret FAMILY_CODE_SHA256, Open never sends names (tag only).
  Deploy ONLY from server/pokemon-mp (`npx wrangler deploy`; auto mode refuses it from a lane: the parent deploys).
  Client: PkNet (pk_net.gd: static mode / code / url_override, env PK_NET_URL / PK_NET_PID for tests), PkRemote
  (pk_remote.gd: avatars, partner via pk_field.attach_partner, follower, mount, Label3D tag, 100 ms interpolation),
  pk_field `_net_state()`. Title: Play offline / Play online (the option list has only 3 rows: extras go under More…).
  Tests: `node server/pokemon-mp/test/presence.mjs [url]` and tools/pk_mp_test.gd (two clients; kill old test clients
  first, a leftover one with the same PK_NET_PID gets the new one closed 4009).
- Multiplayer (b)-(d): requests (battle / trade / team, Accept list on the other side), chat bubbles, team stars; trades
  (pk_trade.gd, DO keeps both offers, both Ready on the same rev); PvP (pk_pvp.gd: PkPvp extends RtBattle through two hooks,
  `_apply_hit` and `_foe_spot`; the DO keeps HP and checks hits; protocol in tools/pokemon/multiplayer.md). Server tests
  test/{presence,interact,trade,battle}.mjs; two-client Godot tests tools/pk_mp_test{,2,3,4}.gd (test 4 = a whole PvP battle).
  In SceneTree test scripts never name a class whose script uses autoloads (`b is PkPvp` fails to compile there).
- Multiplayer (e) co-op (pk_coop.gd PkCoop extends RtBattle; protocol in tools/pokemon/multiplayer.md): wild = host keeps
  the foe, teammate joins, either can catch it (the server takes the first ball that holds, `co_catch`); trainers = the team split into a double battle. Every battle streams `b` (RtBattle.net_b: your
  Pokémon + `f` its foe) and pk_remote draws others' battles (`hides_remote` skips what your own battle draws). Server test
  test/coop.mjs; two-client test tools/pk_mp_test5.gd. Battle Pokémon slide along obstacles (RtBattle `_slide`): before,
  a contact move could stall for good on a fence between it and the foe.
- Johto part 2, field objects (`tools/kit/field_objects.py`, patched onto a built Johto by `tools/kit/johto_objects.py
  <pk/v1> <layout.json> <HGSS johto extraction> <pokeheartgold> <kit dir>`; compose_region / hgss_rooms place the same on a
  rebuild): HGSS's item balls (Let's Go's ob0204 ball at 4x), hidden items (nothing to see: Investigate), Cut trees (Kanto's
  cut tree, Chop Down), Strength boulders (Let's Go's block, Strong Push), Rock Smash rocks (Scarlet's rolling_rock01, new
  technique "smash" in PkAbilities). Item = the script name std_itemball_<map>_<item> matched to our items by letters; TMs
  and items we don't have are left out (report.json items_left_out). Picked items: Save.data.pk_items. Interiors left out
  (HGSS rooms are drawn onto Let's Go shells). The patch writes only files it changes (a release = those files).
  Test: tools/pk_objects_test.gd.
- Johto part 3, wild tables (`tools/kit/hgss_wild.py`, patched onto a built Johto by `tools/kit/johto_wild.py <pk/v1>
  <layout.json> <HGSS johto extraction> <pokeheartgold>`; compose_region / hgss_rooms write the same on a rebuild; hgss_layout
  now keeps `rock_smash`): from gs_enc_data.json, version splits = HeartGold's (levels too: `{min: {HEARTGOLD, SOULSILVER}}`).
  Chunk / dungeon floor keys: `wild_time` {morn, day, nite} (land slots 20 20 10 10 10 10 5 5 4 4 1 1; only where `wild`
  exists), `surf` (60 30 5 4 1), `smash_wild` {rate %, mons} (90 10). pk_field: `wild_table(d)` picks by `time_bucket()`
  (HGSS: morning 4-9, day 10-19, night 20-3, phone clock; static `force_hour` for tests), else `wild` (Kanto unchanged);
  while you Sea Skim, swimmers from the water's `surf` table come up on open water (walk 3) 6-18 m off (`_swimmer_spawn`,
  sunk 0.2 x height, up again for the battle; gone when you land) and skimming into one fights it on the water; a smashed
  rock rolls the map's rate (`_smash_encounter`, static `smash_always` for tests). Fishing, Headbutt, swarms and the radio
  slots aren't used. Test: tools/pk_wild_test.gd (7 checks).
- Johto part 4, ice / climbing / links: walk value 9 = HGSS's ice (Ice Path), 10 = Rock Climb walls (Mt. Silver's cave, Mt.
  Mortar, 29 outdoor tiles); hgss_rooms / compose_region write them, `tools/kit/johto_ice.py <pk/v1> <HGSS johto> <pokeheartgold>
  <kit> [<layout.json>]` patches a built Johto. pk_field: pushing onto ice slides you on the 1 m tile line until ground (you
  stop on it) or a wall / rock (you stop before it), steering ignored (`_ice_start`, `_slide_step`, SLIDE_SPEED OURS); Ice
  Path B2F's boulders (always placed) are the stoppers HGSS drops through B1F's holes. Climb walls are walkable while a
  party Pokémon qualifies for "climb" (Rock / Ground / Fighting, 1 m+, not the partner; `_climb_ok` twice a second).
  route_check slides on tile lines (rooms sit on 4-cell lines in its grid) and counts climb walls as walkable; run it with
  OBJECTS=1 for Ice Path (the boulders). compose_region `tile_class`: rock walls / cave mouths / beaches over a sea floor
  texture are land (Route 41's Whirl Islands were drawn as sea, their doors in open water; 47 cells change), and HGSS's
  WHIRLPOOL tiles are open water for Sea Skim (Dragon's Den's shrine basin is behind one). Rock Climb walls stay drawn in
  caves (the "solid rock far from open ground" cut skips them: long climb walls run through it). hgss_rooms
  `water_islands`: a dungeon door over river textures (Dragon's Den's shrine) gets an island + Pewter's old house as the
  shrine (HGSS's shrine model isn't in the extraction); `tools/kit/johto_den.py` rebuilds one built floor in place keeping
  its doors. Test: tools/pk_ice_test.gd (6 checks). Not reachable yet (part 6 / events): Ruins of Alph hidden rooms, the
  Radio Tower, Frontier, Pokéathlon, Safari Zone, Embedded Tower, Sinjoh; Elm's lab 2F / Goldenrod station 2F (unused warps).
- Johto part 5, the eight Gyms from HGSS's own maps (`tools/kit/hgss_gyms.py`, used by hgss_rooms: DUNGEONS style 'gym', Let's
  Go's t003gym floor / rock materials, ice look for Mahogany): each Gym's tiles, heights (from the door's floor, clamped +-3, x0.5)
  and trainers are HGSS's; `prepare()` keeps only what you can reach from the door (ice slides, panel jumps) plus the walls round
  it. Per Gym (OURS where HGSS uses a mechanism we don't have): Azalea's rope rails = plank walkways, + one at z 20 to the right
  platform (HGSS switches cart tracks); Blackthorn's warp panels chain island to island (same-room doors); Mahogany's ice blocks
  are fixed stoppers drawn as Let's Go's push block, and room 2's second block stands at (7, 6) (`ICE_MOVED`: HGSS lets you push them, with both fixed the leader
  room can't be reached); every ICE tile stays drawn; people on / beside ice block. Leaders (LEADERS: TRAINER_LEADER_* teams +
  lines from trainers.json, stand-in models, sight 0 = talk to battle, gym theme) give their Badge (`_story_win`). Cianwood's
  shallow water is floor. Dragon's Den shrine: the whole island rect is flattened + unblocked, the house footprint blocks walking.
  Test: tools/pk_gym_test.gd (all 8 Leaders + Falkner's battle -> Zephyr Badge).
- Johto part 6, the places HGSS keeps on their own map matrices (`tools/kit/johto_outskirts.py <HGSS johto> <pokeheartgold>
  johto_link.json johto_full.json`, run after land_link.py layout; compose_region / johto_wild / johto_ice then take
  johto_full.json): the Battle Frontier (3 x 3) + Frontier Access (1 x 2) west of Route 40, the Pokéathlon Dome's grounds
  (2 x 2) north of Routes 38 / 39, the Safari Zone (its 5 x 4 entrance frame) north-west above the Frontier, as ordinary
  cells (PLACE, OURS), all inside the grid's old bounds (columns 1-29, rows 0-15): a bigger grid moves the region-wide
  ground noise and re-draws all of Johto's ground.
  Their events are moved from their own matrix's frame to world tiles. The Safari frame's six inner slots hold areas 01-06
  for good (SAFARI_SLOTS: Plains, Meadow, Savannah, Peak, Rocky Beach, Wetland; HGSS lets you arrange them), with HGSS's
  own Safari tables (files/arc/safari_enc.json, 10 slots a time of day, equal odds OURS; hgss_wild handles the shape); the
  exterior's dynamic warps go back to the entrance hall. Unnamed models (not in the extraction) are named by what stands
  there (NAMES): the Frontier's five halls and the Dome = the lab piece for now. Interiors (hgss_rooms: OUTSIDE_RE lists what
  isn't one): the halls, Battle Tower, Pokéathlon rooms and Radio Tower floors in the lab shell, the Safari hall as a gate;
  the Radio Tower's lift is left out (WARP_FIX: 5F <-> the Observation Deck). Embedded Tower: HeartGold's chamber (Groudon)
  only, a cave off Route 47 (OFF_WARPS switches off the other two). Not built: Sinjoh Ruins (the Arceus event), the
  Frontier's / Pokéathlon's games, Safari rules (balls, bait, steps), the bonus Safari slots from placed objects.
  Keeping old places unchanged when new ones are added: compose_region's trees are seeded per world tile (plant_trees: one
  region-wide random stream re-shuffled every tree whenever a tree tile was added; re-planted once in this release), and
  hgss_rooms builds part 6's interiors after the older ones (PART6_RE) and gives the left-out Radio Tower lift its turn, so
  the house shells handed out in turn keep going to the same houses. Check a rebuild against the published manifest.
- Johto part 7: (1) music = HGSS's own: each map header's song (pokeheartgold src/data/map_headers.h, `tools/kit/hgss_music.py`
  song_of: SEQ_GS_T_WAKABA -> "gs_t_wakaba"; no Johto map has a different night song) is what compose_region gives chunks,
  Let's Go room copies and HGSS-built rooms; `python3 tools/kit/hgss_music.py <HeartGold rom> <pokeheartgold> <assets> johto`
  (after compose) renders the gs_* songs the index uses with tools/sdat_render.py into <assets>/music/ (52 songs, 35 MB; ROM
  from Drive 1hvHYAXor7UuDIXEUIt55j4FLNEc7rWuP into /tmp, `pip install ndspy`); Music.gd fetches "gs_*" from the app's
  assets like "lge_*". Headers with SEQ_DUMMY / silence keep the Let's Go fallback (SONGS). Not checked by ear.
  (2) Town decor Let's Go has no single piece for, borrowed from Scarlet (kit_borrow.py, fitted to the HGSS model's height by
  `fit` + borrowed.json `size`): Goldenrod's street lights = Cabo Poco's lamp post, Violet's / Ecruteak's stone lanterns =
  Kitakami's sllantern01, Goldenrod's flags = base_flag01 (plain white cloth), Olivine's flag lines = bunting
  (a_w09_colorfulflag01), Azalea's firewood, Olivine's yachts (far_yacht01); Olivine's benches = Let's Go's town004 bench.
  Still missing: Azalea's well, the Ruins' shrines, Cianwood's drying racks, smoke, Ecruteak's bridges as models.
  (3) The blue triangle by Cianwood's rocks: overworld relief tiles (ground_r.glb) now have a flat underlay in the flat
  ground mesh, 8 cm below the lowest relief point round the tile and 15 cm wider, so a seam shows rock, not the sea plane.
- Sevii audit (15 Dec 2026, frlg_sevii.py): (1) coasts: FireRed fills an island map with land to its edge (border water
  beyond), so coasts were ruler-straight along the map rectangles; `rough_coasts` gives a 0..COAST_MAX (3) tile band,
  varied smoothly along each edge that faces open sea, back to the sea (tiles within 2 of a warp / person / sign and
  buildings + 1 stay), and the shore band makes beaches of it (OURS). (2) music (OURS, SEVII_SONGS): FireRed's Sevii songs
  are GBA tracks our renderer can't play, so HeartGold's Kanto renditions stand in: towns + their houses gs_t_guren
  (Cinnabar), routes gs_r_12_03, open sea gs_naminori; `hgss_music.py <rom> <pokeheartgold> <assets> world` renders them.
  Outdoor Sevii had no song at all before (the last one kept playing), every room Pallet's. (3) field objects: FireRed's item
  balls (item from data/scripts/item_ball_scripts.inc `finditem`), Rock Smash rocks, Strength boulders and Cut trees go
  through field_objects.py in HGSS's form (FIELD_OBJECTS); hidden items aren't read yet.
- Playtest 193 (blackout, no Center), 194 (opening events + one rival / one Oak), 195 (follower). The test marks every
  event done at the start so the other steps aren't interrupted. pk_tour TOUR_MARKS="ev_0030,..." shows a story moment.
- Final Kanto check (15 Dec 2026): (1) items on the ground = Let's Go's own (`python3 tools/lge_items.py <romfs> <pk/v1>`,
  after lge_events.py: it adds to story.json "items"): placement section 13 = item spots (field 1 = a ball model hash,
  empty = hidden; 6 = up to 8 item hashes, 7 = counts), hashes -> numbers through bin/pokelib/item/item_hash_to_index.dat
  (not in the old /tmp romfs: `r2_private.py get`); 258 balls + 134 hidden; a spot listing several items gives one, picked
  by the spot (OURS); each item goes in the chunk whose walk grid holds it (Route 12's zone spans pieces); TMs left out;
  items the game lacks get Let's Go number + 20000 with its own name; `count` = several of one item. (2) Lorelei's Celadon
  scene = event 0480 (main_event_0480; labels there are msg_main_0480_*, so T() takes full labels), place / your grunt's
  team (TRID_ROCKETM_02) OURS. (3) Rematches: lge_story gives Gym Leaders / Elite Four `rematch` (their TRID_..._02 team) +
  `rematch_lose`; pk_field `_rematch`: once Champion, talking to one you've beaten asks "Battle again"; no rematch text
  exists in Let's Go (prompt OURS); GREEN_03 is a Lv. 5 Rattata, not Blue's. lge_events reads lge_story's output from
  <assets>/../story_base.json: copy it next to a scratch tree. (4) S.S. Anne = Wwise state st_anne (cracked):
  `ONLY=st_anne python3 tools/lge_music.py ...` renders just that song; rooms t006r0302..26 play lge_st_anne.
  (5) Camera vs roofs: `python3 tools/lge_roofs.py <pk/v1>` writes chunk.json "roof" (1 m cells, highest solid surface of
  ground.glb, trees / grass / water / shadow cards left out, uint16 dm + 1000); pk_field `roof_at`, `_cam_room` stops short of
  it (not within 1.2 m of you: eaves), and `_place_camera` tilts up (`_c_lift`, 6 degree steps to 80) when a roof would pull
  it in past 70 %. Only Let's Go's own chunks (area01..10, forest). Test: tools/pk_kanto_check_test.gd.
- Handoff (15 Dec 2026): the owner's list (Johto parts 1-7, Sevii audit, final Kanto check) is done and published as 0.1.40
  (APK from 63fc5f5). Still open, none started: Sevii hidden items + Trainer Tower floors + Sevii story people; the roof grid
  for Johto / Sevii chunks (kit-built, needs the kit pieces' heights); Johto's Sinjoh Ruins, Frontier / Pokéathlon games,
  Safari rules; lge_st_anne and the gs_* songs not checked by ear; the regions after Johto (tools/pokemon/world_plan.json).
- Owner fixes (16 Dec 2026, staged owner_fixes): (1) Settings "Wild Pokémon target you" (Save.settings.wild_target, OFF by
  default): RtBattle.targets_trainer() gates the trainer aiming, the hurt edges and Dodge (Command style: hidden, inert).
  Test tools/pk_wild_target_test.gd. (2) Cameras: tools/lge_roofs.py also writes every top-level room's map.json "roof";
  pk_field `_cam_solid` (ground, blocked cell, roof grid past 1.2 m, both battle Pokémon) is used by `_cam_room` and by
  `_clear_spot` / `_clear_line`, which pick the talk / event camera's spot once per conversation (side, swing +-75, tilt
  22..65, closer). The indoor field camera tilts over furniture too. Play test 194 now watches the cameras (`_cam_watch`).
  (3) Partner riders: CharaBuddyShader = lit Col0Tex + shadow ColSdw0Tex switched by LightTblTex (row 0 r/g/b = shadow /
  mid / highlight weights over N.L); swsh_models puts ColSdw0Tex in the glTF emissive slot (factor 0) + extras lge.sdw and
  lge.lt (lit weight = b + 0.5 g, the half is OURS); PkMaterial.chara -> shader t2 / has_t2 / chara_lt. Eevee was cream.
- Scripted walks (walk_fix, 16 Dec 2026; owner: the rival walked through the stairwell / a bookshelf): `scripts/pk_path.gd`
  (PkPath.find / snap / line_open) = AStarGrid2D over the loaded walk grids (1 ground, 9 ice open), box cells on the finest
  grid's own lines, only floor joined to where you stand (`anchor`; a table's open middle or a fenced pen never counts), keeps
  CLEAR 0.35 m off walls where there's room (weighted cells + string-pulling that keeps the clearance), retries with a 4x box
  when the way round leaves the small one. A blocked start / end = the nearest open cell (stairs: the landing first).
  pk_field `walk_path` / `snap_spot` (+ uncut trees, boulders, rocks); used by PkEvents walk / player / leave, event cast spots
  (snapped when added) and trainers walking up to you. `tools/pk_walk_check.gd` checks every Kanto event walk (all branches):
  no step through a blocked cell, start <= 2 m off floor, end <= 2.5 m from its target (3.5 m for leave); run alone with
  tools/pk_walk_check_test.gd, play test step 199. Before: 64 of 74 walks went straight through something. lge_story `near()`
  now only picks cells joined to a door or in an open area >= 40 m2 (`joined`): Cerulean's 0475 spot was in a fenced pen.
- Battle spots (battle_spots, 17 Dec 2026; owner: your Pokémon appeared inside a wall / bookcase in Oak's lab): RtBattle
  `_open_spot(p, h)` asks the field's `battle_spot(p, room)` (pk_field: PkPath.snap_room = open floor joined to you with
  `room` m clear round it); used for both send-outs (`_clear_of_foe`: spots round you, 1.8 / 2.8 / 3.8 m, until one is >=
  1.2 m from the foe, again with the model's real size), `_unstick_foe` for wild / story Pokémon. Movement keeps a body
  radius off walls (`_free`, `_body_r` 0.15-0.3 m; centre only when already against a wall), `_slide` everywhere (mine,
  pilot, foe, co-op foe), rolls stop at walls, lunges stop where the floor ends (`_lunge_end`). A trainer on top of you
  sends out the way it faces; scene walkers stop 1.1 m short of you (PkEvents `_short_of_you`: the rival had walked onto
  the player, stacking both Pokémon on one spot). Trainer names are filled ({RIVAL}) in begin_trainer when the field has
  `_fill`. Play test: step 196 watches every story battle (`_battle_watch`: start on open floor + not stacked, every frame
  on floor, 4 s), step 200 = a trainer sample (Gyms, Centres' Master Trainers, routes); EV_ONLY / TR_ONLY / BW_DEBUG env.
- Scripted walks turn on the spot first and play walk / run at the pace moved (PkEvents `_turn_to`, `_moving_anim`);
  pk_field `scripted_walk` stops the field's idle from overriding the player's walk motion (the player slid).
- Lab scene (lab_scene, 17 Dec 2026): tools/lge_events.py 0030 / 0050 follow Let's Go's banks in order: 0030 outside (Pidgey,
  Oak walks up, "Wh-what's this?!", your partner appears (`poke`), caught (throw / click sounds: the catch mini-game isn't in),
  "fine performance", the ball pops ("What in the--?!"), it runs off ("Hey! Wait! Come back!") -> the lab); 0050 = 0040's
  lines (rival: three Poké Balls, "You caught it yourself?", "Take that Poké Ball") + "{PARTNER} became your Pokémon!" (the
  rider appears: `partner` step) + 0050 / 0055 (rival takes the other, Oak's "Even I've never seen such a thing!", Pokédex).
  Left out: 0040 doctor_03 (you try to leave), new_rival_04 / 05 (wrong ball), the nickname yes / no. The rider is hidden
  until ev_0050 (pk_field._partner_ride, PkEvents.run's end). Scene camera (pk_field `_scene_camera`, `_group_spot`): during
  an event one steady shot of you + the cast within 6 m (the speaker up to 14 m), re-picked only when the group moved 0.8 m;
  candidates tested with the real camera (unproject_position: every body, +-0.4 m wide, feet to head, inside the screen and
  above the talk box at 70 %), clear lines to each person (`_seg_clear`), scene rule in `_cam_solid` (roof grid; low cover
  under 1 m passes; a room's void outside its floor / walls is solid); trees thin out over the whole group (`_see_through`).
  The cast never steps out of the picture. Play test: SHOT_EVERY=1 saves /tmp/lge/beat_<event>_<page>.png.
- lab_scene2 published as 0.1.44 (17 Dec 2026). Scene camera now 28-40 degrees down, you + the speaker when the group won't
  fit, the shot showing most faces; trees vanish over a cast; a story battle's display goes when it ends. TODO next time the
  camera is touched (parent's note): beat 17 (after the lab battle) shows the black void outside the lab's floor in a corner;
  frame shots so the void stays out (e.g. test the screen corners' floor points against the walk / roof grids).
- Partner size + walking as your Pokémon (partner_walk, 17 Dec 2026; owner via parent): (1) the riding partner is drawn
  PARTNER_SCALE 1.7x (pk_field; OURS, from renders), the model grows about its own origin (the ride motion keeps that on the
  hero's point) and PARTNER_NUDGE grows with it (Pikachu now (0, 0, 0.06): forward onto the shoulder). Close-ups: scratchpad
  rider.gd pattern (camera round the hero's head, idle / walk). (2) `scripts/pk_out.gd` (PkOut, pk_field.out): the party
  ribbon's ▲ (tap the lead slot, F, pad left-stick press) sends the lead out; while out, pk_field.pos / heading ARE the
  Pokémon, so talk prompts, doors, wild Pokémon, trainers' sight and the camera work from it unchanged; the trainer model
  walks PkFollower's trail the other way (GAP 1.5 m, steps ASIDE 1.2 m to the camera's side once it stops). The partner
  hops off (the rider model's fi0250_bdoff01) and where it lands its standing Let's Go model (ModelCache "lge", loaded
  hidden ahead by `out.prepare()`) takes over, field_00 / 02 / 03; coming back the rider hops up from there (the rider
  model's own ground motions put Pikachu under the ground); another lead is the follower's PokemonModel (the follower code waits; its talk entry leaves f.people meanwhile). `out_back()` (pos = the trainer again)
  runs on talk, door (_go), menu, trainer spotting it, wild battle, trainer battle, technique, story scene (PkEvents.run),
  plus a per-frame guard (battle / busy / fade / cover / mount / scene); `_play` does nothing for the hero while out
  (PkOut uses `_play_hero`). No Ride / Sky Dash / Sea Skim prompts while out. Ribbon (field_party_hud.gd): the end marks are
  Z-A's arrow glyph turned to ◀ / ▶ and step the lead (Q / E, L / R as before; a lead change brings the Pokémon back
  first); the lead slot plays Z-A's "sent_out" while it's out. Wayfarer's sv_field has no toggle_out, so its ribbon is
  unchanged. Test: tools/pk_out_test.gd -- <report> [133|25] [<shots>] (29 checks); play test step 201 (200 -> 201 -> 196).
- Loading the offline copy (pkg_import, 21 Dec 2026; owner: "Load game files from a file" loaded nothing on 0.1.47). Read
  from Godot 4.5.1's Android code (scratchpad gd/: FilePicker.kt, MediaStoreData.kt, PermissionsUtil.java, StorageScope.kt):
  the picker turns a picked document into a path only for MediaStore ids / primary-storage ids (an SD card or a "raw:"
  Downloads id came back as nothing), a "*.pkg" filter becomes ONE MIME type (MimeTypeMap) the files may not carry, Android
  10 and older can't grant MANAGE_EXTERNAL_STORAGE (the old wait ran 2 min and failed), and import progress was only
  emitted when a byte count landed on a 32 MB boundary, so thousands of small files ran without a frame (ANR). Now
  PkTransfer: `storage_perm()` per API level (`sdk()` parses OS.get_version_alias "SDK N"; READ / WRITE_EXTERNAL_STORAGE on
  <= 29, now in the Android Pokemon preset), `ensure_storage` stops waiting 2 s after the app comes back without it,
  `storage_help()` says where to switch it on; `find_copy_all()` scans Download, /storage/emulated/0, every /storage/<vol>
  and getExternalFilesDirs' volumes (depth 4, skipping Android/ and hidden folders, a frame every 60 ms) for
  pokemon_game_partN[ (k)].pkg, picks the copy whose parts are together (else the newest part 1) and finds each part on its
  own; `copy_problem()` names what's missing; the picker (no filter) is only the fallback; `import_from(part1, parts)`
  checks free space first and `_breathe()` yields a frame + status at least every 60 ms. Test: tools/pk_transfer_test.gd
  `export <dir> <part MB>` then `find <report> <fresh> <user> <root>...` (scattered parts, renamed part, missing part 2,
  no part 1, nothing, picking any part, the import + progress gaps). Not run on a phone (no device here).
- partner_walk2 (21 Dec 2026, parent's review): the "teal shards" over the hedge were tree06_01 (FieldTreeShader01) drawn
  without its V flip, already fixed on main by a05c60a (0.1.45; pk_material's flip list), not the see-through dither. The
  "invisible" indoor Eevee was the rider model on the ground (fixed by the standing model). Framing while out (OURS):
  pk_field `cam_point()` = PkOut.cam_target() (0.3 of the way toward the trainer, at the Pokémon's height:
  0.6 x body_h + 0.35, 0.55..1.3 m), camera distance eased (`_out_k`) to ZOOM_OUT 0.82 outdoors / ZOOM_IN 0.9 indoors;
  once it stops the trainer stands ASIDE 0.9 m to the camera's side and ASIDE_BACK 0.7 m toward the camera.
  pk_out_test `both_in_view()` checks both are in the picture (outdoors / indoors standing).
- partner_walk3 (21 Dec 2026): Eevee walked-as in Mom's kitchen showed the floor seams across its body: not a fade, the room
  light's SHADOW of the floor landing on a small Pokémon's low body (gone with shadows off, gone with the floor hidden).
  swsh_base / swsh_layer `no_shadow` (directional lights only); PkOut `_shadows()` sets it on the body indoors, clears it
  outdoors and on back(). pk_out_test checks it indoors. Followers / wild Pokémon indoors are unchanged.

