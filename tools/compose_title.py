#!/usr/bin/env python3
"""
Exact composition of Pokémon Platinum's title screen (main state), layer by layer.

Ground truth only (pret/pokeplatinum, src/applications/title_screen.c):
  - which file goes on which BG layer, with which palette slot   (TitleScreen_Load2DGfx,
    TitleScreen_LoadTopScreenBg)
  - BG priorities and the sub-engine alpha blend BG1 over BG3 at 10/10  (BgTemplates, G2S_SetBlendAlpha)
  - backdrop masked to black on both engines                     (Bg_MaskPalette ... COLOR_BLACK)
  - PRESS START: text bank title_screen, FONT_SYSTEM, window (2,19) 28x2 tiles, centered with letter
    spacing 1, TEXT_COLOR(1, 1, 0), palette 2 colors 1 and 2 = GX_RGB(21, 0, 0)
  - display: GXLayers_SwapDisplay with whichScreenIs3D = SUB  ->  GX_DISP_SELECT_SUB_MAIN:
    the SUB engine is the TOP screen (logo, PRESS START), the MAIN engine is the BOTTOM screen
    (3D Giratina, copyright line).

Tiles come from the decomp's nitrogfx PNGs (raster tile order, 8x8), tilemaps from the NSCR files,
colours from the .pal / PNG palettes the NCLRs are built from (meson.build in that folder). Colour
maths is done in the DS's 5-bit space. Pixel value 0 of a tile is transparent.

Outputs (256x192 PNGs, RGBA):
  title_top.png          top screen without PRESS START (BG1 blended over BG3, BG2 logo, backdrop)
  title_top_blur.png     top screen in the frames after Start is pressed (the blur effect)
  title_press_start.png  PRESS START alone on transparency (BG0, priority 0: drawn over everything)
  title_bottom.png       bottom screen without the 3D Giratina (BG1 copyright over BG3 border, backdrop)
  title_bottom_bg1.png / title_bottom_bg3.png   the two bottom layers alone, so the game can put the
                         3D Giratina (BG0, priority 1) between them once it is ported

Not here (yet): the 3D Giratina and the intro cutscene.

Usage: python3 tools/compose_title.py <pokeplatinum_repo> <out_dir>
"""
import json, os, struct, sys
from PIL import Image

W, H = 256, 192


def c5(rgb8):
    """8-bit colour from the decomp's palettes -> the DS's 5-bit colour (nitrogfx writes c<<3|c>>2)."""
    return tuple(v >> 3 for v in rgb8[:3])


def c8(rgb5):
    return tuple((v << 3) | (v >> 2) for v in rgb5)


def jasc(path):
    lines = open(path).read().split("\n")
    n = int(lines[2])
    return [c5(tuple(int(x) for x in lines[3 + i].split()[:3])) for i in range(n)]


