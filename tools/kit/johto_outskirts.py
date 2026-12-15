"""Johto part 6: HGSS's outdoor places that sit on their own map matrices (reached in HGSS through a gatehouse), placed
into Johto's one world as ordinary cells, so compose_region builds them like any town (ground, buildings, doors, people).

  python3 tools/kit/johto_outskirts.py "<HGSS johto extraction>" <pokeheartgold> <in layout.json> <out layout.json>

Run after land_link.py layout (its output is the input here); then hgss_rooms / compose_region build from the output.

  Battle Frontier (3 x 3) + Frontier Access (1 x 2)  west of Route 40, the Frontier north of the Access (HGSS's
                                                     geography: Route 40's gatehouse leads west into the Access)
  Pokéathlon Dome grounds (2 x 2)                    north of Routes 38 / 39, away from the towns (reached only through
                                                     the Route 35 / National Park gatehouse, as in HGSS)
  Safari Zone (5 x 4)                                north-west, above the Frontier (its gate is on Route 48, to the
                                                     west; reached through the gate's entrance hall). HGSS's entrance map
                                                     is a border ring round six empty slots that the game fills with the
                                                     area blocks you arrange; here the six slots hold areas 01-06 for good
                                                     (SAFARI_SLOTS), joined as one piece of land (no warps between them).

The Embedded Tower (Route 47): HGSS's one door tile opens on Groudon's, Kyogre's or Rayquaza's chamber by event; only
HeartGold's (Groudon's) is kept (OFF_WARPS). Sinjoh Ruins (reached only by the Arceus event) are left out.

All of it stays inside the grid's old bounds (columns 1-29, rows 0-15, filler neighbours included): a bigger grid moves
the region-wide ground noise and re-draws all of Johto's ground.

Where each sits on the grid is OURS (free spots of matrix 0, near where HGSS puts its gatehouse). A cell placed here
replaces any filler cell (MAP_EVERYWHERE) at that spot.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hgss_layout as H  # noqa: E402
import hgss_rooms as HR  # noqa: E402

# map -> (grid column, grid row) of the map's own matrix cell (0, 0)
PLACE = {
    'MAP_BATTLE_FRONTIER': (4, 4),
    'MAP_BATTLE_FRONTIER_FRONTIER_ACCESS': (5, 7),
    'MAP_POKEATHLON_DOME': (8, 1),
    'MAP_SAFARI_ZONE_ENTRANCE_EXTERIOR': (2, 0),
}
# the Safari entrance's six inner slots (its matrix column, row) -> the area standing there (OURS: HGSS lets you choose)
SAFARI_SLOTS = {(1, 1): 'MAP_SAFARI_ZONE_01', (2, 1): 'MAP_SAFARI_ZONE_02', (3, 1): 'MAP_SAFARI_ZONE_03',
                (1, 2): 'MAP_SAFARI_ZONE_04', (2, 2): 'MAP_SAFARI_ZONE_05', (3, 2): 'MAP_SAFARI_ZONE_06'}
# warps HGSS chooses between by event on one tile: only HeartGold's stays (OURS); the rest are switched off (4095 = HGSS's
# "no fixed destination", skipped by compose_region)
OFF_WARPS = {'MAP_ROUTE_47': ('MAP_EMBEDDED_TOWER_KYOGRE_ROOM', 'MAP_EMBEDDED_TOWER_RAYQUAZA_ROOM')}
# buildings whose models aren't in the extraction (no name): named by what stands there (matched to its doorway by
# position), so compose_region's RULES give each a Let's Go building. The Frontier's halls and the Dome are big special
# buildings (RULES: the lab, for now); the Access's Center / Mart swap HGSS's usual poly 39 / 40.
NAMES = {('MAP_BATTLE_FRONTIER', 262): 'bf_tower_center', ('MAP_BATTLE_FRONTIER', 264): 'bf_hall_center',
         ('MAP_BATTLE_FRONTIER', 265): 'bf_factory_center', ('MAP_BATTLE_FRONTIER', 263): 'bf_castle_center',
         ('MAP_BATTLE_FRONTIER', 266): 'bf_arcade_center',
         ('MAP_BATTLE_FRONTIER_FRONTIER_ACCESS', 40): 'ba_pc', ('MAP_BATTLE_FRONTIER_FRONTIER_ACCESS', 39): 'ba_fs',
         ('MAP_BATTLE_FRONTIER_FRONTIER_ACCESS', 272): 'ba_h01', ('MAP_POKEATHLON_DOME', 179): 'pa_dome_center'}


def main():
    ext, hg, inp, outp = sys.argv[1:5]
    lay = json.load(open(inp))
    man = json.load(open(os.path.join(ext, 'MANIFEST.json')))['maps']
    beh = H.behaviours(hg)
    codes = {n: (c, hid) for hid, (n, c) in H.map_names(hg).items()}
    enc = {e['map']: e for e in json.load(open(os.path.join(hg, 'files/fielddata/encountdata/gs_enc_data.json')))['encounters']}
    new, maps = [], {}

    def add_map(mname, col, row):
        """Read a map's events and move them from its own matrix's frame to the world tiles of its new spot."""
        if mname not in maps:
            code, hid = codes[mname]
            m = maps[mname] = H.read_map(hg, mname, code, hid, enc)
            for k in ('warps', 'objects', 'bgs', 'coords'):
                for e in m.get(k, []):
                    if 'x' in e and 'z' in e:
                        e['x'] += col * 32
                        e['z'] += row * 32

    for mname, (c0, r0) in PLACE.items():
        info = man[mname]
        w, h, alt, land = HR.matrix_n(hg, info['matrix'])
        want = set(info['cells'])
        add_map(mname, c0, r0)
        for i in range(w * h):
            col, row = i % w, i // w
            if mname == 'MAP_SAFARI_ZONE_ENTRANCE_EXTERIOR' and (col, row) in SAFARI_SLOTS:
                area = SAFARI_SLOTS[(col, row)]
                ai = man[area]
                aw, ah, aalt, aland = HR.matrix_n(hg, ai['matrix'])
                lid = next(x for x in aland if x in set(ai['cells']))
                new.append(H.read_cell(ext, lid, c0 + col, r0 + row, area, aalt[0], beh, ai.get('texset')))
                add_map(area, c0 + col, r0 + row)
                continue
            if land[i] not in want:
                continue
            new.append(H.read_cell(ext, land[i], c0 + col, r0 + row, mname, alt[i], beh, info.get('texset')))
    for c in new:
        for b in c['buildings']:
            b['name'] = NAMES.get((c['map'], b['model']), b['name'])
    # the Safari areas' wild tables (HGSS keeps them apart from gs_enc_data: files/arc/safari_enc.json, in safari.h's area
    # order: SAFARI_ZONE_01 = Plains ... 06 = Wetland)
    saf = json.load(open(os.path.join(hg, 'files/arc/safari_enc.json')))['encounters']
    for mname in maps:
        if mname.startswith('MAP_SAFARI_ZONE_') and mname[-2:].isdigit():
            e = saf[int(mname[-2:]) - 1]
            maps[mname]['wild'] = {k: e[k] for k in ('land', 'surf') if e.get(k, {}).get('mons')}
    # the Safari Zone's exterior door goes back wherever you came from in HGSS (4095): here, the entrance hall's warp 1
    for w in maps['MAP_SAFARI_ZONE_ENTRANCE_EXTERIOR']['warps']:
        if w.get('header') == 4095:
            w['header'], w['anchor'] = 'MAP_SAFARI_ZONE_ENTRANCE_INTERIOR', 1
    for mname, dests in OFF_WARPS.items():
        for w in lay['maps'].get(mname, {}).get('warps', []):
            if w.get('header') in dests:
                w['header'] = 4095
    taken = {(c['col'], c['row']) for c in new}
    clash = [c['map'] for c in lay['cells'] if (c['col'], c['row']) in taken and c['map'] != 'MAP_EVERYWHERE']
    if clash:
        sys.exit('outskirts would cover %s' % sorted(set(clash)))
    cells = [c for c in lay['cells'] if (c['col'], c['row']) not in taken] + new
    json.dump(dict(lay, cells=cells, maps=dict(lay['maps'], **maps)), open(outp, 'w'), separators=(',', ':'))
    for c in new:
        print(' ', c['map'], (c['col'], c['row']), 'land', c['land'], 'buildings', [b['name'] for b in c['buildings']])
    print(len(new), 'cells,', len(maps), 'maps ->', outp)


if __name__ == '__main__':
    main()
