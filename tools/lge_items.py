#!/usr/bin/env python3
"""Let's Go's items on the ground, for the Pokémon app's Kanto (world chunks + rooms).

    python3 tools/lge_items.py <Let's Go romfs> <assets (pk/v1)>

Run after tools/lge_field.py, lge_people.py and lge_events.py (it adds to story.json "items"). Safe to run again: it
replaces the "items" it wrote before (ids "kanto:...").

Where (read off the data, 15 Dec 2026): placement.gfpak, each zone's section 13 = item spots {0 object {0 transform},
1 model hash (0x68c3754f4bf8081a on 278 spots = a visible Poké Ball; empty on the other 138 = hidden), 6 = 8 item hashes
(u64, FNV-1a 64 with Game Freak's basis; the empty hash pads the list), 7 = 8 counts, 8 / 9 = how often a hidden spot
has something (1 / 2, a percentage)}. Item hash -> item number: bin/pokelib/item/item_hash_to_index.dat (u32 count, then
{u64 hash, u32 index, u32 0}), names from common/itemname.

Ours: a hidden spot listing several items (Let's Go's random sparkle spots that come back) gives one of them, picked by
the spot (the same every time), once; the chance fields aren't used. Items the game has (game/data/sv/items.json, by name)
use its numbers; the rest (berries, candies, lures, fossils ...) are added to story.json "items" as Let's Go's number +
20000 with Let's Go's own name and description. TMs are left out (no TM system), as in Johto.
"""
import base64
import glob
import hashlib
import json
import zlib
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'kit'))
import lge_field                     # noqa: E402
from lge_kanto_towns import read_text, transform       # noqa: E402
from lge_people import places        # noqa: E402
import field_objects as F            # noqa: E402

EMPTY = 0xCBF29CE484222645
BALL = 'sevii/shared/item_ball.glb'     # Let's Go's own ball object (field_objects.py), already in every install


def pocket(name):
    if 'Berry' in name:
        return 'Berries'
    if re.search(r'Fossil|Amber|Pearl|Nugget|Star Piece|Stardust|Heart Scale|Wing|Mushroom|Bottle Cap', name):
        return 'Treasures'
    return 'Other Items'


def world_grids(out):
    """[(chunk json path, grid origin, cell, w, h, walk bytes)] for every world chunk (an item may lie in a neighbouring
    piece of its zone: Route 12's zone runs over several)."""
    gs = []
    for f in sorted(glob.glob(os.path.join(out, 'world', '*', 'chunk.json'))):
        w = json.load(open(f)).get('walk')
        if isinstance(w, dict) and 'walk' in w:
            gs.append((os.path.relpath(f, out), w['origin'], w['cell'], w['w'], w['h'],
                       zlib.decompress(base64.b64decode(w['walk']))))
    return gs


def home_chunk(gs, x, z, default):
    best = None
    for rel, o, c, W, H, wb in gs:
        i, j = int((x - o[0]) // c), int((z - o[1]) // c)
        if 0 <= i < W and 0 <= j < H:
            v = wb[j * W + i]
            score = 0 if v in (1, 3, 4) else 1
            if best is None or score < best[0]:
                best = (score, rel)
    return best[1] if best else default


def main():
    romfs, out = sys.argv[1], sys.argv[2]
    com = os.path.join(romfs, 'bin/message/English/common/')
    names = [t for _, t in read_text(com + 'itemname.dat', com + 'itemname.tbl')]
    info = [t for _, t in read_text(com + 'iteminfo.dat', com + 'iteminfo.tbl')]
    b = open(os.path.join(romfs, 'bin/pokelib/item/item_hash_to_index.dat'), 'rb').read()
    by_hash = {}
    for i in range(struct.unpack_from('<I', b, 0)[0]):
        h, ix = struct.unpack_from('<QI', b, 4 + 16 * i)
        by_hash[h] = ix
    ids = F.item_ids()
    sp = os.path.join(out, 'story.json')
    story = json.load(open(sp))
    extra = story.setdefault('items', {})
    lay = lge_field.layout()
    zt = lge_field.zone_table(romfs)
    done, left, total = set(), {}, {'ball': 0, 'hidden': 0}
    files = {}
    gs = world_grids(out)

    def file(rel):
        if rel not in files:
            d = json.load(open(os.path.join(out, rel)))
            d['items'] = [it for it in d.get('items', []) if not str(it.get('id', '')).startswith('kanto:')]
            files[rel] = d
        return files[rel]
    for zone, zpath, rel in places(out):
        z = zt.get(zpath)
        dst = os.path.join(out, rel)
        if z is None or not os.path.isfile(dst) or zpath in done:
            continue
        done.add(zpath)
        try:
            spots = z.vec_table(13)
        except Exception:
            continue
        if not spots:
            continue
        area = zpath.split('/')[3]
        ox, oz = lay.get(area, [0, 0]) if rel.startswith('world/') else (0, 0)
        file(rel)
        for n, e in enumerate(spots):
            t = e.table(0)
            p6, p7 = t._ind(6), t._ind(7)
            k = struct.unpack_from('<I', t.b, p6)[0]
            pool = []
            for j in range(k):
                h = struct.unpack_from('<Q', t.b, p6 + 4 + 8 * j)[0]
                c = struct.unpack_from('<I', t.b, p7 + 4 + 4 * j)[0] if p7 is not None else 1
                if h != EMPTY and h in by_hash:
                    pool.append((by_hash[h], max(1, c)))
            if not pool:
                continue
            hidden = t.scalar(1, 'Q') in (0, EMPTY)
            sid = 'kanto:%s:%d' % (zone, n)
            pick = pool[int(hashlib.md5(sid.encode()).hexdigest(), 16) % len(pool)] if len(pool) > 1 else pool[0]
            ix, cnt = pick
            nm = names[ix] if ix < len(names) else ''
            if not nm or nm.startswith('TM') or nm.startswith('HM'):
                left[nm or str(ix)] = left.get(nm or str(ix), 0) + 1
                continue
            key = re.sub(r'[^a-z0-9]', '', nm.lower().replace('é', 'e'))
            item = ids.get(F.ALIAS.get(key, key))
            if item is None:
                item = 20000 + ix
                extra.setdefault(str(item), {'name': nm, 'desc': info[ix].replace('\n', ' ') if ix < len(info) else '',
                                             'pocket': pocket(nm), 'price': 0, 'icon': -1, 'heal': 0, 'revive': 0,
                                             'ball': False, 'field': 'FIELDFUNC_NONE'})
            pos, _rot = transform(e)
            it = {'id': sid, 'pos': [round((pos[0] + ox) / 100.0, 3), round(pos[1] / 100.0, 3),
                                     round((pos[2] + oz) / 100.0, 3)], 'item': item, 'hidden': hidden}
            if cnt > 1:
                it['count'] = cnt
            if not hidden:
                it.update({'model': BALL, 'scale': F.BALL_SCALE, 'lift': F.BALL_LIFT})
            home = home_chunk(gs, it['pos'][0], it['pos'][2], rel) if rel.startswith('world/') else rel
            file(home)['items'].append(it)
            total['hidden' if hidden else 'ball'] += 1
    for rel, d in files.items():
        with open(os.path.join(out, rel), 'w') as f:
            json.dump(d, f, separators=(',', ':'))
    with open(sp, 'w') as f:
        json.dump(story, f, ensure_ascii=False, separators=(',', ':'))
    print('items: %d balls, %d hidden in %d places; left out %s' % (total['ball'], total['hidden'], len(files), left))


if __name__ == '__main__':
    main()
