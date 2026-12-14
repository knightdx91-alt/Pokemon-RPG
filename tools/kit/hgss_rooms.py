#!/usr/bin/env python3
"""Region kit: Johto's caves, forest and towers from HeartGold's own maps, rebuilt in the Let's Go kit (not Kanto copies).

    python3 tools/kit/hgss_rooms.py <HGSS extraction (johto)> <pokeheartgold> <kit dir> <assets (pk/v1)> <region> [MAP_X ...]

Every map of DUNGEONS (Union Cave 1F / B1F / B2F, Dark Cave, Slowpoke Well, Ilex Forest, Mt. Mortar, Ice Path, Whirl
Islands, Dragon's Den, Mt. Silver, Burned Tower, Bell Tower, Sprout Tower) is read from its own map matrix
(pokeheartgold files/fielddata/mapmatrix/map_matrix/map_matrix_NNNN*.bin, NNNN = the map's matrix in the extraction's
MANIFEST) with the same per-tile data as the overworld (tools/kit/hgss_layout.py: behaviours, blocked bits, BDHC heights,
the land model's textures) and drawn by compose_region's Region with a style:
- cave: walkable tiles = Let's Go's Mt. Moon floor (r004d01's own ground material), blocked tiles = rock raised WALL m with
  Let's Go's Mt. Moon cliff faces down to the floor, water = water; dark (Dark Cave) as Let's Go's Rock Tunnel;
- forest (Ilex Forest): the overworld look (grass, paths, Let's Go's trees on HGSS's tree tiles);
- mountain (Mt. Silver's open slopes): the overworld look;
- tower: wooden floor (Let's Go's plank deck) inside rock walls.
Out: <assets>/<region>/rooms/<map>/{g_<col>_<row>.glb, map.json} in the room format pk_field reads (pieces, doors with
`to`, walk grid, floors with HGSS's own wild table, people / trainers with HGSS's own words, cave / dark flags), and
<assets>/<region>/rooms/built.json = {HGSS map: {key, exits: [{pos, map, anchor}]}} for compose_region, which pairs each exit
with its outdoor doorway by HGSS's own warp anchor. Doors between two built maps (ladders, stairs) are joined here, both ways,
by HGSS's warp anchors. (OURS: WALL height, the styles' materials, where you arrive beside a warp.)"""
import json
import math
import os
import re
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hgss_layout as H  # noqa: E402
import compose_region as C  # noqa: E402

DUNGEONS = [
    (r'^MAP_(UNION_CAVE|SLOWPOKE_WELL|MOUNT_MORTAR|ICE_PATH|WHIRL_ISLANDS|DRAGONS_DEN(_ENTRANCE)?$|'
     r'MOUNT_SILVER_CAVE_(1F|2F|3F|EXPERT|MOLTRES))', 'cave'),
    (r'^MAP_DARK_CAVE', 'dark'),
    (r'^MAP_MOUNT_SILVER_CAVE_(LOWER|UPPER|SUMMIT)', 'mountain'),
    (r'^MAP_ILEX_FOREST$', 'forest'),
    (r'^MAP_(SPROUT_TOWER|BELL_TOWER|BURNED_TOWER)', 'tower'),
]
WALL = 2.0                                   # m: under pk_field's 2.6 m camera pull-in, so the view stays over the rock
CAVE_MATS = 'r004d01'                       # Let's Go's Mt. Moon: its ground + cliff materials
CAVE_FLOOR = 'grd007_r004d01'
CAVE_CLIFF = 'cliff001_01_r004d01_grd004_01'
SONG = {'cave': 'lge_otsukimi', 'dark': 'lge_otsukimi', 'mountain': 'lge_road4', 'forest': 'lge_road2', 'tower': 'lge_shion'}


def style_of(mname):
    return next((s for pat, s in DUNGEONS if re.search(pat, mname)), None)


def matrix_n(hg, n):
    d = [f for f in os.listdir(os.path.join(hg, 'files/fielddata/mapmatrix/map_matrix')) if f.startswith('map_matrix_%04d' % n)]
    d = open(os.path.join(hg, 'files/fielddata/mapmatrix/map_matrix', d[0]), 'rb').read()
    w, h, has_h, has_a, pl = d[0], d[1], d[2], d[3], d[4]
    o, n_ = 5 + pl, d[0] * d[1]
    o += 2 * n_ if has_h else 0
    alt = d[o:o + n_] if has_a else bytes(n_)
    o += n_ if has_a else 0
    import struct
    return w, h, alt, struct.unpack_from('<%dH' % n_, d, o)


