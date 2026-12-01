#!/usr/bin/env python3
"""Scarlet's UI font (FOT-Rodin NTLG Pro, weights DB and B) for the Scarlet-style menus.

    python3 tools/sv_fonts.py <scarlet romfs> <game dir>      -> game/assets/fonts/rodin_db.otf, rodin_b.otf

The romfs keeps them as .bfotf (arc/applifontbinFOT-RodinNTLGPro-*.bfotf.trpak): Nintendo's font wrapper, every 32-bit
word XOR 0x06186249; the first word then reads 0x18029A7F, the second the size, and the OpenType ("OTTO") data follows.
Fontworks' typeface: the files are NOT committed (game/assets/fonts/ is in .gitignore); run this before a build. Without
them the game falls back to Godot's default font.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sv_trinity import Romfs  # noqa: E402

KEY = 0x06186249


def main(romfs, game):
    rf = Romfs(romfs)
    out = os.path.join(game, "assets/fonts")
    os.makedirs(out, exist_ok=True)
    for weight in ("DB", "B"):
        i = rf.names.index("arc/applifontbinFOT-RodinNTLGPro-%s.bfotf.trpak" % weight)
        d = list(rf.pack(i).values())[0]
        w = struct.unpack_from("<%dI" % (len(d) // 4), d)
        dec = struct.pack("<%dI" % len(w), *[x ^ KEY for x in w])
        assert struct.unpack_from("<I", dec, 0)[0] == 0x18029A7F and dec[8:12] == b"OTTO"
        open(os.path.join(out, "rodin_%s.otf" % weight.lower()), "wb").write(dec[8:])
        print("rodin_%s.otf" % weight.lower(), len(dec) - 8)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
