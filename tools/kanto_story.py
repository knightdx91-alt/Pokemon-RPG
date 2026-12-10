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
import hashlib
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
# Who wears what (owner, 3 Dec 2026: "we need the models for Arceus, Z-A and Shield"): trainer classes first, then the
# writers' looks. sh_ = Shield (tools/swsh_trainers.py), za_ = Legends Z-A (tools/za_people.py), la_ = Legends Arceus
# (tools/la_trainers.py); all in R2 sv/v4 as npc_<id>.glb (built as zx_ / sh2_ / la2_ by expand()). A person's pick among several is fixed by their spot, so the
# same Lass always looks the same. Left out on purpose: Shield models whose skin shows through the clothes (gentleman,
# officelady, railroadman, youngF, middleF, madam, businessman, reporter, postman, clerkM, seabread, mother) and named characters
# of either game (Magnolia, Sonia, Z-A's hope / jua / nu / sleeves / nu_member / boy / girl).
ZA_CHILD_M = ['za_bu_child_a_m', 'za_bu_child_a_m_01', 'za_bu_child_a_m_02', 'za_bu_schoolkids_m']
ZA_CHILD_F = ['za_bu_child_a_f', 'za_bu_child_a_f_01', 'za_bu_child_a_f_02', 'za_bu_schoolkids_f']
CLASS_MODEL = {
    'Ace Trainer': (['za_dm_elite_m'], ['za_df_elite_f']),
    'Lass': ([], ['sh_miniskirt']),
    'Beauty': ([], ['sh_model', 'za_gf_tall_f', 'za_gf_tall_f_01']),
    'Scientist': (['za_dm_middle_a_m_01'], ['za_df_middle_a_f_01']),
    'Bug Catcher': (ZA_CHILD_M, ZA_CHILD_F),
    'Bird Keeper': (['sh_birddriver', 'za_dm_adult_a_m_01'], ['za_df_adult_a_f_01']),
    'Camper': (['za_dm_backpacker_m'], ['za_df_backpacker_f']),
    'Picnicker': (['za_dm_backpacker_m'], ['za_df_backpacker_f']),
    'Coach Trainer': (['za_fm_jogger_m'], ['za_df_battlegirl_f', 'za_df_jogger_f']),
    'Channeler': (['za_gm_tall_m_01'], ['la_miko', 'za_df_occult_f']),
    'Black Belt': (['sh_karate'], ['za_df_battlegirl_f']),
    'Psychic': (['za_gm_tall_m'], ['za_df_occult_f']),
    'Hiker': (['sh_wondervogel', 'za_dm_backpacker_m'], ['za_df_backpacker_f']),
    'Youngster': (['sh_shortpants', 'za_bu_schoolkids_m'], ZA_CHILD_F),
    'Swimmer': (['za_fm_hunk_m_01'], ['sh_bikini']),
    'Fisherman': (['sh_angler'], ['za_df_adult_a_f_01']),
    'Punk Guy': (['za_fm_hunk_m'], ['za_ff_hunk_f']),
    'Gentleman': (['za_dm_businessman_m'], ['za_gf_veteran_f']),
    'Officer': (['za_em_police_m', 'sh_police'], ['za_ff_police_f']),
    'Sailor': (['za_fm_hunk_m_01'], ['za_ff_hunk_f']),
    'Super Nerd': (['za_em_collector_m', 'za_em_fat_m'], ['za_df_artist_f']),
    'Tamer': (['za_gm_tall_m_01'], ['za_gf_tall_f']),
    'Gamer': (['za_em_tourist_m'], ['za_df_tourist_f']),
    'Rocker': (['sh_musicianM'], ['za_df_jogger_f']),
    'Engineer': (['za_fm_operator_m', 'za_fm_delivery_m'], ['za_ff_delivery_f', 'sh_workerF']),
    'Biker': (['za_dm_driver_m'], ['za_df_driver_f']),
    'Burglar': (['za_dm_driver_m'], ['za_df_driver_f']),
    'Juggler': (['la_ninja1', 'la_ninja2'], ['la_ninja1']),
    'Poké Maniac': (['za_em_collector_m'], ['za_df_artist_f']),
    'Roughneck': (['za_fm_hunk_m'], ['za_ff_hunk_f']),
    'Office Worker': (['za_dm_businessman_m'], ['za_df_ol_f']),
    'Cue Ball': (['za_fm_hunk_m'], ['za_ff_hunk_f']),
    'Lady': ([], ['za_gf_veteran_f', 'za_df_tourist_f']),
}
LOOK_MODEL = {
    'child_m': ZA_CHILD_M,
    'child_f': ZA_CHILD_F,
    'youth_m': ['za_gm_tall_m', 'za_gm_tall_m_01', 'za_dm_adult_a_m', 'za_dm_adult_a_m_01', 'za_dm_adult_a_m_02'],
    'youth_f': ['za_df_adult_a_f', 'za_df_adult_a_f_01', 'za_df_adult_a_f_02', 'za_gf_tall_f', 'za_gf_tall_f_01',
                'za_df_adult_b_f_01'],
    'adult_m': ['za_dm_adult_b_m', 'za_dm_adult_b_m_01', 'za_dm_middle_a_m', 'za_em_fat_m', 'za_fm_hunk_m_01'],
    'adult_f': ['za_df_adult_b_f', 'za_df_adult_b_f_01', 'za_df_middle_a_f', 'za_df_tourist_f', 'za_df_artist_f'],
    'old_m': ['za_dm_old_a_m'],
    'old_f': ['za_df_old_a_f'],
    'worker': ['za_fm_operator_m', 'za_fm_delivery_m', 'za_ff_delivery_f', 'sh_workerF'],
    'fisher': ['sh_angler'],
    'hiker': ['sh_wondervogel', 'za_dm_backpacker_m', 'za_df_backpacker_f'],
    'sailor': ['za_fm_hunk_m_01'],
    'scientist': ['za_dm_middle_a_m_01', 'za_df_middle_a_f_01'],
    'nurse': ['za_df_pclady_f'],
    'clerk': ['za_df_waitress_f', 'za_em_waiter_m'],
    'gentleman': ['za_dm_businessman_m'],
    'lady': ['za_gf_veteran_f', 'za_df_tourist_f'],
    'channeler': ['la_miko', 'za_df_occult_f'],
    'biker': ['za_dm_driver_m', 'za_df_driver_f'],
    'swimmer': ['sh_bikini', 'za_fm_hunk_m_01'],
    'beauty': ['sh_model', 'za_gf_tall_f'],
    'police': ['za_em_police_m', 'za_ff_police_f', 'sh_police'],
    'guide': ['za_dm_middle_a_m', 'za_dm_adult_b_m'],
}
LEADER_MODEL = {'Brock': 'za_fm_hunk_m', 'Misty': 'sh_bikini', 'Lt. Surge': 'za_em_police_m', 'Erika': 'za_gf_veteran_f',
                'Koga': 'la_ninja1', 'Janine': 'la_ninja2', 'Sabrina': 'za_df_occult_f', 'Blaine': 'za_dm_old_a_m',
                'Giovanni': 'za_dm_businessman_m'}
