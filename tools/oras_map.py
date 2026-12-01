#!/usr/bin/env python3
"""
Omega Ruby / Alpha Sapphire (3DS) field maps -> glb + PNG textures, for the game's overworld.

Input: the ROM's romfs unpacked with Pokemon-Game's tools/3ds_decomp.py (ephemeral, in /tmp; never committed).
  a/0/3/9/NNNN.bin = "GR" containers: u16 'GR', u16 version, u32 0x80, then u32 offsets: [0] the terrain BCH,
  [1] the 'coll' block, ...; Littleroot = member 0006 (model world01_02_04, RECON.md in Pokemon-Game's
  "Reverse Engineering/Pokemon Omega Ruby").
  a/1/5/2/*.bch = texture BCHs; each map's textures are in the BCH sharing the most texture names with its
  materials (per-map textures like chip_gake01 differ between maps, so no global name index).

Model decoding follows SPICA's H3D readers exactly (gdkchan, The Unlicense), with Pokemon-Game's tools/bch.py for
the container + SPICA-exact relocation (all pointers absolute afterwards):
  H3DModel (find_map_model): Materials list at +0x34 / count +0x38 (0x2C each: Texture0..2 names at +0x1C..+0x24),
  Meshes at +0x40 / count +0x44, stride 0x38: u16 MaterialIndex, u8 Flags @+0x03, u16 NodeIndex @+0x04, u16 Key @+0x06
  (priority = bits 0-7, layer = bits 8-9), EnableCommands (ptr, word count) @+0x08, SubMeshes (ptr, count) @+0x10,
  DisableCommands @+0x18, MeshCenter @+0x20.
  EnableCommands: attribute formats 0x201/0x202, buffer 0 offset 0x203 (vertex data, absolute), config1 0x204,
  config2 0x205 (stride = bits 16-23), fixed attributes 0x232-0x235, VSH_NUM_ATTR 0x242, permutation 0x2BB/0x2BC,
  vertex shader float uniforms 0x2C0/0x2C1-0x2C8: uniform 6 = position offset, uniform 7 = scales (x position, y
  normal, z tangent, w colour), uniform 8 (x/y/z texcoord 0-2, w bone weight).
  H3DSubMesh (0x34): u8 skinning, pad, u16 bone count, u16[20] bones, Commands (ptr, word count) @+0x2C:
  0x227 index buffer (bit 31 = 16-bit), 0x228 index count, 0x25E primitive mode (bits 8+: 0 triangles, 1 strip, 2 fan).
  Vertex attributes are packed in permutation order; shorts and floats are 2-byte aligned (VerticesConverter).

Output (<out_dir>/<slug>/): land.glb (one primitive per sub-mesh, its material's texture 0), PNGs, map.json.

Usage: python3 tools/oras_map.py <romfs_unpacked_root> <member> <out_dir> <slug>
"""
import json, os, struct, sys
import numpy as np
from PIL import Image
sys.path.insert(0, '/home/user/Pokemon-Game/tools')
sys.path.insert(0, os.path.dirname(__file__))
import bch
from usum_models import pica_commands, vec_f24, decode_texture, f24, uv_transform, mirrored, TEXENV_BASE

TEX_FMT = {0: 'RGBA8', 1: 'RGB8', 2: 'RGBA5551', 3: 'RGB565', 4: 'RGBA4', 5: 'LA8', 6: 'HiLo8', 7: 'L8', 8: 'A8',
           9: 'LA4', 10: 'L4', 11: 'A4', 12: 'ETC1', 13: 'ETC1A4'}
TEX_BPP = {'RGBA8': 32, 'RGB8': 24, 'RGBA5551': 16, 'RGB565': 16, 'RGBA4': 16, 'LA8': 16, 'HiLo8': 16, 'L8': 8,
           'A8': 8, 'LA4': 8, 'L4': 4, 'A4': 4, 'ETC1': 4, 'ETC1A4': 8}
