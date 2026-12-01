#!/usr/bin/env python3
"""
Ultra Moon Pokémon models -> glTF binary (.glb): geometry, skin + skeleton, textures (normal or shiny).

Owner's pick (30 Nov 2026): every Pokémon is shown as its real 3D model from Ultra Moon. This is a from-spec
port of the GFL2 readers in SPICA (github.com/gdkchan/SPICA, The Unlicense / public domain): GFPackage ("PC"),
GFModel (magic 0x15122117), GFBone, GFMaterial (texture coords), GFMesh / GFSubMesh (PICA command lists ->
vertex attribute layout), GFTexture (magic 0x15041213) and the PICA texture decoder (8x8 Morton tiles, rows
bottom-up). ETC1 / ETC1A4 decode is Pokemon-Game's tools/bch.py decode_etc1.

Archive layout (Ultra Moon romfs a/0/9/4, unpacked by Pokemon-Game's tools/3ds_decomp.py):
  member 0 = species table, 4 bytes per species from #1: u16 first model entry, u8 form count, u8 flags;
  model entry m = members 1 + 9m .. 9 + 9m: +0 model pack (PC: [gfmodel, gfmodel (shadow / outline), shader
  packs...]), +1 textures, +2 shiny textures, +3 extra textures, +4..+6 motion packs, +7, +8 metadata.

Usage: python3 tools/usum_models.py <unpacked a/0/9/4 dir> <species> [form] [--shiny] -o out.glb
"""
import argparse, io, json, math, os, struct, sys

import numpy as np
from PIL import Image

sys.path.insert(0, '/home/user/Pokemon-Game/tools')
import bch  # decode_etc1

# --- binary helpers -----------------------------------------------------------------------------------------

class R:
    def __init__(self, d, o=0):
        self.d, self.o = d, o
    def u8(self):
        v = self.d[self.o]; self.o += 1; return v
    def s8(self):
        v = struct.unpack_from('<b', self.d, self.o)[0]; self.o += 1; return v
    def u16(self):
        v = struct.unpack_from('<H', self.d, self.o)[0]; self.o += 2; return v
    def u32(self):
        v = struct.unpack_from('<I', self.d, self.o)[0]; self.o += 4; return v
    def s32(self):
        v = struct.unpack_from('<i', self.d, self.o)[0]; self.o += 4; return v
    def f32(self):
        v = struct.unpack_from('<f', self.d, self.o)[0]; self.o += 4; return v
    def vec(self, n):
        v = struct.unpack_from('<%df' % n, self.d, self.o); self.o += 4 * n; return list(v)
    def bytes(self, n):
        v = self.d[self.o:self.o + n]; self.o += n; return v
    def padded(self, n):
        s = self.bytes(n); return s.split(b'\0')[0].decode('ascii', 'replace')
    def blstr(self):
        n = self.u8(); return self.bytes(n).decode('ascii', 'replace')
    def ilstr(self):
        n = self.u32(); return self.bytes(n).decode('ascii', 'replace')
    def align16(self):
        if self.o & 15:
            self.o += 16 - (self.o & 15)
    def section(self):
        magic = self.padded(8); length = self.u32(); self.u32(); return magic, length


def package(d):
    n = struct.unpack_from('<H', d, 2)[0]
    out = []
    for i in range(n):
        s, e = struct.unpack_from('<II', d, 4 + i * 4)
        out.append(d[s:e])
    return out

# --- PICA ---------------------------------------------------------------------------------------------------

def pica_commands(words):
    """PICACommandReader: yields (register, [params])."""
    out = []
    i = 0
    while i < len(words):
        param = words[i]; cmd = words[i + 1]; i += 2
        rid = cmd & 0xffff; extra = (cmd >> 20) & 0x7ff; consecutive = (cmd >> 31) != 0
        if consecutive:
            for k in range(extra + 1):
                out.append((rid + k, [param]))
                if k < extra:
                    param = words[i]; i += 1
        else:
            params = [param]
            for k in range(extra):
                params.append(words[i]); i += 1
            out.append((rid, params))
        if i & 1:
            i += 1
    return out


def f24(v):
    if v & 0x7fffff:
        mant = v & 0xffff; exp = ((v >> 16) & 0x7f) + 64; sign = (v >> 23) & 1
        bits = (mant << 7) | (exp << 23) | (sign << 31)
    else:
        bits = (v & 0x800000) << 8
    return struct.unpack('<f', struct.pack('<I', bits))[0]


def vec_f24(w0, w1, w2):
    return [f24(w2 & 0xffffff), f24((w2 >> 24) | ((w1 & 0xffff) << 8)),
            f24((w1 >> 16) | ((w0 & 0xff) << 16)), f24(w0 >> 8)]


ATTR = ['Position', 'Normal', 'Tangent', 'Color', 'TexCoord0', 'TexCoord1', 'TexCoord2', 'BoneIndex', 'BoneWeight']
SCALES = [1 / 127, 1 / 255, 1 / 32767, 1.0]
FMT_NP = ['<i1', '<u1', '<i2', '<f4']
FMT_SIZE = [1, 1, 2, 4]

REG = dict(FMT_LOW=0x201, FMT_HIGH=0x202, CFG1=0x204, CFG2=0x205, IDXBUF=0x227, NUMVERT=0x228, FIX_IDX=0x232,
           FIX0=0x233, FIX1=0x234, FIX2=0x235, NUM_ATTR=0x242, PRIM=0x25E, PERM_LOW=0x2BB, PERM_HIGH=0x2BC)

SWIZZLE = [0, 1, 8, 9, 2, 3, 10, 11, 16, 17, 24, 25, 18, 19, 26, 27, 4, 5, 12, 13, 6, 7, 14, 15, 20, 21, 28, 29, 22,
           23, 30, 31, 32, 33, 40, 41, 34, 35, 42, 43, 48, 49, 56, 57, 50, 51, 58, 59, 36, 37, 44, 45, 38, 39, 46, 47,
           52, 53, 60, 61, 54, 55, 62, 63]
