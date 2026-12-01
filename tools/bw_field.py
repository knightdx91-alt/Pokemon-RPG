#!/usr/bin/env python3
"""
Pokémon Black / White (DS) field maps -> the game's overworld format (same map.json as tools/compose_field.py, so
field.gd loads them like Platinum's: land glb per cell + prop glbs placed per cell).

Input: the ROM unpacked by Pokemon-Game's tools/nds_decomp.py (ephemeral, /tmp; never committed). Formats per
Pokemon-Game's tools/bw_common.py (reverse-engineered from the ROM):
  a/0/1/2       zone headers (48 B): texset @2, matrix @4, name id @26 (text bank 89). Nuvema Town = zone 389.
  a/0/0/9       map matrices; matrix 0 = the overworld (u16 x4 header incl. width/height, then 8 B per cell, land index).
  a/0/0/8       land cells, 'WB' containers: u32 offsets to an embedded BMD0 (geometry only), a 32x32 grid of 8-byte
                tiles (field 3 bit 0 = blocked) and the prop list (u32 count, 16 B each: x, y, z as u16 fraction + s16
                tile, relative to the cell centre; u16 rotation 0x10000 = 360 degrees; u8 flag; u8 model id).
  a/0/1/4       field texture sets (NSBTX), one per zone (header @2).
  a/2/2/9       building sets ('AB'): u16 count, u32 offsets; the first half are per-model headers (u16 model id,
                ..., u16 door model id @+4 (0xFFFF = none), s16 door x @+6 and z @+10 in map units relative to the
                building), the second half the models (BMD0) in the same order. a/1/7/6 holds each set's textures.
Models are converted with apicula (github.com/scurest/apicula, 0BSD), like the Platinum maps.

Usage: python3 tools/bw_field.py <unpacked_root> <zone> <out_dir> <slug>
"""
import json, os, struct, subprocess, sys, tempfile, shutil

APICULA = os.path.expanduser('~/tools/apicula/target/release/apicula')
TILE = 16.0


def u16(d, o): return struct.unpack_from('<H', d, o)[0]
def u32(d, o): return struct.unpack_from('<I', d, o)[0]


def zone(root, z):
    d = open(os.path.join(root, 'a/0/1/2/0000.bin'), 'rb').read()
    r = d[z * 48:(z + 1) * 48]
    return {'texset': u16(r, 2), 'matrix': u16(r, 4)}


def matrix(root, m):
    d = open(os.path.join(root, 'a/0/0/9/%04d.bin' % m), 'rb').read()
    w, h = u16(d, 4), u16(d, 6)
    cells = []
    for i in range(w * h):
        f = struct.unpack_from('<4H', d, 8 + 8 * i)
        li = f[2] if f[2] != 0xFFFF else (f[0] if f[0] != 0xFFFF else None)
        cells.append(li)
    return w, h, cells


def land(root, i):
    d = open(os.path.join(root, 'a/0/0/8/%04d.bin' % i), 'rb').read()
    assert d[:2] == b'WB'
    mo, go, to = struct.unpack_from('<3I', d, 4)
    w, h = u16(d, go), u16(d, go + 2)
    tiles = [struct.unpack_from('<4H', d, go + 4 + 8 * k) for k in range(w * h)]
    props = []
    for k in range(u32(d, to)):
        fx, ix, fy, iy, fz, iz, rot, flag, mid = struct.unpack_from('<HhHhHhHBB', d, to + 4 + 16 * k)
        props.append({'x': ix + fx / 65536, 'y': iy + fy / 65536, 'z': iz + fz / 65536, 'rot': rot, 'id': mid})
    return d[mo:go], tiles, props


def building_set(root, member):
    d = open(os.path.join(root, 'a/2/2/9/%04d.bin' % member), 'rb').read()
    n = u16(d, 2)
    offs = [u32(d, 4 + 4 * i) for i in range(n)] + [len(d)]
    half = n // 2
    out = {}
    for i in range(half):
        h = offs[i]
        mid = u16(d, h)
        door = u16(d, h + 4)
        out[mid] = {'bmd': d[offs[half + i]:offs[half + i + 1]],
                    'door': None if door == 0xFFFF else {'id': door, 'x': struct.unpack_from('<h', d, h + 6)[0],
                                                         'z': struct.unpack_from('<h', d, h + 10)[0]}}
    return out


