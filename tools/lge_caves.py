#!/usr/bin/env python3
"""Kanto's caves (Mt. Moon, Rock Tunnel, Diglett's Cave, Seafoam Islands, Victory Road, Cerulean Cave) in the Scarlet look.

    python3 tools/lge_caves.py <Let's Go romfs>

The LAYOUT is Let's Go's (its floors, passages, ledges, ladders and holes); the LOOK is Scarlet's: every rock, cliff and
ground surface of Let's Go's cave models is drawn with Scarlet's own terrain layers (assets/sv/paldea/layers.png: grey
stone 42 / 43 on walls and ceilings, dark earth on floors; pale ice for Seafoam), projected from three sides
(shaders/sv_cave.gdshader), so no Let's Go texture is shown. Let's Go's baked shading (vertex colours) is kept as a soft
darkening. Water stays water; ladders, signboards, lamps, grass tufts and drop shadows are left out.

Let's Go keeps a cave's floors side by side in one coordinate space (bin/archive/field/<area>/<area>NN_00.gfpak, one pack per
floor), so each cave is ONE room here (build/sv/cave_<area>.glb, metres = cm / 100 x SCALE). Its doors come from
placement.gfpak (zone section 4: own position; entry table field 9 = destination area, fields 2 / 3 / 4 = the arrival point
in the destination's coordinates): a door to another floor of the same cave is a jump inside the room, a door to an
outdoor area leads out to that point of the open world, and the outdoor doors leading in are the cave mouths.

Writes game/data/kanto/caves.json: {area: {name, model, floors {zone: {label, level, box}}, warps [{pos, to, label}],
entrances [{world [x, y, z], heading, spawn [x, y, z]}], wild}} (room coordinates in metres; world in Kanto world metres).
"""
import json
import math
import os
import re
import struct
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import la_gfpak            # noqa: E402
import lge_kanto           # noqa: E402
import sv_fb               # noqa: E402
from lge_kanto_towns import find_strings, map_wild, transform, vec        # noqa: E402
from lge_model import bone_world, read_mesh                    # noqa: E402
from sv_model import Glb                                      # noqa: E402

ROOT = os.path.join(HERE, '..')
OUT_DIR = os.path.join(ROOT, 'build/sv')
OUT_JSON = os.path.join(ROOT, 'game/data/kanto/caves.json')
LAYERS = os.path.join(ROOT, 'game/assets/sv/paldea/layers.png')
SCALE = 2.0                 # Let's Go's caves are built for its small chibi party: twice as roomy for Scarlet-sized people

# area: name, floors in order (zone suffix -> label, level), Scarlet layers (wall, wall 2, floor), FireRed encounter keys
CAVES = {
    'r004d01': ('Mt. Moon', [('01', '1F', 0), ('02', 'B1F', -1), ('03', 'B2F', -2)], (42, 43, 14), 'MT_MOON'),
    'r010d01': ('Rock Tunnel', [('01', '1F', 0), ('02', 'B1F', -1)], (42, 43, 15), 'ROCK_TUNNEL'),
    'r011d01': ("Diglett's Cave", [('01', 'Route 2 side', 0), ('02', 'Tunnel', -1), ('03', 'Route 11 side', 0)],
                (40, 41, 14), 'DIGLETTS_CAVE'),
    'r020d01': ('Seafoam Islands', [('01', '1F', 0), ('02', 'B1F', -1), ('03', 'B2F', -2), ('04_1', 'B3F', -3),
                                    ('04_2', 'B3F', -3), ('05_1', 'B4F', -4), ('05_2', 'B4F', -4)], (42, 29, 30), 'SEAFOAM_ISLANDS'),
    'r023d01': ('Victory Road', [('01', '1F', 0), ('02', '2F', 1), ('03', '3F', 2)], (44, 45, 15), 'VICTORY_ROAD'),
    't004d01': ('Cerulean Cave', [('01', '1F', 0), ('02', '2F', 1), ('03', 'B1F', -1)], (42, 43, 15), 'CERULEAN_CAVE'),
}
KEEP = ('Ground', 'Cliff', 'Rock', 'Default')
DROP_MAT = re.compile(r'shadow|comlight|signboard|ladder|window|grass', re.I)
CELL = 6.0                  # metres: geometry merge grid (vertices within 1 mm are welded)