ATTR = ['Position', 'Normal', 'Tangent', 'Color', 'TexCoord0', 'TexCoord1', 'TexCoord2', 'BoneIndex', 'BoneWeight']
FMT_NP = ['<i1', '<u1', '<i2', '<f4']
FMT_SIZE = [1, 1, 2, 4]
# Omega Ruby's field camera, fitted to an in-game Littleroot screenshot (house size / spacing / door line matched;
# game units = Platinum's 16 per tile): much lower and closer than Platinum's.
CAMERA = {'pitch': 38.0, 'fov': 32.0, 'dist': 300.0, 'lift': 10.0, 'near': 10.0, 'far': 3000.0}
# H3D textures are stored bottom-up relative to GFL2's (Ultra Moon models): flip V (checked against the screenshot:
# unflipped, the house walls sampled the roof texture's cream corner)
FLIPV = os.environ.get('FLIPV', '0') == '1'   # (debug only; the per-texture rule below does the real work)
# Our ETC1 / ETC1A4 decoder gives images upside down compared with the raw formats (RGB565, RGBA4...): flip V on units
# whose texture is ETC. Checked Dec 2026: Littleroot and Iki Town are all ETC (flipping everything looked right),
# Vaniville mixes both (raw ts_kabe02 planters right unflipped, ETC lamps / bushes / bark right only flipped).
ETC_FORMATS = ('ETC1', 'ETC1A4')
# (X/Y: no flip; checked on Vaniville: flipped, the planter edges sampled the magenta corner of ts_kabe02 and the
# shutters came out blue instead of brown)
SPAWN = {'littleroot': [0, -135], 'vaniville_town': [0, 430]}   # ORAS units: on the path in front of the player's house


def u16(d, o): return struct.unpack_from('<H', d, o)[0]
def u32(d, o): return struct.unpack_from('<I', d, o)[0]


def words(d, ptr, n):
    return list(struct.unpack_from('<%dI' % n, d, ptr)) if n else []


def uniforms(cmds):
    """PICACommandReader's float uniforms: index 0x2C0 (bit 31 = 32-bit floats), data 0x2C1-0x2C8."""
    U = {}
    idx = 0; f32 = False; f24w = []
    for reg, p in cmds:
        if reg == 0x2C0:
            idx = (p[0] & 0xff) << 2; f32 = (p[0] >> 31) != 0; f24w = []
        elif 0x2C1 <= reg <= 0x2C8:
            for v in p:
                ui = (idx >> 2) & 0x5f
                if f32:
                    U.setdefault(ui, [0.0, 0.0, 0.0, 0.0])[3 - (idx & 3)] = struct.unpack('<f', struct.pack('<I', v))[0]
                else:
                    f24w.append(v)
                    if (idx & 3) == 2:
                        U[ui] = vec_f24(*f24w)[::-1] if False else vec_f24(*f24w)
                        f24w = []; idx += 1
                idx += 1
    return U


def mesh_layout(cmds):
    fmts = attrs = perm = 0
    addr = stride = total = 0
    fixed_idx = 0; fixed = {}
    for reg, p in cmds:
        v = p[0]
        if reg == 0x201: fmts |= v
        elif reg == 0x202: fmts |= v << 32
        elif reg == 0x203: addr = v
        elif reg == 0x204: attrs |= v
        elif reg == 0x205: attrs |= (v & 0xffff) << 32; stride = (v >> 16) & 0xff
        elif reg == 0x232: fixed_idx = v
        elif 0x233 <= reg <= 0x235: fixed.setdefault(fixed_idx, [0, 0, 0])[reg - 0x233] = v
        elif reg == 0x242: total = v + 1
        elif reg == 0x2BB: perm |= v
        elif reg == 0x2BC: perm |= v << 32
    U = uniforms(cmds)
    sc = U.get(7, [1, 1, 1, 1]); sc2 = U.get(8, [1, 1, 1, 1])
    # SPICA reads uniform vectors as X..W; our uniforms() stores [x, y, z, w]
    scale = {'Position': sc[0], 'Normal': sc[1], 'Tangent': sc[2], 'Color': sc[3],
             'TexCoord0': sc2[0], 'TexCoord1': sc2[1], 'TexCoord2': sc2[2], 'BoneWeight': sc2[3]}
    out, fix = [], []
    for i in range(total):
        if (fmts >> (48 + i)) & 1:
            name = ATTR[(perm >> i * 4) & 0xf] if ((perm >> i * 4) & 0xf) < 9 else 'User'
            w = fixed.get(i, [0, 0, 0])
            fix.append((name, vec_f24(*w)))
        else:
            pi = (attrs >> i * 4) & 0xf
            nm = (perm >> pi * 4) & 0xf
            f = (fmts >> pi * 4) & 0xf
            name = ATTR[nm] if nm < 9 else 'User'
            out.append({'name': name, 'fmt': f & 3, 'n': (f >> 2) + 1, 'scale': scale.get(name, 1.0) or 1.0})
    return {'addr': addr, 'stride': stride, 'attrs': out, 'fixed': fix, 'offset': U.get(6, [0, 0, 0, 0])}


