"""Johto part 3 as a patch on a built Johto (no rebuild): HGSS's time-of-day land tables, Surf tables and Rock Smash
tables (tools/kit/hgss_wild.py) added to every outdoor chunk and dungeon floor in <pk/v1>/johto.

  python3 tools/kit/johto_wild.py <pk/v1> <layout.json> <HGSS johto extraction> <pokeheartgold>

An outdoor chunk "<map>_<col>_<row>" takes its HGSS map's tables (`wild_time` only where it already had a land table,
i.e. tall grass); a dungeon floor (hgss_rooms) its map's. Writes only files it changes. Safe to run again.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import hgss_wild as W  # noqa: E402


def apply(d, t, land_ok=True):
    for k in ('wild_time', 'surf', 'smash_wild'):
        d.pop(k, None)
    for k, v in t.items():
        if k == 'wild_time' and not land_ok:
            continue
        d[k] = v


def main():
    assets, lp, ext, hg = sys.argv[1:5]
    import compose_region as C
    import hgss_layout as H
    spec = C.species_ids(hg)
    enc = W.encounters(hg)
    names = {n: c for n, c in H.map_names(hg).values()}
    L = json.load(open(lp))
    jd = os.path.join(assets, 'johto')
    n_ch = n_fl = 0
    for cell in L['cells']:
        mname = cell['map']
        cid = '%s_%d_%d' % (mname.lower().replace('map_', '').replace('everywhere', 'edge'), cell['col'], cell['row'])
        p = os.path.join(jd, cid, 'chunk.json')
        if not os.path.isfile(p):
            continue
        ch = json.load(open(p))
        orig = json.dumps(ch, sort_keys=True)
        t = W.tables(enc.get(names.get(mname, '')) or L['maps'].get(mname, {}).get('wild'), spec)   # Safari: the layout's own
        apply(ch, t, land_ok=bool(ch.get('wild')))
        if json.dumps(ch, sort_keys=True) != orig:
            json.dump(ch, open(p, 'w'), separators=(',', ':'))
            n_ch += 1
    built = json.load(open(os.path.join(jd, 'rooms', 'built.json')))
    for mname, b in built.items():
        p = os.path.join(assets, b['key'], 'map.json')
        if not os.path.isfile(p):
            continue
        rm = json.load(open(p))
        if not rm.get('floors') or rm.get('style') not in ('cave', 'dark', 'tower', 'forest', 'mountain'):
            continue
        orig = json.dumps(rm, sort_keys=True)
        t = W.tables(enc.get(names.get(mname, '')), spec)
        for f in rm['floors']:
            apply(f, t, land_ok=bool(f.get('wild')))
        if json.dumps(rm, sort_keys=True) != orig:
            json.dump(rm, open(p, 'w'), separators=(',', ':'))
            n_fl += 1
    print('wild tables: %d chunks, %d dungeon maps changed' % (n_ch, n_fl))


if __name__ == '__main__':
    main()
