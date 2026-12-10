# Menus and controls audit (10 Dec 2026)

Owner's ask: "evaluate the menus and controls". This is findings only: no game code was changed.

## How it was done

- Godot 4.5.1, Vulkan Mobile renderer on a software driver (lavapipe) under xvfb, at the two Fold sizes:
  **closed 2520 x 1080** and **open 2176 x 1812**, landscape. Fonts and UI art are the ones shipped in the 0.4.118 APK.
- Menus were rendered from `main` (0.4.119 in progress; the menu scripts are the same as 0.4.118). The open world, battle and
  intro were run from the released commit `a949722` (main needs models that are not in the bucket yet).
- Input was simulated, not read from code: screen touches (each tap sent with Android's emulated mouse copy, as on the
  phone), drags, a second finger, keyboard, and gamepad button / stick events. Where a result comes from reading code it
  says so.
- Sizes in millimetres assume about 422 px per inch on the cover screen and about 370 on the inner screen. "Too small"
  means under about 9 mm.
- Harness scripts are not in the repo (they live outside it and poke at private members); the pictures and logs are in the
  private bucket.

**Pictures:** private bucket `wayfarers-private`, prefix `wayfarer/audit/menus_controls/`
(`python3 tools/r2_private.py down wayfarer/audit/menus_controls <folder>`).
`sheets/` = one contact sheet per area, `shots/` = every full-size picture, `logs/` = the test logs with the measured sizes.
Picture names below are files in `shots/` (prefix `closed_` or `open_`).

## What a software renderer cannot tell you (check on the phone)

- Colours, contrast and the backdrop behind full-screen pages (see B13: it differed between the first and later opens here).
- Whether the phone keyboard covers the name card (its OK button sits at 48-66 % of the screen height).
- Real thumb reach, the punch-hole / rounded corners (Menu sits 76 px from the top-right corner on the cover screen),
  frame rate, sound.
- Two-finger behaviour was tested with Godot's own touch-to-mouse emulation switched on, which is what Android uses; it
  should match the phone but is worth one minute of checking while flying (B12).

## Top 10, in priority order

1. **B1** Bottom-bar words trigger the action of the word to their right (Help & Settings saves, Save Progress closes the menu, Favorite leaves the bag, Buy quits the shop).
2. **B8** Controller: A and B are not bound to confirm / cancel, so menus, dialogue, the title list and Dodge do not answer them.
3. **B2** No touch scrolling anywhere: shop items 8+, bag items 8+ and Pokédex numbers 36+ cannot be reached by touch.
4. **B12** While the stick is held, a second finger cannot press Rise / Dive / Dash / Land / Menu or any prompt (flying up or down while steering is impossible).
5. **B6** Main menu party row: tapping a Pokémon opens the one to its left.
6. **B3 + B4** Bag: pocket icons cannot be tapped (the tap closes the bag); after visiting a small pocket, lower rows stop working and also close the bag.
7. **B7** Partner choice in the intro: swiping does nothing, so only one of each three Pokémon can be seen by touch.
8. **B9-B11** Controller: no camera stick, holding B to run opens the menu, and there is no way to use moves, switch or throw a ball in battle.
9. **B13** The backdrop of full-screen pages is different the first time a menu is opened (dark, Settings labels invisible) and afterwards (bright, streaky, rows washed out).
10. **C1** On the cover screen almost every touch target is 4-6 mm (chips, Menu, prompts, pop-up rows, tabs, party icons).

Counts: **broken 15, confusing 18, cosmetic 11.**

---

## Broken

Each item: where, picture, what was seen, fix and size (S = under an hour, M = half a day, L = more).

### B1. Guide-bar words fire the neighbour's action — every Z-A page with two or more guides
- Pictures: `closed_probe_bar_after_tap_help`, `closed_main_01_top`; log lines "BAR tap on word".
- Tested at both sizes by tapping the middle of each word: Outfit & Looks opened Help & Settings; Help & Settings
  **saved the game**; Save Progress **closed the menu**; only Close did what it says. Same on the Pokédex entry page
  (Habitat went Back) and by the same geometry on the bag (Favorite / Back) and the shop (Bulk Buy / Buy / Quit; Confirm /
  Deselect / Add to List / Quit).
