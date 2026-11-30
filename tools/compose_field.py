#!/usr/bin/env python3
"""
One Platinum field map, rebuilt from the decomp for the game: land model, props (buildings, doors), collision,
heights, warps and people, plus the player's walking sprites.

Data chain (pret/pokeplatinum docs/maps/file_format_specifications.md):
  map header (res/field/maps/<map>/header.json) -> areaData -> area_data_NNN.json -> mapTextureSet (land textures),
  mapPropSet (prop_model_set_NNN = prop_texture_set_NNN, the props' textures);
  map matrix 0 (the Sinnoh overworld, ROM fielddata/mapmatrix/map_matrix.narc) -> the cells whose header is this map
  -> land data (res/field/mapmodels/data/map_data_NNN.bin): 32x32 terrain attributes (bit 15 = blocked, low byte
  = behaviour), MapProps (build_model index into props/models/map_prop_models.order, position / rotation / scale in
  map units, 16 per tile, origin at the map's centre), the NSBMD, and BDHC (height plates).
Models are converted with apicula (glb + PNGs, unlit materials as the DS draws them before lighting).

Outputs (<out_dir>/<map>/): land_<col>_<row>.glb (+ textures), prop_<id>.glb, map.json:
  {cells: [{col, row, land, model, attrs[1024], props: [{id, pos, rot, scale}], plates: [[x1, z1, x2, z2, nx, ny,
  nz, d]]}], warps, objects, start}; and <out_dir>/player/{boy,girl}.png (32 frames of 32x32 in a row: walk N, S, W, E
  then run N, S, W, E, 4 frames each), from ROM data/mmodel/mmodel.narc members 90 (pl_boy01c) / 91 (pl_girl01c).

Usage: python3 tools/compose_field.py <pokeplatinum_repo> <platinum.nds> <out_dir> <map_name>
"""
import json, os, re, shutil, struct, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(__file__))
import nsbtx
from PIL import Image

APICULA = os.path.expanduser('~/tools/apicula/target/release/apicula')
FX = 4096.0


def map_header_ids(repo):
    src = open(os.path.join(repo, 'include/constants/fieldmap.h')).read()
    return {n: i for i, n in enumerate(dict.fromkeys(re.findall(r'(MAP_HEADER_\w+)', src)))}


def matrix(data):
    h, w, has_hdr, has_alt, pl = data[0], data[1], data[2], data[3], data[4]
    o = 5 + pl
    hdr = struct.unpack_from('<%dH' % (h * w), data, o) if has_hdr else None
    o += 2 * h * w if has_hdr else 0
    alt = data[o:o + h * w] if has_alt else None
    o += h * w if has_alt else 0
    land = struct.unpack_from('<%dH' % (h * w), data, o)
    return w, h, hdr, alt, land


def bdhc(d):
    np_, nn, nc, npl, ns, na = struct.unpack_from('<6H', d, 4)
    o = 0x10
    pts = [struct.unpack_from('<2i', d, o + 8 * i) for i in range(np_)]; o += 8 * np_
    nrm = [struct.unpack_from('<3i', d, o + 12 * i) for i in range(nn)]; o += 12 * nn
    cst = [struct.unpack_from('<i', d, o + 4 * i)[0] for i in range(nc)]; o += 4 * nc
    out = []
    for i in range(npl):
        a, b, n, c = struct.unpack_from('<4H', d, o + 8 * i)
        out.append([pts[a][0] / FX, pts[a][1] / FX, pts[b][0] / FX, pts[b][1] / FX] + [v / FX for v in nrm[n]] + [cst[c] / FX])
    return out


