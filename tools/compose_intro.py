#!/usr/bin/env python3
"""
Prof. Rowan's intro graphics, rebuilt from the decomp (src/applications/rowan_intro/rowan_intro_app.c).

Sources: res/prebuilt/demo/intro/intro.narc (pret/pokeplatinum). Members, as RowanIntro_LoadInitialTilemaps /
RowanIntro_LoadTilemap / RowanIntro_AnimateAvatarRun use them:
  - BG main 3: tiles 0, palette 3 (Platinum), tilemaps 4 (the room, yellow) and 8 (the ADVENTURE INFO window);
    5, 6, 7 are the Control Info pages, which this game leaves out (owner, 30 Nov 2026);
  - BG main 1 / 2: one character each, tiles + palette (loaded to bank 7 on BG1, 8 on BG2), tilemap 23:
    Rowan 19 + 20, the boy's run frames 9-12 + 13, the girl's 14-17 + 18, Barry 21 + 22;
  - the unchosen avatar is blended over BG3 at 6/16 + 10/16 (G2_SetBlendAlpha(.., 6, 10)), in 5-bit colour;
  - the choice boxes: res/graphics/windows/standard_system.png on its own palette (LoadStandardWindowGraphics type 0
    into palette 3, no override), interiors colour 15 of the font palette (white).
Outputs in <out_dir>: room.png, info.png, rowan.png, barry.png, boy_<0..3>.png, girl_<0..3>.png,
boy_dim_<0..3>.png, girl_dim_<0..3>.png, boy_shrink_<1..4>.png, girl_shrink_<1..4>.png (each 256x192, characters transparent outside), frame_choice.png (24x24).

Usage: python3 tools/compose_intro.py <pokeplatinum_repo> <out_dir>
"""
import os, sys
from PIL import Image
sys.path.insert(0, os.path.dirname(__file__))
from nitro2d import narc_files, ncgr, nclr, nscr, render


def blend(fg, bg, a, b):
    out = fg.copy(); po = out.load(); pf = fg.load(); pb = bg.load()
    for y in range(fg.height):
        for x in range(fg.width):
            f = pf[x, y]
            if f[3] == 0:
                continue
            g = pb[x, y]
            c = []
            for k in range(3):
                f5, g5 = f[k] * 31 // 255, g[k] * 31 // 255
                v = min(31, (f5 * a + g5 * b) // 16)
                c.append(v * 255 // 31)
            po[x, y] = tuple(c) + (255,)
    return out


def main():
    repo, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    F = narc_files(os.path.join(repo, 'res/prebuilt/demo/intro/intro.narc'))
    tiles, _ = ncgr(F[0]); pal = nclr(F[3])
    crop = (0, 0, 256, 192)
    room = render(tiles, pal, nscr(F[4]), transparent=False).crop(crop)
    room.save(os.path.join(out, 'room.png'))
    render(tiles, pal, nscr(F[8]), transparent=False).crop(crop).save(os.path.join(out, 'info.png'))
    scr = nscr(F[23])
    def char(t, p):
        return render(ncgr(F[t])[0], nclr(F[p]), scr, paloverride=0).crop(crop)
    char(19, 20).save(os.path.join(out, 'rowan.png'))
    char(21, 22).save(os.path.join(out, 'barry.png'))
    for name, frames, p in (('boy', (9, 10, 11, 12), 13), ('girl', (14, 15, 16, 17), 18)):
        for i, t in enumerate(frames):
            im = char(t, p)
            im.save(os.path.join(out, '%s_%d.png' % (name, i)))
            blend(im, room, 6, 10).save(os.path.join(out, '%s_dim_%d.png' % (name, i)))
    # The shrink at the end (RowanIntro_AnimateAvatarShrink): the standing frame's tilemap and palette with tiles
    # 42-45 (boy) / 46-49 (girl), one more every 9 frames: <name>_shrink_<1..4>.png.
    for name, tiles_, p in (('boy', (42, 43, 44, 45), 13), ('girl', (46, 47, 48, 49), 18)):
        for i, t in enumerate(tiles_):
            char(t, p).save(os.path.join(out, '%s_shrink_%d.png' % (name, i + 1)))
    # The Poké Ball (RowanIntro_LoadPokeballTilemap + sub BG3 tilemap 31): ball.png, and the button on BG sub 2
    # (tilemap 40, tiles 32 / 33 / 34 at tile offset 0x20, palette 41 loaded to banks 7-9, drawn in bank 9):
    # button_0 = waiting, button_1 / button_2 = the two push-in frames (RI_STATE_PKBL_ANIM_PUSH_IN, 5 frames each).
    sub_tiles, _ = ncgr(F[24]); sub_pal = nclr(F[27])
    render(sub_tiles, sub_pal, nscr(F[31]), transparent=False).crop(crop).save(os.path.join(out, 'ball.png'))
    full = [(0, 0, 0)] * (7 * 16) + nclr(F[41])
    for i, tk in enumerate((32, 33, 34)):
        tt, _ = ncgr(F[tk])
        render([[0] * 64] * 32 + tt, full, nscr(F[40]), paloverride=9).crop(crop).save(
            os.path.join(out, 'button_%d.png' % i))
    win = Image.open(os.path.join(repo, 'res/graphics/windows/standard_system.png'))
    wp = win.getpalette()[:48]
    fr = Image.new('RGBA', win.size, (0, 0, 0, 0)); s = win.load(); d = fr.load()
    for y in range(win.height):
        for x in range(win.width):
            v = s[x, y] & 15
            if v:
                d[x, y] = tuple(wp[v * 3:v * 3 + 3]) + (255,)
    fr.save(os.path.join(out, 'frame_choice.png'))
    print('intro graphics ->', out)


if __name__ == '__main__':
    main()