- Cause seen in the measurements: each guide's touch area is a 540 px box centred on where its word *starts*, the boxes
  overlap, and the rightmost one wins.
- Fix: make the touch area the word itself plus padding (or pick the guide whose word centre is nearest the tap). S.

### B2. Lists cannot be scrolled by touch — shop, bag, Pokédex, move list
- Pictures: `closed_probe_scroll_shop`; log lines "SHOP" and "DEX".
- A shop with 11 items: a swipe did nothing (it opened the count box), taps on the bottom row never scrolled; only the Down
  key did. The Pokédex stayed on page 1 after swipes and taps, so numbers 36-151 are out of reach. Bag pockets with more
  than 7 items (Medicines has 27 kinds) behave the same.
- Fix: drag-to-scroll on list pages (the map page already receives drags) and tappable page arrows on the Pokédex. M.

### B3. Bag pocket icons are not tappable, and the tap closes the bag
- Pictures: sheet `bag_closed` (last cell: the tap on a pocket icon has closed the bag); logs "pocket tab ... tappable".
- The touch area of each pocket icon works out to a negative height at both sizes, so it never matches; the tap then counts
  as "tapped away" and leaves the bag. The small L / R marks beside the pockets do work (4.8 mm).
- Fix: use the icon's drawn rectangle. S.

### B4. Bag rows stop responding after visiting a smaller pocket
- Picture: `closed_probe_bag4`; log lines "BAG4".
- Medicines -> (R mark) Poké Balls with 3 items -> (L mark) back to Medicines: rows 4-7 are drawn but have no touch area any
  more; tapping one closes the bag.
- Fix: restore every row's touch area when a pocket is filled. S.

### B5. Boxes: the status panel breaks for a Pokémon holding an item
- Pictures: `closed_box_04_lift_party0`, `closed_box_05_after_cancel`.
- Selecting Pikachu (holding an Oran Berry) raised a script error; the panel kept the previous Pokémon's nature and moves
  under Pikachu's name and said Held Item "None".
- Fix: the held item is a number, the panel treats it as text. S.

### B6. Main menu: tapping a party Pokémon opens the one to its left
- Log lines "tap on drawn icon of slot" (both sizes).
- Taps on the drawn icons of slots 2-6 opened the summary of slots 1-5; slot 1 is right. The six touch areas are 408 px
  wide on a 162 px pitch, so they overlap and the first match wins. The same pop-up then swaps / heals the wrong Pokémon.
- Fix: use each slot's own drawn rectangle. S.

### B7. Intro: the partner carousel does not answer swipes
- Pictures: `closed_intro_19_menu`, `closed_intro_20_carousel_swiped`; log lines "CAROUSEL".
- Three 350 px swipes at different places left the index at 1 of 3; the Right key moved it. The choice pop-up takes every
  press as "tapped outside" before the carousel sees it. By touch you can only choose the first Pokémon or ask for three others.
- Fix: let that pop-up ignore presses outside its rows while the carousel is up, and add two arrow buttons. S-M.

### B8. Controller: A and B do nothing where the game listens for "accept" / "cancel"
- Checked against the engine's own input map in this project: accept = Enter / Space, cancel = Escape, no gamepad buttons.
- Seen in tests: on the title, B did not go back; in the menu, the d-pad moved the cursor to Satchel but A did not open
  it (`closed_pad_04_bag_with_pad`); in battle B did not dodge. By the same rule (read in code, not each exercised): dialogue
  cannot be advanced with A, choice pop-ups cannot be confirmed, the name card has no controller path at all.
- Fix: add pad A to accept and pad B to cancel in the project's input map. S. Then re-test B, because the field also
  treats B as "open the menu" (B10).

### B9. Controller: the right stick does not turn the camera
- Log "PAD right stick": yaw and pitch unchanged after 1.5 s, walking or standing. Nothing reads the stick.
- Fix: read the right stick in the field's camera code, with the Settings sensitivity / invert. S.

