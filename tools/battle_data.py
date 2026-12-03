#!/usr/bin/env python3
"""Battle data for the game: game/data/battle/{moves,species,types}.json.

Sources (the private Pokemon-Game repo): data/pokemon/battle_moves.json (Scarlet's move table, Ultra Moon's for the moves
Scarlet cut), data/pokemon/battle_species.json (catch rate, base EXP, EV yield) and decomp/data/type_chart.json (18 x 18,
codes 0 / 2 / 4 / 8 = immune / half / normal / double, row = attacking type).

Kept per move: priority, hits, status inflicted (+ chance, turns), flinch %, crit stage, drain (+) / recoil (-) %, heal %,
target (7 = the user), stat changes, and `self` when the stat changes land on the user (read from the move's own
description: "the user's ..."). `fixed` marks the moves whose damage isn't the formula's (Seismic Toss, Super Fang ...).

    python3 tools/battle_data.py [/home/user/Pokemon-Game]
"""
import json, os, re, sys

SRC = sys.argv[1] if len(sys.argv) > 1 else '/home/user/Pokemon-Game'
OUT = os.path.join(os.path.dirname(__file__), '..', 'game', 'data', 'battle')
COND = {1: 'par', 2: 'slp', 3: 'frz', 4: 'brn', 5: 'psn', 6: 'confuse', 18: 'seed'}
STAT = {1: 'atk', 2: 'def', 3: 'spa', 4: 'spd', 5: 'spe', 6: 'acc', 7: 'eva'}
FIXED = {'Seismic Toss': 'level', 'Night Shade': 'level', 'Dragon Rage': 40, 'Sonic Boom': 20, 'Super Fang': 'half',
         'Nature’s Madness': 'half', 'Ruination': 'half', 'Endeavor': 'endeavor', 'Final Gambit': 'gambit',
         'Psywave': 'psywave', 'Guillotine': 'ohko', 'Horn Drill': 'ohko', 'Fissure': 'ohko', 'Sheer Cold': 'ohko'}
TRAP = {'Bind', 'Wrap', 'Fire Spin', 'Whirlpool', 'Sand Tomb', 'Clamp', 'Infestation', 'Magma Storm', 'Snap Trap',
        'Thunder Cage'}


def main():
    os.makedirs(OUT, exist_ok=True)
    sv = json.load(open(os.path.join(os.path.dirname(__file__), '..', 'game', 'data', 'sv', 'moves.json')))
    moves = {}
    for b in json.load(open(os.path.join(SRC, 'data/pokemon/battle_moves.json'))):
        i = b['id']
        desc = sv.get(str(i), {}).get('desc', '')
        m = {'pri': b['priority']}
        if b['hit_max'] > 1:
            m['hits'] = [max(1, b['hit_min']), b['hit_max']]
        inf = b['inflict']
        c = COND.get(inf['condition'])
        if c:
            m['inflict'] = c
            if inf['chance']:
                m['chance'] = inf['chance']
            if c == 'psn' and inf['turn_min'] == 15:
                m['inflict'] = 'tox'
        if b['flinch']:
            m['flinch'] = b['flinch']
        if b['crit_stage']:
            m['crit'] = b['crit_stage']
        if b['recoil']:
            m['drain'] = b['recoil']
        if b['heal']:
            m['heal'] = b['heal']
        if b['target'] == 7:
            m['self'] = True
        sc = [[STAT[s['stat']], s['stages'], s['chance']] for s in b['stat_changes'] if s['stat'] in STAT]
        if sc:
            m['stats'] = sc
            if re.search(r'(raises|lowers|boosts|sharply|harshly)[^.]*the user’s|the user’s[^.]*(stat|Attack|Defense|Speed|Sp\.)', desc) \
                    and b['category'] != 'Status' or b['target'] == 7:
                m['stat_self'] = True
        if b['name'] in FIXED:
            m['fixed'] = FIXED[b['name']]
        if b['name'] in TRAP:
            m['trap'] = True
        if b['name'] in ('Thrash', 'Petal Dance', 'Outrage', 'Raging Fury'):
            m['rampage'] = True
        if 'recharge' in desc:
            m['recharge'] = True
        if b['name'] in ('Self-Destruct', 'Explosion', 'Misty Explosion'):
            m['faint_self'] = True
        if b['name'] in ('Rest',):
            m['rest'] = True
        if b['name'] in ('Protect', 'Detect'):
            m['protect'] = True
        if 'contact' in b['flags']:
            m['contact'] = True
        moves[str(i)] = m
    species = {}
    for s in json.load(open(os.path.join(SRC, 'data/pokemon/battle_species.json'))):
        if s['form'] != 0:
            continue
        ev = {k: v for k, v in (s.get('ev_yield') or {}).items() if v}
        evo = [[e['method'], e['level'], e['argument'], e['species']] for e in (s.get('evolutions') or [])
               if e.get('form', 0) == 0 and e['species']]
        species[str(s['species'])] = {'catch': s.get('catch_rate') or 45, 'exp': s.get('base_exp') or 60, 'ev': ev, **({'evo': evo} if evo else {})}
    for e in json.load(open(os.path.join(SRC, 'data/pokemon/pokedex.json'))).values():   # real heights (Gen 1-4)
        if e.get('num') and str(e['num']) in species and e.get('height_m'):
            species[str(e['num'])]['h'] = e['height_m']
    t = json.load(open(os.path.join(SRC, 'decomp/data/type_chart.json')))
    types = {'types': t['types'], 'chart': t['chart']}
    for name, d in (('moves', moves), ('species', species), ('types', types)):
        with open(os.path.join(OUT, name + '.json'), 'w') as f:
            json.dump(d, f, separators=(',', ':'), ensure_ascii=False)
    print(len(moves), 'moves', len(species), 'species')


if __name__ == '__main__':
    main()
