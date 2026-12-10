#!/usr/bin/env python3
"""Dress a town (WORLD_DRESSING_PLAN.md steps 2-4): fences, yards, paths, commons, tree line, shore and ground detail.

    python3 tools/town_dress.py <town> [--tiles build/world/v1 | --npz build/world/kanto.npz] [--dry]

Reads game/assets/sv/world_layout.json (houses, doors, people, signs), game/data/village_props.json (tools/
sv_village_props.py), tools/town_recipes/<town>.json and build/world/kanto_lines.json (Let's Go's own fence lines,
tools/lge_kanto_lines.py). Writes, for that town only:
  layout "decor"    the props (marked "dress": <town>; the town's old kanto_yards.py pieces are removed)
  layout "walls"    [x1, z1, x2, z2, half thickness, town] segments you can't walk through (fences, benches' backs...)
  layout "blocks"   circles [x, z, r, 2, town] for round things (barrels, the fountain, tree trunks)
  layout "anchors"  {town: {name: [x, y, z, heading]}} named places people's routines refer to (bench:1, bed:2, gate:<house>,
                    door:<house>, well, board, jetty_end, lamp:3 ...)
  the land          ground layers (paved street middles, worn shoulders, soil under beds and paths, sand at the shore),
                    short grass cleared off streets, the tree line (as the tiles' own trees).
Run it through tools/dress_all.py (patch mode: it copies the undressed base tiles first, then runs every recipe once).
Two ways to reach the land: --npz edits the region grid before tools/world_tiles.py cuts it (the full rebuild: lge_kanto
-> world_tiles -> lge_kanto_towns -> town_dress --npz -> world_tiles ...); --tiles (default) patches the already cut
tiles the town touches and their hashes in game/data/world.json, so nothing outside the town changes.

Rules, in order (each prop is seeded by its house key / name, so a re-run gives the same town):
 1 ground: recipe streets (paved middle, worn shoulders).   2 Let's Go's fence lines -> fence pieces.
 3 lots: each house's rectangle (footprint + front yard up to FRONT m or the street + SIDE + BACK), fenced where the
   recipe says, a gate gap at the door path; nothing within CLEAR m of a door, sign or person, on a street, in water, on a
   slope or in a building.   4 path: soil strip + stepping stones door -> gate.   5 front set: mailbox + lamp at the gate,
   pots at the door, a bench or table, raised beds with crops.   6 back set: laundry or woodpile, barrel / crates, a tree.
 7 commons: the recipe's own pieces (fountain, boards, benches, cart, garden plots, jetty, boat) and street lamps every
   LAMP_EVERY m.   8 edge: two rows of trees on the recipe's sides with bushes between, gaps at exits; reeds / rocks at
   the water.   9 scatter: small plants and stones on lawns.   10 validation (fails the run): a 0.5 m flood fill from the
   start reaches every door, sign, anchor people use and exit; props <= the recipe's budget.
"""
import hashlib
import json
import math
import os
import random
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from world_land import Land
import land_relief

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
LAYOUT = os.path.join(ROOT, 'game/assets/sv/world_layout.json')
WORLD = os.path.join(ROOT, 'game/data/world.json')
L_LAWN, L_PAVE, L_WORN, L_SOIL, L_SAND, L_PATH = 11, 52, 21, 14, 16, 20
FRONT, SIDE, BACK, CLEAR, GATE = 6.5, 2.0, 4.0, 2.0, 2.1
LAMP_EVERY = 14.0
TRUNK = {'plants_me_tree_orange01': 0.5, 'plants_me_tree_oak03': 0.7, 'plants_me_tree_cypress01': 0.7}


def seed_of(*parts):
    return int(hashlib.md5('|'.join(str(p) for p in parts).encode()).hexdigest()[:8], 16)


