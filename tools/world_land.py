#!/usr/bin/env python3
"""The land under a town, readable and writable two ways (used by tools/town_dress.py):

  Land.from_npz(build/world/kanto.npz, origin)   the whole region grid before tools/world_tiles.py cuts it (pipeline mode)
  Land.from_tiles(dir, world.json, x0, z0, x1, z1)   the already cut world tiles (.wt, tools/world_tiles.py's format) that
                                                  a rectangle touches, stitched; save_tiles() re-writes only those files and
                                                  their hashes in world.json (patch mode: nothing outside them changes)

Arrays (world metres; index = (z - oz, x - ox)): h (corners, 1 m), splat (RGBA: layer a, layer b, weight a, weight b),
water (2 m cells, NaN = none), tall / short (grass densities, 0.5 m), trees {model: n x 16 float32 matrices, WORLD metres}.
"""
import hashlib, io, json, os, zlib
import numpy as np
from PIL import Image

TILE = 512
PLANT = {"tall": "plants_me_main_grass01", "short": "plants_me_level_grass01"}


def read_tile(path):
    d = open(path, 'rb').read()
    assert d[:4] == b'WRT1'
    n = int.from_bytes(d[4:8], 'little')
    head = json.loads(d[8:8 + n]); body = d[8 + n:]
    return head, {k: body[o:o + l] for k, (o, l) in head['sections'].items()}


def write_tile(path, sections, header):
    body, offs = bytearray(), {}
    for k, v in sections.items():
        offs[k] = [len(body), len(v)]
        body += v
    header = dict({k: v for k, v in header.items() if k != 'sections'}, sections=offs)
    hb = json.dumps(header, separators=(',', ':')).encode()
    data = b'WRT1' + len(hb).to_bytes(4, 'little') + hb + bytes(body)
    open(path, 'wb').write(data)
    return hashlib.sha1(data).hexdigest()[:12]


