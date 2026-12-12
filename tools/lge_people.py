#!/usr/bin/env python3
"""Let's Go's people and trainers for the "Pokémon" app (Pallet Town, Route 1 and Pallet's rooms first).

    python3 tools/lge_people.py <Let's Go romfs> <out dir (tools/lge_field.py's)>

Adds "people" to world/<chunk>/chunk.json and <room>/map.json, and converts their models to chara/npc_<pack>.glb (idle /
walk / speak = Let's Go's fi0001_wait01_loop / fi0010_walk01_loop / fi0025_speak01_loop, through tools/swsh_models).

Where (placement.gfpak, the zone's sections): 1 = people {0 object {0 transform}, 1 flags}, 15 = trainers {0 {0 object},
1 sight (cm), 2 trainer id hash}. A person spot whose flags are 0 is shown by a story script; flags 159 / 256 = there
from the start (read off Pallet and Route 1, not from code). Which model and lines a spot gets is set by the person's
script, which isn't decoded: the zone's text file names each speaker by role (msg_<zone>_<role>_NN, e.g.
msg_town001_youngf_01) and the roles are handed to the spots in order, with ROLE_MODEL picking Let's Go's own model for
that role (bin/archive/chara/data/tr/trNNNN_VV_<role>.gfpak). Those two steps are OURS. Trainers come from Let's Go's
trainer tables (bin/trainer: id hash table -> trainer_data / trainer_poke / trname / trmsg; tools/lge_kanto_people.py).
Text is Let's Go's own (bin/message/English), kept only in the converted assets, never in this repo.
"""
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import la_gfpak            # noqa: E402
import swsh_models         # noqa: E402
import lge_field           # noqa: E402
from lge_kanto_towns import read_text, pages, transform, vec     # noqa: E402
from lge_kanto_people import ahtb      # noqa: E402

MOTIONS = {'idle': ['fi0001_wait01_loop'], 'walk': ['fi0010_walk01_loop'], 'speak': ['fi0025_speak01_loop']}
ROLE_MODEL = {'youngf': 'tr0060_00_youngf', 'youngm': 'tr0059_00_youngm', 'fat': 'tr0066_00_fat',
              'childm': 'tr0057_00_childm', 'childf': 'tr0058_00_childf', 'shortpants': 'tr0027_00_shortpants',
              'mother': 'tr0005_00_mother', 'sister': 'tr0033_00_woman', 'assistant': 'tr0044_00_researcher',
              'adultf': 'tr0063_00_adultf', 'adultm': 'tr0061_00_adultm', 'doctor': 'tr0004_00_doctor',
              'rival': 'tr0003_00_rival', 'oldm': 'tr0064_00_oldm', 'oldf': 'tr0065_00_oldf',
              'bugcatcher': 'tr0026_00_bugcatcher', 'miniskirt': 'tr0028_00_miniskirt', 'woman': 'tr0033_00_woman'}
# trainer class (trtype text) -> model
CLASS_MODEL = {'Youngster': 'tr0027_00_shortpants', 'Bug Catcher': 'tr0026_00_bugcatcher', 'Lass': 'tr0028_00_miniskirt',
               'Hiker': 'tr0032_00_wondervogel', 'Camper': 'tr0034_00_boyscout', 'Picnicker': 'tr0035_00_girlscout'}
# Let's Go's areas -> the places converted so far: zone (text file, placement zone path), chunk / room
PLACES = [
    ('town001', 'bin/field/model/area02/town001_00_zone.gfbcol', 'world/town001/chunk.json'),
    ('road001', 'bin/field/model/area02/road001_00_zone.gfbcol', 'world/road001/chunk.json'),
    ('t001r0101', 'bin/field/model/t001r01/t001r0101_00_zone.gfbcol', 't001r01/map.json'),
    ('t001r0201', 'bin/field/model/t001r02/t001r0201_00_zone.gfbcol', 't001r02/map.json'),
    ('t001r0301', 'bin/field/model/t001r03/t001r0301_00_zone.gfbcol', 't001r03/map.json'),
]
SKIP = re.compile(r'_(kanban|post|tv|game|bg|map|photo|zukan|ball|poster|pc|machine|book|8rom)_')
# Oak isn't in his lab at the start of Let's Go (he's out on Route 1); the owner asked for him there: a story line of
# his own stands in until the new story text exists.
EXTRA = {'t001r0301': [('doctor', [635, 0, 366], 0, ['main_event_0030', 'msg_main0030_new_doctor_02'])]}