def map_layout(ext, hg, mname, man, beh, code):
    """One HGSS map's cells (its own matrix) + events + wild, in hgss_layout's layout format."""
    info = man[mname]
    w, h, alt, land = matrix_n(hg, info['matrix'])
    want = set(info['cells'])
    cells = []
    for i in range(w * h):
        lid = land[i]
        if lid not in want:
            continue
        attrs, props, plates = H.land(ext, lid)
        hs, sls = [], []
        for j in range(32):
            for k in range(32):
                y, sl = H.height(plates, (k - 15.5) * H.TILE_UNITS, (j - 15.5) * H.TILE_UNITS, slope=True)
                hs.append(round(y / H.TILE_UNITS, 3))
                sls.append([round(sl[0], 3), round(sl[1], 3)])
        top, floor = H.tile_textures(ext, lid, info['texset'])
        cells.append({'col': i % w, 'row': i // w, 'map': mname, 'land': lid, 'alt': alt[i], 'tex_top': top, 'tex_floor': floor,
                      'beh': [beh.get(a & 0xFF, str(a & 0xFF)) for a in attrs], 'block': [1 if a & 0x8000 else 0 for a in attrs],
                      'h': hs, 'slope': sls, 'buildings': []})
    ev = {}
    for f in os.listdir(os.path.join(hg, 'files/fielddata/eventdata/zone_event')):
        if f.endswith('_%s.json' % code):
            ev = json.load(open(os.path.join(hg, 'files/fielddata/eventdata/zone_event', f)))
    enc = {e['map']: e for e in json.load(open(os.path.join(hg, 'files/fielddata/encountdata/gs_enc_data.json')))['encounters']}
    e = enc.get(code, {})
    return {'tile_m': 1.0, 'cells': cells,
            'maps': {mname: {'code': code, 'warps': ev.get('warps', []), 'objects': ev.get('objects', []),
                             'bgs': ev.get('bgs', []), 'wild': {k: e[k] for k in ('land', 'surf') if k in e} if e else {}}}}


def restyle(L, style):
    """Cave / tower: blocked tiles become raised rock walls, walkable ones the style's floor."""
    if style not in ('cave', 'dark', 'tower'):
        return
    for c in L['cells']:
        for i in range(1024):
            b = c['beh'][i]
            if 'WATER' in b or 'SEA' in b or 'POND' in b or 'RIVER' in b or 'WATERFALL' in b:
                continue
            if c['block'][i] and not b.startswith('JUMP') and 'WARP' not in b and 'LADDER' not in b:
                c['tex_top'][i] = 'cliff_wall'
                c['h'][i] += WALL
                c['slope'][i] = [0.0, 0.0]
            else:
                c['tex_top'][i] = 'road_floor' if style != 'tower' else 'bridge_floor'


def wild_table(m, spec):
    land = m.get('wild', {}).get('land', {})
    odds = [20, 20, 10, 10, 10, 10, 5, 5, 4, 4, 1, 1]
    tab = {}
    for i, s in enumerate(land.get('mons', [])):
        sp = s['species'].get('day') if isinstance(s['species'], dict) else s['species']
        if isinstance(sp, dict):
            sp = sp.get('HEARTGOLD')
        lv = s['level'].get('HEARTGOLD', 2) if isinstance(s['level'], dict) else s['level']
        d = spec.get(sp)
        if not d:
            continue
        e = tab.setdefault(d, {'dex': d, 'weight': 0, 'min': lv, 'max': lv})
        e['weight'] += odds[i] if i < len(odds) else 1
        e['min'], e['max'] = min(e['min'], lv), max(e['max'], lv)
    return sorted(tab.values(), key=lambda e: -e['weight'])


def arrival(R, gx, gz):
    """Where you stand on arriving at a warp tile: the walkable neighbour (south first), 1 tile off the warp."""
    for dx, dz in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        k, j = gx + dx, gz + dz
        if 0 <= j < R.H and 0 <= k < R.W and not R.block[j, k] and R.cls[j, k] not in ('water', 'cliff', '') \
                and not np.isnan(R.h[j, k]):
            x, z = R.tpos(k + 0.5, j + 0.5)
            return [round(x, 2), round(R.height(x, z), 2), round(z, 2)]
    x, z = R.tpos(gx + 0.5, gz + 0.5)
    return [round(x, 2), round(R.height(x, z), 2), round(z, 2)]


