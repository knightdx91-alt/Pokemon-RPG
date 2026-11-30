#!/usr/bin/env python3
"""
Platinum's naming screen (src/applications/naming_screen.c), rebuilt from the decomp for the game.

Sources (pret/pokeplatinum res/graphics/naming_screen/): naming_screen_main_tiles.png + naming_screen.pal (BG banks
0-2), naming_screen_bg.NSCR (BG main 2: the name bar and backdrop), naming_screen_chars_bg_0..3.NSCR (the letter sheets,
256x112, one per page: 0 UPPER, 1 lower, 2 Others, 3 numbers), sprites (naming_screen_sprites*.{png,pal,json}).

Each page = its sheet with the keyboard window (tile (2,1), 26x12, palette 1) drawn over it as
NamingScreen_InitializeCharsGraphics does: filled with the page colour (sCharsBgColor: 4, 7, 13, 10), the checkerboard
of 16x19 cells in sCharsAltBgColor (3, 6, 12, 9), then each row's characters (sCharCodes) in FONT_SYSTEM
TEXT_COLOR(14, 15, 0), 16 px apart, centred in their cell, rows 19 px apart starting at y 4. The sheet is drawn at
BG offset (-11, -80), i.e. at screen (11, 80).

Outputs (<out_dir>): bg.png (256x192), page_0..3.png (256x112), sprites/<seq>_<frame>.png + sprites.json
({seq: [[file, origin_x, origin_y, delay], ...]}), layout.json (character rows per page + colours).

Usage: python3 tools/compose_naming.py <pokeplatinum_repo> <out_dir>
"""
import json, os, struct, sys
from PIL import Image
sys.path.insert(0, os.path.dirname(__file__))
from nitro2d import render
from ncer import Cells, jasc

def char_tables(repo):
    """sCharCodes{Upper,Lower,Others,Numpad}N from naming_screen.c, as charcodes (CHAR_* values from the enum in
    include/constants/charcode.h; explicit '= 0x...' values restart the count)."""
    import re
    vals, n = {}, 0
    for line in open(os.path.join(repo, 'include/constants/charcode.h')):
        m = re.match(r'\s*(CHAR_\w+)\s*(?:=\s*(0x[0-9A-Fa-f]+|\d+))?\s*,', line)
        if m:
            if m.group(2):
                n = int(m.group(2), 0)
            vals[m.group(1)] = n
            n += 1
    src = open(os.path.join(repo, 'src/applications/naming_screen.c')).read()
    pages = {}
    for page, name in enumerate(['Upper', 'Lower', 'Others']):
        rows = []
        for r in range(5):
            body = re.search(r'sCharCodes%s%d\[\] = \{(.*?)\};' % (name, r), src, re.S).group(1)
            rows.append([vals[c] for c in re.findall(r'CHAR_\w+', body) if c != 'CHAR_EOS'])
        pages[page] = rows
    return pages, vals


SHEET_FILL = [4, 7, 13, 10]
SHEET_ALT = [3, 6, 12, 9]
USED_SEQS = list(range(0, 15)) + [23, 24, 25, 26, 37, 39, 40, 41, 42, 43, 44, 48, 49, 51]