def decode_vertices(d, lay, count):
    raw = np.frombuffer(bytes(d[lay['addr']:lay['addr'] + count * lay['stride']]), dtype=np.uint8)
    rows = raw.reshape(count, lay['stride'])
    out = {}
    off = 0
    for a in lay['attrs']:
        if a['fmt'] >= 2:
            off += off & 1
        size = FMT_SIZE[a['fmt']] * a['n']
        vals = np.frombuffer(rows[:, off:off + size].tobytes(), dtype=np.dtype(FMT_NP[a['fmt']])).reshape(count, a['n'])
        out[a['name']] = vals.astype(np.float32) * a['scale']
        off += size
    for name, val in lay['fixed']:
        out.setdefault(name, np.tile(np.array(val[:4], np.float32), (count, 1)))
    if 'Position' in out:
        out['Position'] = out['Position'][:, :3] + np.array(lay['offset'][:3], np.float32)
    return out


def index16_targets(model):
    """Byte addresses of words relocated against RawDataIndex16 (H3D section 7): SPICA marks those index buffers as
    16-bit by the relocation, and bch.py's pass adds the data base without setting bit 31."""
    d = model.orig
    out = set()
    o, end = model.reloc_off, model.reloc_off + model.reloc_len
    while o < end:
        e = u32(d, o); o += 4
        target, source = (e >> 25) & 0xF, (e >> 29) & 0x7
        if target == 7:
            out.add(model._section_base(source) + (e & 0x1FFFFFF) * 4)
    return out


def submeshes(d, mesh_rec, idx16=frozenset()):
    ptr, n = u32(d, mesh_rec + 0x10), u32(d, mesh_rec + 0x14)
    out = []
    for i in range(n):
        s = ptr + i * 0x34
        cp, cn = u32(d, s + 0x2C), u32(d, s + 0x30)
        idx_addr = cnt = mode = 0
        is16 = False
        w = words(d, cp, cn)
        k = 0
        while k + 1 < len(w):          # find 0x227's parameter word to look up its relocation
            hdr = w[k + 1]
            if (hdr & 0xffff) == 0x227:
                is16 = (cp + 4 * k) in idx16
            k += 2 + ((hdr >> 20) & 0x7ff)
            k += k & 1
        for reg, p in pica_commands(w):
            if reg == 0x227: idx_addr = p[0]
            elif reg == 0x228: cnt = p[0]
            elif reg == 0x25E: mode = p[0] >> 8
        is16 = is16 or (idx_addr >> 31) != 0
        a = idx_addr & 0x7fffffff
        idx = list(struct.unpack_from('<%dH' % cnt, d, a)) if is16 else list(d[a:a + cnt])
        if mode == 1:      # strip -> triangles
            tri = []
            for k in range(len(idx) - 2):
                t = (idx[k], idx[k + 1], idx[k + 2]) if k % 2 == 0 else (idx[k + 1], idx[k], idx[k + 2])
                tri += t
            idx = tri
        elif mode == 2:
            idx = [x for k in range(1, len(idx) - 1) for x in (idx[0], idx[k], idx[k + 1])]
        out.append(idx)
    return out