class Dresser:
    def __init__(self, town, land, L, props, recipe, lines):
        self.town, self.land, self.L, self.P, self.R = town, land, L, props, recipe
        self.lines = lines
        self.decor, self.walls, self.blocks, self.anchors = [], [], [], {}
        self.houses = [h for h in L['houses'] if h.get('town') == town and h.get('kind') != 'prop']
        self.boxes = [self.house_box(h) for h in self.houses]
        self.clear = []                    # [x, z, r] nothing may stand here (doors, signs, people)
        for h in self.houses:
            if 'door' in h:
                self.clear.append((h['door'][0], h['door'][1], CLEAR))
        for s in L.get('signs', []):
            if s.get('town') == town and 'room' not in s:
                self.clear.append((s['pos'][0], s['pos'][2], 1.3))
        self.street_segs = []              # (x1, z1, x2, z2, half width)
        self.lots = []                     # world polygons (as local-rect descriptions) already taken
        self.count = {}
        self.fence_model = recipe.get('fence', 'objects_un_t01fence02')
        self.off = []                      # the town's own decor this run takes out (kept in layout decor_off to restore)
        self.decks = []

    # ---- geometry helpers ------------------------------------------------------------------------------------
    def house_box(self, h):
        m = self.L['models'][h['model']]
        return dict(h=h, a=float(h.get('rot', 0.0)), mn=m['min'], mx=m['max'], px=h['pos'][0], pz=h['pos'][2])

    @staticmethod
    def to_world(b, lx, lz):
        ca, sa = math.cos(b['a']), math.sin(b['a'])
        return b['px'] + lx * ca + lz * sa, b['pz'] - lx * sa + lz * ca

    @staticmethod
    def to_local(b, x, z):
        ca, sa = math.cos(b['a']), math.sin(b['a'])
        dx, dz = x - b['px'], z - b['pz']
        return dx * ca - dz * sa, dx * sa + dz * ca

    def in_building(self, x, z, margin=0.4):
        for b in self.boxes:
            lx, lz = self.to_local(b, x, z)
            if b['mn'][0] - margin <= lx <= b['mx'][0] + margin and b['mn'][2] - margin <= lz <= b['mx'][2] + margin:
                return True
        return False

    def on_street(self, x, z, margin=0.0):
        for x1, z1, x2, z2, hw in self.street_segs:
            if seg_dist(x, z, x1, z1, x2, z2) < hw + margin:
                return True
        return False

    def cleared(self, x, z, r=0.0):
        return any(math.hypot(x - cx, z - cz) < cr + r for cx, cz, cr in self.clear)

    def free(self, x, z, r=0.3, street=True, slope=0.35):
        """May a prop of footprint radius r stand here?"""
        if self.land.wet(x, z) or self.land.slope(x, z) > slope:
            return False
        if self.in_building(x, z, 0.3 + r * 0.5) or self.cleared(x, z, r * 0.5):
            return False
        if street and self.on_street(x, z, r * 0.6):
            return False
        for d in self.decor:
            if d.get('cat') == 'edge':
                continue
            if d.get('_r') and math.hypot(x - d['pos'][0], z - d['pos'][2]) < d['_r'] + r:
                return False
        return True

    # ---- placing ------------------------------------------------------------------------------------------------
    def put(self, model, x, z, rot=0.0, scale=1.0, cat=None, block=None, y=None, r=None, lift=0.0, wall=None, check=True):
        p = self.P.get(model, {})
        rr = (p.get('r', 0.4) * scale) if r is None else r
        if check and not self.free(x, z, min(rr, 1.2)):
            return None
        yy = self.land.ground(x, z) + lift if y is None else y
        d = {"model": model, "pos": [round(x, 2), round(yy, 2), round(z, 2)], "rot": round(rot % (2 * math.pi), 4),
             "scale": round(scale, 3), "town": self.town, "dress": self.town, "cat": cat or p.get('cat', 'prop'), "_r": rr * 0.8}
        if block:
            d["block"] = round(block, 2)
        self.decor.append(d)
        self.count[d['cat']] = self.count.get(d['cat'], 0) + 1
        if wall:                            # an oriented bar across the model's long side
            half = wall
            ca, sa = math.cos(rot), math.sin(rot)
            self.walls.append([round(x - ca * half, 2), round(z + sa * half, 2), round(x + ca * half, 2), round(z - sa * half, 2),
                               0.3, self.town])
        return d

    def anchor(self, name, x, z, heading=0.0, y=None):
        self.anchors[name] = [round(x, 2), round(self.land.ground(x, z) if y is None else y, 2), round(z, 2), round(heading, 3)]

    # ---- 0 relief ---------------------------------------------------------------------------------------------
    def relief(self):
        """Shape the land (tools/land_relief.py ops from the recipe), give every building a level pad at its own height
        (raised lots on a sloping town), then put everything that stands on the land back on it."""
        ops = self.R.get('relief', [])
        land_relief.apply(self.land, [o for o in ops if o['op'] != 'rock'])
        for b in self.boxes:
            cs = [self.to_world(b, lx, lz) for lx in (b['mn'][0], b['mx'][0]) for lz in (b['mn'][2], b['mx'][2])]
            rect = [min(c[0] for c in cs) - 0.8, min(c[1] for c in cs) - 0.8, max(c[0] for c in cs) + 0.8, max(c[1] for c in cs) + 0.8]
            y = land_relief.level(self.land, {"rect": rect, "y": None, "soft": 2.5})
            b['h']['pos'][1] = round(float(y), 2)
        land_relief.apply(self.land, [o for o in ops if o['op'] == 'rock'])
        x0, z0, x1, z1 = self.R['bounds']
        for s in self.L.get('signs', []):
            if 'room' not in s and x0 <= s['pos'][0] <= x1 and z0 <= s['pos'][2] <= z1:
                s['pos'][1] = round(self.land.ground(s['pos'][0], s['pos'][2]), 2)
        keep = []
        for d in self.L.get('decor', []):
            if x0 <= d['pos'][0] <= x1 and z0 <= d['pos'][2] <= z1:
                if self.land.wet(d['pos'][0], d['pos'][2], 0.0):
                    self.off.append(d)               # the new shoreline took its ground
                    continue
                d['pos'][1] = round(self.land.ground(d['pos'][0], d['pos'][2]), 2)
            keep.append(d)
        self.L['decor'] = keep
        self.land.resnap_trees(x0, z0, x1, z1)

    # ---- 1 ground -----------------------------------------------------------------------------------------------
    def ground(self):
        for st in self.R.get('streets', []):
            pts, w = st['pts'], float(st.get('width', 3.5))
            for (x1, z1), (x2, z2) in zip(pts, pts[1:]):
                self.street_segs.append((x1, z1, x2, z2, w / 2))
                n = max(int(math.hypot(x2 - x1, z2 - z1) / 0.5), 1)
                for k in range(n + 1):
                    t = k / n
                    x, z = x1 + (x2 - x1) * t, z1 + (z2 - z1) * t
                    if self.land.wet(x, z, 0.0):
                        continue
                    self.land.paint(x, z, L_WORN, w / 2 + 0.3, soft=0.9)
            for (x1, z1), (x2, z2) in zip(pts, pts[1:]):
                n = max(int(math.hypot(x2 - x1, z2 - z1) / 0.5), 1)
                for k in range(n + 1):
                    t = k / n
                    x, z = x1 + (x2 - x1) * t, z1 + (z2 - z1) * t
                    if self.land.wet(x, z, 0.0):
                        continue
                    self.land.paint(x, z, st.get('layer', L_PAVE), max(w / 2 - 0.35, 0.6), soft=0.55)
        # the tiles' own trees don't stand in a street (a trail through a grove gets a clear way)
        def near_street(x, z):
            for (x1, z1, x2, z2, hw) in self.street_segs:
                dx, dz = x2 - x1, z2 - z1
                t = max(0.0, min(1.0, ((x - x1) * dx + (z - z1) * dz) / max(dx * dx + dz * dz, 1e-6)))
                if math.hypot(x - x1 - dx * t, z - z1 - dz * t) < hw + 1.8:
                    return True
            return False
        for name in list(self.land.trees):
            self.land.trees[name] = [m for m in self.land.trees[name] if not near_street(float(m[12]), float(m[14]))]
        # kerbs: an edging piece along both sides of the streets that ask for one (ground paint is 1 m a texel and blends,
        # so a street's edge can't be crisp by paint alone)
        for st in self.R.get('streets', []):
            if not st.get('edge'):
                continue
            em = st['edge']; plen = self.P[em]['len']; w = float(st.get('width', 3.5))
            for (x1, z1), (x2, z2) in zip(st['pts'], st['pts'][1:]):
                ln = math.hypot(x2 - x1, z2 - z1)
                ux, uz = (x2 - x1) / ln, (z2 - z1) / ln
                n = max(int(ln / plen), 1)
                for side in (-1, 1):
                    for k in range(n):
                        t = (k + 0.5) * ln / n
                        x, z = x1 + ux * t - uz * side * w / 2, z1 + uz * t + ux * side * w / 2
                        if self.land.wet(x, z) or self.in_building(x, z, 0.2) or self.cleared(x, z) or \
                                any(seg_dist(x, z, *o[:4]) < o[4] - 0.15 for o in self.street_segs):
                            continue
                        d = self.put(em, x, z, math.atan2(-uz, ux), 1.0, 'edge', check=False, lift=0.03)
                        d['_r'] = 0.0
                        d['sx'] = round(ln / n / plen, 3)
        # lawn back over the old one-layer streets the recipe doesn't keep
        for rect in self.R.get('lawn', []):
            x0, z0, x1, z1 = rect
            for z in np.arange(z0, z1, 1.0):
                for x in np.arange(x0, x1, 1.0):
                    if not self.on_street(x + 0.5, z + 0.5, float(self.R.get('lawn_margin', 1.6))) and self.land.layer(x + 0.5, z + 0.5) in (L_PAVE, L_WORN) + tuple(self.R.get('lawn_over', ())) \
                            and not self.land.wet(x + 0.5, z + 0.5, 0.0):
                        j, i = self.land.ij(x + 0.5, z + 0.5)
                        self.land.splat[j, i] = tuple(self.R.get('lawn_mix', (L_LAWN, L_LAWN, 255, 0)))
        # short grass off the streets
        for x1, z1, x2, z2, hw in self.street_segs:
            n = max(int(math.hypot(x2 - x1, z2 - z1) / 0.25), 1)
            for k in range(n + 1):
                t = k / n
                x, z = x1 + (x2 - x1) * t, z1 + (z2 - z1) * t
                r = hw + 0.3
                j0, j1 = int((z - r - self.land.oz) * 2), int((z + r - self.land.oz) * 2) + 1
                i0, i1 = int((x - r - self.land.ox) * 2), int((x + r - self.land.ox) * 2) + 1
                self.land.short[max(j0, 0):j1, max(i0, 0):i1] = 0
                self.land.tall[max(j0, 0):j1, max(i0, 0):i1] = 0

    # ---- 2 / 3 fences --------------------------------------------------------------------------------------------
    def fence_run(self, x1, z1, x2, z2, gaps=(), model=None):
        """Fence pieces from (x1, z1) to (x2, z2), skipping `gaps` [(t0, t1) in metres along the run] and bad ground."""
        model = model or self.fence_model
        plen = self.P[model]['len']
        total = math.hypot(x2 - x1, z2 - z1)
        if total < 0.8:
            return 0
        ux, uz = (x2 - x1) / total, (z2 - z1) / total
        rot = math.atan2(-uz, ux)
        # the stretches between gaps
        cuts, at = [], 0.0
        for g0, g1 in sorted(gaps):
            if g0 > at:
                cuts.append((at, min(g0, total)))
            at = max(at, g1)
        if at < total:
            cuts.append((at, total))
        made = 0
        for a, b in cuts:
            if b - a < 0.7:
                continue
            n = max(int(round((b - a) / plen)), 1)
            s = (b - a) / (n * plen)
            if s < 0.6:
                continue
            for k in range(n):
                t = a + (k + 0.5) * (b - a) / n
                x, z = x1 + ux * t, z1 + uz * t
                ok = True
                for e in (-0.45, 0.0, 0.45):            # the piece's middle and both ends
                    ex, ez = x + ux * e * plen * s, z + uz * e * plen * s
                    if self.land.wet(ex, ez) or self.land.slope(ex, ez) > 0.6 or self.in_building(ex, ez, 0.25) \
                            or self.cleared(ex, ez) or self.on_street(ex, ez, -0.2):
                        ok = False
                if not ok:
                    continue
                d = self.put(model, x, z, rot, s, 'fence', check=False, r=0.2)
                d['_r'] = 0.0
                d['sx'] = round(s, 3)                     # stretched along its length only
                if model == self.fence_model and self.R.get('fence_wash'):
                    d['wash'] = self.R['fence_wash']      # painted (Pallet: white)
                d['scale'] = 1.0
                h = plen * s / 2
                self.walls.append([round(x - ux * h, 2), round(z - uz * h, 2), round(x + ux * h, 2), round(z + uz * h, 2), 0.18, self.town])
                made += 1
        return made

    def letsgo_fences(self):
        segs = [list(s) for s in self.lines.get('fences', [])]
        keep = []
        for s in segs:                       # one of two parallel runs half a metre apart (a fence two cells thick)
            dup = False
            for k in keep:
                horiz = abs(s[1] - s[3]) < 0.01
                if horiz and abs(k[1] - k[3]) < 0.01 and abs(s[1] - k[1]) < 0.9 and min(s[2], k[2]) - max(s[0], k[0]) > 1:
                    dup = True
                if not horiz and abs(k[0] - k[2]) < 0.01 and abs(k[1] - k[3]) > 0.01 and abs(s[0] - k[0]) < 0.9 \
                        and min(s[3], k[3]) - max(s[1], k[1]) > 1:
                    dup = True
            if not dup:
                keep.append(s)
        skip = self.R.get('skip_fences', [])
        n = 0
        for s in keep:
            mx, mz = (s[0] + s[2]) / 2, (s[1] + s[3]) / 2
            if any(r[0] <= mx <= r[2] and r[1] <= mz <= r[3] for r in skip):
                continue
            n += self.fence_run(*s)
        return n, len(keep)

    # ---- 3-6 lots -------------------------------------------------------------------------------------------------
    def lot(self, b):
        h = b['h']
        key = h['key']
        spec = dict(self.R.get('lots', {}).get('default', {}), **self.R.get('lots', {}).get(key, {}))
        if spec.get('skip'):
            return
        rng = random.Random(seed_of(self.town, key))
        mn, mx = b['mn'], b['mx']
        dlx, dlz = self.to_local(b, h['door'][0], h['door'][1]) if 'door' in h else (0.0, mx[2])
        fz = mx[2]                                           # front face (local z)
        # front depth: up to FRONT, stopping short of a street or another building
        F = 0.0
        while F < float(spec.get('front', FRONT)):
            x, z = self.to_world(b, dlx, fz + F + 0.5)
            others = [o for o in self.boxes if o is not b]
            hit = self.on_street(x, z, 0.2) or self.land.wet(x, z) or any(
                o['mn'][0] - 1.4 <= self.to_local(o, x, z)[0] <= o['mx'][0] + 1.4 and
                o['mn'][2] - 1.4 <= self.to_local(o, x, z)[1] <= o['mx'][2] + 1.4 for o in others)
            if hit:
                break
            F += 0.25
        x0, x1 = mn[0] - float(spec.get('side', SIDE)), mx[0] + float(spec.get('side', SIDE))
        zb = mn[2] - float(spec.get('back', BACK))
        zf = fz + F
        W = lambda lx, lz: self.to_world(b, lx, lz)
        face = b['a']                                        # the way the front looks (heading: 0 = +z)
        self.anchor('door:' + key, *W(dlx, max(dlz, fz) + 0.9), heading=face)
        boundary = spec.get('boundary', 'fence')
        if boundary != 'none':
            fm = spec.get('fence_model')
            if F >= 2.4:
                # front edge with a gate gap at the door path
                a0, a1 = W(x0, zf), W(x1, zf)
                g = dlx - x0
                self.fence_run(a0[0], a0[1], a1[0], a1[1], gaps=[(g - GATE / 2, g + GATE / 2)], model=fm)
                self.anchor('gate:' + key, *W(dlx, zf + 0.8), heading=face)
                # sides, front part only where the yard is
                for sx in (x0, x1):
                    a0, a1 = W(sx, fz - 0.5), W(sx, zf)
                    self.fence_run(a0[0], a0[1], a1[0], a1[1], model=fm)
            else:
                self.anchor('gate:' + key, *W(dlx, max(dlz, fz) + 1.6), heading=face)
            if spec.get('back_fence', True):
                for sx in (x0, x1):
                    a0, a1 = W(sx, zb), W(sx, mn[2] + 0.5)
                    self.fence_run(a0[0], a0[1], a1[0], a1[1], model=fm)
                a0, a1 = W(x0, zb), W(x1, zb)
                self.fence_run(a0[0], a0[1], a1[0], a1[1], model=fm)
        # 4 path: soil strip + stepping stones from the door to the gate (and on to the street)
        steps = int((F + 1.5) / 1.1)
        for k in range(1, steps + 1):
            lz = max(dlz, fz) + 0.2 + k * 1.1
            x, z = W(dlx, lz)
            if self.land.wet(x, z) or self.in_building(x, z, 0.1) or self.on_street(x, z, -0.3):
                continue
            self.land.paint(x, z, L_SOIL, 0.6, soft=0.6, strength=0.8)
            self.put('objects_un_steppingstone01', x + rng.uniform(-0.08, 0.08), z, face + rng.uniform(-0.5, 0.5), 0.9,
                     'stones', check=False, lift=0.02)
        if spec.get('bare'):
            return
        # 5 front set
        side = 1 if seed_of(key, 'side') % 2 else -1          # which side the seat goes; beds take the other
        if F >= 2.4:
            self.put('objects_un_mailbox01', *W(dlx + 1.25, zf - 0.35), rot=face + math.pi / 2, block=0.3)
            lamp = self.put('objects_un_t01lamp01', *W(dlx - 1.3, zf - 0.3), rot=face, block=0.3)
            if lamp:
                self.anchor('lamp:' + key, *W(dlx - 1.3, zf - 0.3))
        else:                                                # no room for a yard: the lamp stands by the door
            self.put('objects_un_t01lamp01', *W(dlx - 2.2, fz + 0.5), rot=face, block=0.3)
            self.put('objects_un_mailbox01', *W(dlx + 2.2, fz + 0.45), rot=face + math.pi / 2, block=0.3)
        for sgn, pot in ((-1, 'objects_un_pot_geranium01'), (1, 'objects_un_pot_mix01')):
            self.put(pot, *W(dlx + sgn * 1.15, fz + 0.45), rot=rng.uniform(0, 6.28), cat='pot', block=0.4)
        if F >= 4.0:
            sx = dlx + side * max((x1 - x0) * 0.27, 2.6)
            if seed_of(key, 'seat') % 2:
                d = self.put('objects_un_bench01', *W(sx, fz + 1.0), rot=face, wall=0.8)
                if d:
                    self.anchor('bench:' + key, *W(sx, fz + 1.75), heading=face)
            else:
                d = self.put('objects_un_t01house01_tableset01', *W(sx, fz + 1.6), rot=face, block=1.1)
                if d:
                    self.anchor('table:' + key, *W(sx, fz + 2.9), heading=face + math.pi)
            # raised beds with crops on the other side
            bx = dlx - side * max((x1 - x0) * 0.27, 2.6)
            crops = ['objects_un_carrot01', 'plants_un_cabbage01', 'plants_un_garden_tulip01_yellow']
            for k in range(int(spec.get('beds', 2))):
                cx, cz = W(bx - side * k * 2.45, fz + 2.6)
                d = self.put('objects_un_t01house01_farm02', cx, cz, rot=face, block=1.25)
                if not d:
                    continue
                self.land.paint(cx, cz, L_SOIL, 1.6, soft=0.7)
                self.anchor('bed:%s:%d' % (key, k), *W(bx - side * k * 2.45, fz + 2.6 + 1.9), heading=face + math.pi)
                crop = crops[(seed_of(key, 'crop') + k) % len(crops)]
                for ix in (-0.5, 0.0, 0.5):
                    for iz in (-0.7, 0.0, 0.7):
                        px, pz = W(bx - side * k * 2.45 + ix, fz + 2.6 + iz)
                        sc = 1.0 if 'carrot' in crop or 'cabbage' in crop else 0.45
                        if 'cabbage' in crop and (ix, iz) not in ((-0.5, -0.7), (0.5, -0.7), (0.0, 0.0), (-0.5, 0.7), (0.5, 0.7)):
                            continue
                        self.put(crop, px, pz, rot=rng.uniform(0, 6.28), scale=sc, cat='crop', check=False,
                                 y=d['pos'][1] + 0.56)
        # 6 back yard
        if spec.get('back', BACK) >= 3 and spec.get('back_set', True):
            zc = mn[2] - 2.1
            which = seed_of(key, 'back') % 2
            if which:
                self.put('objects_un_t01house01_laundry01', *W((mn[0] + mx[0]) / 2 - 1.5, zc), rot=face, cat='laundry', wall=1.9)
            else:
                self.put('la_objects_area00_obj21', *W((mn[0] + mx[0]) / 2 - 1.5, mn[2] - 0.8), rot=face, cat='woodpile', wall=1.1)
            self.put('objects_un_barrel01', *W(mx[0] - 0.8, mn[2] - 0.8), rot=rng.uniform(0, 6.28), block=0.7)
            self.put('objects_un_woodbox01', *W(mx[0] - 2.1, mn[2] - 0.7), rot=rng.uniform(-0.2, 0.2) + face, block=0.65)
            self.put('objects_un_t03gunnysack01', *W(mx[0] - 3.0, mn[2] - 0.45), rot=face, cat='crate')
            tx, tz = W(x0 + 1.4, zb + 1.3)
            tree = ['plants_me_tree_orange01', 'plants_me_tree_oak03'][seed_of(key, 'tree') % 2]
            self.put(tree, tx, tz, rot=rng.uniform(0, 6.28), scale=rng.uniform(*self.R.get('yard_tree_scale', [0.9, 1.1])), cat='tree', block=TRUNK[tree], r=0.8)

    # ---- 7 commons ---------------------------------------------------------------------------------------------------
    def commons(self):
        for c in self.R.get('commons', []):
            model = c['model']
            x, z = c['at']
            rot = math.radians(c.get('rot', 0.0))
            p = self.P.get(model, {})
            y = c.get('y')
            if c.get('paint') is not None:
                self.land.paint(x, z, int(c['paint']), float(c.get('paint_r', 1.5)), soft=0.8)
            d = self.put(model, x, z, rot, float(c.get('scale', 1.0)), c.get('cat'), block=c.get('block'), y=y,
                         wall=c.get('wall'), check=not c.get('force', False), lift=float(c.get('lift', 0.0)))
            if d is None:
                if c.get('anchor'):            # people are sent to it: it has to exist
                    raise SystemExit('commons piece %s at %s cannot stand there' % (model, c['at']))
                print('  left out (no room there): %s at %s' % (model, c['at']))
                continue
            if c.get('deck'):                      # a platform you can walk on: [x0, z0, x1, z1, y] (sv_world decks)
                self.decks.append([round(v, 2) for v in c['deck']] + [self.town])
            if c.get('anchor'):
                off = c.get('anchor_at', [0.0, 0.0])
                ca, sa = math.cos(rot), math.sin(rot)
                ax, az = x + off[0] * ca + off[1] * sa, z - off[0] * sa + off[1] * ca
                self.anchor(c['anchor'], ax, az, heading=rot + math.radians(c.get('anchor_turn', 0.0)), y=c.get('anchor_y'))
            for extra in c.get('with', []):               # crops on a bed, things on a cart: local offsets
                ca, sa = math.cos(rot), math.sin(rot)
                for ox, oz in extra['at']:
                    ex, ez = x + ox * ca + oz * sa, z - ox * sa + oz * ca
                    self.put(extra['model'], ex, ez, rot + extra.get('rot', 0.0), float(extra.get('scale', 1.0)),
                             extra.get('cat', 'crop'), check=False, y=d['pos'][1] + float(extra.get('up', 0.0)))
        for fb in self.R.get('flower_beds', []):          # a patch of the town's own flowers on turned soil
            rng = random.Random(seed_of(self.town, 'bed', fb['at'][0], fb['at'][1]))
            r = float(fb.get('r', 2.0))
            self.land.paint(fb['at'][0], fb['at'][1], L_SOIL, r * 0.8, soft=0.8, strength=0.7)
            for k in range(int(fb.get('n', 8))):
                a, rr = rng.uniform(0, 6.28), r * math.sqrt(rng.random())
                self.put(fb['models'][k % len(fb['models'])], fb['at'][0] + math.cos(a) * rr, fb['at'][1] + math.sin(a) * rr,
                         rot=rng.uniform(0, 6.28), scale=rng.uniform(0.85, 1.15), cat='flower', r=0.3)
        for fr in self.R.get('fence_runs', []):          # extra runs (a plot's rail fence): [[x, z], ...] corners, gaps by run
            pts = fr['pts']
            for k, ((ax, az), (bx, bz)) in enumerate(zip(pts, pts[1:])):
                self.fence_run(ax, az, bx, bz, gaps=[tuple(g[1:]) for g in fr.get('gaps', []) if g[0] == k], model=fr.get('model'))
        for a in self.R.get('anchors', []):
            self.anchor(a['name'], a['at'][0], a['at'][1], heading=math.radians(a.get('heading', 0.0)), y=a.get('y'))
        # street lamps
        k = 0
        LE = float(self.R.get('lamp_every', LAMP_EVERY))
        dark = [tuple(q) for st in self.R.get('streets', []) if st.get('lamps') is False for q in zip(st['pts'], st['pts'][1:])]
        for x1, z1, x2, z2, hw in self.street_segs:
            ln = math.hypot(x2 - x1, z2 - z1)
            if ln < LE * 0.8 or any(a_[0] == x1 and a_[1] == z1 and b_[0] == x2 and b_[1] == z2 for a_, b_ in dark):
                continue
            ux, uz = (x2 - x1) / ln, (z2 - z1) / ln
            n = max(int(ln / LE), 1)
            for i in range(n):
                t = (i + 0.5) * ln / n
                sgn = 1 if k % 2 else -1
                k += 1
                for s in (sgn, -sgn):
                    x, z = x1 + ux * t - uz * s * (hw + 0.7), z1 + uz * t + ux * s * (hw + 0.7)
                    rot = math.atan2(-uz, ux) + (math.pi / 2 if s > 0 else -math.pi / 2)
                    if any(d['model'] == 'objects_un_t01lamp01' and math.hypot(d['pos'][0] - x, d['pos'][2] - z) < 7 for d in self.decor):
                        break
                    d = self.put(self.R.get('lamp', 'objects_un_t01lamp01'), x, z, rot=rot, cat='street_lamp', block=0.3)
                    if d:
                        self.anchor('lamp:s%d' % k, x, z)
                        break

    # ---- 8 edge -------------------------------------------------------------------------------------------------------
    def edge(self):
        rng = random.Random(seed_of(self.town, 'edge'))
        trees = self.R.get('edge_trees', ['plants_me_tree_oak02', 'plants_me_tree_oak03', 'plants_me_tree_beech04',
                                           'plants_me_tree_oak06'])
        placed = []
        self.new_trees = []
        existing = [(m[12], m[14]) for ms in self.land.trees.values() for m in ms]
        for e in self.R.get('edges', []):
            (x1, z1), (x2, z2) = e['from'], e['to']
            ln = math.hypot(x2 - x1, z2 - z1)
            ux, uz = (x2 - x1) / ln, (z2 - z1) / ln
            nx, nz = -uz * e.get('out', 1), ux * e.get('out', 1)       # pointing away from town
            for row in range(int(e.get('rows', 2))):
                t = rng.uniform(0, 2)
                while t < ln:
                    x = x1 + ux * t + nx * (row * 4.2 + rng.uniform(-0.8, 0.8))
                    z = z1 + uz * t + nz * (row * 4.2 + rng.uniform(-0.8, 0.8))
                    t += float(e.get('every', 4.0)) + rng.uniform(-0.7, 0.7)
                    if any(g[0] <= x <= g[2] and g[1] <= z <= g[3] for g in self.R.get('gaps', [])):
                        continue
                    if self.land.wet(x, z) or self.land.slope(x, z) > 0.9 or self.in_building(x, z, 3.0) \
                            or self.on_street(x, z, 2.5) or self.land.layer(x, z) in (L_PAVE, L_PATH, L_WORN):
                        continue
                    if any(math.hypot(x - px, z - pz) < 3.0 for px, pz in placed + existing):
                        continue
                    placed.append((x, z))
                    self.new_trees.append([round(x, 2), round(z, 2)])
                    a, s = rng.uniform(0, 6.28), rng.uniform(*self.R.get('tree_scale', [0.85, 1.2]))
                    y = self.land.ground(x, z)
                    m = np.array([[math.cos(a) * s, 0, -math.sin(a) * s, 0], [0, s, 0, 0], [math.sin(a) * s, 0, math.cos(a) * s, 0],
                                  [x, y, z, 1]], np.float32).reshape(-1)
                    self.land.trees.setdefault(trees[rng.randrange(len(trees))], []).append(m)
                    self.count['edge_tree'] = self.count.get('edge_tree', 0) + 1
                    j0, j1 = int((z - 2 - self.land.oz) * 2), int((z + 2 - self.land.oz) * 2)
                    i0, i1 = int((x - 2 - self.land.ox) * 2), int((x + 2 - self.land.ox) * 2)
                    self.land.tall[max(j0, 0):j1, max(i0, 0):i1] = 0
            # bushes along the inner row
            t = rng.uniform(0, 3)
            while t < ln:
                x = x1 + ux * t - nx * 1.6 + rng.uniform(-0.6, 0.6); z = z1 + uz * t - nz * 1.6 + rng.uniform(-0.6, 0.6)
                t += rng.uniform(3.5, 6.5)
                if any(g[0] <= x <= g[2] and g[1] <= z <= g[3] for g in self.R.get('gaps', [])):
                    continue
                if self.land.layer(x, z) in (L_PAVE, L_PATH, L_WORN):
                    continue
                self.put(['plants_me_bush01', 'plants_un_shrub01'][rng.randrange(2)], x, z,
                         rot=rng.uniform(0, 6.28), scale=rng.uniform(0.9, 1.3), cat='bush', block=0.6, r=0.7)
        self.edge_trees = placed
        # the shore: sand, reeds and rocks within 3 m of water inside the recipe's shore boxes
        for box in self.R.get('shore', []):
            x0, z0, x1, z1 = box
            for z in np.arange(z0, z1, 1.0):
                for x in np.arange(x0, x1, 1.0):
                    if self.land.wet(x, z, 0.0):
                        continue
                    near = min((math.hypot(dx, dz) for dx in range(-3, 4) for dz in range(-3, 4)
                                if self.land.wet(x + dx, z + dz, 0.0)), default=99)
                    if near > 3.0:
                        continue
                    if near <= 2.0 and not self.on_street(x, z, 0.5):
                        self.land.paint(x, z, L_SAND, 0.8, soft=0.8, strength=0.85)
                    u = rng.random()
                    if u < 0.10:
                        self.put('plants_un_cliffgrass01', x + rng.uniform(-0.4, 0.4), z + rng.uniform(-0.4, 0.4), rot=rng.uniform(0, 6.28),
                                 scale=rng.uniform(0.3, 0.45), cat='reeds', r=0.5)
                    elif u < 0.15 and not self.R.get('no_shore_rocks'):
                        self.put('plants_un_a_w13rock01', x, z, rot=rng.uniform(0, 6.28), scale=rng.uniform(0.25, 0.5), cat='rock',
                                 block=0.5, r=0.6)

    # ---- 9 scatter -------------------------------------------------------------------------------------------------------
    def scatter(self):
        rng = random.Random(seed_of(self.town, 'scatter'))
        box = self.R.get('scatter_box')
        if not box:
            return
        small = self.R.get('scatter', ['plants_un_plant04_green', 'plants_un_plant04_purple', 'plants_un_mushroom01',
                                       'plants_un_plant01', 'plants_un_fallenbranch01_oak01'])
        n = int(self.R.get('scatter_count', 60))
        tries = 0
        while n > 0 and tries < 6000:
            tries += 1
            x, z = rng.uniform(box[0], box[2]), rng.uniform(box[1], box[3])
            if self.land.layer(x, z) != L_LAWN or self.on_street(x, z, 0.8):
                continue
            m = small[rng.randrange(len(small))]
            if self.put(m, x, z, rot=rng.uniform(0, 6.28), scale=rng.uniform(0.9, 1.5), cat='scatter', r=0.25):
                n -= 1

    # ---- 10 validation ---------------------------------------------------------------------------------------------------
    def validate(self, people_spots):
        x0, z0, x1, z1 = self.R['bounds']
        c = 0.5
        w, h = int((x1 - x0) / c), int((z1 - z0) / c)
        blocked = np.zeros((h, w), bool)
        for j in range(h):
            for i in range(w):
                x, z = x0 + (i + 0.5) * c, z0 + (j + 0.5) * c
                blocked[j, i] = self.land.wet(x, z) or self.land.slope(x, z, 0.5) > 1.1 or self.in_building(x, z, -0.3)

        def stamp(x, z, r):
            for j in range(int((z - r - z0) / c), int((z + r - z0) / c) + 1):
                for i in range(int((x - r - x0) / c), int((x + r - x0) / c) + 1):
                    if 0 <= j < h and 0 <= i < w and math.hypot(x0 + (i + 0.5) * c - x, z0 + (j + 0.5) * c - z) < r:
                        blocked[j, i] = True
        R = 0.35                                              # the player's foot radius
        for dk in self.decks:
            for j in range(int((dk[1] - z0) / c), int((dk[3] - z0) / c) + 1):
                for i in range(int((dk[0] - x0) / c), int((dk[2] - x0) / c) + 1):
                    if 0 <= j < h and 0 <= i < w:
                        blocked[j, i] = False
        for d in self.decor:
            if d.get('block'):
                stamp(d['pos'][0], d['pos'][2], d['block'] + R * 0.5)
        for wl in self.walls:
            n = max(int(math.hypot(wl[2] - wl[0], wl[3] - wl[1]) / 0.2), 1)
            for k in range(n + 1):
                stamp(wl[0] + (wl[2] - wl[0]) * k / n, wl[1] + (wl[3] - wl[1]) * k / n, wl[4] + R * 0.5)
        for ms in self.land.trees.values():
            for m in ms:
                if x0 <= m[12] <= x1 and z0 <= m[14] <= z1:
                    stamp(float(m[12]), float(m[14]), 1.0)
        self.walk = dict(x0=x0, z0=z0, cell=c, w=w, h=h, blocked=blocked)
        sx, sz = self.R['start']
        seen = np.zeros_like(blocked)
        stack = [(int((sz - z0) / c), int((sx - x0) / c))]
        if blocked[stack[0]]:
            raise SystemExit('the start %s is blocked' % self.R['start'])
        seen[stack[0]] = True
        while stack:
            j, i = stack.pop()
            for dj, di in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                a, b = j + dj, i + di
                if 0 <= a < h and 0 <= b < w and not seen[a, b] and not blocked[a, b]:
                    seen[a, b] = True
                    stack.append((a, b))
        self.walk['reach'] = seen

        def reached(x, z, r):
            for j in range(int((z - r - z0) / c), int((z + r - z0) / c) + 1):
                for i in range(int((x - r - x0) / c), int((x + r - x0) / c) + 1):
                    if 0 <= j < h and 0 <= i < w and seen[j, i]:
                        return True
            return False
        bad = []
        for hh in self.houses:
            if 'door' in hh and not reached(hh['door'][0], hh['door'][1], 1.5):
                bad.append('door ' + hh['key'])
        for s in self.L.get('signs', []):
            if s.get('town') == self.town and 'room' not in s and not reached(s['pos'][0], s['pos'][2], 1.8):
                bad.append('sign at %s' % s['pos'])
        for name, x, z in people_spots:
            if not reached(x, z, 1.2):
                bad.append('person spot ' + name)
        for e in self.R.get('exits', []):
            if not reached(e['at'][0], e['at'][1], 2.0):
                bad.append('exit ' + e['name'])
        for name, a in self.anchors.items():
            if name.split(':')[0] in ('bench', 'bed', 'gate', 'door', 'well', 'board', 'table', 'spot') and not reached(a[0], a[2], 1.2):
                bad.append('anchor ' + name)
        return bad


