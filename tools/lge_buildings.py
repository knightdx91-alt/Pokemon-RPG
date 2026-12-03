#!/usr/bin/env python3
"""Kanto's buildings that have no house in the open world: the route gates and rest houses, the route Pokémon Centers,
the Underground Path, the Safari Zone gate, Vermilion's harbour and the S.S. Anne, the Game Corner basement, Saffron's
gates and the Indigo Plateau (League hall, the Elite Four, the Champion, the Hall of Fame).

Each Let's Go zone (one floor or room) becomes a Scarlet / Legends Z-A stand-in room, like the town houses: the layout
(which door leads where, who stands inside) is Let's Go's, the look is Scarlet's. Doors come from Let's Go's
placement.gfpak (zone section 4: door position, destination area, arrival point), people from people.json "zones"
(tools/kanto_story.py).

Usage: python3 tools/lge_buildings.py <Let's Go romfs>
-> game/data/kanto/buildings.json {zone: {name, model, spawn, heading, entrances [{world, heading}],
   exits [{label, out [x, y, z], heading} | {label, zone}], people [{model, who, lines, pos, heading, trainer?, action?}]}}
Run after tools/kanto_story.py (people.json) and tools/lge_caves.py.
"""
import json
import math
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lge_kanto                       # noqa: E402
from lge_caves import all_zones        # noqa: E402
from lge_kanto_towns import ROOMSPEC, STYLE, NURSE, NURSE_AFTER, MART      # noqa: E402

ROOT = os.path.join(HERE, '..')
DROP = {'t001r0102'}         # your house is one floor (owner, 3 Dec 2026): Scarlet's room has its own stairs and loft

OUT = os.path.join(ROOT, 'game/data/kanto/buildings.json')
PI = math.pi
HALL = 'a_com_building_b01'            # Scarlet's plain hall (gates, corridors, the Underground Path)
HOUSES = ['a_com_house_a01', 'a_com_house_a02', 'a_com_house_a03', 't1_i001_3', 't1_i005', 't1_i001_5']
LOBBIES = ['a_com_building_a01', 'a_com_building_a02', 'a_com_building_a03', 'a_com_building_a04']
STONES = [80, 81, 82, 83, 84, 85, 107, 108, 109, 9001]   # Sun, Moon, Fire, Thunder, Water, Leaf, Shiny, Dusk, Dawn, Linking Cord
HALL_SPEC = {"spawn": [0, 0, -2.4], "heading": PI, "spots": [[x, z] for z in (-5.0, -7.5, -10.0) for x in (-5.0, -2.0, 2.0, 5.0)]}


def kind(zone):
    for pat, k in [(r'^r\d{3}pc', 'pc'), (r'^r(\d{3})g\d\d(\d\d)', 'gate'), (r'^r\d{3}r', 'rest'), (r'^r\d{3}u', 'uentry'),
                   (r'^underground', 'under'), (r'^s001', 'safari'), (r'^t006r0301', 'harbour'),
                   (r'^t006r030[2-8]', 'ship'), (r'^t006r03', 'cabin'), (r'^t007r08', 'basement'),
                   (r'^t010champ01', 'league'), (r'^t010champ0[67]', 'champion'), (r'^t010champ', 'e4'), (r'^t011g', 'sgate')]:
        if re.match(pat, zone):
            return k
    return 'hall'


def route_no(zone):
    m = re.match(r'^r(\d{3})', zone)
    return int(m.group(1)) if m else 0


SHIP = {'t006r0302': 'S.S. Anne, 1F corridor', 't006r0303': 'S.S. Anne, 2F corridor', 't006r0304': "S.S. Anne, the Captain's hall",
        't006r0305': 'S.S. Anne, lower corridor', 't006r0306': 'S.S. Anne, the deck', 't006r0307': 'S.S. Anne, the galley',
        't006r0308': "S.S. Anne, the Captain's cabin"}
E4 = {'t010champ01': 'Indigo Plateau', 't010champ02': "Will's room", 't010champ03': "Koga's room",
      't010champ04': "Bruno's room", 't010champ05': "Karen's room", 't010champ06': "the Champion's room",
      't010champ07': 'the Hall of Fame'}
SGATE = {'t011g01': 'north', 't011g02': 'west', 't011g03': 'south', 't011g04': 'east'}


