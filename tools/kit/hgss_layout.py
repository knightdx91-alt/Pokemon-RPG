#!/usr/bin/env python3
"""Region kit, part 2: a region's layout from HeartGold / SoulSilver (Johto), in one plain file the composer reads.

    python3 tools/kit/hgss_layout.py <HGSS extraction (Pokemon-Game ".../Pokemon HeartGold/johto")> <pokeheartgold>
        <out layout.json> [MAP_NAME ...]        (default: every overworld map on matrix 0)

Sources (all HGSS's own data, nothing made up):
- the world grid: pokeheartgold files/fielddata/mapmatrix/map_matrix/map_matrix_0000_EVERYWHERE.bin (u8 width 47, u8
  height, u8 has headers, u8 has altitudes, u8 name length + name, then header ids, altitudes, land ids per cell);
  header id -> map name and code from include/constants/maps.h ("#define MAP_NEW_BARK 60 // MAP_T20");
- each cell's land data (the extraction's land/NNNN.bin): 32 x 32 tile attributes (u16: low byte = behaviour from
  include/constants/metatile_behavior.h's TILE_BEHAVIOR enum, bit 15 = can't walk), building placements (48 bytes: model
  id, position, rotation, scale; map units, 16 a tile, origin at the cell's middle), height plates (BDHC: a tile's
  height = the plate under its middle);
- building names: the model name inside buildings/NNNN.nsbmd (en_pc, en_fs = Mart, en_gym, en_h01, wk_labo, ...);
- events: files/fielddata/eventdata/zone_event/<id>_<code>.json (warps with their destination map, people, signs; x / z
  in world tiles, 32 a cell); wild Pokémon: files/fielddata/encountdata/gs_enc_data.json (by map code).

layout.json = {tile_m, cells: [{col, row, map, land, alt, tex_top / tex_floor [1024 texture names at each tile middle:
 top = what shows (tree01), floor = the lowest surface (road01, grass01, sea_un)], beh [1024], block [1024 0/1], h [1024 metres], buildings:
[{model, name, x, z (tiles from the cell's corner), rot}]}], maps: {name: {code, id, warps, objects, bgs, wild}}}.
"""
import glob
import json
import math
import os
import re
import struct
import sys

FX = 4096.0
TILE_UNITS = 16.0


def behaviours(hg):
    src = open(os.path.join(hg, 'include/constants/metatile_behavior.h')).read()
    body = src[src.index('enum TILE_BEHAVIOR'):]
    body = body[body.index('{') + 1:body.index('}')]
    out, n = {}, 0
    for tok in body.split(','):
        tok = tok.strip()
        if not tok:
            continue
        if '=' in tok:
            name, v = [x.strip() for x in tok.split('=')]
            n = int(v, 0)
        else:
            name = tok
        out[n] = name.replace('TILE_BEHAVIOR_', '')
        n += 1
    return out


def map_names(hg):
    out = {}
    for m in re.finditer(r'#define (MAP_\w+)\s+(\d+)\s+// MAP_(\w+)', open(os.path.join(hg, 'include/constants/maps.h')).read()):
        out[int(m.group(2))] = (m.group(1), m.group(3))
    return out


def matrix(hg):
    d = open(os.path.join(hg, 'files/fielddata/mapmatrix/map_matrix/map_matrix_0000_EVERYWHERE.bin'), 'rb').read()
    w, h, has_h, has_a, pl = d[0], d[1], d[2], d[3], d[4]
    o, n = 5 + pl, d[0] * d[1]
    hdr = struct.unpack_from('<%dH' % n, d, o) if has_h else [0] * n
    o += 2 * n if has_h else 0
    alt = d[o:o + n] if has_a else bytes(n)
    o += n if has_a else 0
    land = struct.unpack_from('<%dH' % n, d, o)
    return w, h, hdr, alt, land


def model_name(path):
    d = open(path, 'rb').read()
    i = d.find(b'MDL0')
    m = re.findall(rb'[a-z0-9_]{3,16}', d[i + 4:i + 400])
    return m[0].decode() if m else ''


def bdhc(d):
    np_, nn, nc, npl = struct.unpack_from('<4H', d, 4)
    o = 0x10
    pts = [struct.unpack_from('<2i', d, o + 8 * i) for i in range(np_)]; o += 8 * np_
    nrm = [struct.unpack_from('<3i', d, o + 12 * i) for i in range(nn)]; o += 12 * nn
    cst = [struct.unpack_from('<i', d, o + 4 * i)[0] for i in range(nc)]; o += 4 * nc
    out = []
    for i in range(npl):
        a, b, n, c = struct.unpack_from('<4H', d, o + 8 * i)
        out.append((pts[a][0] / FX, pts[a][1] / FX, pts[b][0] / FX, pts[b][1] / FX, *[v / FX for v in nrm[n]], cst[c] / FX))
    return out


