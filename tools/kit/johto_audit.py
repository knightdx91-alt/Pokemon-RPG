"""Johto audit: what HGSS has against what the Pokémon app's Johto has built (story left out).

  python3 tools/kit/johto_audit.py <HGSS johto extraction> <pokeheartgold> <assets (pk/v1)> <layout.json> <out.md>

Counts per map, from HGSS's own data: maps (outdoor / dungeon / interior / gym), people + trainers, item balls, Cut trees,
Strength boulders, Rock Smash rocks, Apricorn trees, hidden items, headbutt trees, wild tables (land by time, surf,
fishing, rock smash, headbutt), music, the region report's missing pieces and doors. Visual findings are added by hand
in the KNOWN list.
"""
import collections
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hgss_layout as H  # noqa: E402
import compose_region as C  # noqa: E402
import hgss_rooms as HR  # noqa: E402

KIND = {'SPRITE_MONSTARBALL': 'item ball', 'SPRITE_TREE': 'Cut tree', 'SPRITE_ROCK': 'Strength boulder',
        'SPRITE_BREAKROCK': 'Rock Smash rock', 'SPRITE_BONGURI': 'Apricorn tree'}
KNOWN = [
    ('look', 'Cave walls are boxy, with black slivers at corners; cave floors are bare (one texture).'),
    ('look', 'Mountain border cells (MAP_EVERYWHERE filler, incl. round Routes 26 / 28) are flat brown squares.'),
    ('look', 'Sevii-style rocky plateaus / cliffs read as boxy terraces (the region kit\'s cliff columns).'),
    ('look', 'Wind turbines are Scarlet\'s stand-ins; HGSS yard decorations (benches, flags, lamps, shrines...) are missing '
             '(report `missing`).'),
    ('look', 'Towers (Sprout / Bell / Burned) are plank floors between cave-rock walls; HGSS\'s are wooden halls (walls, '
             'pillars, roofs). Ice Path looks like a brown cave (no ice / snow textures).'),
    ('gyms', 'All eight Gyms are copies of Kanto Gym rooms in turn: no HGSS layout, puzzle, leader or Gym trainers.'),
    ('links', 'Ilex Forest, Bell Tower and Dragon\'s Den shrine links that go through other rooms are not joined.'),
    ('floors', 'Ice Path has no ice (slide) floors; the Ice Path / Ilex Forest are open on foot (no Strength / Cut).'),
]


def zone_objects(hg, code):
    out = {'objects': [], 'bgs': []}
    for f in glob.glob(os.path.join(hg, 'files/fielddata/eventdata/zone_event/*_%s.json' % code)):
        ev = json.load(open(f))
        out['objects'] += ev.get('objects', [])
        out['bgs'] += ev.get('bgs', [])
    return out


