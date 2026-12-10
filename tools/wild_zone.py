#!/usr/bin/env python3
"""Build a wild zone (WORLD_DRESSING_PLAN.md section 10) on made-up land: tools/wild_recipes/<zone>.json.

    python3 tools/wild_zone.py <zone> [--tiles build/world/v1]      (run through tools/dress_all.py, after the towns)

The rules it builds to: a bowl you overlook on arrival, sub-biomes with their own ground / plants / Pokémon, a landmark
in each visible from far, faint trails between landmarks, Pokémon placed by habitat with a behaviour, levels rising with
the distance from the entrance, one strong roaming Pokémon, things to find (items, berry trees, a camp).

Land (only where the recipe's `filler` boxes say the ground is made up; Let's Go's own ground is never changed):
  the recipe's `coast` polygon is the new land (its edge made ragged by noise); inside, the height is a beach profile
  rising inland, pulled up toward the height of the real land it joins (`seam`: so you arrive on the high rim and look
  down), plus the recipe's `hills` (gaussians: knolls, a rock stack, hollows) and each biome's own relief (dunes =
  ridged noise, flats = level with tide pools); outside, the sea floor. Then splat by biome and slope, trails.
Plants / rocks / landmarks: decor entries (marked "zone") and the tiles' own trees.
Spawners: per biome, spaced `gap` m apart, at most one per 22 m cell (the game's spawner cell), each with its biome's
  table {dex, w, behave, time}, a level band by distance from the entrance, and a behaviour (graze / flock / sleep /
  skittish / aggressive / swim). One `strong` Pokémon walks the recipe's patrol path.
Writes layout "wild_zones" {zone: {...}}, decor, blocks, game/data/kanto/items.json entries (ids zone_<zone>_N), and
re-cuts the tiles it touched. Checks: every landmark, find and spawner can be walked to from the entrance; ledges for
gliding are listed; instances <= budget.
"""
import hashlib
import json
import math
import os
import random
import sys

import numpy as np
from scipy import ndimage
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(__file__))
from world_land import Land
import land_relief

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
LAYOUT = os.path.join(ROOT, 'game/assets/sv/world_layout.json')
WORLD = os.path.join(ROOT, 'game/data/world.json')
ITEMS = os.path.join(ROOT, 'game/data/kanto/items.json')
SPAWN_CELL = 22.0
L_SAND, L_ROCK, L_ROCK2, L_MEADOW, L_LAWN, L_WORN, L_DARK = 16, 42, 43, 5, 11, 21, 3


def seed_of(*parts):
    return int(hashlib.md5('|'.join(str(p) for p in parts).encode()).hexdigest()[:8], 16)


