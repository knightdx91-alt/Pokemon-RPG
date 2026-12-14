"""The land link between Johto and Kanto, as in HGSS: Routes 27, 26 and 28, Tohjo Falls and the Pokémon League Reception
Gate.

  python3 tools/kit/land_link.py layout <johto layout.json> <link layout.json> <out layout.json>
  python3 tools/kit/land_link.py rooms <assets (pk/v1)> <kit dir>

Steps (Johto's own build, with the link):
  1. hgss_layout.py "<HGSS kanto extraction>" <pokeheartgold> link.json MAP_ROUTE_26 MAP_ROUTE_27 MAP_ROUTE_28
  2. land_link.py layout johto_all.json link.json johto_link.json
  3. LINK_EXT="<HGSS kanto extraction>" INTERIORS=1 hgss_rooms.py "<HGSS johto extraction>" ... johto
     (Tohjo Falls, its hidden room and the routes' four houses come from the Kanto extraction: LINK_MAPS)
  4. compose_region.py johto_link.json <kit> <assets> johto
  5. land_link.py rooms <assets> <kit>          (after magnet_train.py; safe to run again)

HGSS's reception gate is one hall with Route 26 to the south, Route 28 to the west, Route 22 to the east and Victory Road
to the north. Our Kanto already has that hall: Let's Go's League gate (room r022g01: Route 22 south, Route 23 / Victory
Road north). So the gate IS that room: its west wall gets two doors (OURS: Let's Go's gatehouse door), the north one out to
Route 28, the south one out to Route 26, both into Johto (pk_field door `region`); Johto's two gate fronts (HGSS's kn_gate
on Route 26 and its west wing on Route 28, compose_region RULES: Let's Go's League gate front) lead into it. The region
switch happens in the hall, as the Magnet Train's does in its stations. OURS: which wall the Johto doors are on and where.
"""
import json
import math
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glb_read  # noqa: E402

GATE = 'MAP_ROUTE_22_POKEMON_LEAGUE_RECEPTION_GATE'
ROOM = 'r022g01'                          # Let's Go's League gate (Kanto)
# the hall's west wall (inner face x 1.0), between its statues; arrival one step in, facing east
WEST = {'MAP_ROUTE_28': (4.75, 'door_w28'), 'MAP_ROUTE_26': (7.25, 'door_w26')}
WALL_X, DOOR_X, ARRIVE_X = 1.0, 1.35, 2.5
DOOR_GLB = 'kit/door_road022_door01.glb'
WING = 308                                # HGSS Route 28's unnamed model: the gate's west wing (not in the extraction)


def layout(jp, lp, outp):
    j = json.load(open(jp))
    k = json.load(open(lp))
    have = {(c['col'], c['row']) for c in k['cells'] if not c['map'].startswith('MAP_ROUTE_22')}
    cells = [c for c in j['cells'] if (c['col'], c['row']) not in have]
    for c in k['cells']:
        if c['map'].startswith('MAP_ROUTE_22'):
            continue                       # Route 22 is Kanto's own (Let's Go)
        for b in c['buildings']:
            if b['model'] == WING and not b['name']:
                b['name'], b['size'] = 'kn_gate_w', [9.38, 4.19, 6.94]
        cells.append(c)
    maps = dict(j['maps'])
    for n, m in k['maps'].items():
        if not n.startswith('MAP_ROUTE_22'):
            maps[n] = m
    links = {GATE: {}}
    for n, (z, _) in WEST.items():
        links[GATE][n] = {'room': ROOM, 'region': 'world', 'to': [ARRIVE_X, 0.0, z],
                           'face': round(math.pi / 2, 4)}
    json.dump(dict(j, cells=cells, maps=maps, links=links), open(outp, 'w'), separators=(',', ':'))
    print(len(cells), 'cells,', len(maps), 'maps ->', outp)


def rooms(out, kit):
    """The hall's west doors, out to the Johto fronts compose_region placed (their chunk doors carry `link`)."""
    fronts = {}
    jidx = json.load(open(os.path.join(out, 'johto', 'index.json')))
    for cid in jidx['chunks']:
        c = json.load(open(os.path.join(out, 'johto', cid, 'chunk.json')))
        for d in c['doors']:
            if d.get('link') in WEST and d.get('dest') == ROOM:
                fronts[d['link']] = d
    missing = [n for n in WEST if n not in fronts]
    if missing:
        sys.exit('no Johto gate front for %s: run compose_region with the link layout first' % missing)
    mp = os.path.join(out, ROOM, 'map.json')
    m = json.load(open(mp))
    m['doors'] = [d for d in m['doors'] if not d.get('link')]
    m['decor'] = [d for d in m.get('decor', []) if not d.get('link')]
    kmats = json.load(open(os.path.join(kit, 'kit', 'index.json')))['materials']
    for pr in glb_read.load(os.path.join(kit, DOOR_GLB)).values():
        if pr['mat'] in kmats:
            m.setdefault('materials', {})[pr['mat']] = kmats[pr['mat']]
    rel = '%s/door_west.glb' % ROOM
    shutil.copy(os.path.join(kit, DOOR_GLB), os.path.join(out, rel))
    for n, (z, tag) in WEST.items():
        f = fronts[n]
        a = math.radians(f['rot'][1])
        to = [round(f['pos'][0] + 1.3 * math.sin(a), 2), 0.0, round(f['pos'][2] + 1.3 * math.cos(a), 2)]
        m['doors'].append({'pos': [DOOR_X, 0.0, z], 'rot': [0.0, 0.0, 0.0], 'floor': 0, 'dest': 'area_johto', 'region': 'johto',
                           'to': to, 'to_rot': f['rot'], 'side': True, 'link': n})
        m['decor'].append({'file': rel, 'at': [WALL_X + 0.05, 0.0, z], 'rot': 90.0, 'model': tag, 'link': n})
    json.dump(m, open(mp, 'w'), separators=(',', ':'))
    print('League gate: west doors to', ', '.join('%s %s' % (n, fronts[n]['pos']) for n in WEST))


if __name__ == '__main__':
    if sys.argv[1] == 'layout':
        layout(*sys.argv[2:5])
    elif sys.argv[1] == 'rooms':
        rooms(*sys.argv[2:4])
