"""Minimal NSBTX (BTX0 / TEX0) reader: texture + palette names, and decoding of the 4 / 16 / 256-colour palette
formats (2, 3, 4) and A3I5 / A5I3 (1, 6) to RGBA, with colour 0 transparent when the texture says so.
Layout per the Nitro TEX0 spec (as GBATEK and apicula read it)."""
import struct
from PIL import Image


def _dict(b, o):
    n = b[o + 1]
    o2 = o + struct.unpack_from('<H', b, o + 6)[0]   # info block: the unknown block's size counts from the dict start
    unit, names = struct.unpack_from('<HH', b, o2)
    entries = [b[o2 + 4 + i * unit:o2 + 4 + (i + 1) * unit] for i in range(n)]
    nm = [b[o2 + 4 + n * unit + i * 16:o2 + 4 + n * unit + i * 16 + 16].rstrip(b'\0').decode('latin1') for i in range(n)]
    return list(zip(nm, entries))


def read(data):
    o = struct.unpack_from('<I', data, 0x10)[0] if data[:4] == b'BTX0' else 0
    t = data[o:]
    assert t[:4] == b'TEX0', t[:4]
    tex_info = struct.unpack_from('<H', t, 0x0E)[0]
    tex_data = struct.unpack_from('<I', t, 0x14)[0]
    pal_info = struct.unpack_from('<I', t, 0x34)[0]
    pal_data = struct.unpack_from('<I', t, 0x38)[0]
    pals = {}
    for name, e in _dict(t, pal_info):
        off = struct.unpack_from('<H', e, 0)[0] << 3
        raw = t[pal_data + off:pal_data + off + 512]
        cols = [struct.unpack_from('<H', raw, i)[0] for i in range(0, len(raw) - 1, 2)]
        pals[name] = [((c & 31) * 255 // 31, ((c >> 5) & 31) * 255 // 31, ((c >> 10) & 31) * 255 // 31) for c in cols]
    texs = {}
    for name, e in _dict(t, tex_info):
        off, params = struct.unpack_from('<HH', e, 0)
        off <<= 3
        w = 8 << ((params >> 4) & 7); h = 8 << ((params >> 7) & 7)
        fmt = (params >> 10) & 7; c0 = (params >> 13) & 1
        texs[name] = dict(offset=off, w=w, h=h, fmt=fmt, transparent=bool(c0), data=t[tex_data + off:])
    return texs, pals


def decode(tex, pal):
    w, h, fmt, d = tex['w'], tex['h'], tex['fmt'], tex['data']
    im = Image.new('RGBA', (w, h)); p = im.load()
    bpp = {2: 2, 3: 4, 4: 8, 1: 8, 6: 8}[fmt]
    for i in range(w * h):
        if bpp == 8:
            v = d[i]
        else:
            per = 8 // bpp
            v = (d[i // per] >> ((i % per) * bpp)) & ((1 << bpp) - 1)
        x, y = i % w, i // w
        if fmt == 1:
            c, a = pal[v & 31], ((v >> 5) * 4 + (v >> 5) // 2) * 255 // 31
        elif fmt == 6:
            c, a = pal[v & 7], (v >> 3) * 255 // 31
        else:
            c, a = pal[v], 0 if (v == 0 and tex['transparent']) else 255
        p[x, y] = c + (a,)
    return im
