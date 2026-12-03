#!/usr/bin/env python3
"""Yards for Kanto's town houses (owner, 3 Dec 2026: "the world seems empty"): the towns are Let's Go's layouts at 9x,
so every house stood alone on a wide lawn. Each house gets a Scarlet front yard the way Cabo Poco's houses have one:
hedges down both sides and along the front with a gap for the path, potted geraniums by the door, shrubs at the front
corners, a fruit or shade tree at a back corner, and a garden table in some yards. Everything is Scarlet's own models
(already converted for the Paldea test, in R2 sv/v4).

A piece is left out where it would land on a street (paved splat layer 52), in water, on a slope, inside another
building, within 2.5 m of another building's door, or on a person's or sign's spot. Hedges also go into the layout's
"blocks" list ([x, z, radius] circles every metre) so you can't walk through them; trees and tables block at their
trunk / top.

Run after tools/lge_kanto_towns.py and before tools/world_tiles.py (which keeps every layout key); re-running replaces
the earlier yards (decor entries marked "yard").

Usage: python3 tools/kanto_yards.py
"""
import json
import math
import os
import random

import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
LAYOUT = os.path.join(ROOT, 'game/assets/sv/world_layout.json')
L_PAVE = 52
YARD = 6.5                        # front yard depth (m) in front of the house's front face
HEDGE = 'plants_un_hedge01_straight'   # 3.13 m along its +x, 1.25 m deep toward -z
HEDGE_LEN = 3.1
POTS = ['objects_un_pot_geranium01', 'objects_un_pot_mix01']
SHRUBS = ['plants_un_shrub02_pink', 'plants_un_shrub02_purple', 'plants_un_shrub02_yellow', 'plants_un_shrub01',
          'plants_un_bougainvillea01_white']
TREES = ['plants_me_tree_orange01', 'plants_me_tree_oak03', 'plants_me_tree_cypress01']
TABLE = 'objects_un_t02table01'
TREE_BLOCK = {'plants_me_tree_orange01': 0.5, 'plants_me_tree_oak03': 0.7, 'plants_me_tree_cypress01': 0.7}


