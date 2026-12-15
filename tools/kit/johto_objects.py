"""Johto part 2 as a patch on a built Johto (no rebuild): HGSS's item balls, hidden items, Cut trees, Strength boulders and
Rock Smash rocks (tools/kit/field_objects.py) added to every outdoor chunk and dungeon floor already in <pk/v1>/johto.

  python3 tools/kit/johto_objects.py <pk/v1> <layout.json> <HGSS johto extraction> <pokeheartgold> <kit dir>

Places: an outdoor chunk "<map>_<col>_<row>" takes the objects of its HGSS cell, world x = HGSS x - col * 32 + the
chunk's bounds x (compose_region's tpos); a dungeon floor (hgss_rooms) takes its map's objects, world x = HGSS x - its
matrix's first column * 32 + the floor's lo x. Heights from each place's own walk grid. Interiors (houses, Centers ...)
are left out: their HGSS room is drawn onto a Let's Go shell, so HGSS tiles don't map straight (HGSS has a few hidden
items there). Safe to run again: it first takes out what it added before (`fo` marks). compose_region / hgss_rooms place
the same objects on a full rebuild.
"""
import base64
import json
import os
import sys
import zlib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import field_objects as FO  # noqa: E402

CELL = 32


def walk_height(w):
    return np.frombuffer(zlib.decompress(base64.b64decode(w['height'])), np.float16).reshape(w['h'], w['w'])


def height_fn(w):
    if not w:
        return lambda x, z: 0.0
    hg = walk_height(w)
    ox, oz, c = w['origin'][0], w['origin'][1], w['cell']

    def h(x, z):
        j, k = int((z - oz) / c), int((x - ox) / c)
        if 0 <= j < hg.shape[0] and 0 <= k < hg.shape[1] and np.isfinite(hg[j, k]):
            return float(hg[j, k])
        return 0.0
    return h


def strip(d):
    """Take out what an earlier run put in."""
    if 'decor' in d:
        d['decor'] = [x for x in d['decor'] if '/shared/cut_tree.glb' not in str(x.get('file', ''))]
    if 'rocks' in d:
        d['rocks'] = [x for x in d['rocks'] if '/shared/kairiki_rock.glb' not in str(x.get('model', ''))]
    for k in ('items', 'smash'):
        d.pop(k, None)


def save(p, d, orig):
    """Write only what changed (the rest keeps its bytes, so a release carries just these files)."""
    if d != orig:
        json.dump(d, open(p, 'w'), separators=(',', ':'))


def add(d, objects, bgs, tile_ok, tpos, mats, skipped):
    strip(d)
    n = FO.place(objects, bgs, tile_ok, tpos, height_fn(d.get('walk')), 'johto', d, skipped)
    if n:
        d.setdefault('materials', {}).update(mats)
    for k in ('items', 'smash'):
        if k in d and not d[k]:
            d.pop(k)
    return n


def main():
    assets, lp, ext, hg, kit = sys.argv[1:6]
    sys.path.insert(0, os.path.dirname(HERE))
    import hgss_rooms as HR
    import hgss_layout as H
    L = json.load(open(lp))
    mats = FO.shared(assets, 'johto', os.path.join(kit, 'item_ball.glb'))
    jd = os.path.join(assets, 'johto')
    skipped, counts = [], {}
    # outdoor chunks
    for cell in L['cells']:
        mname = cell['map']
        cid = '%s_%d_%d' % (mname.lower().replace('map_', '').replace('everywhere', 'edge'), cell['col'], cell['row'])
        p = os.path.join(jd, cid, 'chunk.json')
        m = L['maps'].get(mname)
        if not os.path.isfile(p) or not m:
            continue
        ch = json.load(open(p))
        orig = json.loads(json.dumps(ch))
        bx, bz = ch['bounds'][0], ch['bounds'][1]
        c0, r0 = cell['col'] * CELL, cell['row'] * CELL

        def tile_ok(x, z, c0=c0, r0=r0):
            return (x - c0, z - r0) if (c0 <= x < c0 + CELL and r0 <= z < r0 + CELL) else None

        n = add(ch, m.get('objects', []), m.get('bgs', []), tile_ok, lambda gx, gz, bx=bx, bz=bz: (gx + bx, gz + bz),
                mats, skipped)
        save(p, ch, orig)
        if n:
            counts[cid] = n
    # dungeon floors
    man = json.load(open(os.path.join(ext, 'MANIFEST.json')))['maps']
    built = json.load(open(os.path.join(jd, 'rooms', 'built.json')))
    names = {n: c for n, c in H.map_names(hg).values()}      # MAP_... -> HGSS code (R29, D18R0101 ...)
    codes = {}
    for f in os.listdir(os.path.join(hg, 'files/fielddata/eventdata/zone_event')):
        if f.endswith('.json') and '_' in f:
            codes[f.split('_', 1)[1][:-5]] = f
    for mname, b in built.items():
        p = os.path.join(assets, b['key'], 'map.json')
        if not os.path.isfile(p) or mname not in man:
            continue
        rm = json.load(open(p))
        orig = json.loads(json.dumps(rm))
        if rm.get('style') not in ('cave', 'dark', 'tower', 'forest', 'mountain'):
            continue                              # interiors: drawn on a Let's Go shell (see the docstring)
        info = man[mname]
        w, h, alt, land = HR.matrix_n(hg, info['matrix'])
        want = set(info['cells'])
        cols = [i % w for i in range(w * h) if land[i] in want]
        rows = [i // w for i in range(w * h) if land[i] in want]
        if not cols:
            continue
        c0, r0 = min(cols) * CELL, min(rows) * CELL
        W, H = (max(cols) + 1) * CELL - c0, (max(rows) + 1) * CELL - r0
        lo = rm['floors'][0]['lo']
        f = codes.get(names.get(mname, ''))
        if not f:
            continue
        ev = json.load(open(os.path.join(hg, 'files/fielddata/eventdata/zone_event', f)))

        def tile_ok(x, z, c0=c0, r0=r0, W=W, H=H):
            return (x - c0, z - r0) if (0 <= x - c0 < W and 0 <= z - r0 < H) else None

        n = add(rm, ev.get('objects', []), ev.get('bgs', []), tile_ok,
                lambda gx, gz, lo=lo: (gx + lo[0], gz + lo[1]), mats, skipped)
        save(p, rm, orig)
        if n:
            counts[b['key']] = n
    tot = sum(counts.values())
    print('placed %d field objects in %d places' % (tot, len(counts)))
    print('left out (no such item in the game): %s' % ', '.join(sorted(set(skipped))))
    rep = os.path.join(jd, 'report.json')
    if os.path.isfile(rep):
        r = json.load(open(rep))
        r['field_objects'] = counts
        r['items_left_out'] = sorted(set(skipped))
        json.dump(r, open(rep, 'w'), indent=1)


if __name__ == '__main__':
    main()
