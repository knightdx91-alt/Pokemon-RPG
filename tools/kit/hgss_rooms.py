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
import compose_region as C
import field_objects as FO  # noqa: E402
import hgss_gyms  # noqa: E402

DUNGEONS = [
    (r'^MAP_(UNION_CAVE|SLOWPOKE_WELL|MOUNT_MORTAR|ICE_PATH|WHIRL_ISLANDS|DRAGONS_DEN(_ENTRANCE)?$|'
     r'MOUNT_SILVER_CAVE_(1F|2F|3F|EXPERT|MOLTRES))', 'cave'),
    (r'^MAP_DARK_CAVE', 'dark'),
    (r'^MAP_MOUNT_SILVER_CAVE_(LOWER|UPPER|SUMMIT)', 'mountain'),
    (r'^MAP_ILEX_FOREST$', 'forest'),
    (r'^MAP_(SPROUT_TOWER|BELL_TOWER|BURNED_TOWER)', 'tower'),
    (r'^MAP_TOHJO_FALLS', 'cave'),
    (r'^MAP_EMBEDDED_TOWER_GROUDON', 'cave'),     # Route 47's chamber (Johto part 6; HeartGold's: johto_outskirts.py)
    (r'^MAP_(VIOLET|AZALEA|GOLDENROD|ECRUTEAK|CIANWOOD|OLIVINE|MAHOGANY|BLACKTHORN)_GYM', 'gym'),   # hgss_gyms.py
]
# The land link to Kanto (tools/kit/land_link.py): these maps are in the HGSS *Kanto* extraction (env LINK_EXT); built into
# the region like Johto's own. The League Reception Gate is Kanto's own League gate room (r022g01), not built here.
LINK_MAPS = ['MAP_TOHJO_FALLS', 'MAP_TOHJO_FALLS_HIDDEN_ROOM', 'MAP_ROUTE_26_NORTH_HOUSE', 'MAP_ROUTE_26_WEEK_SIBLINGS_HOUSE',
             'MAP_ROUTE_27_HOUSE', 'MAP_ROUTE_28_HOUSE']
GYM_WALL = 1.5                               # m: a Gym's walls / rails between its walkways (OURS)
WALL = 2.0                                   # m: under pk_field's 2.6 m camera pull-in, so the view stays over the rock
CAVE_MATS = 'r004d01'                       # Let's Go's Mt. Moon: its ground + cliff materials
CAVE_FLOOR = 'grd007_r004d01'
# the relief look per kind of dungeon: Let's Go room whose materials it borrows, {role: (its material, our name)}, the
# relief's shape (compose_region Region._relief_fields). OURS: which Let's Go place stands in for each.
ICE_RE = r'^MAP_(ICE_PATH|.*ICEFALL)'
ICE = 9                                  # walk value of HGSS's TILE_BEHAVIOR_ICE (pk_field.gd ICE)
CLIMB = 10                               # walk value of HGSS's ROCK_CLIMB_* walls (pk_field.gd CLIMB)
LOOKS = {
    'cave': ('r004d01', {'g': ('grd007_r004d01', 'grd007_r004d01'), 'c': ('cliff001_01_r004d01_grd004_01', 'cliff001_01_r004d01_grd004_01'),
                         'r': ('cliff001_01_r004d01_grd004_01', 'cliff001_01_r004d01_grd004_01')},
             {'rise': 2.0, 'top': 0.6, 'reach': 1.1, 'rough': 0.25}),
    'ice': ('r020d01', {'g': ('greenblend01_com', 'ice_floor_r020d01'), 'c': ('cliff001_01_r020d01_grd004_01', 'ice_cliff_r020d01'),
                        'r': ('cliff001_01_r020d01_grd004_01', 'ice_cliff_r020d01')},
            {'rise': 2.0, 'top': 0.6, 'reach': 1.1, 'rough': 0.25}),
    'gym': ('t003gym', {'g': ('floor02_02_t003gym', 'gym_floor_t003gym'), 'c': ('rock01_t003gym', 'gym_wall_t003gym'),
                        'r': ('rock01_t003gym', 'gym_wall_t003gym')},
            {'rise': 1.5, 'top': 0.0, 'reach': 0.35, 'rough': 0.04}),
    'tower': ('t008r04', {'g': ('floor01_t008r04', 'tower_floor_t008r04'), 'c': ('wood01_t008r04_2', 'tower_wall_t008r04'),
                          'r': ('wood01_t008r04_2', 'tower_wall_t008r04')},
              {'rise': 2.6, 'top': 0.0, 'reach': 0.35, 'rough': 0.04}),
}
CAVE_CLIFF = 'cliff001_01_r004d01_grd004_01'
SONG_ROOM = {'t003pc01': 'lge_pokecen', 't003fs01': 'lge_pokecen', 't003gym': 'lge_gym', 't001r03': 'lge_labo'}
SONG = {'gym': 'lge_gym', 'cave': 'lge_otsukimi', 'dark': 'lge_otsukimi', 'mountain': 'lge_road4', 'forest': 'lge_road2', 'tower': 'lge_shion'}


# layouts and styles given by another game's reader (tools/kit/frlg_sevii.py) in place of HGSS's
LAYOUTS = {}
STYLES = {}


def style_of(mname):
    if mname in STYLES:
        return STYLES[mname]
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


# warps rewritten (map, warp number) -> (destination, its warp number). OURS: the Radio Tower's elevator is a lift whose one
# door goes wherever you ride it (HGSS warp 4095); it's left out, 5F's lift door goes straight to the Observation Deck and back
WARP_FIX = {('MAP_GOLDENROD_RADIO_TOWER_5F', 1): ('MAP_GOLDENROD_RADIO_TOWER_OBSERVATION_DECK', 0),
            ('MAP_GOLDENROD_RADIO_TOWER_OBSERVATION_DECK', 0): ('MAP_GOLDENROD_RADIO_TOWER_5F', 1)}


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
    for (wm, wi), (dest, anchor) in WARP_FIX.items():
        if wm == mname and wi < len(ev.get('warps', [])):
            ev['warps'][wi] = dict(ev['warps'][wi], header=dest, anchor=anchor)
    enc = {e['map']: e for e in json.load(open(os.path.join(hg, 'files/fielddata/encountdata/gs_enc_data.json')))['encounters']}
    e = enc.get(code, {})
    return {'tile_m': 1.0, 'cells': cells,
            'maps': {mname: {'code': code, 'warps': ev.get('warps', []), 'objects': ev.get('objects', []),
                             'bgs': ev.get('bgs', []), 'wild': {k: e[k] for k in ('land', 'surf', 'rock_smash') if k in e} if e else {}}}}