def apicula(files, out):
    subprocess.run([APICULA, 'convert', *files, '-o', out, '-f', 'glb'], check=True, capture_output=True)
    return [f for f in os.listdir(out) if f.endswith('.glb')]


def convert(root, z, out_dir, slug, set_member=0, spawn=None):
    zn = zone(root, z)
    w, h, cells = matrix(root, zn['matrix'])
    dest = os.path.join(out_dir, slug)
    os.makedirs(dest, exist_ok=True)
    tmp = tempfile.mkdtemp()
    bset = building_set(root, set_member)
    btex = os.path.join(root, 'a/1/7/6/%04d.nsbtx' % set_member)
    tex = os.path.join(root, 'a/0/1/4/%04d.nsbtx' % zn['texset'])
    land_ids = [int(a) for a in os.environ.get('LANDS', '').split(',') if a] or None
    out_cells, used = [], set()
    for ci, li in enumerate(cells):
        if li is None or (land_ids and li not in land_ids):
            continue
        bmd, tiles, props = land(root, li)
        p = os.path.join(tmp, 'land%d.nsbmd' % li)
        open(p, 'wb').write(bmd)
        od = os.path.join(tmp, 'l%d' % li)
        g = apicula([p, tex], od)[0]
        shutil.copy(os.path.join(od, g), os.path.join(dest, 'land_%d.glb' % li))
        for f in os.listdir(od):
            if f.endswith('.png'):
                shutil.copy(os.path.join(od, f), os.path.join(dest, f))
        cprops = []
        for pr in props:
            b = bset.get(pr['id'])
            if b is None:
                print('land', li, 'prop model', pr['id'], 'not in building set', set_member)
                continue
            used.add(pr['id'])
            # prop z runs south to north (checked against Nuvema's warps, a/1/2/5/0389: with z negated every door
            # tile sits just in front of its building, and the houses / lab land on the grid's blocked tiles)
            pos = [pr['x'] * TILE, pr['y'] * TILE, -pr['z'] * TILE]
            deg = -pr['rot'] * 360.0 / 65536.0
            cprops.append({'id': pr['id'], 'pos': pos, 'rot': [0, deg, 0], 'scale': [1, 1, 1]})
            if b['door']:
                import math
                a = math.radians(deg)
                dx, dz = b['door']['x'], b['door']['z']
                used.add(b['door']['id'])
                cprops.append({'id': b['door']['id'], 'rot': [0, deg, 0], 'scale': [1, 1, 1],
                               'pos': [pos[0] + dx * math.cos(a) + dz * math.sin(a), pos[1],
                                       pos[2] - dx * math.sin(a) + dz * math.cos(a)]})
        attrs = [0x8000 if (t[3] & 1) else 0 for t in tiles]
        out_cells.append({'col': ci % w, 'row': ci // w, 'land': li, 'model': 'land_%d' % li,
                          'attrs': attrs, 'plates': [], 'props': cprops})
        print('cell', ci % w, ci // w, 'land', li, len(cprops), 'props')
    files = []
    for mid in sorted(used):
        p = os.path.join(tmp, 'p%d.nsbmd' % mid)
        open(p, 'wb').write(bset[mid]['bmd'])
        od = os.path.join(tmp, 'p%d' % mid)
        g = apicula([p, btex], od)[0]
        shutil.copy(os.path.join(od, g), os.path.join(dest, 'prop_%d.glb' % mid))
        for f in os.listdir(od):
            if f.endswith('.png'):
                shutil.copy(os.path.join(od, f), os.path.join(dest, f))
    json.dump({'name': slug, 'game': 'bw', 'zone': z, 'height': 'ray', 'cells': out_cells,
               'spawn': spawn, 'warps': [], 'objects': [], 'bg_events': []},
              open(os.path.join(dest, 'map.json'), 'w'))
    shutil.rmtree(tmp)


if __name__ == '__main__':
    sp = os.environ.get('SPAWN')
    convert(sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4],
            spawn=[float(a) for a in sp.split(',')] if sp else None)