def main():
    L = json.load(open(LAYOUT))
    world = json.load(open(os.path.join(ROOT, 'game/data/world.json')))
    reg = next(r for r in world['regions'] if r['id'] == 'kanto')
    rox, roz = reg['origin']
    npz = np.load(os.path.join(ROOT, 'build/world/kanto.npz'))
    h, splat = npz['h'], npz['splat']
    water = npz['water']
    models = L['models']
    rng = random.Random(91)

    def grid(x, z):
        gx, gz = int(round(x - rox)), int(round(z - roz))
        return min(max(gz, 0), h.shape[0] - 1), min(max(gx, 0), h.shape[1] - 1)

    def ground(x, z):
        return float(h[grid(x, z)])

    def paved(x, z):
        gz, gx = grid(x, z)
        if gz >= splat.shape[0] or gx >= splat.shape[1]:
            return False
        s = splat[gz, gx]
        return (s[0] == L_PAVE and s[2] > 110) or (s[1] == L_PAVE and s[3] > 110)

    def wet(x, z):
        gz, gx = grid(x, z)
        w = water[min(gz // 2, water.shape[0] - 1), min(gx // 2, water.shape[1] - 1)]
        return ground(x, z) < 0.6 or (not np.isnan(w) and w > ground(x, z) - 0.3)

    # every building as an oriented box (model bounds turned by the house's rot), and every door
    boxes, doors = [], []
    for hs in L['houses']:
        b = models.get(hs['model'])
        if not b:
            continue
        r = float(hs.get('rot', 0.0))
        boxes.append((hs['pos'][0], hs['pos'][2], r, b['min'][0], b['max'][0], b['min'][2], b['max'][2]))
        if 'door' in hs:
            doors.append((hs['door'][0], hs['door'][1], hs['key']))

    def in_box(x, z, margin, skip=None):
        for i, (bx, bz, r, x0, x1, z0, z1) in enumerate(boxes):
            if i == skip:
                continue
            dx, dz = x - bx, z - bz
            u = dx * math.cos(r) - dz * math.sin(r)        # into the model's own axes (Basis(UP, r) inverse)
            v = dx * math.sin(r) + dz * math.cos(r)
            if x0 - margin < u < x1 + margin and z0 - margin < v < z1 + margin:
                return True
        return False

    spots = [(p['pos'][0], p['pos'][2]) for p in L['people'] if not p.get('room')] + \
            [(s['pos'][0], s['pos'][2]) for s in L.get('signs', []) if not s.get('room')]

    def clear(x, z, own, key, r=0.8):
        if paved(x, z) or wet(x, z) or in_box(x, z, 0.4, own):
            return False
        if any(math.hypot(x - dx, z - dz) < 2.5 for dx, dz, k in doors if k != key):
            return False
        if any(math.hypot(x - sx, z - sz) < r + 0.6 for sx, sz in spots):
            return False
        return True

    decor = [d for d in L.get('decor', []) if not d.get('yard')]
    blocks = [b for b in L.get('blocks', []) if len(b) < 4]          # [x, z, r]; yard ones carry a 4th field
    n_house = 0
    for i, hs in enumerate(L['houses']):
        if hs.get('kind') != 'house' or hs['model'] not in models or 'door' not in hs:
            continue
        b = models[hs['model']]
        r = float(hs.get('rot', 0.0))
        fx, fz = math.sin(r), math.cos(r)                          # the house's front (+z turned by rot)
        rx, rz = math.cos(r), -math.sin(r)                         # its right (+x turned)
        px, pz = hs['pos'][0], hs['pos'][2]
        hw0, hw1, zb, zf = b['min'][0], b['max'][0], b['min'][2], b['max'][2]
        du = (hs['door'][0] - px) * rx + (hs['door'][1] - pz) * rz   # the door along the front

        def at(u, v):
            return px + rx * u + fx * v, pz + rz * u + fz * v

        def put(model, u, v, turn=0.0, scale=1.0, block=None):
            x, z = at(u, v)
            d = {"model": model, "pos": [round(x, 2), round(ground(x, z), 2), round(z, 2)],
                 "rot": round(r + turn, 3), "scale": round(scale, 2), "town": hs.get('town', ''), "yard": True}
            if block:
                d["block"] = block
            decor.append(d)

        def hedge_line(u0, v0, u1, v1, inward):
            """Hedge segments from (u0, v0) to (u1, v1); `inward` = which side of the line the 1.25 m depth goes."""
            ln = math.hypot(u1 - u0, v1 - v0)
            n = int(ln // HEDGE_LEN)
            if n == 0:
                return 0
            eu, ev = (u1 - u0) / ln, (v1 - v0) / ln
            # world direction of the line, and the model turn that lays its +x along it
            wx, wz = rx * eu + fx * ev, rz * eu + fz * ev
            th = math.atan2(-wz, wx)
            # the model's depth runs toward its -z: Basis(UP, th) * (0, 0, -1) = (-sin th, -cos th)
            dzx, dzz = -math.sin(th), -math.cos(th)
            nu, nv = inward
            iwx, iwz = rx * nu + fx * nv, rz * nu + fz * nv
            flip = (dzx * iwx + dzz * iwz) < 0          # depth points outward: start from the far end turned round
            placed = 0
            for k in range(n):
                a = (k + 0.5) * ln / n
                cu, cv = u0 + eu * a, v0 + ev * a
                cx, cz = at(cu, cv)
                if not all(clear(*at(u0 + eu * (k * ln / n + t * HEDGE_LEN), v0 + ev * (k * ln / n + t * HEDGE_LEN)),
                                 i, hs['key'], 0.3) for t in (0.0, 0.5, 1.0)):
                    continue
                su, sv = u0 + eu * k * ln / n, v0 + ev * k * ln / n
                tth = th
                if flip:
                    su, sv = su + eu * HEDGE_LEN, sv + ev * HEDGE_LEN
                    tth = th + math.pi
                sx, sz = at(su, sv)
                decor.append({"model": HEDGE, "pos": [round(sx, 2), round(ground(cx, cz), 2), round(sz, 2)],
                              "rot": round(tth, 3), "scale": 1.0, "town": hs.get('town', ''), "yard": True})
                for t in range(4):                                  # walls you can't walk through, 1 m apart
                    bu = u0 + eu * (k * ln / n + 0.3 + t * 0.85) + nu * 0.6
                    bv = v0 + ev * (k * ln / n + 0.3 + t * 0.85) + nv * 0.6
                    bx, bz = at(bu, bv)
                    blocks.append([round(bx, 2), round(bz, 2), 0.65, 1])
                placed += 1
            return placed

        lu, ru = hw0 - 0.6, hw1 + 0.6                     # the yard's sides, just outside the walls
        vf = zf + YARD
        got = 0
        got += hedge_line(lu, zf + 0.3, lu, vf, (1, 0))           # left side, depth into the yard
        got += hedge_line(ru, zf + 0.3, ru, vf, (-1, 0))          # right side
        gap0, gap1 = du - 1.8, du + 1.8                           # the front, with the path's gap at the door
        got += hedge_line(lu, vf, gap0, vf, (0, -1))
        got += hedge_line(gap1, vf, ru, vf, (0, -1))
        # pots by the door, shrubs at the front corners, a table in some yards
        for s in (-1, 1):
            u = du + s * 1.7
            if clear(*at(u, zf + 0.7), i, hs['key'], 0.4):
                put(rng.choice(POTS), u, zf + 0.7, rng.uniform(0, 6.28))
        for u in (lu + 1.4, ru - 1.4):
            if abs(u - du) > 2.6 and clear(*at(u, zf + 1.6), i, hs['key'], 1.0):
                put(rng.choice(SHRUBS), u, zf + 1.6, rng.uniform(0, 6.28), rng.uniform(0.85, 1.1), 0.7)
        if rng.random() < 0.55:
            side = rng.choice((-1, 1))
            u = (lu + 2.8) if side < 0 else (ru - 2.8)
            if abs(u - du) > 3.2 and clear(*at(u, zf + 4.2), i, hs['key'], 1.4):
                put(TABLE, u, zf + 4.2, rng.uniform(0, 6.28), 0.8, 0.9)
        # a tree at one back corner (sometimes both)
        corners = [(lu - 2.2, zb + 1.5), (ru + 2.2, zb + 1.5)]
        rng.shuffle(corners)
        for k, (u, v) in enumerate(corners[:1 + (rng.random() < 0.35)]):
            if clear(*at(u, v), i, hs['key'], 2.0):
                t = rng.choice(TREES)
                put(t, u, v, rng.uniform(0, 6.28), rng.uniform(0.9, 1.15), TREE_BLOCK[t])
        n_house += 1 if got else 0
    L['decor'] = decor
    L['blocks'] = blocks
    json.dump(L, open(LAYOUT, 'w'), ensure_ascii=False)
    print('yards for %d houses: %d pieces, %d hedge blocks' % (
        n_house, sum(1 for d in decor if d.get('yard')), sum(1 for b in blocks if len(b) == 4)))


if __name__ == '__main__':
    main()
