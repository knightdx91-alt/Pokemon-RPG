#!/usr/bin/env python3
"""Let's Go Pikachu / Eevee field maps -> the "Pokémon" app's assets (its own look: Let's Go's models, textures, materials,
collision and placements, nothing restyled).

    python3 tools/lge_field.py <Let's Go romfs> <out dir> [area02 ...]

One open world (owner, 11 Dec 2026): every Let's Go piece of the given areas is a chunk of one Kanto, placed by
game/data/kanto_layout.json (each area's offset, Let's Go cm; tools/lge_kanto_layout.py fitted them from the gates).
Writes into <out dir>:
  tex/<name>.png              every texture a written material samples (the area's BNTX, the room's, buildmodel's)
  world/<chunk>/ground.glb    the piece's model: one mesh per material, vertices in world metres (Let's Go cm / 100 +
                              the area offset; same axes: +x east, -z north, +y up). TEXCOORD_0..2 = Let's Go's UV sets
                              1..3 (glTF TEXCOORD_2 arrives in Godot as CUSTOM0), COLOR_0 = vertex colour 1.
  world/<chunk>/door_N.glb, decor_N.glb   the zone's doors and placed models (buildmodel.gfpak), placed in the world
  world/<chunk>/chunk.json    {materials {name: {shader, tex {sampler: file}, wrap, floats, colors}}, walk (grid from
                              the piece's floor / wall collision), attrs, doors, decor, people, spots, bounds}
  world/index.json            {chunks {id: {area, bounds (model x0 z0 x1 z1), walk bounds, doors}}, spawn, light}
  <room>/map.json + .glb      a building's floors (rooms are their own little maps, entered through doors)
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
ROOMS = ['t001r01', 't001r02', 't001r03']     # Pallet's buildings (more as the towns come)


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
        parts = mesh.vec_table(0)
        top = max([int(np.frombuffer(pt.b, '<u2', pt.vec_raw(1)[1], pt.vec_raw(1)[0]).max(initial=0)) for pt in parts] + [0])
        stride = 16 if n // 16 == top + 1 and n % 16 == 0 else 12        # encounter areas store x y z w
        v = np.frombuffer(mesh.b, '<f4', n // 4, p).reshape(-1, stride // 4)[:, :3] * CM   # a byte vector of floats
        for part in parts:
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


def bleed(img):
    """Cut-out textures (grass blades, leaves, flowers) keep black in their see-through texels; their mipmaps then
    darken toward black in the distance. Fill those texels with the nearby opaque colour (alpha unchanged)."""
    if img.mode != 'RGBA':
        return img
    a = np.asarray(img).astype(np.float32)
    al = a[..., 3:4] / 255.0
    if al.min() > 0.5:
        return img
    from scipy import ndimage
    rgb = a[..., :3]
    out = rgb.copy()
    pm = rgb * al
    for sigma in (2, 6, 18, 48):
        num = np.stack([ndimage.gaussian_filter(pm[..., k], sigma, mode='wrap') for k in range(3)], -1)
        den = ndimage.gaussian_filter(al[..., 0], sigma, mode='wrap')[..., None]
        fill = num / np.maximum(den, 1e-4)
        mask = (al[..., 0] < 0.5) & (den[..., 0] > 0.01)       # wider blurs reach the texels far from any colour
        out[mask] = fill[mask]
        if den.min() > 0.01:
            break
    a[..., :3] = np.where((al[..., 0] < 0.5)[..., None], out, rgb)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'RGBA')


class Writer:
    def __init__(self, out):
        self.out = out
        self.mats = {}
        self.tex_written = set()
        os.makedirs(os.path.join(out, 'tex'), exist_ok=True)

    def tex(self, name, img):
        if name in self.tex_written or img is None:
            return
        img = bleed(img)
        img.save(os.path.join(self.out, 'tex', name + '.png'), optimize=True)
        self.tex_written.add(name)

    def model(self, data, texs, out_glb, place=None, prefix='', bones=None, shift=None, groups=None, clip=None, clip_groups=None,
              skip_shaders=None):
        """A GFBMDL -> glb (world metres). place = (position cm, rotation degrees xyz, scale) of a placed model.
        bones = only the groups hanging on these bone indices (a kit piece cut out of a town model, tools/kit);
        shift = metres added to every position (the piece moved to its own origin)."""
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
        for gi, g in enumerate(r.vec_table(7)):
            bi, mi = g.scalar(0, 'I'), g.scalar(1, 'I')
            if mi >= len(meshes) or (bones is not None and bi not in bones) or (groups is not None and gi not in groups):
                continue
            v, polys = read_mesh(meshes[mi])
            if 0 not in v:
                continue
            m = pm @ (world[bi] if bi < len(world) else np.eye(4))
            pos = (v[0][:, :3] @ m[:3, :3].T + m[:3, 3]) * CM
            if shift is not None:
                pos = pos + np.asarray(shift)
            nrm = v[1][:, :3] @ np.linalg.inv(m[:3, :3]).T if 1 in v else np.tile([0, 1, 0], (len(pos), 1))
            l = np.linalg.norm(nrm, axis=1, keepdims=True); l[l == 0] = 1
            nrm = nrm / l
            n = len(pos)
            uv = [v[k][:, :2] if k in v else np.zeros((n, 2), np.float32) for k in (3, 4, 5)]
            col = np.clip(v[7][:, :4], 0, 1) if 7 in v else np.ones((n, 4), np.float32)
            for mat, f in polys:
                if mat >= len(mats) or not len(f):
                    continue
                if skip_shaders is not None:
                    sh_, nm_ = mats[mat].string(1) or '', mats[mat].string(0) or ''
                    if callable(skip_shaders) and skip_shaders(nm_, sh_):
                        continue
                    if not callable(skip_shaders) and any(x in sh_ for x in skip_shaders):
                        continue
                if clip is not None and (clip_groups is None or gi in clip_groups):
                    # only the triangles whose middle lies in the box (x0, z0, x1, z1[, y min]), metres; with
                    # clip_groups only those groups are cut, the rest are kept whole
                    tri = f.reshape(-1, 3)
                    cen = pos[tri].mean(1) - (np.asarray(shift) if shift is not None else 0)
                    keep = (cen[:, 0] >= clip[0]) & (cen[:, 0] <= clip[2]) & (cen[:, 2] >= clip[1]) & (cen[:, 2] <= clip[3])
                    if len(clip) > 4:
                        keep &= cen[:, 1] >= clip[4]
                    f = tri[keep].ravel()
                    if not len(f):
                        continue
                name = prefix + (mats[mat].string(0) or 'mat%d' % mat)
                if name not in self.mats:
                    mm = mats[mat]
                    tex, wrap = samplers_of(mm, tex_names)
                    nm0 = mm.string(0) or ''
                    if nm0.startswith('bm_signboard03') and 'area02' in nm0 and 'bm_signboard03_area02' in texs:
                        # town signs: the model points at the generic bm_signboard03_01 (grey); the area's own
                        # coloured panels sit beside it in the area pack. Pallet's is the green one in Let's Go
                        # (checked on a real screenshot); which index the game picks isn't decoded.
                        tex['Texture01'] = 'bm_signboard03_area02'
                    for s, t in tex.items():
                        self.tex(t, texs.get(t))
                    b0 = texs.get(tex.get('Texture01', tex.get('TextureMap01', '')))
                    cutout = b0 is not None and b0.mode == 'RGBA' and b0.getextrema()[3][0] < 128
                    self.mats[name] = {'shader': mm.string(1) or '', 'cutout': cutout,
                                       'tex': {s: t for s, t in tex.items() if t in self.tex_written},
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


def group_bounds(data):
    """Per mesh group of a GFBMDL: (group index, bone index, lo xyz, hi xyz) in metres, placed as Writer.model places it."""
    r = sv_fb.root(data)
    meshes = r.vec_table(8)
    world = bone_world(r.vec_table(9))
    out = []
    for gi, g in enumerate(r.vec_table(7)):
        bi, mi = g.scalar(0, 'I'), g.scalar(1, 'I')
        if mi >= len(meshes):
            continue
        v, _ = read_mesh(meshes[mi])
        if 0 not in v:
            continue
        m = world[bi] if bi < len(world) else np.eye(4)
        pos = (v[0][:, :3] @ m[:3, :3].T + m[:3, 3]) * CM
        out.append((gi, bi, pos.min(0), pos.max(0)))
    return out


def ground_groups(data, shaders):
    """Mesh groups whose every material uses one of these shader families (ground, cliffs, water)."""
    r = sv_fb.root(data)
    mats = r.vec_table(6)
    meshes = r.vec_table(8)
    out = set()
    for gi, g in enumerate(r.vec_table(7)):
        mi = g.scalar(1, 'I')
        if mi >= len(meshes):
            continue
        _, polys = read_mesh(meshes[mi])
        sh = [(mats[m].string(1) or '') for m, f in polys if m < len(mats)]
        if sh and all(any(s in x for s in shaders) for x in sh):
            out.add(gi)
    return out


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


_ZONES = None


def zone_table(romfs):
    """{zone collision path: zone table} for every zone in placement.gfpak (one FlatBuffer per area, root 0 = zones)."""
    global _ZONES
    if _ZONES is None:
        import lge_kanto_towns as T
        _ZONES = {}
        p = la_gfpak.Pack(os.path.join(romfs, 'bin/archive/field/placement.gfpak'))
        for i in range(len(p.entries)):
            try:
                zs = sv_fb.root(p.data(i)).vec_table(0)
            except Exception:
                continue
            for z in zs:
                zp = next((x for x in T.find_strings(z) if x.endswith('_zone.gfbcol')), None)
                if zp:
                    _ZONES[zp] = z
    return _ZONES


def layout():
    return json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'game/data/kanto_layout.json')))['areas']


def convert_piece(romfs, out, area, piece, offset, W, area_tex, bm, bm_tex):
    """One Let's Go piece (bin/archive/field/<area>/<piece>.gfpak) as one world chunk, in world metres: the area's
    offset from kanto_layout.json (cm) + the piece's own coordinates."""
    import lge_kanto_towns as T
    import lge_caves as C
    F = os.path.join(romfs, 'bin/archive/field')
    ox, oz = offset
    off = np.array([ox, 0.0, oz]) * CM
    cid = piece[:-3] if piece.endswith('_00') else piece
    if cid == 'sea' and area != 'area02':      # several areas have a 'sea' piece: Pallet's keeps the plain name
        cid = 'sea_' + area
    md = os.path.join(out, 'world', cid)
    os.makedirs(md, exist_ok=True)
    W.mats = {}
    pk = la_gfpak.Pack(os.path.join(F, area, piece + '.gfpak'))
    texs = dict(area_tex)
    texs.update(textures_from(pk))
    ch = {'id': cid, 'area': area, 'pieces': [], 'doors': [], 'decor': [], 'people': [], 'spots': []}
    done_grass = set()
    ids = W.model(pk.data(0), texs, os.path.join(md, 'ground.glb'), place=((ox, 0, oz), (0, 0, 0), (1, 1, 1)))
    if ids:
        ch['pieces'].append({'file': 'world/%s/ground.glb' % cid})
    fv, ft, fa, wv, wt, attr_names = [], [], [], [], [], []
    jt, st = [], []
    for i in range(1, len(pk.entries)):
        try:
            names, v, t, a = read_col(pk.data(i))
        except Exception:
            continue
        if not len(t) or not names:
            continue
        v = v + off
        if any(n in ('col_ground', 'col_grass', 'col_sea', 'col_sand', 'col_tile', 'col_water', 'col_woods') for n in names) \
                and not any(n in ('col_wall', 'col_sky') for n in names):
            for n in names:
                if n not in attr_names:
                    attr_names.append(n)
            base = sum(len(x) for x in fv)
            fv.append(v); ft.append(t + base)
            fa += [attr_names.index(names[k]) if k < len(names) else 0 for k in a]
        elif any(n in BLOCKING for n in names):
            # walls, invisible walls (col_sky: round houses, fences, the map's edge) and the water's edge (col_water,
            # until surfing) block; ledges (col_jump) are marked 2 in the grid (hop down them); col_safety doesn't
            keep = [k for k, n in enumerate(names) if n in BLOCKING and n not in ('col_jump', 'col_water')]
            jump = [k for k, n in enumerate(names) if n == 'col_jump']
            shore = [k for k, n in enumerate(names) if n == 'col_water']
            base = sum(len(x) for x in wv)
            wv.append(v)
            wt.append(t[[j for j, k in enumerate(a) if k in keep]] + base)
            jt.append(t[[j for j, k in enumerate(a) if k in jump]] + base)
            st.append(t[[j for j, k in enumerate(a) if k in shore]] + base)
    FV = np.concatenate(fv) if fv else np.zeros((0, 3))
    WV = np.concatenate(wv) if wv else np.zeros((0, 3))
    FT = np.concatenate(ft) if ft else np.zeros((0, 3), int)
    WT = np.concatenate(wt) if wt else np.zeros((0, 3), int)
    JT = np.concatenate(jt) if jt else np.zeros((0, 3), int)
    ST = np.concatenate(st) if st else np.zeros((0, 3), int)
    ch['walk'] = walk_grid(FV, FT, fa, attr_names, WV, WT, jt=JT, st=ST)
    ch['attrs'] = attr_names
    z = zone_table(romfs).get('bin/field/model/%s/%s_zone.gfbcol' % (area, piece))
    to_w = lambda p: [round(p[0] * CM + off[0], 3), round(p[1] * CM, 3), round(p[2] * CM + off[2], 3)]
    if z is not None:
        for e in T.vec(z, 4):
            pos, rot = T.transform(e)
            ss = T.find_strings(e)
            mdl = next((s for s in ss if s.endswith('.gfbmdl')), None)
            tgt, dst = C.door_target(e)
            door = {'pos': to_w(pos), 'rot': rot, 'dest': dst or next((s for s in ss if not s.startswith('bin/')), None),
                    'to': [round(x * CM, 3) for x in tgt]}     # where it leads, in the destination's own space
            if mdl:
                fn = 'world/%s/door_%d.glb' % (cid, len(ch['doors']))
                if W.model(bm.file(mdl), bm_tex, os.path.join(out, fn), place=((pos[0] + ox, pos[1], pos[2] + oz), rot, (1, 1, 1))):
                    door['model'] = fn
            ch['doors'].append(door)
        for sec in (2, 5):
            for e in T.vec(z, sec):
                pos, rot = T.transform(e)
                t = e.table(0).table(0)
                sc = [t.scalar(i, 'f', 1.0) for i in (6, 7, 8)]
                ss = T.find_strings(e)
                mdl = next((s for s in ss if s.endswith('.gfbmdl')), None)
                if not mdl:
                    continue
                enc = next((s for s in ss if '_enc' in s and s.endswith('.gfbcol')), None)
                if enc:
                    # tall grass: Let's Go grows one clump of the model in every 1 m square of the encounter area
                    stem = os.path.basename(mdl)[:-7]
                    fn = 'world/%s/%s.glb' % (cid, stem)
                    if fn not in done_grass:      # once per chunk (it also registers the clump's materials)
                        W.model(bm.file(mdl), bm_tex, os.path.join(out, fn))
                        done_grass.add(fn)
                    cells = enc_cells(os.path.join(romfs, enc), pos, rot)
                    ch.setdefault('grass', {}).setdefault(fn, []).extend(
                        [[round(x * CM + off[0], 3), round(y * CM, 3), round(zz * CM + off[2], 3)] for x, y, zz in cells])
                    continue
                if '_reduction' in mdl:
                    # a neighbouring area's distant low-detail stand-in (town002_reduction = Viridian), placed at its real
                    # spot: in one open world the real area is there, so it only doubled the land (floating grass cards)
                    continue
                fn = 'world/%s/decor_%d.glb' % (cid, len(ch['decor']))
                try:
                    if W.model(bm.file(mdl), bm_tex, os.path.join(out, fn), place=((pos[0] + ox, pos[1], pos[2] + oz), rot, sc)):
                        ch['decor'].append({'file': fn, 'pos': to_w(pos), 'model': os.path.basename(mdl)[:-7]})
                except KeyError:
                    print('no model', mdl)
        for e in T.vec(z, 1):
            pos, rot = T.transform(e)
            if any(pos):
                ch['people'].append({'pos': to_w(pos), 'rot': rot})
        for e in T.vec(z, 17):
            pos, rot = T.transform(e)
            ch['spots'].append({'pos': to_w(pos)})
    ch['materials'] = W.mats
    allv = [x for x in (FV, ) if len(x)]
    if ch['walk']:
        w = ch['walk']
        ch['bounds'] = [w['origin'][0], w['origin'][1], w['origin'][0] + w['w'] * w['cell'], w['origin'][1] + w['h'] * w['cell']]
    json.dump(ch, open(os.path.join(md, 'chunk.json'), 'w'), separators=(',', ':'))
    print('%s: %d materials, %d floor / %d wall triangles, %d doors, %d decor' % (
        cid, len(W.mats), len(fa), len(WT), len(ch['doors']), len(ch['decor'])))
    return ch