### B10. Controller: holding B to run opens the menu
- Picture `closed_pad_02_hold_B`. B is both "run while held" and "back = open the menu"; a full stick push does not run.
- Fix: run on full tilt (or on a shoulder button) and stop B opening the menu on the field. S.

### B11. Controller: no battle actions
- Log "PAD button ... in battle": A and Y toggle the two chips; d-pad, shoulders and the face buttons never queue a move,
  switch Pokémon or throw a ball. Battles can only be fought by touch.
- Fix: Z-A's own mapping (hold a trigger + face button for the four moves, d-pad for the ball, etc.). M.

### B12. A second finger cannot press chips while the stick is held
- Log lines "HOLD" (touch-to-mouse emulation on, as on Android).
- One finger on Rise climbed 8 m. With the stick held, a second finger on Rise did nothing (the flight went 38 m level); the
  same for Dash and for the Menu button. Chips, Menu and the floating prompts are ordinary buttons, and buttons only hear the
  first finger.
- Effect: you cannot climb, dive or dash while steering; you must stop to press Menu, Talk, Enter, Lock on.
- Fix: hit-test chips, Menu and prompts from the raw touches inside the touch-controls script (any finger). M.

### B13. Full-screen pages get a different backdrop on the first open and on later opens
- Pictures: `closed_probe_reopen_settings_0` (first: dark; row labels and the explanation line are near-invisible) and
  `closed_probe_reopen_settings_1` (second: bright picture in horizontal bands, readable labels, washed tabs);
  `closed_shop_07_sell`, `closed_probe_reopen_status_0/1`.
- This is probably the "streaks" the owner reported in the satchel. Software renderer: confirm on the phone which of the
  two he sees. Either way the Settings page is unreadable in one of the two states.
- Fix: find why the shared backdrop starts in a different state the second time (state kept between instances is the
  likely cause), then check the blurred capture is not stretched into bands. M.