def layer(i):
    im = Image.open(LAYERS)
    w = im.size[0]
    return im.crop((0, i * w, w, (i + 1) * w)).convert('RGB')


def floor_geometry(pk):
    """Every kept triangle of one floor pack: (rock positions n x 3 x 3 cm, colours n x 3 x 3, normals n x 3 x 3), water."""
    p = la_gfpak.Pack(pk)
    rock, rcol, rnrm, water = [], [], [], []
    for i in range(len(p.entries)):
        try:
            r = sv_fb.root(p.data(i))
            meshes, groups, mats = r.vec_table(8), r.vec_table(7), r.vec_table(6)
            world = bone_world(r.vec_table(9))
        except Exception:
            continue
        if not meshes:
            continue
        for g in groups:
            bi, mi = g.scalar(0, 'I'), g.scalar(1, 'I')
            if mi >= len(meshes):
                continue
            try:
                v, polys = read_mesh(meshes[mi])
            except Exception:
                continue
            if 0 not in v:
                continue
            m = world[bi] if bi < len(world) else np.eye(4)
            w = v[0][:, :3] @ m[:3, :3].T + m[:3, 3]
            n = v[1][:, :3] @ m[:3, :3].T if 1 in v else np.tile([0, 1, 0], (len(w), 1)).astype(np.float32)
            col = v[7][:, :3] if 7 in v else np.ones((len(w), 3), np.float32)
            for mat, f in polys:
                if mat >= len(mats) or not len(f):
                    continue
                shader, name = mats[mat].string(1) or '', mats[mat].string(0) or ''
                f = f.reshape(-1, 3)
                if 'Water' in shader:
                    water.append(w[f])
                elif any(k in shader for k in KEEP) and not DROP_MAT.search(name):
                    rock.append(w[f]); rcol.append(col[f]); rnrm.append(n[f])
    cat = lambda a: np.concatenate(a) if a else np.zeros((0, 3, 3), np.float32)
    return cat(rock), cat(rcol), cat(rnrm), cat(water)


GRID = 0.4                 # metres: vertices closer than this merge (phone budget; rock detail below it isn't missed)


def weld(tris, extra=None, grid=0.001):
    """n x 3 x 3 triangles -> (vertices, indices); extra per-corner arrays follow their vertex. With a coarse grid, the
    vertices in one cell merge (vertex clustering) and triangles that collapse are dropped."""
    flat = tris.reshape(-1, 3)
    key = np.floor(flat / grid + 0.5).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    verts = flat[first]
    out = [verts] + [e.reshape(-1, 3)[first] for e in (extra or [])]
    idx = inv.reshape(-1, 3).astype(np.uint32)
    ok = (idx[:, 0] != idx[:, 1]) & (idx[:, 1] != idx[:, 2]) & (idx[:, 0] != idx[:, 2])
    idx = idx[ok]
    idx = np.unique(np.sort(idx, axis=1), axis=0, return_index=True)[1]
    idx = inv.reshape(-1, 3).astype(np.uint32)[ok][np.sort(idx)]
    return out, idx.reshape(-1)


def door_target(e):
    t = e.table(0)
    return [t.scalar(i, 'f', 0.0) for i in (2, 3, 4)], (t.string(9) or '')


def all_zones(romfs):
    """{zone: (area, [(own pos cm, heading deg, dest area, target cm)])} for every zone in placement.gfpak."""
    p = la_gfpak.Pack(os.path.join(romfs, 'bin/archive/field/placement.gfpak'))
    out = {}
    for i in range(len(p.entries)):
        try:
            zs = sv_fb.root(p.data(i)).vec_table(0)
        except Exception:
            continue
        for z in zs:
            zone = next((s for s in find_strings(z) if s.endswith('_zone.gfbcol')), None)
            if not zone:
                continue
            m = re.search(r'model/([a-z0-9_]+)/([a-z0-9_]+?)_00_zone', zone)
            if not m:
                continue
            doors = []
            for e in vec(z, 4):
                (x, y, zz), rot = transform(e)
                tgt, dest = door_target(e)
                doors.append(([x, y, zz], rot[1], dest, tgt))
            out[m.group(2)] = (m.group(1), doors)
    return out