def enc_cells(path, pos, rot):
    """The 1 m squares (centres, cm, placed by the entry's transform) an encounter area's triangles cover."""
    if not os.path.isfile(path):
        return []
    names, v, t, a = read_col(open(path, 'rb').read())
    v = v / CM
    R = euler_q(*[math.radians(x) for x in rot])
    out = set()
    for tri in t:
        p = v[tri]
        for gx in range(int(math.floor(p[:, 0].min() / 100)), int(math.ceil(p[:, 0].max() / 100))):
            for gz in range(int(math.floor(p[:, 2].min() / 100)), int(math.ceil(p[:, 2].max() / 100))):
                cx, cz = gx * 100 + 50, gz * 100 + 50
                (ax, _, az), (bx, _, bz), (qx, _, qz) = p
                d = (bz - qz) * (ax - qx) + (qx - bx) * (az - qz)
                if abs(d) < 1e-6:
                    continue
                l1 = ((bz - qz) * (cx - qx) + (qx - bx) * (cz - qz)) / d
                l2 = ((qz - az) * (cx - qx) + (ax - qx) * (cz - qz)) / d
                if l1 >= -1e-3 and l2 >= -1e-3 and 1 - l1 - l2 >= -1e-3:
                    out.add((cx, cz))
    res = []
    for cx, cz in sorted(out):
        w = R @ np.array([cx, 0.0, cz]) + np.array(pos)
        res.append((float(w[0]), float(w[1]), float(w[2])))
    return res