FEMALE_LOOKS = {'child_f', 'youth_f', 'adult_f', 'old_f', 'nurse', 'lady', 'channeler', 'beauty'}


ZA_PRESETS = json.load(open(os.path.join(ROOT, 'game/data/za_people.json')))


def expand(pool):
    """Model ids as built: za_<look> -> each of its colour presets zx_<look>_<k> (tools/za_people.py, the game's own
    colour sets), sh_ / la_ -> the full-size rebuilds sh2_ / la2_."""
    out = []
    for m in pool:
        if m.startswith('za_'):
            out += ['zx_%s_%d' % (m[3:], k) for k in range(ZA_PRESETS.get(m[3:], 1))]
        elif m.startswith('sh_'):
            out.append('sh2_' + m[3:])
        elif m.startswith('la_'):
            out.append('la2_' + m[3:])
        else:
            out.append(m)
    return out


def model_for(look, cls=None, key='', name=''):
    """npc_<id> for one person: their trainer class if it has models, else their look; one of several by spot."""
    if name in LEADER_MODEL:
        return 'npc_' + expand([LEADER_MODEL[name]])[0]
    pool = None
    if cls in CLASS_MODEL:
        m, f = CLASS_MODEL[cls]
        pool = (f or m) if (look in FEMALE_LOOKS) else (m or f)
    pool = expand(pool or LOOK_MODEL.get(look) or LOOK_MODEL['adult_m'])
    h = int(hashlib.md5(key.encode()).hexdigest()[:8], 16)
    return 'npc_' + pool[h % len(pool)]


TOKENS = [('{P}', '{PLAYER}'), ('{R}', '{RIVAL}')]


