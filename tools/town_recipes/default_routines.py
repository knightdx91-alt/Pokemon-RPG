#!/usr/bin/env python3
"""Give every outdoor person of a town who has no hand-written routine a plain day in its recipe:
stroll round their Let's Go spot by day, go home (the nearest house door, else the nearest exit) in the evening.

    python3 tools/town_recipes/default_routines.py town003        (then tools/dress_all.py, tools/kanto_routines.py)

Adds an anchor "spot:pN" per person (their spot, pulled inside the town's bounds) and a routine {who, home, plan}.
Hand-written routines are kept; edit the generated ones freely (they are only written when missing)."""
import json, math, os, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
town = sys.argv[1]
rp = os.path.realpath(os.path.join(ROOT, 'tools/town_recipes/%s.json' % town))
R = json.load(open(rp))
K = json.load(open(os.path.join(ROOT, 'game/data/kanto/people.json')))
L = json.load(open(os.path.join(ROOT, 'game/assets/sv/world_layout.json')))
have = {r['who'] for r in R.get('routines', [])}
doors = [(h['key'], h['door']) for h in L['houses'] if h.get('town') == town and h.get('door') and 'house' in h.get('model', '')]
exits = [a for a in R.get('anchors', []) if a['name'].startswith('exit:')]
x0, z0, x1, z1 = R['bounds']
n = 0
for k, p in enumerate(q for q in K['outdoor'] if q.get('zone', '').startswith(town) and not q.get('trainer')):
    if p.get('who', '') in have:
        continue
    x = min(max(p['pos'][0], x0 + 6), x1 - 6); z = min(max(p['pos'][2], z0 + 6), z1 - 6)
    name = 'spot:p%d' % k
    R['anchors'] = [a for a in R['anchors'] if a['name'] != name] + [{"name": name, "at": [round(x, 1), round(z, 1)], "heading": round(math.degrees(p.get('heading', 0.0)))}]
    if doors:
        home = 'door:' + min(doors, key=lambda d: math.hypot(d[1][0] - x, d[1][1] - z))[0]
    else:
        home = min(exits, key=lambda a: math.hypot(a['at'][0] - x, a['at'][1] - z))['name']
    up = 6.5 + (k * 7 % 5) * 0.5; down = 18.5 + (k * 3 % 5) * 0.5
    R.setdefault('routines', []).append({"who": p['who'], "home": home, "plan": [
        {"from": up, "to": down, "do": "stroll", "at": name, "r": 3}, {"from": down, "to": up, "do": "home"}]})
    n += 1
json.dump(R, open(rp, 'w'), indent=1, ensure_ascii=False)
print(town, n, 'default routines added')
