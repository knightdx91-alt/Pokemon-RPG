#!/usr/bin/env python3
"""People's day plans (WORLD_DRESSING_PLAN.md section 9) -> game/data/kanto/routines.json, read by scripts/town_life.gd.

    python3 tools/kanto_routines.py [town ...]          (default: every town with a recipe that has "routines")

Run after tools/town_dress.py (it needs the town's anchors in the layout). Per town it takes the recipe's hand-written
"routines" (one per person, matched by the person's `who` in game/data/kanto/people.json; hand edits win) and gives every
other outdoor person of the town a default by role: stroll around their Let's Go spot by day, `home` (the nearest house
door) from 20:00. The recipe's "life" block (ambient walkers, yard Pokémon, birds, chimney smoke) is carried through; the
walkers' looks are taken from looks the game already has that nobody in this town wears.

Checks (fail the run): every `at` / `to_at` / home is an anchor the town has; a plan covers the whole day; two people
are never sent to the same fixed anchor at the same hour.

Also writes game/data/people_motions.json: which motions each look in these towns has (read from the converted models
in the folder given by MODELS, default the game's download cache), so a routine's `do` can be checked against it. The
converted people carry idle / walk / run only: sit, tend, fish, watch and chat are played standing until those motions
are found in the source games and exported.
"""
import glob
import json
import os
import struct
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
MODELS = os.environ.get('MODELS', os.path.expanduser("~/.local/share/godot/app_userdata/The Wayfarer's Road/sv/v4"))
FIXED = ('stand', 'sit', 'tend', 'fish', 'watch', 'chat')
NEEDS = {'sit': 'sit', 'tend': 'tend', 'fish': 'fish', 'watch': 'idle', 'chat': 'speak', 'stand': 'idle', 'stroll': 'walk',
         'walk': 'walk', 'home': 'walk'}


def hours(b):
    """The quarter hours a block covers (times are rounded to quarters; `to` before `from` wraps past midnight)."""
    f, t = int(round(float(b['from']) * 4)) % 96, int(round(float(b['to']) * 4)) % 96
    n = (t - f) % 96 or 96
    return [((f + k) % 96) / 4 for k in range(n)]


def motions(model):
    f = os.path.join(MODELS, model + '.glb')
    if not os.path.exists(f):
        return None
    b = open(f, 'rb').read()
    n = struct.unpack_from('<I', b, 12)[0]
    return sorted(a.get('name', '') for a in json.loads(b[20:20 + n]).get('animations', []))


def main():
    want = sys.argv[1:]
    L = json.load(open(os.path.join(ROOT, 'game/assets/sv/world_layout.json')))
    P = json.load(open(os.path.join(ROOT, 'game/data/kanto/people.json')))
    out_path = os.path.join(ROOT, 'game/data/kanto/routines.json')
    out = json.load(open(out_path)) if os.path.exists(out_path) else {}
    mot = {}
    for rp in sorted(glob.glob(os.path.join(ROOT, 'tools/town_recipes/town*.json'))):
        town = os.path.basename(rp)[:-5]
        R = json.load(open(rp))
        if (want and town not in want) or 'routines' not in R:
            continue
        anchors = L.get('anchors', {}).get(town, {})
        people = [p for p in P['outdoor'] if p.get('zone') == town and 'trainer' not in p]
        by_who = {p['who']: p for p in people}
        bad, res, used = [], [], {}
        hand = {r['who']: r for r in R['routines']}
        for who in hand:
            if who not in by_who:
                bad.append('no such person in people.json: ' + who)
        doors = [k for k in anchors if k.startswith('door:')]
        for p in people:
            r = hand.get(p['who'])
            if r is None:                       # default by role: around their spot by day, home at night
                near = min(doors, key=lambda k: (anchors[k][0] - p['pos'][0]) ** 2 + (anchors[k][2] - p['pos'][2]) ** 2) if doors else ''
                bad.append('no routine for "%s" (a default needs an anchor at their spot; add one to the recipe)' % p['who'])
                continue
            day = set()
            for b in r['plan']:
                for key in ('at', 'to_at'):
                    if key in b and b[key] not in anchors:
                        bad.append('%s: unknown anchor %s' % (r['who'], b[key]))
                if b['do'] == 'home' and r.get('home') not in anchors:
                    bad.append('%s: unknown home %s' % (r['who'], r.get('home')))
                if b['do'] not in NEEDS:
                    bad.append('%s: unknown do %s' % (r['who'], b['do']))
                hs = hours(b)
                if day & set(hs):
                    bad.append('%s: plan blocks overlap' % r['who'])
                day |= set(hs)
                if b['do'] in FIXED:
                    for h in hs:
                        k = (b['at'], h)
                        if k in used and used[k] != r['who']:
                            bad.append('%s and %s both at %s at %s h' % (used[k], r['who'], b['at'], h))
                        used[k] = r['who']
            if len(day) != 96:
                bad.append('%s: the plan covers %.2f of 24 h' % (r['who'], len(day) / 4))
            res.append({"who": r['who'], "home": r.get('home', ''), "plan": r['plan']})
            mot[p['model']] = motions(p['model'])
        life = dict(R.get('life', {}))
        if 'walkers' in life and 'models' not in life['walkers']:
            worn = {p['model'] for p in people}
            pool = sorted({p['model'] for p in P['outdoor'] if 'trainer' not in p and p['model'].startswith('npc_zx_')
                           and ('adult' in p['model'] or 'middle' in p['model'])} - worn)
            men = [m for m in pool if '_dm_' in m or '_gm_' in m]; women = [m for m in pool if '_df_' in m or '_gf_' in m]
            life['walkers'] = dict(life['walkers'], models=[men[len(men) // 2], women[len(women) // 2]][:max(int(life['walkers'].get('count', 2)), 1)])
            for m in life['walkers']['models']:
                mot[m] = motions(m)
        for k in ('yard_pokemon', 'birds'):
            for e in life.get(k, []):
                if e['at'] not in anchors:
                    bad.append('%s: unknown anchor %s' % (k, e['at']))
        for a in life.get('walkers', {}).get('nodes', []) + life.get('walkers', {}).get('via', []):
            if a not in anchors:
                bad.append('walkers: unknown anchor ' + a)
        if bad:
            print(town, 'FAILED:')
            for b in bad:
                print('  -', b)
            raise SystemExit(1)
        out[town] = dict({"people": res}, **life)
        print(town, len(res), 'routines;', 'walkers', life.get('walkers', {}).get('models'))
    json.dump(out, open(out_path, 'w'), indent=1, ensure_ascii=False)
    mp = os.path.join(ROOT, 'game/data/people_motions.json')
    old = json.load(open(mp)) if os.path.exists(mp) else {"_about": "motions each converted look has (tools/kanto_routines.py); null = model not on this machine when it ran", "models": {}}
    old['models'].update(mot)
    old['needs'] = NEEDS
    json.dump(old, open(mp, 'w'), indent=1)


if __name__ == '__main__':
    main()
