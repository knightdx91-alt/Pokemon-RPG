#!/usr/bin/env python3
"""Nintendo bitmap fonts (BFFNT v4, Switch) -> a glyph sheet PNG + JSON, for Legends Z-A's DIN number fonts.

    python3 tools/za_bmpfont.py <font.bffnt> <out dir> <name>    -> <name>.png (sheet 0 .. n stacked), <name>.json

FFNT header 0x14; FINF: u8 type, u8 height, u8 width, u8 ascent, u16 line feed, u16 alter char index, default widths
(s8 left, u8 glyph width, u8 char width), u8 encoding, u32 TGLP, u32 CWDH, u32 CMAP (offsets point 8 bytes into a block).
TGLP: u8 cell w, u8 cell h, u8 sheet count, u8 max char width, u32 sheet size, u16 baseline, u16 format, u16 cols, u16 rows,
u16 sheet w, u16 sheet h, u32 sheet data offset (a BNTX holding every sheet). CWDH: u16 first, u16 last, u32 next, then per
glyph (s8 left, u8 glyph width, u8 char width). CMAP: u32 (v4: code begin, code end as u32), u16 method (0 direct, 1 table,
2 scan), u16 pad, u32 next, then the map. Linotype DIN shapes: the outputs are NOT committed (game/assets/fonts/).
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sv_bntx  # noqa: E402
from PIL import Image  # noqa: E402


def main(path, out, name):
    b = open(path, "rb").read()
    assert b[:4] == b"FFNT"
    f = b.find(b"FINF")
    ftype, height, width, ascent, lf, alt = struct.unpack_from("<BBBBHH", b, f + 8)
    dl, dgw, dcw, enc = struct.unpack_from("<bBBB", b, f + 16)
    tglp, cwdh, cmap = struct.unpack_from("<III", b, f + 20)
    t = tglp - 8
    cw, ch, nsheet, maxw, ssize, base, fmt, cols, rows, sw, sh, soff = struct.unpack_from("<BBBBIHHHHHHI", b, t + 8)
    bn = b[soff:]
    sheets = []
    for k in range(nsheet):
        try:
            nm, img, info = sv_bntx.read(bn, layer=k)
            img = sv_bntx.apply_channels(img, info.get("channels", ()))
        except Exception as e:  # noqa: BLE001
            print("sheet", k, e)
            break
        sheets.append(img.transpose(Image.FLIP_TOP_BOTTOM))   # font sheets are stored bottom row first
    widths = {}
    o = cwdh
    while o:
        first, last, nxt = struct.unpack_from("<HHI", b, o)
        for i in range(last - first + 1):
            widths[first + i] = list(struct.unpack_from("<bBB", b, o + 8 + 3 * i))
        o = nxt
    chars = {}
    o = cmap
    while o:
        cb, ce, method, _, nxt = struct.unpack_from("<IIHHI", b, o)
        q = o + 16
        if method == 0:
            ind, = struct.unpack_from("<H", b, q)
            for c in range(cb, ce + 1):
                chars[c] = ind + c - cb
        elif method == 1:
            for i, c in enumerate(range(cb, ce + 1)):
                ind, = struct.unpack_from("<H", b, q + 2 * i)
                if ind != 0xFFFF:
                    chars[c] = ind
        else:
            n, = struct.unpack_from("<I", b, q)
            for i in range(n):
                c, ind = struct.unpack_from("<IH", b, q + 4 + 8 * i)
                chars[c] = ind
        o = nxt
    os.makedirs(out, exist_ok=True)
    full = Image.new("RGBA", (sw, sh * max(1, len(sheets))))
    for k, s in enumerate(sheets):
        full.paste(s.crop((0, 0, sw, sh)), (0, sh * k))
    full.save(os.path.join(out, name + ".png"))
    per = cols * rows
    glyphs = {}
    for c, ind in chars.items():
        w = widths.get(ind, [dl, dgw, dcw])
        sheet, cell = divmod(ind, per)
        glyphs[str(c)] = [ (cell % cols) * (cw + 1) + 1, sheet * sh + (cell // cols) * (ch + 1) + 1, w[0], w[1], w[2]]
    json.dump({"height": height, "ascent": ascent, "baseline": base, "cell": [cw, ch], "line": lf, "glyphs": glyphs},
              open(os.path.join(out, name + ".json"), "w"), separators=(",", ":"))
    print(name, len(glyphs), "glyphs", len(sheets), "sheets", fmt)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