def land(ext, cell):
    d = open(os.path.join(ext, 'land', '%04d.bin' % cell), 'rb').read()
    a, p, m, b = struct.unpack_from('<4I', d, 0)
    base = 0x14 + struct.unpack_from('<H', d, 0x12)[0]
    attrs = struct.unpack_from('<1024H', d, base)
    props = []
    for i in range(p // 48):
        o = base + a + 48 * i
        mid, = struct.unpack_from('<I', d, o)
        pos = [v / FX for v in struct.unpack_from('<3i', d, o + 4)]
        rot = [v * 360.0 / 65536 for v in struct.unpack_from('<3i', d, o + 16)]
        props.append((mid, pos, rot))
    plates = bdhc(d[base + a + p + m:base + a + p + m + b]) if b else []
    return attrs, props, plates


APICULA = os.path.expanduser('~/tools/apicula/target/release/apicula')


def tile_textures(ext, cell, texset):
    """Per tile, the land model's textures at the tile's centre, top first (from the HGSS land BMD0 converted with apicula):
    the top one is what you see (tree01 over a tree tile), the lowest is the floor (road01 / grass01 / sea_un ...).
    Returns (top[1024], floor[1024]) texture names ('' where nothing covers the centre)."""
    import subprocess
    import tempfile
    import shutil
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import glb_read
    d = open(os.path.join(ext, 'land', '%04d.bin' % cell), 'rb').read()
    a, p, m, b = struct.unpack_from('<4I', d, 0)
    base = 0x14 + struct.unpack_from('<H', d, 0x12)[0]
    tmp = tempfile.mkdtemp()
    try:
        open(os.path.join(tmp, 'land.nsbmd'), 'wb').write(d[base + a + p:base + a + p + m])
        subprocess.run([APICULA, 'convert', os.path.join(tmp, 'land.nsbmd'), os.path.join(ext, 'textures', '%04d.nsbtx' % texset),
                        '-o', os.path.join(tmp, 'o'), '-f', 'glb', '--overwrite'], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        g = [f for f in os.listdir(os.path.join(tmp, 'o')) if f.endswith('.glb')][0]
        prims = glb_read.load(os.path.join(tmp, 'o', g))
    finally:
        shutil.rmtree(tmp)
    hits = [[] for _ in range(1024)]
    for pr in prims.values():
        P = pr['POSITION']
        T = pr['IDX'].reshape(-1, 3)
        name = pr['mat'] or ''
        for t in T:
            A, B, C = P[t[0]], P[t[1]], P[t[2]]
            x0, x1 = min(A[0], B[0], C[0]), max(A[0], B[0], C[0])
            z0, z1 = min(A[2], B[2], C[2]), max(A[2], B[2], C[2])
            k0, k1 = int(math.ceil((x0 + 256) / 16 - 0.5)), int(math.floor((x1 + 256) / 16 - 0.5))
            j0, j1 = int(math.ceil((z0 + 256) / 16 - 0.5)), int(math.floor((z1 + 256) / 16 - 0.5))
            den = (B[2] - C[2]) * (A[0] - C[0]) + (C[0] - B[0]) * (A[2] - C[2])
            if abs(den) < 1e-6:
                continue
            for j in range(max(j0, 0), min(j1, 31) + 1):
                for k in range(max(k0, 0), min(k1, 31) + 1):
                    x, z = -256 + 16 * (k + 0.5), -256 + 16 * (j + 0.5)
                    l1 = ((B[2] - C[2]) * (x - C[0]) + (C[0] - B[0]) * (z - C[2])) / den
                    l2 = ((C[2] - A[2]) * (x - C[0]) + (A[0] - C[0]) * (z - C[2])) / den
                    l3 = 1 - l1 - l2
                    if min(l1, l2, l3) < -1e-4:
                        continue
                    hits[j * 32 + k].append((l1 * A[1] + l2 * B[1] + l3 * C[1], name))
    top, floor = [], []
    for hl in hits:
        hl.sort(reverse=True)
        top.append(hl[0][1] if hl else '')
        floor.append(hl[-1][1] if hl else '')
    return top, floor


def model_size(path):
    """A building model's size in tiles [w, h, d] (apicula's glb bounds; skinned to one bone at rest)."""
    import subprocess
    import tempfile
    import shutil
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import glb_read
    tmp = tempfile.mkdtemp()
    try:
        subprocess.run([APICULA, 'convert', path, '-o', os.path.join(tmp, 'o'), '-f', 'glb', '--overwrite'],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        gs = [f for f in os.listdir(os.path.join(tmp, 'o')) if f.endswith('.glb')] if os.path.isdir(os.path.join(tmp, 'o')) else []
        if not gs:
            return None
        lo, hi = None, None
        for pr in glb_read.load(os.path.join(tmp, 'o', gs[0])).values():
            P = pr['POSITION']
            a, b = P.min(0), P.max(0)
            lo = a if lo is None else [min(x, y) for x, y in zip(lo, a)]
            hi = b if hi is None else [max(x, y) for x, y in zip(hi, b)]
        return [round(float(hi[i] - lo[i]) / TILE_UNITS, 2) for i in range(3)]
    finally:
        shutil.rmtree(tmp)


def height(plates, x, z, slope=False):
    """Ground height (units) under a point from the BDHC plates (the plate nearest 0 where several cover it); with
    slope=True also the plate's slope (dy/dx, dy/dz)."""
    best, sl = None, (0.0, 0.0)
    for x1, z1, x2, z2, nx, ny, nz, dd in plates:
        if min(x1, x2) <= x <= max(x1, x2) and min(z1, z2) <= z <= max(z1, z2) and abs(ny) > 1e-6:
            y = -(nx * x + nz * z + dd) / ny
            if best is None or abs(y) < abs(best):
                best, sl = y, (-nx / ny, -nz / ny)
    y = best if best is not None else 0.0
    return (y, sl) if slope else y


_bnames, _bsizes = {}, {}


def read_cell(ext, lid, col, row, mname, alt, beh, ts):
    """One land cell in the layout format: per-tile behaviours / blocked / heights / slopes / textures + its buildings."""
    attrs, props, plates = land(ext, lid)
    hs, sls = [], []
    for j in range(32):
        for k in range(32):
            x, z = (k - 15.5) * TILE_UNITS, (j - 15.5) * TILE_UNITS
            y, sl = height(plates, x, z, slope=True)
            hs.append(round(y / TILE_UNITS, 3))     # metres (1 tile = 1 m)
            sls.append([round(sl[0], 3), round(sl[1], 3)])
    bl = []
    for mid, pos, rot in props:
        if mid not in _bnames:
            p = os.path.join(ext, 'buildings', '%04d.nsbmd' % mid)
            _bnames[mid] = model_name(p) if os.path.isfile(p) else ''
            _bsizes[mid] = model_size(p) if os.path.isfile(p) else None
        bl.append({'model': mid, 'name': _bnames[mid], 'size': _bsizes[mid], 'x': round(pos[0] / TILE_UNITS + 16.0, 3),
                   'z': round(pos[2] / TILE_UNITS + 16.0, 3), 'y': round(pos[1] / TILE_UNITS, 3), 'rot': round(rot[1], 1)})
    top, floor = tile_textures(ext, lid, ts) if ts is not None else ([''] * 1024, [''] * 1024)
    return {'col': col, 'row': row, 'map': mname, 'land': lid, 'alt': alt, 'tex_top': top, 'tex_floor': floor,
            'beh': [beh.get(a & 0xFF, str(a & 0xFF)) for a in attrs], 'block': [1 if a & 0x8000 else 0 for a in attrs],
            'h': hs, 'slope': sls, 'buildings': bl}


def read_map(hg, mname, code, hid=None, enc=None):
    """One map's events + wild tables in the layout format."""
    if enc is None:
        enc = {e['map']: e for e in json.load(open(os.path.join(hg, 'files/fielddata/encountdata/gs_enc_data.json')))['encounters']}
    ev = {}
    for f in glob.glob(os.path.join(hg, 'files/fielddata/eventdata/zone_event/*_%s.json' % code)):
        ev = json.load(open(f))
    e = enc.get(code, {})
    return {'code': code, 'id': hid, 'warps': ev.get('warps', []), 'objects': ev.get('objects', []),
            'bgs': ev.get('bgs', []), 'coords': ev.get('coords', []),
            'wild': {k: e[k] for k in ('land', 'surf', 'rock_smash', 'morning', 'day', 'night') if k in e} if e else {}}


def main():
    ext, hg, outp = sys.argv[1:4]
    want = set(sys.argv[4:])
    beh = behaviours(hg)
    names = map_names(hg)
    w, h, hdr, alt, landids = matrix(hg)
    global TEXSET
    TEXSET = {k: v.get('texset') for k, v in json.load(open(os.path.join(ext, 'MANIFEST.json')))['maps'].items()}
    cells, maps_used = [], set()
    for i in range(w * h):
        if landids[i] == 0xFFFF:
            continue
        mname = names.get(hdr[i], ('?', '?'))[0]
        if want and mname not in want:
            continue
        lid = landids[i]
        if not os.path.isfile(os.path.join(ext, 'land', '%04d.bin' % lid)):
            continue
        cells.append(read_cell(ext, lid, i % w, i // w, mname, alt[i], beh, TEXSET.get(mname)))
        maps_used.add(hdr[i])
    enc = {e['map']: e for e in json.load(open(os.path.join(hg, 'files/fielddata/encountdata/gs_enc_data.json')))['encounters']}
    maps = {}
    for hid in sorted(maps_used):
        mname, code = names.get(hid, ('?', '?'))
        maps[mname] = read_map(hg, mname, code, hid, enc)
    os.makedirs(os.path.dirname(os.path.abspath(outp)), exist_ok=True)
    json.dump({'tile_m': 1.0, 'cells': cells, 'maps': maps}, open(outp, 'w'), separators=(',', ':'))
    print(len(cells), 'cells,', len(maps), 'maps ->', outp)
    for c in cells:
        print(' ', c['map'], (c['col'], c['row']), 'land', c['land'], 'buildings', [b['name'] for b in c['buildings']])


if __name__ == '__main__':
    main()