def png_tiles(path):
    im = Image.open(path)
    px = im.load()
    return [[px[tx * 8 + x, ty * 8 + y] & 15 for y in range(8) for x in range(8)]
            for ty in range(im.height // 8) for tx in range(im.width // 8)]


def nscr(path):
    d = open(path, 'rb').read()
    off = struct.unpack_from('<H', d, 0xC)[0]
    b = d[off + 8:]
    w, h, _, sz = struct.unpack_from('<HHII', b, 0)
    raw = b[0xC:0xC + sz]
    return w, h, [struct.unpack_from('<H', raw, i)[0] for i in range(0, len(raw), 2)]


def main():
    repo, out = sys.argv[1], sys.argv[2]
    g = os.path.join(repo, 'res/graphics/naming_screen/')
    os.makedirs(os.path.join(out, 'sprites'), exist_ok=True)
    tiles = png_tiles(g + 'naming_screen_main_tiles.png')
    pal = jasc(g + 'naming_screen.pal')
    render(tiles, pal, nscr(g + 'naming_screen_bg.NSCR'), transparent=False).crop((0, 0, 256, 192)).save(
        os.path.join(out, 'bg.png'))

    font = Image.open(os.path.join(repo, 'res/fonts/font_system.png')).load()
    widths = json.load(open(os.path.join(repo, 'res/fonts/font_system.json')))['glyphWidths']
    cmap = {}
    for line in open(os.path.join(repo, 'tools/msgenc/charmap.txt'), encoding='utf-8'):
        line = line.split('//')[0].rstrip('\n')
        if '=' in line and not line.startswith((' ', '\t')):
            code, ch = line.split('=', 1)
            if len(ch) == 1 and ch not in cmap:
                cmap[ch] = int(code, 16)
    col = lambda i: pal[16 + i] + (255,)          # window palette 1
    tables, vals = char_tables(repo)
    space = vals['CHAR_SPACE']
    rev = {v: k for k, v in cmap.items()}
    layout = {'pages': {}, 'fg': list(col(14)[:3]), 'shadow': list(col(15)[:3]),
              'name_fg': list(pal[14]), 'name_shadow': list(pal[15])}   # entered text: palette 0
    for page in range(3):
        sheet = render(tiles, pal, nscr(g + 'naming_screen_chars_bg_%d.NSCR' % page)).crop((0, 0, 256, 112))
        win = Image.new('RGBA', (26 * 8, 12 * 8), col(SHEET_FILL[page]))
        wp = win.load()
        alt = col(SHEET_ALT[page])
        def rect(x, y, w, h):
            for yy in range(y, min(y + h, win.height)):
                for xx in range(x, min(x + w, win.width)):
                    wp[xx, yy] = alt
        for i in range(6):
            for r in (0, 2, 4):
                rect(16 + 32 * i, 19 * r, 16, 19)
        for i in range(7):
            for r in (1, 3):
                rect(32 * i, 19 * r, 16, 19)
        rows = tables[page]
        for r, row in enumerate(rows):
            for i, code in enumerate(row):
                if code == space or code <= 0 or code > len(widths):
                    continue
                w = widths[code - 1]
                x0 = i * 16 + (16 - w) // 2; y0 = r * 19 + 4
                gx = ((code - 1) % 16) * 16; gy = ((code - 1) // 16) * 16
                for yy in range(16):
                    for xx in range(w):
                        v = font[gx + xx, gy + yy]
                        if v in (1, 2) and 0 <= x0 + xx < win.width and 0 <= y0 + yy < win.height:
                            wp[x0 + xx, y0 + yy] = col(14) if v == 1 else col(15)
        sheet.paste(win, (16, 8))
        sheet.save(os.path.join(out, 'page_%d.png' % page))
        layout['pages'][page] = [''.join(rev.get(c, ' ') if c != space else ' ' for c in row) for row in rows]
    json.dump(layout, open(os.path.join(out, 'layout.json'), 'w'), ensure_ascii=False)

    C = Cells(g + 'naming_screen_sprites.png', g + 'naming_screen_sprites_cell.json', g + 'naming_screen_sprites.pal',
              g + 'naming_screen_sprites_anim.json')
    meta = {}
    for s in USED_SEQS:
        frames = []
        for k, (cell, delay) in enumerate(C.frames(s)):
            im, ox, oy = C.render(cell)
            name = '%02d_%d.png' % (s, k)
            im.save(os.path.join(out, 'sprites', name))
            frames.append([name, ox, oy, delay])
        meta[s] = frames
    json.dump(meta, open(os.path.join(out, 'sprites.json'), 'w'))
    # One-screen touch port (owner's no-buttons rule, like TOUCH THE SCREEN on the title): the label strips above
    # BACK / OK say "(B) BUTTON" and "START"; fill their text with each strip's own background colour.
    import collections
    name, ox, oy, _ = meta[37][0]
    im = Image.open(os.path.join(out, 'sprites', name)).convert('RGBA'); p = im.load()
    x0, y0 = 22 - ox, 56 - oy
    for sx0, sx1 in ((155, 197), (197, 239)):
        pts = [(x, y) for x in range(sx0 - x0, sx1 - x0) for y in range(47 - y0, 59 - y0)
               if 0 <= x < im.width and 0 <= y < im.height and p[x, y][3]]
        bg = collections.Counter(p[q] for q in pts).most_common(1)[0][0]
        rows = collections.Counter(q[1] for q in pts if p[q] == bg)
        strip = [y for y, c in rows.items() if c > 8]
        for q in pts:
            if min(strip) <= q[1] <= max(strip):
                p[q] = bg
    im.save(os.path.join(out, 'sprites', name))
    print('naming screen ->', out)


if __name__ == '__main__':
    main()