def material_pica(d, mrec):
    """H3DMaterial (0x2C) + H3DMaterialParams (SPICA field order; offsets checked on Littleroot): +0x0C three
    H3DTextureCoords (u8 flags, transform type, mapping type, s8 camera; Vector2 scale; float rotation; Vector2
    translation = 24 bytes), +0x58 Emission, Ambient, Diffuse, Specular0, Specular1, Constant0-5, Blend (RGBA bytes),
    +0x88 ColorScale, +0xA4 LayerConfig, FresnelSelector, BumpMode, BumpTexture, +0xA8 LUTConfigCommands (6 words),
    +0xC0 ConstantColors (4 bits per stage), +0xC8 FragmentShaderCommands (pointer, word count). The fragment commands
    hold the TexEnv stages (0xC0.. per stage: source, operand, combiner, colour, scale), update buffer 0xE0, buffer
    colour 0xFD, blend 0x101, alpha test 0x104, stencil 0x105 / 0x106, depth / colour mask 0x107, culling 0x040,
    and vertex shader float uniform 10 = the texture coordinate source of each unit."""
    mp = u32(d, mrec)
    col = lambda o: list(d[mp + o:mp + o + 4])
    tcs = []
    for k in range(3):
        o = mp + 0x0C + 24 * k
        tcs.append({'type': d[o + 1], 'mapping': d[o + 2], 'scale': struct.unpack_from('<2f', d, o + 4),
                    'rot': struct.unpack_from('<f', d, o + 12)[0], 'trans': struct.unpack_from('<2f', d, o + 16)})
    cc = struct.unpack_from('<i', d, mp + 0xC0)[0]
    fp, fn = u32(d, mp + 0xC8), u32(d, mp + 0xCC)
    cmds = pica_commands(words(d, fp, fn))
    regs = {}
    for reg, p in cmds:
        regs.setdefault(reg, p[0])
    stages = []
    for b in TEXENV_BASE:
        src, op, comb, sc = regs.get(b, 0xfff0fff), regs.get(b + 1, 0), regs.get(b + 2, 0), regs.get(b + 4, 0)
        stages.append({'sc': [src & 15, (src >> 4) & 15, (src >> 8) & 15],
                       'sa': [(src >> 16) & 15, (src >> 20) & 15, (src >> 24) & 15],
                       'oc': [op & 15, (op >> 4) & 15, (op >> 8) & 15],
                       'oa': [(op >> 12) & 7, (op >> 16) & 7, (op >> 20) & 7],
                       'cc': comb & 15, 'ca': (comb >> 16) & 15, 'xc': sc & 3, 'xa': (sc >> 16) & 3})
    upd = regs.get(0xE0, 0)
    for i in range(1, 5):
        stages[i]['uc'] = bool(upd & (0x100 << (i - 1)))
        stages[i]['ua'] = bool(upd & (0x1000 << (i - 1)))
    bc = regs.get(0xFD, 0)
    U = uniforms(cmds)
    src = U.get(10, [0, 1, 2, 2])
    consts = [col(0x6C + 4 * k) for k in range(6)]
    bf = regs.get(0x101, 0)
    lut = []
    sel, scale_ = 0, 0
    absv = 0
    for reg, p in pica_commands(words(d, mp + 0xA8, 6)):
        if reg == 0x1D0: absv = p[0]
        elif reg == 0x1D1: sel = p[0]
        elif reg == 0x1D2: scale_ = p[0]
    return {'stages': stages, 'buffer': [bc & 255, (bc >> 8) & 255, (bc >> 16) & 255, bc >> 24],
            'assign': [(cc >> (4 * k)) & 15 for k in range(6)], 'consts': consts,
            'emission': col(0x58), 'ambient': col(0x5C), 'diffuse': col(0x60), 'spec0': col(0x64), 'spec1': col(0x68),
            'bump': d[mp + 0xA7] if d[mp + 0xA6] else -1, 'tcs': tcs, 'src': [int(round(x)) for x in src[:3]],
            'blend_raw': bf, 'blend': ((bf >> 16) & 15) == 6 and ((bf >> 20) & 15) == 7,
            'blend_mul': ((bf >> 16) & 15) == 0 and ((bf >> 20) & 15) in (2, 4),   # src ZERO, dst SRC_COLOR = multiply
            'blend_add': ((bf >> 16) & 15) == 6 and ((bf >> 20) & 15) == 1,        # src SRC_ALPHA, dst ONE = additive
            'atest': regs.get(0x104, 0), 'cull': regs.get(0x040, 2) & 3, 'stencil': regs.get(0x105, 0),
            'stencil_op': regs.get(0x106, 0), 'depth': regs.get(0x107, 0x1f71),
            'luts': [{'h': None, 'in': 0, 'scale': 0, 'abs': False} for _ in range(3)], 'vcol': 'raw'}


def unit_wraps(d, mrec):
    """TEXUNIT0/1/2_PARAM (0x083 / 0x093 / 0x09B) from the material's texture commands: wrap T bits 8-10, S bits
    12-14 (0 clamp, 1 border, 2 repeat, 3 mirror)."""
    tp, tn = u32(d, mrec + 0x10), u32(d, mrec + 0x14)
    out = [(2, 2, True)] * 3
    for reg, p in pica_commands(words(d, tp, tn)) if tn < 4096 else []:
        for k, r in enumerate((0x083, 0x093, 0x09B)):
            if reg == r:
                # + bit 1 = magnification linear, bit 2 = minification linear (Citra's TexturingRegs)
                out[k] = ((p[0] >> 12) & 7, (p[0] >> 8) & 7, bool(p[0] & 6))
    return out


