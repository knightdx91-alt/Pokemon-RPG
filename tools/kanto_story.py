#!/usr/bin/env python3
"""Kanto's people and trainers with their rewritten lines (The Last Order, Books repo research/kanto/), placed in the
open world: game/data/kanto/people.json, read by sv_world.gd on top of world_layout.json.

    python3 tools/kanto_story.py <Books repo>/books/pokemon-ancient-route/research/kanto

Inputs: kanto_people_canon.json (Let's Go's spots: positions, trainer teams; tools/lge_kanto_people.py) and lines/*.json
(the rewrite, REWRITE_BRIEF.md). Only the written lines and positions / teams go into this public repo, never Let's
Go's own text.

Where things go:
- outdoor zones (townNNN, roadNNN, forest001): every person and trainer at its Let's Go spot, through the same
  Let's Go -> world mapping lge_kanto_towns.py uses (kanto_layout.json areas + lge_kanto.warp);
- rooms (tNNNrXXYY, tNNNpc01, tNNNfs01): the building townNNN_tNNNrXX / _tNNNpc01 / _tNNNfs01 of world_layout; its
  people (every floor's, in floor order) replace the room's visitors' lines and looks, staff keep their job;
- Gyms (tNNNgym01): the leader gets the Let's Go leader's lines and team (badge and id stay), the other trainers stand
  in two rows between the door and the leader;
- the rest (gates, caves, Mt. Moon, Rock Tunnel, Seafoam, Victory Road, Silph's upper floors, the ship's cabins...)
  have no building or cave in the world yet: they're listed in "waiting" and placed when those places exist.
"""
import glob
import json
import math
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path.insert(0, HERE)
import lge_kanto                     # noqa: E402

OUT = os.path.join(ROOT, 'game/data/kanto/people.json')
LAYOUT = os.path.join(ROOT, 'game/assets/sv/world_layout.json')
# the writers' looks -> the Paldea townsfolk models the game has (R2 sv/v4)
MODEL = {'child_m': 'tr1320_jchildm', 'child_f': 'tr1340_jyouthf', 'youth_m': 'tr1000_brother', 'youth_f': 'tr1010_sister',
         'adult_m': 'tr1500_villagerm', 'adult_f': 'tr1510_villagerf', 'old_m': 'tr1350_grandfather',
         'old_f': 'tr1360_grandmother', 'worker': 'tr1500_villagerm', 'fisher': 'tr1500_villagerm',
         'hiker': 'tr1500_villagerm', 'sailor': 'tr1000_brother', 'scientist': 'tr1400_breseacher',
         'nurse': 'tr1510_villagerf', 'clerk': 'tr1380_villagefs', 'gentleman': 'tr1350_grandfather',
         'lady': 'tr1010_sister', 'channeler': 'tr1360_grandmother', 'biker': 'tr1000_brother',
         'swimmer': 'tr1000_brother', 'beauty': 'tr1010_sister', 'police': 'tr1500_villagerm', 'guide': 'tr1500_villagerm',
         'leader': 'tr1500_villagerm'}
TOKENS = [('{P}', '{PLAYER}'), ('{R}', '{RIVAL}')]


def tok(x):
    if isinstance(x, str):
        for a, b in TOKENS:
            x = x.replace(a, b)
        return x
    if isinstance(x, list):
        return [tok(v) for v in x]
    if isinstance(x, dict):
        return {k: tok(v) for k, v in x.items()}
    return x