GF_FMT = {0x2: 'RGB565', 0x3: 'RGB8', 0x4: 'RGBA8', 0x16: 'RGBA4', 0x17: 'RGBA5551', 0x23: 'LA8', 0x24: 'HiLo8',
          0x25: 'L8', 0x26: 'A8', 0x27: 'LA4', 0x28: 'L4', 0x29: 'A4', 0x2a: 'ETC1', 0x2b: 'ETC1A4'}
BPP = {'RGBA8': 32, 'RGB8': 24, 'RGBA5551': 16, 'RGB565': 16, 'RGBA4': 16, 'LA8': 16, 'HiLo8': 16, 'L8': 8,
       'A8': 8, 'LA4': 8, 'L4': 4, 'A4': 4}


def decode_texture(raw, w, h, fmt):
    """TextureConverter.DecodeBuffer -> RGBA image (top row first)."""
    if fmt in ('ETC1', 'ETC1A4'):
        rgba = bch.decode_etc1(raw, 0, w, h, alpha=(fmt == 'ETC1A4'))
        return Image.frombytes('RGBA', (w, h), bytes(rgba))
    out = bytearray(w * h * 4)
    inc = max(1, BPP[fmt] // 8)
    io_ = 0
    for ty in range(0, h, 8):
        for tx in range(0, w, 8):
            for px in range(64):
                x = SWIZZLE[px] & 7; y = (SWIZZLE[px] - x) >> 3
                o = (tx + x + (h - 1 - (ty + y)) * w) * 4
                if fmt == 'RGBA8':
                    out[o:o + 4] = bytes((raw[io_ + 3], raw[io_ + 2], raw[io_ + 1], raw[io_]))
                elif fmt == 'RGB8':
                    out[o:o + 4] = bytes((raw[io_ + 2], raw[io_ + 1], raw[io_], 255))
                elif fmt in ('RGBA5551', 'RGB565', 'RGBA4'):
                    v = raw[io_] | raw[io_ + 1] << 8
                    if fmt == 'RGBA5551':
                        r, g, b, a = (v >> 11) & 31, (v >> 6) & 31, (v >> 1) & 31, (v & 1) * 255
                        out[o:o + 4] = bytes(((r << 3) | (r >> 2), (g << 3) | (g >> 2), (b << 3) | (b >> 2), a))
                    elif fmt == 'RGB565':
                        r, g, b = (v >> 11) & 31, (v >> 5) & 63, v & 31
                        out[o:o + 4] = bytes(((r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2), 255))
                    else:
                        r, g, b, a = (v >> 12) & 15, (v >> 8) & 15, (v >> 4) & 15, v & 15
                        out[o:o + 4] = bytes((r * 17, g * 17, b * 17, a * 17))
                elif fmt == 'LA8':
                    out[o:o + 4] = bytes((raw[io_ + 1],) * 3 + (raw[io_],))
                elif fmt == 'HiLo8':
                    out[o:o + 4] = bytes((raw[io_ + 1], raw[io_], 0, 255))
                elif fmt == 'L8':
                    out[o:o + 4] = bytes((raw[io_],) * 3 + (255,))
                elif fmt == 'A8':
                    out[o:o + 4] = bytes((255, 255, 255, raw[io_]))
                elif fmt == 'LA4':
                    v = raw[io_]
                    out[o:o + 4] = bytes(((v >> 4) * 17,) * 3 + ((v & 15) * 17,))
                elif fmt in ('L4', 'A4'):
                    v = (raw[io_ >> 1] >> ((io_ & 1) << 2)) & 15
                    out[o:o + 4] = bytes((v * 17,) * 3 + (255,)) if fmt == 'L4' else bytes((255, 255, 255, v * 17))
                io_ += 1 if fmt in ('L4', 'A4') else inc
    return Image.frombytes('RGBA', (w, h), bytes(out))

# --- GFL2 readers -------------------------------------------------------------------------------------------

def read_texture(d):
    r = R(d)
    r.u32(); r.u32(); r.section()
    length = r.u32(); r.o += 0xc
    name = r.padded(0x40)
    w = r.u16(); h = r.u16(); fmt = GF_FMT[r.u16()]; r.u16(); r.o += 0x10
    return name, decode_texture(r.bytes(length), w, h, fmt), fmt


def read_model(d):
    r = R(d)
    magic = r.u32(); assert magic == 0x15122117, hex(magic)
    r.u32(); r.align16(); r.section()
    def table():
        n = r.u32(); return [(r.u32(), r.padded(0x40)) for _ in range(n)]
    shaders, textures, materials, meshes = table(), table(), table(), table()
    bbmin = r.vec(4); bbmax = r.vec(4); transform = r.vec(16)
    ulen = r.u32(); uoff = r.u32(); r.o += 8
    r.o += uoff + ulen
    nbones = r.s32(); r.o += 0xc
    bones = []
    for _ in range(nbones):
        name = r.blstr(); parent = r.blstr(); flags = r.u8()
        bones.append(dict(name=name, parent=parent, scale=r.vec(3), rot=r.vec(3), trans=r.vec(3)))
    r.align16()
    nluts = r.s32(); lutlen = r.s32(); r.align16()
    luts = {}
    for _ in range(nluts):
        h = r.u32(); r.o += 0xc
        words = struct.unpack_from('<%dI' % (lutlen >> 2), d, r.o); r.o += lutlen
        table = [0.0] * 256; idx = 0
        for reg, p in pica_commands(words):   # GFLUT: LUT_INDEX 0x1C5, LUT_DATA0-7 0x1C8-0x1CF
            if reg == 0x1C5:
                idx = p[0] & 0xff
            elif 0x1C8 <= reg <= 0x1CF:
                for v in p:
                    if idx < 256:
                        table[idx] = (v & 0xfff) / 0xfff
                    idx += 1
        luts[h] = table
    mats = []
    for _ in materials:
        magic, length = r.section(); start = r.o
        def hn():
            r.u32(); return r.blstr()
        mname = hn(); shader_name = hn(); vtx_name = hn(); frag_name = hn()
        lut_hash = [r.u32(), r.u32(), r.u32()]; r.u32()
        bump = r.s8()
        assign = [r.u8() for _ in range(6)]; r.u8()
        cols = [list(r.bytes(4)) for _ in range(12)]   # const0-5, specular0, specular1, blend, emission, ambient, diffuse
        r.o += 96                                       # edge / rim / phong / bake / shader params
        units = r.u32()
        coords = []
        for _ in range(units):
            name = hn(); unit = r.u8(); mapping = r.u8(); scale = r.vec(2); rot = r.f32(); trans = r.vec(2)
            wrap_u = r.u32(); wrap_v = r.u32(); r.u32(); r.u32(); r.u32()
            coords.append(dict(name=name, scale=scale, rot=rot, trans=trans, wrap=(wrap_u, wrap_v), mapping=mapping))
        r.align16()
        clen = r.u32(); prio = r.s32(); r.u32(); layer = r.s32(); r.o += 16
        words = struct.unpack_from('<%dI' % (clen >> 2), d, r.o)
        alpha_test = None; blend = None; cull = None; colormask = 0xf; colorop = None; stencil = 0; stencil_op = 0
        depthop = None
        lut_abs = lut_sel = lut_scale = 0
        uni = [0.0, 0.0, 0.0, 0.0]; uidx = 0; u32 = False
        for reg, p in pica_commands(words):
            if reg == 0x1D0: lut_abs = p[0]
            elif reg == 0x1D1: lut_sel = p[0]
            elif reg == 0x1D2: lut_scale = p[0]
            elif reg == 0x2C0:                     # GPUREG_VSH_FLOATUNIFORM_INDEX
                uidx = (p[0] & 0xff) << 2; u32 = (p[0] >> 31) != 0
            elif 0x2C1 <= reg <= 0x2C8 and u32:   # 32-bit float uniform data, W Z Y X order
                for v in p:
                    if (uidx >> 2) == 0:
                        uni[3 - (uidx & 3)] = struct.unpack('<f', struct.pack('<I', v))[0]
                    uidx += 1
            if reg == 0x104:  # GPUREG_FRAGOP_ALPHA_TEST
                alpha_test = p[0]
            elif reg == 0x101:  # GPUREG_BLEND_FUNC
                blend = p[0]
            elif reg == 0x100:  # GPUREG_COLOR_OPERATION
                colorop = p[0]
            elif reg == 0x107:  # GPUREG_DEPTH_COLOR_MASK: bits 8-11 = RGBA write enables
                colormask = (p[0] >> 8) & 0xf
                depthop = p[0]
            elif reg == 0x105:  # GPUREG_STENCIL_TEST: enable, func, write mask, ref, input mask
                stencil = p[0]
            elif reg == 0x106:  # GPUREG_STENCIL_OP: fail / zfail / zpass
                stencil_op = p[0]
            elif reg == 0x040:  # GPUREG_FACECULLING_CONFIG
                cull = p[0] & 3
        mats.append(dict(name=mname, coords=coords, layer=layer, prio=prio, alpha_test=alpha_test, blend=blend,
                         cull=cull, colormask=colormask, colorop=colorop, frag=frag_name, vtx=vtx_name,
                         lut_hash=lut_hash, bump=bump, assign=assign, cols=cols, lut_sel=lut_sel,
                         lut_scale=lut_scale, lut_abs=lut_abs, stencil=stencil, stencil_op=stencil_op, depthop=depthop, tex_src=[int(round(x)) for x in uni[:3]]))
        r.o = start + length
    out_meshes = []
    for _ in meshes:
        magic, length = r.section(); start = r.o
        r.u32(); name = r.padded(0x40); r.u32(); r.vec(4); r.vec(4)
        nsub = r.u32(); per_vertex = r.s32(); r.o += 0x10
        cmdlists = []
        while True:
            clen = r.u32(); cidx = r.u32(); ccount = r.u32(); r.u32()
            cmdlists.append(struct.unpack_from('<%dI' % (clen >> 2), d, r.o)); r.o += clen
            if not cidx < ccount - 1:
                break
        subs = []
        for _ in range(nsub):
            r.u32(); sname = r.ilstr().strip().rstrip('\0').strip(); nbi = r.u8(); bidx = list(r.bytes(0x1f))
            vc, ic, vlen, ilen = r.s32(), r.s32(), r.s32(), r.s32()
            subs.append(dict(name=sname, bones=bidx[:nbi], vlen=vlen, ilen=ilen))
        for k, sm in enumerate(subs):
            enable, _disable, index = cmdlists[k * 3], cmdlists[k * 3 + 1], cmdlists[k * 3 + 2]
            fmts = attrs = perm = 0; count = total = 0; fixed = [[0, 0, 0] for _ in range(12)]; fidx = 0
            for reg, p in pica_commands(enable):
                v = p[0]
                if reg == REG['FMT_LOW']: fmts |= v
                elif reg == REG['FMT_HIGH']: fmts |= v << 32
                elif reg == REG['CFG1']: attrs |= v
                elif reg == REG['CFG2']:
                    attrs |= (v & 0xffff) << 32; sm['stride'] = (v >> 16) & 0xff; count = v >> 28
                elif reg == REG['FIX_IDX']: fidx = v
                elif reg == REG['FIX0']: fixed[fidx][0] = v
                elif reg == REG['FIX1']: fixed[fidx][1] = v
                elif reg == REG['FIX2']: fixed[fidx][2] = v
                elif reg == REG['NUM_ATTR']: total = v + 1
                elif reg == REG['PERM_LOW']: perm |= v
                elif reg == REG['PERM_HIGH']: perm |= v << 32
            sm['attrs'] = []; sm['fixed'] = []
            for i in range(total):
                if (fmts >> (48 + i)) & 1:
                    name_i = (perm >> i * 4) & 0xf
                    val = vec_f24(*fixed[i])
                    if name_i in (3, 8):
                        val = [x / 255 for x in val]
                    sm['fixed'].append((ATTR[name_i] if name_i < len(ATTR) else 'User', val))
                else:
                    pi = (attrs >> i * 4) & 0xf
                    name_i = (perm >> pi * 4) & 0xf
                    f = (fmts >> pi * 4) & 0xf
                    sm['attrs'].append(dict(name=ATTR[name_i] if name_i < len(ATTR) else 'User', fmt=f & 3,
                                            n=(f >> 2) + 1, scale=1.0 if name_i == 7 else SCALES[f & 3]))
            buf_addr = nverts = 0; prim = 0
            for reg, p in pica_commands(index):
                if reg == REG['IDXBUF']: buf_addr = p[0]
                elif reg == REG['NUMVERT']: nverts = p[0]
                elif reg == REG['PRIM']: prim = p[0] >> 8
            sm['raw'] = r.bytes(sm['vlen'])
            ipos = r.o
            if buf_addr >> 31:
                sm['indices'] = list(struct.unpack_from('<%dH' % nverts, d, r.o))
            else:
                sm['indices'] = list(d[r.o:r.o + nverts])
            sm['prim'] = prim
            r.o = ipos + sm['ilen']
        out_meshes.append(dict(name=name, subs=subs, per_vertex=per_vertex))
        r.o = start + length
    return dict(bones=bones, materials=mats, meshes=out_meshes, transform=transform, bbmin=bbmin, bbmax=bbmax,
                luts=luts)


TEXENV_BASE = [0xC0, 0xC8, 0xD0, 0xD8, 0xF0, 0xF8]


def read_shaders(pack_data):
    """GFShader packages (model pack entries 2 / 3): name -> {stages: 6 PICA TexEnv stages, buffer, update}."""
    out = {}
    try:
        entries = package(pack_data)
    except Exception:
        return out
    for e in entries:
        if e[:4] != b'\x13\x12\x04\x15':
            continue
        r = R(e); r.u32(); r.u32(); r.align16(); r.section()
        name = r.padded(0x40); r.u32(); r.u32(); r.align16()
        clen = r.u32(); r.u32(); r.u32(); r.u32(); r.padded(0x40)
        regs = {}
        for reg, p in pica_commands(struct.unpack_from('<%dI' % (clen >> 2), e, r.o)):
            if 0xC0 <= reg <= 0xFF:
                regs.setdefault(reg, p[0])
        if 0xC0 not in regs:
            continue   # a vertex shader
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
        out[name] = {'stages': stages, 'buffer': [bc & 255, (bc >> 8) & 255, (bc >> 16) & 255, bc >> 24]}
    return out


def decode_vertices(sm):
    """VerticesConverter.GetVertices: attributes in order, shorts / floats aligned to 2 bytes."""
    stride = sm['stride']; raw = np.frombuffer(sm['raw'], dtype=np.uint8); n = len(raw) // stride
    rows = raw[:n * stride].reshape(n, stride)
    out = {}
    off = 0
    for a in sm['attrs']:
        if a['fmt'] >= 2:
            off += off & 1
        size = FMT_SIZE[a['fmt']] * a['n']
        dt = np.dtype(FMT_NP[a['fmt']])
        vals = np.frombuffer(rows[:, off:off + size].tobytes(), dtype=dt).reshape(n, a['n']).astype(np.float32)
        out[a['name']] = vals * a['scale']
        off += size
    for name, val in sm['fixed']:
        out.setdefault(name, np.tile(np.array(val[:4], dtype=np.float32), (n, 1)))
    return out, n



# --- motions (GFMotion) ---------------------------------------------------------------------------------------

def read_keys(r, flags, frames):
    """GFMotKeyFrame.SetList."""
    k = flags & 7
    if k == 3:
        return [(0, r.f32(), 0.0)]
    if k in (4, 5):
        n = r.u32()
        fr = [r.u16() if frames > 0xff else r.u8() for _ in range(n)]
        while r.o & 3:
            r.o += 1
        if flags & 1:
            return [(fr[i], r.f32(), r.f32()) for i in range(n)]
        vs, vo, ss, so = r.f32(), r.f32(), r.f32(), r.f32()
        out = []
        for i in range(n):
            a = r.u16(); b = r.u16()
            out.append((fr[i], a / 65535 * vs + vo, b / 65535 * ss + so))
        return out
    return []


def sample(keys, frame, default):
    """GFMotBoneTransform.SetFrameValue with Interpolation.Herp."""
    if len(keys) == 1:
        return keys[0][1]
    if len(keys) < 2:
        return default
    lhs = [k for k in keys if k[0] <= frame]
    rhs = [k for k in keys if k[0] >= frame]
    lhs = lhs[-1] if lhs else keys[0]
    rhs = rhs[0] if rhs else keys[-1]
    if lhs[0] == rhs[0]:
        return lhs[1]
    diff = frame - lhs[0]; w = diff / (rhs[0] - lhs[0])
    res = lhs[1] + (lhs[1] - rhs[1]) * (2 * w - 3) * w * w
    res += (diff * (w - 1)) * (lhs[2] * (w - 1) + rhs[2] * w)
    return res


def read_motion(d):
    r = R(d)
    magic = r.u32(); nsec = r.u32()
    secs = [(r.u32(), r.u32(), r.u32()) for _ in range(nsec)]
    r.o = secs[0][2]
    frames = r.u32(); looping = (r.u16() & 1) != 0; r.u16(); r.vec(3); r.vec(3); r.u32()
    mot = dict(frames=frames, loop=looping, bones=[], uv=[], vis=[])
    for name, length, addr in secs[1:]:
        r.o = addr
        if name == 1:
            n = r.s32(); nlen = r.u32(); pos = r.o
            names = [r.blstr() for _ in range(n)]
            r.o = pos + nlen
            for bn in names:
                flags = r.u32(); r.u32()
                axis = (flags >> 31) == 0
                ch = []
                for _ in range(9):
                    ch.append(read_keys(r, flags, frames)); flags >>= 3
                mot['bones'].append(dict(name=bn, axis=axis, ch=ch))
        elif name == 3:
            n = r.s32(); nlen = r.u32()
            units = [r.u32() for _ in range(n)]
            pos = r.o
            names = [r.blstr() for _ in range(n)]
            r.o = pos + nlen
            for i, mn in enumerate(names):
                for _ in range(units[i]):
                    unit = r.u32(); flags = r.u32(); r.u32()
                    ch = []
                    for _ in range(5):
                        ch.append(read_keys(r, flags, frames)); flags >>= 3
                    mot['uv'].append(dict(name=mn.strip(), unit=unit, ch=ch))
        elif name == 6:
            n = r.s32(); nlen = r.u32(); pos = r.o
            names = [r.blstr() for _ in range(n)]
            r.o = pos + nlen
            for mn in names:
                vals = []; v = 0
                for i in range(frames + 1):
                    if i & 7 == 0:
                        v = r.u8()
                    vals.append(bool(v & (1 << (i & 7))))
                mot['vis'].append(dict(name=mn.strip(), vals=vals))
    return mot


def axis_angle_quat(v):
    ln = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)
    angle = ln * 2
    if angle <= 0:
        return [0.0, 0.0, 0.0, 1.0]
    s = math.sin(angle / 2) / ln
    return [v[0] * s, v[1] * s, v[2] * s, math.cos(angle / 2)]


