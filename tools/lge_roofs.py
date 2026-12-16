#!/usr/bin/env python3
"""A "top of everything solid" grid per Kanto world chunk, so the field camera stops short of roofs and cliffs.

    python3 tools/lge_roofs.py <assets (pk/v1)>

The walk grid only says a cell is blocked, not how tall the thing there is, so the camera's pull-in (pk_field.gd
_cam_room) let it sit inside house roofs, above all in battles, which turn it toward the foe. Let's Go's houses are part
of each piece's own model (ground.glb), so this rasterises that model from above: per 1 m cell, the highest point of any
triangle over it, leaving out the surfaces you see through or that the game fades (trees, grass cards, tall grass,
water, shadow-only cards). Written into chunk.json as "roof" {origin, cell, w, h, top: base64(zlib(uint16 decimetres +
1000))}, 0 = nothing. Only Let's Go's own chunks (areas area01..area10 + forest; composed regions are left alone),
and every room at the assets' top level (<room>/map.json: the same grid, so the talk / event cameras and the field camera
stop short of walls and furniture indoors too; light cones and drop shadows left out). Safe to run again.
"""
import base64
import glob
import json
import os
import struct
import sys
import zlib

import numpy as np

SKIP = ('Tree', 'Grass', 'Water', 'ShadowOnly', 'ForestShadow')
SKIP_NAMES = ('comlight', 'shadow', 'glow')     # rooms: light cones, drop shadows
CELL = 1.0
CT = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}


def glb(path):
    b = open(path, 'rb').read()
    n = struct.unpack_from('<I', b, 12)[0]
    j = json.loads(b[20:20 + n])
    o = 20 + n
    binlen = struct.unpack_from('<I', b, o)[0]
    data = b[o + 8:o + 8 + binlen]

    def acc(i):
        a = j['accessors'][i]
        bv = j['bufferViews'][a['bufferView']]
        off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
        dt = CT[a['componentType']]
        k = NC[a['type']]
        stride = bv.get('byteStride', 0)
        if stride and stride != k * np.dtype(dt).itemsize:
            raw = np.frombuffer(data, np.uint8, count=stride * a['count'], offset=off).reshape(a['count'], stride)
            return raw[:, :k * np.dtype(dt).itemsize].copy().view(dt).reshape(a['count'], k)
        return np.frombuffer(data, dt, count=a['count'] * k, offset=off).reshape(a['count'], k)
    mats = [m.get('name', '') for m in j.get('materials', [])]
    for node in j.get('nodes', []):
        if 'mesh' not in node or any(k in node for k in ('matrix', 'rotation', 'scale', 'translation')):
            continue                      # lge_field writes pieces in world metres with no node transforms
        for pr in j['meshes'][node['mesh']]['primitives']:
            if pr.get('mode', 4) != 4 or 'indices' not in pr:
                continue
            yield (mats[pr['material']] if 'material' in pr else ''), acc(pr['attributes']['POSITION']), \
                acc(pr['indices']).reshape(-1, 3)


def roof(root, d):
    shaders = {k: v.get('shader', '') for k, v in d.get('materials', {}).items()}
    tris = []
    for pc in d.get('pieces', []):
        p = os.path.join(root, pc['file'])
        if not os.path.isfile(p):
            continue
        for mat, pos, idx in glb(p):
            if any(s in shaders.get(mat, '') for s in SKIP) or any(k in mat.lower() for k in SKIP_NAMES):
                continue
            tris.append(pos[idx])
    if not tris:
        return None
    t = np.concatenate(tris).astype(np.float64)
    lo = np.floor(t[:, :, [0, 2]].reshape(-1, 2).min(0))
    hi = np.ceil(t[:, :, [0, 2]].reshape(-1, 2).max(0))
    w, h = int((hi[0] - lo[0]) / CELL) + 1, int((hi[1] - lo[1]) / CELL) + 1
    top = np.full((h, w), -1e9)
    xs = lo[0] + (np.arange(w) + 0.5) * CELL
    zs = lo[1] + (np.arange(h) + 0.5) * CELL
    for p in t:
        x0, x1 = p[:, 0].min(), p[:, 0].max()
        z0, z1 = p[:, 2].min(), p[:, 2].max()
        i0, i1 = max(0, int((x0 - lo[0]) / CELL)), min(w, int((x1 - lo[0]) / CELL) + 1)
        j0, j1 = max(0, int((z0 - lo[1]) / CELL)), min(h, int((z1 - lo[1]) / CELL) + 1)
        sub = top[j0:j1, i0:i1]
        if (x1 - x0) < CELL * 1.5 and (z1 - z0) < CELL * 1.5:
            np.maximum(sub, p[:, 1].max(), out=sub)       # small (or upright) triangles: their cells, highest point
            continue
        X, Z = np.meshgrid(xs[i0:i1], zs[j0:j1])
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = p
        dd = (bz - cz) * (ax - cx) + (cx - bx) * (az - cz)
        if abs(dd) < 1e-9:
            np.maximum(sub, p[:, 1].max(), out=sub)
            continue
        l1 = ((bz - cz) * (X - cx) + (cx - bx) * (Z - cz)) / dd
        l2 = ((cz - az) * (X - cx) + (ax - cx) * (Z - cz)) / dd
        l3 = 1 - l1 - l2
        m = (l1 >= -0.3) & (l2 >= -0.3) & (l3 >= -0.3)      # a little past the edge: a cell a roof only half covers
        y = np.where(m, l1 * ay + l2 * by + l3 * cy, -1e9)
        np.maximum(sub, y, out=sub)
    q = np.where(top < -1e8, 0, np.clip(np.round(top * 10) + 1000, 1, 65535)).astype(np.uint16)
    return {'origin': [float(lo[0]), float(lo[1])], 'cell': CELL, 'w': w, 'h': h,
            'top': base64.b64encode(zlib.compress(q.tobytes(), 9)).decode()}


def main():
    out = sys.argv[1]
    n = 0
    for f in sorted(glob.glob(os.path.join(out, 'world', '*', 'chunk.json'))):
        d = json.load(open(f))
        a = str(d.get('area', ''))
        if not (a.startswith('area') and a[4:].isdigit()) and a != 'forest':
            continue
        r = roof(out, d)
        if r is None or d.get('roof') == r:
            continue
        d['roof'] = r
        json.dump(d, open(f, 'w'), separators=(',', ':'))
        n += 1
    m = 0
    for f in sorted(glob.glob(os.path.join(out, '*', 'map.json'))):
        d = json.load(open(f))
        r = roof(out, d)
        if r is None or d.get('roof') == r:
            continue
        d['roof'] = r
        json.dump(d, open(f, 'w'), separators=(',', ':'))
        m += 1
    print('roof grids written:', n, 'chunks,', m, 'rooms')


if __name__ == '__main__':
    main()