def png_pal(path):
    p = Image.open(path).getpalette()
    return [c5(tuple(p[i * 3:i * 3 + 3])) for i in range(len(p) // 3)]


def nscr(path):
    d = open(path, "rb").read()
    assert d[:4] == b"RCSN"
    s = d[16:]
    w, h = struct.unpack("<HH", s[8:12])
    size = struct.unpack("<I", s[16:20])[0]
    return w, h, struct.unpack("<%dH" % (size // 2), s[20:20 + size])


def bg_layer(sheet_png, nscr_path, palette, bpp, scroll=(0, 0)):
    """One BG layer as a 256x192 grid of 5-bit colours or None (transparent)."""
    sheet = Image.open(sheet_png)
    px = sheet.load()
    tpr = sheet.width // 8
    mw, mh, ents = nscr(nscr_path)
    cols = mw // 8
    out = [[None] * W for _ in range(H)]
    for y in range(H):
        my = (y + scroll[1]) % mh
        for x in range(W):
            mx = (x + scroll[0]) % mw
            e = ents[(my // 8) * cols + (mx // 8)]
            tile, hf, vf, bank = e & 0x3FF, (e >> 10) & 1, (e >> 11) & 1, e >> 12
            tx, ty = mx % 8, my % 8
            if hf: tx = 7 - tx
            if vf: ty = 7 - ty
            v = px[(tile % tpr) * 8 + tx, (tile // tpr) * 8 + ty]
            if bpp == 4:
                v &= 0xF
                if v:
                    out[y][x] = palette[bank * 16 + v]
            else:
                if v:
                    out[y][x] = palette[bank * 256 + v]
    return out


def to_img(grid, backdrop=None):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    p = im.load()
    for y in range(H):
        for x in range(W):
            c = grid[y][x]
            if c is None and backdrop is not None:
                c = backdrop
            if c is not None:
                p[x, y] = c8(c) + (255,)
    return im


def blend(a, b, eva, evb):
    return tuple(min(31, (x * eva + y * evb) >> 4) for x, y in zip(a, b))


# Owner's call (30 Nov 2026): the game is played by touch, so the title says this instead of Platinum's
# "PRESS START" (same font, colour, window and centring). Set to None for Platinum's own text.
TITLE_PROMPT = "TOUCH THE SCREEN"


def press_start(repo, pal_color):
    """PRESS START through FONT_SYSTEM exactly as Text_AddPrinterWithParamsColorAndSpacing places it."""
    text = json.load(open(os.path.join(repo, "res/text/title_screen.json")))
    s = TITLE_PROMPT or next(m["en_US"] for m in text["messages"] if m["id"] == "TitleScreen_Text_PressStart")
    cmap = {}
    for line in open(os.path.join(repo, "tools/msgenc/charmap.txt"), encoding="utf-8"):
        line = line.split("//")[0].rstrip("\n")
        if "=" in line and not line.startswith(" "):
            code, ch = line.split("=", 1)
            if len(ch) == 1 and ch not in cmap:
                cmap[ch] = int(code, 16)
    font = Image.open(os.path.join(repo, "res/fonts/font_system.png"))
    fp = font.load()
    widths = json.load(open(os.path.join(repo, "res/fonts/font_system.json")))["glyphWidths"]
    codes = [cmap[ch] for ch in s]
    spacing = 1
    width = sum(widths[c - 1] + spacing for c in codes) - spacing     # FontManager_CalcStringWidth
    win_w = 28 * 8
    x0 = (win_w - width) // 2 if width < win_w else 0                  # Font_CalcCenterAlignment
    ox, oy = 2 * 8, 19 * 8                                             # sPressStartWindowTemplate
    grid = [[None] * W for _ in range(H)]
    x = x0
    for c in codes:
        g = c - 1
        gx, gy = (g % 16) * 16, (g // 16) * 16
        for yy in range(16):
            for xx in range(widths[g]):
                v = fp[gx + xx, gy + yy]
                # glyph pixels: 1 = letter, 2 = shadow (TEXT_COLOR(1, 1, 0): both use colour 1), 0 = background
                if v in (1, 2):
                    X, Y = ox + x + xx, oy + yy
                    if 0 <= X < W and Y < oy + 16:
                        grid[Y][X] = pal_color
        x += widths[g] + spacing
    return grid, s, x0, width


def main():
    if len(sys.argv) != 3:
        print(__doc__); sys.exit(1)
    repo, out = sys.argv[1], sys.argv[2]
    g = os.path.join(repo, "res/graphics/title_screen")
    os.makedirs(out, exist_ok=True)
    BLACK = (0, 0, 0)
    RED = (21, 0, 0)                                    # GX_RGB(21, 0, 0)

    # ---- TOP screen = SUB engine ----
    sub = jasc(os.path.join(g, "top_screen_border.pal"))  # top_screen_border_NCLR -> sub BG palette 0..
    sub = (sub + [BLACK] * 256)[:256]
    sub[0] = BLACK                                       # Bg_MaskPalette(PRESS_START layer, black)
    sub[2 * 16 + 1] = RED                                # PRESS START palette 2, colours 1 and 2
    sub[2 * 16 + 2] = RED
    logo_ext = png_pal(os.path.join(g, "logo.png"))      # logo_NCLR -> sub BG ext palette slot 2 (0x4000)
    bg1 = bg_layer(os.path.join(g, "top_screen_border.png"), os.path.join(g, "top_screen_border_2.NSCR"), sub, 4)
    bg2 = bg_layer(os.path.join(g, "logo.png"), os.path.join(g, "logo.NSCR"), logo_ext, 8)
    bg3 = bg_layer(os.path.join(g, "top_screen_border.png"), os.path.join(g, "top_screen_border.NSCR"), sub, 4)
    top = [[None] * W for _ in range(H)]
    for y in range(H):
        for x in range(W):
            # priorities: BG2 (0) > BG1 (1) > BG3 (3) > backdrop; BG0 (0, text) goes on top in the game
            if bg2[y][x] is not None:
                c = bg2[y][x]
            elif bg1[y][x] is not None:
                # G2S_SetBlendAlpha(BG1, BG3, 10, 10): BG1 blends with BG3 when BG3 is the layer under it
                c = blend(bg1[y][x], bg3[y][x], 10, 10) if bg3[y][x] is not None else bg1[y][x]
            elif bg3[y][x] is not None:
                c = bg3[y][x]
            else:
                c = sub[0]
            top[y][x] = c
    to_img(top).save(os.path.join(out, "title_top.png"))
    # ---- TOP screen after Start is pressed (TitleScreen_ShowBlurEffect) ----
    # The logo tilemap is loaded a second time into BG0 (256 colours, ext palette slot 2 = the logo's),
    # BG2's logo is offset by Y=1, priorities BG0 0 / BG1 1 / BG2 0 / BG3 2, and
    # G2S_SetBlendAlpha(BG0|BG1, BG2|BG3, 26, 10). PRESS START is gone (its layer now holds the logo).
    b0 = bg_layer(os.path.join(g, "logo.png"), os.path.join(g, "logo.NSCR"), logo_ext, 8)
    b2 = bg_layer(os.path.join(g, "logo.png"), os.path.join(g, "logo.NSCR"), logo_ext, 8, scroll=(0, 1))
    blur = [[None] * W for _ in range(H)]
    for y in range(H):
        for x in range(W):
            # layers top to bottom: BG0 (p0), BG2 (p0), BG1 (p1), BG3 (p2), backdrop
            stack = [(c, n) for c, n in ((b0[y][x], 0), (b2[y][x], 2), (bg1[y][x], 1), (bg3[y][x], 3)) if c is not None]
            if not stack:
                blur[y][x] = sub[0]
                continue
            (c, n) = stack[0]
            if n in (0, 1) and len(stack) > 1 and stack[1][1] in (2, 3):
                c = blend(c, stack[1][0], 26, 10)
            blur[y][x] = c
    to_img(blur).save(os.path.join(out, "title_top_blur.png"))

    ps, s, x0, w = press_start(repo, RED)
    to_img(ps).save(os.path.join(out, "title_press_start.png"))

    # ---- BOTTOM screen = MAIN engine ----
    main_pal = (png_pal(os.path.join(g, "bottom_screen_border.png")) + [BLACK] * 256)[:256]
    gf = jasc(os.path.join(g, "gf_presents.pal"))
    for i in range(48):                                  # gf_presents_NCLR -> main BG palettes 1..3
        main_pal[16 + i] = gf[i]
    main_pal[0] = BLACK                                  # Bg_MaskPalette(GIRATINA layer, black)
    m1 = bg_layer(os.path.join(g, "gf_presents.png"), os.path.join(g, "gf_presents.NSCR"), main_pal, 4)
    m3 = bg_layer(os.path.join(g, "bottom_screen_border.png"), os.path.join(g, "bottom_screen_border.NSCR"), main_pal, 4)
    bottom = [[m1[y][x] if m1[y][x] is not None else (m3[y][x] if m3[y][x] is not None else BLACK)
               for x in range(W)] for y in range(H)]
    to_img(bottom).save(os.path.join(out, "title_bottom.png"))
    to_img(m1).save(os.path.join(out, "title_bottom_bg1.png"))
    to_img(m3, backdrop=BLACK).save(os.path.join(out, "title_bottom_bg3.png"))
    print("PRESS START = %r, width %d px, x = %d (+16)" % (s, w, x0))
    print("wrote title_top, title_press_start, title_bottom (+bg1/bg3) to", out)


if __name__ == "__main__":
    main()