UPPER = {'t001r01': 'Your house', 't003r01': 'Pewter Museum', 't005r03': 'Pokémon Tower',
         't007r01': 'Celadon Mansion', 't007r05': 'Celadon Department Store', 't009r01': 'Pokémon Mansion',
         't009r02': 'Cinnabar Lab', 't011r04': 'Silph Co.'}


def name(zone):
    if re.match(r'^t\d{3}r\d{4}$', zone) and not zone.startswith('t006r03') and not zone.startswith('t007r08'):
        return '%s, %dF' % (UPPER.get(zone[:7], 'Upstairs'), int(zone[-2:]))
    k = kind(zone)
    n = route_no(zone)
    two = zone.endswith('02') and k == 'gate'
    if k == 'gate':
        return 'Route %d gate%s' % (n, ', 2F' if two else '')
    if k == 'rest':
        return "Bill's cottage" if n == 25 else 'Route %d rest house' % n
    if k == 'pc':
        return 'Route %d Pokémon Center' % n
    if k == 'uentry':
        return 'Underground Path entrance, Route %d' % n
    if k == 'under':
        return 'Underground Path (Routes 7-8)' if zone == 'underground01' else 'Underground Path (Routes 5-6)'
    if k == 'safari':
        return 'Safari Zone gate'
    if k == 'harbour':
        return "Vermilion's harbour"
    if k == 'ship':
        return SHIP.get(zone, 'S.S. Anne')
    if k == 'cabin':
        return 'S.S. Anne, cabin %d' % (int(zone[-2:]) - 8)
    if k == 'basement':
        return 'Game Corner basement, B%dF' % int(zone[-2:])
    if k in ('league', 'e4', 'champion'):
        return E4.get(zone, 'Indigo Plateau')
    if k == 'sgate':
        return "Saffron's %s gate" % SGATE.get(zone[:7], '')
    return zone


def model_of(zone, i):
    k = kind(zone)
    if k == 'pc':
        return 'za_pokecen'
    if k in ('rest', 'cabin'):
        return HOUSES[i % len(HOUSES)]
    if zone == 't006r0307':
        return 't1_i015'                       # the galley: Legends Z-A's café
    if k == 'e4':
        return LOBBIES[(int(zone[-2:]) - 2) % len(LOBBIES)]
    if k == 'champion':
        return 'a_t03_g01'                    # the League-crest hall
    if k == 'league':
        return 'a_com_building_a01'
    return HALL


def spec_of(model):
    s = ROOMSPEC.get(model)
    if s and model.startswith('a_com_building_a'):
        s = dict(s)
        s['spots'] = HALL_SPEC['spots']
    return s or HALL_SPEC


def place_name(area):
    m = re.match(r'^road0*(\d+)', area)
    if m:
        return 'Route %s' % m.group(1)
    if area.startswith('town'):
        return STYLE.get(area, (area,))[0]
    return {'forest001': 'Viridian Forest'}.get(area, area)