def roles(textdir, zone):
    p = os.path.join(textdir, zone + '.dat')
    if not os.path.isfile(p):
        return []
    out, seen = [], set()
    for label, text in read_text(p, p[:-4] + '.tbl'):
        m = re.match(r'msg_[a-z0-9]+_([a-z]+)', label)
        if not m or SKIP.search(label + '_') or not text.strip():
            continue
        role = m.group(1)
        if role in seen:
            continue
        seen.add(role)
        out.append((role, pages(text)))
    return out


def wild(romfs, out):
    """Let's Go Eevee's wild Pokémon per zone (bin/field/param/encount/encount_data_e.bin: root 0 = [zone {0 zone hash u64
    (ZoneNameHashTable.tbl), 8 = highest level (6 is 2 everywhere: not the lowest), 10 = land slots [{0 percent, 1 species}], 3 / 11 packed
    bytes (spawn settings? not decoded)}]) -> chunk.json "wild" [{dex, min, max, weight}]."""
    import sv_fb
    names = {h: n for h, n in ahtb(os.path.join(romfs, 'bin/field/param/placement/table/ZoneNameHashTable.tbl'))}
    r = sv_fb.root(open(os.path.join(romfs, 'bin/field/param/encount/encount_data_e.bin'), 'rb').read())
    for e in r.vec_table(0):
        zone = names.get(e.scalar(0, 'Q'))
        dst = os.path.join(out, 'world', zone or '-', 'chunk.json')
        if not zone or not os.path.isfile(dst):
            continue
        hi = e.scalar(8, 'I')
        lo = max(2, hi - 2)       # field 8 reads as the top level (Route 1 4, Route 18 38); the lowest isn't found: OURS
        table = [{'dex': s_.scalar(1, 'I'), 'weight': s_.scalar(0, 'I'), 'min': lo, 'max': hi}
                 for s_ in e.vec_table(10) if s_.scalar(1, 'I')]
        j = json.load(open(dst))
        j['wild'] = table
        j['wild_raw'] = {'f3': e.scalar(3, 'I'), 'f11': e.scalar(11, 'I')}
        json.dump(j, open(dst, 'w'), separators=(',', ':'))
        print('wild', zone, [(t['dex'], t['weight']) for t in table], lo, hi)


