#!/usr/bin/env python3
"""Let's Go Pikachu / Eevee (and Sword / Shield) .gfbmdl models -> .glb.

    python3 tools/lge_model.py <model.gfbmdl> <textures.gfpak | dir of .bntx> <out.glb>

GFBMDL is a FlatBuffer (read with sv_fb). Fields as found in the files (checked on the Pallet Town lab, t001r0301_00):
  Model:     0 version, 1 bounding box (struct), 2 texture names, 3 shader names, 4 (empty), 5 material names,
             6 materials, 7 groups, 8 meshes, 9 bones, 10 collision groups
  Group:     0 bone index, 1 mesh index, 2 bounding box, 3 layer
  Mesh:      0 polygons, 1 attributes, 2 vertex data (interleaved, attributes in order)
  Polygon:   0 material index, 1 faces (u16 triangle list)
  Attribute: 0 kind (0 position, 1 normal, 2 tangent, 3..6 uv 1..4, 7 colour 1, 8 colour 2, 11 bone index,
             12 bone weight, 13 binormal), 1 format (0 f32, 1 f16, 3 u8 unorm (bone indices too), 8 u8 unorm weights, 5 u16 unorm, 2 u8 uint), 2 count
  Material:  0 name, 1 shader, 11 texture maps {0 sampler, 1 texture name index, ...}, 13 floats {0 name, 1 value},
             14 colours {0 name, 1 rgb}
  Bone:      0 name, 2 parent (-1 = root), 5 scale, 6 rotation (euler, radians), 7 translation
The output is in metres (the files are in centimetres). Mesh vertices are in the space of their group's bone: each group becomes a node at that bone's world transform.
Textures come from the room's own .gfpak (BNTX, named inside the file).
"""
import io, math, os, struct, sys
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(__file__))
import sv_fb, sv_bntx
from sv_model import Glb

FMT = {0: ('<f4', 4, False), 1: ('<f2', 2, False), 2: ('u1', 1, False), 3: ('u1', 1, True), 8: ('u1', 1, True), 5: ('<u2', 2, True),
       4: ('<u2', 2, False)}
BASE_SAMPLERS = ('Texture01', 'TextureMap01', 'BaseColorMap', 'Col0Tex')


def textures(src):
    out = {}
    blobs = []
    if os.path.isdir(src):
        blobs = [open(os.path.join(src, f), 'rb').read() for f in os.listdir(src) if f.endswith('.bntx')]
    else:
        import la_gfpak
        p = la_gfpak.Pack(src)
        blobs = [p.data(i) for i in range(len(p.entries))]
    for d in blobs:
        if d[:4] != b'BNTX':
            continue
        try:
            name, img, _ = sv_bntx.read(d)
            out[name] = img
        except Exception as e:
            print('texture skipped:', e)
    return out


def euler_q(x, y, z):
    """Z * Y * X (as Scarlet's skeletons), returned as a 3x3 matrix."""
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return rz @ ry @ rx


def bone_world(bones):
    loc = []
    for b in bones:
        s = struct.unpack_from('<3f', b.b, b.pos + b.off(5)) if b.has(5) else (1, 1, 1)
        r = struct.unpack_from('<3f', b.b, b.pos + b.off(6)) if b.has(6) else (0, 0, 0)
        t = struct.unpack_from('<3f', b.b, b.pos + b.off(7)) if b.has(7) else (0, 0, 0)
        m = np.eye(4)
        m[:3, :3] = euler_q(*r) @ np.diag(s)
        m[:3, 3] = t
        loc.append((b.scalar(2, 'i', -1), m))
    world = [None] * len(loc)

    def w(i):
        if world[i] is None:
            p, m = loc[i]
            world[i] = m if p < 0 or p >= len(loc) or p == i else w(p) @ m
        return world[i]
    return [w(i) for i in range(len(loc))]


def read_mesh(m):
    attrs = [(a.scalar(0, 'I'), a.scalar(1, 'I'), a.scalar(2, 'I')) for a in m.vec_table(1)]
    data = m.vec_bytes(2)
    stride = sum(FMT[f][1] * c for _, f, c in attrs)
    n = len(data) // stride
    dt = np.dtype([('a%d' % i, FMT[f][0], (c,)) for i, (_, f, c) in enumerate(attrs)])
    arr = np.frombuffer(data[:n * stride], dt)
    out = {}
    for i, (k, f, c) in enumerate(attrs):
        v = arr['a%d' % i].astype(np.float32)
        if FMT[f][2]:
            v /= 255.0 if FMT[f][1] == 1 else 65535.0
        out.setdefault(k, v)
    polys = [(p.scalar(0, 'I'), np.array(p.vec_scalar(1, 'H'), np.uint32)) for p in m.vec_table(0)]
    return out, polys


