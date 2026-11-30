#!/usr/bin/env python3
"""
Platinum's standard message box (frame style 0) and FONT_MESSAGE, rebuilt from the decomp for the game.

Sources (pret/pokeplatinum):
  - frame tiles res/graphics/windows/message_box_00.png (18 tiles, raster order, palette = its own), laid out by
    DrawMessageBoxFrame (src/render_window.c) around a window at tile (2, 19), 27 x 4 tiles (the intro's and the
    field's text window), window filled with colour 15 of palette 6 (screen_indicators: white);
  - the scroll arrow: DrawMessageBoxScrollCursor + TextPrinter_DrawScrollArrow (render_window.c, render_text.c):
    scroll_cursor.png read as a 2-tile-wide bitmap (16 x 48, three 16 px frames), columns 4-15 blitted at x 1 over
    frame tiles 10 | 11, colour 0 left transparent; the arrow sits at tiles (x + w + 1 .. x + w + 2, y + 2 .. y + 3);
  - glyphs res/fonts/font_message.png (16 x 16 cells, index = charcode - 1), widths font_message.json, charmap
    tools/msgenc/charmap.txt; FONT_MESSAGE colours fg 1 / shadow 2 / bg 15 of palette 6.

Outputs in <out_dir>: msgbox_frame.png (256x192, frame + white window, transparent elsewhere), arrow_<0..2>.png
(16x16), font_message.png (glyphs in fg / shadow colours, transparent elsewhere), font_message.json (widths +
character -> code map).

Usage: python3 tools/compose_msgbox.py <pokeplatinum_repo> <out_dir>
"""
import json, os, sys
from PIL import Image

WX, WY, WW, WH = 2, 19, 27, 4


def tiles_of(png, cols_hint=None):
    im = Image.open(png)
    tpr = im.width // 8
    return im, [(im.crop(((i % tpr) * 8, (i // tpr) * 8, (i % tpr) * 8 + 8, (i // tpr) * 8 + 8))) for i in range((im.width // 8) * (im.height // 8))]


def rgba(tile, pal):
    out = Image.new("RGBA", tile.size, (0, 0, 0, 0))
    p = out.load(); s = tile.load()
    for y in range(tile.height):
        for x in range(tile.width):
            v = s[x, y] & 0xF
            if v:
                p[x, y] = tuple(pal[v * 3:v * 3 + 3]) + (255,)
    return out


def main():
    repo, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    win = os.path.join(repo, "res/graphics/windows")
    box, t = tiles_of(os.path.join(win, "message_box_00.png"))
    pal = box.getpalette()
    ind = Image.open(os.path.join(repo, "res/fonts/screen_indicators.png")).getpalette()
    white = tuple(ind[15 * 3:15 * 3 + 3]) + (255,)
    fg = tuple(ind[1 * 3:1 * 3 + 3]) + (255,)
    shadow = tuple(ind[2 * 3:2 * 3 + 3]) + (255,)

    frame = Image.new("RGBA", (256, 192), (0, 0, 0, 0))
    def put(tile_idx, x, y, w=1, h=1):
        for yy in range(h):
            for xx in range(w):
                frame.alpha_composite(rgba(t[tile_idx], pal), ((x + xx) * 8, (y + yy) * 8))
    x, y, w, h = WX, WY, WW, WH
    # DrawMessageBoxFrame
    put(0, x - 2, y - 1); put(1, x - 1, y - 1); put(2, x, y - 1, w, 1); put(3, x + w, y - 1)
    put(4, x + w + 1, y - 1); put(5, x + w + 2, y - 1)
    put(6, x - 2, y, 1, h); put(7, x - 1, y, 1, h); put(9, x + w, y, 1, h); put(10, x + w + 1, y, 1, h)
    put(11, x + w + 2, y, 1, h)
    put(12, x - 2, y + h); put(13, x - 1, y + h); put(14, x, y + h, w, 1); put(15, x + w, y + h)
    put(16, x + w + 1, y + h); put(17, x + w + 2, y + h)
    for yy in range(y * 8, (y + h) * 8):
        for xx in range(x * 8, (x + w) * 8):
            frame.putpixel((xx, yy), white)
    frame.save(os.path.join(out, "msgbox_frame.png"))

    # scroll arrow frames
    cur, ct = tiles_of(os.path.join(win, "scroll_cursor.png"))
    bmp = Image.new("P", (16, 48)); bmp.putpalette(cur.getpalette())
    for k, tile in enumerate(ct):
        bmp.paste(tile, ((k % 2) * 8, (k // 2) * 8))
    for f in range(3):
        a = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
        for row in range(2):
            a.alpha_composite(rgba(t[10], pal), (0, row * 8))
            a.alpha_composite(rgba(t[11], pal), (8, row * 8))
        src = bmp.load()
        for yy in range(16):
            for xx in range(12):
                v = src[4 + xx, f * 16 + yy] & 0xF
                if v:
                    a.putpixel((1 + xx, yy), tuple(pal[v * 3:v * 3 + 3]) + (255,))
        a.save(os.path.join(out, "arrow_%d.png" % f))

    # font
    font = Image.open(os.path.join(repo, "res/fonts/font_message.png"))
    fp = font.load()
    atlas = Image.new("RGBA", font.size, (0, 0, 0, 0))
    ap = atlas.load()
    for yy in range(font.height):
        for xx in range(font.width):
            v = fp[xx, yy]
            if v == 1:
                ap[xx, yy] = fg
            elif v == 2:
                ap[xx, yy] = shadow
    atlas.save(os.path.join(out, "font_message.png"))
    widths = json.load(open(os.path.join(repo, "res/fonts/font_message.json")))["glyphWidths"]
    cmap = {}
    for line in open(os.path.join(repo, "tools/msgenc/charmap.txt"), encoding="utf-8"):
        line = line.split("//")[0].rstrip("\n")
        if "=" in line and not line.startswith(" ") and not line.startswith("\t"):
            code, ch = line.split("=", 1)
            if len(ch) == 1 and ch not in cmap:
                cmap[ch] = int(code, 16)
    json.dump({"widths": widths, "codes": cmap, "cell": 16, "perRow": font.width // 16},
              open(os.path.join(out, "font_message.json"), "w"), ensure_ascii=False)
    print("frame, 3 arrow frames, font (%d glyph widths, %d characters) ->" % (len(widths), len(cmap)), out)


if __name__ == "__main__":
    main()
