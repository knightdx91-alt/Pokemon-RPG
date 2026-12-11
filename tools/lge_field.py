#!/usr/bin/env python3
"""Let's Go Pikachu / Eevee field maps -> the "Pokémon" app's assets (its own look: Let's Go's models, textures, materials,
collision and placements, nothing restyled).

    python3 tools/lge_field.py <Let's Go romfs> <out dir> [town001]

Writes into <out dir>:
  tex/<name>.png              every texture a written material samples (the area's BNTX, the room's, buildmodel's)
  <map>/<piece>.glb           geometry only: one mesh per (piece, material), vertices in world metres (Let's Go cm / 100,
                              same axes: +x east, -z north, +y up). TEXCOORD_0..2 = Let's Go's UV sets 1..3 (glTF
                              TEXCOORD_2 arrives in Godot as CUSTOM0), COLOR_0 = vertex colour 1.
  <map>/map.json              {pieces, materials {name: {shader, tex {sampler: file}, wrap {sampler: [u, v]}, floats,
                              colors}}, collision, doors, decor, spawn, light}
  manifest.json               every file with its size and sha1 (the app downloads by it)

Let's Go's data used (all checked on Pallet Town):
  bin/archive/field/<area>/<piece>_00.gfpak    0 GFBMDL (lge_model's reader), 1 material colour animation, 2 anim cfg,
                                               3 floor collision, 4 wall collision (.gfbcol)
  bin/archive/field/<area>.gfpak               the area's textures (BNTX) and shaders (BNSH, not decoded here)
  bin/archive/field/placement.gfpak            doors (zone section 4), decor (5), people (1), look-at spots (17),
                                               far models of the next town (2): lge_kanto_towns.zones()
  bin/archive/field/buildmodel.gfpak           door / flower / "reduction" models named by path
  bin/field/draw_env/default/*.gfblt           the field's lights (EnvDirLight1 = the sun's direction, EnvShadowLight)
GFBCOL (FlatBuffer): 0 [ {0 attribute name} ] (col_ground, col_grass, col_sea, col_wall ...), 1 [ {1 f32} ] (unknown),
  2 [ mesh {0 [ part {0 attribute index, 1 [u16 indices]} ], 2 [bytes: x y z f32 ...] (cm)} ], 3 bounding box.
Material sampler entries: {0 sampler name, 1 texture index, 2 {1 wrap u, 2 wrap v, 3 wrap w}: 0 repeat, 1 clamp, 2 mirror}.
Material floats {0 name, 1 value}: a missing value field is 0 (FlatBuffer default), not 1.
"""
import hashlib, json, math, os, struct, sys
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import la_gfpak, sv_fb, sv_bntx                       # noqa: E402
from lge_model import read_mesh, bone_world, euler_q  # noqa: E402
from sv_model import Glb                              # noqa: E402

CM = 0.01
BLOCKING = ('col_wall', 'col_sky', 'col_water', 'col_jump')
# Let's Go pieces seen from Pallet (same area coordinates): the town, the sea round it, Route 1 north, Route 21 south.
MAPS = {
    'town001': {'area': 'area02', 'pieces': ['town001_00', 'sea_00', 'road001_00', 'road021_00'],
                'rooms': ['t001r01', 't001r02', 't001r03'], 'name': 'Pallet Town'},
}


def textures_from(pack):
    out = {}
    for i in range(len(pack.entries)):
        d = pack.data(i)
        if d[:4] != b'BNTX':
            continue
        try:
            name, img, _ = sv_bntx.read(d)
            out[name] = img
        except Exception as e:
            print('texture skipped:', e)
    return out


def floats_of(m):
    out = {}
    for f in m.vec_table(13):
        out[f.string(0)] = round(f.scalar(1, 'f', 0.0), 5)
    return out


def colors_of(m):
    out = {}
    for c in m.vec_table(14):
        out[c.string(0)] = [round(x, 5) for x in struct.unpack_from('<3f', c.b, c.pos + c.off(1))] if c.has(1) else [0, 0, 0]
    return out