def build(ext, hg, kit_dir, out, region, mname, man, beh, codes, spec, trainers, charas):
    style = style_of(mname)
    code = codes[mname]
    L = map_layout(ext, hg, mname, man, beh, code)
    if not L['cells']:
        return None
    restyle(L, style)
    key = '%s/rooms/%s' % (region, mname.lower().replace('map_', ''))
    tmp = tempfile.NamedTemporaryFile('w', suffix='.json', delete=False)
    json.dump(L, tmp)
    tmp.close()
    R = C.Region(tmp.name, kit_dir, out, key)
    os.remove(tmp.name)
    os.makedirs(R.rdir, exist_ok=True)
    if style in ('cave', 'dark', 'tower'):
        # solid rock more than 2 tiles from anything you can stand on isn't drawn: a dark void over the walls (as in Let's
        # Go's caves), and the floors stay small enough for phones
        import scipy.ndimage as nd
        open_ = (R.cls != 'cliff') & ~np.isnan(R.h)
        far = nd.distance_transform_edt(~open_) > 2.0
        R.h[far & (R.cls == 'cliff')] = np.nan
        lm = json.load(open(os.path.join(out, CAVE_MATS, 'map.json')))['materials']
        for k in (CAVE_FLOOR, CAVE_CLIFF):
            R.kit['materials'][k] = lm[k]
        R.matset = {'g': CAVE_FLOOR, 'c': CAVE_CLIFF, 'r': CAVE_CLIFF, 'tile_classes': True}
    mats, pieces = {}, []
    for cell in L['cells']:
        rel = '%s/g_%d_%d.glb' % (key, cell['col'], cell['row'])
        used = R.ground(cell, os.path.join(out, rel))
        pieces.append({'file': rel})
        mats.update({k: R.kit['materials'][k] for k in used})
    if style in ('forest', 'mountain'):
        R.trees = R.plant_trees([])
    else:
        R.trees = []
    inst = {}
    for pid, x, z, yaw, sc in R.trees:
        rel, tm = R.use_piece(pid)
        inst.setdefault(rel, []).append([round(x, 2), round(R.height(x, z) - 0.05, 2), round(z, 2), round(yaw, 1), round(sc, 3)])
        mats.update(tm)
    # walk grid over the whole map
    S = int(1 / C.WALK_CELL)
    x0, z0 = R.tpos(0, 0)
    walk = np.zeros((R.H * S, R.W * S), np.uint8)
    hgt = np.zeros((R.H * S, R.W * S), np.float16)
    for J in range(R.H):
        for K in range(R.W):
            if np.isnan(R.h[J, K]):
                continue
            b, cl = R.beh[J, K], R.cls[J, K]
            v = 1
            if cl == 'water' or 'WATER' in b or 'SEA' in b or 'POND' in b:
                v = 3
            elif b in C.LEDGE_DIR:
                v = C.LEDGE_DIR[b]
            elif cl in ('cliff', 'tree') or (R.block[J, K] and 'WARP' not in b and 'LADDER' not in b):
                v = 0
            walk[J * S:(J + 1) * S, K * S:(K + 1) * S] = v
            for a in range(S):
                for c in range(S):
                    px, pz = x0 + K + (c + 0.5) / S, z0 + J + (a + 0.5) / S
                    hgt[J * S + a, K * S + c] = R.height(px, pz)
                    if v == 1 and R.band[J, K] and R.under_water(px, pz):
                        walk[J * S + a, K * S + c] = 3
    for pid, x, z, yaw, sc in R.trees:          # trunks block
        j, k = int((z - z0) * S), int((x - x0) * S)
        walk[max(0, j - 2):j + 3, max(0, k - 2):k + 3] = 0
    m = L['maps'][mname]
    # people + trainers with HGSS's words (story people wait for the story pass, as outdoors)
    texts = C.map_texts(hg, code)
    people = []
    for o in m.get('objects', []):
        gx, gz = R.wtile(o['x'], o['z'])
        if not (0 <= gx < R.W and 0 <= gz < R.H):
            continue
        sid = C.script_no(o.get('scriptId'))
        lines = texts.get(sid, [])
        tm = re.match(r'std_trainer\((TRAINER_\w+)\)', str(o.get('scriptId', '')))
        tr = trainers.get(tm.group(1)) if (tm and o.get('type') == 1) else None
        if tr:
            lines = tr['lines'] or ['...']
        if not lines or o.get('spriteId', '').startswith(C.STORY_SPRITES):
            continue
        mdl = None
        for key_, subs in C.PEOPLE:
            if key_ in o['spriteId']:
                mdl = next((ch for s_ in subs for ch in charas if s_ in ch), None)
                if mdl:
                    break
        mdl = mdl or next((ch for ch in charas if 'man' in ch), charas[0])
        x, z = R.tpos(gx + 0.5, gz + 0.5)
        if R.cls[gz, gx] in ('cliff', 'water') and 'SWIM' not in o['spriteId']:
            lj, lk = R.nearest_land(gz, gx)
            x, z = R.tpos(lk + 0.5, lj + 0.5)
        pp = {'pos': [round(x, 2), round(R.height(x, z), 2), round(z, 2)],
              'heading': {0: 180.0, 1: 0.0, 2: -90.0, 3: 90.0}.get(o.get('facingDirection', 1), 0.0),
              'model': 'chara/%s.glb' % mdl, 'role': o['spriteId'].replace('SPRITE_', '').lower(), 'lines': lines}
        if tr:
            pp['role'] = 'trainer'
            pp['trainer'] = {'id': tr['id'], 'name': tr['name'], 'team': tr['team'],
                             'prize': 20 * max(lv for _, lv in tr['team']), 'sight': float(o.get('param0') or 0),
                             'source': 'pokeheartgold %s object %s' % (code, o.get('id'))}
            pp['champion_only'] = False
            pp['lose'] = tr['lose']
            pp['after'] = tr['after']
        people.append(pp)
    # warps: doors (their `to` filled in by the caller once every map is built)
    doors = []
    for i, w in enumerate(m['warps']):
        gx, gz = R.wtile(w['x'], w['z'])
        x, z = R.tpos(gx + 0.5, gz + 0.5)
        doors.append({'pos': [round(x, 2), round(R.height(x, z), 2), round(z, 2)], 'rot': [0.0, 0.0, 0.0], 'floor': 0,
                      'warp': i, 'hgss_dest': w.get('header'), 'anchor': w.get('anchor', 0), 'arrive': arrival(R, gx, gz)})
    lo = [round(x0, 2), round(z0, 2)]
    hi = [round(x0 + R.W, 2), round(z0 + R.H, 2)]
    rm = {'name': key.split('/')[-1], 'interior': True, 'pieces': pieces, 'doors': doors, 'decor': [], 'people': people,
          'spots': [], 'signs': [], 'instances': inst, 'cave': style in ('cave', 'dark'), 'dark': style == 'dark',
          'floors': [{'stem': key.split('/')[-1], 'lo': lo, 'hi': hi, 'wild': wild_table(m, spec)}],
          'walk': {'origin': lo, 'cell': C.WALK_CELL, 'w': R.W * S, 'h': R.H * S, 'walk': C.b64z(walk),
                   'height': C.b64z(hgt)},
          'light': {}, 'materials': mats, 'hgss': mname, 'style': style}
    return key, rm