class Land:
    def __init__(self):
        self.ox = self.oz = 0
        self.tiles = None

    @classmethod
    def from_npz(cls, npz, origin):
        g = np.load(npz, allow_pickle=False)
        s = cls()
        s.ox, s.oz = origin
        s.h, s.splat, s.water = g['h'].copy(), g['splat'].copy(), g['water'].copy()
        s.tall, s.short = g['tall'].copy(), g['short'].copy()
        s.npz, s.g = npz, g
        s.trees = {}
        return s

    @classmethod
    def from_tiles(cls, tdir, world_json, x0, z0, x1, z1):
        W = json.load(open(world_json))
        s = cls()
        s.world_json, s.tdir, s.W = world_json, tdir, W
        tx0, tz0, tx1, tz1 = int(np.floor(x0 / TILE)), int(np.floor(z0 / TILE)), int(np.floor(x1 / TILE)), int(np.floor(z1 / TILE))
        nx, nz = tx1 - tx0 + 1, tz1 - tz0 + 1
        s.ox, s.oz = tx0 * TILE, tz0 * TILE
        s.h = np.zeros((nz * TILE + 1, nx * TILE + 1), np.float32)
        s.splat = np.zeros((nz * TILE, nx * TILE, 4), np.uint8)
        s.water = np.full((nz * TILE // 2, nx * TILE // 2), np.nan, np.float32)
        s.tall = np.zeros((nz * TILE * 2, nx * TILE * 2), np.uint8); s.short = s.tall.copy()
        s.trees = {}
        s.tiles = {}
        cols = int(W['width']) // TILE
        for j in range(nz):
            for i in range(nx):
                key = "%d_%d" % ((tx0 + i) % cols, tz0 + j)
                p = os.path.join(tdir, key + '.wt')
                if not os.path.exists(p):
                    continue
                head, sec = read_tile(p)
                s.tiles[(i, j)] = (key, head, sec)
                X, Z = i * TILE, j * TILE
                s.h[Z:Z + TILE + 1, X:X + TILE + 1] = np.frombuffer(sec['h'], np.float16).reshape(TILE + 1, TILE + 1)
                s.water[Z // 2:Z // 2 + 256, X // 2:X // 2 + 256] = np.frombuffer(sec['water'], np.float16).reshape(256, 256)
                s.splat[Z:Z + TILE, X:X + TILE] = np.asarray(Image.open(io.BytesIO(sec['splat'])).convert('RGBA'))
                for k, name in PLANT.items():
                    if 'plant_' + name in sec:
                        a = np.frombuffer(zlib.decompress(sec['plant_' + name]), np.uint8).reshape(TILE * 2, TILE * 2)
                        getattr(s, k)[Z * 2:(Z + TILE) * 2, X * 2:(X + TILE) * 2] = a
                for k, v in sec.items():
                    if k.startswith('obj_'):
                        m = np.frombuffer(v, np.float32).reshape(-1, 16).copy()
                        m[:, 12] += s.ox + X; m[:, 14] += s.oz + Z
                        s.trees.setdefault(k[4:], []).extend(m)
        return s

    # --- queries (world metres) ---
    def ij(self, x, z):
        return (min(max(int(np.floor(z - self.oz)), 0), self.splat.shape[0] - 1),
                min(max(int(np.floor(x - self.ox)), 0), self.splat.shape[1] - 1))

    def ground(self, x, z):
        fx = min(max(x - self.ox, 0.0), self.h.shape[1] - 1.001); fz = min(max(z - self.oz, 0.0), self.h.shape[0] - 1.001)
        i, j = int(fx), int(fz); u, v = fx - i, fz - j
        h = self.h
        return float((h[j, i] * (1 - u) + h[j, i + 1] * u) * (1 - v) + (h[j + 1, i] * (1 - u) + h[j + 1, i + 1] * u) * v)

    def slope(self, x, z, d=1.0):
        return max(abs(self.ground(x + d, z) - self.ground(x - d, z)), abs(self.ground(x, z + d) - self.ground(x, z - d))) / (2 * d)

    def water_at(self, x, z):
        j = min(max(int((z - self.oz) / 2), 0), self.water.shape[0] - 1); i = min(max(int((x - self.ox) / 2), 0), self.water.shape[1] - 1)
        return float(self.water[j, i])

    def wet(self, x, z, deep=0.3):
        """Under water (river / lake surface over the ground, or below sea level)."""
        g = self.ground(x, z)
        w = self.water_at(x, z)
        return g < 0.25 or (not np.isnan(w) and g < w - deep)

    def layer(self, x, z):
        j, i = self.ij(x, z)
        a, b, wa, wb = (int(v) for v in self.splat[j, i])
        return a if wa >= wb else b

    def paint(self, x, z, layer, radius, soft=0.6, strength=1.0):
        """Paint a ground layer as a disc with a soft edge (the second layer + weights carry the blend)."""
        r = radius + soft
        j0, j1 = int(np.floor(z - r - self.oz)), int(np.ceil(z + r - self.oz))
        i0, i1 = int(np.floor(x - r - self.ox)), int(np.ceil(x + r - self.ox))
        for j in range(max(j0, 0), min(j1 + 1, self.splat.shape[0])):
            for i in range(max(i0, 0), min(i1 + 1, self.splat.shape[1])):
                d = np.hypot(i + 0.5 + self.ox - x, j + 0.5 + self.oz - z)
                t = 1.0 if d <= radius else (0.0 if d >= r else 1.0 - (d - radius) / soft)
                t *= strength
                if t <= 0:
                    continue
                a, b, wa, wb = (int(v) for v in self.splat[j, i])
                cur_l, cur_w = (a, wa) if wa >= wb else (b, wb)      # the dominant layer underneath
                if cur_l == layer:
                    self.splat[j, i] = (layer, layer, 255, 0)
                    continue
                if a == layer or b == layer:                          # already partly this layer: only raise it
                    old = (wa if a == layer else wb) / 255.0
                    t = max(t, old)
                    under = b if a == layer else a
                else:
                    under = cur_l
                self.splat[j, i] = (layer, under, int(round(255 * t)), 255 - int(round(255 * t)))

    # --- saving ---
    def save_tiles(self, tag=None):
        idx = self.W['tiles']
        changed = []
        for (i, j), (key, head, sec) in self.tiles.items():
            X, Z = i * TILE, j * TILE
            sec = dict(sec)
            b = io.BytesIO()
            Image.fromarray(self.splat[Z:Z + TILE, X:X + TILE], 'RGBA').save(b, 'PNG', optimize=True)
            old = np.asarray(Image.open(io.BytesIO(sec['splat'])).convert('RGBA'))
            if not np.array_equal(old, self.splat[Z:Z + TILE, X:X + TILE]):
                sec['splat'] = b.getvalue()
            for k, name in PLANT.items():
                a = np.ascontiguousarray(getattr(self, k)[Z * 2:(Z + TILE) * 2, X * 2:(X + TILE) * 2])
                had = zlib.decompress(sec['plant_' + name]) if 'plant_' + name in sec else bytes(a.size)
                if had != a.tobytes():
                    sec['plant_' + name] = zlib.compress(a.tobytes(), 9)
            for k in [k for k in sec if k.startswith('obj_')]:
                del sec[k]
            for name, ms in self.trees.items():
                ms = np.asarray(ms, np.float32).reshape(-1, 16)
                inside = (ms[:, 12] >= self.ox + X) & (ms[:, 12] < self.ox + X + TILE) & (ms[:, 14] >= self.oz + Z) & (ms[:, 14] < self.oz + Z + TILE)
                if inside.any():
                    m = ms[inside].copy(); m[:, 12] -= self.ox + X; m[:, 14] -= self.oz + Z
                    sec['obj_' + name] = m.astype(np.float32).tobytes()
            hh = self.h[Z:Z + TILE + 1, X:X + TILE + 1].astype(np.float32)
            if hh.astype(np.float16).tobytes() != self.tiles[(i, j)][2]['h']:
                sec['h'] = hh.astype(np.float16).tobytes()
                sec['lod1'] = hh[::4, ::4].astype(np.float16).tobytes()
                sec['lod2'] = hh[::16, ::16].astype(np.float16).tobytes()
            ww = self.water[Z // 2:Z // 2 + 256, X // 2:X // 2 + 256].astype(np.float16).tobytes()
            if ww != self.tiles[(i, j)][2]['water']:
                sec['water'] = ww
            orig = self.tiles[(i, j)][2]
            if all(orig.get(k) == v for k, v in sec.items()) and set(orig) == set(sec):
                continue
            if tag:
                head = dict(head, dress=sorted(set(head.get('dress', []) + [tag])))
            idx[key] = write_tile(os.path.join(self.tdir, key + '.wt'), sec, head)
            changed.append(key)
        if changed:
            json.dump(self.W, open(self.world_json, 'w'), indent=1)
        return changed

    def resnap_trees(self, x0, z0, x1, z1):
        """Put the tiles' trees inside a box back on the ground (after the land under them was reshaped); drop drowned ones."""
        for name in list(self.trees):
            keep = []
            for m in self.trees[name]:
                if x0 <= m[12] <= x1 and z0 <= m[14] <= z1:
                    if self.wet(float(m[12]), float(m[14]), 0.0):
                        continue
                    m = np.array(m, np.float32); m[13] = self.ground(float(m[12]), float(m[14]))
                keep.append(m)
            self.trees[name] = keep

    def save_npz(self):
        d = {k: self.g[k] for k in self.g.files}
        d.update(h=self.h, splat=self.splat, water=self.water, tall=self.tall, short=self.short)
        np.savez_compressed(self.npz, **d)