def restyle(L, style):
    """Cave / tower / gym: blocked tiles become raised rock walls, walkable ones the style's floor."""
    if style not in ('cave', 'dark', 'tower', 'gym'):
        return
    for c in L['cells']:
        for i in range(1024):
            b = c['beh'][i]
            if style == 'gym' and not c['tex_top'][i]:
                continue                     # not drawn (hgss_gyms.prepare)
            if 'WATER' in b or 'SEA' in b or 'POND' in b or 'RIVER' in b or 'WATERFALL' in b:
                continue
            if c['block'][i] and not b.startswith('JUMP') and 'WARP' not in b and 'LADDER' not in b:
                c['tex_top'][i] = 'cliff_wall'
                c['h'][i] += WALL if style != 'gym' else GYM_WALL
                c['slope'][i] = [0.0, 0.0]
            else:
                c['tex_top'][i] = 'bridge_floor' if style in ('tower', 'gym') else 'road_floor'


ISLAND_PIECE = 'town003_bldg_nibi_minka01'     # Pewter's old house: the stand-in for HGSS's shrine (its model isn't
                                              # in the extraction)


WATER_B = ('WATER', 'SEA', 'POND', 'RIVER')


def water_islands(L):
    """HGSS stands some doors on a building in the water (Dragon's Den's shrine): the door tile and the blocked tiles joined
    to it are drawn over river textures, so they'd come out as water. Those become an island: the building's footprint
    (blocked, ground) + the open tiles in front of the door (walked on). Returns [{rect (gx0, gz0, gx1, gz1), door (gx, gz),
    out (dx, dz)}] in the region grid's tiles; L's textures are changed in place."""
    c0 = min(c['col'] for c in L['cells'])
    r0 = min(c['row'] for c in L['cells'])
    at = {}
    for c in L['cells']:
        for i in range(1024):
            at[((c['col'] - c0) * 32 + i % 32, (c['row'] - r0) * 32 + i // 32)] = (c, i)

    def wet(c, i):                               # drawn over water (its floor texture), whatever stands on it
        return bool(re.match(r'(sea|pond|river|swave|water)', c['tex_floor'][i] or ''))

    def land(t, road):
        c, i = at[t]
        c['tex_top'][i] = c['tex_floor'][i] = 'road01'      # flat ground (a rock texture would raise a cave wall)
    out = []
    for (gx, gz), (c, i) in list(at.items()):
        if 'DOOR' not in c['beh'][i] or not wet(c, i):
            continue
        foot, q = {(gx, gz)}, [(gx, gz)]
        while q:
            x, z = q.pop()
            for n in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
                if n in at and n not in foot and abs(n[0] - gx) <= 4 and abs(n[1] - gz) <= 6:
                    cc, ii = at[n]
                    if cc['block'][ii] and wet(cc, ii) and \
                            not any(w in cc['beh'][ii] for w in ('WATER', 'SEA', 'POND', 'RIVER')):
                        foot.add(n)
                        q.append(n)
        front = []
        for d in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            n = (gx + d[0], gz + d[1])
            if n in at and not at[n][0]['block'][at[n][1]] and \
                    not any(w in at[n][0]['beh'][at[n][1]] for w in ('WATER', 'SEA', 'POND', 'RIVER')):
                front.append(d)
        if not front:
            continue
        d = front[0]
        land_t = set()
        for (x, z) in [(gx + d[0], gz + d[1])]:
            for k in range(-3, 4):
                n = (x + k * abs(d[1]), z + k * abs(d[0]))
                if n in at and not at[n][0]['block'][at[n][1]] and \
                        not any(w in at[n][0]['beh'][at[n][1]] for w in ('WATER', 'SEA', 'POND', 'RIVER')):
                    land_t.add(n)
        fx0, fx1 = min(t[0] for t in foot), max(t[0] for t in foot)
        fz0, fz1 = min(t[1] for t in foot), max(t[1] for t in foot)
        for t in [(x, z) for x in range(fx0, fx1 + 1) for z in range(fz0, fz1 + 1)]:   # the whole plot: no rock pokes
            if t in at and not any(w in at[t][0]['beh'][at[t][1]] for w in WATER_B):  # through the building
                foot.add(t)
        for t in foot:
            land(t, False)
            c_, i_ = at[t]
            c_['block'][i_] = 0              # drawn as flat floor (blocked rock rose through the house); the walk grid
                                             # blocks the house itself (build: `island_walls`)
        for t in land_t:
            land(t, True)
        xs, zs = [t[0] for t in foot], [t[1] for t in foot]
        out.append({'rect': (min(xs), min(zs), max(xs), max(zs)), 'door': (gx, gz), 'out': d, 'foot': sorted(foot)})
    return out


def floor_wild(m, spec):
    """hgss_wild's time-of-day / Surf / Rock Smash tables for a dungeon floor (wild_time only where there's a land table)."""
    import hgss_wild
    t = hgss_wild.tables(m.get('wild'), spec)
    if not wild_table(m, spec):
        t.pop('wild_time', None)
    return t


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
    L = LAYOUTS.get(mname) or map_layout(ext, hg, mname, man, beh, code)
    if not L['cells']:
        return None
    panels, gym_block = [], []
    if style == 'gym':
        panels, gym_block = hgss_gyms.prepare(mname, L)
    restyle(L, style)
    islands = water_islands(L)
    key = '%s/rooms/%s' % (region, mname.lower().replace('map_', ''))
    tmp = tempfile.NamedTemporaryFile('w', suffix='.json', delete=False)
    json.dump(L, tmp)
    tmp.close()
    R = C.Region(tmp.name, kit_dir, out, key)
    os.remove(tmp.name)
    os.makedirs(R.rdir, exist_ok=True)
    if style in ('cave', 'dark', 'tower', 'gym'):
        # solid rock more than 2 tiles from anything you can stand on isn't drawn: a dark void over the walls (as in Let's
        # Go's caves), and the floors stay small enough for phones
        import scipy.ndimage as nd
        climb_ = np.vectorize(lambda b: 'ROCK_CLIMB' in b)(R.beh)     # Rock Climb walls stay drawn
        open_ = ((R.cls != 'cliff') | climb_) & ~np.isnan(R.h)
        far = nd.distance_transform_edt(~open_) > 2.0
        R.h[far & (R.cls == 'cliff')] = np.nan
        look = 'tower' if style == 'tower' else 'ice' if re.search(ICE_RE + '|^MAP_MAHOGANY_GYM', mname) else \
            'gym' if style == 'gym' else 'cave'
        src, mset, shape = LOOKS[look]
        lm = json.load(open(os.path.join(out, src, 'map.json')))['materials']
        names = {}
        for role, (src_m, own) in mset.items():
            R.kit['materials'][own] = lm[src_m]       # renamed: rooms reuse material names with other textures
            names[role] = own
        R.matset = dict({'g': names['g'], 'c': names['c'], 'r': names['r'], 'tile_classes': True, 'relief': True}, **shape)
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
            if 'SHALLOW' in b:
                v = 1                            # HGSS's shallow water is walked through (Cianwood Gym's pool)
            elif cl == 'water' or 'WATER' in b or 'SEA' in b or 'POND' in b:
                v = 3
            elif b in C.LEDGE_DIR:
                v = C.LEDGE_DIR[b]
            elif b == 'ICE' and not R.block[J, K]:
                v = ICE                          # Ice Path's ice: you slide (pk_field.gd)
            elif 'ROCK_CLIMB' in b:
                v = CLIMB                        # Rock Climb walls: walked by a party Pokémon that can climb (pk_field.gd)
            elif cl in ('cliff', 'tree') or (R.block[J, K] and 'WARP' not in b and 'LADDER' not in b):
                v = 0
            walk[J * S:(J + 1) * S, K * S:(K + 1) * S] = v
            for a in range(S):
                for c in range(S):
                    px, pz = x0 + K + (c + 0.5) / S, z0 + J + (a + 0.5) / S
                    hgt[J * S + a, K * S + c] = R.height(px, pz)
                    if v == 1 and 'SHALLOW' not in b and R.band[J, K] and R.under_water(px, pz):
                        walk[J * S + a, K * S + c] = 3
    if style == 'gym':                           # people on the ice stand in the way and stop slides (hgss_gyms)
        for ox_, oz_ in gym_block:
            gx, gz = R.wtile(ox_, oz_)
            if 0 <= gx < R.W and 0 <= gz < R.H:
                walk[gz * S:(gz + 1) * S, gx * S:(gx + 1) * S] = 0
    for isl in islands:                          # the island building's footprint (its door tile stays the way in)
        for fx, fz in isl['foot']:
            if (fx, fz) != tuple(isl['door']):
                walk[fz * S:(fz + 1) * S, fx * S:(fx + 1) * S] = 0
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
        lines, tr = C.object_words(o, texts, trainers)
        ld = hgss_gyms.leader(o, trainers, charas) if style == 'gym' else None
        if ld:
            tr = ld['trainer']
            lines = lines or ['...']
        elif tr:
            lines = tr['lines'] or ['...']
        if not lines or o.get('spriteId', '').startswith(C.STORY_SPRITES):
            continue
        mdl = None
        for key_, subs in C.PEOPLE:
            if key_ in o['spriteId']:
                mdl = next((ch for s_ in subs for ch in charas if s_ in ch), None)
                if mdl:
                    break
        mdl = (ld or {}).get('model') or o.get('model') or mdl or next((ch for ch in charas if 'man' in ch), charas[0])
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
                             'source': o.get('source') or 'pokeheartgold %s object %s' % (code, o.get('id'))}
            pp['champion_only'] = False
            pp['lose'] = tr['lose']
            pp['after'] = tr['after']
            if ld:
                pp['trainer']['music'] = 'gym'
                pp['trainer']['sight'] = 0.0            # Leaders wait to be talked to
                pp['badge'] = ld['badge']
                pp['role'] = 'leader'
        people.append(pp)
    # warps: doors (their `to` filled in by the caller once every map is built)
    doors = []
    for i, w in enumerate(m['warps']):
        gx, gz = R.wtile(w['x'], w['z'])
        x, z = R.tpos(gx + 0.5, gz + 0.5)
        doors.append({'pos': [round(x, 2), round(R.height(x, z), 2), round(z, 2)], 'rot': [0.0, 0.0, 0.0], 'floor': 0,
                      'warp': i, 'hgss_dest': w.get('header'), 'anchor': w.get('anchor', 0), 'arrive': arrival(R, gx, gz)})
    for i, (px, pz) in enumerate(panels):         # Blackthorn's warp panels: each takes you to the next island's
        gx, gz = R.wtile(px, pz)
        x, z = R.tpos(gx + 0.5, gz + 0.5)
        doors.append({'pos': [round(x, 2), round(R.height(x, z), 2), round(z, 2)], 'rot': [0.0, 0.0, 0.0], 'floor': 0,
                      'warp': 100 + i, 'hgss_dest': mname, 'anchor': 100 + (i + 1) % len(panels),
                      'arrive': arrival(R, gx, gz)})
    lo = [round(x0, 2), round(z0, 2)]
    hi = [round(x0 + R.W, 2), round(z0 + R.H, 2)]
    # field objects: item balls, hidden items, Cut trees, boulders (field_objects.py)
    fo = {}
    skipped = []
    FO.place(m.get('objects', []), m.get('bgs', []),
             lambda x_, z_: (lambda t_: t_ if 0 <= t_[0] < R.W and 0 <= t_[1] < R.H else None)(R.wtile(x_, z_)),
             R.tpos, R.height, region, fo, skipped)
    if style == 'gym':                           # Mahogany's ice blocks: Let's Go's boulder, standing (hgss_gyms makes them stoppers)
        for o in m.get('objects', []):
            gx, gz = R.wtile(o['x'], o['z'])
            if o.get('spriteId') == 'SPRITE_ICE' and 0 <= gx < R.W and 0 <= gz < R.H:
                x, z = R.tpos(gx + 0.5, gz + 0.5)
                p_ = [round(x, 2), round(R.height(x, z), 2), round(z, 2)]
                fo.setdefault('decor', []).append({'file': '%s/shared/kairiki_rock.glb' % region, 'pos': p_, 'at': p_})
    if fo:
        mats.update(FO.shared(out, region, os.path.join(kit_dir, 'kit', 'item_ball.glb')))
    if skipped:
        print('  %s: items left out (not in the game): %s' % (mname, ', '.join(skipped)))
    for isl in islands:                          # a stand-in building on each door island (Dragon's Den's shrine)
        rel, tm = R.use_piece(ISLAND_PIECE)
        mats.update(tm)
        pc = R.pieces[ISLAND_PIECE]
        (fx0, fz0, fx1, fz1), (dx, dz), (ox_, oz_) = isl['rect'], isl['door'], isl['out']
        rot = math.degrees(math.atan2(ox_, oz_)) % 360.0           # Let's Go fronts face +z
        kw, kdp = (pc['size'][2], pc['size'][0]) if round(rot / 90) % 2 else (pc['size'][0], pc['size'][2])
        sc = max(0.6, min(1.3, (fx1 - fx0 + 1) / kw, (fz1 - fz0 + 1) / kdp))
        kd = pc.get('door') or [0.0, pc['size'][2] / 2]
        c_, s_ = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        rdx, rdz = kd[0] * sc * c_ + kd[1] * sc * s_, -kd[0] * sc * s_ + kd[1] * sc * c_
        ex, ez = R.tpos(dx + 0.5 + 0.5 * ox_, dz + 0.5 + 0.5 * oz_)
        px, pz = ex - rdx, ez - rdz
        fo.setdefault('decor', []).append({'file': rel, 'at': [round(px, 2), round(R.height(ex, ez), 2), round(pz, 2)],
                                           'rot': round(rot, 1), 'model': ISLAND_PIECE, 'scale': round(sc, 3)})
    rm = {'name': key.split('/')[-1], 'interior': True, 'pieces': pieces, 'doors': doors, 'decor': fo.get('decor', []),
          'items': fo.get('items', []), 'rocks': fo.get('rocks', []), 'smash': fo.get('smash', []), 'people': people,
          'spots': [], 'signs': [], 'instances': inst, 'cave': style in ('cave', 'dark'), 'dark': style == 'dark',
          'floors': [dict({'stem': key.split('/')[-1], 'lo': lo, 'hi': hi, 'wild': wild_table(m, spec)},
                     **floor_wild(m, spec))],
          'walk': {'origin': lo, 'cell': C.WALK_CELL, 'w': R.W * S, 'h': R.H * S, 'walk': C.b64z(walk),
                   'height': C.b64z(hgt)},
          'light': {}, 'materials': mats, 'hgss': mname, 'style': style}
    return key, rm


# interiors: HGSS's own room layout (its tiles + its furniture placements) in Let's Go's room materials and furniture
TEMPLATE = [(r'POKECENTER', 't003pc01'), (r'(POKEMART|MART|DEPT_STORE)', 't003fs01'), (r'GYM', 't003gym'),
            (r'(ELMS_LAB|_LAB)', 't001r03'), (r'(GATEHOUSE|MAGNET_TRAIN_STATION_1F|SAFARI_ZONE_ENTRANCE_INTERIOR)', 'gate'),
            # big halls (Johto part 6; OURS): the lab's open floor
            (r'(RADIO_TOWER_[2-5]|BATTLE_TOWER$|BATTLE_FRONTIER_BATTLE_|POKEATHLON_DOME_INTERIOR)', 't001r03'), (r'.', 't001r01')]
# gatehouses: Let's Go's own two-door gates, by the way HGSS's gate runs (doorways north / south or east / west)
GATE_NS, GATE_EW = 'r002g02', 'r016g01'
# HGSS furniture model (bm_room) -> Let's Go furniture pieces (kit_lge --furniture); first match, one of the list by place
FURN = [(r'^bed', ['furn_bed01']), (r'^tv', ['furn_tv01']), (r'^(pc0|bf_pc)', ['furn_pc01']), (r'^ref', ['furn_icebox02']),
        (r'^(sink|kitchen)', ['furn_kitchen01']), (r'^(table_l|desk)', ['furn_desk01']), (r'^table', ['furn_table02', 'furn_table05']),
        (r'^(chair_pc|sofa|lchair)', ['furn_sofa01']), (r'^chair', ['furn_chair09', 'furn_chair06']),
        (r'^shelf_fs', ['furn_shelf17']), (r'^shelf', ['furn_shelf01', 'furn_shelf03', 'furn_shelf12']),
        (r'^gym03_flower', ['furn_flower01']), (r'^plant', ['furn_plant01', 'furn_plant09']), (r'^flower', ['furn_flower03']),
        (r'^dustbox', ['furn_dustbox01']), (r'^box', ['furn_box01']), (r'^machine_pc', ['furn_machine03']),
        (r'^machine', ['furn_machine01', 'furn_machinery01']), (r'^counter_pc', ['furn_counter02']),
        (r'^counter', ['furn_counter03']), (r'^radio', ['furn_machine05']), (r'^(dispenser|vending)', ['furn_vendingmachine']),
        (r'^clock', ['furn_clock02']), (r'^kamidana', ['furn_shelf07'])]
ROOM_H = 2.8


def _glb(path, quads):
    """{material: [(4 points, normal)]} -> a glb (UV set 0 = world x / z or along a wall, 2 m a repeat)."""
    g = C.Glb()
    for m, qs in quads.items():
        P, N, U, I = [], [], [], []
        for n, (Q, nrm) in enumerate(qs):
            for p in Q:
                P.append(p)
                N.append(nrm)
                U.append((p[0] / 2.0, p[2] / 2.0) if nrm == (0, 1, 0) else ((p[0] + p[2]) / 2.0, -p[1] / 2.0))
            b = n * 4
            I += [b, b + 1, b + 2, b, b + 2, b + 3]
        f32 = lambda a: np.ascontiguousarray(np.array(a, np.float32))
        Pa, Ia = f32(P), np.array(I, np.uint32).reshape(-1, 3)
        tri = Pa[Ia]
        fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        flip = (fn * f32(N)[Ia[:, 0]]).sum(1) < 0
        Ia[flip] = Ia[flip][:, [0, 2, 1]]
        attrs = {'POSITION': g.acc(Pa, 5126, 'VEC3', minmax=True), 'NORMAL': g.acc(f32(N), 5126, 'VEC3'),
                 'TEXCOORD_0': g.acc(f32(U), 5126, 'VEC2'), 'TEXCOORD_1': g.acc(f32(U), 5126, 'VEC2'),
                 'COLOR_0': g.acc(f32([(1, 1, 1, 1)] * len(P)), 5126, 'VEC4')}
        g.mats.append({'name': m})
        g.meshes.append({'name': m, 'primitives': [{'attributes': attrs, 'material': len(g.mats) - 1,
                                                     'indices': g.acc(np.ascontiguousarray(Ia.ravel()), 5125, 'SCALAR', 34963)}]})
        g.nodes.append({'name': m, 'mesh': len(g.meshes) - 1})
    g.write(path)


def build_interior(ext, hg, kit_dir, out, region, mname, man, beh, codes, spec, trainers, charas, kit, rm_names):
    code = codes[mname]
    L = LAYOUTS.get(mname) or map_layout(ext, hg, mname, man, beh, code)
    if not L['cells']:
        return None
    key = '%s/rooms/%s' % (region, mname.lower().replace('map_', ''))
    os.makedirs(os.path.join(out, key), exist_ok=True)
    tpl = next(t for pat, t in TEMPLATE if re.search(pat, mname))
    tm = json.load(open(os.path.join(out, tpl, 'map.json')))
    tmats = tm['materials']
    floor_m = next((k for k in tmats if k.startswith('floor')), None)
    wall_m = next((k for k in tmats if k.startswith('wall')), None)
    c0 = min(c['col'] for c in L['cells'])
    r0 = min(c['row'] for c in L['cells'])
    W = (max(c['col'] for c in L['cells']) - c0 + 1) * 32
    H_ = (max(c['row'] for c in L['cells']) - r0 + 1) * 32
    block = np.ones((H_, W), bool)
    hh = np.zeros((H_, W), np.float32)
    behg = np.full((H_, W), '', object)
    geom = np.zeros((H_, W), bool)            # HGSS's land model covers the tile (outside the room: nothing, yet unblocked)
    props = []
    for c in L['cells']:
        oz, ox = (c['row'] - r0) * 32, (c['col'] - c0) * 32
        for i in range(1024):
            block[oz + i // 32, ox + i % 32] = bool(c['block'][i])
            hh[oz + i // 32, ox + i % 32] = c['h'][i]
            behg[oz + i // 32, ox + i % 32] = c['beh'][i]
            geom[oz + i // 32, ox + i % 32] = bool(c['tex_top'][i])
        attrs, pr, plates = H.land(ext, c['land']) if c.get('land') is not None else ([], [], [])
        for mid, pos, rot in pr:
            props.append((rm_names.get(mid, ''), ox + pos[0] / H.TILE_UNITS + 16.0, oz + pos[2] / H.TILE_UNITS + 16.0, rot[1]))
    open_ = (~block & geom) | np.vectorize(lambda b: 'WARP' in b or 'DOOR' in b)(behg)
    jj, kk = np.nonzero(open_)
    if not len(jj):
        return None
    j0, j1, k0, k1 = jj.min(), jj.max(), kk.min(), kk.max()
    y0 = float(np.median(hh[open_]))
    quads = {floor_m: [], wall_m: []}
    for j in range(j0, j1 + 1):
        for k in range(k0, k1 + 1):
            quads[floor_m].append(([(k, y0, j), (k + 1, y0, j), (k + 1, y0, j + 1), (k, y0, j + 1)], (0, 1, 0)))
    # the back wall (north) and the two side walls, faces inward; the camera side stays open, as Let's Go's rooms
    quads[wall_m].append(([(k0, y0, j0), (k1 + 1, y0, j0), (k1 + 1, y0 + ROOM_H, j0), (k0, y0 + ROOM_H, j0)], (0, 0, 1)))
    quads[wall_m].append(([(k0, y0, j0), (k0, y0, j1 + 1), (k0, y0 + ROOM_H, j1 + 1), (k0, y0 + ROOM_H, j0)], (1, 0, 0)))
    quads[wall_m].append(([(k1 + 1, y0, j0), (k1 + 1, y0, j1 + 1), (k1 + 1, y0 + ROOM_H, j1 + 1), (k1 + 1, y0 + ROOM_H, j0)], (-1, 0, 0)))
    rel = '%s/room.glb' % key
    _glb(os.path.join(out, rel), quads)
    mats = {floor_m: tmats[floor_m], wall_m: tmats[wall_m]}
    decor, n_f = [], {}
    for name, x, z, rot in props:
        ids = next((ids for pat, ids in FURN if re.search(pat, name)), None)
        if not ids:
            continue
        pid = ids[n_f.get(name, 0) % len(ids)]
        n_f[name] = n_f.get(name, 0) + 1
        pc = kit['pieces'].get(pid)
        if not pc:
            continue
        frel = '%s/kit/%s.glb' % (region, pid)
        src, dst = os.path.join(kit_dir, pc['glb']), os.path.join(out, frel)
        if not os.path.isfile(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            import shutil
            shutil.copy(src, dst)
        import glb_read
        for pr_ in glb_read.load(src).values():
            mt = pr_['mat']
            if mt in kit['materials']:
                mats[mt] = kit['materials'][mt]
        decor.append({'file': frel, 'at': [round(x, 2), round(y0, 2), round(z, 2)], 'rot': round(-rot, 1), 'model': pid})
    # walk grid: HGSS's own blocked bits
    S = int(1 / C.WALK_CELL)
    walk = np.kron(open_.astype(np.uint8), np.ones((S, S), np.uint8))
    hgt = np.full(walk.shape, y0, np.float16)
    m = L['maps'][mname]
    texts = C.map_texts(hg, code)
    staff = {p.get('action'): p for p in tm.get('people', []) if p.get('action')}
    people = []
    for o in m.get('objects', []):
        lines, tr = C.object_words(o, texts, trainers)
        if tr:
            lines = tr['lines'] or ['...']
        sp = o.get('spriteId', '')
        act = 'heal' if 'NURSE' in sp else 'shop' if ('CLERK' in sp or 'FSCLERK' in sp) and 'shop' in staff else None
        if not lines and not act:
            continue
        if sp.startswith(C.STORY_SPRITES):
            continue
        x, z = o['x'] - c0 * 32 + 0.5, o['z'] - r0 * 32 + 0.5
        heading = {0: 180.0, 1: 0.0, 2: -90.0, 3: 90.0}.get(o.get('facingDirection', 1), 0.0)
        if act and act in staff:
            pp = dict(staff[act], pos=[round(x, 2), y0, round(z, 2)], heading=heading)
            if lines:
                pp['lines'] = lines
            people.append(pp)
            continue
        mdl = None
        for key_, subs in C.PEOPLE:
            if key_ in sp:
                mdl = next((ch for s_ in subs for ch in charas if s_ in ch), None)
                if mdl:
                    break
        mdl = o.get('model') or mdl or next((ch for ch in charas if 'man' in ch), charas[0])
        pp = {'pos': [round(x, 2), y0, round(z, 2)], 'heading': heading, 'model': 'chara/%s.glb' % mdl,
              'role': sp.replace('SPRITE_', '').lower(), 'lines': lines}
        if tr:
            pp['role'] = 'trainer'
            pp['trainer'] = {'id': tr['id'], 'name': tr['name'], 'team': tr['team'],
                             'prize': 20 * max(lv for _, lv in tr['team']), 'sight': float(o.get('param0') or 0),
                             'source': o.get('source') or 'pokeheartgold %s object %s' % (code, o.get('id'))}
            pp['champion_only'] = False
            pp['lose'] = tr['lose']
            pp['after'] = tr['after']
        people.append(pp)
    doors = []
    for i, w in enumerate(m['warps']):
        gx, gz = w['x'] - c0 * 32, w['z'] - r0 * 32
        arr = None
        for dx, dz in ((0, -1), (0, 1), (1, 0), (-1, 0)):        # arrive one tile into the room (north first)
            jj_, kk_ = gz + dz, gx + dx
            if 0 <= jj_ < H_ and 0 <= kk_ < W and not block[jj_, kk_]:
                arr = [kk_ + 0.5, y0, jj_ + 0.5]
                break
        doors.append({'pos': [gx + 0.5, y0, gz + 0.5], 'rot': [0.0, 0.0, 0.0], 'floor': 0, 'warp': i,
                      'hgss_dest': w.get('header'), 'anchor': w.get('anchor', 0), 'arrive': arr or [gx + 0.5, y0, gz + 0.5]})
    rmj = {'name': key.split('/')[-1], 'interior': True, 'pieces': [{'file': rel}], 'doors': doors, 'decor': decor,
           'people': people, 'spots': [], 'signs': [], 'instances': {},
           'walk': {'origin': [0.0, 0.0], 'cell': C.WALK_CELL, 'w': W * S, 'h': H_ * S, 'walk': C.b64z(walk),
                    'height': C.b64z(hgt)},
           'light': {}, 'materials': mats, 'hgss': mname, 'style': 'interior', 'template': tpl}
    return key, rmj


# Let's Go room shells: the template's walls / trims / windows / pictures / rugs stay; its loose furniture (bm_<thing>) goes
KEEP_BM = r'^bm_(combg|comlight|window|picture|calendar|clock|flame|plate|cloth|switch|board)'
HOUSE_SHELLS = ['t001r01', 't002r01', 't003r01', 't004r01', 't005r01', 't006r01', 't008r01', 't009r01']


def strip_glb(src, dst, drop):
    """A copy of a glb whose scene leaves out the nodes whose name `drop` matches (their meshes stay in the file, unused)."""
    import struct
    d = open(src, 'rb').read()
    n = struct.unpack_from('<I', d, 12)[0]
    j = json.loads(d[20:20 + n])
    gone = {i for i, nd in enumerate(j['nodes']) if drop(nd.get('name', ''))}
    for sc in j['scenes']:
        sc['nodes'] = [i for i in sc['nodes'] if i not in gone]
    for nd in j['nodes']:
        if 'children' in nd:
            nd['children'] = [i for i in nd['children'] if i not in gone]
    js = json.dumps(j, separators=(',', ':')).encode()
    js += b' ' * ((4 - len(js) % 4) % 4)
    rest = d[20 + n:]
    out = struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + len(rest)) + struct.pack('<II', len(js), 0x4E4F534A) + js + rest
    open(dst, 'wb').write(out)
    return len(gone)


def build_shell_room(ext, hg, kit_dir, out, region, mname, man, beh, codes, trainers, charas, kit, rm_names, tpl, keep_furniture):
    """A Johto interior in a Let's Go room shell (tpl's floor 0): HGSS's warps, people and (houses) furniture mapped from HGSS's
    room rectangle onto the shell's floor rectangle."""
    import shutil
    code = codes[mname]
    L = LAYOUTS.get(mname) or map_layout(ext, hg, mname, man, beh, code)
    if not L['cells']:
        return None
    key = '%s/rooms/%s' % (region, mname.lower().replace('map_', ''))
    os.makedirs(os.path.join(out, key), exist_ok=True)
    if tpl == 'gate':
        ow = [w_ for w_ in L['maps'][mname]['warps'] if w_.get('header', '') in man and man[w_['header']].get('matrix') == 0]
        xs, zs = [w_['x'] for w_ in ow] or [0], [w_['z'] for w_ in ow] or [0]
        tpl = GATE_EW if max(xs) - min(xs) > max(zs) - min(zs) else GATE_NS
    tm = json.load(open(os.path.join(out, tpl, 'map.json')))
    fl = tm['floors'][0]
    lo, hi = fl['lo'], fl['hi']
    # HGSS's room rectangle
    c0 = min(c['col'] for c in L['cells'])
    r0 = min(c['row'] for c in L['cells'])
    pts, props = [], []
    for c in L['cells']:
        oz, ox = (c['row'] - r0) * 32, (c['col'] - c0) * 32
        for i in range(1024):
            if c['tex_top'][i] and not c['block'][i]:
                pts.append((ox + i % 32, oz + i // 32))
        attrs, pr, plates = H.land(ext, c['land']) if c.get('land') is not None else ([], [], [])
        for mid, pos, rot in pr:
            props.append((rm_names.get(mid, ''), ox + pos[0] / H.TILE_UNITS + 16.0, oz + pos[2] / H.TILE_UNITS + 16.0, rot[1]))
    if not pts:
        return None
    pk = [p[0] for p in pts]
    pz = [p[1] for p in pts]
    k0, k1, j0, j1 = min(pk), max(pk) + 1, min(pz), max(pz) + 1
    pad = 0.6
    sx = (hi[0] - lo[0] - 2 * pad) / max(1.0, k1 - k0)
    sz = (hi[1] - lo[1] - 2 * pad) / max(1.0, j1 - j0)

    def mp(x, z):           # HGSS room tiles -> the shell's floor (metres)
        return [round(lo[0] + pad + (min(max(x, k0), k1) - k0) * sx, 2), 0.0, round(lo[1] + pad + (min(max(z, j0), j1) - j0) * sz, 2)]
    # the shell: floor 0's model, loose furniture left out unless the room keeps it (Centers, Marts)
    src = os.path.join(out, tm['pieces'][0]['file'])
    if keep_furniture:
        rel = tm['pieces'][0]['file']              # the Let's Go room's own model, already in the assets
    else:
        rel = '%s/shells/%s.glb' % (region, tpl)    # one stripped shell per template, shared
        if not os.path.isfile(os.path.join(out, rel)):
            os.makedirs(os.path.dirname(os.path.join(out, rel)), exist_ok=True)
            strip_glb(src, os.path.join(out, rel), lambda nm: nm.startswith('bm_') and not re.match(KEEP_BM, nm))
    mats = dict(tm['materials'])
    # walk: the shell's own grid; without its furniture, the floor rectangle (0.4 m in from the walls) is open again
    w = tm['walk']
    import base64
    import zlib
    grid = np.frombuffer(zlib.decompress(base64.b64decode(w['walk'])), np.uint8).reshape(w['h'], w['w']).copy()
    hgt = np.frombuffer(zlib.decompress(base64.b64decode(w['height'])), np.float16).reshape(w['h'], w['w']).copy()
    cell = w['cell']

    def gi(x, z):
        return int((z - w['origin'][1]) / cell), int((x - w['origin'][0]) / cell)
    decor = []
    if not keep_furniture:
        a0, b0 = gi(lo[0] + 0.4, lo[1] + 0.4)
        a1, b1 = gi(hi[0] - 0.4, hi[1] - 0.4)
        grid[max(0, a0):a1, max(0, b0):b1] = 1
        n_f = {}
        for name, x, z, rot in props:
            ids = next((ids for pat, ids in FURN if re.search(pat, name)), None)
            if not ids:
                continue
            pid = ids[n_f.get(name, 0) % len(ids)]
            n_f[name] = n_f.get(name, 0) + 1
            pc = kit['pieces'].get(pid)
            if not pc:
                continue
            frel = '%s/kit/%s.glb' % (region, pid)
            dst = os.path.join(out, frel)
            if not os.path.isfile(dst):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy(os.path.join(kit_dir, pc['glb']), dst)
            import glb_read
            for pr_ in glb_read.load(os.path.join(kit_dir, pc['glb'])).values():
                if pr_['mat'] in kit['materials']:
                    mats[pr_['mat']] = kit['materials'][pr_['mat']]
            at = mp(x, z)
            decor.append({'file': frel, 'at': at, 'rot': round(-rot, 1), 'model': pid})
            # its footprint blocks walking
            hx, hz = pc['size'][0] / 2, pc['size'][2] / 2
            if abs(round(rot / 90)) % 2 == 1:
                hx, hz = hz, hx
            a0, b0 = gi(at[0] - hx, at[2] - hz)
            a1, b1 = gi(at[0] + hx, at[2] + hz)
            grid[max(0, a0):a1 + 1, max(0, b0):b1 + 1] = 0
    m = L['maps'][mname]
    texts = C.map_texts(hg, code)
    staff = {p.get('action'): p for p in tm.get('people', []) if p.get('action')}
    people = [] if not keep_furniture else []
    for o in m.get('objects', []):
        lines, tr = C.object_words(o, texts, trainers)
        if tr:
            lines = tr['lines'] or ['...']
        sp = o.get('spriteId', '')
        act = 'heal' if 'NURSE' in sp else 'shop' if ('CLERK' in sp) and 'shop' in staff else None
        story_person = sp in ('SPRITE_GSMAMA', 'SPRITE_DOCTOR') and lines     # Mom, Prof. Elm: people with their lines
        if sp.startswith(C.STORY_SPRITES) and not story_person:
            continue
        if not lines and not act:
            continue
        at = mp(o['x'] - c0 * 32 + 0.5, o['z'] - r0 * 32 + 0.5)
        heading = {0: 180.0, 1: 0.0, 2: -90.0, 3: 90.0}.get(o.get('facingDirection', 1), 0.0)
        if act and act in staff:
            # the shell's own nurse / clerk stays where the shell puts her (behind its counter), with HGSS's words
            pp = dict(staff[act])
            if lines:
                pp['lines'] = lines
            people.append(pp)
            continue
        mdl = None
        look = [('GSMAMA', ['mother']), ('DOCTOR', ['researcher', 'doctor'])] + C.PEOPLE
        for key_, subs in look:
            if key_ in sp:
                mdl = next((ch for s_ in subs for ch in charas if s_ in ch), None)
                if mdl:
                    break
        mdl = o.get('model') or mdl or next((ch for ch in charas if 'man' in ch), charas[0])
        pp = {'pos': at, 'heading': heading, 'model': 'chara/%s.glb' % mdl, 'role': sp.replace('SPRITE_', '').lower(), 'lines': lines}
        if tr:
            pp['role'] = 'trainer'
            pp['trainer'] = {'id': tr['id'], 'name': tr['name'], 'team': tr['team'],
                             'prize': 20 * max(lv for _, lv in tr['team']), 'sight': float(o.get('param0') or 0),
                             'source': o.get('source') or 'pokeheartgold %s object %s' % (code, o.get('id'))}
            pp['champion_only'] = False
            pp['lose'] = tr['lose']
            pp['after'] = tr['after']
        people.append(pp)
    # doors: a warp out of the building = the shell's own front door; stairs / ladders at HGSS's spot in the shell
    # A building with doorways on several sides (gatehouses) uses as many of the shell's own outer doors: HGSS's outdoor
    # warps are grouped by neighbouring tiles and each group takes the shell door nearest its spot (best overall match)
    outs = sorted((d for d in tm['doors'] if d.get('floor', 0) == 0 and str(d.get('dest', '')).startswith(('area', 'forest'))),
                  key=lambda d: (round(d['pos'][2], 1), d['pos'][0]))
    grp = []
    for i, w_ in enumerate(m['warps']):
        dest = w_.get('header', '')
        if not (dest in man and man[dest].get('matrix') == 0):
            continue
        g = next((g for g in grp if any(abs(w_['x'] - a) + abs(w_['z'] - b) <= 1 for a, b in g['t'])), None)
        if g is None:
            grp.append({'t': [(w_['x'], w_['z'])], 'w': [i]})
        else:
            g['t'].append((w_['x'], w_['z']))
            g['w'].append(i)
    for g in grp:
        g['at'] = mp(sum(a for a, _ in g['t']) / len(g['t']) - c0 * 32 + 0.5, sum(b for _, b in g['t']) / len(g['t']) - r0 * 32 + 0.5)
    grp.sort(key=lambda g: (round(g['at'][2], 1), g['at'][0]))
    door_of = {}
    if outs and grp:
        import itertools
        k_ = min(len(outs), len(grp))
        best = min(itertools.permutations(range(len(outs)), k_),
                   key=lambda pm: sum(math.hypot(grp[a]['at'][0] - outs[b]['pos'][0], grp[a]['at'][2] - outs[b]['pos'][2])
                                      for a, b in enumerate(pm)) + 1e-3 * sum(abs(a - b) for a, b in enumerate(pm)))
        for a, g in enumerate(grp):
            d = outs[best[a]] if a < k_ else min(outs, key=lambda d: math.hypot(g['at'][0] - d['pos'][0], g['at'][2] - d['pos'][2]))
            for i in g['w']:
                door_of[i] = d
    doors = []
    for i, w_ in enumerate(m['warps']):
        dest = w_.get('header', '')
        out_door = door_of.get(i)
        if out_door:
            pos = list(out_door['pos'])
            mid = [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2]
            dx, dz = mid[0] - pos[0], mid[1] - pos[2]
            ln = math.hypot(dx, dz) or 1.0
            arr = [round(pos[0] + 1.3 * dx / ln, 2), 0.0, round(pos[2] + 1.3 * dz / ln, 2)]
        else:
            pos = mp(w_['x'] - c0 * 32 + 0.5, w_['z'] - r0 * 32 + 0.5)
            arr = [pos[0], 0.0, round(min(pos[2] + 1.0, hi[1] - 0.6), 2)]
            a_, b_ = gi(pos[0], pos[2])
            grid[max(0, a_ - 2):a_ + 3, max(0, b_ - 2):b_ + 3] = 1
        doors.append({'pos': pos, 'rot': [0.0, 0.0, 0.0], 'floor': 0, 'warp': i, 'hgss_dest': dest,
                      'anchor': w_.get('anchor', 0), 'arrive': arr})
    rmj = {'name': key.split('/')[-1], 'interior': True, 'pieces': [{'file': rel}], 'doors': doors, 'decor': decor,
           'people': people, 'spots': [], 'signs': [], 'instances': {},
           'walk': dict(w, walk=C.b64z(grid), height=C.b64z(hgt)),
           'floors': [{'stem': key.split('/')[-1], 'lo': lo, 'hi': hi, 'wild': []}],
           'light': tm.get('light', {}), 'materials': mats, 'hgss': mname, 'style': 'interior', 'template': tpl}
    return key, rmj


def interior_maps(man):
    """HGSS interiors: maps on their own matrix that aren't dungeons (houses, Centers, Marts, Gyms, labs, gatehouses)."""
    return sorted(n for n, v in man.items() if v.get('matrix') not in (0, None) and not style_of(n)
                  and not re.search(OUTSIDE_RE, n))


# interiors added in Johto part 6 (built after the rest: see main)
PART6_RE = r'(BATTLE_|POKEATHLON|RADIO_TOWER_[2-5]|SAFARI_ZONE_ENTRANCE)'
# not interiors: event-only places (Sinjoh, the Arceus event), the lift and spare Battle Tower / Park rooms, and the outdoor
# maps johto_outskirts.py puts into the world (the Frontier, its Access, the Pokéathlon Dome's grounds, the Safari Zone)
OUTSIDE_RE = (r'(SINJOH|EMBEDDED_TOWER_(KYOGRE|RAYQUAZA)|UNION$|WIFI_(MULTI|SINGLE)|BATTLE_TOWER_(ELEVATOR|PARTNER|UNUSED)|BATTLE_PARK|_BATTLE_TOWER_UNUSED|'
              r'^MAP_BATTLE_FRONTIER$|FRONTIER_ACCESS$|POKEATHLON_DOME$|SAFARI_ZONE_(\d|ENTRANCE_EXTERIOR))')


def main():
    ext, hg, kit_dir, out, region = sys.argv[1:6]
    only = set(a for a in sys.argv[6:] if not a.startswith('--'))
    man = json.load(open(os.path.join(ext, 'MANIFEST.json')))['maps']
    beh = H.behaviours(hg)
    codes = {n: c for n, c in H.map_names(hg).values()}
    spec = C.species_ids(hg)
    trainers = C.hgss_trainers(hg)
    charas = sorted(f[:-4] for f in os.listdir(os.path.join(out, 'chara')) if f.startswith('npc_') and f.endswith('.glb'))
    names = sorted(n for n in man if style_of(n) and (not only or n in only) and n in codes)
    built = {}
    if '--interiors' in sys.argv or os.environ.get('INTERIORS'):
        kit = json.load(open(os.path.join(kit_dir, 'kit', 'index.json')))
        kit['pieces'] = {p['id']: p for p in kit['pieces']}
        rm_names = {}
        for f in os.listdir(os.path.join(ext, 'rooms')):
            rm_names[int(f[:4])] = H.model_name(os.path.join(ext, 'rooms', f))
        house_i = 0
        # Johto part 6's interiors take their turn last, so the house shells handed out in turn to the older houses stay theirs
        for n in sorted(interior_maps(man), key=lambda n: (bool(re.search(PART6_RE, n)), n)):
            if (only and n not in only) or n not in codes or re.search(r'GYM', n):
                continue                     # Gyms: the Kanto gym copies until HGSS's walkways / puzzles are rebuilt
            tpl = next(t for pat, t in TEMPLATE if re.search(pat, n))
            if re.search(r'RADIO_TOWER_ELEVATOR', n):    # left out (WARP_FIX), but keeps its turn of the house shells
                house_i += 1
                continue
            keep = tpl in ('t003pc01', 't003fs01', 'gate')
            if tpl == 't001r01' and not re.search(r'PLAYER_HOUSE', n):
                tpl = HOUSE_SHELLS[house_i % len(HOUSE_SHELLS)]
                house_i += 1
            r = build_shell_room(ext, hg, kit_dir, out, region, n, man, beh, codes, trainers, charas, kit, rm_names, tpl, keep)
            if r:
                built[n] = r
                print(n, 'interior', r[1]['template'], len(r[1]['decor']), 'furniture', len(r[1]['people']), 'people')
    lx = os.environ.get('LINK_EXT')
    if lx:
        lman = json.load(open(os.path.join(lx, 'MANIFEST.json')))['maps']
        lkit = json.load(open(os.path.join(kit_dir, 'kit', 'index.json')))
        lkit['pieces'] = {p['id']: p for p in lkit['pieces']}
        lrm = {int(f[:4]): H.model_name(os.path.join(lx, 'rooms', f)) for f in os.listdir(os.path.join(lx, 'rooms'))}
        for i, n in enumerate(LINK_MAPS):
            if (only and n not in only) or n not in lman or n not in codes:
                continue
            if style_of(n):
                r = build(lx, hg, kit_dir, out, region, n, lman, beh, codes, spec, trainers, charas)
            else:
                tpl = HOUSE_SHELLS[(i + 3) % len(HOUSE_SHELLS)]
                r = build_shell_room(lx, hg, kit_dir, out, region, n, lman, beh, codes, trainers, charas, lkit, lrm, tpl, False)
            if r:
                built[n] = r
                print(n, 'link', len(r[1]['doors']), 'warps', len(r[1]['people']), 'people')
    for n in names:
        r = build(ext, hg, kit_dir, out, region, n, man, beh, codes, spec, trainers, charas)
        if r:
            built[n] = r
            print(n, style_of(n), len(r[1]['doors']), 'warps', len(r[1]['people']), 'people',
                  len(r[1]['floors'][0]['wild']), 'wild species')
    finish(built, out, region)


def finish(built, out, region):
    """Doors between two built maps (to = the arrival beside the destination's warp, HGSS's anchor), each map.json written,
    and <region>/rooms/built.json (the rooms' keys, songs and their exits to the outdoor maps) for compose_region."""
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
    json.dump({n: {'key': key, 'song': SONG.get(built[n][1]['style']) or SONG_ROOM.get(built[n][1].get('template'), 'lge_masara'),
                   'exits': exits.get(n, [])} for n, (key, _) in built.items()},
              open(os.path.join(out, region, 'rooms', 'built.json'), 'w'), indent=1)
    print(len(built), 'maps built')


if __name__ == '__main__':
    main()