def main():
    romfs = sys.argv[1]
    lay = json.load(open(os.path.join(ROOT, 'game/data/kanto_layout.json')))['areas']
    world = json.load(open(os.path.join(ROOT, 'game/data/world.json')))
    reg = next(r for r in world['regions'] if r['id'] == 'kanto')
    rox, roz = reg['origin']
    h = np.load(os.path.join(ROOT, 'build/world/kanto.npz'))['h']
    people = json.load(open(os.path.join(ROOT, 'game/data/kanto/people.json')))
    caves = json.load(open(os.path.join(ROOT, 'game/data/kanto/caves.json')))
    WL = json.load(open(os.path.join(ROOT, 'game/assets/sv/world_layout.json')))
    houses = {h_['key'] for h_ in WL['houses']}
    places = [(STYLE.get(h_['town'], (h_['town'],))[0], h_['door'][0], h_['door'][1]) for h_ in WL['houses'] if 'door' in h_]
    for r in WL.get('routes', {}).values():
        places += [(r['name'], p_[0], p_[1]) for p_ in r['pts'][::3]]

    def place_at(w):
        best = min(places, key=lambda q: math.hypot(q[1] - w[0], q[2] - w[2]))
        return best[0] if math.hypot(best[1] - w[0], best[2] - w[2]) < 300 else 'outside'

    def to_world(area, x, z):
        ox, oz = lay[area]
        gx, gz = lge_kanto.warp(x + ox, z + oz)
        gx, gz = float(gx), float(gz)
        y = float(h[int(np.clip(gz, 0, h.shape[0] - 1)), int(np.clip(gx, 0, h.shape[1] - 1))])
        return [round(rox + gx, 2), round(y, 2), round(roz + gz, 2)]

    zones = all_zones(romfs)
    want = set(people['zones'])
    for z, (area, doors) in zones.items():           # floors nobody stands in still need a room if a door leads there
        if any(d[2] and (z.startswith(d[2]) or area == d[2]) for zz in zones.values() for d in zz[1]):
            pass
    building = set()
    house_zone = {}                     # a zone that IS a town house's room (its door leads outside): {zone: house key}
    for z, (area, doors) in zones.items():
        if area in lay or area in caves or z in caves:
            continue
        hk = next((k_ for k_ in houses if k_.endswith('_' + area) or k_.endswith('_' + z)), None)
        if hk and (any(d[2] in lay for d in doors) or sum(1 for a_ in zones.values() if a_[0] == area) == 1):
            house_zone[z] = hk
            continue
        if not doors and z not in want:
            continue
        if z in want or kind(z) != 'hall' or hk:
            building.add(z)

    def resolve(dest, tgt):
        """The building floor (or town-house room) a door with this destination and arrival point leads to."""
        cand = [z for z in list(building) + list(house_zone) if z == dest or zones[z][0] == dest or z.startswith(dest)]
        if not cand:
            return None
        if len(cand) == 1:
            return cand[0]
        best, bd = cand[0], 1e18
        for z in cand:
            for pos, _rot, _d, _t in zones[z][1]:
                d = math.hypot(pos[0] - tgt[0], pos[2] - tgt[2])
                if d < bd:
                    bd, best = d, z
        return best

    out = {}
    order = sorted(building)
    for i, z in enumerate(order):
        model = model_of(z, i)
        spec = spec_of(model)
        out[z] = {"name": name(z), "model": model, "spawn": spec["spawn"], "heading": round(spec["heading"], 4),
                  "entrances": [], "exits": [], "people": []}
        if kind(z) == 'pc' or z == 't010champ01':
            out[z]['heal'] = True
    # doors in the open world (and in caves) that lead into a building
    for z, (area, doors) in zones.items():
        if area not in lay:
            continue
        for pos, rot, dest, tgt in doors:
            b = resolve(dest, tgt) if dest else None
            if b is None or b in house_zone:
                continue
            w = to_world(area, pos[0], pos[2])
            if any(math.hypot(e['world'][0] - w[0], e['world'][2] - w[2]) < 1.0 for e in out[b]['entrances']):
                continue
            out[b]['entrances'].append({"world": w, "heading": round(math.radians(rot), 4), "from": area})
    # doors from a town house's room into a building floor (the Indigo Plateau's hall -> the Elite Four)
    house_exits = {}
    for hz, hk in house_zone.items():
        for pos, rot, dest, tgt in zones[hz][1]:
            if not dest or dest in lay:
                continue
            b = resolve(dest, tgt)
            if b and b not in house_zone and not any(x['zone'] == b for x in house_exits.get(hk, [])):
                house_exits.setdefault(hk, []).append({"label": 'Go to ' + out[b]['name'], "zone": b})
                out[b]['from_house'] = hk
    # the doors inside each floor
    for z in order:
        for pos, rot, dest, tgt in zones[z][1]:
            if not dest:
                continue
            if dest in lay:
                o = to_world(dest, tgt[0], tgt[2])
                lab = 'Go out to ' + place_at(o)
                ent = [e for b in out.values() for e in b['entrances'] if e.get('from') == dest]
                hd = 0.0
                if ent:
                    e = min(ent, key=lambda e: math.hypot(e['world'][0] - o[0], e['world'][2] - o[2]))
                    dx, dz = o[0] - e['world'][0], o[2] - e['world'][2]
                    hd = round(math.atan2(dx, dz), 4) if math.hypot(dx, dz) > 0.3 else e['heading']
                ex = {"label": lab, "out": o, "heading": hd}
            else:
                b = resolve(dest, tgt)
                if b in house_zone:
                    ex = {"label": 'Go down to the ground floor' if kind(z) != 'e4' else 'Go back to the hall',
                          "house": house_zone[b]}
                elif b is None or b == z:
                    continue
                else:
                    lab = 'Go to ' + out[b]['name']
                    fa, fb = re.search(r'(B?)(\d+)F$', out[z]['name']), re.search(r'(B?)(\d+)F$', out[b]['name'])
                    if fa and fb and out[z]['name'].split(',')[0] == out[b]['name'].split(',')[0]:
                        la = -int(fa.group(2)) if fa.group(1) else int(fa.group(2))
                        lb = -int(fb.group(2)) if fb.group(1) else int(fb.group(2))
                        lab = ('Go up to ' if lb > la else 'Go down to ') + out[b]['name'].split(', ')[-1]
                    ex = {"label": lab, "zone": b}
            same = [e for e in out[z]['exits'] if e['label'] == ex['label']]
            if same and 'out' in ex and 'out' in same[0] and math.hypot(same[0]['out'][0] - ex['out'][0],
                                                                     same[0]['out'][2] - ex['out'][2]) > 20:
                a, b = same[0], ex                   # both sides lead to the same route: say which side
                mx, mz = (a['out'][0] + b['out'][0]) / 2, (a['out'][2] + b['out'][2]) / 2
                for e in (a, b):
                    dx, dz = e['out'][0] - mx, e['out'][2] - mz
                    side = ('east' if dx > 0 else 'west') if abs(dx) > abs(dz) else ('south' if dz > 0 else 'north')
                    e['label'] = e['label'] + ' (%s side)' % side
                out[z]['exits'].append(ex)
                continue
            if same:
                continue
            out[z]['exits'].append(ex)
    # people: the nurse at the counter, the clerks beside her, the rest on the room's spots facing the way in
    for z in order:
        spec = spec_of(out[z]['model'])
        spots = list(spec.get('spots', []))
        sp = spec['spawn']
        k = 0
        for p in people['zones'].get(z, []):
            e = {key: p[key] for key in ('model', 'who', 'lines', 'trainer') if key in p}
            who = p.get('who', '').lower()
            if 'nurse joy' in who and 'staff' in spec:
                s = spec['staff']
                e.update(pos=[s[0], spec.get('floor', 0.0), s[1]], heading=round(s[2], 4), action='heal',
                         lines=NURSE, after=NURSE_AFTER, model='npc_tr1510_villagerf')
            else:
                if k < len(spots):
                    s = spots[k]
                else:                                   # more people than spots: a ring around the room's middle
                    a = k * 2.4
                    s = [math.sin(a) * (2.5 + k * 0.3), sp[2] - 6.0 + math.cos(a) * (2.5 + k * 0.3)]
                k += 1
                hd = s[2] if len(s) > 2 else math.atan2(sp[0] - s[0], sp[2] - s[1])
                e.update(pos=[round(s[0], 2), spec.get('floor', 0.0), round(s[1], 2)], heading=round(hd, 4))
                if 'clerk' in who and re.search(r'shop|counter|sales|mart|market', who) and 'shop' not in e:
                    stock = MART['town010']
                    if z.startswith('t007r05'):            # the Department Store: evolution stones and the Linking Cord
                        stock = STONES + MART['town010']
                    e.update(action='shop', shop=stock)
            out[z]['people'].append(e)
    if 't010champ06' in out and 't010champ07' in out:          # the Champion beaten: on to the Hall of Fame, then home
        out['t010champ06']['exits'].append({"label": 'Go on to the Hall of Fame', "zone": 't010champ07'})
        out['t010champ07']['exits'].append({"label": 'Go back to the hall', "house": 'town010_t010champ'})
    for z in order:
        out[z]['entrances'] = [{"world": e['world'], "heading": e['heading']} for e in out[z]['entrances']]
    for z in DROP:                                           # floors we leave out on purpose
        out.pop(z, None)
        order = [x for x in order if x != z]
        for hk in list(house_exits):
            house_exits[hk] = [x for x in house_exits[hk] if x['zone'] != z]
            if not house_exits[hk]:
                del house_exits[hk]
        for b in out.values():
            b['exits'] = [x for x in b['exits'] if x.get('zone') != z]
    json.dump({"floors": out, "house_exits": house_exits}, open(OUT, 'w'), ensure_ascii=False, indent=0)
    print('house exits:', house_exits)
    lone = [z for z in order if not out[z]['entrances'] and not any(any(x.get('zone') == z for x in b['exits']) for b in out.values())
            and not any(x['zone'] == z for xs in house_exits.values() for x in xs)]
    print('%d building floors, %d with a door from outside, %d people; unreachable: %s -> %s' % (
        len(out), sum(1 for b in out.values() if b['entrances']), sum(len(b['people']) for b in out.values()), lone, OUT))
    for z in order:
        print(' ', z, out[z]['name'], out[z]['model'], len(out[z]['entrances']), [x['label'] for x in out[z]['exits']])


if __name__ == '__main__':
    main()