def texture_sources(root):
    """Every texture table in the map texture archive (a/1/5/2) and the area packs (a/0/1/4 'AD' containers, which
    embed several BCHs: a town's own textures such as Littleroot's roofs live there): [(file, bch, table)]."""
    out = []
    for sub in ARCHIVES[GAME][2]:
        tdir = os.path.join(root, sub)
        for f in sorted(os.listdir(tdir)):
            raw = open(os.path.join(tdir, f), 'rb').read()
            i = raw.find(b'BCH\0')
            while i >= 0:
                try:
                    b = bch.BCH(raw, i)
                    tt = b.texture_table()
                    if tt:
                        out.append((sub + '/' + f, b, tt))
                except Exception:
                    pass
                i = raw.find(b'BCH\0', i + 1)
    return out


def pick_textures(root, names):
    """The file sharing the most texture names first, then the rest by overlap, filling only names still missing."""
    srcs = texture_sources(root)
    by_file = {}
    for f, b, tt in srcs:
        by_file.setdefault(f, []).append((b, tt))
    order = sorted(by_file, key=lambda f: -len(names & set().union(*[set(t) for _, t in by_file[f]])))
    chosen = {}
    for f in order:
        for b, tt in by_file[f]:
            for n in names & set(tt):
                chosen.setdefault(n, (b.data, tt[n], f))
    return chosen


def glb(prims, images, path):
    bins, views, accs, mats, gl_imgs, texs = [], [], [], [], [], []
    off = [0]

    def view(b, target=None):
        b += b'\0' * ((4 - len(b) % 4) % 4)
        v = {'buffer': 0, 'byteOffset': off[0], 'byteLength': len(b)}
        if target: v['target'] = target
        bins.append(b); off[0] += len(b); views.append(v)
        return len(views) - 1

    def acc(arr, ctype, typ, target, minmax=False):
        a = {'bufferView': view(arr.tobytes(), target), 'componentType': ctype, 'count': len(arr), 'type': typ}
        if minmax:
            a['min'] = arr.min(0).tolist(); a['max'] = arr.max(0).tolist()
        accs.append(a)
        return len(accs) - 1

    img_index = {}
    for name, im in images.items():
        bio = __import__('io').BytesIO(); im.save(bio, 'PNG')
        gl_imgs.append({'bufferView': view(bio.getvalue()), 'mimeType': 'image/png', 'name': name})
        texs.append({'source': len(gl_imgs) - 1, 'sampler': 0})
        img_index[name] = len(texs) - 1
    meshes, nodes = [], []
    for p in prims:
        attrs = {'POSITION': acc(p['pos'].astype(np.float32), 5126, 'VEC3', 34962, True)}
        if p.get('nrm') is not None:
            n = p['nrm'][:, :3].astype(np.float32)
            n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
            attrs['NORMAL'] = acc(n, 5126, 'VEC3', 34962)
        if p.get('uv') is not None:
            attrs['TEXCOORD_0'] = acc(p['uv'].astype(np.float32), 5126, 'VEC2', 34962)
        if p.get('uv2') is not None:
            attrs['TEXCOORD_1'] = acc(p['uv2'].astype(np.float32), 5126, 'VEC2', 34962)
        if p.get('col') is not None:
            attrs['COLOR_0'] = acc(p['col'].astype(np.float32), 5126, 'VEC4', 34962)
        mat = {'name': p['mat'], 'pbrMetallicRoughness': {'metallicFactor': 0, 'roughnessFactor': 1},
               'extensions': {'KHR_materials_unlit': {}}, 'doubleSided': True}
        if p['tex'] in img_index:
            mat['pbrMetallicRoughness']['baseColorTexture'] = {'index': img_index[p['tex']]}
            if p.get('alpha'):
                mat['alphaMode'] = 'MASK'; mat['alphaCutoff'] = 0.5
        mats.append(mat)
        idx = np.array(p['idx'], np.uint32)
        meshes.append({'name': p['mat'], 'primitives': [{'attributes': attrs, 'indices': acc(idx, 5125, 'SCALAR', 34963),
                                                          'material': len(mats) - 1}]})
        nodes.append({'mesh': len(meshes) - 1, 'name': p['mat']})
    j = {'asset': {'version': '2.0', 'generator': 'oras_map.py'}, 'extensionsUsed': ['KHR_materials_unlit'],
         'scene': 0, 'scenes': [{'nodes': list(range(len(nodes)))}], 'nodes': nodes, 'meshes': meshes,
         'materials': mats, 'accessors': accs, 'bufferViews': views,
         'samplers': [{'magFilter': 9728, 'minFilter': 9728, 'wrapS': 10497, 'wrapT': 10497}],
         'buffers': [{'byteLength': off[0]}]}
    if gl_imgs:
        j['images'] = gl_imgs; j['textures'] = texs
    js = json.dumps(j).encode(); js += b' ' * ((4 - len(js) % 4) % 4)
    b = b''.join(bins)
    with open(path, 'wb') as f:
        f.write(struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(b)))
        f.write(struct.pack('<II', len(js), 0x4E4F534A)); f.write(js)
        f.write(struct.pack('<II', len(b), 0x004E4942)); f.write(b)