def main():
    ext, hg, assets, lp, outp = sys.argv[1:6]
    man = json.load(open(os.path.join(ext, 'MANIFEST.json')))['maps']
    names = {n: c for n, c in H.map_names(hg).values()}
    trainers = C.hgss_trainers(hg)
    enc = {e['map']: e for e in json.load(open(os.path.join(hg, 'files/fielddata/encountdata/gs_enc_data.json')))['encounters']}
    hb = {t['Map']: t for t in json.load(open(os.path.join(hg, 'files/arc/headbutt.json')))['tables']}
    L = json.load(open(lp))
    jdir = os.path.join(assets, 'johto')
    idx = json.load(open(os.path.join(jdir, 'index.json')))
    built = json.load(open(os.path.join(jdir, 'rooms', 'built.json')))
    rep = json.load(open(os.path.join(jdir, 'report.json')))
    outdoor = set(L['maps'])
    # what we placed: trainers / people per HGSS map
    placed_tr = collections.Counter()
    for cid, tr, _, src in rep.get('trainers', []):
        m = re.search(r'pokeheartgold (\S+) object', src)
        placed_tr[m.group(1) if m else '?'] += 1
    room_tr = collections.Counter()
    room_people = collections.Counter()
    for n, b in built.items():
        mp = os.path.join(assets, b['key'], 'map.json')
        if os.path.isfile(mp):
            m = json.load(open(mp))
            room_tr[n] = sum(1 for p in m.get('people', []) if p.get('trainer'))
            room_people[n] = len(m.get('people', []))
    rows = []
    tot = collections.Counter()
    for n in sorted(man):
        code = names.get(n)
        if not code:
            continue
        kind = 'outdoor' if n in outdoor else 'gym' if re.search('GYM', n) else 'dungeon' if HR.style_of(n) else \
            'interior' if man[n].get('matrix') not in (0, None) else 'outdoor (not in layout)'
        z = zone_objects(hg, code)
        objs = collections.Counter(KIND.get(o.get('spriteId', ''), '') for o in z['objects'])
        trs = sum(1 for o in z['objects'] if o.get('type') == 1 and re.match(r'std_trainer', str(o.get('scriptId', ''))))
        hidden = sum(1 for b in z['bgs'] if 'hidden' in json.dumps(b).lower())
        e = enc.get(code, {})
        wild = [k for k in ('land', 'surf', 'rock_smash', 'fishing') if e.get(k) and any(
            (s.get('species') not in (None, 'SPECIES_NONE')) for s in (e[k] if isinstance(e[k], list) else e[k].get('slots', [])
                                                                    if isinstance(e[k], dict) else []) if isinstance(s, dict))]
        if not wild and e:
            wild = [k for k in ('land', 'surf', 'rock_smash', 'fishing') if e.get(k)]
        hbt = hb.get(code.replace('R0', 'R0'), hb.get(code, {}))
        trees = len(hbt.get('Trees', [])) + len(hbt.get('SecretTrees', []))
        if n in built:
            status = 'built (%s)' % ('shell room' if built[n]['key'] and kind == 'interior' else kind)
            ptr = room_tr.get(n, 0)
        elif kind == 'outdoor':
            status = 'built (outdoor)'
            ptr = placed_tr.get(code, 0)
        elif kind == 'gym':
            status = 'Kanto Gym copy'
            ptr = 0
        else:
            status = 'NOT BUILT'
            ptr = 0
        rows.append((n, kind, status, trs, ptr, objs, hidden, trees, wild))
        tot['maps'] += 1
        tot['trainers'] += trs
        tot['trainers placed'] += min(ptr, trs)
        for k in KIND.values():
            tot[k] += objs.get(k, 0)
        tot['hidden items'] += hidden
        tot['headbutt trees'] += trees
        tot[status.split(' (')[0]] += 1
    songs = collections.Counter(idx.get('songs', {}).values())
    w = []
    w.append('# Johto audit (Pokémon app) — HGSS against what is built\n')
    w.append('Story is left out (owner). Made by `tools/kit/johto_audit.py` from HGSS\'s own data; visual findings by hand.\n')
    w.append('## Totals\n')
    for k, v in sorted(tot.items()):
        w.append('- %s: %d' % (k, v))
    w.append('\n## Gaps\n')
    w.append('1. **Trainers**: %d of %d HGSS trainers placed (missing ones are in Gyms, towers, caves and maps not built).'
             % (tot['trainers placed'], tot['trainers']))
    w.append('2. **Item balls**: %d in HGSS, none placed (the Pokémon app has no item pick-up yet).' % tot['item ball'])
    w.append('3. **Hidden items**: %d HGSS hidden-item spots, none placed.' % tot['hidden items'])
    w.append('4. **Cut trees** %d, **Strength boulders** %d, **Rock Smash rocks** %d: none placed (paths open on foot).'
             % (tot['Cut tree'], tot['Strength boulder'], tot['Rock Smash rock']))
    w.append('5. **Apricorn trees**: %d, none placed. **Headbutt trees**: %d (HGSS headbutt.json), none.'
             % (tot['Apricorn tree'], tot['headbutt trees']))
    w.append('6. **Wild tables**: outdoors use HGSS land (day) + surf; morning / night land, fishing, rock smash and headbutt '
             'tables unused; caves have no surf tables.')
    w.append('7. **Gyms**: %d use Kanto Gym copies.' % tot['Kanto Gym copy'])
    w.append('8. **Maps not built**: %d (list below).' % tot['NOT BUILT'])
    w.append('9. **Music**: Let\'s Go songs by feel; %d chunks / rooms on the default (lge_masara). Song use: %s.'
             % (songs.get('lge_masara', 0), ', '.join('%s %d' % kv for kv in songs.most_common())))
    w.append('10. **Missing pieces** (HGSS models with no kit piece): %s.' % ', '.join('%s x%d' % (a, b) for a, b in rep.get('missing', [])
                                                                                if not a.startswith(('room:', 'warp:'))))
    w.append('11. **Doors**: %s' % '; '.join(t for ok, t in rep['checks'] if not ok))
    for i, (k, t) in enumerate(KNOWN, 12):
        w.append('%d. **%s**: %s' % (i, k, t))
    w.append('\n## Per map\n')
    w.append('| Map | Kind | Status | Trainers (HGSS / placed) | Items | Cut | Boulders | Rock Smash | Apricorn | Hidden | Headbutt | Wild |')
    w.append('|---|---|---|---|---|---|---|---|---|---|---|---|')
    for n, kind, status, trs, ptr, objs, hidden, trees, wild in rows:
        if not (trs or sum(objs.values()) - objs.get('', 0) or hidden or trees or wild or status == 'NOT BUILT' or kind == 'gym'):
            continue
        w.append('| %s | %s | %s | %d / %d | %d | %d | %d | %d | %d | %d | %d | %s |' % (
            n.replace('MAP_', ''), kind, status, trs, ptr, objs.get('item ball', 0), objs.get('Cut tree', 0),
            objs.get('Strength boulder', 0), objs.get('Rock Smash rock', 0), objs.get('Apricorn tree', 0), hidden, trees,
            ', '.join(wild)))
    open(outp, 'w').write('\n'.join(w) + '\n')
    print('\n'.join(w[:20]))


if __name__ == '__main__':
    main()
