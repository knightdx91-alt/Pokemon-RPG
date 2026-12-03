#!/usr/bin/env python3
"""Items lying around Kanto: FireRed's own item balls (pret/pokefirered data/maps/*/map.json object events with
OBJ_EVENT_GFX_ITEM_BALL + data/scripts/item_ball_scripts.inc `finditem`), placed in the open-world Kanto.

Our Kanto is Let's Go's layout, not FireRed's grid, so a ball keeps its place *within its map*: its position as a fraction
of the FireRed map's width / height is laid over the same place here (a route's sample points, a town's doors, a cave
floor's box), then a route's ball is moved onto the nearest point of the route (walkable ground). Buildings (Silph Co.,
Pokémon Tower, the Rocket Hideout, Pokémon Mansion) are stand-in rooms, so their balls stand around the room's middle.

Usage: python3 tools/kanto_items.py <pokefirered checkout (data/maps, data/layouts, data/scripts)>
-> game/data/kanto/items.json [{id, item, name, pos [x, y, z] | room + pos}]  (y = null: found at run time)
"""
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from lge_kanto_towns import STYLE      # noqa: E402

ROOT = os.path.join(HERE, '..')
OUT = os.path.join(ROOT, 'game/data/kanto/items.json')
TOWN_MAP = {re.sub(r'[^A-Za-z]', '', v[0]).replace('Island', 'Island'): k for k, v in STYLE.items()}
CAVE_MAP = {'MtMoon': 'r004d01', 'RockTunnel': 'r010d01', 'DiglettsCave': 'r011d01', 'SeafoamIslands': 'r020d01',
            'VictoryRoad': 'r023d01', 'CeruleanCave': 't004d01'}
ROOM_MAP = [(r'^SilphCo_(\d+)F$', lambda m: 't011r04%02d' % int(m.group(1)) if int(m.group(1)) > 1 else 'town011_t011r04'),
            (r'^PokemonTower_(\d)F$', lambda m: 't005r03%02d' % int(m.group(1)) if int(m.group(1)) > 1 else 'town005_t005r03'),
            (r'^RocketHideout_B(\d)F$', lambda m: 't007r08%02d' % int(m.group(1))),
            (r'^PokemonMansion_(\d)F$', lambda m: 't009r01%02d' % int(m.group(1)) if int(m.group(1)) > 1 else 'town009_t009r01'),
            (r'^PokemonMansion_B1F$', lambda m: 't009r0104'),
            (r'^SSAnne_(\w+)$', lambda m: {'1F_Room2': 't006r0310', '2F_Room2': 't006r0317', '2F_Room4': 't006r0319',
                                            'B1F_Room2': 't006r0323', 'B1F_Room3': 't006r0324', 'B1F_Room5': 't006r0326',
                                            'Kitchen': 't006r0307'}.get(m.group(1)))]
SPECIAL = {'POKE_BALL': 'Poké Ball', 'HP_UP': 'HP Up', 'PP_UP': 'PP Up', 'PP_MAX': 'PP Max', 'X_SPECIAL': 'X Sp. Atk',
           'X_DEFEND': 'X Defense', 'MAX_ETHER': 'Max Ether', 'NUGGET': 'Nugget', 'TINY_MUSHROOM': 'Tiny Mushroom',
           'BIG_MUSHROOM': 'Big Mushroom', 'STAR_PIECE': 'Star Piece', 'STARDUST': 'Stardust', 'THUNDER_STONE': 'Thunder Stone',
           'SILPH_SCOPE': None, 'LIFT_KEY': None, 'SECRET_KEY': None, 'CARD_KEY': None}


def norm(s):
    return re.sub(r'[^a-z0-9]', '', s.lower().replace('é', 'e'))