def convert(model, textures, out_dir, name):
    tmp = tempfile.mkdtemp()
    subprocess.run([APICULA, 'convert', model, textures, '-o', tmp, '-f', 'glb', '--overwrite'], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    glb = [f for f in os.listdir(tmp) if f.endswith('.glb')][0]
    # keep apicula's texture names (shared between models of one map); the glb points at them by file name
    for f in os.listdir(tmp):
        if f.endswith('.png'):
            shutil.copy(os.path.join(tmp, f), os.path.join(out_dir, f))
    shutil.copy(os.path.join(tmp, glb), os.path.join(out_dir, name + '.glb'))
    shutil.rmtree(tmp)


def main():
    repo, rom_path, out, map_name = sys.argv[1:5]
    import ndspy.rom, ndspy.narc
    rom = ndspy.rom.NintendoDSRom.fromFile(rom_path)
    field = os.path.join(repo, 'res/field')
    header = json.load(open(os.path.join(field, 'maps', map_name, 'header.json')))
    area = json.load(open(os.path.join(field, 'area_data', header['areaData'] + '.json')))
    map_tex = os.path.join(field, 'mapmodels/texture_sets', area['mapTextureSet'] + '.nsbtx')
    prop_tex = os.path.join(field, 'props/texture_sets', area['mapPropSet'].replace('model', 'texture') + '.nsbtx')
    prop_names = open(os.path.join(field, 'props/models/map_prop_models.order')).read().split()
    ids = map_header_ids(repo)
    me = ids['MAP_HEADER_' + map_name.upper()]
    w, h, hdr, alt, land = matrix(ndspy.narc.NARC(rom.getFileByName('fielddata/mapmatrix/map_matrix.narc')).files[0])
    dest = os.path.join(out, map_name)
    os.makedirs(dest, exist_ok=True)
    cells, props_used = [], set()
    for i, v in enumerate(hdr):
        if v != me:
            continue
        col, row = i % w, i // w
        d = open(os.path.join(field, 'mapmodels/data/map_data_%03d.bin' % land[i]), 'rb').read()
        a, p, m, b = struct.unpack_from('<4I', d, 0)
        attrs = list(struct.unpack_from('<1024H', d, 0x10))
        props = []
        for k in range(p // 48):
            o = 0x10 + a + 48 * k
            mid, = struct.unpack_from('<I', d, o)
            props.append({'id': mid, 'pos': [v / FX for v in struct.unpack_from('<3i', d, o + 4)],
                          'rot': [v * 360.0 / 65536 for v in struct.unpack_from('<3i', d, o + 16)],
                          'scale': [v / FX for v in struct.unpack_from('<3i', d, o + 28)]})
            props_used.add(mid)
        tmp = tempfile.mkdtemp()
        mp = os.path.join(tmp, 'land.nsbmd')
        open(mp, 'wb').write(d[0x10 + a + p:0x10 + a + p + m])
        model = 'land_%d_%d' % (col, row)
        convert(mp, map_tex, dest, model)
        shutil.rmtree(tmp)
        cells.append({'col': col, 'row': row, 'land': land[i], 'alt': alt[i] if alt else 0, 'model': model,
                      'attrs': attrs, 'props': props, 'plates': bdhc(d[0x10 + a + p + m:0x10 + a + p + m + b])})
    for mid in sorted(props_used):
        convert(os.path.join(field, 'props/models', prop_names[mid]), prop_tex, dest, 'prop_%d' % mid)
    ev = json.load(open(os.path.join(field, 'maps', map_name, 'events.json')))
    json.dump({'name': map_name, 'header': header, 'cells': cells, 'warps': ev['warp_events'],
               'objects': ev['object_events'], 'bg_events': ev['bg_events']},
              open(os.path.join(dest, 'map.json'), 'w'))
    # the player's walking / running sprites
    pdir = os.path.join(out, 'player')
    os.makedirs(pdir, exist_ok=True)
    mm = ndspy.narc.NARC(rom.getFileByName('data/mmodel/mmodel.narc')).files
    for who, member in (('boy', 90), ('girl', 91)):
        texs, pals = nsbtx.read(bytes(mm[member]))
        pal = list(pals.values())[0]
        names = sorted(texs, key=lambda n: int(n.split('.')[-1]))
        sheet = Image.new('RGBA', (32 * len(names), 32), (0, 0, 0, 0))
        for k, n in enumerate(names):
            sheet.paste(nsbtx.decode(texs[n], pal), (32 * k, 0))
        sheet.save(os.path.join(pdir, who + '.png'))
    print('field map ->', dest, len(cells), 'cell(s),', len(props_used), 'prop models')


if __name__ == '__main__':
    main()
