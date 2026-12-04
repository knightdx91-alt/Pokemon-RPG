#!/usr/bin/env python3
"""The Kanto map picture for Legends Z-A's map screen (za_menu.gd Map / fly-to): drawn from the open world's own land
(build/world/kanto.npz from tools/lge_kanto.py), not from any game's map art.

Land is shaded by height (low meadow green to high rocky brown) with a soft hill shade from the north-west, rivers and
lakes from the water grid and the sea below sea level in Z-A's muted map blues; paved ground and paths (splat layers
52 / 21) are drawn lighter so the roads read. 2 m a pixel (1024 x 1024 for the 2048 m grid).

Usage: python3 tools/kanto_map.py  -> game/assets/sv/kanto/map.png + map.json {region: [x0, x1, z0, z1]}
"""
import json
import os

import numpy as np
from PIL import Image, ImageFilter

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
OUT = os.path.join(ROOT, 'game/assets/sv/kanto')
STEP = 2                         # metres a pixel
ROAD_LAYERS = (52, 21)           # paved town streets, worn path (tools/lge_kanto.py)


def main():
    n = np.load(os.path.join(ROOT, 'build/world/kanto.npz'))
    world = json.load(open(os.path.join(ROOT, 'game/data/world.json')))
    reg = next(r for r in world['regions'] if r['id'] == 'kanto')
    ox, oz = reg['origin']
    size = reg['size']
    h = n['h'][:size, :size][::STEP, ::STEP].astype(np.float32)
    w = n['water']
    ws = w[::STEP // 2, ::STEP // 2][:h.shape[0], :h.shape[1]]
    splat = n['splat'][::STEP, ::STEP]
    # hill shade (light from the north-west)
    gz, gx = np.gradient(h, STEP)
    shade = np.clip(0.75 + (-gx - gz) * 0.35 / np.sqrt(1 + gx * gx + gz * gz), 0.45, 1.15)
    low = np.array([136, 176, 112], np.float32)
    mid = np.array([168, 178, 120], np.float32)
    high = np.array([160, 140, 112], np.float32)
    t1 = np.clip(h / 40.0, 0, 1)[..., None]
    t2 = np.clip((h - 40.0) / 80.0, 0, 1)[..., None]
    col = low * (1 - t1) + mid * t1
    col = col * (1 - t2) + high * t2
    col = col * shade[..., None]
    road = np.zeros(h.shape, bool)
    for li in ROAD_LAYERS:                   # splat: R, G = layer numbers, B / A = their weights
        road |= ((splat[..., 0] == li) & (splat[..., 2] > 140)) | ((splat[..., 1] == li) & (splat[..., 3] > 140))
    col[road] = col[road] * 0.35 + np.array([232, 222, 196]) * 0.65
    river = ~np.isnan(ws) & (ws > h + 0.3)
    sea = h < 0.0
    deep = np.clip(-h / 30.0, 0, 1)[..., None]
    sea_col = np.array([128, 182, 214], np.float32) * (1 - deep) + np.array([86, 138, 186], np.float32) * deep
    col = np.where(sea[..., None], sea_col, col)
    col[river & ~sea] = [110, 170, 214]
    img = Image.fromarray(np.clip(col, 0, 255).astype(np.uint8), 'RGB')
    # a soft shore line where land meets water
    wet = Image.fromarray(((sea | river) * 255).astype(np.uint8)).filter(ImageFilter.FIND_EDGES).filter(ImageFilter.MaxFilter(3))
    edge = np.array(wet) > 0
    a = np.array(img).astype(np.float32)
    a[edge] = a[edge] * 0.55 + np.array([246, 242, 226]) * 0.45
    os.makedirs(OUT, exist_ok=True)
    Image.fromarray(a.astype(np.uint8)).save(os.path.join(OUT, 'map.png'), optimize=True)
    json.dump({"region": [ox, ox + size, oz, oz + size]}, open(os.path.join(OUT, 'map.json'), 'w'))
    print('map %dx%d, %.0f%% water -> %s' % (img.width, img.height, 100 * (sea | river).mean(), OUT))


if __name__ == '__main__':
    main()