def model_bounds(glb):
    b = open(glb, 'rb').read()
    n = struct.unpack_from('<I', b, 12)[0]
    j = json.loads(b[20:20 + n])
    lo, hi = np.full(3, 1e9), np.full(3, -1e9)
    for m in j['meshes']:
        a = j['accessors'][m['primitives'][0]['attributes']['POSITION']]
        lo = np.minimum(lo, a['min']); hi = np.maximum(hi, a['max'])
    return lo, hi


def convert_world(romfs, out, areas):
    """Every piece of the given Let's Go areas as world chunks + world/index.json (bounds per chunk: the scene streams
    the chunks near the player)."""
    F = os.path.join(romfs, 'bin/archive/field')
    lay = layout()
    bm = la_gfpak.Pack(os.path.join(F, 'buildmodel.gfpak'))
    bm_tex = textures_from(bm)
    W = Writer(out)
    idx_path = os.path.join(out, 'world', 'index.json')
    index = json.load(open(idx_path)) if os.path.isfile(idx_path) else {'chunks': {}}
    for area in areas:
        area_tex = textures_from(la_gfpak.Pack(os.path.join(F, area + '.gfpak')))
        import glob
        for pk in sorted(glob.glob(os.path.join(F, area, '*_00.gfpak'))):
            piece = os.path.basename(pk)[:-6]
            ch = convert_piece(romfs, out, area, piece, lay[area], W, area_tex, bm, bm_tex)
            lo, hi = model_bounds(os.path.join(out, 'world', ch['id'], 'ground.glb'))
            index['chunks'][ch['id']] = {'area': area, 'bounds': [round(float(lo[0]), 2), round(float(lo[2]), 2),
                                                                  round(float(hi[0]), 2), round(float(hi[2]), 2)],
                                         'walk': ch.get('bounds'), 'doors': [d['dest'] for d in ch['doors']]}
            if ch['id'] == 'town001':
                d0 = next((d for d in ch['doors'] if d['dest'] == 't001r01'), None)
                if d0:
                    index['spawn'] = [d0['pos'][0], 0.0, round(d0['pos'][2] + 1.2, 3)]
    index['light'] = lights(romfs)
    index['offsets'] = lay
    json.dump(index, open(idx_path, 'w'), indent=1)