def main():
    romfs, out = sys.argv[1], sys.argv[2]
    textdir = os.path.join(romfs, 'bin/message/English/script')
    com = os.path.join(romfs, 'bin/message/English/common/')
    msgs = dict(read_text(com + 'trmsg.dat', com + 'trmsg.tbl'))
    names = dict(read_text(com + 'trname.dat', com + 'trname.tbl'))
    types = [t for _, t in read_text(com + 'trtype.dat', com + 'trtype.tbl')]
    ids = ahtb(os.path.join(romfs, 'bin/trainer/trainer_id_hash_table.tbl'))
    by_hash = {h: (i, s) for i, (h, s) in enumerate(ids)}
    lay = lge_field.layout()
    zt = lge_field.zone_table(romfs)
    models = set()
    for zone, zpath, rel in PLACES:
        dst = os.path.join(out, rel)
        if not os.path.isfile(dst):
            print('skip (not converted):', rel)
            continue
        z = zt.get(zpath)
        area = zpath.split('/')[3]
        ox, oz = lay.get(area, [0, 0]) if rel.startswith('world/') else (0, 0)
        to_w = lambda p: [round((p[0] + ox) / 100.0, 3), round(p[1] / 100.0, 3), round((p[2] + oz) / 100.0, 3)]
        people = []
        spots = []
        if z is not None:
            for e in vec(z, 1):
                pos, rot = transform(e)
                if not any(pos) or (abs(pos[1]) > 40 and zone.startswith('t0')):   # 0,0,0 = unused; raised = on a table
                    continue
                flags = e.scalar(1, 'I')
                if flags == 0 and not zone.startswith('t0'):
                    continue                     # outdoors: shown only by story scripts
                spots.append((pos, rot[1]))
        for (role, lines), (pos, hd) in zip(roles(textdir, zone), spots):
            mdl = ROLE_MODEL.get(role)
            if not mdl:
                continue
            people.append({'pos': to_w(pos), 'heading': hd, 'model': 'chara/npc_%s.glb' % mdl, 'role': role,
                           'lines': lines})
            models.add(mdl)
        for role, pos, hd, (f, lab) in EXTRA.get(zone, []):
            t = dict(read_text(os.path.join(textdir, f + '.dat'), os.path.join(textdir, f + '.tbl'))).get(lab, '')
            people.append({'pos': to_w(pos), 'heading': hd, 'model': 'chara/npc_%s.glb' % ROLE_MODEL[role], 'role': role,
                           'lines': pages(t)})
            models.add(ROLE_MODEL[role])
        if z is not None:
            for e in vec(z, 15):
                pos, rot = transform(e.table(0))
                h = e.scalar(2, 'Q')
                if h not in by_hash:
                    continue
                k, trid = by_hash[h]
                d = open(os.path.join(romfs, 'bin/trainer/trainer_data/trainer_data_%03d.bin' % k), 'rb').read()
                pk = open(os.path.join(romfs, 'bin/trainer/trainer_poke/trainer_poke_%03d.bin' % k), 'rb').read()
                cls, count = struct.unpack_from('<H', d, 0)[0], d[3]
                team = [list(struct.unpack_from('<HH', pk, i * 0x28 + 0x16))[::-1] for i in range(count)]  # [dex, level]
                cname = types[cls] if cls < len(types) else ''
                mdl = CLASS_MODEL.get(cname, 'tr0027_00_shortpants')
                models.add(mdl)
                people.append({'pos': to_w(pos), 'heading': rot[1], 'model': 'chara/npc_%s.glb' % mdl, 'role': 'trainer',
                               'trainer': {'id': trid, 'name': '%s %s' % (cname, names.get('trname_%d' % k, '')),
                                           'team': team, 'prize': int(d[0x11]) * max(1, team[-1][1] if team else 5),
                                           'sight': round(e.scalar(1, 'f') / 100.0, 2)},
                               'lines': pages(msgs.get(trid + '_TRMSG_FIGHT_START', '')),
                               'lose': pages(msgs.get(trid + '_TRMSG_FIGHT_LOSE', '')),
                               'after': pages(msgs.get(trid + '_TRMSG_FIGHT_AFTER', ''))})
        # a spot shared by a person and a trainer (Route 1's Youngster talks first, battles later in Let's Go): the trainer
        tpos = [p['pos'] for p in people if 'trainer' in p]
        people = [p for p in people if 'trainer' in p or p['pos'] not in tpos]
        j = json.load(open(dst))
        j['people'] = people
        json.dump(j, open(dst, 'w'), separators=(',', ':'))
        print(zone, ['%s%s' % (p['role'], ' (trainer)' if 'trainer' in p else '') for p in people])
    wild(romfs, out)
    swsh_models.MAX_TEX = 0
    os.makedirs(os.path.join(out, 'chara'), exist_ok=True)
    for mdl in sorted(models):
        p = la_gfpak.Pack(os.path.join(romfs, 'bin/archive/chara/data/tr', mdl + '.gfpak'))
        ok = swsh_models.convert(None, os.path.join(out, 'chara', 'npc_%s.glb' % mdl), pack=p,
                                 stem='_'.join(mdl.split('_')[:2]), motions=MOTIONS, bake_uv=True)
        print(mdl, 'ok' if ok else 'FAILED')


if __name__ == '__main__':
    main()