def samplers_of(m, tex_names):
    tex, wrap = {}, {}
    for t in m.vec_table(11):
        ti = t.scalar(1, 'I')
        if ti >= len(tex_names):
            continue
        s = t.string(0) or ''
        tex[s] = tex_names[ti]
        st = t.table(2)
        wrap[s] = [st.scalar(1, 'I'), st.scalar(2, 'I')] if st is not None else [0, 0]
    return tex, wrap


def read_col(data):
    """A .gfbcol: (attribute names, vertices n x 3 in metres, triangles n x 3, attribute per triangle)."""
    r = sv_fb.root(data)
    names = [t.string(0) for t in r.vec_table(0)]
    verts, tris, attrs = [], [], []
    base = 0
    for mesh in r.vec_table(2):
        p, n = mesh.vec_raw(2)
        v = np.frombuffer(mesh.b, '<f4', n // 4, p).reshape(-1, 3) * CM     # a byte vector of x y z floats
        for part in mesh.vec_table(0):
            a = part.scalar(0, 'I')
            q, k = part.vec_raw(1)
            idx = np.frombuffer(part.b, '<u2', k, q).astype(np.int64)
            if idx.max(initial=0) >= len(v) or k % 3:
                idx = np.frombuffer(part.b, '<u4', k, q).astype(np.int64)
            t = idx.reshape(-1, 3) + base
            tris.append(t); attrs += [a] * len(t)
        verts.append(v); base += len(v)
    if not verts:
        return names, np.zeros((0, 3)), np.zeros((0, 3), int), []
    return names, np.concatenate(verts), np.concatenate(tris) if tris else np.zeros((0, 3), int), attrs


class Writer:
    def __init__(self, out):
        self.out = out
        self.mats = {}
        self.tex_written = set()
        os.makedirs(os.path.join(out, 'tex'), exist_ok=True)

    def tex(self, name, img):
        if name in self.tex_written or img is None:
            return
        img.save(os.path.join(self.out, 'tex', name + '.png'), optimize=True)
        self.tex_written.add(name)

    def model(self, data, texs, out_glb, place=None, prefix=''):
        """A GFBMDL -> glb (world metres). place = (position cm, rotation degrees xyz, scale) of a placed model."""
        r = sv_fb.root(data)
        tex_names = r.vec_string(2)
        mats = r.vec_table(6)
        meshes = r.vec_table(8)
        world = bone_world(r.vec_table(9))
        pm = np.eye(4)
        if place:
            pos, rot, sc = place
            pm[:3, :3] = euler_q(*[math.radians(a) for a in rot]) @ np.diag(sc)
            pm[:3, 3] = pos
        buckets = {}
        for g in r.vec_table(7):
            bi, mi = g.scalar(0, 'I'), g.scalar(1, 'I')
            if mi >= len(meshes):
                continue
            v, polys = read_mesh(meshes[mi])
            if 0 not in v:
                continue
            m = pm @ (world[bi] if bi < len(world) else np.eye(4))
            pos = (v[0][:, :3] @ m[:3, :3].T + m[:3, 3]) * CM
            nrm = v[1][:, :3] @ np.linalg.inv(m[:3, :3]).T if 1 in v else np.tile([0, 1, 0], (len(pos), 1))
            l = np.linalg.norm(nrm, axis=1, keepdims=True); l[l == 0] = 1
            nrm = nrm / l
            n = len(pos)
            uv = [v[k][:, :2] if k in v else np.zeros((n, 2), np.float32) for k in (3, 4, 5)]
            col = np.clip(v[7][:, :4], 0, 1) if 7 in v else np.ones((n, 4), np.float32)
            for mat, f in polys:
                if mat >= len(mats) or not len(f):
                    continue
                name = prefix + (mats[mat].string(0) or 'mat%d' % mat)
                if name not in self.mats:
                    mm = mats[mat]
                    tex, wrap = samplers_of(mm, tex_names)
                    for s, t in tex.items():
                        self.tex(t, texs.get(t))
                    self.mats[name] = {'shader': mm.string(1) or '', 'tex': {s: t for s, t in tex.items() if t in self.tex_written},
                                       'wrap': wrap, 'floats': floats_of(mm), 'colors': colors_of(mm)}
                buckets.setdefault(name, []).append((pos, nrm, uv, col, f.reshape(-1, 3)))
        g = Glb()
        mesh_ids = []
        for name, parts in buckets.items():
            P, N, U0, U1, U2, C, I = [], [], [], [], [], [], []
            base = 0
            for pos, nrm, uv, col, f in parts:
                used = np.unique(f)
                remap = np.full(len(pos), -1, np.int64); remap[used] = np.arange(len(used))
                P.append(pos[used]); N.append(nrm[used]); U0.append(uv[0][used]); U1.append(uv[1][used]); U2.append(uv[2][used])
                C.append(col[used]); I.append(remap[f] + base); base += len(used)
            f32 = lambda a: np.ascontiguousarray(np.concatenate(a), np.float32)
            attrs = {'POSITION': g.acc(f32(P), 5126, 'VEC3', minmax=True), 'NORMAL': g.acc(f32(N), 5126, 'VEC3'),
                     'TEXCOORD_0': g.acc(f32(U0), 5126, 'VEC2'), 'TEXCOORD_1': g.acc(f32(U1), 5126, 'VEC2'),
                     'TEXCOORD_2': g.acc(f32(U2), 5126, 'VEC2'), 'COLOR_0': g.acc(f32(C), 5126, 'VEC4')}
            g.mats.append({'name': name})
            g.meshes.append({'name': name, 'primitives': [{'attributes': attrs, 'material': len(g.mats) - 1,
                                                           'indices': g.acc(np.ascontiguousarray(np.concatenate(I), np.uint32).ravel(),
                                                                            5125, 'SCALAR', 34963)}]})
            g.nodes.append({'name': name, 'mesh': len(g.meshes) - 1})
            mesh_ids.append(name)
        if not g.meshes:
            return None
        g.write(out_glb)
        return mesh_ids


def lights(romfs, kind='default'):
    d = os.path.join(romfs, 'bin/field/draw_env', kind)
    out = {}
    for f in ('EnvDirLight1', 'EnvShadowLight', 'EnvAmbLight0'):
        p = os.path.join(d, f + '.gfblt')
        if os.path.isfile(p):
            b = open(p, 'rb').read()
            fl = struct.unpack_from('<%df' % (len(b) // 4), b)
            # the light's direction (unit vector) and colour sit together: three floats then 1, r, g, b
            for i in range(len(fl) - 6):
                v = fl[i:i + 3]
                if abs(math.sqrt(sum(x * x for x in v)) - 1) < 0.01 and fl[i + 3] == 1.0:
                    out[f] = {'dir': [round(x, 4) for x in v], 'color': [round(x, 4) for x in fl[i + 4:i + 7]]}
                    break
    return out


def convert_map(romfs, out, key):
    import lge_kanto_towns as T
    spec = MAPS[key]
    area = spec['area']
    F = os.path.join(romfs, 'bin/archive/field')
    W = Writer(out)
    area_tex = textures_from(la_gfpak.Pack(os.path.join(F, area + '.gfpak')))
    bm = la_gfpak.Pack(os.path.join(F, 'buildmodel.gfpak'))
    bm_tex = textures_from(bm)
    md = os.path.join(out, key)
    os.makedirs(md, exist_ok=True)
    info = {'name': spec['name'], 'pieces': [], 'collision': {}, 'doors': [], 'decor': [], 'people': [], 'spots': []}
    floor_v, floor_t, floor_a, wall_v, wall_t = [], [], [], [], []
    attr_names = []
    for piece in spec['pieces']:
        pk = la_gfpak.Pack(os.path.join(F, area, piece + '.gfpak'))
        texs = dict(area_tex)
        texs.update(textures_from(pk))
        ids = W.model(pk.data(0), texs, os.path.join(md, piece + '.glb'))
        if ids:
            info['pieces'].append({'file': key + '/' + piece + '.glb', 'meshes': ids})
        for i in range(1, len(pk.entries)):
            d = pk.data(i)
            try:
                names, v, t, a = read_col(d)
            except Exception:
                continue
            if not len(t) or not names:
                continue
            if any(n in ('col_ground', 'col_grass', 'col_sea') for n in names) and not any(n == 'col_wall' for n in names):
                for n in names:
                    if n not in attr_names:
                        attr_names.append(n)
                base = sum(len(x) for x in floor_v)
                floor_v.append(v); floor_t.append(t + base)
                floor_a += [attr_names.index(names[k]) if k < len(names) else 0 for k in a]
            elif any(n in BLOCKING for n in names):
                # walls, invisible walls (col_sky: round houses and fences), the water's edge (col_water, until
                # surfing) and ledges (col_jump: one-way in the game, solid here for now) block; col_safety doesn't
                keep = [k for k, n in enumerate(names) if n in BLOCKING]
                sel = [j for j, k in enumerate(a) if k in keep]
                base = sum(len(x) for x in wall_v)
                wall_v.append(v); wall_t.append(t[sel] + base)
    fv = np.concatenate(floor_v) if floor_v else np.zeros((0, 3))
    wv = np.concatenate(wall_v) if wall_v else np.zeros((0, 3))
    info['collision'] = {'attrs': attr_names,
                         'floor': {'v': np.round(fv, 3).ravel().tolist(), 't': np.concatenate(floor_t).ravel().tolist() if floor_t else [],
                                   'a': floor_a},
                         'wall': {'v': np.round(wv, 3).ravel().tolist(), 't': np.concatenate(wall_t).ravel().tolist() if wall_t else []}}
    # placements
    for ar, town, z in T.zones(romfs):
        if town != key:
            continue
        for e in T.vec(z, 4):
            pos, rot = T.transform(e)
            ss = T.find_strings(e)
            dest = next((s for s in ss if not s.startswith('bin/')), None)
            mdl = next((s for s in ss if s.endswith('.gfbmdl')), None)
            door = {'pos': [round(x * CM, 3) for x in pos], 'rot': rot, 'dest': dest}
            if mdl:
                stem = os.path.basename(mdl)[:-7]
                fn = '%s/%s_%d.glb' % (key, stem, len(info['doors']))
                if W.model(bm.file(mdl), bm_tex, os.path.join(out, fn), place=(pos, rot, (1, 1, 1)), prefix=''):
                    door['model'] = fn
            info['doors'].append(door)
        for sec in (2, 5):
            for e in T.vec(z, sec):
                pos, rot = T.transform(e)
                t = e.table(0).table(0)
                sc = [t.scalar(i, 'f', 1.0) for i in (6, 7, 8)]
                ss = T.find_strings(e)
                mdl = next((s for s in ss if s.endswith('.gfbmdl')), None)
                if not mdl:
                    continue
                stem = os.path.basename(mdl)[:-7]
                fn = '%s/%s_%d.glb' % (key, stem, len(info['decor']))
                try:
                    if W.model(bm.file(mdl), bm_tex, os.path.join(out, fn), place=(pos, rot, sc)):
                        info['decor'].append({'file': fn, 'pos': [round(x * CM, 3) for x in pos], 'model': stem})
                except KeyError:
                    print('no model', mdl)
        for e in T.vec(z, 1):
            pos, rot = T.transform(e)
            if any(pos):
                info['people'].append({'pos': [round(x * CM, 3) for x in pos], 'rot': rot})
        for e in T.vec(z, 17):
            pos, rot = T.transform(e)
            info['spots'].append({'pos': [round(x * CM, 3) for x in pos]})
    info['walk'] = walk_grid(fv, np.concatenate(floor_t) if floor_t else np.zeros((0, 3), int), floor_a, attr_names,
                             wv, np.concatenate(wall_t) if wall_t else np.zeros((0, 3), int))
    info['light'] = lights(romfs)
    # spawn: in front of the player's house door (the first door, t001r01), one metre south
    d0 = next((d for d in info['doors'] if d['dest'] == spec['rooms'][0]), info['doors'][0] if info['doors'] else None)
    info['spawn'] = [d0['pos'][0], 0.0, d0['pos'][2] + 1.2] if d0 else [20.0, 0.0, 15.0]
    info['materials'] = {k: v for k, v in W.mats.items()}
    json.dump(info, open(os.path.join(md, 'map.json'), 'w'), separators=(',', ':'))
    print('%s: %d pieces, %d materials, %d textures, %d floor / %d wall triangles, %d doors, %d decor' % (
        key, len(info['pieces']), len(W.mats), len(W.tex_written), len(floor_a), sum(len(t) for t in wall_t),
        len(info['doors']), len(info['decor'])))


def walk_grid(fv, ft, fa, attrs, wv, wt, cell=0.25, radius=0.3):
    """Let's Go's collision as a grid the app walks on: 1 = walkable floor (any floor attribute but the sea), 0 = not; walls
    (vertical triangles, seen from above as segments) widened by the walker's radius. Heights from the floor triangles."""
    import base64, zlib
    if not len(ft):
        return None
    lo = fv[:, [0, 2]].min(0) - 1.0
    hi = fv[:, [0, 2]].max(0) + 1.0
    w, h = int(math.ceil((hi[0] - lo[0]) / cell)), int(math.ceil((hi[1] - lo[1]) / cell))
    walk = np.zeros((h, w), np.uint8)
    hgt = np.full((h, w), np.nan, np.float32)
    sea = [i for i, n in enumerate(attrs) if n == 'col_sea']
    xs = lo[0] + (np.arange(w) + 0.5) * cell
    zs = lo[1] + (np.arange(h) + 0.5) * cell
    for t, a in zip(ft.reshape(-1, 3), fa):
        p = fv[t]
        x0, x1 = p[:, 0].min(), p[:, 0].max(); z0, z1 = p[:, 2].min(), p[:, 2].max()
        i0, i1 = max(0, int((x0 - lo[0]) / cell) - 1), min(w, int((x1 - lo[0]) / cell) + 2)
        j0, j1 = max(0, int((z0 - lo[1]) / cell) - 1), min(h, int((z1 - lo[1]) / cell) + 2)
        if i0 >= i1 or j0 >= j1:
            continue
        X, Z = np.meshgrid(xs[i0:i1], zs[j0:j1])
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = p
        d = (bz - cz) * (ax - cx) + (cx - bx) * (az - cz)
        if abs(d) < 1e-9:
            continue
        l1 = ((bz - cz) * (X - cx) + (cx - bx) * (Z - cz)) / d
        l2 = ((cz - az) * (X - cx) + (ax - cx) * (Z - cz)) / d
        l3 = 1 - l1 - l2
        inside = (l1 >= -1e-4) & (l2 >= -1e-4) & (l3 >= -1e-4)
        y = l1 * ay + l2 * by + l3 * cy
        sub = hgt[j0:j1, i0:i1]
        better = inside & (np.isnan(sub) | (y > sub))
        sub[better] = y[better]
        wk = walk[j0:j1, i0:i1]
        wk[inside] = 0 if a in sea else 1
    # walls: every wall triangle's footprint (its xz segment), widened by the radius
    for t in wt.reshape(-1, 3):
        p = wv[t]
        for u, v in ((0, 1), (1, 2), (2, 0)):
            a2, b2 = p[u][[0, 2]], p[v][[0, 2]]
            L = np.linalg.norm(b2 - a2)
            for s_ in np.linspace(0, 1, max(2, int(L / (cell * 0.5)) + 1)):
                q = a2 + (b2 - a2) * s_
                i, j = (q - lo) / cell
                r = radius / cell
                for jj in range(max(0, int(j - r)), min(h, int(j + r) + 2)):
                    for ii in range(max(0, int(i - r)), min(w, int(i + r) + 2)):
                        if (ii + 0.5 - i) ** 2 + (jj + 0.5 - j) ** 2 <= r * r:
                            walk[jj, ii] = 0
    hgt = np.nan_to_num(hgt, nan=0.0)
    return {'origin': [round(float(lo[0]), 3), round(float(lo[1]), 3)], 'cell': cell, 'w': w, 'h': h,
            'walk': base64.b64encode(zlib.compress(walk.tobytes(), 9)).decode(),
            'height': base64.b64encode(zlib.compress(hgt.astype(np.float16).tobytes(), 9)).decode()}


def convert_room(romfs, out, key):
    """A building's floors (bin/field/model/<key>/<key>NN_00.gfbmdl + _floor / _wall .gfbcol; Let's Go keeps a building's
    floors side by side in one space), textures from bin/archive/field/<key>.gfpak, its doors from placement.gfpak (zone
    path bin/field/model/<key>/...): 'area..' = out to the town, '<key>' = the stairs to the building's other floor."""
    import glob
    import lge_kanto_towns as T
    W = Writer(out)
    md = os.path.join(out, key)
    os.makedirs(md, exist_ok=True)
    texs = textures_from(la_gfpak.Pack(os.path.join(romfs, 'bin/archive/field', key + '.gfpak')))
    info = {'name': key, 'interior': True, 'pieces': [], 'doors': [], 'decor': [], 'people': [], 'spots': []}
    fv, ft, fa, wv, wt, attr_names = [], [], [], [], [], []
    floors = sorted(glob.glob(os.path.join(romfs, 'bin/field/model', key, key + '[0-9][0-9]_00.gfbmdl')))
    for fi, mp in enumerate(floors):
        stem = os.path.basename(mp)[:-7]
        ids = W.model(open(mp, 'rb').read(), texs, os.path.join(md, stem + '.glb'))
        if ids:
            info['pieces'].append({'file': key + '/' + stem + '.glb', 'meshes': ids})
        for kind in ('floor', 'wall'):
            cp = mp[:-7] + '_%s.gfbcol' % kind
            if not os.path.isfile(cp):
                continue
            names, v, t, a = read_col(open(cp, 'rb').read())
            if kind == 'floor':
                for n in names:
                    if n not in attr_names:
                        attr_names.append(n)
                base = sum(len(x) for x in fv)
                fv.append(v); ft.append(t + base); fa += [attr_names.index(names[k]) for k in a]
            else:
                keep = [k for k, n in enumerate(names) if n in BLOCKING]
                sel = [j for j, k in enumerate(a) if k in keep]
                base = sum(len(x) for x in wv)
                wv.append(v); wt.append(t[sel] + base)
        zp = 'bin/field/model/%s/%s_zone.gfbcol' % (key, stem)
        for ar, z in all_zones_with(romfs, zp):
            for e in T.vec(z, 4):
                pos, rot = T.transform(e)
                ss = T.find_strings(e)
                info['doors'].append({'pos': [round(x * CM, 3) for x in pos], 'rot': rot, 'floor': fi,
                                      'dest': next((s for s in ss if not s.startswith('bin/')), None)})
    FV = np.concatenate(fv) if fv else np.zeros((0, 3))
    WV = np.concatenate(wv) if wv else np.zeros((0, 3))
    FT = np.concatenate(ft) if ft else np.zeros((0, 3), int)
    WT = np.concatenate(wt) if wt else np.zeros((0, 3), int)
    info['walk'] = walk_grid(FV, FT, fa, attr_names, WV, WT, radius=0.25)
    info['light'] = lights(romfs, 'room')
    info['materials'] = W.mats
    json.dump(info, open(os.path.join(md, 'map.json'), 'w'), separators=(',', ':'))
    print('%s: %d floors, %d materials, %d doors' % (key, len(floors), len(W.mats), len(info['doors'])))


def all_zones_with(romfs, zone_path):
    import lge_kanto_towns as T
    p = la_gfpak.Pack(os.path.join(romfs, 'bin/archive/field/placement.gfpak'))
    for i in range(len(p.entries)):
        try:
            zs = sv_fb.root(p.data(i)).vec_table(0)
        except Exception:
            continue
        for z in zs:
            if zone_path in T.find_strings(z):
                yield i, z


def manifest(out):
    files = {}
    for root, _, fs in os.walk(out):
        for f in fs:
            p = os.path.join(root, f)
            rel = os.path.relpath(p, out).replace(os.sep, '/')
            if rel == 'manifest.json':
                continue
            b = open(p, 'rb').read()
            files[rel] = {'size': len(b), 'sha1': hashlib.sha1(b).hexdigest()}
    json.dump({'files': files}, open(os.path.join(out, 'manifest.json'), 'w'), indent=0, sort_keys=True)
    print('manifest: %d files, %.1f MB' % (len(files), sum(f['size'] for f in files.values()) / 1e6))


if __name__ == '__main__':
    romfs, out = sys.argv[1], sys.argv[2]
    for k in sys.argv[3:] or list(MAPS):
        convert_map(romfs, out, k)
        for room in MAPS[k].get('rooms', []):
            convert_room(romfs, out, room)
    manifest(out)