def seg_dist(x, z, x1, z1, x2, z2):
    dx, dz = x2 - x1, z2 - z1
    L2 = dx * dx + dz * dz
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((x - x1) * dx + (z - z1) * dz) / L2))
    return math.hypot(x - (x1 + dx * t), z - (z1 + dz * t))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    town = args[0]
    opt = {a: (sys.argv[sys.argv.index(a) + 1] if sys.argv.index(a) + 1 < len(sys.argv) else '') for a in sys.argv if a.startswith('--')}
    recipe = json.load(open(os.path.join(ROOT, 'tools/town_recipes/%s.json' % town)))
    L = json.load(open(LAYOUT))
    props = json.load(open(os.path.join(ROOT, 'game/data/village_props.json')))['props']
    lp = os.path.join(ROOT, 'build/world/kanto_lines.json')
    lines = json.load(open(lp)).get(town, {}) if os.path.exists(lp) else {}
    if not lines:
        lines = recipe.get('lines', {})          # a copy kept in the recipe so the tool runs without Let's Go's files
    x0, z0, x1, z1 = recipe['bounds']
    if '--npz' in opt:
        W = json.load(open(WORLD))
        reg = next(r for r in W['regions'] if r['id'] == 'kanto')
        land = Land.from_npz(opt['--npz'], reg['origin'])
    else:
        tdir = opt.get('--tiles') or os.path.join(ROOT, 'build/world/v1')
        lx0, lz0, lx1, lz1 = x0, z0, x1, z1          # the land it loads also covers everything the relief reaches
        for o in recipe.get('relief', []):
            for r in o.get('rects', []) + ([o['rect']] if 'rect' in o else []):
                lx0, lz0, lx1, lz1 = min(lx0, r[0] - 16), min(lz0, r[1] - 16), max(lx1, r[2] + 16), max(lz1, r[3] + 16)
        land = Land.from_tiles(tdir, WORLD, lx0, lz0, lx1, lz1)
        # heights are reshaped, so a second run on tiles this town already dressed would shape them twice: tiles carry
        # the names of what dressed them, and the way to run is tools/dress_all.py (base tiles, then every recipe once)
        if any(town in head.get('dress', []) for (_k, head, _s) in land.tiles.values()):
            raise SystemExit('%s already dressed these tiles: run tools/dress_all.py (it starts from the base tiles)' % town)
    # start from the town as tools/lge_kanto_towns.py left it: drop earlier dressing and kanto_yards.py's pieces
    L['decor'] = [d for d in L.get('decor', []) if not (d.get('town') == town and (d.get('yard') or d.get('dress')))]
    L['blocks'] = [b for b in L.get('blocks', []) if not (x0 <= b[0] <= x1 and z0 <= b[1] <= z1)]
    L['walls'] = [w for w in L.get('walls', []) if w[5] != town]
    L['decks'] = [d for d in L.get('decks', []) if d[5] != town]
    L['ponds'] = [d for d in L.get('ponds', []) if d[4] != town]
    L['decor'] += L.get('decor_off', {}).pop(town, [])       # what an earlier run took out comes back first
    # the tree line an earlier run planted (kept in the layout so a re-run can take it out of the tiles again)
    old_trees = L.get('dress_trees', {}).get(town, [])
    if old_trees:
        for name in list(land.trees):
            land.trees[name] = [m for m in land.trees[name]
                                if not any(abs(m[12] - t[0]) < 0.02 and abs(m[14] - t[1]) < 0.02 for t in old_trees)]
    L['signs'] = [s for s in L.get('signs', []) if s.get('dress') != town]
    for fix in recipe.get('signs', []):          # a sign's text put right: the sign nearest `near`
        own = [s for s in L.get('signs', []) if s.get('town') == town and 'room' not in s]
        if own:
            s = min(own, key=lambda s: (s['pos'][0] - fix['near'][0]) ** 2 + (s['pos'][2] - fix['near'][1]) ** 2)
            s['lines'] = fix['lines']
    D = Dresser(town, land, L, props, recipe, lines)
    for d in L['decor']:                         # Let's Go's own flowers that the new streets would run over
        pass
    D.relief()
    D.ground()
    on = [d for d in L['decor'] if d.get('town') == town and D.on_street(d['pos'][0], d['pos'][2], 0.2)]
    D.off += on
    L['decor'] = [d for d in L['decor'] if not any(d is o for o in on)]
    own_models = set(d['model'] for d in L['decor'] if d.get('town') == town)
    # ... nor do the world's standard trees (every phone loads them at the start: sv_world.extra_models)
    own_models |= {'plants_me_tree_oak02', 'plants_me_tree_beech04', 'plants_me_tree_oak03', 'plants_me_tree_beech10_cv00',
                   'plants_me_tree_oak06', 'plants_me_tree_cypress01', 'plants_me_tree_palm01', 'plants_me_tree_palm02'}
    n_lg, n_runs = D.letsgo_fences()
    for b in D.boxes:
        D.lot(b)
    D.commons()
    D.edge()
    D.scatter()
    spots = [(p['name'], p['at'][0], p['at'][1]) for p in recipe.get('people_spots', [])]
    bad = D.validate(spots)
    inst = len(D.decor)
    models = sorted(set(d['model'] for d in D.decor) - own_models)      # the town's own flowers cost no new model
    print('%s: %d props in %d models; Let\'s Go fence runs %d -> %d pieces; edge trees %d' % (
        town, inst, len(models), n_runs, n_lg, D.count.get('edge_tree', 0)))
    print('by kind:', dict(sorted(D.count.items())))
    size = sum(props[m]['bytes'] for m in models if m in props and not props[m].get('published'))
    print('new models to download: %.1f MB' % (size / 1e6), '; anchors', len(D.anchors))
    budget = recipe.get('budget', {})
    if inst > budget.get('instances', 450) or len(models) > budget.get('models', 35):
        bad.append('over budget: %d instances, %d models' % (inst, len(models)))
    if bad:
        print('VALIDATION FAILED:')
        for b in bad:
            print('  -', b)
        if '--force' not in opt:
            raise SystemExit(1)
    if '--dry' in opt:
        return
    for d in D.decor:
        d.pop('_r', None)
    L['decor'] += D.decor
    L['walls'] = L.get('walls', []) + D.walls
    L.setdefault('anchors', {})[town] = D.anchors
    for ns in recipe.get('new_signs', []):       # signposts the dressing adds (their board is a commons piece)
        L['signs'].append({"pos": [ns['at'][0], round(land.ground(*ns['at']), 2), ns['at'][1]], "lines": ns['lines'], "town": town, "dress": town})
    L.setdefault('dress_trees', {})[town] = D.new_trees
    L.setdefault('decor_off', {})[town] = D.off
    L['decks'] = L.get('decks', []) + D.decks
    L['ponds'] = L.get('ponds', []) + [q + [town] for q in getattr(D.land, 'ponds', [])]     # inland water the game draws (sv_world _ponds)
    json.dump(L, open(LAYOUT, 'w'), indent=1)
    # the walk grid people path-find on (0.5 m, 1 = can't walk), packed bits
    wk = D.walk
    os.makedirs(os.path.join(ROOT, 'game/data/kanto/walk'), exist_ok=True)
    json.dump({"x0": wk['x0'], "z0": wk['z0'], "cell": wk['cell'], "w": wk['w'], "h": wk['h'],
               "rows": [''.join('1' if (v or not r) else '0' for v, r in zip(row, rr)) for row, rr in zip(wk['blocked'], wk['reach'])]},
              open(os.path.join(ROOT, 'game/data/kanto/walk/%s.json' % town), 'w'))
    if '--npz' in opt:
        land.save_npz()
        print('land grid saved; now run tools/world_tiles.py')
    else:
        print('tiles re-written:', land.save_tiles(town))


if __name__ == '__main__':
    main()