def uv_transform(sx, sy, rot, tx, ty, mirror=(False, False)):
    """TextureTransform DccMaya (rotation 0, as Pokémon UV animations use) -> scale + offset (uv' = uv * scale +
    offset). Texture rows are stored so that row 0 is v = 0 both in SPICA's GL upload and in glTF, so V is not
    flipped. A mirror-wrapped axis samples a pre-mirrored double-size texture: both factors halve."""
    ca, sa = math.cos(rot), math.sin(rot)
    m41 = sx * ((0.5 * sa - 0.5 * ca) + 0.5 - tx)
    m42 = sy * ((0.5 * -sa - 0.5 * ca) + 0.5 - ty)
    out = [sx, sy, m41, m42]
    if mirror[0]:
        out[0] /= 2; out[2] /= 2
    if mirror[1]:
        out[1] /= 2; out[3] /= 2
    return out


def mirrored(img, mu, mv):
    """Godot's 3D materials have no mirrored-repeat wrap: bake one period of it into the image."""
    if mu:
        w = Image.new('RGBA', (img.width * 2, img.height)); w.paste(img, (0, 0))
        w.paste(img.transpose(Image.FLIP_LEFT_RIGHT), (img.width, 0)); img = w
    if mv:
        w = Image.new('RGBA', (img.width, img.height * 2)); w.paste(img, (0, 0))
        w.paste(img.transpose(Image.FLIP_TOP_BOTTOM), (0, img.height)); img = w
    return img