def convert(path, texsrc, out, scale=0.01):
    b = open(path, 'rb').read()
    r = sv_fb.root(b)
    tex_names = r.vec_string(2)
    mats = r.vec_table(6)
    texs = textures(texsrc)
    g = Glb()
    mat_index = {}

    def material(mi):
        if mi in mat_index:
            return mat_index[mi]
        m = mats[mi]
        name, shader = m.string(0), m.string(1) or ''
        gm = {'name': name, 'pbrMetallicRoughness': {'metallicFactor': 0.0, 'roughnessFactor': 1.0},
              'extras': {'shader': shader}}
        maps = {}
        for t in m.vec_table(11):
            ti = t.scalar(1, 'I')
            tn = tex_names[ti] if ti < len(tex_names) else None
            if tn in texs:
                maps.setdefault(t.string(0) or '', tn)
        base = next((maps[k] for k in BASE_SAMPLERS if k in maps), None)
        if base and base.startswith('shadow'):
            # drop shadows are multiplied onto the floor in the game: a black image whose alpha is the darkening
            src = texs[base].convert('L')
            lo, hi = src.getextrema()
            a = src.point(lambda v: int((hi - v) / max(hi - lo, 1) * 150))
            img = Image.merge('RGBA', (*[Image.new('L', src.size, 0)] * 3, a))
            gm['pbrMetallicRoughness']['baseColorTexture'] = {'index': g.texture(base + '_mul', img)}
            gm['alphaMode'] = 'BLEND'
        elif base and 'comlight' in base:
            # a light cone added over the room: a faint glow
            gm['pbrMetallicRoughness']['baseColorFactor'] = [1, 1, 1, 0.08]
            gm['alphaMode'] = 'BLEND'
            gm['emissiveFactor'] = [0.3, 0.28, 0.25]
        elif base:
            img = texs[base]
            gm['pbrMetallicRoughness']['baseColorTexture'] = {'index': g.texture(base, img)}
            if img.mode == 'RGBA' and img.getextrema()[3][0] < 250:
                gm['alphaMode'] = 'BLEND' if ('Window' in shader or 'glass' in name or 'shadow' in name
                                              or 'light' in name) else 'MASK'
        if 'EmissionMap' in maps and 'Emission' in shader:
            gm['emissiveTexture'] = {'index': g.texture(maps['EmissionMap'], texs[maps['EmissionMap']])}
            gm['emissiveFactor'] = [1.0, 1.0, 1.0]
        floats = {f.string(0): f.scalar(1, 'f', 1.0) for f in m.vec_table(13)}
        if floats.get('Transparent', 1.0) < 1.0:
            gm['alphaMode'] = 'BLEND'
        g.mats.append(gm)
        mat_index[mi] = len(g.mats) - 1
        return mat_index[mi]

    pokemon = any((m.string(1) or '').startswith('Poke') for m in mats)
    meshes = r.vec_table(8)
    world = bone_world(r.vec_table(9))
    done = {}
    for grp in r.vec_table(7):
        bi, mi = grp.scalar(0, 'I'), grp.scalar(1, 'I')
        if mi >= len(meshes):
            continue
        if mi not in done:
            v, polys = read_mesh(meshes[mi])
            if 0 not in v:
                continue
            attrs = {'POSITION': g.acc(np.ascontiguousarray(v[0][:, :3]), 5126, 'VEC3', minmax=True)}
            if 1 in v:
                nrm = v[1][:, :3].copy()
                l = np.linalg.norm(nrm, axis=1, keepdims=True); l[l == 0] = 1
                attrs['NORMAL'] = g.acc(np.ascontiguousarray(nrm / l, np.float32), 5126, 'VEC3')
            if 3 in v:
                uv = v[3][:, :2].copy(); uv[:, 1] = 1.0 - uv[:, 1]
                attrs['TEXCOORD_0'] = g.acc(np.ascontiguousarray(uv), 5126, 'VEC2')
            if 7 in v and not pokemon:        # Pokemon models carry data (not colour) in their vertex colours
                attrs['COLOR_0'] = g.acc(np.ascontiguousarray(np.clip(v[7][:, :4], 0, 1)), 5126, 'VEC4')
            prims = [{'attributes': attrs, 'indices': g.acc(f, 5125, 'SCALAR', 34963), 'material': material(m)}
                     for m, f in polys if len(f)]
            g.meshes.append({'name': 'mesh%d' % mi, 'primitives': prims})
            done[mi] = len(g.meshes) - 1
        g.nodes.append({'mesh': done[mi], 'matrix': world[bi].T.flatten().tolist() if bi < len(world) else
                        np.eye(4).flatten().tolist()})
    roots = list(range(len(g.nodes)))
    g.nodes.append({'name': 'root', 'scale': [scale] * 3, 'children': roots})   # game units are cm; ours metres
    g.scene_roots = [len(g.nodes) - 1]
    g.write(out)
    print('%s: %d nodes, %d meshes, %d materials -> %s' % (os.path.basename(path), len(g.nodes), len(g.meshes),
                                                          len(g.mats), out))


if __name__ == '__main__':
    convert(sys.argv[1], sys.argv[2], sys.argv[3])