### B14. Pokédex: coming back from an entry leaves its model on the list and drops the backdrop
- Pictures: `closed_probe_dex_after_Habitat2`, `closed_dex_07_page2` (Golbat's name over Charizard's model plus Golbat's wings).
- Fix: clear the model holder and re-show the backdrop when the entry page closes. S-M.

### B15. Intro name card is unreadable
- Pictures: `closed_intro_24_name`, `closed_intro_25_name_typed`.
- The card has no backing: the typed name is white on the lab's white floor, the hint is tiny red text, only the OK bar is clear.
- Fix: keep the card's own panel (or a dark plate) behind the heading and the name. S.

### Also seen twice, not confirmed as a game fault
- The engine crashed (signal 11, no game frame in the trace) a moment after a pocket-icon tap had closed the bag. It may
  be the test harness touching a freed page. Worth watching for on the phone after B3 / B4 are fixed.

---

## Confusing

### C1. Touch targets on the cover screen are 4-6 mm
Measured heights (cover / inner screen):

| Target | Cover | Inner |
|---|---|---|
| Field chips (Fly, Throw ball, Lock on ...) and Menu | 4.6 mm | 8.8 mm |
| Floating prompt (Enter, Leave, Talk) | 5.3 mm | about 10 mm |
| Pop-up choice rows (all Yes / No, party pop-up, sort, intro answers) | 4.7 mm | 6.1 mm |
| Main menu buttons / title rows | 6.9 mm | 8.9 mm |
| Bag rows / shop rows | 5.8 / 5.1 mm | 7.5 / 6.5 mm |
| Settings rows / tabs | 4.3 / 3.6 mm | 5.5 / 4.7 mm |
| Summary tabs / party icons | 4.5 / 4.3 mm | about 5.5 mm |
| Pokédex cards | 6.6 x 9.0 mm | 8.6 x 11.7 mm |
| Move screen slots | 4.0 mm | 5.1 mm |
| Battle: party icons, ball arrows | 4.2 mm | 8.2 mm |
| Battle: moves | 4.8-7.8 mm | 9.6-15 mm |
| Party-panel guides (Auto Heal, Swap, Swap Held Items) | 2.5 mm | about 3 mm |
| Shop count arrows (one area, top half +1, bottom half -1) | about 2.4 mm each | about 3 mm |

Fix: a minimum scale for chips, prompts and pop-up rows on short screens (about 1.6x on the cover screen), and padded
touch areas for tabs and small icons. M.

### C2. On the open Fold the menus use two thirds of the screen
- Pictures: sheet `main_boxes_open`. Every page is the 16:9 layout fitted to the width: 294 px bands above and below show
  the field, and everything is only 1.13x the cover-screen pixel size on a much bigger screen. Taps in the bands close the menu.
- Fix: a per-page fit for near-square screens (scale by height and re-anchor the left and right panels). L.

### C3. A tap away from the buttons means Back, or closes the whole menu
- Seen on the main menu, bag, Trainer Card, lists; the Summary page ignores stray taps. Combined with C1 a near miss
  leaves the page. Fix: close only from the Back / Close guide (or only on taps outside the layout). S.

### C4. Update pop-up
- `closed_title_02_update`: "Later" is cut by the bottom edge on the cover screen. A tap anywhere outside the two rows
  counts as Later, so the update is easy to dismiss by accident. Fix: clamp the pop-up, require a row. S.

### C5. The Map page cannot be opened from the menu
- The main menu has Boxes, Satchel, Pokédex; the bar has Outfit & Looks, Help & Settings, Save Progress, Close. The map
  only appears through "Fly to..." while flying. Fix: add it to the buttons or the bar. S.

### C6. Title list
- `closed_title_06_list_save`, `closed_title_07_newgame_confirm`: with a save the list shows Continue, New Game and the
  developer entry "Kanto (open world)" (the fourth, "Test areas", is silently dropped: three rows only). "Start over (your
  save is replaced when you save)" is shrunk to unreadable. Fix: hide developer entries in release, shorten the line. S.

### C7. Battle chips swap places when tapped
- `closed_battle_01_start` vs `closed_battle_04_hud_all`: Lock on / Move trainer change order (and their A / Y marks) each
  time one is pressed. Fix: keep a fixed order. S.

### C8. Button marks are inconsistent
- Chips, Dodge and the bag's L / R / minus show controller marks on a phone with no controller, while the guide bars hide
  them. With a controller the Menu chip disappears and nothing says X opens the menu. Fix: one rule for all. S.

### C9. Party guides stay up after leaving the party panel
- `closed_main_05_party_popup`, `open_main_06_party_popup_slot5`: Auto Heal / Swap / Swap Held Items remain and overlap the money. S.

### C10. Pop-ups near the right edge are cut off
- `closed_settings_05_leave_prompt`, `closed_moves_02_confirm`, `closed_dex_06_sort` ("Sort by weight (heav"),
  `closed_misc_03_speech_choice`. Fix: clamp the pop-up inside the layout and let long rows shrink. S.

### C11. Shop count and buying
- Only +1 / -1 by touch on a tiny arrow (no tens); tapping a focused row twice buys one at once with no confirmation.
  Fix: bigger - / + buttons with hold-to-repeat. S-M.

### C12. Settings that do nothing (read in code, not exercised)
- Always Run, Button Hints, Vertical Camera Controls, Camera Sensitivity and Pokémon Cries are stored but nothing reads
  them; Text Speed is only read by the intro. Fix: wire them or hide them. S each.

### C13. The camera swings behind you while you hold the stick sideways
- Log "CAMERA: 3 s after letting go": 109 degrees in 3 s. Because the stick is camera-relative, walking sideways turns
  into a curve. It is Z-A's rule, but worth a feel test on the phone; a Settings switch would be cheap. S.

### C14. During dialogue the prompts and chips stay on screen, and the Leave prompt covers the text
- `closed_world_02_inside`, `closed_world_04_speech`: the floating "Leave" prompt is drawn on top of the speech window's
  words; Menu and the other chips also stay up though they do nothing while the box is open. The 13-page morning news
  cannot be skipped.
