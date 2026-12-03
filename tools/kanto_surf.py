#!/usr/bin/env python3
"""Surf encounters for the open-world Kanto: FireRed's water tables (pokefirered wild_encounters.json `water_mons`,
slots 60 30 5 4 1 %) added to world_layout.json and caves.json.

- routes[<road>].surf          the route's own water table (Routes 4, 6, 10-13, 22-25)
- surf_towns[<town>]           {at [x, z] = the middle of the town's doors, wild} for the towns with water
- surf_sea                     Route 21's table: the open sea (Routes 19-21 have no route of their own in Let's Go's
                               layout: they are sea), used wherever no route or town is near

Run after tools/lge_kanto_towns.py + tools/world_tiles.py (they rewrite world_layout.json).
Usage: python3 tools/kanto_surf.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from lge_kanto_towns import map_wild, STYLE      # noqa: E402

ROOT = os.path.join(HERE, '..')
WL = os.path.join(ROOT, 'game/assets/sv/world_layout.json')
TOWN_MAP = {'town001': 'MAP_PALLET_TOWN', 'town002': 'MAP_VIRIDIAN_CITY', 'town004': 'MAP_CERULEAN_CITY',
            'town006': 'MAP_VERMILION_CITY', 'town007': 'MAP_CELADON_CITY', 'town008': 'MAP_FUCHSIA_CITY',
            'town009': 'MAP_CINNABAR_ISLAND'}


def main():
    W = json.load(open(WL))
    n = 0
    for key, r in W['routes'].items():
        if key.startswith('road'):
            t = map_wild('MAP_ROUTE%d' % int(key[4:7]), 'water_mons')
            if t:
                r['surf'] = t
                n += 1
    doors = {}
    for h in W['houses']:
        if 'door' in h:
            doors.setdefault(h['town'], []).append(h['door'])
    W['surf_towns'] = {}
    for town, mp in TOWN_MAP.items():
        ds = doors.get(town)
        t = map_wild(mp, 'water_mons')
        if ds and t:
            W['surf_towns'][town] = {"name": STYLE[town][0], "wild": t,
                                     "at": [round(sum(d[0] for d in ds) / len(ds), 1), round(sum(d[1] for d in ds) / len(ds), 1)]}
    W['surf_sea'] = map_wild('MAP_ROUTE21_NORTH', 'water_mons')
    json.dump(W, open(WL, 'w'), ensure_ascii=False, separators=(',', ':'))
    print('surf tables: %d routes, %d towns, the sea (%d species)' % (n, len(W['surf_towns']), len(W['surf_sea'])))


if __name__ == '__main__':
    main()
