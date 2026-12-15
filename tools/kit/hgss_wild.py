"""Johto part 3: HGSS's wild tables for the Pokémon app (pokeheartgold files/fielddata/encountdata/gs_enc_data.json).

  land   12 slots, odds 20 20 10 10 10 10 5 5 4 4 1 1 (Gen 4), each slot's species for morning / day / night
         -> `wild_time` {"morn", "day", "nite"} (+ `wild` = day, what older apps read)
  surf   5 slots, odds 60 30 5 4 1 (Gen 4), level ranges -> `surf` (swimmers while you Sea Skim)
  smash  2 slots, odds 90 10 (Gen 4) + the map's rate -> `smash_wild` {"rate", "mons"} (a Pokémon in a smashed rock)

Version-split slots take HeartGold's. Fishing / headbutt / swarms / Hoenn + Sinnoh radio slots aren't used (no rods,
no Headbutt, no radio yet). Patch: tools/kit/johto_wild.py.
Safari Zone areas: files/arc/safari_enc.json (land / surf per time of day; bonus slots from placed objects not used),
attached by johto_outskirts.py.
"""
import json
import os

LAND_ODDS = [20, 20, 10, 10, 10, 10, 5, 5, 4, 4, 1, 1]
SURF_ODDS = [60, 30, 5, 4, 1]
SMASH_ODDS = [90, 10]
SAFARI_ODDS = [10] * 10            # the Safari Zone's ten slots, equal odds (OURS: the odds aren't in its file)
TIMES = ('morn', 'day', 'nite')


def encounters(hg):
    return {e['map']: e for e in json.load(open(os.path.join(hg, 'files/fielddata/encountdata/gs_enc_data.json')))['encounters']}


def _sp(s, when):
    sp = s['species']
    if isinstance(sp, dict) and when in sp:
        sp = sp[when]
    if isinstance(sp, dict):
        sp = sp.get('HEARTGOLD') or sp.get('day') or next(iter(sp.values()))
    return sp


def _hg(v):
    return v.get('HEARTGOLD', next(iter(v.values()))) if isinstance(v, dict) and 'min' not in v else v


def _lv(s):
    lv = _hg(s['level'])
    if isinstance(lv, dict):
        lo = int(_hg(lv.get('min', 2)))
        return lo, int(_hg(lv.get('max', lo)))
    return int(lv), int(lv)


def table(mons, odds, spec, when='day'):
    tab = {}
    for i, s in enumerate(mons):
        d = spec.get(_sp(s, when))
        if not d:
            continue
        lo, hi = _lv(s)
        e = tab.setdefault(d, {'dex': d, 'weight': 0, 'min': lo, 'max': hi})
        e['weight'] += odds[i] if i < len(odds) else 1
        e['min'], e['max'] = min(e['min'], lo), max(e['max'], hi)
    return sorted(tab.values(), key=lambda e: -e['weight'])


def tables(enc, spec):
    """One map's encounter entry -> the keys a chunk / floor takes (empty ones left out)."""
    out = {}
    land = (enc or {}).get('land', {}).get('mons', [])
    if isinstance(land, dict):       # the Safari Zone's own tables (files/arc/safari_enc.json): 10 slots per time of day
        wt = {t: table(land.get(t, []), SAFARI_ODDS, spec, t) for t in TIMES}
        if any(wt.values()):
            out['wild_time'] = wt
        land = []
    if land:
        wt = {t: table(land, LAND_ODDS, spec, t) for t in TIMES}
        if any(wt.values()):
            out['wild_time'] = wt
    surf = (enc or {}).get('surf', {})
    if isinstance(surf.get('mons'), dict):
        out['surf'] = table(surf['mons'].get('day', []), SAFARI_ODDS, spec)
    elif surf.get('mons'):
        out['surf'] = table(surf['mons'], SURF_ODDS, spec)
    rs = (enc or {}).get('rock_smash', {})
    if rs.get('mons'):
        out['smash_wild'] = {'rate': int(rs.get('rate', 0)), 'mons': table(rs['mons'], SMASH_ODDS, spec)}
    return out