def mirror_of(coord):
    return (coord['wrap'][0] == 3, coord['wrap'][1] == 3)


def add_animations(G, model, motions, fps=30):
    """Bake each motion's skeleton to glTF animations (sampled every frame, linear); return the material UV
    and visibility tracks for the sidecar."""
    bones = model['bones']
    index = {b['name']: i for i, b in enumerate(bones)}
    side = {}
    G.g.setdefault('animations', [])
    for name, mot in motions:
        nfr = max(1, mot['frames'])
        times = np.arange(nfr + 1, dtype=np.float32) / fps
        tacc = G.accessor(times.reshape(-1, 1), 5126, 'SCALAR', None, True)
        samplers, channels = [], []
        for bt in mot['bones']:
            if bt['name'] not in index:
                continue
            bi = index[bt['name']]; rest = bones[bi]
            S, Q, T = [], [], []
            for f in range(nfr + 1):
                sc = [sample(bt['ch'][k], f, rest['scale'][k]) for k in range(3)]
                ro = [sample(bt['ch'][3 + k], f, rest['rot'][k]) for k in range(3)]
                tr = [sample(bt['ch'][6 + k], f, rest['trans'][k]) for k in range(3)]
                S.append(sc); T.append(tr)
                Q.append(axis_angle_quat(ro) if bt['axis'] else euler_quat(*ro))
            Q = np.array(Q, dtype=np.float32)
            for k in range(1, len(Q)):  # keep quaternions on one hemisphere
                if np.dot(Q[k], Q[k - 1]) < 0:
                    Q[k] = -Q[k]
            for path, data, typ in (('translation', T, 'VEC3'), ('rotation', Q, 'VEC4'), ('scale', S, 'VEC3')):
                samplers.append({'input': tacc, 'output': G.accessor(np.array(data, dtype=np.float32), 5126, typ),
                                 'interpolation': 'LINEAR'})
                channels.append({'sampler': len(samplers) - 1, 'target': {'node': bi, 'path': path}})
        if channels:
            G.g['animations'].append({'name': name, 'samplers': samplers, 'channels': channels})
        uv = {}
        for t in mot['uv']:
            if t['unit'] != 0:
                continue
            mat = next((m for m in model['materials'] if m['name'] == t['name']), None)
            if not mat or not mat['coords']:
                continue
            c = mat['coords'][0]
            frames = []
            for f in range(nfr + 1):
                sx = sample(t['ch'][0], f, c['scale'][0]); sy = sample(t['ch'][1], f, c['scale'][1])
                ro = sample(t['ch'][2], f, c['rot'])
                tx = sample(t['ch'][3], f, c['trans'][0]); ty = sample(t['ch'][4], f, c['trans'][1])
                frames.append([round(x, 5) for x in uv_transform(sx, sy, ro, tx, ty, mirror_of(c))])
            uv[t['name']] = frames
        vis = {t['name']: t['vals'] for t in mot['vis']}
        side[name] = {'frames': nfr, 'fps': fps, 'loop': mot['loop'], 'uv': uv, 'vis': vis}
    return side