def main():
    ext, hg, kit_dir, out, region = sys.argv[1:6]
    only = set(sys.argv[6:])
    man = json.load(open(os.path.join(ext, 'MANIFEST.json')))['maps']
    beh = H.behaviours(hg)
    codes = {n: c for n, c in H.map_names(hg).values()}
    spec = C.species_ids(hg)
    trainers = C.hgss_trainers(hg)
    charas = sorted(f[:-4] for f in os.listdir(os.path.join(out, 'chara')) if f.startswith('npc_') and f.endswith('.glb'))
    names = sorted(n for n in man if style_of(n) and (not only or n in only) and n in codes)
    built = {}
    for n in names:
        r = build(ext, hg, kit_dir, out, region, n, man, beh, codes, spec, trainers, charas)
        if r:
            built[n] = r
            print(n, style_of(n), len(r[1]['doors']), 'warps', len(r[1]['people']), 'people',
                  len(r[1]['floors'][0]['wild']), 'wild species')
    # doors between two built maps: to = the arrival beside the destination's warp (HGSS's anchor)
    exits = {}
    light = json.load(open(os.path.join(out, 'world', 'index.json'))).get('light', {})
    arrive = {(n, d['warp']): d['arrive'] for n, (_, rm) in built.items() for d in rm['doors']}
    for n, (key, rm) in built.items():
        keep = []
        for d in rm['doors']:
            dest = d['hgss_dest']
            if dest in built:
                dk = built[dest][0]
                if (dest, d['anchor']) not in arrive:
                    continue
                keep.append(dict({k: v for k, v in d.items() if k != 'arrive'}, dest=dk, to=arrive[(dest, d['anchor'])]))
            else:
                exits.setdefault(n, []).append({'pos': d['pos'], 'map': dest, 'anchor': d['anchor'], 'arrive': d['arrive']})
        rm['doors'] = keep
        rm['light'] = light
        json.dump(rm, open(os.path.join(out, key, 'map.json'), 'w'), separators=(',', ':'))
    json.dump({n: {'key': key, 'song': SONG[built[n][1]['style']], 'exits': exits.get(n, [])} for n, (key, _) in built.items()},
              open(os.path.join(out, region, 'rooms', 'built.json'), 'w'), indent=1)
    print(len(built), 'maps built')


if __name__ == '__main__':
    main()