def extra(p):
    """The optional `again` (second talk in a row) and `night` (20:00-3:59) pages, tools/town_recipes/LINES_BRIEF.md."""
    return {k: tok(p[k]) for k in ('again', 'night') if p.get(k)}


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
        tr = {"id": zone, "class": L.get('class', 'Gym Leader'), "name": tok(L.get("name", "")), "team": L.get('team', []),
              "prize": 0, "sight": 0, "double": False, "start": tok(start), "win": tok(lose), "again": tok(after),
              "variants": tok(variants), "leader": True}
        return {"model": model_for('leader', 'Gym Leader', zone, L.get('name', '')), "who": p.get('who', ''), "lines": {"default": tok(after)}, "trainer": tr}

    used = {}

    def spread(pos):
        """Let's Go stands several story-dependent people on one spot (one shows at a time); here they are all there at
        once, so the second and later ones stand in a ring 1.6 m around it."""
        k = tuple(pos)
        n = used.get(k, 0)
        used[k] = n + 1
        if n == 0:
            return pos
        a = n * 2.4
        return [round(pos[0] + 1.6 * math.cos(a), 2), pos[1], round(pos[-1] + 1.6 * math.sin(a), 2)]

    LEADER_WHO = re.compile(r'^[A-Z][\w. ]*, (?:[A-Z]\w+ |the )?Gym Leader')
    out = {"outdoor": [], "rooms": {}, "gyms": {}, "notices": {}, "waiting": [], "caves": {}}
    cpath = os.path.join(ROOT, 'game/data/kanto/caves.json')
    caves = json.load(open(cpath)) if os.path.exists(cpath) else {}

    def in_cave(area, p):          # Let's Go cm -> the cave room's metres (tools/lge_caves.py)
        s_ = caves[area].get('scale', 2.0) / 100.0
        return [round(p[0] * s_, 2), round(p[1] * s_, 2), round(p[2] * s_, 2)]
    def zone_people(zone, W, C):                     # a building floor with no house in the layout (tools/lge_buildings.py places it)
        r = out['zones'].setdefault(zone, [])
        for i, p in enumerate(W.get('people', [])):
            r.append({"model": model_for(p['model'], None, '%s:p%d' % (zone, i)), "who": p.get('who', ''),
                      "lines": tok(p['lines']), **extra(p), "at": C['people'][i]['pos']})
        for i, t in enumerate(W.get('trainers', [])):
            c = C['trainers'][i]
            if not c['team']:
                continue
            tr = trainer_of(zone, i, t, c)
            r.append({"model": model_for(t['model'], tr['class'], '%s:t%d' % (zone, i), tr['name']),
                      "who": tr['class'] + ' ' + tr['name'], "lines": {"default": tr['again']}, "trainer": tr, "at": c['pos']})
    out['zones'] = {}
    for zone, W in sorted(written.items()):
        C = canon.get(zone)
        if not C:
            continue
        if C['area'] in caves:                       # a cave floor (tools/lge_caves.py): people + trainers at their spots
            r = out['caves'].setdefault(C['area'], [])
            for i, p in enumerate(W.get('people', [])):
                s = C['people'][i]
                r.append({"zone": zone, "pos": in_cave(C['area'], s['pos']), "heading": round(math.radians(s['heading']), 4),
                          "model": model_for(p['model'], None, '%s:p%d' % (zone, i)), "who": p.get('who', ''),
                          "lines": tok(p['lines']), **extra(p)})
            for i, t in enumerate(W.get('trainers', [])):
                c = C['trainers'][i]
                if not c['team'] and t.get('name') == '{R}' and leaders.get('t002gym01', {}).get('team'):
                    # Victory Road (D34): Let's Go's spot has no team; the rival brings their Viridian team, 3 levels up
                    c = dict(c, team=[{"dex": d, "level": l + 3} for d, l in leaders['t002gym01']['team']],
                             money=max(c.get('money', 0), 30), trid='rival_victory_road')
                    t = dict(t, name='{RIVAL}', model='rival')
                if not c['team']:
                    continue
                r.append({"zone": zone, "pos": in_cave(C['area'], c['pos']), "heading": round(math.radians(c['heading']), 4),
                          "model": model_for(t['model'], t.get('class'), '%s:t%d' % (zone, i)),
                          "who": '%s %s' % (t.get('class', ''), t.get('name', '')),
                          "lines": {"default": tok(t['after'])}, "trainer": trainer_of(zone, i, t, c)})
            continue
        outdoor = C['area'] in lay          # any zone of an open-world area (Vermilion's harbour t006r0301 too)
        m = re.match(r't(\d{3})(r\d\d|pc\d\d|fs\d\d|gym\d\d)', zone)
        if outdoor:
            for i, p in enumerate(W.get('people', [])):
                s = C['people'][i]
                out['outdoor'].append({"zone": zone, "pos": spread(to_world(C['area'], s['pos'][0], s['pos'][2])),
                                       "heading": round(math.radians(s['heading']), 4),
                                       "model": model_for(p['model'], None, '%s:p%d' % (zone, i)),
                                       "who": p.get('who', ''), "lines": tok(p['lines']), **extra(p)})
            for i, t in enumerate(W.get('trainers', [])):
                c = C['trainers'][i]
                if not c['team']:
                    continue                           # an empty spot (Let's Go's Jessie & James): no battle
                out['outdoor'].append({"zone": zone, "pos": spread(to_world(C['area'], c['pos'][0], c['pos'][2])),
                                       "heading": round(math.radians(c['heading']), 4),
                                       "model": model_for(t['model'], t.get('class'), '%s:t%d' % (zone, i)),
                                       "who": '%s %s' % (t.get('class', ''), t.get('name', '')),
                                       "lines": {"default": tok(t['after'])}, "trainer": trainer_of(zone, i, t, c)})
            if W.get('notices'):
                out['notices'][zone] = tok(W['notices'])
        elif m:
            town, part = m.group(1), m.group(2)
            key = 'town%s_t%s%s' % (town, town, 'gym' if part.startswith('gym') else part)
            if key not in houses or (re.match(r'^t\d{3}r\d{4}$', zone) and zone[-2:] != '01'):
                zone_people(zone, W, C)            # an upper floor gets its own room (tools/lge_buildings.py)
                continue
            if part.startswith('gym'):
                g = out['gyms'].setdefault(key, {"leader": None, "trainers": [], "people": []})
                for i, t in enumerate(W.get('trainers', [])):
                    if not C['trainers'][i]['team']:
                        continue
                    tr = trainer_of(zone, i, t, C['trainers'][i])
                    e = {"model": model_for(t['model'], tr['class'], '%s:t%d' % (zone, i), tr['name']), "who": tr['class'] + ' ' + tr['name'],
                         "lines": {"default": tr['again']}, "trainer": tr}
                    (g.__setitem__('leader', e) if 'leader' in tr['class'].lower() else g['trainers'].append(e))
                for pi, p in enumerate(W.get('people', [])):
                    if g['leader'] is None and (LEADER_WHO.match(p.get('who', '')) or 'battle' in p):
                        g['leader'] = leader_person(zone, p)
                        continue
                    g['people'].append({"model": model_for(p['model'], None, '%s:p%d' % (zone, pi)),
                                        "who": p.get('who', ''), "lines": tok(p['lines']), **extra(p)})
                if g['leader'] is None and zone in leaders:
                    g['leader'] = leader_person(zone, {"lines": {"default": leaders[zone].get('start', ['...'])}})
            else:
                r = out['rooms'].setdefault(key, [])
                r += [{"model": model_for(p['model'], None, '%s:p%d' % (zone, pi)), "who": p.get('who', ''),
                       "lines": tok(p['lines']), **extra(p)} for pi, p in enumerate(W.get('people', []))]
                for i, t in enumerate(W.get('trainers', [])):
                    if not C['trainers'][i]['team']:
                        continue
                    tr = trainer_of(zone, i, t, C['trainers'][i])
                    r.append({"model": model_for(t['model'], tr['class'], '%s:t%d' % (zone, i)), "who": tr['class'] + ' ' +
                              tr['name'], "lines": {"default": tr['again']}, "trainer": tr})
        else:
            zone_people(zone, W, C)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, 'w'), ensure_ascii=False, indent=0)
    nt = sum(1 for p in out['outdoor'] if 'trainer' in p)
    print('outdoor: %d people + %d trainers; rooms: %d (%d people); gyms: %d; caves: %d (%d people); building floors: %d (%d people) -> %s' % (
        len(out['outdoor']) - nt, nt, len(out['rooms']), sum(len(v) for v in out['rooms'].values()), len(out['gyms']),
        len(out['caves']), sum(len(v) for v in out['caves'].values()), len(out['zones']), sum(len(v) for v in out['zones'].values()), OUT))


if __name__ == '__main__':
    main()
