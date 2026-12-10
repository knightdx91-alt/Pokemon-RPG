#!/usr/bin/env python3
"""A quick top-down picture of a piece of the dressed land: height-shaded ground coloured by its ground layer, water,
trees, the layout's buildings, props, walls and anchors. For tuning recipes without starting the game.

    python3 tools/land_preview.py <x0> <z0> <x1> <z1> <out.png> [--tiles build/world/v1] [--px 8] [--plain]
--plain = height shading only (the height-shaded overhead for review sheets).
"""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(__file__))
from world_land import Land
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
COL = {11: (86, 140, 62), 0: (96, 150, 66), 5: (110, 150, 70), 52: (196, 186, 160), 21: (150, 120, 84), 20: (170, 140, 100),
       14: (120, 88, 60), 16: (222, 206, 160), 42: (128, 124, 118), 43: (106, 102, 98), 1: (80, 130, 60), 3: (60, 105, 50)}


def main():
    x0, z0, x1, z1 = [float(v) for v in sys.argv[1:5]]
    out = sys.argv[5]
    opt = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
    S = int(opt('--px', 8))
    land = Land.from_tiles(opt('--tiles', os.path.join(ROOT, 'build/world/v1')), os.path.join(ROOT, 'game/data/world.json'), x0, z0, x1, z1)
    i0, j0 = int(x0 - land.ox), int(z0 - land.oz); w, h = int(x1 - x0), int(z1 - z0)
    H = land.h[j0:j0 + h + 1, i0:i0 + w + 1]
    gz, gx = np.gradient(H)
    shade = np.clip(0.78 + (gx * -0.9 + gz * -0.9) * 0.55, 0.35, 1.25)[:h, :w]
    sp = land.splat[j0:j0 + h, i0:i0 + w]
    lay = np.where(sp[..., 2] >= sp[..., 3], sp[..., 0], sp[..., 1])
    img = np.zeros((h, w, 3), np.float32)
    if '--plain' in sys.argv:
        t = np.clip((H[:h, :w] + 1) / 14, 0, 1)[..., None]
        img[:] = (np.array([70, 120, 70]) * (1 - t) + np.array([230, 220, 190]) * t)
    else:
        for k in np.unique(lay):
            img[lay == k] = COL.get(int(k), (140, 90, 140))
    img *= shade[..., None]
    img[H[:h, :w] < 0.2] = (70, 120, 200)
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).resize((w * S, h * S), Image.BILINEAR)
    d = ImageDraw.Draw(im)
    P = lambda x, z: ((x - x0) * S, (z - z0) * S)
    if '--plain' not in sys.argv:
        L = json.load(open(os.path.join(ROOT, 'game/assets/sv/world_layout.json')))
        for ms in land.trees.values():
            for m in ms:
                if x0 < m[12] < x1 and z0 < m[14] < z1:
                    p = P(m[12], m[14]); r = 2.2 * S * float(m[5])
                    d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=(40, 95, 45), outline=(25, 60, 30))
        for hh in L['houses']:
            if x0 < hh['pos'][0] < x1 and z0 < hh['pos'][2] < z1 and hh['model'] in L['models']:
                m = L['models'][hh['model']]
                d.rectangle([P(hh['pos'][0] + m['min'][0], hh['pos'][2] + m['min'][2]), P(hh['pos'][0] + m['max'][0], hh['pos'][2] + m['max'][2])],
                            fill=(200, 120, 60), outline=(90, 40, 20))
        for dc in L['decor']:
            if x0 < dc['pos'][0] < x1 and z0 < dc['pos'][2] < z1:
                p = P(dc['pos'][0], dc['pos'][2]); c = dc.get('cat', '')
                col = {'fence': (255, 255, 255), 'tree': (30, 80, 35), 'bush': (50, 110, 50), 'flower': (255, 120, 180), 'crop': (240, 160, 40),
                       'scatter': (150, 200, 110), 'street_lamp': (255, 230, 80), 'jetty': (150, 110, 70)}.get(c, (255, 80, 200) if not dc.get('dress') else (60, 60, 70))
                r = 3 if c not in ('tree',) else 9
                d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=col)
        for wl in L.get('walls', []):
            d.line([P(wl[0], wl[1]), P(wl[2], wl[3])], fill=(255, 255, 255), width=2)
        for dk in L.get('decks', []):
            d.rectangle([P(dk[0], dk[1]), P(dk[2], dk[3])], outline=(255, 200, 0))
        for town, A in L.get('anchors', {}).items():
            for k, a in A.items():
                if x0 < a[0] < x1 and z0 < a[2] < z1:
                    p = P(a[0], a[2]); d.rectangle([p[0] - 2, p[1] - 2, p[0] + 2, p[1] + 2], fill=(255, 0, 0))
    for g in range(int(x0 // 10 * 10), int(x1), 10):
        d.text((P(g, z0)[0] + 2, 2), str(g), fill=(255, 255, 0))
    for g in range(int(z0 // 10 * 10), int(z1), 10):
        d.text((2, P(x0, g)[1] + 2), str(g), fill=(255, 255, 0))
    im.save(out)


if __name__ == '__main__':
    main()