def walk_grid(fv, ft, fa, attrs, wv, wt, cell=0.25, radius=0.3, jt=None, st=None):
    """Let's Go's collision as a grid the app walks on: 1 = walkable floor (any floor attribute but the sea), 0 = not; walls
    (vertical triangles, seen from above as segments) widened by the walker's radius; 2 = a ledge (col_jump walls, same width:
    you hop down over them, never up), 3 = water (col_sea / col_water floor: Sea Skim crosses it), 4 = the shore (col_water
    walls: blocked on foot, crossed when getting on or off the water). Heights from the floor triangles."""
    import base64, zlib
    if not len(ft):
        return None
    lo = fv[:, [0, 2]].min(0) - 1.0
    hi = fv[:, [0, 2]].max(0) + 1.0
    w, h = int(math.ceil((hi[0] - lo[0]) / cell)), int(math.ceil((hi[1] - lo[1]) / cell))
    walk = np.zeros((h, w), np.uint8)
    hgt = np.full((h, w), np.nan, np.float32)
    sea = [i for i, n in enumerate(attrs) if n in ('col_sea', 'col_water')]   # water: 3 (Sea Skim crosses it)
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
        wk[inside] = 3 if a in sea else 1
    # walls: every wall triangle's footprint (its xz segment), widened by the radius; ledges first, so a real wall wins
    sets = ([(st, 4)] if st is not None and len(st) else []) + ([(jt, 2)] if jt is not None and len(jt) else []) + [(wt, 0)]
    for tris, val in sets:
      for ti, t in enumerate(tris.reshape(-1, 3)):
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
                            if val == 0 or walk[jj, ii] == 1 or (val == 4 and walk[jj, ii] == 3):
                                walk[jj, ii] = val
    hgt = np.nan_to_num(hgt, nan=0.0)
    return {'origin': [round(float(lo[0]), 3), round(float(lo[1]), 3)], 'cell': cell, 'w': w, 'h': h,
            'walk': base64.b64encode(zlib.compress(walk.tobytes(), 9)).decode(),
            'height': base64.b64encode(zlib.compress(hgt.astype(np.float16).tobytes(), 9)).decode()}


