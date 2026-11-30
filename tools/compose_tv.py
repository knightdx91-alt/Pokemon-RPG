#!/usr/bin/env python3
"""
Platinum's TV comment screen at the end of Prof. Rowan's intro (src/applications/rowan_intro/tv_app.c), rebuilt from
the decomp.

Sources: res/prebuilt/demo/intro/intro_tv.narc. RowanIntroTv_InitGraphics:
  - BG main 0: tiles 1, tilemap 4 (the TV's bezel, on top);
  - BG main 1: tiles 2, tilemap 5 (the scanlines), blended over BG2 + BG3 at 4/16 + 12/16, scrolled down by
    (frame * 4) >> 4 pixels (RowanIntroTv_ShiftCrtOverlay);
  - BG main 2: the text window (whole screen, colour 0), FONT_SYSTEM TEXT_COLOR(15, 2, 0) = font palette colours 15 /
    2, centred: x = (256 - widest line) / 2, y = (192 - lines * 16) / 2;
  - BG main 3: 256 colours, tiles 8, tilemap 7 (Sandgem Town);
  - palettes: member 6 at 0, member 9 entries 32-255 over it, the font palette at bank 1, then BlendPalettes(banks
    2-15, 7/16 towards black) in 5-bit colour.
Outputs in <out_dir>: tv_bg.png (BG3), tv_text.png (BG2, shown once the fade-in is done), tv_crt.png (BG1, 256x256, transparent where colour 0),
tv_frame.png (BG0).

Usage: python3 tools/compose_tv.py <pokeplatinum_repo> <out_dir>
"""
import json, os, struct, sys
from PIL import Image
sys.path.insert(0, os.path.dirname(__file__))
from nitro2d import narc_files, ncgr, nclr, nscr, render


def raw_pal(d):
    import nitro2d
    b = nitro2d.block(d, b'TTLP')
    _, _, sz, _ = struct.unpack_from('<IIII', b, 0)
    raw = b[0x10:0x10 + sz]
    return [struct.unpack_from('<H', raw, i)[0] for i in range(0, len(raw), 2)]


def to8(c):
    return ((c & 31) * 255 // 31, ((c >> 5) & 31) * 255 // 31, ((c >> 10) & 31) * 255 // 31)


def main():
    repo, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    F = narc_files(os.path.join(repo, 'res/prebuilt/demo/intro/intro_tv.narc'))
    pal5 = raw_pal(F[6])[:256]
    pal5 += [0] * (256 - len(pal5))
    p9 = raw_pal(F[9])
    pal5[32:256] = p9[32:256]
    fpal = Image.open(os.path.join(repo, 'res/fonts/font_special_chars.png')).getpalette()[:48]
    font_cols = [tuple(fpal[i * 3:i * 3 + 3]) for i in range(16)]
    for i in range(32, 256):   # BlendPalettes(.., 0xFFFC, 7, black): c += (0 - c) * 7 >> 4, per 5-bit channel
        c = pal5[i]
        ch = [(c >> s) & 31 for s in (0, 5, 10)]
        ch = [v + ((0 - v) * 7 >> 4) for v in ch]
        pal5[i] = ch[0] | ch[1] << 5 | ch[2] << 10
    pal = [to8(c) for c in pal5]
    crop = (0, 0, 256, 192)
    t8, _ = ncgr(F[8])
    bg = render(t8, pal, nscr(F[7]), transparent=False, bpp8=True).crop(crop)
    # The text (BG2), drawn as Text_AddPrinterWithParamsAndColor does with FONT_SYSTEM.
    msg = ''.join(json.load(open(os.path.join(repo, 'res/text/rowan_intro_tv_app.json')))['messages'][0]['en_US'])
    lines = msg.split('\n')
    font = Image.open(os.path.join(repo, 'res/fonts/font_system.png')).load()
    widths = json.load(open(os.path.join(repo, 'res/fonts/font_system.json')))['glyphWidths']
    cmap = {}
    for line in open(os.path.join(repo, 'tools/msgenc/charmap.txt'), encoding='utf-8'):
        line = line.split('//')[0].rstrip('\n')
        if '=' in line and not line.startswith((' ', '\t')):
            code, ch = line.split('=', 1)
            if len(ch) == 1 and ch not in cmap:
                cmap[ch] = int(code, 16)
    width = lambda l: sum(widths[cmap[c] - 1] for c in l)
    x0 = (256 - max(width(l) for l in lines)) // 2
    y = (192 - len(lines) * 16) // 2
    bg.save(os.path.join(out, 'tv_bg.png'))
    text = Image.new('RGBA', (256, 192), (0, 0, 0, 0))
    p = text.load()
    for l in lines:
        x = x0
        for c in l:
            code = cmap[c]; w = widths[code - 1]
            gx = ((code - 1) % 16) * 16; gy = ((code - 1) // 16) * 16
            for yy in range(16):
                for xx in range(w):
                    v = font[gx + xx, gy + yy]
                    if v in (1, 2):
                        p[x + xx, y + yy] = font_cols[15 if v == 1 else 2] + (255,)
            x += w
        y += 16
    text.save(os.path.join(out, 'tv_text.png'))
    t1, _ = ncgr(F[1]); t2, _ = ncgr(F[2])
    render(t2, pal, nscr(F[5])).save(os.path.join(out, 'tv_crt.png'))
    render(t1, pal, nscr(F[4])).crop(crop).save(os.path.join(out, 'tv_frame.png'))
    print('tv graphics ->', out)


if __name__ == '__main__':
    main()