def main():
    fr = sys.argv[1]
    items = json.load(open(os.path.join(ROOT, 'game/data/sv/items.json')))
    by_name = {norm(v['name']): int(k) for k, v in items.items()}
    scripts = {}
    cur = None
    for line in open(os.path.join(fr, 'data/scripts/item_ball_scripts.inc')):
        m = re.match(r'^(\w+)::', line)
        if m:
            cur = m.group(1)
        m = re.match(r'\s*finditem (ITEM_\w+)', line)
        if m and cur:
            scripts[cur] = m.group(1)[5:]
    layouts = {l['id']: l for l in json.load(open(os.path.join(fr, 'data/layouts/layouts.json')))['layouts'] if 'id' in l}
    WL = json.load(open(os.path.join(ROOT, 'game/assets/sv/world_layout.json')))
    caves = json.load(open(os.path.join(ROOT, 'game/data/kanto/caves.json')))
    routes = {r['name'].replace(' ', ''): r['pts'] for r in WL['routes'].values()}
    towns = {}
    for h in WL['houses']:
        if 'door' in h:
            towns.setdefault(h['town'], []).append(h['door'])
    out, skipped = [], []
    for mp in sorted(os.listdir(os.path.join(fr, 'data/maps'))):
        f = os.path.join(fr, 'data/maps', mp, 'map.json')
        if not os.path.exists(f):
            continue
        d = json.load(open(f))
        balls = [o for o in d.get('object_events', []) if 'ITEM_BALL' in o.get('graphics_id', '') and o.get('script') in scripts]
        if not balls:
            continue
        lay = layouts.get(d['layout'])
        w, h = (lay['width'], lay['height']) if lay else (20, 20)
        for o in balls:
            key = scripts[o['script']]
            name = SPECIAL.get(key, key.replace('_', ' ').title())
            if name is None or key.startswith(('TM', 'HM')) or norm(name) not in by_name:
                skipped.append((mp, key))
                continue
            fx, fy = (o['x'] + 0.5) / w, (o['y'] + 0.5) / h
            e = {"id": 'fr_%s_%s' % (mp, o.get('flag', o['script'])), "item": by_name[norm(name)], "name": name}
            if mp in routes:
                pts = routes[mp]
                x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
                z0, z1 = min(p[1] for p in pts), max(p[1] for p in pts)
                x, z = x0 + fx * (x1 - x0), z0 + fy * (z1 - z0)
                p = min(pts, key=lambda p: math.hypot(p[0] - x, p[1] - z))
                e["pos"] = [round(p[0], 2), None, round(p[1], 2)]
            elif mp in TOWN_MAP and TOWN_MAP[mp] in towns:
                ds = towns[TOWN_MAP[mp]]
                x0, x1 = min(p[0] for p in ds) - 10, max(p[0] for p in ds) + 10
                z0, z1 = min(p[1] for p in ds) - 10, max(p[1] for p in ds) + 10
                e["pos"] = [round(x0 + fx * (x1 - x0), 2), None, round(z0 + fy * (z1 - z0), 2)]
            elif mp.split('_')[0] in CAVE_MAP:
                area = CAVE_MAP[mp.split('_')[0]]
                lab = mp.split('_', 1)[1] if '_' in mp else '1F'
                fl = [v for v in caves[area]['floors'].values() if v['label'] == lab] or list(caves[area]['floors'].values())[:1]
                b = fl[0]['box']
                e["room"] = area
                e["pos"] = [round(b[0] + 2 + fx * (b[2] - b[0] - 4), 2), None, round(b[1] + 2 + fy * (b[3] - b[1] - 4), 2)]
            else:
                room = next((fn(re.match(pat, mp)) for pat, fn in ROOM_MAP if re.match(pat, mp)), None)
                if not room:
                    skipped.append((mp, key))
                    continue
                n = sum(1 for x in out if x.get('room') == room)
                e["room"] = room
                e["pos"] = [round(-4.5 + 3.0 * (n % 4), 2), 0.0, round(-4.0 - 2.5 * (n // 4), 2)]
            out.append(e)
    json.dump(out, open(OUT, 'w'), ensure_ascii=False, indent=0)
    print('%d items placed (%d outdoors, %d in caves / rooms), %d skipped (TMs, key items, maps not in our Kanto) -> %s' % (
        len(out), sum(1 for e in out if 'room' not in e), sum(1 for e in out if 'room' in e), len(skipped), OUT))
    print('skipped:', [s for s in skipped if not re.match(r'(One|Two|Three|Four|Five|Six|Seven)Island|Navel|Birth', s[0])])


if __name__ == '__main__':
    main()
