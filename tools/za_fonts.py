#!/usr/bin/env python3
"""Legends Z-A's UI fonts for the Z-A menus (romfs ui/font/bin/*.bfotf, the same XOR-wrapped OpenType as Scarlet's).

    python3 tools/za_fonts.py <z-a romfs> <game dir>   -> game/assets/fonts/za_univers_cond.otf, za_univers_boldcond.otf,
                                                          za_or_font_eng.otf

Z-A's English "system" fonts (ui/font/bin/system*_efigs.bfcpx) stack or_font_eng (its own symbols) over Univers Next Pro
Bold Condensed / Condensed, with Rodin as the fallback. Linotype's and Game Freak's typefaces: NOT committed
(game/assets/fonts/ is in .gitignore); run this before a build.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sv_trinity import Romfs  # noqa: E402

KEY = 0x06186249
FILES = {"UniversNextPro-Cond": "za_univers_cond", "UniversNextPro-BoldCond": "za_univers_boldcond",
         "or_font_eng": "za_or_font_eng"}


def main(romfs, game):
    rf = Romfs(romfs)
    out = os.path.join(game, "assets/fonts")
    os.makedirs(out, exist_ok=True)
    for src, dst in FILES.items():
        d = rf.file("ui/font/bin/%s.bfotf" % src)
        w = struct.unpack_from("<%dI" % (len(d) // 4), d[:len(d) // 4 * 4])
        dec = struct.pack("<%dI" % len(w), *[x ^ KEY for x in w])
        body = dec[8:8 + struct.unpack_from("<I", dec, 4)[0]]
        assert body[:4] in (b"OTTO", b"\0\1\0\0"), (src, body[:4])
        open(os.path.join(out, dst + ".otf"), "wb").write(body)
        print(dst, len(body))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