# The Underground Path's tunnel (com_chika): underground02 = Route 5 <-> Route 6 (Route 7 <-> 8's underground01 later:
# both tunnels share coordinates, so they'd need to be separate rooms).
ROOM_FLOORS = {'com_chika': ['underground02_00'], 'com_chika2': ['underground01_00']}
ROOM_SRC = {'com_chika2': 'com_chika'}        # Route 7 <-> 8's tunnel: its own room, from the same files
# GO Park (Fuchsia): Let's Go walks you from the lobby's reception (s001r01) into the park (gogo_park) and the play area
# (gogo_play) by script, so these doors are OURS: two on the lobby's north wall, a gate back on each park's south edge.
EXTRA_DOORS = {
    's001r01': [{'pos': [0.0, 0.0, -15.3], 'dest': 'gogo_park', 'to': [33.0, 0.0, 61.5]},
                {'pos': [8.0, 0.0, -15.3], 'dest': 'gogo_play', 'to': [30.0, 0.0, 46.5]}],
    'gogo_park': [{'pos': [33.0, 0.0, 63.1], 'dest': 's001r01', 'to': [0.0, 0.0, -14.0]}],
    'gogo_play': [{'pos': [30.0, 0.0, 48.2], 'dest': 's001r01', 'to': [8.0, 0.0, -14.0]}],
}
# GO Park holds Pokémon brought over from Pokémon GO in Let's Go; here it's a wild park of Kanto favourites (OURS: species,
# weights and levels).
EXTRA_WILD = {
    'gogo_park': [{'dex': d, 'weight': w, 'min': 20, 'max': 30} for d, w in
                  ((1, 6), (4, 6), (7, 6), (25, 10), (133, 10), (147, 4), (129, 10), (52, 10), (39, 10), (35, 8), (113, 2),
                   (131, 2), (143, 2), (137, 2), (138, 3), (140, 3), (142, 1), (123, 3), (127, 3), (128, 3))],
    'gogo_play': [{'dex': d, 'weight': w, 'min': 15, 'max': 25} for d, w in
                  ((25, 20), (133, 20), (16, 15), (19, 15), (10, 10), (13, 10), (43, 10))],
}
# The S.S. Anne (t006r0302..26, Let's Go's own rooms and doors): Let's Go boards it from Vermilion's dock by script, so
# the gangway is OUR door, on the dock's cross walkway where the ship's own exit lands you; entered walking west ("side").
EXTRA_WORLD_DOORS = {
    't006r0301': [{'pos': [243.6, 0.0, -2.0], 'dest': 't006r0302', 'to': [19.5, 0.0, 3.3], 'side': True}],
}
EXTRA_ROOMS = ['t006r03%02d' % n for n in range(2, 27)]