def main():
    src = sys.argv[1]
    canon = json.load(open(os.path.join(src, 'kanto_people_canon.json')))['zones']
    written = {}
    for f in sorted(glob.glob(os.path.join(src, 'lines', '*.json'))):
        written.update(json.load(open(f)))
    lay = json.load(open(os.path.join(ROOT, 'game/data/kanto_layout.json')))['areas']
    world = json.load(open(os.path.join(ROOT, 'game/data/world.json')))
    reg = next(r for r in world['regions'] if r['id'] == 'kanto')
    rox, roz = reg['origin']
    npz = np.load(os.path.join(ROOT, 'build/world/kanto.npz'))
    h, water = npz['h'], npz['water']                 # water is half the heights' resolution
    layout = json.load(open(LAYOUT))
    houses = {hh['key']: hh for hh in layout['houses']}

    def to_world(area, x, z):
        ox, oz = lay[area]
        gx, gz = lge_kanto.warp(x + ox, z + oz)
        gx, gz = float(gx), float(gz)
        i, j = int(np.clip(gz, 0, h.shape[0] - 1)), int(np.clip(gx, 0, h.shape[1] - 1))
        y = float(h[i, j])
        wy = float(water[min(i // 2, water.shape[0] - 1), min(j // 2, water.shape[1] - 1)])
        if not math.isnan(wy) and wy > y:          # Swimmers float at the water's surface
            y = wy
        return [round(rox + gx, 2), round(y, 2), round(roz + gz, 2)]

    def trainer_of(zone, i, t, c):
        team = [[m['dex'], m['level']] for m in c['team']]
        return {"id": c['trid'], "class": t.get('class', c['class']), "name": t.get('name', c['name']),
                "team": team, "prize": max(1, c['money']) * max(l for _, l in team) * 4 if team else 0,
                "sight": round(min(15.0, max(6.0, c['sight'] * 3.0)), 1), "double": c['double'],
                "start": tok(t['start']), "win": tok(t['lose']), "again": tok(t['after']),
                "variants": tok(t.get('variants', {}))}

    lpath = os.path.join(src, 'leaders.json')
    leaders = json.load(open(lpath)) if os.path.exists(lpath) else {}

    def leader_person(zone, p):
        """A Gym Leader the writers wrote as a talk spot (who "Brock, Gym Leader"): intro = battle start, the
        badges:N lines (and Surge's after_badge) = what they say after; lose lines + team from leaders.json."""
        L = leaders.get(zone, {})
        lines = p['lines'] if isinstance(p['lines'], dict) else {'default': p['lines']}
        b = p.get('battle', {})
        start = b.get('start') or L.get('start') or lines['default']
        lose = b.get('lose') or L.get('lose') or [lines['default'][-1]]
        after = b.get('after') or L.get('after')
        variants = {k: dict(v) for k, v in b.get('variants', {}).items()}
        ab = p.get('leader', {}).get('after_badge', {})
        if ab:
            after = after or ab.get('default')
            for k, v in ab.items():
                if k != 'default':
                    variants.setdefault(k, {})['again'] = v
        for k, v in lines.items():
            if k.startswith('badges:'):
                variants.setdefault(k, {})['again'] = v
        after = after or ([v for k, v in sorted(lines.items()) if k.startswith('badges:')] or [lines['default'][-1:]])[-1]
        for k, v in variants.items():                  # writers' "after"/"lose" in variants -> the game's names
            if 'after' in v:
                v['again'] = v.pop('after')
            if 'lose' in v:
                v['win'] = v.pop('lose')
        tr = {"id": zone, "class": L.get('class', 'Gym Leader'), "name": L.get('name', ''), "team": L.get('team', []),
              "prize": 0, "sight": 0, "double": False, "start": tok(start), "win": tok(lose), "again": tok(after),
              "variants": tok(variants), "leader": True}
        return {"model": 'npc_' + MODEL['leader'], "who": p.get('who', ''), "lines": {"default": tok(after)}, "trainer": tr}

    LEADER_WHO = re.compile(r'^[A-Z][\w. ]*, (?:[A-Z]\w+ |the )?Gym Leader')
    out = {"outdoor": [], "rooms": {}, "gyms": {}, "notices": {}, "waiting": []}
    for zone, W in sorted(written.items()):
        C = canon.get(zone)
        if not C:
            continue
        outdoor = bool(re.match(r'(town|road)\d{3}|forest\d{3}', zone)) and C['area'] in lay
        m = re.match(r't(\d{3})(r\d\d|pc\d\d|fs\d\d|gym\d\d)', zone)
        if outdoor:
            for i, p in enumerate(W.get('people', [])):
                s = C['people'][i]
                out['outdoor'].append({"zone": zone, "pos": to_world(C['area'], s['pos'][0], s['pos'][2]),
                                       "heading": round(math.radians(s['heading']), 4),
                                       "model": 'npc_' + MODEL.get(p['model'], 'tr1500_villagerm'),
                                       "who": p.get('who', ''), "lines": tok(p['lines'])})
            for i, t in enumerate(W.get('trainers', [])):
                c = C['trainers'][i]
                if not c['team']:
                    continue                           # an empty spot (Let's Go's Jessie & James): no battle
                out['outdoor'].append({"zone": zone, "pos": to_world(C['area'], c['pos'][0], c['pos'][2]),
                                       "heading": round(math.radians(c['heading']), 4),
                                       "model": 'npc_' + MODEL.get(t['model'], 'tr1500_villagerm'),
                                       "who": '%s %s' % (t.get('class', ''), t.get('name', '')),
                                       "lines": {"default": tok(t['after'])}, "trainer": trainer_of(zone, i, t, c)})
            if W.get('notices'):
                out['notices'][zone] = tok(W['notices'])
        elif m:
            town, part = m.group(1), m.group(2)
            key = 'town%s_t%s%s' % (town, town, 'gym' if part.startswith('gym') else part)
            if key not in houses:
                out['waiting'].append(zone)
                continue
            if part.startswith('gym'):
                g = out['gyms'].setdefault(key, {"leader": None, "trainers": [], "people": []})
                for i, t in enumerate(W.get('trainers', [])):
                    if not C['trainers'][i]['team']:
                        continue
                    tr = trainer_of(zone, i, t, C['trainers'][i])
                    e = {"model": 'npc_' + MODEL.get(t['model'], 'tr1500_villagerm'), "who": tr['class'] + ' ' + tr['name'],
                         "lines": {"default": tr['again']}, "trainer": tr}
                    (g.__setitem__('leader', e) if 'leader' in tr['class'].lower() else g['trainers'].append(e))
                for p in W.get('people', []):
                    if g['leader'] is None and (LEADER_WHO.match(p.get('who', '')) or 'battle' in p):
                        g['leader'] = leader_person(zone, p)
                        continue
                    g['people'].append({"model": 'npc_' + MODEL.get(p['model'], 'tr1500_villagerm'),
                                        "who": p.get('who', ''), "lines": tok(p['lines'])})
                if g['leader'] is None and zone in leaders:
                    g['leader'] = leader_person(zone, {"lines": {"default": leaders[zone].get('start', ['...'])}})
            else:
                r = out['rooms'].setdefault(key, [])
                r += [{"model": 'npc_' + MODEL.get(p['model'], 'tr1500_villagerm'), "who": p.get('who', ''),
                       "lines": tok(p['lines'])} for p in W.get('people', [])]
                for i, t in enumerate(W.get('trainers', [])):
                    if not C['trainers'][i]['team']:
                        continue
                    tr = trainer_of(zone, i, t, C['trainers'][i])
                    r.append({"model": 'npc_' + MODEL.get(t['model'], 'tr1500_villagerm'), "who": tr['class'] + ' ' +
                              tr['name'], "lines": {"default": tr['again']}, "trainer": tr})
        else:
            out['waiting'].append(zone)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, 'w'), ensure_ascii=False, indent=0)
    nt = sum(1 for p in out['outdoor'] if 'trainer' in p)
    print('outdoor: %d people + %d trainers; rooms: %d (%d people); gyms: %d; waiting zones: %d -> %s' % (
        len(out['outdoor']) - nt, nt, len(out['rooms']), sum(len(v) for v in out['rooms'].values()), len(out['gyms']),
        len(out['waiting']), OUT))


if __name__ == '__main__':
    main()
