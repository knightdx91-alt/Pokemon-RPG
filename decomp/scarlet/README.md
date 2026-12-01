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
   - `lua_names.tsv`: 431 of 12,745 64-bit names recovered so far from a first dictionary (program strings + script constants).

## Next
- A Lua 5.4 bytecode decompiler pass over main.blua (structure survives stripping), with recovered names substituted.
- Bigger dictionaries for the name hashes (the 8,602 message tables' labels, flatbuffer schema field names, camelCase
  compounds of known words), and the 32-bit field hash scheme.
- Per-system reading (grass placement, BGM selection, encounters, ...) with the tool, like the Ultra Moon decomp.