def model_prims(root, model, tag, xform=None, sources=None):
    """One H3D model -> (prims, side, pngs, images). `tag` keeps material names unique when several models share a
    glb; `xform(pos)` places the model (map placements); `sources` = extra texture tables searched first (a model's own
    BCH)."""
    d = model.data
    info = model.find_map_model()
    desc = info['descriptor']
    mats = model.materials()
    mesh_ptr, mesh_n = u32(d, desc + 0x40), u32(d, desc + 0x44)
    names = {n for m in mats for n in (m['tex0'], m['tex1'], m['tex2']) if n and n != 'projection_dummy'}
    images = {}
    fmts = {}
    chosen = {}
    for b, tt in (sources or []):
        for n in names & set(tt):
            chosen.setdefault(n, (b.data, tt[n], 'own'))
    rest = names - set(chosen)
    if rest:
        chosen.update(pick_textures(root, rest))
    for n, (tdata, t, f) in chosen.items():
        fmt = TEX_FMT.get(t['fmt'], 'ETC1')
        size = t['width'] * t['height'] * TEX_BPP[fmt] // 8
        try:
            images[n] = decode_texture(bytes(tdata[t['addr']:t['addr'] + size]), t['width'], t['height'], fmt)
            fmts[n] = fmt
        except Exception as e:
            print('texture', n, fmt, e)
    missing = names - set(images)
    if missing:
        print('missing textures:', sorted(missing))
    prims = []
    side, pngs = {}, {}
    idx16 = index16_targets(model)
    bones = skeleton(d, desc)
    for i in range(mesh_n):
        rec = mesh_ptr + i * 0x38
        mi = u16(model.orig, rec)
        key = u16(d, rec + 6)
        cp, cn = u32(d, rec + 0x08), u32(d, rec + 0x0C)
        lay = mesh_layout(pica_commands(words(d, cp, cn)))
        subs = submeshes(d, rec, idx16)
        if not subs or not lay['stride']:
            continue
        count = max(max(s) for s in subs if s) + 1
        v = decode_vertices(d, lay, count)
        mat = mats[mi] if mi < len(mats) else {'name': 'mat%d' % mi, 'texture': None}
        tex = mat['texture']
        img = images.get(tex)
        alpha = img is not None and img.mode == 'RGBA' and img.getextrema()[3][0] < 128
        mrec = info['mesh_table'] + mi * model.material_layout()[0]
        pica = material_pica(d, mrec)
        wraps = unit_wraps(d, mrec)
        units = []
        for k, tn in enumerate((mat['tex0'], mat['tex1'], mat['tex2'])):
            if not tn or tn == 'projection_dummy' or tn not in images:
                units.append(None)
                continue
            mu, mv = wraps[k][0] == 3, wraps[k][1] == 3
            fname = tn + ('_m%d%d' % (mu, mv) if (mu or mv) else '') + '.png'
            pngs[fname] = mirrored(images[tn], mu, mv) if (mu or mv) else images[tn]
            tc = pica['tcs'][k]
            units.append({'file': fname, 'uv': pica['src'][k] if k < 3 else 0,
                          'xf': uv_transform(tc['scale'][0], tc['scale'][1], tc['rot'], tc['trans'][0], tc['trans'][1], (mu, mv)),
                          'clamp': [wraps[k][0] in (0, 1), wraps[k][1] in (0, 1)], 'env': tc['mapping'] in (1, 2),
                          'linear': wraps[k][2]})
            if fmts.get(tn) in ETC_FORMATS:
                x = units[-1]['xf']
                units[-1]['xf'] = [x[0], -x[1], x[2], 1.0 - x[3]]
        pica['units'] = units
        pica['layer'] = (key >> 8) & 3
        pica['prio'] = key & 0xff
        mname = '%s%s_%d' % (tag, mat['name'] or 'mesh', i)
        side[mname] = pica
        sp = u32(d, rec + 0x10)
        for si, s in enumerate(subs):
            pos = v['Position'][:, :3]
            skin, bl = d[sp + 0x34 * si], u16(d, sp + 0x34 * si + 4)
            if skin == 2 and bones and bl < len(bones):
                # rigid skinning: the vertices are in their bone's space (SPICA H3DSubMeshSkinning.Rigid)
                w = bones[bl]
                if abs(np.linalg.det(w[:3, :3])) < 1e-6:
                    continue        # a bone scaled to 0 is hidden (e.g. a door's night light)
                pos = pos @ w[:3, :3].T + w[:3, 3]
            if xform is not None:
                pos = xform(pos)
            uv = v.get('TexCoord0')
            uv2 = v.get('TexCoord1')
            prims.append({'pos': pos, 'nrm': v.get('Normal'), 'uv': uv[:, :2] * np.array([1, -1]) + np.array([0, 1]) if (uv is not None and FLIPV) else (uv[:, :2] if uv is not None else None),
                          'uv2': uv2[:, :2] if uv2 is not None else None,
                          'col': np.clip(v['Color'][:, :4], 0, 1) if 'Color' in v else None,
                          'idx': s, 'mat': mname, 'tex': tex, 'alpha': alpha})
    return info, prims, side, pngs, images


