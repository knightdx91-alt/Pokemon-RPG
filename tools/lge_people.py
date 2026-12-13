#!/usr/bin/env python3
"""Let's Go's people and trainers for the "Pokémon" app (Pallet Town, Route 1 and Pallet's rooms first).

    python3 tools/lge_people.py <Let's Go romfs> <out dir (tools/lge_field.py's)>

Adds "people" to world/<chunk>/chunk.json and <room>/map.json, and converts their models to chara/npc_<pack>.glb (idle /
walk / speak = Let's Go's fi0001_wait01_loop / fi0010_walk01_loop / fi0025_speak01_loop, through tools/swsh_models).

Where (placement.gfpak, the zone's sections): 1 = people {0 object {0 transform}, 1 flags}, 15 = trainers {0 {0 object},
1 sight (cm), 2 trainer id hash}. A person spot whose flags are 0 is shown by a story script; flags 159 / 256 = there
from the start (read off Pallet and Route 1, not from code). Each person spot names its own role: field 0 (object) ->
field 2 = FNV-1a 64 (Game Freak's basis) of the role word ("guard", "youngf", "pc" ...), the same word the zone's text
uses for that speaker (msg_<zone>_<role>_NN) and Let's Go's model pack ends with (trNNNN_VV_<role>.gfpak). So a spot gets
the model and the lines of its own role, the game's link (13 Dec 2026; it used to be OUR order). Several spots of one
role in a zone take that role's label numbers in turn (_01, _02 ...: OURS where the numbering is ambiguous). The AMX
scripts (bin/archive/script_amx.gfpak) aren't decoded: who gives items / sells is still by role.
Master Trainers (TRID_MASTER_*, placed in Centers, houses and gates) appear only once you're Champion and battle only
when you talk to them (no sight), as in Let's Go; TRID_NULL spots are story placeholders and are left out. Trainers come from Let's Go's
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
# Mart stock by town (item ids of the game's item table, as The Wayfarer's Road's Kanto Marts; Let's Go's own lists
# aren't decoded): Viridian, Pewter
MART = {'t002': [4, 17, 18, 22, 21], 't003': [4, 17, 18, 22, 21, 19, 20], 't004': [4, 3, 17, 18, 22, 21, 19, 20], 't006': [4, 3, 17, 26, 18, 22, 21, 19, 20], 't005': [4, 3, 17, 26, 18, 22, 21, 19, 20, 27], 't008': [3, 2, 26, 25, 27, 18, 22, 21, 19, 20], 't009': [2, 3, 25, 24, 27, 28]}


def places(out):
    """Every converted world chunk (world/index.json) and room: (zone, its placement zone path, the json to fill)."""
    idx = json.load(open(os.path.join(out, 'world/index.json')))
    pl = [(cid, 'bin/field/model/%s/%s_00_zone.gfbcol' % (c['area'], cid), 'world/%s/chunk.json' % cid)
          for cid, c in idx['chunks'].items()]
    for room in sorted(os.listdir(out)):
        mp = os.path.join(out, room, 'map.json')
        if os.path.isfile(mp):
            m = json.load(open(mp))
            stems = [os.path.basename(pc['file'])[:-4] for pc in m.get('pieces', [])]      # <room>NN_00 / <room>_00
            # people of every floor (a building's floors share one space)
            for st in stems:
                fl = st[:-3]
                pl.append((fl, 'bin/field/model/%s/%s_00_zone.gfbcol' % (room, fl), '%s/map.json' % room))
    return pl


def role_model(romfs, role):
    """Let's Go's own model for a speaker role: the model pack whose name ends with the role, else ROLE_MODEL."""
    d = os.path.join(romfs, 'bin/archive/chara/data/tr')
    if os.path.isdir(d):
        for f in sorted(os.listdir(d)):
            if f.endswith('_00_%s.gfpak' % role):
                return f[:-6]
    return ROLE_MODEL.get(role)


NOT_SPEAKERS = {'select', 'door', 'poke', 'test', 'sign', 'item', 'event', 'shop', 'talk', 'yes', 'no', 'info', 'kanban'}
SKIP = re.compile(r'_(kanban|post|tv|game|bg|map|photo|zukan|ball|poster|pc|machine|book|8rom)_')
# Oak isn't in his lab at the start of Let's Go (he's out on Route 1); the owner asked for him there: a story line of
# his own stands in until the new story text exists.
EXTRA = {'t001r0301': [('doctor', [635, 0, 366], 0, ['main_event_0030', 'msg_main0030_new_doctor_02'])]}


def role_lines(textdir, zone):
    """role -> [pages of each label number] (msg_<zone>_<role>_NN ...), in label order."""
    p = os.path.join(textdir, zone + '.dat')
    if not os.path.isfile(p):
        return {}
    out = {}
    seen = set()
    for label, text in read_text(p, p[:-4] + '.tbl'):
        m = re.match(r'msg_[a-z0-9]+_([a-z]+)_?(\d*)', label)
        if not m or SKIP.search(label + '_') or not text.strip():
            continue
        role, num = m.group(1), m.group(2)
        role = {'jeveniles': 'juveniles'}.get(role, role)      # a typo in Let's Go's own labels (t002fs01)
        key = (role, num)
        if key in seen:
            continue
        seen.add(key)
        out.setdefault(role, []).append(pages(text))
    return out


def role_words(romfs, textdir):
    """FNV-1a 64 (Game Freak) of every role word we know -> the word: the speaker roles of all zones' text labels and
    the role ends of Let's Go's model packs."""
    import sv_trinity
    words = set(ROLE_MODEL)
    for f in os.listdir(textdir):
        if f.endswith('.tbl'):
            for label, _ in read_text(os.path.join(textdir, f[:-4] + '.dat'), os.path.join(textdir, f)):
                m = re.match(r'msg_[a-z0-9]+_([a-z]+)', label)
                if m:
                    words.add(m.group(1))
    d = os.path.join(romfs, 'bin/archive/chara/data/tr')
    if os.path.isdir(d):
        for f in os.listdir(d):
            m = re.match(r'tr\d+_\d+_(.+)\.gfpak$', f)
            if m:
                words.add(m.group(1))
    return {sv_trinity.fnv1a(w): w for w in words}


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
        room = os.path.join(out, (zone or '-')[:7], 'map.json')      # a cave floor (r004d0101 -> r004d01's floor list)
        if zone and not os.path.isfile(dst) and os.path.isfile(room):
            dst = room
        if not zone or not os.path.isfile(dst):
            continue
        hi = e.scalar(8, 'I')
        lo = max(2, hi - 2)       # field 8 reads as the top level (Route 1 4, Route 18 38); the lowest isn't found: OURS
        table = [{'dex': s_.scalar(1, 'I'), 'weight': s_.scalar(0, 'I'), 'min': lo, 'max': hi}
                 for s_ in e.vec_table(10) if s_.scalar(1, 'I')]
        j = json.load(open(dst))
        if dst == room:
            for f in j.get('floors', []):
                if f['stem'].startswith(zone):
                    f['wild'] = table
            json.dump(j, open(dst, 'w'), separators=(',', ':'))
            print('wild', zone, [(t['dex'], t['weight']) for t in table], lo, hi)
            continue
        j['wild'] = table
        j['wild_raw'] = {'f3': e.scalar(3, 'I'), 'f11': e.scalar(11, 'I')}
        json.dump(j, open(dst, 'w'), separators=(',', ':'))
        print('wild', zone, [(t['dex'], t['weight']) for t in table], lo, hi)


THINGS = {'statue', 'doll', 'gomi', 'report', 'monitor', 'art', 'goods', 'tenji', 'surf', 'kanban', 'book', 'post', 'board', 'pc',
          'tv', 'shelf', 'machine', 'note', 'map', 'poster', 'box', 'desk', 'bed', 'sink'}
SCRIPT_LINES = {}
TEXT = {}
# labels a script shows that aren't the person speaking: system notices, menus, yes / no, item fanfares
SYSTEM_LABEL = re.compile(r'(_sys_|_system_|_select_|item_get|common_scr|fld_ev_|_menu\d|_yes$|_no$|_bg_)')


def spoken_default(labs, role):
    """The line a person says first: among the labels its script shows (conditions pick between them), the speaker's own
    (not system / menu / item text), those naming its role first, then the lowest number."""
    sp = [l for l in labs if not SYSTEM_LABEL.search(l)]
    if not sp:
        return None                   # only notices / menus: a story-driven spot (story.json), not a talker
    mine = [l for l in sp if role and ('_%s_' % role) in l.replace('middle_m', 'middlem')]
    pool = mine or sp
    num = lambda l: [int(x) for x in re.findall(r'\d+', l.split('_', 2)[-1])] or [999]
    best = min(pool, key=lambda l: (num(l), l))
    # the script may reach only the middle of a conversation (the rest is shown through a shared quest script): the same
    # speaker's first line of it in the text file
    if not best.startswith(('msg_sub', 'msg_main')):
        return best                   # a zone's own labels: _01 / _02 are different people
    pre = re.sub(r'_?\d+$', '', best)
    same = [l for l in TEXT if re.sub(r'_?\d+$', '', l) == pre and TEXT[l].strip()]
    return min(same, key=lambda l: (num(l), l)) if same else best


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
    filled = set()
    words = role_words(romfs, textdir)
    # every script line: label hash -> label (each .tbl entry = u64 hash, u16 length, label), label -> text; then each
    # placement script hash -> the labels its AMX function shows
    global SCRIPT_LINES, TEXT
    lab_of = {}
    for f in sorted(os.listdir(textdir)):
        if f.endswith('.dat') and os.path.isfile(os.path.join(textdir, f[:-4] + '.tbl')):
            for label, text in read_text(os.path.join(textdir, f), os.path.join(textdir, f[:-4] + '.tbl')):
                TEXT.setdefault(label, text)
            t = open(os.path.join(textdir, f[:-4] + '.tbl'), 'rb').read()
            o = 8
            for _ in range(struct.unpack_from('<I', t, 4)[0]):
                h = struct.unpack_from('<Q', t, o)[0]
                ln = struct.unpack_from('<H', t, o + 8)[0]
                lab_of[h] = t[o + 10:o + 10 + ln].rstrip(b'\0').decode()
                o += 10 + ln
    import lge_amx
    SCRIPT_LINES = {h: v[1] for h, v in lge_amx.script_lines(romfs, lab_of).items()}
    cd = os.path.join(romfs, 'bin/archive/chara/data/tr')
    model_words = {re.match(r'tr\d+_\d+_(.+)\.gfpak$', f).group(1) for f in os.listdir(cd) if re.match(r'tr\d+_\d+_(.+)\.gfpak$', f)}
    unmatched = []
    for zone, zpath, rel in places(out):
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
                rh = e.table(0).scalar(2, 'Q') if e.table(0).off(2) else 0
                tt = e.table(0).table(0)
                sh = tt.scalar(11, 'Q') if tt.off(11) else 0       # the zone script's case for this spot (lge_amx)
                spots.append((pos, rot[1], words.get(rh), sh))
        # staff: the Center's counter spots are Let's Go's nurse (800, 350) and Chansey (915, 300); the Mart's clerk stands
        # behind the counter at (225, 450). Their lines are common text, not the room's, so the spots are taken here.
        if zone.endswith('pc01'):
            pc = dict(read_text(os.path.join(textdir, 'pokemoncenter.dat'), os.path.join(textdir, 'pokemoncenter.tbl')))
            for (sp, rot, _r, _s) in list(spots):
                if _r == 'pc' and not any(p.get('action') == 'heal' for p in people):
                    people.append({'pos': to_w(sp), 'heading': 0.0, 'model': 'chara/npc_tr0069_00_pc.glb', 'role': 'nurse',
                                   'action': 'heal', 'lines': pages(pc.get('msg_pokecen_kaifuku_01_01b', '')) +
                                   pages(pc.get('msg_pokecen_kaifuku_02_02', '')),
                                   'after': pages(pc.get('msg_pokecen_kaifuku_02_03', '')) +
                                   pages(pc.get('msg_pokecen_kaifuku_02_04', ''))})
                    models.add('tr0069_00_pc')
            spots = [t for t in spots if not ((abs(t[0][0] - 800) < 30 and abs(t[0][2] - 350) < 30) or
                                              (abs(t[0][0] - 915) < 30 and abs(t[0][2] - 300) < 30))]
        if zone.endswith('fs01'):
            for (sp, rot, _r, _s) in list(spots):
                if _r in ('clerkm', 'clerkf') and not any(p.get('action') == 'shop' for p in people):
                    people.append({'pos': to_w(sp), 'heading': rot, 'model': 'chara/npc_tr0071_00_clerkm.glb',
                                   'role': 'clerk', 'action': 'shop', 'shop': MART.get(zone[:4], MART['t002']),
                                   'lines': []})
                    models.add('tr0071_00_clerkm')
            if not any(p.get('action') == 'shop' for p in people):      # Vermilion's Mart has no counter spot listed
                people.append({'pos': to_w([225, 0, 450]), 'heading': 270.0, 'model': 'chara/npc_tr0071_00_clerkm.glb',
                               'role': 'clerk', 'action': 'shop', 'shop': MART.get(zone[:4], MART['t002']), 'lines': []})
                models.add('tr0071_00_clerkm')
            spots = [t for t in spots if t[2] not in ('clerkm', 'clerkf')]
        # each spot its own role (the placement's role hash) and that role's lines in this zone
        rl = role_lines(textdir, zone)
        used = {}
        spoken = {t[2] for t in spots if t[2] in rl}
        # speakers named by character, not by model type ("sister" on a youngf spot): only names that aren't model types
        # speakers some spot's own script already shows, and things rather than people (statues, bins, reports, exhibits:
        # bg events, not people), are never handed out to spare spots
        scripted = set()
        for t in spots:
            for l in SCRIPT_LINES.get(t[3], []):
                m = re.match(r'msg_[a-z0-9]+_([a-z]+)_?\d*', l)
                if m:
                    scripted.add({'jeveniles': 'juveniles'}.get(m.group(1), m.group(1)))
        spare = [r for r in rl if r not in spoken and r not in model_words and r not in NOT_SPEAKERS
                 and r not in scripted and r not in THINGS]
        for (pos, hd, role, sh) in spots:
            if not role or role in ('pc', 'clerkm', 'clerkf'):
                continue
            # the spot's own script (Let's Go's AMX, tools/lge_amx.py): the lines it shows, exactly
            labs = [l for l in SCRIPT_LINES.get(sh, []) if TEXT.get(l, '').strip()]
            if labs and spoken_default(labs, role) is None:
                labs = []                     # menus only (the Name Rater): the role's own lines below
            if labs:
                mdl = role_model(romfs, role)
                if not mdl:
                    unmatched.append('%s:%s (no model)' % (zone, role))
                    continue
                default = spoken_default(labs, role)
                pp = {'pos': to_w(pos), 'heading': hd, 'model': 'chara/npc_%s.glb' % mdl, 'role': role,
                      'lines': pages(TEXT[default]), 'script': '%016x' % sh, 'labels': labs}
                alt = [pages(TEXT[l]) for l in labs if l != default and not SYSTEM_LABEL.search(l)]
                if alt:
                    pp['alt'] = alt
                people.append(pp)
                models.add(mdl)
                continue
            by_order = False
            if not rl.get(role):
                if not spare:
                    unmatched.append('%s:%s' % (zone, role))
                    continue
                mdl = role_model(romfs, role)
                if not mdl:
                    continue
                sp_role = spare.pop(0)
                people.append({'pos': to_w(pos), 'heading': hd, 'model': 'chara/npc_%s.glb' % mdl, 'role': sp_role,
                               'lines': rl[sp_role][0], 'lines_by_order': True})     # OURS: a leftover speaker label
                models.add(mdl)
                continue
            mdl = role_model(romfs, role)
            if not mdl:
                unmatched.append('%s:%s (no model)' % (zone, role))
                continue
            k = used.get(role, 0)
            used[role] = k + 1
            people.append({'pos': to_w(pos), 'heading': hd, 'model': 'chara/npc_%s.glb' % mdl, 'role': role,
                           'lines': rl[role][min(k, len(rl[role]) - 1)]})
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
                if trid == 'TRID_NULL':
                    continue                      # a story placeholder (the scene's script places someone there)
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
                                           'sight': 0.0 if trid.startswith('TRID_MASTER') else round(e.scalar(1, 'f') / 100.0, 2),
                                           'source': 'placement %s section 15 #%d' % (zone, len(people))},
                               'champion_only': trid.startswith('TRID_MASTER'),     # Let's Go's Master Trainers
                               'lines': pages(msgs.get(trid + '_TRMSG_FIGHT_START', '')),
                               'lose': pages(msgs.get(trid + '_TRMSG_FIGHT_LOSE', '')),
                               'after': pages(msgs.get(trid + '_TRMSG_FIGHT_AFTER', ''))})
        # a spot shared by a person and a trainer (Route 1's Youngster talks first, battles later in Let's Go): the trainer
        tpos = [p['pos'] for p in people if 'trainer' in p]
        people = [p for p in people if 'trainer' in p or p['pos'] not in tpos]
        j = json.load(open(dst))
        if rel in filled:
            people = j.get('people', []) + people       # a cave's next floor
        filled.add(rel)
        j['people'] = people
        json.dump(j, open(dst, 'w'), separators=(',', ':'))
        print(zone, ['%s%s' % (p['role'], ' (trainer)' if 'trainer' in p else '') for p in people])
    print('role spots without lines / model:', len(unmatched), sorted(set(unmatched))[:40])
    wild(romfs, out)
    swsh_models.MAX_TEX = 0
    os.makedirs(os.path.join(out, 'chara'), exist_ok=True)
    for mdl in sorted(models):
        if os.path.isfile(os.path.join(out, 'chara', 'npc_%s.glb' % mdl)) and not os.environ.get('REBUILD'):
            continue                       # already converted (set REBUILD=1 after a converter change)
        p = la_gfpak.Pack(os.path.join(romfs, 'bin/archive/chara/data/tr', mdl + '.gfpak'))
        ok = swsh_models.convert(None, os.path.join(out, 'chara', 'npc_%s.glb' % mdl), pack=p,
                                 stem='_'.join(mdl.split('_')[:2]), motions=MOTIONS, bake_uv=True)
        print(mdl, 'ok' if ok else 'FAILED')


if __name__ == '__main__':
    main()