def fbm(shape, sigma, seed):
    n = ndimage.gaussian_filter(np.random.default_rng(seed).standard_normal(shape).astype(np.float32), sigma)
    return n / max(float(n.std()), 1e-6)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    zone = args[0]
    opt = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
    R = json.load(open(os.path.join(ROOT, 'tools/wild_recipes/%s.json' % zone)))
    L = json.load(open(LAYOUT))
    x0, z0, x1, z1 = R['bounds']
    land = Land.from_tiles(opt('--tiles', os.path.join(ROOT, 'build/world/v1')), WORLD, x0, z0, x1, z1)
    if any(zone in head.get('dress', []) for (_k, head, _s) in land.tiles.values()):
        raise SystemExit('%s already built on these tiles: run tools/dress_all.py' % zone)
    species = json.load(open(os.path.join(ROOT, 'game/data/battle/species.json')))
    sd = int(R.get('seed', 1))
    # --- the window (corner grid) ---
    i0, j0 = int(x0 - land.ox), int(z0 - land.oz)
    W, H = int(x1 - x0), int(z1 - z0)
    sl = (slice(j0, j0 + H + 1), slice(i0, i0 + W + 1))
    X, Z = np.meshgrid(np.arange(W + 1) + x0, np.arange(H + 1) + z0)
    h_old = land.h[sl].copy()
    filler = np.zeros((H + 1, W + 1), bool)
    for fx0, fz0, fx1, fz1 in R['filler']:
        filler |= (X >= fx0) & (X <= fx1) & (Z >= fz0) & (Z <= fz1)
    # --- the coast: the recipe's polygon, its edge pushed in and out by noise ---
    im = Image.new('L', (W + 1, H + 1), 0)
    ImageDraw.Draw(im).polygon([(p[0] - x0, p[1] - z0) for p in R['coast']], fill=255)
    poly = np.asarray(im) > 0
    signed = ndimage.distance_transform_edt(poly) - ndimage.distance_transform_edt(~poly)
    rag = float(R.get('ragged', 6.0))
    signed = signed + fbm(poly.shape, 9, sd) * rag + fbm(poly.shape, 3, sd + 1) * rag * 0.3
    landm = (signed > 0) & filler
    valley = R.get('land') == 'valley'      # inland: a floor between the real land's heights, a river cut to sea level; no coast
    own = ~filler
    real_land = own & (h_old > 0.3)
    d_in = ndimage.distance_transform_edt(landm | real_land)        # metres from the sea
    d_in = np.where(landm, d_in, 0)
    if valley:
        d_in = np.where(landm, 200.0, 0.0)
    # --- heights ---
    base = 0.3 + 1.9 * land_relief._smooth(d_in / float(R.get('beach', 14))) + np.minimum(d_in, 120) * float(R.get('inland', 0.012))
    if valley:
        base = np.full(poly.shape, float(R.get('floor', 2.5)), np.float32)
        for sh in R.get('shelves', []):          # a higher part of the floor: {rect, y, fade}
            wx, wz = fbm(poly.shape, 12, sd + 60) * float(sh.get('warp', 9)), fbm(poly.shape, 12, sd + 61) * float(sh.get('warp', 9))
            base = base + (float(sh['y']) - base) * land_relief._smooth(land_relief._box_weight(X + wx, Z + wz, sh['rect'], float(sh.get('fade', 30))))
    # pulled up toward the real land it joins (the high rim you arrive on)
    if real_land.any():
        dist, (jz, jx) = ndimage.distance_transform_edt(~real_land, return_indices=True)
        seam_h = h_old[jz, jx]
        k = np.exp(-dist / float(R.get('seam', 28)))
        base = base * (1 - k) + np.maximum(seam_h, base) * k
    else:
        dist = np.full(poly.shape, 1e6)
    # biomes: the nearest centre (scaled by its radius); the beach belongs to "shore"
    biomes = R['biomes']
    names = [b['name'] for b in biomes]
    score = np.stack([np.hypot(X - b['at'][0], Z - b['at'][1]) / float(b['r']) for b in biomes])
    score = score + (fbm(poly.shape, 18, sd + 5) * 0.5 + fbm(poly.shape, 6, sd + 6) * 0.14)[None]      # ragged biome edges
    bi = np.argmin(score, 0)
    srt = np.sort(score, 0)
    edge_t = np.clip((srt[1] - srt[0]) / 0.16, 0, 1)        # 0 on a biome border, 1 well inside
    bi2 = np.argsort(score, 0)[1]
    if 'shore' in names:
        bi = np.where((d_in < float(R.get('beach', 14)) * 0.7), names.index('shore'), bi)
    for k, b in enumerate(biomes):
        m = (bi == k)
        soft = ndimage.gaussian_filter(m.astype(np.float32), 5)
        if b.get('relief') == 'dunes':            # ridged noise: long sand ridges
            n = 1 - np.abs(fbm(poly.shape, float(b.get('wave', 9)), sd + 10 + k))
            base += soft * (float(b.get('lift', 1.0)) + (n - 0.5) * float(b.get('amp', 2.4))) * land_relief._smooth(d_in / 20)
        elif b.get('relief') == 'flats':          # a level rock shelf just above the tide, with pools
            base = base * (1 - soft) + soft * (float(b.get('y', 0.55)) + fbm(poly.shape, 4, sd + 20 + k) * 0.12)
        else:
            base += soft * (float(b.get('lift', 0.0)) + fbm(poly.shape, float(b.get('wave', 16)), sd + 30 + k) * float(b.get('amp', 0.5))
                            + fbm(poly.shape, 4, sd + 40 + k) * float(b.get('amp', 0.5)) * 0.3) * land_relief._smooth(d_in / 16)
    for hl in R.get('hills', []):
        g = np.exp(-((X - hl['at'][0]) ** 2 + (Z - hl['at'][1]) ** 2) / (2 * (float(hl['r']) / 1.6) ** 2))
        base += float(hl['h']) * g
    if valley and R.get('river'):                # a winding channel down to sea level (the game's sea plane is its water)
        rv = R['river']
        rim = Image.new('L', (W + 1, H + 1), 0)
        rp = [list(q) for q in rv['pts']]
        for _ in range(3):                        # round the corners (Chaikin), the ends stay
            rp = [rp[0]] + [c for a_, b_ in zip(rp, rp[1:]) for c in ([a_[0] * 0.75 + b_[0] * 0.25, a_[1] * 0.75 + b_[1] * 0.25], [a_[0] * 0.25 + b_[0] * 0.75, a_[1] * 0.25 + b_[1] * 0.75])] + [rp[-1]]
        ImageDraw.Draw(rim).line([(q[0] - x0, q[1] - z0) for q in rp], fill=255, width=1)
        for q in rv.get('pools', []):
            ImageDraw.Draw(rim).ellipse([q[0] - q[2] - x0, q[1] - q[2] - z0, q[0] + q[2] - x0, q[1] + q[2] - z0], fill=255)
        dr = ndimage.distance_transform_edt(np.asarray(rim) == 0) + fbm(poly.shape, 5, sd + 70) * float(rv.get('ragged', 1.2))
        hw = float(rv.get('width', 7)) / 2 * (1 + 0.3 * fbm(poly.shape, 14, sd + 71))
        bank = float(rv.get('bank', 5))
        t = land_relief._smooth(np.clip((dr - hw) / bank, 0, 1))
        base = np.where(dr <= hw, -0.45 - 0.5 * np.clip((hw - dr) / 2, 0, 1), 0.3 * (1 - t) + base * t)
        for fd in rv.get('fords', []):            # stepping-stone shallows you can walk across
            dd = np.hypot(X - fd[0], Z - fd[1])
            base = np.where(dd <= fd[2], np.maximum(base, 0.34), base)
        d_in = np.where(landm, np.maximum(dr - hw, 0), 0.0)
    rng = random.Random(sd)
    pools = []
    for k, b in enumerate(biomes):
        for _ in range(int(b.get('pools', 0))):
            for _try in range(40):
                a, rr = rng.uniform(0, 6.28), float(b['r']) * math.sqrt(rng.random()) * 0.9
                px, pz = b['at'][0] + math.cos(a) * rr, b['at'][1] + math.sin(a) * rr
                jj, ii = int(pz - z0), int(px - x0)
                if 0 <= jj <= H and 0 <= ii <= W and landm[jj, ii] and bi[jj, ii] == k and \
                        all(math.hypot(px - q[0], pz - q[1]) > q[2] + 5 for q in pools):
                    pr = rng.uniform(1.8, 3.6)
                    pools.append((px, pz, pr))
                    g = np.exp(-((X - px) ** 2 + (Z - pz) ** 2) / (2 * (pr / 1.5) ** 2))
                    base -= 1.5 * g
                    break
    new = np.where(landm, np.maximum(base, np.where(base < 0.2, base, 0.3)), np.where(-signed < 12, -0.12 - np.maximum(-signed, 0) * 0.075, -1.02 - np.minimum((np.maximum(-signed, 0) - 12) * 0.2, 6.5)))
    new = np.where(landm & (base < 0.2), np.minimum(base, -0.3), new)             # tide pools stay water
    # made-up hills already there (a ridge behind the zone) stay where they are higher: the cliff you glide from
    keep_hill = filler & (h_old > new) & (h_old > 0.5)
    if valley:                                   # outside the zone the made-up land stays; its edge eases into the zone
        keep_hill = np.zeros_like(filler)
        e = land_relief._smooth(np.clip(signed / float(R.get('edge', 12)), 0, 1))
        new = np.where(landm, h_old * (1 - e) + new * e, h_old)
    new = np.where(keep_hill, h_old, new)
    # a soft join along the seam with the real land
    if real_land.any():
        t = np.clip(dist / 5.0, 0, 1)
        new = np.where(filler, new * t + np.where(filler, h_old * 0 + seam_h, 0) * (1 - t), new)
    for lv in R.get('level', []):               # a flat bed (a wreck lying in the sand)
        dd = np.hypot(X - lv['at'][0], Z - lv['at'][1])
        wv = np.clip(1 - (dd - float(lv['r'])) / float(lv.get('soft', 4)), 0, 1)
        inside = dd <= float(lv['r'])
        y = float(lv['y']) if 'y' in lv else float(new[inside & landm].mean())
        new = np.where(landm, new * (1 - wv) + y * wv, new)
    # round the waterline: 1 m heights give the sea facets, so the band just above and below it is smoothed
    band = filler & (np.abs(new) < 0.9)
    sm = ndimage.gaussian_filter(new, 1.3)
    new = np.where(band, sm, new)
    new = np.where(landm & (new > 0.0) & (new < 0.26) & (base >= 0.2), 0.27, new)      # no slivers you can't stand on
    merged = np.where(filler, new, h_old)
    # the join with the real land: a band either side of the seam is smoothed so no straight step shows
    if real_land.any() and R.get('seam_band', 0) > 0:
        d_f = ndimage.distance_transform_edt(~filler); d_o = ndimage.distance_transform_edt(filler)
        near_seam = (np.minimum(d_f + d_o, 99) <= float(R['seam_band'])) & (merged > 0.3)
        f2 = np.where(merged > 0.3, merged, 0.0); m2_ = (merged > 0.3).astype(np.float32)
        sm2 = ndimage.gaussian_filter(f2, 3.0) / np.maximum(ndimage.gaussian_filter(m2_, 3.0), 1e-3)
        wgt = np.clip(1 - (d_f + d_o) / float(R['seam_band']), 0, 1) * near_seam
        merged = merged * (1 - wgt) + sm2 * wgt
        seam_paint = near_seam & own
    else:
        seam_paint = np.zeros_like(filler)
    land.h[sl] = merged
    # the sea: water wherever the made-up ground is under it
    wj0, wi0 = j0 // 2, i0 // 2
    sub = land.water[wj0:wj0 + H // 2, wi0:wi0 + W // 2]
    hh = land.h[sl][:-1:2, :-1:2][:sub.shape[0], :sub.shape[1]]
    fl = filler[:-1:2, :-1:2][:sub.shape[0], :sub.shape[1]]
    sub[fl & (hh < 0.2)] = 0.0
    sub[fl & (hh >= 0.2)] = np.nan
    # --- ground paint ---
    hz = land.h[sl]
    gz, gx = np.gradient(hz)
    slope = np.hypot(gx, gz)
    n1 = fbm(poly.shape, 6, sd + 50); n2 = fbm(poly.shape, 2.5, sd + 51)
    cells = np.zeros((H, W, 4), np.uint8)
    tall = np.zeros((H * 2, W * 2), np.uint8); short = np.zeros((H * 2, W * 2), np.uint8)
    for j in range(H):
        for i in range(W):
            if not landm[j, i] and not keep_hill[j, i]:
                continue
            b = biomes[bi[j, i]]
            if edge_t[j, i] < 1 and (n2[j, i] * 0.5 + 0.5) > edge_t[j, i] * 1.15:      # the mixed band between two biomes
                b = dict(b, ground=biomes[bi2[j, i]]['ground'], tall_grass=0.0)
            if keep_hill[j, i] and not landm[j, i]:          # the old made-up hill behind the zone: grass, rock where steep
                b = dict(b, ground=[L_LAWN, L_MEADOW], name='hill', tall_grass=0.0)
            s = slope[j, i]
            if hz[j, i] < 0.2:
                cells[j, i] = (L_SAND, L_SAND, 255, 0)
            elif s > 0.75:
                cells[j, i] = (L_ROCK if n1[j, i] > 0 else L_ROCK2, b['ground'][0], 215, 40)
            else:
                g0, g1 = b['ground'][0], b['ground'][-1]
                a = int(np.clip(0.5 + n1[j, i] * 0.55 + n2[j, i] * 0.2, 0, 1) * 255)
                if d_in[j, i] < (2.5 if valley else 6) and b['name'] != 'tide pools':           # wet sand at the water's edge
                    g0, g1, a = L_SAND, L_SAND, 255
                cells[j, i] = (g0, g1, a, 255 - a)
                if s < 0.5 and hz[j, i] > 1.0:
                    tg = float(b.get('tall_grass', 0.0)); sg = float(b.get('short_grass', 0.0))
                    if tg > 0 and n1[j, i] * 0.7 + n2[j, i] * 0.5 > 1.0 - tg * 1.6:
                        tall[j * 2:j * 2 + 2, i * 2:i * 2 + 2] = 215
                    elif sg > 0 and n2[j, i] > 0.6 - sg:
                        short[j * 2:j * 2 + 2, i * 2:i * 2 + 2] = int(130 * sg) + 60
    m2 = (landm | keep_hill)[:-1, :-1]
    land.splat[j0:j0 + H, i0:i0 + W][m2] = cells[m2]
    mm = np.kron(m2, np.ones((2, 2), bool))
    land.tall[j0 * 2:(j0 + H) * 2, i0 * 2:(i0 + W) * 2][mm] = tall[mm]
    land.short[j0 * 2:(j0 + H) * 2, i0 * 2:(i0 + W) * 2][mm] = short[mm]
    for j, i in zip(*np.nonzero(seam_paint[:-1, :-1])):          # the real land's edge takes the zone's meadow mix
        a = int(np.clip(0.5 + n1[j, i] * 0.5, 0, 1) * 255)
        if slope[j, i] < 0.7:
            land.splat[j0 + j, i0 + i] = (L_MEADOW, L_LAWN, a, 255 - a)
    shallow = filler[:-1, :-1] & ~m2 & (signed[:-1, :-1] > -14) & (not valley)     # pale sand under the shallows: the water reads lighter there
    land.splat[j0:j0 + H, i0:i0 + W][shallow] = (L_SAND, L_SAND, 255, 0)
    # faint trails between landmarks
    for tr in R.get('trails', []):
        for (ax, az), (bx, bz) in zip(tr, tr[1:]):
            n = max(int(math.hypot(bx - ax, bz - az) / 0.6), 1)
            for k in range(n + 1):
                px, pz = ax + (bx - ax) * k / n, az + (bz - az) * k / n
                px += math.sin(k * 0.21) * 0.8; pz += math.cos(k * 0.17) * 0.8
                if not land.wet(px, pz, 0.0):
                    land.paint(px, pz, L_WORN, 0.55, soft=0.9, strength=0.6)
                    jj, ii = int((pz - land.oz) * 2), int((px - land.ox) * 2)
                    land.tall[jj - 2:jj + 3, ii - 2:ii + 3] = 0
    # --- things standing on it ---
    if valley:                                   # the made-up land's old trees go: the zone plants its own
        for name in list(land.trees):
            keep = []
            for m in land.trees[name]:
                jj, ii = int(round(float(m[14]) - z0)), int(round(float(m[12]) - x0))
                if 0 <= jj <= H and 0 <= ii <= W and landm[jj, ii]:
                    continue
                keep.append(m)
            land.trees[name] = keep
    L['decor'] = [d for d in L.get('decor', []) if d.get('zone') != zone]
    L['blocks'] = [b for b in L.get('blocks', []) if not (len(b) > 4 and b[4] == zone)]
    decor, blocks = [], []

    def ok_ground(x, z, max_slope=0.55, dry=True):
        jj, ii = int(z - z0), int(x - x0)
        if not (0 <= jj < H and 0 <= ii < W) or not (landm[jj, ii] or keep_hill[jj, ii]):
            return False
        return (not dry or not land.wet(x, z, 0.0)) and land.slope(x, z) <= max_slope

    def put(model, x, z, rot=0.0, scale=1.0, cat='prop', block=None, y=None, sink=0.0):
        d = {"model": model, "pos": [round(x, 2), round((land.ground(x, z) if y is None else y) - sink, 2), round(z, 2)],
             "rot": round(rot % 6.2832, 4), "scale": round(scale, 3), "zone": zone, "cat": cat}
        if block:
            d["block"] = round(block, 2)
        decor.append(d)
        return d

    def biome_at(x, z):
        return names[bi[int(np.clip(z - z0, 0, H)), int(np.clip(x - x0, 0, W))]]
    for lm in R.get('landmarks', []):
        put(lm['model'], lm['at'][0], lm['at'][1], math.radians(lm.get('rot', 0)), float(lm.get('scale', 1.0)), 'landmark',
            lm.get('block'), sink=float(lm.get('sink', 0.0)))
    old_trees = L.get('dress_trees', {}).get(zone, [])
    for name in list(land.trees):
        land.trees[name] = [m for m in land.trees[name]
                            if not any(abs(m[12] - t[0]) < 0.02 and abs(m[14] - t[1]) < 0.02 for t in old_trees)
                            and not (x0 <= m[12] <= x1 and z0 <= m[14] <= z1 and filler[int(m[14] - z0), int(m[12] - x0)]
                                     and land.wet(float(m[12]), float(m[14]), 0.0))]
    land.resnap_trees(x0, z0, x1, z1)
    new_trees = []
    taken = [(d['pos'][0], d['pos'][2], 4.0) for d in decor]
    for sc in R.get('scatter', []):
        srng = random.Random(seed_of(zone, sc['models'][0], sc.get('biome', '')))
        made, tries = 0, 0
        while made < int(sc['n']) and tries < int(sc['n']) * 60:
            tries += 1
            x, z = srng.uniform(x0, x1), srng.uniform(z0, z1)
            if not ok_ground(x, z, float(sc.get('slope', 0.55))):
                continue
            if sc.get('biome') and biome_at(x, z) not in sc['biome']:
                continue
            jj, ii = int(z - z0), int(x - x0)
            if 'coast' in sc and not (sc['coast'][0] <= d_in[jj, ii] <= sc['coast'][1]):
                continue
            gap = float(sc.get('gap', 2.0))
            if any(math.hypot(x - t[0], z - t[1]) < max(gap, t[2] * 0.5) for t in taken):
                continue
            m = sc['models'][srng.randrange(len(sc['models']))]
            s = srng.uniform(*sc.get('scale', [0.9, 1.2]))
            a = srng.uniform(0, 6.28)
            if sc.get('tree'):                    # into the tiles' own trees (drawn and culled with the forest)
                y = land.ground(x, z)
                land.trees.setdefault(m, []).append(np.array([[math.cos(a) * s, 0, -math.sin(a) * s, 0], [0, s, 0, 0],
                                                               [math.sin(a) * s, 0, math.cos(a) * s, 0], [x, y, z, 1]], np.float32).reshape(-1))
                new_trees.append([round(x, 2), round(z, 2)])
                land.tall[int((z - 2 - land.oz) * 2):int((z + 2 - land.oz) * 2), int((x - 2 - land.ox) * 2):int((x + 2 - land.ox) * 2)] = 0
            else:
                put(m, x, z, a, s, sc.get('cat', 'prop'), sc.get('block'), sink=float(sc.get('sink', 0.0)) * s)
            taken.append((x, z, gap))
            made += 1
        if made < int(sc['n']):
            print('  scatter %s: placed %d of %d' % (sc['models'][0], made, sc['n']))
    # --- walking: what can be reached from the entrance (0.5 m cells; trees and blocking props shut cells) ---
    c = 0.5
    gw, gh = int(W / c), int(H / c)
    blocked = np.zeros((gh, gw), bool)
    for j in range(gh):
        for i in range(gw):
            blocked[j, i] = land.ground(x0 + (i + 0.5) * c, z0 + (j + 0.5) * c) < 0.25

    def stamp(x, z, r):
        for j in range(int((z - r - z0) / c), int((z + r - z0) / c) + 1):
            for i in range(int((x - r - x0) / c), int((x + r - x0) / c) + 1):
                if 0 <= j < gh and 0 <= i < gw and math.hypot(x0 + (i + 0.5) * c - x, z0 + (j + 0.5) * c - z) < r:
                    blocked[j, i] = True
    for d in decor:
        if d.get('block'):
            stamp(d['pos'][0], d['pos'][2], d['block'])
    for ms in land.trees.values():
        for m in ms:
            if x0 <= m[12] <= x1 and z0 <= m[14] <= z1:
                stamp(float(m[12]), float(m[14]), 1.0)
    ex, ez = R['entrance']
    seen = np.zeros_like(blocked)
    st = [(int((ez - z0) / c), int((ex - x0) / c))]
    if blocked[st[0]]:
        raise SystemExit('the entrance is blocked')
    seen[st[0]] = True
    while st:
        j, i = st.pop()
        for dj, di in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            a, b = j + dj, i + di
            if 0 <= a < gh and 0 <= b < gw and not seen[a, b] and not blocked[a, b]:
                seen[a, b] = True
                st.append((a, b))

    def reach(x, z, r=2.0):
        for j in range(int((z - r - z0) / c), int((z + r - z0) / c) + 1):
            for i in range(int((x - r - x0) / c), int((x + r - x0) / c) + 1):
                if 0 <= j < gh and 0 <= i < gw and seen[j, i]:
                    return True
        return False
    bad = []
    for lm in R.get('landmarks', []):
        if not reach(lm['at'][0], lm['at'][1], float(lm.get('reach', 8))):
            bad.append('landmark %s can\'t be walked to' % lm['model'])
    # --- spawners ---
    spawners, cells_used = [], set()
    for b in biomes:
        srng = random.Random(seed_of(zone, 'spawn', b['name']))
        want, tries, made = int(b.get('spawners', 0)), 0, 0
        swim = b.get('swim', False)
        while made < want and tries < want * 300:
            tries += 1
            a, rr = srng.uniform(0, 6.28), float(b['r']) * math.sqrt(srng.random()) * 1.15
            x, z = b['at'][0] + math.cos(a) * rr, b['at'][1] + math.sin(a) * rr
            jj, ii = int(z - z0), int(x - x0)
            if not (0 <= jj < H and 0 <= ii < W) or biome_at(x, z) != b['name']:
                continue
            if not landm[jj, ii] or land.wet(x, z, 0.0) or land.slope(x, z) > 0.5 or not reach(x, z, 1.5):
                continue
            cell = (int(math.floor(x / SPAWN_CELL)), int(math.floor(z / SPAWN_CELL)))
            if cell in cells_used or any(math.hypot(x - s['x'], z - s['z']) < float(b.get('gap', 18)) for s in spawners):
                continue
            dist_e = math.hypot(x - ex, z - ez)
            lo = int(round(R['levels'][0] + dist_e / float(R['levels'][2])))
            lo = min(lo, R['levels'][1] - 2)
            e = b['table'][srng.randrange(len(b['table']))] if b.get('one_kind') else None
            table = []
            for t in b['table']:
                spx = species[str(t['dex'])]
                table.append({"dex": t['dex'], "name": t.get('name', str(t['dex'])), "w": t['w'], "h": float(spx.get('h', 0.5)),
                              "speed": float(t.get('speed', 1.2)), "min": lo, "max": lo + 2, "behave": t.get('behave', b.get('behave', 'graze')),
                              "time": t.get('time', '')})
            n = srng.choice(b.get('counts', [1, 1, 2]))
            spawners.append({"key": "%d,%d" % cell, "x": round(x, 1), "z": round(z, 1), "r": float(b.get('radius', 6)), "n": n,
                             "biome": b['name'], "table": table})
            cells_used.add(cell)
            made += 1
        if made < want:
            print('  %s: %d of %d spawners placed' % (b['name'], made, want))
    swimmers = []
    for sw in R.get('swimmers', []):
        swimmers.append(dict(sw, h=float(species[str(sw['dex'])].get('h', 0.5))))
    strong = dict(R['strong'])
    strong.update(h=float(species[str(strong['dex'])].get('h', 1.0)))
    for p in strong['path']:
        if not reach(p[0], p[1], 2.5):
            bad.append('the strong one\'s path point %s is off the walkable land' % p)
    # --- finds ---
    items = [e for e in json.load(open(ITEMS)) if not str(e.get('id', '')).startswith('zone_%s_' % zone)]
    for k, it in enumerate(R.get('items', [])):
        if not reach(it['at'][0], it['at'][1], 1.5):
            bad.append('item %s can\'t be reached' % it['name'])
        items.append({"id": "zone_%s_%d" % (zone, k), "item": it['item'], "name": it['name'], "pos": [it['at'][0], None, it['at'][1]]})
    berries = []
    for k, b in enumerate(R.get('berries', [])):
        put(b.get('model', 'plants_me_tree_orange01'), b['at'][0], b['at'][1], 0.0, 1.0, 'berry', 0.5)
        stamp(b['at'][0], b['at'][1], 0.5)
        berries.append({"id": "zone_%s_berry%d" % (zone, k), "pos": [b['at'][0], round(land.ground(*b['at']), 2), b['at'][1]],
                        "item": b['item'], "name": b['name'], "n": int(b.get('n', 2))})
    camp = None
    if 'camp' in R:
        cx, cz = R['camp']['at']
        if not reach(cx, cz, 2.5):
            bad.append('the camp can\'t be reached')
        camp = {"pos": [cx, round(land.ground(cx, cz), 2), cz]}
        for m in R['camp'].get('pieces', []):
            put(m['model'], cx + m['at'][0], cz + m['at'][1], math.radians(m.get('rot', 0)), float(m.get('scale', 1)), 'camp', m.get('block'))
    # ledges to glide from: drops of 4 m or more next to walkable ground
    ledges = 0
    mx = ndimage.maximum_filter(hz, size=9); mn = ndimage.minimum_filter(hz, size=9)
    ledge = (mx - mn >= 4.0) & (landm | keep_hill)
    lab, ledges = ndimage.label(ledge)
    budget = int(R.get('budget', {}).get('instances', 600))
    if len(decor) > budget:
        bad.append('over budget: %d props (limit %d)' % (len(decor), budget))
    print('%s: land %d m2, %d props in %d models, %d trees, %d spawners (%s), %d swimmers, %d items, %d berry trees, ledges %d, walkable %d m2' % (
        zone, int(landm.sum()), len(decor), len(set(d['model'] for d in decor)), len(new_trees), len(spawners),
        ', '.join('%s %d' % (n, sum(1 for s in spawners if s['biome'] == n)) for n in names), len(swimmers),
        len(R.get('items', [])), len(berries), ledges, int(seen.sum() * c * c)))
    if bad:
        print('VALIDATION FAILED:')
        for b in bad:
            print('  -', b)
        if '--force' not in sys.argv:
            raise SystemExit(1)
    L['decor'] += decor
    L.setdefault('dress_trees', {})[zone] = new_trees
    L.setdefault('wild_zones', {})[zone] = {
        "name": R['name'], "bounds": R['bounds'], "polygon": R['coast'], "entrance": R['entrance'], "overlook": R.get('overlook', R['entrance']),
        "spawners": spawners, "swimmers": swimmers, "strong": strong, "berries": berries, "camp": camp,
        "landmarks": [{"name": lm.get('name', ''), "at": lm['at']} for lm in R.get('landmarks', [])], "max": int(R.get('max_wild', 26)),
        "lights": [dict(l, pos=[l['at'][0], round(land.ground(l['at'][0], l['at'][1]) + float(l.get('up', 1.0)), 2), l['at'][1]]) for l in R.get('lights', [])]}
    json.dump(L, open(LAYOUT, 'w'), indent=1)
    json.dump(items, open(ITEMS, 'w'), indent=1, ensure_ascii=False)
    print('tiles re-written:', land.save_tiles(zone))


if __name__ == '__main__':
    main()
