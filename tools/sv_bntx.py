"""BNTX (Switch texture) -> PIL image: Tegra X1 block-linear deswizzle + BCn / RGBA decode (mip 0, first array layer)."""
import struct, numpy as np
from PIL import Image

# format type (high byte) -> (block w, block h, bytes per block, decoder)
FMT = {
    0x0B: (1, 1, 4, 'rgba'), 0x14: (1, 1, 4, 'r32'), 0x0A: (1, 1, 2, 'r16'), 0x02: (1, 1, 1, 'r8'), 0x09: (1, 1, 2, 'rg8'),
    0x1A: (4, 4, 8, 1), 0x1B: (4, 4, 16, 2), 0x1C: (4, 4, 16, 3),
    0x1D: (4, 4, 8, 4), 0x0E: (1, 1, 4, 'rgba'), 0x1E: (4, 4, 16, 5), 0x1F: (4, 4, 16, 6), 0x20: (4, 4, 16, 7),
}

def deswizzle(data, w_el, h_el, bpp, block_h):
    """Block-linear (GOB 64 B x 8 rows, block_h GOBs high) -> linear rows of w_el*bpp bytes."""
    gobs_w = (w_el * bpp + 63) // 64
    x = np.arange(w_el * bpp, dtype=np.int64)[None, :]
    y = np.arange(h_el, dtype=np.int64)[:, None]
    gob = (y // (8 * block_h)) * 512 * block_h * gobs_w + (x // 64) * 512 * block_h + (y % (8 * block_h) // 8) * 512
    addr = gob + ((x % 64) // 32) * 256 + ((y % 8) // 2) * 64 + ((x % 32) // 16) * 32 + (y % 2) * 16 + (x % 16)
    buf = np.frombuffer(data, dtype=np.uint8)
    need = int(addr.max()) + 1
    if need > len(buf):
        buf = np.concatenate([buf, np.zeros(need - len(buf), np.uint8)])
    return buf[addr].tobytes()

def read(path_or_bytes, layer=0, tex=0):
    b = path_or_bytes if isinstance(path_or_bytes, (bytes, bytearray)) else open(path_or_bytes, 'rb').read()
    assert b[:4] == b'BNTX', 'not BNTX'
    i = b.find(b'BRTI')
    for _ in range(tex):                  # several textures in one BNTX
        i = b.find(b'BRTI', i + 4)
    tile = struct.unpack_from('<H', b, i + 0x12)[0]
    fmt = struct.unpack_from('<I', b, i + 0x1C)[0]
    w, h = struct.unpack_from('<ii', b, i + 0x24)
    layout = struct.unpack_from('<I', b, i + 0x34)[0]
    ptrs = struct.unpack_from('<Q', b, i + 0x70)[0]
    off0 = struct.unpack_from('<Q', b, ptrs)[0]
    name_addr = struct.unpack_from('<Q', b, i + 0x60)[0]
    n = struct.unpack_from('<H', b, name_addr)[0]
    name = b[name_addr + 2:name_addr + 2 + n].decode()
    t = fmt >> 8
    if t not in FMT:
        raise ValueError('unsupported format 0x%x in %s' % (fmt, name))
    bw, bh, bpp, dec = FMT[t]
    w_el, h_el = (w + bw - 1) // bw, (h + bh - 1) // bh
    block_h = 1 << (layout & 7)
    arrays = max(1, struct.unpack_from('<i', b, i + 0x30)[0])
    image_size = struct.unpack_from('<I', b, i + 0x50)[0]
    data = b[off0 + (image_size // arrays) * layer:]
    lin = deswizzle(data, w_el, h_el, bpp, block_h) if tile == 0 else data[:w_el * h_el * bpp]
    if dec == 'r16':                       # heightmaps: return the raw 16-bit values via info['array']
        a = np.frombuffer(lin[:w_el * h_el * 2], '<u2').reshape(h_el, w_el)
        img = Image.fromarray((a >> 8).astype(np.uint8)).convert('RGBA')
        return name, img, {'format': hex(fmt), 'srgb': False, 'layers': arrays, 'array': a[:h, :w]}
    if dec == 'r32':                       # Legends Arceus heightmaps: 32-bit float heights in info['array']
        a = np.frombuffer(lin[:w_el * h_el * 4], '<f4').reshape(h_el, w_el)[:h, :w]
        lo, hi = float(a.min()), float(a.max())
        img = Image.fromarray(((a - lo) / max(hi - lo, 1e-6) * 255).astype(np.uint8)).convert('RGBA')
        return name, img, {'format': hex(fmt), 'srgb': False, 'layers': arrays, 'array': a}
    if dec == 'rgba':
        img = Image.frombytes('RGBA', (w_el, h_el), lin)
    elif dec == 'r8':
        img = Image.frombytes('L', (w_el, h_el), lin).convert('RGBA')
    elif dec == 'rg8':
        a = np.frombuffer(lin, np.uint8).reshape(h_el, w_el, 2)
        img = Image.fromarray(np.dstack([a[..., 0], a[..., 1], np.zeros_like(a[..., 0]), np.full_like(a[..., 0], 255)]))
    else:
        args = (dec,) if dec != 6 else (dec, 0)
        img = Image.frombytes('RGBA' if dec in (1, 2, 3, 7) else ('RGB' if dec in (5, 6) else 'L'), (w_el * 4, h_el * 4), lin, 'bcn', *args)
        img = img.convert('RGBA')
    srgb = (fmt & 0xFF) == 0x06
    # BRTI +0x58: channel selectors for R, G, B, A (0 zero, 1 one, 2 red, 3 green, 4 blue, 5 alpha); the UI's one- and
    # two-channel textures (BC4 / BC5) say e.g. (1, 1, 1, 2) = white with the red channel as alpha
    chans = tuple(b[i + 0x58:i + 0x5C])
    return name, img.crop((0, 0, w, h)), {'format': hex(fmt), 'srgb': srgb, 'layers': arrays, 'channels': chans}


def apply_channels(img, chans):
    """Apply a BRTI channel selector tuple (see read()) to a decoded RGBA image."""
    a = np.asarray(img.convert('RGBA'))
    src = [np.zeros_like(a[..., 0]), np.full_like(a[..., 0], 255), a[..., 0], a[..., 1], a[..., 2], a[..., 3]]
    if len(chans) != 4 or any(c > 5 for c in chans) or tuple(chans) == (2, 3, 4, 5):
        return img
    return Image.fromarray(np.dstack([src[c] for c in chans]), 'RGBA')
