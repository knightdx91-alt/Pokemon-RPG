#!/usr/bin/env python3
"""
Platinum's main menu graphics, rebuilt from the decomp (src/main_menu/main_menu.c, render_window.c, font.c).

Sources (pret/pokeplatinum):
  - option frames: res/graphics/windows/standard_system.png (unfocused) and standard_field.png (focused), 3x3 tiles
    in raster order, laid out by DrawStandardWindowFrame (tiles 0,1,2 / 3,_,5 / 6,7,8; the centre tile is unused);
    both use the standard_system palette (LoadStandardWindowGraphics loads standard_system_NCLR for both);
    the menu overrides colour 1 of the unfocused palette (2) with UNFOCUSED_OPTION_BG_COLOR GX_RGB(26,26,26), and
    colour 6 of the focused palette (3) cycles through sFocusedOptionBorderColors every frame (DoColorCycleStep);
  - window interiors are colour 15 of the text palette: palette 1 (unfocused) = GX_RGB(26,26,26), palette 0
    (focused) = font.NCLR colour 15 (white); font.NCLR is res/fonts/font_special_chars.png's palette;
  - FONT_SYSTEM: res/fonts/font_system.png (16x16 cells, index = charcode - 1, pixel 1 = letter, 2 = shadow),
    widths font_system.json, letter spacing 0;
  - backdrop BACKGROUND_COLOR GX_RGB(12,12,31).
DS 5-bit colours become 8-bit as floor(c * 255 / 31), the conversion the decomp's PNG palettes use.

Outputs in <out_dir>:
  frame_unfocused.png (24x24, the 9 tiles, palette 2 with the override, colour 0 transparent),
  frame_focused.png (24x24, palette 3 WITHOUT colour 6), frame_focused_cycle.png (24x24, white where colour 6 is),
  font_system.png (glyph atlas: red = letter, green = shadow, transparent elsewhere), font_system.json
  (widths, character codes, every colour the menu uses).

Usage: python3 tools/compose_mainmenu.py <pokeplatinum_repo> <out_dir>
"""
import json, os, sys
from PIL import Image


def c8(r, g, b):
    return [r * 255 // 31, g * 255 // 31, b * 255 // 31]


CYCLE = [(1, 28, 20), (3, 28, 20), (5, 28, 20), (7, 28, 20), (9, 28, 20), (11, 28, 20), (13, 28, 20), (15, 28, 20),
         (17, 28, 20), (19, 28, 20), (21, 28, 20), (23, 28, 20), (25, 28, 20), (27, 28, 20), (29, 28, 20),
         (31, 28, 20), (29, 28, 20), (27, 28, 20), (25, 28, 20), (23, 28, 20), (21, 28, 20), (19, 28, 20),
         (17, 28, 20), (15, 28, 20), (13, 28, 20), (11, 28, 20), (9, 28, 20), (7, 28, 20), (5, 28, 20),
         (3, 28, 20)]


def paint(src, pal, skip=(), only=None):
    out = Image.new("RGBA", src.size, (0, 0, 0, 0))
    s = src.load(); p = out.load()
    for y in range(src.height):
        for x in range(src.width):
            v = s[x, y] & 0xF
            if v == 0 or v in skip:
                continue
            if only is not None:
                if v == only:
                    p[x, y] = (255, 255, 255, 255)
                continue
            p[x, y] = tuple(pal[v * 3:v * 3 + 3]) + (255,)
    return out


def main():
    repo, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    win = os.path.join(repo, "res/graphics/windows")
    system = Image.open(os.path.join(win, "standard_system.png"))
    field = Image.open(os.path.join(win, "standard_field.png"))
    pal = list(system.getpalette()[:48])
    unf = list(pal); unf[3:6] = c8(26, 26, 26)
    paint(system, unf).save(os.path.join(out, "frame_unfocused.png"))
    paint(field, pal, skip=(6,)).save(os.path.join(out, "frame_focused.png"))
    paint(field, pal, only=6).save(os.path.join(out, "frame_focused_cycle.png"))

    fpal = Image.open(os.path.join(repo, "res/fonts/font_special_chars.png")).getpalette()[:48]
    col = lambda i: fpal[i * 3:i * 3 + 3]
    font = Image.open(os.path.join(repo, "res/fonts/font_system.png"))
    fp = font.load()
    atlas = Image.new("RGBA", font.size, (0, 0, 0, 0))
    ap = atlas.load()
    for y in range(font.height):
        for x in range(font.width):
            v = fp[x, y]
            if v == 1:
                ap[x, y] = (255, 0, 0, 255)
            elif v == 2:
                ap[x, y] = (0, 255, 0, 255)
    atlas.save(os.path.join(out, "font_system.png"))
    widths = json.load(open(os.path.join(repo, "res/fonts/font_system.json")))["glyphWidths"]
    cmap = {}
    for line in open(os.path.join(repo, "tools/msgenc/charmap.txt"), encoding="utf-8"):
        line = line.split("//")[0].rstrip("\n")
        if "=" in line and not line.startswith(" ") and not line.startswith("\t"):
            code, ch = line.split("=", 1)
            if len(ch) == 1 and ch not in cmap:
                cmap[ch] = int(code, 16)
    colors = {
        "background": c8(12, 12, 31),
        "unfocused_fill": c8(26, 26, 26),
        "focused_fill": col(15),
        "text": [col(1), col(2)],         # TEXT_COLOR(1, 2, 15)
        "text_female": [col(3), col(4)],  # TEXT_COLOR(3, 4, 15)
        "text_male": [col(7), col(8)],    # TEXT_COLOR(7, 8, 15)
        "cycle": [c8(*c) for c in CYCLE],
    }
    json.dump({"widths": widths, "codes": cmap, "cell": 16, "perRow": font.width // 16, "colors": colors},
              open(os.path.join(out, "font_system.json"), "w"), ensure_ascii=False)
    print("main menu frames + FONT_SYSTEM (%d widths, %d characters) ->" % (len(widths), len(cmap)), out)


if __name__ == "__main__":
    main()