def skeleton(d, desc):
    """H3DModel skeleton (list at +0x70, count +0x74), H3DBone stride 0x64: u32 flags, s16 parent, pad, scale xyz,
    rotation xyz (radians, applied X then Y then Z), translation xyz, inverse bind pose 3x4, name, metadata. Returns
    each bone's world matrix (4x4)."""
    bp, bn = u32(d, desc + 0x70), u32(d, desc + 0x74)
    if not bp or bn > 512:
        return []
    out = []
    for k in range(bn):
        o = bp + 0x64 * k
        parent = struct.unpack_from('<h', d, o + 4)[0]
        sx, sy, sz, rx, ry, rz, tx, ty, tz = struct.unpack_from('<9f', d, o + 8)
        cx, snx, cy, sny, cz, snz = np.cos(rx), np.sin(rx), np.cos(ry), np.sin(ry), np.cos(rz), np.sin(rz)
        RX = np.array([[1, 0, 0], [0, cx, -snx], [0, snx, cx]])
        RY = np.array([[cy, 0, sny], [0, 1, 0], [-sny, 0, cy]])
        RZ = np.array([[cz, -snz, 0], [snz, cz, 0], [0, 0, 1]])
        m = np.eye(4)
        m[:3, :3] = RZ @ RY @ RX @ np.diag([sx, sy, sz])
        m[:3, 3] = [tx, ty, tz]
        out.append(out[parent] @ m if 0 <= parent < k else m)
    return out


# Map placements (GR offset [2]): u32 count, then 0x2C each: u32 model (a/0/2/3 member, 'MM' container with a BCH at
# 0x80), scale xyz, rotation xyz, position xyz (world units; a cell is 720, the terrain is centred on its cell), u32.
# Placed models whose names say they belong to a story event are left out (Littleroot's moving truck drives away).
SKIP_PROPS = ('truck',)


def placements(raw):
    offs = [u32(raw, 8 + 4 * i) & 0x7fffffff for i in range(u16(raw, 2))]
    o = offs[2]
    out = []
    for k in range(u32(raw, o)):
        r = o + 4 + 0x2C * k
        f = struct.unpack_from('<9f', raw, r + 4)
        out.append({'model': u32(raw, r), 'scale': f[0:3], 'rot': f[3:6], 'pos': f[6:9]})
    return out