- Fix: hide prompts and chips while the speech box is open. S.

### C15. Summary page shows no current HP or status
- `closed_status_01_info_pikachu`, `closed_status_04_mon2_info`: a paralysed Pikachu and a fainted Blastoise look healthy;
  variable-power moves show Power "1". S.

### C16. Thumb reach on the open Fold
- Menu is in the top-right corner and the battle chips (Lock on, Move trainer) in the top-left, roughly 105 mm above the
  bottom edge. The battle party row sits in the bottom-left, where the stick thumb lands: a stick touch that starts on a
  party icon would switch Pokémon (suspected from the code order, not tested).
- Fix: move Menu and the battle chips to mid-height at the edges on tall screens. S-M.

### C17. Pop-ups with more than eight options drop the rest without a sign
- `closed_misc_04_ctx_10_items` (ten given, eight shown). S.

### C18. "Where to?" lists reuse the shop layout
- `closed_misc_01_list`: an empty detail box repeats the choice, long place names shrink to tiny text. S.

---

## Cosmetic

- **K1** Boxes: "Current Party" is drawn across the party icons; the cursor sits on "Box 1"; the stats chart is empty (`closed_box_01_open`).
- **K2** Battle: the move-name banner is printed over the foe's name (`closed_battle_01_start`); on the open Fold the left move
  label runs into the ball picker and log rows cross the foe plate (`open_battle_05_switched`, `open_battle_04_hud_all`).
- **K3** Battle: a grey square appears beside the ball after changing ball (`closed_battle_06_ball_thrown`); the strip under the party row is cut by the bottom edge.
- **K4** Trainer Card is bare: empty header, red money line, no backing (`closed_card_01_card`).
- **K5** Pokédex entry: a row of stray glyphs top right (`closed_dex_03_detail`).
- **K6** Loading band: white text on a pale picture (`closed_misc_05_loading`).
- **K7** Text: "You sold a Ultra Ball"; TM description "N/A".
- **K8** Intro: during choices the camera sits inside a blue machine that fills the right quarter (`closed_intro_12_menu`).
- **K9** Fly map: markers at the right edge are cut; town names are small (`closed_map_03_fly`).
- **K10** Summary: the model takes a few seconds; the placeholder is fine, a spinner would read better.
- **K11** The field speech window's "more" cursor draws as a dark square; the intro's is the proper arrow (`closed_world_02_inside`).

---

## Good, leave alone

- The Z-A look itself: main menu, satchel, boxes, summary, Pokédex entry, shop, move screen and the speech window are clean and read as one game.
- The floating stick: appears under the thumb, 10 % dead zone works, follows a drifting thumb, run at the rim.
- Camera drag with a second finger while walking; stick touches and camera touches never get mixed up.
- Doors: walking in and out works, and so do the Enter / Leave prompts (one tap each).
- Controls disappear under every full-screen menu; the update pop-up blocks the title; Android's emulated mouse copy never caused a double action.
- Menu button / Android Back opens and closes the menu; the battle stops while the menu is open.
- Party pop-up, swap lift / release, bag sort, shop bulk list, fly-to map, flying take-off and landing all work with one finger.
- Battle: tapping a move, switching, throwing a ball, Dodge (a big target) and the trainer / Pokémon switch all work by touch.
- The intro can be played from first line to the bedroom by touch alone (apart from B7 and B15).
- Keyboard navigation (wrap, hold-to-repeat, edge sounds) behaves as designed.

## Suggested order of work

1. One short pass on touch areas: B1, B3, B4, B6 (all small, all "wrong rectangle").
2. Scrolling by touch (B2) and the carousel (B7).
3. Controller basics: B8, B9, B10, then B11.
4. Multi-touch chips (B12), then the size floor on the cover screen (C1).
5. Backdrop (B13) and the Pokédex leftovers (B14), name card (B15), boxes panel (B5).
6. The confusing list, starting with C3, C5, C7, C10.
