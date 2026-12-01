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
       python3 tools/compose_field.py --hgss <hgss_extract_dir> <pokeheartgold_repo> <out_dir> <MAP_NAME> <slug>

HeartGold / SoulSilver (--hgss): the committed extraction in Pokemon-Game's "Reverse Engineering/Pokemon
HeartGold/johto" (MANIFEST.json: map -> land cells + texture set; land/NNNN.bin from a/0/6/5, textures/TTTT.nsbtx
from a/0/4/4, buildings/NNNN.nsbmd from bm_field.narc, each with its own TEX0). HGSS land data has one extra block
after the four sizes: u16 magic 0x1234, u16 size, then `size` bytes, so the sections start at 0x14 + size (0x6C for
New Bark). Events from pokeheartgold files/fielddata/eventdata/zone_event/*_<code>.json (warps carry the
destination header; x / z are world tiles, 32 per cell).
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


# Door props (ov5_021D431C.c's list) and their animations (ROM arc/bm_anime_list.narc, member = prop model id: u8 has,
# u8 flags, u8 bike slope, u8 pad, s32 anime ids x4 into res/field/props/animations/prop_animation_NNN). Hinged doors
# have four: open going in, close behind you, open coming out, close after you; sliding ones open / close only. The
# elevator door's (75) are texture patterns (nsbtp): apicula can't put them in a glb, but given them it writes all four
# frames (ele_door_1..4.png), which field.gd swaps (ELEVATOR_PATTERN).
DOOR_ANIMS = {66: (7, 8, 9, 10), 67: (7, 8, 9, 10), 68: (7, 8, 9, 10), 69: (7, 8, 9, 10), 70: (5, 6), 128: (33, 34),
              246: (7, 8, 9, 10), 260: (7, 8, 9, 10), 298: (27, 28), 312: (7, 8, 9, 10), 313: (7, 8, 9, 10),
              427: (5, 6), 438: (7, 8, 9, 10), 441: (29, 30), 442: (29, 30), 444: (7, 8, 9, 10), 456: (5, 6),
              484: (27, 28), 527: (7, 8, 9, 10), 75: (51, 52)}


def door_anim_files(model):
    """The animation files for a door prop model path (its index in map_prop_models.order = the model id)."""
    props = os.path.dirname(os.path.dirname(model))
    order = open(os.path.join(props, 'models', 'map_prop_models.order')).read().split()
    base = os.path.basename(model)
    mid = order.index(base) if base in order else -1
    out = []
    for a in DOOR_ANIMS.get(mid, ()):
        for ext in ('nsbca', 'nsbtp'):
            f = os.path.join(props, 'animations', 'prop_animation_%03d.%s' % (a, ext))
            if os.path.exists(f):
                out.append(f)
    return out


def convert(model, textures, out_dir, name):
    tmp = tempfile.mkdtemp()
    subprocess.run([APICULA, 'convert', model, textures, *door_anim_files(model), '-o', tmp, '-f', 'glb', '--overwrite'], check=True,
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


def main_region():
    """--region <pokeplatinum> <platinum.nds> <out_dir> <slug> <start_map>: every cell of map matrix 0 (the whole Sinnoh
    overworld, loaded at once by the game: the owner's call, no streaming). Each cell takes the area data (texture set
    + prop texture set) of its matrix header; 'everywhere' cells (sea, forest borders) take the nearest named cell's.
    A cell sits at its matrix altitude * 8 (land_data.c: altitude * MAP_OBJECT_TILE_SIZE / 2). Land models go in
    t<set>/, props in p<set>/ (apicula names textures per set, so sets don't share PNG folders)."""
    repo, rom_path, out, slug, start_map = sys.argv[2:7]
    import ndspy.rom, ndspy.narc
    rom = ndspy.rom.NintendoDSRom.fromFile(rom_path)
    field = os.path.join(repo, 'res/field')
    prop_names = open(os.path.join(field, 'props/models/map_prop_models.order')).read().split()
    ids = map_header_ids(repo)
    inv = {v: k for k, v in ids.items()}
    w, h, hdr, alt, land = matrix(ndspy.narc.NARC(rom.getFileByName('fielddata/mapmatrix/map_matrix.narc')).files[0])
    def area_of(i):
        name = inv.get(hdr[i], '')[len('MAP_HEADER_'):].lower()
        if not name or name == 'everywhere':
            return None
        try:
            hd = json.load(open(os.path.join(field, 'maps', name, 'header.json')))
            return json.load(open(os.path.join(field, 'area_data', hd['areaData'] + '.json')))
        except Exception:
            return None
    areas = {i: area_of(i) for i in range(w * h) if land[i] != 0xFFFF}
    named = [i for i, a in areas.items() if a]
    def nearest(i):
        c, r = i % w, i // w
        j = min(named, key=lambda k: (k % w - c) ** 2 + (k // w - r) ** 2)
        return areas[j]
    dest = os.path.join(out, slug)
    os.makedirs(dest, exist_ok=True)
    start = ids['MAP_HEADER_' + start_map.upper()]
    cells, props_used = [], set()
    for i in sorted(areas):
        a = areas[i] or nearest(i)
        tset = int(a['mapTextureSet'].split('_')[-1])
        pset = int(a['mapPropSet'].split('_')[-1])
        col, row = i % w, i // w
        d = open(os.path.join(field, 'mapmodels/data/map_data_%03d.bin' % land[i]), 'rb').read()
        ao, p, m, b = struct.unpack_from('<4I', d, 0)
        attrs = list(struct.unpack_from('<1024H', d, 0x10))
        y0 = (alt[i] if alt else 0) * 8.0
        props = []
        for k in range(p // 48):
            o = 0x10 + ao + 48 * k
            mid, = struct.unpack_from('<I', d, o)
            props.append({'id': mid, 'glb': 'p%d/prop_%d' % (pset, mid),
                          'pos': [v / FX for v in struct.unpack_from('<3i', d, o + 4)],
                          'rot': [v * 360.0 / 65536 for v in struct.unpack_from('<3i', d, o + 16)],
                          'scale': [v / FX for v in struct.unpack_from('<3i', d, o + 28)]})
            props_used.add((pset, mid))
        tdir = os.path.join(dest, 't%d' % tset)
        os.makedirs(tdir, exist_ok=True)
        tmp = tempfile.mkdtemp()
        mp = os.path.join(tmp, 'land.nsbmd')
        open(mp, 'wb').write(d[0x10 + ao + p:0x10 + ao + p + m])
        model = 'land_%d_%d' % (col, row)
        convert(mp, os.path.join(field, 'mapmodels/texture_sets', a['mapTextureSet'] + '.nsbtx'), tdir, model)
        shutil.rmtree(tmp)
        cells.append({'col': col, 'row': row, 'land': land[i], 'y': y0, 'model': 't%d/%s' % (tset, model),
                      'attrs': attrs, 'props': props, 'start': hdr[i] == start,
                      'plates': bdhc(d[0x10 + ao + p + m:0x10 + ao + p + m + b])})
    for pset, mid in sorted(props_used):
        pdir = os.path.join(dest, 'p%d' % pset)
        os.makedirs(pdir, exist_ok=True)
        convert(os.path.join(field, 'props/models', prop_names[mid]),
                os.path.join(field, 'props/texture_sets', 'prop_texture_set_%03d.nsbtx' % pset), pdir, 'prop_%d' % mid)
    # put the start map's cells first (field.gd's spawn / warps work from cells[0])
    cells.sort(key=lambda c: (not c['start'], c['row'], c['col']))
    ev = json.load(open(os.path.join(field, 'maps', start_map, 'events.json')))
    # every overworld map's warps (world tiles), so doors work anywhere in the region
    warps = []
    for hid in sorted(set(hdr[i] for i in areas)):
        n = inv.get(hid, '')[len('MAP_HEADER_'):].lower()
        ep = os.path.join(field, 'maps', n, 'events.json')
        if n and os.path.exists(ep):
            for wv in json.load(open(ep))['warp_events']:
                wv['map'] = n
                warps.append(wv)
    json.dump({'name': slug, 'region': True, 'cells': cells, 'warps': warps,
               'objects': ev['object_events'], 'bg_events': ev['bg_events']},
              open(os.path.join(dest, 'map.json'), 'w'))
    print('region ->', dest, len(cells), 'cells,', len(props_used), 'prop models')
    region_events(repo, rom_path, os.path.join(dest, 'map.json'))


def group_map(repo, field, map_name, dest, prop_names):
    """One map whose header names a map group other than the overworld's (houses, shops, caves): the group's own grid
    of land data (res/field/maps/groups.json: maps [["MAP_186"]] -> map_data_186.bin), its area data, events (local
    tiles). Interior camera types come from field_camera.c."""
    header = json.load(open(os.path.join(field, 'maps', map_name, 'header.json')))
    area = json.load(open(os.path.join(field, 'area_data', header['areaData'] + '.json')))
    groups = {g['id']: g for g in json.load(open(os.path.join(field, 'maps', 'groups.json')))}
    g = groups[header['mapGroup']]
    map_tex = os.path.join(field, 'mapmodels/texture_sets', area['mapTextureSet'] + '.nsbtx')
    prop_tex = os.path.join(field, 'props/texture_sets', area['mapPropSet'].replace('model', 'texture') + '.nsbtx')
    os.makedirs(dest, exist_ok=True)
    cells, used = [], set()
    for row, line in enumerate(g['maps']):
        for col, mid in enumerate(line):
            if not mid.startswith('MAP_') or not mid[4:].isdigit():
                continue
            d = open(os.path.join(field, 'mapmodels/data/map_data_%03d.bin' % int(mid[4:])), 'rb').read()
            ao, p, m, b = struct.unpack_from('<4I', d, 0)
            props = []
            for k in range(p // 48):
                o = 0x10 + ao + 48 * k
                pid, = struct.unpack_from('<I', d, o)
                props.append({'id': pid, 'pos': [v / FX for v in struct.unpack_from('<3i', d, o + 4)],
                              'rot': [v * 360.0 / 65536 for v in struct.unpack_from('<3i', d, o + 16)],
                              'scale': [v / FX for v in struct.unpack_from('<3i', d, o + 28)]})
                used.add(pid)
            tmp = tempfile.mkdtemp()
            mp = os.path.join(tmp, 'land.nsbmd')
            open(mp, 'wb').write(d[0x10 + ao + p:0x10 + ao + p + m])
            model = 'land_%d_%d' % (col, row)
            convert(mp, map_tex, dest, model)
            shutil.rmtree(tmp)
            cells.append({'col': col, 'row': row, 'model': model, 'attrs': list(struct.unpack_from('<1024H', d, 0x10)),
                          'props': props, 'plates': bdhc(d[0x10 + ao + p + m:0x10 + ao + p + m + b])})
    for pid in sorted(used):
        convert(os.path.join(field, 'props/models', prop_names[pid]), prop_tex, dest, 'prop_%d' % pid)
    ev = json.load(open(os.path.join(field, 'maps', map_name, 'events.json')))
    cam = None
    if header.get('cameraType') == 'CAMERA_TYPE_INTERIOR_ORTHOGRAPHIC':
        # top = tan(fov) * distance (Camera_ComputeProjectionMatrix), Godot's size = the full height
        import math
        cam = {'ortho': 2 * math.tan(math.radians(3.5211181640625)) * 1563.537841796875,
               'dist': 1563.537841796875, 'pitch': 50.086669921875, 'near': 150.0, 'far': 1735.0}
    json.dump({'name': map_name, 'header': header, 'cells': cells, 'warps': ev['warp_events'],
               'objects': ev['object_events'], 'bg_events': ev['bg_events'], 'coord_events': ev.get('coord_events', []),
               'camera': cam, 'interior': True},
              open(os.path.join(dest, 'map.json'), 'w'))
    return len(cells)


def main_interiors():
    """--interiors <pokeplatinum> <out_dir> <map,map,...|all>: group maps into <out_dir>/interiors/<map>/ ("all" = every
    map a warp on the overworld or another interior can reach, starting from the overworld's warps)."""
    repo, out, which = sys.argv[2:5]
    field = os.path.join(repo, 'res/field')
    prop_names = open(os.path.join(field, 'props/models/map_prop_models.order')).read().split()
    groups = {g['id']: g for g in json.load(open(os.path.join(field, 'maps', 'groups.json')))}
    names = which.split(',')
    if which == 'all':
        names = []
        todo = json.load(open(os.path.join(out, 'sinnoh', 'map.json')))['warps']
        seen = set()
        while todo:
            w = todo.pop()
            n = w['dest_header_id'][len('MAP_HEADER_'):].lower()
            if n in seen or not os.path.exists(os.path.join(field, 'maps', n, 'header.json')):
                continue
            seen.add(n)
            hd = json.load(open(os.path.join(field, 'maps', n, 'header.json')))
            if hd['mapGroup'] == 'TownsAndRoutes' or hd['mapGroup'] not in groups:
                continue
            names.append(n)
            todo += json.load(open(os.path.join(field, 'maps', n, 'events.json')))['warp_events']
    for n in names:
        k = group_map(repo, field, n, os.path.join(out, 'interiors', n), prop_names)
        print('interior', n, k, 'cell(s)')


def main_hgss():
    ext, hg, out, map_id, slug = sys.argv[2:7]
    man = json.load(open(os.path.join(ext, 'MANIFEST.json')))
    info = man['maps'][map_id]
    import glob
    ev = None
    # the zone's own event file: the one whose warps lead into this map's houses and whose name matches the manifest
    for f in sorted(glob.glob(os.path.join(hg, 'files/fielddata/eventdata/zone_event/*.json'))):
        d = json.load(open(f))
        hs = [w.get('header') for w in d.get('warps', []) if isinstance(w.get('header'), str)]
        if hs and all(h.startswith(map_id + '_') for h in hs):
            ev = d
            break
    dest = os.path.join(out, slug)
    os.makedirs(dest, exist_ok=True)
    tex = os.path.join(ext, 'textures', '%04d.nsbtx' % info['texset'])
    w0 = ev['warps'][0]
    col0, row0 = w0['x'] // 32, w0['z'] // 32
    cells, props_used = [], set()
    for k, cell in enumerate(info['cells']):
        d = open(os.path.join(ext, 'land', '%04d.bin' % cell), 'rb').read()
        a, p, m, b = struct.unpack_from('<4I', d, 0)
        base = 0x14 + struct.unpack_from('<H', d, 0x12)[0]
        attrs = list(struct.unpack_from('<1024H', d, base))
        props = []
        for i in range(p // 48):
            o = base + a + 48 * i
            mid, = struct.unpack_from('<I', d, o)
            props.append({'id': mid, 'pos': [v / FX for v in struct.unpack_from('<3i', d, o + 4)],
                          'rot': [v * 360.0 / 65536 for v in struct.unpack_from('<3i', d, o + 16)],
                          'scale': [v / FX for v in struct.unpack_from('<3i', d, o + 28)]})
            props_used.add(mid)
        tmp = tempfile.mkdtemp()
        mp = os.path.join(tmp, 'land.nsbmd')
        open(mp, 'wb').write(d[base + a + p:base + a + p + m])
        col, row = col0 + k, row0       # multi-cell towns: TODO place by the matrix
        model = 'land_%d_%d' % (col, row)
        convert(mp, tex, dest, model)
        shutil.rmtree(tmp)
        cells.append({'col': col, 'row': row, 'land': cell, 'alt': 0, 'model': model, 'attrs': attrs,
                      'props': props, 'plates': bdhc(d[base + a + p + m:base + a + p + m + b])})
    for mid in sorted(props_used):
        src = os.path.join(ext, 'buildings', '%04d.nsbmd' % mid)
        tmp = tempfile.mkdtemp()
        subprocess.run([APICULA, 'convert', src, '-o', tmp, '-f', 'glb', '--overwrite'], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        glb = [f for f in os.listdir(tmp) if f.endswith('.glb')][0]
        for f in os.listdir(tmp):
            if f.endswith('.png'):
                shutil.copy(os.path.join(tmp, f), os.path.join(dest, f))
        shutil.copy(os.path.join(tmp, glb), os.path.join(dest, 'prop_%d.glb' % mid))
        shutil.rmtree(tmp)
    warps = [{'id': 'WARP_' + w['header'], 'x': w['x'], 'z': w['z']} for w in ev['warps']]
    json.dump({'name': slug, 'game': 'hgss', 'header': {'id': map_id}, 'cells': cells, 'warps': warps,
               'objects': ev['objects'], 'bg_events': ev['bgs']}, open(os.path.join(dest, 'map.json'), 'w'))
    print('field map ->', dest, len(cells), 'cell(s),', len(props_used), 'prop models')


def main_doors():
    """Re-convert only the door props already under the field folder (sinnoh/p<set>/, interiors/<map>/) with their
    animations: compose_field.py --doors <pokeplatinum> <field out>"""
    repo, out = sys.argv[2:4]
    field = os.path.join(repo, 'res/field')
    names = open(os.path.join(field, 'props/models/map_prop_models.order')).read().split()
    n = 0
    for dirpath, _, files in os.walk(out):
        for mid in DOOR_ANIMS:
            if 'prop_%d.glb' % mid not in files:
                continue
            b = os.path.basename(dirpath)
            if b.startswith('p') and b[1:].isdigit():
                tex = os.path.join(field, 'props/texture_sets', 'prop_texture_set_%03d.nsbtx' % int(b[1:]))
            else:
                hdr = json.load(open(os.path.join(dirpath, 'map.json'))).get('header')
                if not hdr or 'areaData' not in hdr:
                    continue
                area = json.load(open(os.path.join(field, 'area_data', hdr['areaData'] + '.json')))
                tex = os.path.join(field, 'props/texture_sets', area['mapPropSet'].replace('model', 'texture') + '.nsbtx')
            convert(os.path.join(field, 'props/models', names[mid]), tex, dirpath, 'prop_%d' % mid)
            n += 1
    print(n, 'door props re-converted')


def region_events(repo, rom_path, path):
    """Add to a region map.json (made by --region): each cell's map name ('map'), every overworld map's header
    ('maps': name -> header.json: music, location name, ...) and its people, signs and coord events (world tiles,
    each tagged with its 'map', like the warps). Also run on its own: --region-events <pokeplatinum> <nds> <map.json>."""
    import ndspy.rom, ndspy.narc
    rom = ndspy.rom.NintendoDSRom.fromFile(rom_path)
    field = os.path.join(repo, 'res/field')
    ids = map_header_ids(repo)
    inv = {v: k for k, v in ids.items()}
    w, h, hdr, alt, land = matrix(ndspy.narc.NARC(rom.getFileByName('fielddata/mapmatrix/map_matrix.narc')).files[0])
    m = json.load(open(path))
    names = set()
    for c in m['cells']:
        n = inv.get(hdr[c['row'] * w + c['col']], '')[len('MAP_HEADER_'):].lower()
        c['map'] = '' if n == 'everywhere' else n
        if c['map']:
            names.add(c['map'])
    m['maps'], objects, bgs, coords = {}, [], [], []
    for n in sorted(names):
        hp = os.path.join(field, 'maps', n, 'header.json')
        ep = os.path.join(field, 'maps', n, 'events.json')
        if os.path.exists(hp):
            m['maps'][n] = json.load(open(hp))
        if os.path.exists(ep):
            ev = json.load(open(ep))
            for lst, key in ((objects, 'object_events'), (bgs, 'bg_events'), (coords, 'coord_events')):
                for e in ev.get(key, []):
                    e['map'] = n
                    if 'clone' in e:
                        # a copy of another map's object (signs on a border): its script, picture and id, our position
                        cm = e['clone']['map'][len('MAP_HEADER_'):].lower()
                        cp = os.path.join(field, 'maps', cm, 'events.json')
                        src = next((o for o in json.load(open(cp)).get('object_events', []) if o.get('id') == e['clone']['id']),
                                   None) if os.path.exists(cp) else None
                        if src:
                            for k, v in src.items():
                                if k not in ('x', 'z', 'y'):
                                    e.setdefault(k, v)
                            e['script_map'] = cm
                    lst.append(e)
    m['objects'], m['bg_events'], m['coord_events'] = objects, bgs, coords
    json.dump(m, open(path, 'w'))
    print('region events:', len(names), 'maps,', len(objects), 'objects,', len(bgs), 'signs,', len(coords), 'coord events')


if __name__ == '__main__' and sys.argv[1] == '--region-events':
    region_events(*sys.argv[2:5])
    sys.exit(0)
if __name__ == '__main__' and sys.argv[1] == '--doors':
    main_doors()
    sys.exit(0)
if __name__ == '__main__' and sys.argv[1] == '--interiors':
    main_interiors()
    sys.exit(0)
if __name__ == '__main__' and sys.argv[1] == '--region':
    main_region()
    sys.exit(0)
if __name__ == '__main__':
    main_hgss() if sys.argv[1] == '--hgss' else main()