def patch_world_doors(out):
    """Add EXTRA_WORLD_DOORS to their chunks (chunk.json + index.json's door list); safe to run again."""
    ip = os.path.join(out, 'world/index.json')
    idx = json.load(open(ip))
    for cid, ds in EXTRA_WORLD_DOORS.items():
        cp = os.path.join(out, 'world', cid, 'chunk.json')
        c = json.load(open(cp))
        c['doors'] = [d for d in c.get('doors', []) if not d.get('extra')] + [dict(d, extra=True, rot=[0, 0, 0]) for d in ds]
        json.dump(c, open(cp, 'w'), separators=(',', ':'))
        ent = idx['chunks'][cid]
        ent['doors'] = sorted(set(ent.get('doors', [])) | {d['dest'] for d in ds})
    json.dump(idx, open(ip, 'w'), separators=(',', ':'))


ROOM_DEST = {('r007u01', 'com_chika'): 'com_chika2', ('r008u01', 'com_chika'): 'com_chika2'}


def convert_room(romfs, out, key):
    """A building's floors (bin/field/model/<key>/<key>NN_00.gfbmdl + _floor / _wall .gfbcol; Let's Go keeps a building's
    floors side by side in one space), textures from bin/archive/field/<key>.gfpak, its doors from placement.gfpak (zone
    path bin/field/model/<key>/...): 'area..' = out to the town, '<key>' = the stairs to the building's other floor."""
    import glob
    import lge_kanto_towns as T
    import lge_caves as C
    W = Writer(out)
    md = os.path.join(out, key)
    src = ROOM_SRC.get(key, key)       # the Let's Go folder holding this room's files
    os.makedirs(md, exist_ok=True)
    texs = textures_from(la_gfpak.Pack(os.path.join(romfs, 'bin/archive/field', src + '.gfpak')))
    info = {'name': key, 'interior': True, 'pieces': [], 'doors': [], 'decor': [], 'people': [], 'spots': []}
    fv, ft, fa, wv, wt, attr_names = [], [], [], [], [], []
    rst = []
    floors = sorted(glob.glob(os.path.join(romfs, 'bin/field/model', src, src + '[0-9][0-9]_00.gfbmdl')))
    if not floors:                     # Centers / Marts: one floor named <key>_00
        floors = sorted(glob.glob(os.path.join(romfs, 'bin/field/model', src, src + '_00.gfbmdl')))
    if key in ROOM_FLOORS:             # rooms whose files aren't named after them
        floors = [os.path.join(romfs, 'bin/field/model', src, f + '.gfbmdl') for f in ROOM_FLOORS[key]]
    if not floors:                     # caves: one piece pack per floor (0 model, then floor / wall collision)
        floors = sorted(glob.glob(os.path.join(romfs, 'bin/archive/field', src, src + '[0-9][0-9]*_00.gfpak')) +
                        glob.glob(os.path.join(romfs, 'bin/archive/field', src, src + '_00.gfpak')))   # Seafoam's 04_1 / 04_2; GO Park
        info['cave'] = True
    for fi, mp in enumerate(floors):
        if mp.endswith('.gfpak'):
            fp = la_gfpak.Pack(mp)
            stem = os.path.basename(mp)[:-6]
            ftex = dict(texs); ftex.update(textures_from(fp))
            model, cols = fp.data(0), []
            for i in range(1, len(fp.entries)):
                try:
                    names, v, t, a = read_col(fp.data(i))
                except Exception:
                    continue
                if len(t) and names:
                    cols.append(('wall' if any(n in BLOCKING for n in names) else 'floor', (names, v, t, a)))
        else:
            stem = os.path.basename(mp)[:-7]
            ftex, model, cols = texs, open(mp, 'rb').read(), []
            for kind in ('floor', 'wall'):
                cp = mp[:-7] + '_%s.gfbcol' % kind
                if os.path.isfile(cp):
                    cols.append((kind, read_col(open(cp, 'rb').read())))
        ids = W.model(model, ftex, os.path.join(md, stem + '.glb'))
        if ids:
            info['pieces'].append({'file': key + '/' + stem + '.glb', 'meshes': ids})
        fl = [v for kind, (names, v, t, a) in cols if kind == 'floor' and len(v)]
        if fl:
            fa_ = np.concatenate(fl)
            info.setdefault('floors', []).append({'stem': stem, 'lo': [round(float(x), 2) for x in fa_[:, [0, 2]].min(0)],
                                                  'hi': [round(float(x), 2) for x in fa_[:, [0, 2]].max(0)]})
        for kind, (names, v, t, a) in cols:
            if kind == 'floor':
                for n in names:
                    if n not in attr_names:
                        attr_names.append(n)
                base = sum(len(x) for x in fv)
                fv.append(v); ft.append(t + base); fa += [attr_names.index(names[k]) for k in a]
            else:
                keep = [k for k, n in enumerate(names) if n in BLOCKING and n != 'col_water']
                sel = [j for j, k in enumerate(a) if k in keep]
                shore = [j for j, k in enumerate(a) if names[k] == 'col_water']
                base = sum(len(x) for x in wv)
                wv.append(v); wt.append(t[sel] + base); rst.append(t[shore] + base)
        zp = 'bin/field/model/%s/%s_zone.gfbcol' % (src, stem)
        for ar, z in all_zones_with(romfs, zp):
            # Strong Push boulders (decor section 2, kairiki_rock): one model at the origin, placed by the app per rock.
            # Let's Go's kairiki_wall barriers (opened by pushing a boulder onto a switch) are left out until the
            # switches exist: as plain scenery they'd block the way for good.
            for e in T.vec(z, 2):
                ss = T.find_strings(e)
                mdl = next((x for x in ss if x.endswith('kairiki_rock.gfbmdl')), None)
                if not mdl:
                    continue
                pos, rot = T.transform(e)
                fn = key + '/kairiki_rock.glb'
                if not os.path.isfile(os.path.join(out, fn)):
                    bm = la_gfpak.Pack(os.path.join(romfs, 'bin/archive/field/buildmodel.gfpak'))
                    W.model(bm.file(mdl), textures_from(bm), os.path.join(out, fn), place=((0, 0, 0), (0, 0, 0), (1, 1, 1)))
                info.setdefault('rocks', []).append({'pos': [round(x * CM, 3) for x in pos], 'rot': round(float(rot[1]), 2),
                                                     'model': fn, 'floor': fi})
            for e in T.vec(z, 4):
                pos, rot = T.transform(e)
                ss = T.find_strings(e)
                to, dest = C.door_target(e)
                dest = dest or next((s for s in ss if not s.startswith('bin/')), None)
                dest = ROOM_DEST.get((key, dest), dest)
                info['doors'].append({'pos': [round(x * CM, 3) for x in pos], 'rot': rot, 'floor': fi,
                                      'dest': dest,
                                      'to': [round(x * CM, 3) for x in to]})
    FV = np.concatenate(fv) if fv else np.zeros((0, 3))
    WV = np.concatenate(wv) if wv else np.zeros((0, 3))
    FT = np.concatenate(ft) if ft else np.zeros((0, 3), int)
    WT = np.concatenate(wt) if wt else np.zeros((0, 3), int)
    RST = np.concatenate(rst) if rst else np.zeros((0, 3), int)
    for d in EXTRA_DOORS.get(key, []):
        info['doors'].append(dict(d, rot=[0, 0, 0], floor=0))
    if key in EXTRA_WILD and info.get('floors'):
        info['floors'][0]['wild'] = EXTRA_WILD[key]
    info['walk'] = walk_grid(FV, FT, fa, attr_names, WV, WT, radius=0.25, st=RST)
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
    areas = sys.argv[3:] or ['area02']
    convert_world(romfs, out, areas)
    # every building a converted chunk's door leads to (and that's on disk), listed in world/index.json "rooms"
    ip = os.path.join(out, 'world/index.json')
    idx = json.load(open(ip))
    patch_world_doors(out)
    idx = json.load(open(ip))
    want = set(ROOMS) | set(EXTRA_ROOMS)
    for cid in idx['chunks']:
        for d in json.load(open(os.path.join(out, 'world', cid, 'chunk.json'))).get('doors', []):
            if d.get('dest') and not d['dest'].startswith('area') and d['dest'] != 'forest':
                want.add(d['dest'])
    rooms, todo, seen = [], sorted(want), set()
    while todo:                        # rooms, and the rooms they lead to (the Underground Path's tunnel)
        room = todo.pop(0)
        if room in seen:
            continue
        seen.add(room)
        src = ROOM_SRC.get(room, room)
        if os.path.isdir(os.path.join(romfs, 'bin/field/model', src)) and \
                os.path.isfile(os.path.join(romfs, 'bin/archive/field', src + '.gfpak')):
            convert_room(romfs, out, room)
            rooms.append(room)
            for d in json.load(open(os.path.join(out, room, 'map.json'))).get('doors', []):
                t = d.get('dest') or ''
                if t and t != room and not t.startswith('area') and t != 'forest' and t not in seen:
                    todo.append(t)
        else:
            print('room not on disk (skipped):', room)
    rooms.sort()
    idx['rooms'] = rooms
    json.dump(idx, open(ip, 'w'), separators=(',', ':'))
    manifest(out)
