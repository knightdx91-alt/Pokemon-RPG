#!/usr/bin/env python3
"""Ultra Moon box / party icons (romfs a/0/6/2) -> one atlas by national dex number.

    python3 tools/usum_icons.py <ultra moon root: exefs/.code + unpacked/> <out.png> [<out.json>]

The icon files are BFLIM textures, 64 x 32, RGBA5551 (format 7), 8x8 Morton tiles; footer byte imag+0x0F = 4 means the
image is stored rotated (decode as 32 x 64, then turn 90 degrees anticlockwise), otherwise it is stored bottom row first.

Which file belongs to which Pokemon is NOT the file order (duplicates, Alolan forms first, Unown has 46 files): the game
looks it up in a table read by app::tool::PokeIcon::GetResourceIndex (static .code, sub_20c88c). Table at VA 0x5bdd50
(file offset VA - 0x100000; the read-only segment starts at VA 0x5ba000 = file 0x4ba000), 16 bytes per species
(0 = egg, up to 807):
    u16 icon, u16 female icon, u32 form table VA, u32 female form table VA, u16 form count, u16 female form count
A form table is one u16 icon index per form. The egg icon is index 0; the code returns 0x481 for out-of-range species.

Output: atlas cells 64 x 32 in dex order, 32 per row (cell n-1 = dex n), the base (male) icon; JSON with every species'
icon, female icon and form icons (file indexes), so forms can be added later.
"""
import json, os, struct, sys
from PIL import Image

TABLE_VA = 0x5bdd50
CODE_BASE = 0x100000
COLS = 32


def morton(i):
    x = y = 0
    for b in range(3):
        x |= ((i >> (2 * b)) & 1) << b
        y |= ((i >> (2 * b + 1)) & 1) << b
    return x, y


def decode(b):
    f = len(b) - 0x28              # FLIM footer
    w, h = struct.unpack_from('<HH', b, f + 0x1c)
    fmt, rot = b[f + 0x22], b[f + 0x23] == 4
    if fmt != 7:
        raise ValueError('format %d' % fmt)
    if rot:
        w, h = h, w
    im = Image.new('RGBA', (w, h))
    px = im.load()
    p = 0
    for ty in range(0, h, 8):
        for tx in range(0, w, 8):
            for i in range(64):
                v = struct.unpack_from('<H', b, p)[0]
                p += 2
                x, y = morton(i)
                px[tx + x, ty + y] = (((v >> 11) & 31) * 255 // 31, ((v >> 6) & 31) * 255 // 31,
                                      ((v >> 1) & 31) * 255 // 31, 255 * (v & 1))
    return im.transpose(Image.ROTATE_90) if rot else im.transpose(Image.FLIP_TOP_BOTTOM)


def table(code):
    def u16s(va, n):
        return list(struct.unpack_from('<%dH' % n, code, va - CODE_BASE)) if va and n else []
    out = {}
    for s in range(0, 808):
        ic, fem, fva, ffva, fn, ffn = struct.unpack_from('<HHIIHH', code, TABLE_VA - CODE_BASE + 16 * s)
        out[s] = {'icon': ic, 'female': fem, 'forms': u16s(fva, fn), 'female_forms': u16s(ffva, ffn)}
    return out


def main():
    root, out_png = sys.argv[1], sys.argv[2]
    t = table(open(os.path.join(root, 'exefs/.code'), 'rb').read())
    d = os.path.join(root, 'unpacked/a/0/6/2')
    rows = (807 + COLS - 1) // COLS
    atlas = Image.new('RGBA', (COLS * 64, rows * 32))
    for s in range(1, 808):
        im = decode(open(os.path.join(d, '%04d.bin' % t[s]['icon']), 'rb').read())
        atlas.paste(im, (((s - 1) % COLS) * 64, ((s - 1) // COLS) * 32))
    atlas.save(out_png, optimize=True)
    if len(sys.argv) > 3:
        json.dump({str(k): v for k, v in t.items()}, open(sys.argv[3], 'w'), separators=(',', ':'))
    print('807 icons ->', out_png)


if __name__ == '__main__':
    main()