# --- glTF ---------------------------------------------------------------------------------------------------

def euler_quat(x, y, z):
    """SPICA: Scale * RotX * RotY * RotZ * Translation (row vectors) == T * Rz * Ry * Rx * S."""
    cx, sx = math.cos(x / 2), math.sin(x / 2)
    cy, sy = math.cos(y / 2), math.sin(y / 2)
    cz, sz = math.cos(z / 2), math.sin(z / 2)
    def mul(a, b):
        aw, ax, ay, az = a; bw, bx, by, bz = b
        return (aw * bw - ax * bx - ay * by - az * bz, aw * bx + ax * bw + ay * bz - az * by,
                aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw)
    q = mul(mul((cz, 0, 0, sz), (cy, 0, sy, 0)), (cx, sx, 0, 0))
    return [q[1], q[2], q[3], q[0]]  # glTF x, y, z, w


def trs_matrix(t, q, s):
    x, y, z, w = q
    rot = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                    [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                    [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    m = np.eye(4)
    m[:3, :3] = rot * np.array(s)
    m[:3, 3] = t
    return m


class Glb:
    def __init__(self):
        self.bin = bytearray()
        self.g = dict(asset={'version': '2.0', 'generator': 'usum_models.py'}, buffers=[], bufferViews=[],
                      accessors=[], meshes=[], nodes=[], materials=[], textures=[], images=[], samplers=[],
                      scenes=[{'nodes': []}], scene=0)

    def view(self, data, target=None):
        while len(self.bin) % 4:
            self.bin.append(0)
        bv = {'buffer': 0, 'byteOffset': len(self.bin), 'byteLength': len(data)}
        if target:
            bv['target'] = target
        self.bin += data
        self.g['bufferViews'].append(bv)
        return len(self.g['bufferViews']) - 1

    def accessor(self, arr, ctype, typ, target=None, minmax=False):
        arr = np.ascontiguousarray(arr)
        acc = {'bufferView': self.view(arr.tobytes(), target), 'componentType': ctype, 'count': int(arr.shape[0]),
               'type': typ}
        if minmax:
            acc['min'] = [float(v) for v in arr.min(axis=0)]
            acc['max'] = [float(v) for v in arr.max(axis=0)]
        self.g['accessors'].append(acc)
        return len(self.g['accessors']) - 1

    def save(self, path):
        self.g['buffers'] = [{'byteLength': len(self.bin)}]
        for k in ('textures', 'images', 'samplers', 'materials', 'meshes'):
            if not self.g[k]:
                del self.g[k]
        js = json.dumps(self.g, separators=(',', ':')).encode()
        while len(js) % 4:
            js += b' '
        while len(self.bin) % 4:
            self.bin.append(0)
        total = 12 + 8 + len(js) + 8 + len(self.bin)
        with open(path, 'wb') as f:
            f.write(struct.pack('<III', 0x46546C67, 2, total))
            f.write(struct.pack('<II', len(js), 0x4E4F534A)); f.write(js)
            f.write(struct.pack('<II', len(self.bin), 0x004E4942)); f.write(self.bin)


WRAP = {0: 33071, 1: 33071, 2: 10497, 3: 33648}  # ClampToEdge, ClampToBorder(->edge), Repeat, Mirror


def build_glb(model, textures, out_path, motions=(), shaders=None):
    G = Glb()
    bones = model['bones']
    names = [b['name'] for b in bones]
    world = []
    for i, b in enumerate(bones):
        q = euler_quat(*b['rot'])
        node = {'name': b['name'], 'translation': b['trans'], 'rotation': q, 'scale': b['scale']}
        G.g['nodes'].append(node)
        local = trs_matrix(b['trans'], q, b['scale'])
        p = names.index(b['parent']) if b['parent'] in names and b['parent'] != b['name'] else -1
        world.append(world[p] @ local if p >= 0 else local)
        b['p'] = p
    for i, b in enumerate(bones):
        if b['p'] >= 0:
            G.g['nodes'][b['p']].setdefault('children', []).append(i)
    roots = [i for i, b in enumerate(bones) if b['p'] < 0]
    ibm = np.array([np.linalg.inv(m).T.flatten() for m in world], dtype=np.float32)
    skin = None
    if bones:
        G.g['skins'] = [{'joints': list(range(len(bones))), 'inverseBindMatrices': G.accessor(ibm, 5126, 'MAT4'),
                         'skeleton': roots[0]}]
        skin = 0
    tex_index = {}
    def image_for(name, mir):
        key = (name, mir)
        if key not in tex_index:
            bio = io.BytesIO(); mirrored(textures[name], *mir).save(bio, 'PNG')
            G.g['images'].append({'name': name, 'mimeType': 'image/png', 'bufferView': G.view(bio.getvalue())})
            tex_index[key] = len(G.g['images']) - 1
        return tex_index[key]
    mat_index = {}
    for m in model['materials']:
        gm = {'name': m['name'], 'pbrMetallicRoughness': {'metallicFactor': 0.0, 'roughnessFactor': 1.0},
              'extensions': {'KHR_materials_unlit': {}}}
        m['name'] = m['name'].strip()
        if m['coords'] and m['coords'][0]['name'] in textures:
            c = m['coords'][0]
            mir = mirror_of(c)
            wrap = [10497 if mir[k] else WRAP.get(c['wrap'][k], 10497) for k in range(2)]
            G.g['samplers'].append({'wrapS': wrap[0], 'wrapT': wrap[1], 'magFilter': 9729, 'minFilter': 9729})
            G.g['textures'].append({'source': image_for(c['name'], mir), 'sampler': len(G.g['samplers']) - 1})
            gm['pbrMetallicRoughness']['baseColorTexture'] = {'index': len(G.g['textures']) - 1}
            bf = m['blend'] or 0
            src, dst = (bf >> 16) & 0xf, (bf >> 20) & 0xf   # PICA blend factors: 6 = SrcAlpha, 7 = 1 - SrcAlpha
            at = m['alpha_test'] or 0
            if src == 6 and dst == 7:
                gm['alphaMode'] = 'BLEND'
            elif at & 1:
                gm['alphaMode'] = 'MASK'
                gm['alphaCutoff'] = max(0.02, ((at >> 8) & 0xff) / 255)
        if m['cull'] == 0:
            gm['doubleSided'] = True
        G.g['materials'].append(gm)
        mat_index[m['name']] = len(G.g['materials']) - 1
    mat_by_name = {m['name']: m for m in model['materials']}
    mesh_nodes = []
    for mesh in model['meshes']:
        prims = []
        for sm in mesh['subs']:
            mt = mat_by_name.get(sm['name'])
            if mt and mt['colormask'] == 0:
                continue  # stencil-only geometry (e.g. Gastly's gas mask): never drawn
            v, n = decode_vertices(sm)
            if 'Position' not in v:
                continue
            idx = np.array(sm['indices'], dtype=np.uint32)
            if sm['prim'] == 1:  # triangle strip -> list
                tri = []
                for k in range(len(idx) - 2):
                    a, b, c = idx[k], idx[k + 1], idx[k + 2]
                    tri += [a, b, c] if k % 2 == 0 else [b, a, c]
                idx = np.array(tri, dtype=np.uint32)
            attrs = {'POSITION': G.accessor(v['Position'][:, :3].astype(np.float32), 5126, 'VEC3', 34962, True)}
            if 'Normal' in v:
                nn = v['Normal'][:, :3]
                ln = np.linalg.norm(nn, axis=1, keepdims=True); ln[ln == 0] = 1
                attrs['NORMAL'] = G.accessor((nn / ln).astype(np.float32), 5126, 'VEC3', 34962)
            if 'TexCoord0' in v:
                uv = v['TexCoord0'][:, :2].astype(np.float64)
                mt = mat_by_name.get(sm['name'])
                if False and mt and mt['coords']:
                    # TextureTransform.GetTransform, DccMaya, applied in PICA's UV space (v up), then flipped for glTF
                    c = mt['coords'][0]; sx, sy = c['scale']; tx, ty = c['trans']
                    ca, sa = math.cos(c['rot']), math.sin(c['rot'])
                    m41 = sx * ((0.5 * sa - 0.5 * ca) + 0.5 - tx); m42 = sy * ((0.5 * -sa - 0.5 * ca) + 0.5 - ty)
                    u2 = sx * ca * uv[:, 0] + sx * -sa * uv[:, 1] + m41
                    v2 = sy * sa * uv[:, 0] + sy * ca * uv[:, 1] + m42
                    uv = np.stack([u2, v2], axis=1)
                attrs['TEXCOORD_0'] = G.accessor(uv.astype(np.float32), 5126, 'VEC2', 34962)
            if 'TexCoord1' in v:
                attrs['TEXCOORD_1'] = G.accessor(v['TexCoord1'][:, :2].astype(np.float32), 5126, 'VEC2', 34962)
            if 'TexCoord2' in v:
                # a third UV set (field maps' lightmap-like masks): Godot imports it into CUSTOM0.xy
                if 'TEXCOORD_1' not in attrs:
                    attrs['TEXCOORD_1'] = G.accessor(np.zeros((len(v['TexCoord2']), 2), np.float32), 5126, 'VEC2', 34962)
                attrs['TEXCOORD_2'] = G.accessor(v['TexCoord2'][:, :2].astype(np.float32), 5126, 'VEC2', 34962)
            if 'Tangent' in v and 'Normal' in v:
                t = v['Tangent'][:, :3]
                lt = np.linalg.norm(t, axis=1, keepdims=True); lt[lt == 0] = 1
                attrs['TANGENT'] = G.accessor(np.hstack([t / lt, np.ones((n, 1))]).astype(np.float32), 5126, 'VEC4',
                                              34962)
            if 'Color' in v and v['Color'].shape[1] >= 3:
                col = np.clip(v['Color'][:, :4] if v['Color'].shape[1] == 4 else
                              np.hstack([v['Color'][:, :3], np.ones((n, 1))]), 0, 1).astype(np.float32)
                attrs['COLOR_0'] = G.accessor(col, 5126, 'VEC4', 34962)
            if skin is not None and sm['bones']:
                bi = v.get('BoneIndex', np.zeros((n, 1), np.float32)).astype(np.int32)
                table = np.array(sm['bones'], dtype=np.int32)
                joints = np.zeros((n, 4), np.uint16); weights = np.zeros((n, 4), np.float32)
                k = min(4, bi.shape[1])
                joints[:, :k] = table[np.clip(bi[:, :k], 0, len(table) - 1)]
                if 'BoneWeight' in v:
                    w = v['BoneWeight'][:, :4]
                    weights[:, :min(4, w.shape[1])] = w[:, :4][:, :min(4, w.shape[1])]
                    weights[:, :k] = weights[:, :k]
                    if mesh['per_vertex'] and mesh['per_vertex'] < 4:
                        weights[:, mesh['per_vertex']:] = 0
                else:
                    weights[:, 0] = 1
                s = weights.sum(axis=1, keepdims=True); s[s == 0] = 1; weights /= s
                attrs['JOINTS_0'] = G.accessor(joints, 5123, 'VEC4', 34962)
                attrs['WEIGHTS_0'] = G.accessor(weights, 5126, 'VEC4', 34962)
            prim = {'attributes': attrs, 'indices': G.accessor(idx, 5125, 'SCALAR', 34963), 'mode': 4}
            if sm['name'] in mat_index:
                prim['material'] = mat_index[sm['name']]
            prims.append(prim)
        if not prims:
            continue
        G.g['meshes'].append({'name': mesh['name'], 'primitives': prims})
        mnode = {'name': mesh['name'], 'mesh': len(G.g['meshes']) - 1}
        if skin is not None:
            mnode['skin'] = 0
        G.g['nodes'].append(mnode)
        mesh_nodes.append(len(G.g['nodes']) - 1)
    G.g['scenes'][0]['nodes'] = roots + mesh_nodes
    G.g['extensionsUsed'] = ['KHR_materials_unlit']
    side = {'materials': {}, 'motions': add_animations(G, model, motions) if motions and bones else {}}
    side['env'] = [m['name'] for m in model['materials'] if m['coords'] and m['coords'][0]['mapping'] in (1, 2)]
    side['meshes'] = [mesh['name'] for mesh in model['meshes']]
    shaders = shaders or {}
    side['pica'] = {}
    used_luts = set()
    for m in model['materials']:
        sh = shaders.get(m['frag'])
        if not sh and m['frag']:
            # material shader names are stored cut to 16 characters (field maps: 'Map00_defaultGRE' for
            # 'Map00_defaultGREF'); take the one shader whose full name starts with it
            cands = [k for k in shaders if k.startswith(m['frag'])]
            sh = shaders[cands[0]] if len(cands) == 1 else None
        if not sh:
            continue
        units = []
        for k, c in enumerate(m['coords'][:3]):
            if c['name'] in textures and c['name'] != 'DummyTex.tga':
                mir = mirror_of(c)
                units.append({'img': image_for(c['name'], mir), 'uv': m['tex_src'][k] if k < len(m['tex_src']) else 0,
                              'xf': uv_transform(c['scale'][0], c['scale'][1], c['rot'], c['trans'][0], c['trans'][1], mir),
                              'clamp': [c['wrap'][0] in (0, 1), c['wrap'][1] in (0, 1)], 'env': c['mapping'] in (1, 2)})
            else:
                units.append(None)
        sel, scale = m['lut_sel'], m['lut_scale']
        luts = []
        for k, h in enumerate(m['lut_hash']):   # LUT0/1/2 = reflection R/G/B (SPICA ToH3D); register fields RR 24, RG 20, RB 16
            sh_ = 24 - 4 * k
            luts.append({'h': str(h) if h in model['luts'] else None, 'in': (sel >> sh_) & 7,
                         'scale': (scale >> sh_) & 7, 'abs': not (m['lut_abs'] >> (sh_ + 1)) & 1})
            if h in model['luts']:
                used_luts.add(h)
        bf = m['blend'] or 0
        side['pica'][m['name']] = {
            'stages': sh['stages'], 'buffer': sh['buffer'], 'assign': m['assign'], 'consts': m['cols'][:6],
            'spec0': m['cols'][6], 'spec1': m['cols'][7], 'emission': m['cols'][9], 'ambient': m['cols'][10],
            'diffuse': m['cols'][11], 'units': units, 'luts': luts, 'bump': m['bump'],
            'blend': ((bf >> 16) & 15) == 6 and ((bf >> 20) & 15) == 7, 'atest': m['alpha_test'] or 0,
            'blend_add': ((bf >> 16) & 15) == 6 and ((bf >> 20) & 15) == 1,
            'cull': m['cull'] if m['cull'] is not None else 2, 'stencil': m['stencil'], 'stencil_op': m['stencil_op'],
            'colormask': m['colormask'], 'depth': m['depthop'] if m['depthop'] is not None else 0x1f71, 'layer': m['layer'], 'prio': m['prio']}
    side['luts'] = {str(h): [round(x, 4) for x in model['luts'][h]] for h in used_luts}
    for m in model['materials']:
        if m['coords']:
            c = m['coords'][0]
            side['materials'][m['name']] = uv_transform(c['scale'][0], c['scale'][1], c['rot'], c['trans'][0],
                                                        c['trans'][1], mirror_of(c))
    G.save(out_path)
    with open(os.path.splitext(out_path)[0] + '.json', 'w') as f:
        json.dump(side, f, separators=(',', ':'))


def entry_for(base, species, form=0):
    t = open(os.path.join(base, '0000.bin'), 'rb').read()
    start, count, flags = struct.unpack_from('<HBB', t, (species - 1) * 4)
    return start + min(form, max(0, count - 1)), count


def convert(base, species, form=0, shiny=False, out=None):
    m, count = entry_for(base, species, form)
    f = lambda k: open(os.path.join(base, '%04d.bin' % (1 + 9 * m + k)), 'rb').read()
    pack = package(f(0))
    model = read_model(pack[0])
    textures = {}
    for td in package(f(2 if shiny else 1)):
        if td[:4] == b'\x13\x12\x04\x15':
            name, img, fmt = read_texture(td)
            textures[name] = img
    motions = []
    # battle motions (+4) and field motions (+6: 00 standing, 02 walking, 03 running; the partner follows you with them)
    for k, label in ((4, 'battle'), (6, 'field')):
        try:
            mp = package(f(k))
        except Exception:
            continue
        for i, md in enumerate(mp):
            if len(md) >= 8 and md[:4] == b'\x00\x00\x06\x00':
                motions.append(('%s_%02d' % (label, i), read_motion(md)))
    shaders = {}
    for k in (2, 3):
        if len(pack) > k:
            shaders.update(read_shaders(pack[k]))
    build_glb(model, textures, out, motions, shaders)
    return model, textures


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('base'); ap.add_argument('species', type=int); ap.add_argument('form', type=int, nargs='?', default=0)
    ap.add_argument('--shiny', action='store_true'); ap.add_argument('-o', required=True)
    a = ap.parse_args()
    model, tex = convert(a.base, a.species, a.form, a.shiny, a.o)
    print('bones', len(model['bones']), 'materials', len(model['materials']), 'meshes', len(model['meshes']),
          'textures', len(tex), '->', a.o)
