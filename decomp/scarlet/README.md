# Pokémon Scarlet: what the code does (analysis, started 1 Dec 2026)

Derived tables only. The program itself (exefs `main`, game version 4.0.0, build id 421C5411B487EB4D) is never committed: it
is decrypted per session into /tmp/svx (steps in CLAUDE.md, "Scarlet's program decrypted").

## The two halves of Scarlet's code
1. **C++ engine and systems**: `main`, 52 MB of ARM64. Stripped: no function names. `tools/sv_code.py` recovers the structure:
   - `functions.tsv.gz`: all 178,465 functions (177,528 from the exception tables + 937 import stubs), size, recovered name,
     how many callers / callees, and the strings each one uses (assert text with the function and file name, log text, data
     file paths, setting names). Names: `Class::vfN` (virtual slot N of a class, from RTTI + vtables), `imp:...` (942 calls into
     Nintendo's SDK / middleware, named by their relocations), `Func@file` (64 functions whose asserts all name them).
   - `classes.tsv`: 2,936 C++ classes from RTTI (name, base classes, primary vtable, virtual function count).
   - `strings.tsv`: every string an instruction uses, and the functions that use it.
   Query live: `python3 tools/sv_code.py find <text> | func <addr|name> | callers | callees | class <text>`.
2. **Game logic in Lua**: Haxe compiled to Lua 5.4 bytecode in the romfs: `script/lua/bin/release/main/main.blua` (12.9 MB),
   `main_dynamic.blua` (5.3 MB), `dll_danbattle / dll_picnic / dll_stadium / dll_util`. Debug info stripped and identifiers
   obfuscated: classes / statics `C` / `S` + 16 hex digits = FNV-1a 64 with Game Freak's basis (0xCBF29CE484222645) of the name;
   fields / methods `f` / `c` + 8 hex digits (scheme not found yet). The C++ side exposes ~10,000 functions to the scripts under
   the same names (name -> function pairs in .data). Text constants are plain.
   - `lua_names.tsv` (hash, name): names recovered by hashing guesses. Prefixes in the scripts: C = class (full Haxe path,
     e.g. `main.battle.BattleManager`), E = enum, F = field, S = static / method. Dictionary: the program's strings, the
     scripts' own constants, their words, `get_` / `set_` forms, 2-word compounds, and package x word x word for classes
     (`tools/fnv_gf_crack.c`, a threaded prefix x suffix hasher).

## Decompiling everything (1 Dec 2026)
Outputs stay in /tmp/svx (the repo is public; they are game code). Re-make them each session:
- **Lua (all six scripts, 37,843 functions, all decompiled)**: unluac 1.2.3.569 (sourceforge, Sept 2025, Lua 5.4) at
  `~/tools/unluac/unluac.jar`, plus `tools/unluac/UnluacBatch.java` compiled into `~/tools/unluac/driver/`
  (`javac -cp ../unluac.jar UnluacBatch.java`): one JVM decompiles thousands of chunks. Then
  `python3 tools/sv_luasplit.py <x.blua> <x.lua>` splits the bytecode into one chunk per function (unluac aborts a whole file
  on one bad function; main.blua has three), each wrapped in a synthetic main that supplies `_ENV` and stands in for the
  parent's locals, so every function decompiles on its own (main.blua: 12 s). Three functions in main.blua hit an unluac
  bug (a jump read as a `break` outside any loop: NullPointerException in ControlFlowHandler.is_break_jmp);
  `tools/unluac/PatchBreak.java` (javassist 3.30.2 from Maven Central) adds the missing null check and writes a patched
  class: `javac -cp javassist.jar PatchBreak.java; java -cp javassist.jar:. PatchBreak unluac.jar out/`, then
  `zip` it into a copy of the jar and pass `--unluac <copy>` (its folder needs the `driver/` too). Then
  `python3 tools/sv_luanames.py decomp/scarlet/lua_names.tsv <x.lua> <named.lua>` labels every `-- @fn` section with the
  class and method its parent stores it under (`-- @fn 4822 [ok]  main_battle_BattleManager.IsBattle`) and swaps in every
  known name (about 22% of hashed identifiers so far). Locals are register names (L3_2, A0_2): debug info is stripped.
- **C++ (`main`, 178,465 functions)**: Ghidra 11.4.2 headless (`~/tools/ghidra`, JDK 21), raw AArch64 image (sv_code's
  relocated memory image, written with `bytes(m)`), no auto-analysis; `tools/ghidra/SvDecompileAll.java` makes every function
  from sv_code's list with its recovered name, labels strings (`s_...`) and vtables, splits .text / .rodata / .data, then
  decompiles on 4 threads into batches of 1,000 (`NNNNNN.c.gz`, each function under `// @ <address>`). About 1,800 functions
  a minute on 4 cores (~1.7 h for all). Command: `analyzeHeadless <proj> full -import main.bin -loader BinaryLoader
  -loader-baseAddr 0 -processor AARCH64:LE:64:v8A -noanalysis -scriptPath tools/ghidra -postScript SvDecompileAll.java
  funcs.tsv <outdir> 4` (funcs.tsv = address, size, name; labels.tsv and segs.txt (rodata and data starts, hex) beside
  it). The same for the other two code files, `sdk` (Nintendo SDK, 39,182 functions, mostly named from its exports) and
  `subsdk0` (13,595). Functions that time out at 60 s: `tools/ghidra/SvRetry.java <addresses> <out.c> <seconds>` on the
  existing project (`-process <name> -noanalysis -readOnly`).

## Next
- More names: 3-word compounds for classes, the 8,602 message tables' labels, flatbuffer schema field names; the 32-bit
  `f` / `c` scheme.
- Per-system reading (grass placement, BGM selection, encounters, ...) with the tool, like the Ultra Moon decomp.

## UI (started 1 Dec 2026, owner: "Everything Scarlet style, menus and everything ... decomp their menus")
Scarlet's menus are Nintendo ui2d: romfs `arc/applidata*.arc` packs (582: 497 layout archives, 48 `.truis` state machines,
37 `.truiv` views). Each archive is a SARC (`tools/sv_sarc.py`) of `blyt/*.bflyt` layouts (1920 x 1080), `anim/*.bflan`
animations, `timg/__Combined.bntx` textures, `fcpx/*.bfcpx` font packs and a shader archive. `tools/sv_bflyt.py` reads a
layout into its pane tree (pictures, text, windows, parts = nested layouts; materials incl. the v9 layout change);
`tools/sv_ui_render.py` draws it to a PNG to compare with the game (first: the X menu, xmenu_top_00 + xmenu_button_00,
correct structure; text still placeholder until the fonts and message lookups are done).
Next: fonts (bffnt), text ids -> message files, BFLAN animations, then a Godot importer (layout -> Control scene) and each
menu's logic from the Lua (e.g. the X menu classes) and the .truis state machines.
