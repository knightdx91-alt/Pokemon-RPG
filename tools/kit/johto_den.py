"""Johto part 4 patch: rebuilds one built dungeon floor in place (hgss_rooms.build) keeping its doors, light and song,
e.g. Dragon's Den after water_islands() learnt to raise the shrine's island (its door stood in open water).

  python3 tools/kit/johto_den.py <pk/v1> <HGSS johto extraction> <pokeheartgold> <kit dir> [MAP_DRAGONS_DEN ...]

The floor's ground pieces, walk grid, decor, items, people and wild tables are written again; doors (which other rooms'
arrivals point at) are kept from the built map.json.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import compose_region as C  # noqa: E402
import hgss_layout as H  # noqa: E402
import hgss_rooms as HR  # noqa: E402


def main():
    assets, ext, hg, kit_dir = sys.argv[1:5]
    maps = sys.argv[5:] or ['MAP_DRAGONS_DEN']
    man = json.load(open(os.path.join(ext, 'MANIFEST.json')))['maps']
    beh = H.behaviours(hg)
    codes = {n: c for n, c in H.map_names(hg).values()}
    spec = C.species_ids(hg)
    trainers = C.hgss_trainers(hg)
    charas = sorted(f[:-4] for f in os.listdir(os.path.join(assets, 'chara')) if f.startswith('npc_') and f.endswith('.glb'))
    built = json.load(open(os.path.join(assets, 'johto', 'rooms', 'built.json')))
    for mname in maps:
        key, rm = HR.build(ext, hg, kit_dir, assets, 'johto', mname, man, beh, codes, spec, trainers, charas)
        assert key == built[mname]['key'], key
        p = os.path.join(assets, key, 'map.json')
        old = json.load(open(p))
        rm['doors'] = old['doors']
        rm['light'] = old.get('light', {})
        json.dump(rm, open(p, 'w'), separators=(',', ':'))
        print(mname, 'rebuilt:', len(rm['decor']), 'decor,', len(rm['people']), 'people')


if __name__ == '__main__':
    main()