# Archive layout per game: (terrain 'GR' containers, placed models 'MM'/'BM' with a BCH at the offset in word 1,
# texture sources (area packs first, then the shared texture BCHs)).
ARCHIVES = {'oras': ('a/0/3/9', 'a/0/2/3', ('a/0/1/4', 'a/1/5/2')),
            'xy': ('a/0/4/1', 'a/0/2/4', ('a/0/1/3', 'a/1/6/5'))}
GAME = os.environ.get('GAME3DS', 'oras')


def convert(root, member, out_dir, slug):
    """`member` = one GR member or a list of them (a town spanning several cells; the first one is the origin)."""
    import re
    members = member if isinstance(member, list) else [member]
    garc, parc, _ = ARCHIVES[GAME]
    prims, side, pngs, images = [], {}, {}, {}
    base = None
    ground = []      # placement heights: the town's ground level (Vaniville sits at 144)
    for mi_, mem in enumerate(members):
        raw = open(os.path.join(root, garc, '%04d.bin' % mem), 'rb').read()
        offs = [u32(raw, 8 + 4 * i) & 0x7fffffff for i in range(u16(raw, 2))]
        model = bch.BCH(raw, offs[0])
        # each cell's terrain is centred on its cell; the cell comes from the map code <name>_<col>_<row>
        info0 = model.find_map_model()
        m = re.search(r'_(\d+)_(\d+)$', info0['name'] or '')
        centre = (int(m.group(1)) * 720 + 360, int(m.group(2)) * 720 + 360) if m else (360, 360)
        if base is None:
            base, info = centre, info0
        shift = np.array([centre[0] - base[0], 0, centre[1] - base[1]], float)
        _, pp, ps2, pn, pi = model_prims(root, model, 'c%d_' % mi_ if mi_ else '',
                                         (lambda p, shift=shift: p + shift) if mi_ else None)
        prims += pp; side.update(ps2); pngs.update(pn); images.update(pi)
        for k, pl in enumerate(placements(raw)):
            praw = open(os.path.join(root, parc, '%04d.bin' % pl['model']), 'rb').read()
            pb = bch.BCH(praw, u32(praw, 4))
            if any(t in s_ for s_ in pb.strings() for t in SKIP_PROPS):
                print('skip placement', k, pl['model'])
                continue
            sc, rot, ps = np.array(pl['scale']), pl['rot'], np.array(pl['pos'])
            ground.append(ps[1])

            def xf(p, sc=sc, rot=rot, ps=ps):
                q = p * sc
                c, s_ = np.cos(rot[1]), np.sin(rot[1])
                q = np.stack([q[:, 0] * c + q[:, 2] * s_, q[:, 1], -q[:, 0] * s_ + q[:, 2] * c], 1)
                return q + (ps - np.array([base[0], 0, base[1]]))
            tt = pb.texture_table()
            _, pp, ps2, pn, pi = model_prims(root, pb, 'c%dp%d_' % (mi_, k), xf, [(pb, tt)] if tt else None)
            prims += pp; side.update(ps2); pngs.update(pn); images.update(pi)
            print('cell', mem, 'placement', k, 'model', pl['model'], len(pp), 'primitives at', ps)
    dest = os.path.join(out_dir, slug)
    os.makedirs(dest, exist_ok=True)
    glb(prims, images, os.path.join(dest, 'land.glb'))
    for f, im in pngs.items():
        im.save(os.path.join(dest, f))
    json.dump({'pica': side}, open(os.path.join(dest, 'land.json'), 'w'))
    # ORAS tiles are 18 units (a cell is 720); the game's field works in Platinum's 16-unit tiles
    json.dump({'name': slug, 'game': 'oras', 'model': info['name'], 'member': member, 'glb': 'land.glb',
               'scale': 16.0 / 18.0, 'spawn': SPAWN.get(slug, [0, 0]),
               'spawn_ray': (float(np.median(ground)) if ground else 0.0) * 16.0 / 18.0 + 30.0, 'camera': CAMERA, 'warps': [], 'objects': [], 'bg_events': []},
              open(os.path.join(dest, 'map.json'), 'w'))
    allpos = np.concatenate([p['pos'] for p in prims])
    print(slug, info['name'], len(prims), 'primitives,', len(images), 'textures, bounds', allpos.min(0), allpos.max(0))
    return info, prims


if __name__ == '__main__':
    mem = [int(x) for x in sys.argv[2].split(',')]
    convert(sys.argv[1], mem if len(mem) > 1 else mem[0], sys.argv[3], sys.argv[4])
