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

layout.json = {tile_m, cells: [{col, row, map, land, alt, beh [1024], block [1024 0/1], h [1024 metres], buildings:
[{model, name, x, z (tiles from the cell's corner), rot}]}], maps: {name: {code, id, warps, objects, bgs, wild}}}.
"""
import glob
import json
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


def height(plates, x, z):
    best = None
    for x1, z1, x2, z2, nx, ny, nz, dd in plates:
        if min(x1, x2) <= x <= max(x1, x2) and min(z1, z2) <= z <= max(z1, z2) and abs(ny) > 1e-6:
            y = -(nx * x + nz * z + dd) / ny
            if best is None or abs(y) < abs(best):
                best = y
    return best if best is not None else 0.0


def main():
    ext, hg, outp = sys.argv[1:4]
    want = set(sys.argv[4:])
    beh = behaviours(hg)
    names = map_names(hg)
    w, h, hdr, alt, landids = matrix(hg)
    bnames = {}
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
        attrs, props, plates = land(ext, lid)
        col, row = i % w, i // w
        hs = []
        for j in range(32):
            for k in range(32):
                x, z = (k - 15.5) * TILE_UNITS, (j - 15.5) * TILE_UNITS
                hs.append(round(height(plates, x, z) / TILE_UNITS, 3))     # metres (1 tile = 1 m)
        bl = []
        for mid, pos, rot in props:
            if mid not in bnames:
                p = os.path.join(ext, 'buildings', '%04d.nsbmd' % mid)
                bnames[mid] = model_name(p) if os.path.isfile(p) else ''
            bl.append({'model': mid, 'name': bnames[mid], 'x': round(pos[0] / TILE_UNITS + 16.0, 3),
                       'z': round(pos[2] / TILE_UNITS + 16.0, 3), 'y': round(pos[1] / TILE_UNITS, 3),
                       'rot': round(rot[1], 1)})
        cells.append({'col': col, 'row': row, 'map': mname, 'land': lid, 'alt': alt[i],
                      'beh': [beh.get(a & 0xFF, str(a & 0xFF)) for a in attrs], 'block': [1 if a & 0x8000 else 0 for a in attrs],
                      'h': hs, 'buildings': bl})
        maps_used.add(hdr[i])
    enc = {e['map']: e for e in json.load(open(os.path.join(hg, 'files/fielddata/encountdata/gs_enc_data.json')))['encounters']}
    maps = {}
    for hid in sorted(maps_used):
        mname, code = names.get(hid, ('?', '?'))
        ev = {}
        for f in glob.glob(os.path.join(hg, 'files/fielddata/eventdata/zone_event/*_%s.json' % code)):
            ev = json.load(open(f))
        e = enc.get(code, {})
        maps[mname] = {'code': code, 'id': hid, 'warps': ev.get('warps', []), 'objects': ev.get('objects', []),
                       'bgs': ev.get('bgs', []), 'coords': ev.get('coords', []),
                       'wild': {k: e[k] for k in ('land', 'surf', 'morning', 'day', 'night') if k in e} if e else {}}
    os.makedirs(os.path.dirname(os.path.abspath(outp)), exist_ok=True)
    json.dump({'tile_m': 1.0, 'cells': cells, 'maps': maps}, open(outp, 'w'), separators=(',', ':'))
    print(len(cells), 'cells,', len(maps), 'maps ->', outp)
    for c in cells:
        print(' ', c['map'], (c['col'], c['row']), 'land', c['land'], 'buildings', [b['name'] for b in c['buildings']])


if __name__ == '__main__':
    main()