def main():
    romfs = sys.argv[1]
    lay = json.load(open(os.path.join(ROOT, 'game/data/kanto_layout.json')))['areas']
    world = json.load(open(os.path.join(ROOT, 'game/data/world.json')))
    reg = next(r for r in world['regions'] if r['id'] == 'kanto')
    rox, roz = reg['origin']
    npz = np.load(os.path.join(ROOT, 'build/world/kanto.npz'))
    h = npz['h']

    def to_world(area, x, z):
        ox, oz = lay[area]
        gx, gz = lge_kanto.warp(x + ox, z + oz)
        gx, gz = float(gx), float(gz)
        y = float(h[int(np.clip(gz, 0, h.shape[0] - 1)), int(np.clip(gx, 0, h.shape[1] - 1))])
        return [round(rox + gx, 2), round(y, 2), round(roz + gz, 2)]

    def room(p):                    # Let's Go cm -> room metres
        return [round(p[0] / 100.0 * SCALE, 2), round(p[1] / 100.0 * SCALE, 2), round(p[2] / 100.0 * SCALE, 2)]

    zones = all_zones(romfs)
    os.makedirs(OUT_DIR, exist_ok=True)
    caves = {}
    for area, (name, floors, (wall, wall2, ground), wild_key) in CAVES.items():
        rock, cols, nrms, water, info = [], [], [], [], {}
        for suf, label, level in floors:
            pk = os.path.join(romfs, 'bin/archive/field/%s/%s%s_00.gfpak' % (area, area, suf))
            if not os.path.exists(pk):
                print('  missing', pk)
                continue
            r, c, n, wt = floor_geometry(pk)
            if len(r):
                lo, hi = r.reshape(-1, 3).min(0), r.reshape(-1, 3).max(0)
                info[area + suf] = {"label": label, "level": level,
                                         "box": [room(lo)[0], room(lo)[2], room(hi)[0], room(hi)[2]],
                                         "wild": map_wild('MAP_%s_%s' % (wild_key, 'B1F' if area == 'r011d01' else label))}
            rock.append(r); cols.append(c); nrms.append(n); water.append(wt)
        rock = np.concatenate(rock) * (SCALE / 100.0)
        cols = np.concatenate(cols)
        nrms = np.concatenate(nrms)
        water = np.concatenate(water) * (SCALE / 100.0) if any(len(w) for w in water) else np.zeros((0, 3, 3))
        g = Glb()
        floor_img = g.image('floor', layer(ground))
        wall_img = g.image('wall', layer(wall))
        wall2_img = g.image('wall2', layer(wall2))
        (vs, cs, ns), idx = weld(rock, [cols, nrms], GRID)
        l = np.linalg.norm(ns, axis=1, keepdims=True); l[l == 0] = 1
        ns = ns / l
        lum = np.clip(cs @ np.array([0.3, 0.59, 0.11]), 0.25, 1.0)
        shade = np.stack([lum, lum, lum, np.ones_like(lum)], 1).astype(np.float32)
        mat = {'name': 'cave_rock', 'pbrMetallicRoughness': {'metallicFactor': 0.0, 'roughnessFactor': 1.0},
               'extras': {'sv': 'cave', 'floor': floor_img, 'wall': wall_img, 'wall2': wall2_img, 'repeat': 5.0}}
        g.mats.append(mat)
        attrs = {'POSITION': g.acc(np.ascontiguousarray(vs, np.float32), 5126, 'VEC3', minmax=True),
                 'NORMAL': g.acc(np.ascontiguousarray(ns, np.float32), 5126, 'VEC3'),
                 'COLOR_0': g.acc(np.ascontiguousarray(shade), 5126, 'VEC4')}
        prims = [{'attributes': attrs, 'indices': g.acc(idx, 5125, 'SCALAR', 34963), 'material': 0}]
        if len(water):
            (wv,), wi = weld(water)
            g.mats.append({'name': 'cave_water', 'pbrMetallicRoughness': {'baseColorFactor': [0.1, 0.25, 0.32, 0.8],
                           'metallicFactor': 0.0, 'roughnessFactor': 0.1}, 'alphaMode': 'BLEND',
                           'extras': {'sv': 'water'}})
            prims.append({'attributes': {'POSITION': g.acc(np.ascontiguousarray(wv, np.float32), 5126, 'VEC3', minmax=True)},
                          'indices': g.acc(wi, 5125, 'SCALAR', 34963), 'material': 1})
        g.meshes.append({'name': 'cave', 'primitives': prims})
        g.nodes.append({'name': 'cave', 'mesh': 0})
        g.scene_roots = [0]
        model = 'cave_' + area
        g.write(os.path.join(OUT_DIR, model + '.glb'))
        print('%s %s: %d triangles, %d vertices, %d water triangles, %.1f MB' % (
            area, name, len(idx) // 3, len(vs), len(water), os.path.getsize(os.path.join(OUT_DIR, model + '.glb')) / 1e6))

        def floor_of(p):
            best = None
            for zk, f in info.items():
                b = f["box"]
                if b[0] - 2 <= p[0] <= b[2] + 2 and b[1] - 2 <= p[2] <= b[3] + 2:
                    best = zk
            return best

        warps, entrances = [], []
        for zone, (zarea, doors) in zones.items():
            for pos, rot, dest, tgt in doors:
                if zarea == area and dest == area:                      # floor to floor
                    a, b = room(pos), room(tgt)
                    fa, fb = info.get(floor_of(a), {}), info.get(floor_of(b), {})
                    la, lb = fa.get("level", 0), fb.get("level", 0)
                    lab = ("Go up to " if lb > la else "Go down to " if lb < la else "Go to ") + fb.get("label", "the next floor")
                    if any(np.hypot(w["pos"][0] - a[0], w["pos"][2] - a[2]) < 0.5 for w in warps):
                        continue                                       # Let's Go lists some doors twice (story states)
                    warps.append({"pos": a, "to": b, "label": lab})
                elif zarea == area and dest in lay:                    # out to the open world
                    a = room(pos)
                    if any(np.hypot(w["pos"][0] - a[0], w["pos"][2] - a[2]) < 0.5 for w in warps):
                        continue
                    wpt = to_world(dest, tgt[0], tgt[2])
                    warps.append({"pos": a, "out": wpt, "label": "Go out"})
                elif dest == area and zarea in lay:                    # a cave mouth in the open world
                    wpt = to_world(zarea, pos[0], pos[2])
                    if any(np.hypot(e["world"][0] - wpt[0], e["world"][2] - wpt[2]) < 1.0 for e in entrances):
                        continue
                    entrances.append({"world": wpt, "heading": round(math.radians(rot), 4), "spawn": room(tgt)})
        # an exit's "out" point: face away from the mouth it stands at
        for w in warps:
            if "out" in w and entrances:
                e = min(entrances, key=lambda e: math.hypot(e["world"][0] - w["out"][0], e["world"][2] - w["out"][2]))
                dx, dz = w["out"][0] - e["world"][0], w["out"][2] - e["world"][2]
                w["heading"] = round(math.atan2(dx, dz), 4) if math.hypot(dx, dz) > 0.3 else e["heading"]
        caves[area] = {"name": name, "model": model, "floors": info, "warps": warps, "entrances": entrances,
                       "scale": SCALE}
        print('   %d floors, %d warps, %d entrances, wild %s' % (len(info), len(warps), len(entrances), [len(f['wild']) for f in info.values()]))
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    json.dump(caves, open(OUT_JSON, 'w'), indent=1)
    print('->', OUT_JSON)


if __name__ == '__main__':
    main()
