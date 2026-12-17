#!/usr/bin/env python3
"""Let's Go's Kanto story events for the "Pokémon" app -> story.json "events" + "rules", and progress gates on the story
people tools/lge_story.py placed (owner, 14 Dec 2026: "Kanto's story events must run ... one person per role").

    python3 tools/lge_events.py <Let's Go romfs> <assets (pokemon/assets/v1)>        (after tools/lge_story.py)

From Let's Go: every line (bin/message/English/script/main_event_NNNN, the story banks, in the game's order; the
banks' own tokens kept: the player 0x100:0, the rival 0x100:1 / speaker tag 0x1CD, the partner 0x101:2 / its nickname
0x102:3, the rival's Pokémon 0x101:4; gendered word pairs left for the game to pick), the teams (story.json's trainers,
from lge_story.py), the events' order (bank numbers). Let's Go starts each event from its own script (script_amx.gfpak
holds one standalone script per event, with no place in it), so WHERE an event happens and who stands where is OURS:
set below from where it happens in Let's Go, near the place's own people / doors.

Adapted (OURS): you already have your partner when the game starts (the intro), so Oak's Route 1 scene skips the catch
and the lab skips the three Poké Balls; the Pokédex comes right after (0055), as in Let's Go. Key items (Parcel,
Pokédex, Town Map, S.S. Ticket, Poké Flute, Gold Teeth...) are kept as story marks ("key:<name>"); nothing is locked
behind them. Secret Techniques are given by any able Pokémon (tools/pokemon/field_abilities.md), so the captain /
Lapras man / warden scenes play their lines and mark the moment.
"""
import json
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lge_story import near, walk_grid_file        # noqa: E402

TEXT = 'bin/message/English/script/'


def bank(romfs, n):
    """{label suffix: text} of main_event_<n>, tokens kept."""
    p = os.path.join(romfs, TEXT, 'main_event_%s' % n)
    d = open(p + '.dat', 'rb').read()
    n_lines = struct.unpack_from('<H', d, 2)[0]
    sec = struct.unpack_from('<I', d, 12)[0]
    out = []
    for i in range(n_lines):
        off, ln = struct.unpack_from('<IH', d, sec + 4 + i * 8)
        key = (0x7C89 + i * 0x2983) & 0xFFFF
        u = []
        for k in range(ln):
            u.append(struct.unpack_from('<H', d, sec + off + k * 2)[0] ^ key)
            key = ((key << 3) | (key >> 13)) & 0xFFFF
        s, k = [], 0
        while k < len(u):
            v = u[k]
            k += 1
            if v == 0:
                break
            if v == 0x10 and k + 1 < len(u):
                cnt, cmd = u[k], u[k + 1]
                arg = u[k + 2:k + 1 + cnt]
                k += 1 + cnt
                a0 = arg[0] if arg else -1
                if cmd == 0x100:
                    s.append('{RIVAL}' if a0 == 1 else '{PLAYER}')
                elif cmd == 0x1CD:
                    s.append('{RIVAL}')
                elif cmd == 0x101:
                    s.append('{RIVALMON}' if a0 == 4 else '{PARTNER}')
                elif cmd == 0x102:
                    s.append('{PARTNER}')
                elif cmd in (0xBE00, 0xBE01):
                    s.append('\f')
                continue
            if v in (0x0A, 0xE000):
                s.append('\n')
            elif v == 0xE07F:
                s.append(' ')
            elif v == 0x246D:
                s.append('♀')
            elif v == 0x246E:
                s.append('♂')
            elif 0x20 <= v < 0xE000:
                s.append(chr(v))
        out.append(''.join(s))
    t = open(p + '.tbl', 'rb').read()
    labels, o = [], 8
    for _ in range(struct.unpack_from('<I', t, 4)[0]):
        ln = struct.unpack_from('<H', t, o + 8)[0]
        labels.append(t[o + 10:o + 10 + ln].rstrip(b'\0').decode())
        o += 10 + ln
    res = {}
    for lab, txt in zip(labels, out):
        suf = lab.split('main%s_' % n, 1)[-1]
        res[suf] = txt
    return res


class Text:
    def __init__(self, romfs):
        self.romfs = romfs
        self.banks = {}

    def __call__(self, n, *labels):
        """Pages of the given labels (suffixes like 'new_doctor_01'), in that order."""
        b = self.banks.setdefault(n, bank(self.romfs, n))
        out = []
        for lab in labels:
            if lab not in b:
                raise KeyError('main_event_%s has no %s' % (n, lab))
            for pg in b[lab].split('\f'):
                pg = pg.replace('\n', ' ').strip()
                if pg:
                    out.append(pg)
        return out


def trainer(romfs, trid, music='trainer'):
    """A Let's Go trainer's team and name (the same reading as tools/lge_story.py)."""
    from lge_kanto_towns import read_text
    from lge_kanto_people import ahtb
    com = os.path.join(romfs, 'bin/message/English/common/')
    names = dict(read_text(com + 'trname.dat', com + 'trname.tbl'))
    types = [t for _, t in read_text(com + 'trtype.dat', com + 'trtype.tbl')]
    ids = ahtb(os.path.join(romfs, 'bin/trainer/trainer_id_hash_table.tbl'))
    k = {s_: i for i, (h, s_) in enumerate(ids)}[trid]
    d = open(os.path.join(romfs, 'bin/trainer/trainer_data/trainer_data_%03d.bin' % k), 'rb').read()
    pk = open(os.path.join(romfs, 'bin/trainer/trainer_poke/trainer_poke_%03d.bin' % k), 'rb').read()
    cls, count = struct.unpack_from('<H', d, 0)[0], d[3]
    team = [list(struct.unpack_from('<HH', pk, i * 0x28 + 0x16))[::-1] for i in range(count)]
    cname = types[cls] if cls < len(types) else ''
    nm = names.get('trname_%d' % k, '')
    return {'id': trid, 'name': ('%s %s' % (cname, nm)).strip(), 'team': team,
            'prize': int(d[0x11]) * max(1, team[-1][1] if team else 5), 'sight': -1.0, 'music': music}


def floor_spot(assets, room, floor, n=1):
    """Standing spots on one floor of a room: the walkable cell farthest from its doors, then beside it (lge_story)."""
    from lge_story import spots
    sp, _ = spots(os.path.join(assets, room) + '/', floor, n)
    return sp


# Gifts that are real items go into the bag (owner, 14 Dec 2026: no gift may miss the bag): Let's Go's own item names
# and descriptions (bin/message/English/common/itemname / iteminfo), ids = Let's Go's + 20000 (clear of Scarlet's ids).
# The rest (Sportswear, Sailor Set, Shalour Sable: clothing / food Let's Go keeps outside the bag) stay story marks.
KEY_ITEMS = {'Pokédex': None, 'Town Map': (442, 'Key Items'), 'Parcel': (875, 'Key Items'),
             'Razz Berry': (164, 'Berries'), 'S.S. Ticket': (873, 'Key Items'), 'Poké Flute': (651, 'Key Items'),
             'Lift Key': (878, 'Key Items'), 'Card Key': (876, 'Key Items'), 'Silph Scope': (874, 'Key Items'),
             'Tea': (113, 'Key Items'), 'Gold Teeth': (877, 'Key Items'), 'Dome Fossil': (102, 'Key Items'),
             'Helix Fossil': (101, 'Key Items'), 'Key Stone': (773, 'Key Items'), 'Pewter Crunchies': (903, 'Medicine'),
             'Venusaurite': (659, 'Key Items'), 'Charizardite X': (660, 'Key Items'), 'Charizardite Y': (678, 'Key Items'),
             'Blastoisinite': (661, 'Key Items')}


def item_table(romfs):
    from lge_kanto_towns import read_text
    c = os.path.join(romfs, 'bin/message/English/common/')
    names = read_text(c + 'itemname.dat', c + 'itemname.tbl')
    info = read_text(c + 'iteminfo.dat', c + 'iteminfo.tbl')
    out = {}
    for nm, v in KEY_ITEMS.items():
        if v:
            i, pocket = v
            out[str(20000 + i)] = {'name': names[i][1], 'desc': info[i][1].replace('\n', ' '), 'pocket': pocket,
                                   'price': 0, 'icon': -1, 'heal': 0, 'revive': 0, 'ball': False, 'field': 'FIELDFUNC_NONE'}
    return out


def item_gives(evs):
    """["give", "Town Map", n, line] -> ["give", 20442, n, line, "Town Map"]: into the bag, and the story mark."""
    def fix(steps):
        for st in steps:
            if not isinstance(st, list) or not st:
                continue
            if st[0] == 'give' and isinstance(st[1], str) and KEY_ITEMS.get(st[1]):
                nm = st[1]
                st[1] = 20000 + KEY_ITEMS[nm][0]
                while len(st) < 4:
                    st.append('')
                st.append(nm)
            for sub in st[1:]:
                if isinstance(sub, list) and sub and isinstance(sub[0], list):
                    fix(sub)
    for e in evs:
        fix(e.get('steps', []))


def model(pack):
    return 'chara/npc_%s.glb' % pack


RIVAL = model('tr0003_00_rival')
OAK = model('tr0004_00_doctor')
BLUE = model('tr0023_00_green')
JESSIE = model('tr0016_00_musashi')
JAMES = model('tr0017_00_kojiro')


def say(role, lines):
    return ['say', role, lines]


def events(T, story, assets):
    """The events, in Let's Go's order. Trainers come from story.json (lge_story.py's teams)."""
    tr = {}
    for place in ('rooms', 'world'):
        for k, ps in story.get(place, {}).items():
            for p in ps:
                if p.get('trainer'):
                    tr[p['trainer']['id']] = p
    ev = []

    def rival_battle(n, label_win, label_lose, soft=False):
        """Two copies of the steps' battle: PRIVAL (the rival took Eevee: your partner is Pikachu) / ERIVAL."""
        return [(25, ['battle', 'rival', tr['TRID_PRIVAL_%s' % n]['trainer'], soft]),
                (133, ['battle', 'rival', tr['TRID_ERIVAL_%s' % n]['trainer'], soft])]

    def both(base, steps_for):
        for dex in (25, 133):
            e = dict(base)
            e['partner'] = dex
            e['steps'] = steps_for(dex)
            ev.append(e)

    def P(dex, pika, eevee):
        return pika if dex == 25 else eevee

    # 0010: the morning in your room: the rival calls from downstairs, comes up the stairs to you, talks, goes off to the
    # lab. Spots OURS: the top of your house's stairs (its door at (67.5, 1.7)) and beside your bed.
    ev.append({'id': '0010', 'where': 't001r01', 'trigger': {'enter': True}, 'need': [], 'gone': ['ev_0030'],
               'cast': [{'role': 'rival', 'model': RIVAL, 'pos': [67.5, 0.0, 2.3], 'heading': 180.0}],
               'steps': [['hide', 'rival'],
                         say('', T('0010', 'rival_04')),
                         ['sound', 'lge_stairs'],
                         ['show', 'rival'],
                         ['walk', 'rival', [66.3, 4.6]],
                         ['face', 'player', 'rival'],
                         say('rival', T('0010', 'rival_05', 'rival_01', 'rival_08', 'rival_02', 'rival_06', 'rival_07',
                                        'rival_03')),
                         ['walk', 'rival', [67.5, 2.3]],
                         ['sound', 'lge_stairs'],
                         ['remove', 'rival']]})
    # 0030: Route 1's edge. Oak comes out of the grass with his Pidgey and notices your partner. OURS: at Pallet's north
    # exit (Let's Go: he stops you there), then you go to the lab together.
    # 0030 (lab_scene, 17 Dec 2026: Let's Go's own beats, in its bank order): Oak thanks his Pidgey on Route 1's edge,
    # walks up to you; "Hmm? Wh-what's this?!": your partner jumps out of the grass, you catch it (Let's Go's catch
    # mini-game isn't in: a throw and a click), "That was a pretty fine performance..."; the ball pops open ("What in
    # the--?!", "Now, that's a lively Pokémon..."), it runs off toward the lab ("Hey! Wait! Come back!") and you follow
    # into the lab. Spots OURS: it appears on open ground beside you, runs south toward the lab.
    pm = near(os.path.join(assets, 'world/town001/chunk.json'), 22.6, 1.4, clear=1)
    both({'id': '0030', 'where': 'town001', 'trigger': {'at': [20.5, 1.2, 2.2]}, 'need': [],
          'cast': [{'role': 'doctor', 'model': OAK, 'pos': [20.5, 0.0, -7.0], 'heading': 0.0, 'free': True}]},
         lambda dex: [['partner', False],              # not yours yet: nobody on your cap until the lab
                      say('doctor', T('0030', 'new_doctor_01', 'new_doctor_09')),
                      ['walk', 'doctor', [20.5, -0.6]],
                      say('doctor', T('0030', 'new_doctor_02', 'new_doctor_10', 'new_doctor_03', 'new_doctor_04')),
                      ['poke', 'partnermon', dex, pm, 270.0],
                      ['face', 'player', 'partnermon'],
                      ['wait', 0.6],
                      ['sound', 'seq_se_dp_nageru'],
                      ['wait', 0.4],
                      ['vanish', 'partnermon'],
                      ['sound', 'seq_se_dp_kon'],
                      ['wait', 0.8],
                      ['sound', 'seq_se_dp_getting'],
                      ['face', 'player', 'doctor'],
                      say('doctor', T('0030', 'new_doctor_05', 'new_doctor_11')),
                      ['sound', 'seq_se_dp_bowa4'],
                      ['poke', 'partnermon2', dex, pm, 270.0],
                      ['hop', 'partnermon2', [0.0, 0.4, 0.0]],
                      say('doctor', T('0030', 'new_doctor_06', 'new_doctor_07')),
                      ['walk', 'partnermon2', [pm[0], pm[2] + 6.0], 4.5],
                      ['vanish', 'partnermon2'],
                      say('doctor', T('0030', 'new_doctor_08')),
                      ['go', 't001r03', [6.0, 0.0, 9.0], 180.0]])
    # 0040 + 0050 + 0055 in the lab, Let's Go's beats in order: the rival is at the Poké Ball table ("Those Poké Balls
    # there... now there are three!"), Oak explains, "You caught it yourself?", "Take that Poké Ball-- and keep good hold
    # of it this time!" -> your partner is yours (it climbs onto you), Oak's "strange Pokémon", the rival takes the other
    # Pokémon, Oak's "Even I've never seen such a thing!", then the Pokédex. Left out (they need choices we don't have):
    # 0040 doctor_03 (you try to leave), new_rival_04 / 05 (you pick the wrong ball), 0050's nickname yes / no.
    both({'id': '0050', 'where': 't001r03', 'trigger': {'enter': True}, 'need': ['ev_0030'],
          'cast': [{'role': 'doctor', 'model': OAK, 'pos': [6.35, 0.0, 3.66], 'heading': 0.0, 'reuse': True},
                   {'role': 'rival', 'model': RIVAL, 'pos': [7.8, 0.0, 5.4], 'heading': 270.0}]},
         lambda dex: [['partner', False],
                      ['player', [5.6, 6.2]],
                      ['face', 'player', 'doctor'],
                      say('rival', T('0040', 'new_rival_01')),
                      say('doctor', T('0040', 'new_doctor_01')),
                      ['face', 'rival', 'player'],
                      say('rival', T('0040', 'new_rival_02', 'new_rival_03')),
                      say('doctor', T('0040', 'new_doctor_02', 'new_doctor_04', 'new_doctor_03')),
                      ['sound', 'seq_se_dp_bowa4'],
                      ['partner', True],
                      say('', T('0050', 'new_sys_01')),
                      say('doctor', T('0050', 'new_doctor_01')),
                      say('rival', T('0050', 'rival_02', 'sys_03', 'rival_03')),
                      say('doctor', T('0050', 'doctor_04')),
                      say('doctor', T('0055', 'doctor_01', 'doctor_02')),
                      say('rival', T('0055', 'rival_01')),
                      say('doctor', T('0055', 'doctor_03', 'doctor_04')),
                      ['give', 'Pokédex', 1, T('0055', 'sys_01')[0]],
                      say('doctor', T('0055', 'doctor_05', 'doctor_06', 'doctor_09', 'doctor_10', 'doctor_07')),
                      say('rival', T('0055', 'rival_02', 'rival_03')),
                      say('doctor', T('0055', 'doctor_08')),
                      ['walk', 'rival', [7.2, 9.6]]])
    # 0060: on your way out, the rival's first battle (you may lose it and carry on, as in Let's Go).
    both({'id': '0060', 'where': 't001r03', 'trigger': {'at': [6.0, 9.6, 1.4]}, 'need': ['ev_0050'],
          'cast': [{'role': 'doctor', 'model': OAK, 'pos': [6.35, 0.0, 3.66], 'heading': 0.0, 'reuse': True},
                   {'role': 'rival', 'model': RIVAL, 'pos': [7.6, 0.0, 6.6], 'heading': 180.0}]},
         lambda dex: [say('rival', T('0060', 'rival_01')),
                      ['walk', 'rival', [6.9, 8.6]],
                      say('rival', T('0060', 'rival_04', 'rival_05')),
                      ['battle', 'rival', tr['TRID_%sRIVAL_01' % P(dex, 'P', 'E')]['trainer'], True],
                      ['if', 'won_TRID_%sRIVAL_01' % P(dex, 'P', 'E'),
                       [say('rival', T('0060', 'rival_02'))], [say('rival', T('0060', 'rival_06'))]],
                      say('rival', T('0060', 'rival_03')),
                      say('doctor', T('0060', 'doctor_01', 'doctor_02')),
                      ['leave', 'rival']])
    # 0057: Mom's Town Map (talk to her once you have your Pokémon).
    both({'id': '0057', 'where': 't001r01', 'trigger': {'talk': 'mother'}, 'need': ['ev_0060'],
          'cast': [{'role': 'mother', 'model': model('tr0005_00_mother'), 'pos': [2.0, 0.0, 4.5], 'reuse': True}]},
         lambda dex: [say('mother', T('0057', 'mother_01', 'mother_02')),
                      say('', T('0057', P(dex, 'poke_01', 'poke_02'))),
                      say('mother', T('0057', 'mother_03', 'mother_05')),
                      ['give', 'Town Map', 1, T('0057', 'sys_01')[0]],
                      say('mother', T('0057', 'mother_04'))])
    # 0100: Viridian's Poké Mart: the clerk's parcel for Oak.
    ev.append({'id': '0100', 'where': 't002fs01', 'trigger': {'enter': True}, 'need': ['ev_0060'],
               'cast': [{'role': 'clerk', 'model': model('tr0071_00_clerkm'), 'pos': [3.5, 0.0, 2.5], 'reuse': True}],
               'steps': [['player', [4.0, 4.6]],
                         say('clerk', T('0100', 'clerkm_01', 'clerkm_02')),
                         ['give', 'Parcel', 1, T('0100', 'sys_01')[0]],
                         say('clerk', T('0100', 'clerkm_03')),
                         ['ask', T('0100', 'sys_02')[0], ['Yes', 'No'],
                          [['go', 't001r03', [6.0, 0.0, 9.5], 180.0]], []]]})
    # 0110: Oak gets his parcel; the rival comes in; Razz Berries for both.
    both({'id': '0110', 'where': 't001r03', 'trigger': {'enter': True}, 'need': ['ev_0100'],
          'cast': [{'role': 'doctor', 'model': OAK, 'pos': [6.35, 0.0, 3.66], 'heading': 0.0, 'reuse': True},
                   {'role': 'rival', 'model': RIVAL, 'pos': [6.0, 0.0, 11.2], 'heading': 180.0}]},
         lambda dex: [['player', [5.6, 5.6]],
                      say('doctor', T('0110', 'doctor_01', 'doctor_14', 'doctor_02', 'doctor_03')),
                      say('', T('0110', 'sys_01')), ['take', 20875],
                      ['mark', 'parcel_delivered'],
                      say('doctor', T('0110', 'doctor_04')),
                      ['walk', 'rival', [7.0, 6.2]],
                      say('rival', T('0110', 'rival_01', 'rival_02')),
                      say('doctor', T('0110', 'doctor_05')),
                      ['give', 'Razz Berry', 1, T('0110', 'sys_02')[0]],
                      say('rival', T('0110', 'rival_03')),
                      say('doctor', T('0110', 'doctor_06')),
                      say('rival', T('0110', 'rival_04')),
                      say('doctor', T('0110', 'doctor_07')),
                      say('rival', T('0110', 'rival_05')),
                      say('doctor', T('0110', 'doctor_08')),
                      ['leave', 'rival']])
    # 0120: the rival's big sister's gift.
    ev.append({'id': '0120', 'where': 't001r02', 'trigger': {'talk': 'sister'}, 'need': ['ev_0110'],
               'cast': [{'role': 'sister', 'model': model('tr0033_00_woman'), 'pos': [3.5, 0.0, 3.77], 'reuse': True}],
               'steps': [say('sister', T('0120', 'sister_01', 'sister_08', 'sister_09')),
                         ['give', 'Sportswear', 1, T('0120', 'sister_03')[0]],
                         say('sister', T('0120', 'sister_04', 'sister_06', 'sister_05'))]})
    # 0150: Route 22, the rival on the way to the League gate (Let's Go's teams P/ERIVAL_02).
    p22 = tr['TRID_PRIVAL_02']['pos']
    both({'id': '0150', 'where': 'road022', 'trigger': {'at': [p22[0], p22[2], 6.0]}, 'need': ['ev_0110'],
          'cast': [{'role': 'rival', 'model': RIVAL, 'pos': p22, 'heading': 90.0}]},
         lambda dex: [say('rival', T('0150', 'rival_01', 'rival_02', 'rival_03', 'rival_04')),
                      ['battle', 'rival', tr['TRID_%sRIVAL_02' % P(dex, 'P', 'E')]['trainer']],
                      say('rival', T('0150', 'rival_05', 'rival_06')),
                      ['leave', 'rival']])
    # 0160: Pewter, from the forest side.
    p3 = tr['TRID_PRIVAL_03']['pos']
    both({'id': '0160', 'where': 'town003', 'trigger': {'at': [p3[0], p3[2], 6.0]}, 'need': ['ev_0110'],
          'cast': [{'role': 'rival', 'model': RIVAL, 'pos': p3, 'heading': 180.0}]},
         lambda dex: [say('rival', T('0160', 'rival_01', 'rival_02', 'rival_05')),
                      ['battle', 'rival', tr['TRID_%sRIVAL_03' % P(dex, 'P', 'E')]['trainer']],
                      say('rival', T('0160', 'rival_04', 'rival_03')),
                      ['leave', 'rival']])
    # 0170: Blue waits outside the Pewter Gym once you have the Boulder Badge.
    gym3 = door_out(assets, 'town003', 't003gym')
    if gym3:
        ev.append({'id': '0170', 'where': 'town003', 'trigger': {'at': [gym3[0], gym3[2], 4.0]},
                   'need': ['TRID_GYM01_01'],
                   'cast': [{'role': 'green', 'model': BLUE, 'pos': [gym3[0] + 3.0, 0.0, gym3[2] + 1.5], 'heading': 270.0}],
                   'steps': [say('green', T('0170', 'green_01', 'green_02')),
                             ['choose', T('0170', 'select_01') + T('0170', 'select_02')],
                             say('green', T('0170', 'green_03', 'green_04', 'green_05', 'green_06', 'green_11')),
                             ['give', 3, 5, T('0170', 'dummy_01')[0]],
                             say('green', T('0170', 'green_08', 'green_09', 'green_10')),
                             ['leave', 'green']]})
    # 0200: Mt. Moon's far end: the scientist and the two Fossils (you take one).
    # OURS: Let's Go's scientist stands by the Fossils; here by Jessie and James' spot, once they're beaten.
    jm = tr['TRID_WROCKETM_01']['pos']
    sci = near(os.path.join(assets, 'r004d01/'), jm[0] + 3.0, jm[2])
    ev.append({'id': '0200', 'where': 'r004d01', 'trigger': {'at': [jm[0], jm[2], 4.0]}, 'need': ['TRID_WROCKETM_01'],
               'cast': [{'role': 'scientist', 'model': model('tr0054_00_scientist'), 'pos': sci, 'heading': 270.0}],
               'steps': [say('scientist', T('0200', 'scientist_01', 'scientist_05', 'scientist_06', 'scientist_02')),
                         ['ask', T('0200', 'sys_01')[0], ['Yes', 'No'],
                          [['give', 'Dome Fossil', 1, T('0200', 'sys_04')[0]]],
                          [['give', 'Helix Fossil', 1, T('0200', 'sys_03')[0]]]],
                         say('scientist', T('0200', 'scientist_03', 'scientist_04'))]})
    # 0320 + 0330: Bill's cottage (Route 25): Bill turned into a Pokémon, the Cell Separation System, the S.S. Ticket.
    ev.append({'id': '0320', 'where': 'r025r01', 'trigger': {'enter': True}, 'need': [],
               'cast': [],
               'steps': [['sayg', '', T('0320', 'masaki_01', 'masaki_06', 'masaki_07', 'masaki_03', 'masaki_08'),
                          T('0320', 'masaki_01', 'masaki_06', 'masaki_02', 'masaki_03', 'masaki_08')],
                         ['choose', ['Yes', 'No']],
                         say('', T('0320', 'masaki_09')),
                         say('', T('0330', 'pc_02', 'masaki_10', 'pc_01')),
                         ['wait', 0.8],
                         ['sayg', '', T('0330', 'masaki_01', 'masaki_06', 'masaki_05'),
                          T('0330', 'masaki_02', 'masaki_06', 'masaki_05')],
                         ['give', 'S.S. Ticket', 1, T('0330', 'sys_01')[0]],
                         say('', T('0330', 'masaki_03'))]})
    # 0430: the S.S. Anne's captain (Chop Down).
    both({'id': '0430', 'where': captain_room(assets), 'trigger': {'talk': 'captain'}, 'need': [],
          'cast': []},
         lambda dex: [say('captain', T('0430', 'captain_01')),
                      say('', T('0430', 'sys_01', 'sys_03')),
                      say('captain', T('0430', 'captain_02', 'captain_13')),
                      say('', T('0430', P(dex, 'partner_a_01', 'partner_b_01'))),
                      say('captain', T('0430', 'captain_07', 'captain_08', 'captain_14', 'captain_12', 'captain_03',
                                       'captain_04', 'captain_09', 'captain_11')),
                      say('', T('0430', 'sys_02')),
                      say('captain', T('0430', 'captain_05', 'captain_15', 'captain_06')),
                      ['mark', 'technique:chop']])
    # 0820: Mr. Fuji at the top of the Pokémon Tower, once Jessie and James are beaten there; 0830: the Poké Flute at home.
    ev.append({'id': '0820', 'where': 't005r03', 'trigger': {'at': tower_top(assets, tr)}, 'need': ['TRID_WROCKETM_03'],
               'cast': [{'role': 'fuji', 'model': model('tr0007_00_fuji'), 'pos': fuji_spot(assets, tr), 'heading': 180.0}],
               'steps': [say('fuji', T('0820', 'fuji_02', 'fuji_03', 'fuji_04', 'fuji_05', 'fuji_06')),
                         ['leave', 'fuji']]})
    ev.append({'id': '0830', 'where': 't005r01', 'trigger': {'talk': 'fuji'}, 'need': ['ev_0820'],
               'cast': [],
               'steps': [say('fuji', T('0830', 'fuji_01')),
                         ['give', 'Poké Flute', 1, T('0830', 'sys_01')[0]],
                         say('fuji', T('0830', 'fuji_02'))]})
    # 1210: back in Pallet after Silph Co.: Oak, Blue and the rival in the lab; the Key Stone.
    ev.append({'id': '1210', 'where': 't001r03', 'trigger': {'enter': True}, 'need': ['TRID_ROCKETBOSS_02'],
               'cast': [{'role': 'doctor', 'model': OAK, 'pos': [6.35, 0.0, 3.66], 'heading': 0.0, 'reuse': True},
                        {'role': 'green', 'model': BLUE, 'pos': [4.8, 0.0, 4.4], 'heading': 90.0},
                        {'role': 'rival', 'model': RIVAL, 'pos': [7.8, 0.0, 5.4], 'heading': 270.0}],
               'steps': [['player', [6.0, 6.4]],
                         say('doctor', T('1210', 'doctor_01', 'doctor_08', 'doctor_09', 'doctor_02')),
                         say('green', T('1210', 'green_01')),
                         say('doctor', T('1210', 'doctor_03')),
                         say('green', T('1210', 'green_02', 'green_03')),
                         say('rival', T('1210', 'rival_01')),
                         say('green', T('1210', 'green_04', 'green_11')),
                         say('rival', T('1210', 'rival_02')),
                         say('green', T('1210', 'green_05', 'green_06')),
                         ['give', 'Key Stone', 1, T('1210', 'sys_01')[0]],
                         say('doctor', T('1210', 'doctor_04')),
                         say('rival', T('1210', 'rival_04')),
                         say('doctor', T('1210', 'doctor_05', 'doctor_10', 'doctor_06')),
                         say('green', T('1210', 'green_08')),
                         ['give', 'Venusaurite', 1, ''], ['give', 'Charizardite X', 1, ''],
                         ['give', 'Charizardite Y', 1, ''], ['give', 'Blastoisinite', 1, T('1210', 'sys_02')[0]],
                         say('green', T('1210', 'green_09', 'green_10')),
                         say('doctor', T('1210', 'doctor_07')),
                         say('rival', T('1210', 'rival_05')),
                         ['leave', 'green'], ['leave', 'rival']]})
    ev += more_events(T, story, assets, tr, both, P)
    return [e for e in ev if e.get('where')]


ROMFS = None
JESS = model('tr0016_00_musashi')
GRUNT = model('tr0055_00_rocketm')


def more_events(T, story, assets, tr, both_, P):
    """The rest of Let's Go's Kanto events (owner, 14 Dec 2026: "all of Kanto's events running"). Places OURS."""
    ev = []
    both = lambda base, steps: both_(base, steps) or []
    out = []

    def add(e):
        out.append(e)

    def pair(base, steps_for):
        for dex in (25, 133):
            e = dict(base)
            e['partner'] = dex
            e['steps'] = steps_for(dex)
            out.append(e)

    rv = lambda n, dex: tr.get('TRID_%sRIVAL_%s' % (P(dex, 'P', 'E'), n), {}).get('trainer') or trainer(ROMFS, 'TRID_%sRIVAL_%s' % (P(dex, 'P', 'E'), n))
    early = []
    for ch in ('road001', 'road002_1', 'road002_2', 'forest001', 'road022'):
        c = json.load(open(os.path.join(assets, 'world', ch, 'chunk.json')))
        early += [p['trainer']['id'] for p in c.get('people', []) if p.get('trainer')]
    # 0130: Viridian, by the Pokémon Center, once you've beaten your first Trainer: heal up after battles.
    pc2 = door_out(assets, 'town002', 't002pc01')
    add({'id': '0130', 'where': 'town002', 'trigger': {'at': [pc2[0], pc2[2], 5.0]}, 'need': ['ev_0110'], 'any': early,
         'cast': [{'role': 'rival', 'model': RIVAL, 'pos': [pc2[0] + 2.0, 0.0, pc2[2] + 1.0], 'heading': 270.0}],
         'steps': [say('rival', T('0130', 'rival_01', 'rival_02', 'rival_03', 'rival_04')), ['leave', 'rival']]})
    # 0182: Mt. Moon's first floor: Jessie and James look for Fossils and catch you listening.
    m1 = floor_spot(assets, 'r004d01', 0, 2)
    add({'id': '0182', 'where': 'r004d01', 'trigger': {'at': [m1[0][0], m1[0][2], 4.0]}, 'need': ['ev_0110'],
         'cast': [{'role': 'musashi', 'model': JESS, 'pos': m1[0], 'heading': 0.0},
                  {'role': 'kojiro', 'model': JAMES, 'pos': m1[1] if len(m1) > 1 else m1[0], 'heading': 0.0}],
         'steps': [['poke', 'clefairy', 35, near(os.path.join(assets, 'r004d01/'), m1[0][0] + 3.0, m1[0][2] + 2.0, clear=1), 180.0,
                    {'sleep': True}],
                   say('', T('0182', 'system_01')),
                   say('musashi', T('0182', 'musashi_01')), say('kojiro', T('0182', 'kojiro_01')),
                   say('musashi', T('0182', 'musashi_02')), say('kojiro', T('0182', 'kojiro_02')),
                   say('', T('0182', 'nyasu_01')), say('musashi', T('0182', 'musashi_03')),
                   say('kojiro', T('0182', 'kojiro_03')), say('musashi', T('0182', 'musashi_04')),
                   ['leave', 'musashi'], ['leave', 'kojiro']]})
    # 0190 + 0210: at the Fossils deep in Mt. Moon: Meowth digs, then Jessie and James' battles (Let's Go's teams).
    jm = tr['TRID_WROCKETM_01']['pos']
    jk = tr['TRID_WROCKETK_01']['pos']
    add({'id': '0190', 'where': 'r004d01', 'trigger': {'at': [jm[0], jm[2], 4.5]}, 'need': ['ev_0182'],
         'cast': [{'role': 'musashi', 'model': JESS, 'pos': jm, 'heading': 270.0},
                  {'role': 'kojiro', 'model': JAMES, 'pos': jk, 'heading': 270.0}],
         'steps': [say('musashi', T('0190', 'musashi_01')), say('kojiro', T('0190', 'kojiro_01')),
                   say('', T('0190', 'nyasu_01')), say('musashi', T('0190', 'musashi_02')),
                   say('kojiro', T('0190', 'kojiro_02')), say('', T('0190', 'nyasu_02')),
                   say('musashi', T('0210', 'musashi_01', 'musashi_02')), say('kojiro', T('0210', 'kojiro_01')),
                   say('musashi', T('0210', 'musashi_04')), say('kojiro', T('0210', 'kojiro_02')),
                   say('musashi', T('0210', 'musashi_05') + T('0184', 'musashi_01')),
                   ['battle', 'musashi', tr['TRID_WROCKETM_01']['trainer']],
                   say('kojiro', T('0186', 'kojiro_01')),
                   ['battle', 'kojiro', tr['TRID_WROCKETK_01']['trainer']],
                   say('musashi', T('0210', 'musashi_03')),
                   ['leave', 'musashi'], ['leave', 'kojiro']]})
    # 0310: Nugget Bridge's far end, after its five Trainers: a Nugget, Team Rocket's offer, his battle.
    five = ['TRID_BOY_02', 'TRID_MINI_08', 'TRID_TANPAN_04', 'TRID_MINI_07', 'TRID_INSECT_09']
    nb = near(os.path.join(assets, 'world/road024/chunk.json'), 257.5, -324.0, clear=1)
    add({'id': '0310', 'where': 'road024', 'trigger': {'at': [257.5, -320.5, 3.0]}, 'need': five,
         'cast': [{'role': 'rocketm', 'model': GRUNT, 'pos': nb, 'heading': 180.0}],
         'steps': [say('rocketm', T('0310', 'rocketm_01')), ['give', 92, 1, T('0310', 'sys_01')[0]],
                   say('rocketm', T('0310', 'rocketm_02', 'rocketm_04', 'rocketm_05', 'rocketm_06')),
                   ['choose', ['Yes', 'No']],
                   say('rocketm', T('0310', 'rocketm_07', 'rocketm_08', 'rocketm_09', 'rocketm_10', 'rocketm_11',
                                    'rocketm_03')),
                   ['battle', 'rocketm', trainer(ROMFS, 'TRID_ROCKETM_01')],
                   ['leave', 'rocketm']]})
    # 0340 + 0350: Vermilion: the policewoman's Poké Ball and the Squirtle that ran off with it; your partner reacts.
    pol = [241.31, 0.0, -48.7]
    pair({'id': '0340', 'where': 'town006', 'trigger': {'at': [pol[0], pol[2], 4.0]}, 'need': ['ev_0330'],
          'cast': [{'role': 'policef', 'model': model('tr0074_00_policef'), 'pos': pol, 'reuse': True}]},
         lambda dex: [['poke', 'squirtle', 7, [pol[0] + 1.6, 0.0, pol[2] + 1.0], 90.0],
                      say('policef', T('0340', 'policef_01')), say('', T('0340', 'poke_01')),
                      ['walk', 'squirtle', [pol[0] + 12.0, pol[2] + 2.0], 6.5], ['remove', 'squirtle'],
                      say('policef', T('0340', 'policef_02', 'policef_03')),
                      say('', T('0350', P(dex, 'partner_a_01', 'partner_b_01'), P(dex, 'partner_a_02', 'partner_b_02'),
                                P(dex, 'partner_a_03', 'partner_b_03'), P(dex, 'partner_a_04', 'partner_b_04')))])
    # 0400: the S.S. Anne's gangway: the sailor checks your ticket; the Sailor Set.
    add({'id': '0400', 'where': 'town006', 'trigger': {'at': [246.5, -1.8, 2.0]}, 'need': ['ev_0330'],
         'cast': [{'role': 'sailor', 'model': model('tr0045_00_sailor'), 'pos': [247.6, 0.0, -3.4], 'heading': 270.0}],
         'steps': [say('sailor', T('0400', 'sailor_02')), say('', T('0400', 'sys_01')),
                   say('sailor', T('0400', 'sailor_03')), ['give', 'Sailor Set', 1, T('0400', 'sys_02')[0]]]})
    # 0410: aboard: the rival and Blue (Shalour Sable), Team Rocket's rumours.
    a1 = floor_spot(assets, 't006r0302', 0, 3)
    add({'id': '0410', 'where': 't006r0302', 'trigger': {'enter': True}, 'need': ['ev_0330'],
         'cast': [{'role': 'rival', 'model': RIVAL, 'pos': a1[0], 'heading': 180.0},
                  {'role': 'green', 'model': BLUE, 'pos': a1[1] if len(a1) > 1 else a1[0], 'heading': 180.0}],
         'steps': [['hide', 'green'],
                   say('rival', T('0410', 'rival_01', 'rival_02')), ['show', 'green'],
                   say('green', T('0410', 'green_01')), say('rival', T('0410', 'rival_03', 'rival_04')),
                   say('green', T('0410', 'green_02')), ['give', 'Shalour Sable', 1, T('0410', 'system_01')[0]],
                   say('green', T('0410', 'green_03')),
                   ['ask', T('0410', 'green_03')[-1], T('0410', 'select_01') + T('0410', 'select_02'),
                    [say('green', T('0410', 'green_04'))], [say('green', T('0410', 'green_05'))]],
                   say('green', T('0410', 'green_06')), ['leave', 'green'],
                   say('rival', T('0410', 'rival_05', 'rival_06')), ['leave', 'rival']]})
    # 0430: the captain's cabin (Let's Go's cabin isn't one of our rooms: the empty cabin t006r0305 stands in).
    cp = floor_spot(assets, 't006r0305', 0, 1)
    pair({'id': '0430', 'where': 't006r0305', 'trigger': {'enter': True}, 'need': ['ev_0330'],
          'cast': [{'role': 'captain', 'model': model('tr0082_00_captain'), 'pos': cp[0], 'heading': 180.0}]},
         lambda dex: [say('captain', T('0430', 'captain_01')), say('', T('0430', 'sys_01', 'sys_03')),
                      say('captain', T('0430', 'captain_02', 'captain_13')),
                      say('', T('0430', P(dex, 'partner_a_01', 'partner_b_01'))),
                      say('captain', T('0430', 'captain_07', 'captain_08', 'captain_14', 'captain_12', 'captain_03',
                                       'captain_04', 'captain_09', 'captain_11')),
                      ['sound', 'lge_hiden_cut_in'], say('', T('0430', 'sys_02')),
                      say('captain', T('0430', 'captain_05', 'captain_15', 'captain_06')),
                      ['mark', 'technique:chop']])
    # 0475: Cerulean's east edge: the rival offers to show you Rock Tunnel (Light Up).
    ce = near(os.path.join(assets, 'world/town004/chunk.json'), 280.0, -275.0, clear=1)
    pair({'id': '0475', 'where': 'town004', 'trigger': {'at': [ce[0], ce[2], 4.0]}, 'need': ['ev_0430'],
          'cast': [{'role': 'rival', 'model': RIVAL, 'pos': [ce[0] - 2.0, 0.0, ce[2]], 'heading': 90.0}]},
         lambda dex: [say('rival', T('0475', 'rival_01', 'rival_02', 'rival_03', 'rival_10')),
                      ['ask', T('0475', 'rival_10')[-1], T('0475', 'select_01') + T('0475', 'select_02'),
                       [say('rival', T('0475', 'rival_04', 'rival_05', 'rival_06', 'rival_07'))],
                       [say('rival', T('0475', 'rival_08', 'rival_09'))]],
                      ['leave', 'rival']])
    # 0520: the Pokémon Tower's upper floor before the Silph Scope: the rival, Cubone, the ghost -> back to 1F (it
    # stops you every time until Giovanni drops the Silph Scope: 0520r).
    t2 = [144.2, 9.5]
    t0 = floor_spot(assets, 't005r03', 0, 1)[0]
    pair({'id': '0520', 'where': 't005r03', 'trigger': {'at': [t2[0] + 1.5, t2[1], 2.5]}, 'need': ['badges:3'],
          'gone': ['TRID_ROCKETBOSS_01'],
          'cast': [{'role': 'rival', 'model': RIVAL, 'pos': [t2[0] + 4.0, 0.0, t2[1]], 'heading': 270.0}]},
         lambda dex: [say('rival', T('0520', 'rival_01', 'rival_02', 'rival_05')),
                      ['poke', 'ghost', 105, [t2[0] + 7.0, 0.0, t2[1]], 270.0, {'ghost': True}],
                      say('rival', T('0520', 'rival_03', 'rival_04')),
                      say('', T('0520', 'karakara_01', 'karakara_02', 'sys_02', 'ghost_01')),
                      say('', T('0520', P(dex, 'partner_a_01', 'partner_b_01'), 'system_01', 'sys_01')),
                      ['go', 't005r03', t0, 180.0]])
    pair({'id': '0520r', 'where': 't005r03', 'trigger': {'at': [t2[0] + 1.5, t2[1], 2.5]}, 'need': ['ev_0520'],
          'gone': ['TRID_ROCKETBOSS_01'], 'repeat': True, 'cast': []},
         lambda dex: [['poke', 'ghost', 105, [t2[0] + 5.0, 0.0, t2[1]], 270.0, {'ghost': True}],
                      say('', T('0520', 'garagara_01', P(dex, 'partner_a_01', 'partner_b_01'), 'system_01',
                                'sys_01')),
                      ['go', 't005r03', t0, 180.0]])
    # 0480: Celadon City: four Rocket Grunts corner you, Lorelei of the Elite Four steps in, takes three and leaves you
    # one. OURS: the place (in front of the Celadon Pokémon Center, on arrival after Rock Tunnel's 0475) and your grunt's
    # team (TRID_ROCKETM_02, the Lv. 29 grunt no other scene uses; Let's Go's own pick for this battle isn't decoded).
    cp = door_out(assets, 'town007', 't007pc01')
    if cp:
        gr = lambda k, dx, dz, h: {'role': k, 'model': GRUNT if k != 'rocketf' else model('tr0056_00_rocketf'),
                                   'pos': [cp[0] + dx, 0.0, cp[2] + dz], 'heading': h}
        add({'id': '0480', 'where': 'town007', 'trigger': {'at': [cp[0], cp[2], 5.0]}, 'need': ['ev_0475'],
             'cast': [gr('rocketm1', -2.2, 2.6, 160.0), gr('rocketm2', 0.0, 3.2, 180.0), gr('rocketm3', 2.2, 2.6, 200.0),
                      gr('rocketf', 0.0, -2.8, 0.0),
                      {'role': 'ice', 'model': model('tr0018_00_ice'), 'pos': [cp[0] - 4.5, 0.0, cp[2] + 0.5],
                       'heading': 90.0}],
             'steps': [say('rocketm1', T('0480', 'msg_main_0480_rocket_m1_01')), say('rocketm2', T('0480', 'msg_main_0480_rocket_m2_01')),
                       say('rocketm3', T('0480', 'msg_main_0480_rocket_m3_01')), say('rocketf', T('0480', 'msg_main_0480_rocket_f1_01')),
                       say('ice', T('0480', 'msg_main_0480_kanna_01', 'msg_main_0480_kanna_02')), say('rocketm1', T('0480', 'msg_main_0480_rocket_m1_02')),
                       say('ice', T('0480', 'msg_main_0480_kanna_03')),
                       ['ask', T('0480', 'msg_main_0480_kanna_11')[-1], T('0480', 'msg_main_0480_select_01') + T('0480', 'msg_main_0480_select_02'),
                        [say('ice', T('0480', 'msg_main_0480_kanna_04'))], [say('ice', T('0480', 'msg_main_0480_kanna_05'))]],
                       ['battle', 'rocketf', trainer(ROMFS, 'TRID_ROCKETM_02')],
                       say('rocketm1', T('0480', 'msg_main_0480_rocket_m1_03')), say('rocketf', T('0480', 'msg_main_0480_rocket_f1_02', 'msg_main_0480_rocket_f1_03')),
                       say('ice', T('0480', 'msg_main_0480_kanna_06', 'msg_main_0480_kanna_12')), say('rocketm1', T('0480', 'msg_main_0480_rocket_m1_04')),
                       ['together', [['leave', 'rocketm1'], ['leave', 'rocketm2'], ['leave', 'rocketm3'],
                                     ['leave', 'rocketf']]],
                       say('ice', T('0480', 'msg_main_0480_kanna_07', 'msg_main_0480_kanna_08', 'msg_main_0480_kanna_09', 'msg_main_0480_kanna_10')),
                       ['leave', 'ice']]})
    # 0600: Brock outside the Celadon Gym: Pewter Crunchies and Tea.
    gc = door_out(assets, 'town007', 't007gym')
    add({'id': '0600', 'where': 'town007', 'trigger': {'at': [gc[0], gc[2], 4.0]}, 'need': ['TRID_GYM04_01'],
         'cast': [{'role': 'rock', 'model': model('tr0008_00_rock'), 'pos': [gc[0] + 2.5, 0.0, gc[2] + 1.0],
                   'heading': 270.0}],
         'steps': [say('rock', T('0600', 'rock_01', 'rock_02', 'rock_03', 'rock_04')),
                   ['give', 'Pewter Crunchies', 1, T('0600', 'sys_01')[0]],
                   say('rock', T('0600', 'rock_05')), ['give', 'Tea', 1, T('0600', 'sys_02')[0]],
                   say('rock', T('0600', 'rock_07', 'rock_06')), ['leave', 'rock']]})
    # 0610: Saffron's gate guards share your Tea (all four gates).
    for g in ('t011g01', 't011g02', 't011g03', 't011g04'):
        add({'id': '0610_' + g, 'where': g, 'trigger': {'talk': 'guard'}, 'need': ['key:Tea'],
             'cast': [],
             'steps': [say('guard', T('0610', 'guard_01', 'guard_02', 'guard_03', 'guard_06', 'guard_07'))]})
    # 0690: Lavender: Jessie and James take a Cubone for the Rocket Game Corner; a witness; (after the hideout) his
    # thanks; at the Game Corner they look for the poster (0690c) and the switch behind it opens the way (0710).
    lt = door_out(assets, 'town005', 't005r03')
    lav = near(os.path.join(assets, 'world/town005/chunk.json'), lt[0] - 4.0, lt[2] + 3.0, clear=1)
    add({'id': '0690', 'where': 'town005', 'trigger': {'at': [lt[0], lt[2], 6.0]},
         'any': ['TRID_PRIVAL_05', 'TRID_ERIVAL_05'],
         'cast': [{'role': 'musashi', 'model': JESS, 'pos': [lt[0] - 1.0, 0.0, lt[2] + 1.0], 'heading': 180.0},
                  {'role': 'kojiro', 'model': JAMES, 'pos': [lt[0] + 1.0, 0.0, lt[2] + 1.0], 'heading': 180.0},
                  {'role': 'young_m', 'model': model('tr0059_00_youngm'), 'pos': lav, 'heading': 90.0}],
         'steps': [['poke', 'cubone', 104, [lt[0], 0.0, lt[2] + 2.0], 180.0],
                   say('musashi', T('0690', 'musashi_01', 'musashi_02')), say('kojiro', T('0690', 'kojiro_01')),
                   say('musashi', T('0690', 'musashi_03')), say('kojiro', T('0690', 'kojiro_02')),
                   say('musashi', T('0690', 'musashi_04')), say('', T('0690', 'karakara_01')),
                   say('musashi', T('0690', 'musashi_08')), say('', T('0690', 'karakara_02')),
                   say('musashi', T('0690', 'all_01')),
                   ['together', [['leave', 'musashi'], ['leave', 'kojiro'], ['leave', 'cubone']]],
                   say('young_m', T('0690', 'young_m_01', 'young_m_02', 'young_m_03', 'young_m_04'))]})
    add({'id': '0690b', 'where': 'town005', 'trigger': {'at': [lav[0], lav[2], 3.0]}, 'need': ['TRID_ROCKETBOSS_01'],
         'cast': [{'role': 'young_m', 'model': model('tr0059_00_youngm'), 'pos': lav, 'heading': 90.0}],
         'steps': [say('young_m', T('0690', 'young_m_05', 'young_m_06')), ['give', 3, 20, T('0690', 'system_01')[0]],
                   say('young_m', T('0690', 'young_m_07'))]})
    gcr = floor_spot(assets, 't007r06', 0, 2)
    add({'id': '0690c', 'where': 't007r06', 'trigger': {'enter': True}, 'need': ['ev_0690'],
         'cast': [{'role': 'musashi', 'model': JESS, 'pos': gcr[0], 'heading': 0.0},
                  {'role': 'kojiro', 'model': JAMES, 'pos': gcr[1] if len(gcr) > 1 else gcr[0], 'heading': 0.0}],
         'steps': [say('musashi', T('0690', 'musashi_05')), say('kojiro', T('0690', 'kojiro_03')),
                   say('musashi', T('0690', 'musashi_06')), say('kojiro', T('0690', 'kojiro_04')),
                   say('musashi', T('0690', 'musashi_07')), say('kojiro', T('0690', 'kojiro_05')),
                   say('', T('0690', 'nyasu_01')), ['leave', 'musashi'], ['leave', 'kojiro']]})
    add({'id': '0710', 'where': 't007r06', 'trigger': {'at': [4.0, 3.2, 1.6]}, 'need': ['ev_0690c'], 'cast': [],
         'steps': [say('', T('0710', 'sys_01')), ['sound', 'lge_door_auto_open'], say('', T('0710', 'sys_02'))]})
    # 0715 + 0716: the hideout's Lift Key: the Grunt throws it up into the pipes, your partner climbs and fetches it,
    # overhearing Giovanni and Archer.
    pair({'id': '0715', 'where': 't007r08', 'trigger': {'talk': 'rocketm'}, 'need': [],
          'cast': []},
         lambda dex: [say('rocketm', T('0715', 'rocketm_01', 'rocketm_02', 'rocketm_03', 'rocketm_04', 'rocketm_05',
                                       'rocketm_06')),
                      say('', T('0716', 'system_01', P(dex, 'partner_a_01', 'partner_b_01'), 'system_02', 'system_03',
                                'system_04', 'system_05')),
                      ['partner', False], ['poke', 'buddy', dex, 'player', 0.0],
                      say('', T('0716', P(dex, 'partner_a_02', 'partner_b_02'), 'system_06', 'system_07')),
                      ['hop', 'buddy', [0.7, 0.5, 0.0]], ['hop', 'buddy', [0.6, 1.4, 0.2]],
                      say('', T('0716', 'system_08')),
                      ['hop', 'buddy', [1.4, 0.0, 0.0]], ['hop', 'buddy', [1.4, 0.0, 0.0]], ['vanish', 'buddy'],
                      say('', T('0716', 'aporo_03', 'karakara_01', 'sakaki_01', 'aporo_01', 'aporo_02', 'system_09',
                                P(dex, 'partner_a_03', 'partner_b_03'), 'system_10')),
                      ['poke', 'buddy', dex, 'player', 0.0, {'up': 1.9}], ['hop', 'buddy', [0.0, -1.9, -0.6]],
                      say('', T('0716', 'system_11')), ['remove', 'buddy'], ['partner', True],
                      ['give', 'Lift Key', 1, T('0716', 'system_12')[0]]])
    # 0720: Jessie and James before the boss (Let's Go's teams WROCKETM_02 / WROCKETK_02).
    h2 = floor_spot(assets, 't007r08', 2, 2)
    pair({'id': '0720', 'where': 't007r08', 'trigger': {'at': [h2[0][0], h2[0][2], 4.0]}, 'need': ['ev_0715'],
          'cast': [{'role': 'musashi', 'model': JESS, 'pos': h2[0], 'heading': 180.0},
                   {'role': 'kojiro', 'model': JAMES, 'pos': h2[1] if len(h2) > 1 else h2[0], 'heading': 180.0}]},
         lambda dex: [say('musashi', T('0720', 'musashi_01', 'musashi_04')),
                      ['ask', T('0720', 'musashi_04')[-1], T('0720', 'select_01') + T('0720', 'select_02'),
                       [say('musashi', T('0720', 'musashi_05'))], [say('musashi', T('0720', 'musashi_06'))]],
                      say('musashi', T('0720', 'musashi_07')), say('kojiro', T('0720', 'kojiro_01')),
                      ['battle', 'musashi', trainer(ROMFS, 'TRID_WROCKETM_02')],
                      ['battle', 'kojiro', trainer(ROMFS, 'TRID_WROCKETK_02')],
                      say('musashi', T('0720', 'musashi_02')), say('kojiro', T('0720', 'kojiro_02')),
                      say('', T('0720', P(dex, 'poke_01_01', 'poke_02_01'))), say('kojiro', T('0720', 'kojiro_03')),
                      say('musashi', T('0720', 'musashi_03')), ['leave', 'musashi'], ['leave', 'kojiro']])
    # 0750 + 0760: Lavender after the hideout: Cubone's mother; the rival goes to the tower and asks you along.
    add({'id': '0750', 'where': 'town005', 'trigger': {'at': [lt[0], lt[2], 6.0]}, 'need': ['TRID_ROCKETBOSS_01'],
         'cast': [{'role': 'rival', 'model': RIVAL, 'pos': [lt[0] - 1.2, 0.0, lt[2] + 1.0], 'heading': 0.0},
                  {'role': 'youngf', 'model': model('tr0060_00_youngf'), 'pos': [lt[0] + 1.2, 0.0, lt[2] + 1.0],
                   'heading': 0.0}],
         'steps': [say('rival', T('0750', 'rival_01')), say('youngf', T('0750', 'youngf_01')),
                   say('rival', T('0750', 'rival_02')), say('youngf', T('0750', 'youngf_02')),
                   say('rival', T('0750', 'rival_03')), ['leave', 'rival'], ['leave', 'youngf']]})
    add({'id': '0760', 'where': 't005r03', 'trigger': {'enter': True}, 'need': ['ev_0750'],
         'cast': [{'role': 'rival', 'model': RIVAL, 'pos': t0, 'heading': 180.0}],
         'steps': [say('rival', T('0760', 'rival_01')), ['choose', ['Yes', 'Not yet']],
                   say('rival', T('0760', 'rival_02', 'rival_04')), ['leave', 'rival']]})
    # 0800 + 0805: the Silph Scope shows the ghosts; Marowak's spirit at the top, calmed.
    pair({'id': '0800', 'where': 't005r03', 'trigger': {'at': [t2[0] + 1.5, t2[1], 2.5]}, 'need': ['ev_0760'],
          'cast': [{'role': 'rival', 'model': RIVAL, 'pos': [t2[0] + 1.0, 0.0, t2[1] + 1.2], 'heading': 90.0}]},
         lambda dex: [['poke', 'ghost', 92, [t2[0] + 6.0, 0.0, t2[1]], 270.0, {'ghost': True, 'up': 0.4}],
                      say('rival', T('0800', 'rival_01', 'rival_02')), ['reveal', 'ghost'], say('', T('0800', 'sys_01')),
                      say('rival', T('0800', 'rival_03', 'rival_04')), ['leave', 'rival']])
    t5 = floor_spot(assets, 't005r03', 5, 2)
    add({'id': '0805', 'where': 't005r03', 'trigger': {'at': [t5[0][0], t5[0][2], 4.0]}, 'need': ['ev_0800'],
         'cast': [{'role': 'rival', 'model': RIVAL, 'pos': t5[1] if len(t5) > 1 else t5[0], 'heading': 0.0}],
         'steps': [['poke', 'ghost', 105, near(os.path.join(assets, 't005r03/'), t5[0][0], t5[0][2] - 3.5, clear=1), 0.0,
                    {'ghost': True}],
                   say('', T('0805', 'poke_01_01', 'poke_01_02')), say('rival', T('0805', 'rival_01', 'rival_10')),
                   ['reveal', 'ghost'], say('', T('0805', 'sys_01', 'sys_02')), ['vanish', 'ghost'], say('rival', T('0805', 'rival_02')),
                   say('', T('0805', 'poke_02_01')), say('rival', T('0805', 'rival_03')), ['leave', 'rival']]})
    # 0890: Silph Co.'s door: Jessie and James get past the guard.
    sd = door_out(assets, 'town011', 't011r04')
    add({'id': '0890', 'where': 'town011', 'trigger': {'at': [sd[0], sd[2], 6.0]}, 'need': ['TRID_WROCKETM_03'],
         'cast': [{'role': 'musashi', 'model': JESS, 'pos': [sd[0] - 1.2, 0.0, sd[2]], 'heading': 180.0},
                  {'role': 'kojiro', 'model': JAMES, 'pos': [sd[0] + 1.2, 0.0, sd[2]], 'heading': 180.0},
                  {'role': 'rocketm', 'model': GRUNT, 'pos': [sd[0], 0.0, sd[2] - 1.2], 'heading': 0.0}],
         'steps': [say('musashi', T('0890', 'musasi_01')), say('rocketm', T('0890', 'rocketm_01')),
                   say('kojiro', T('0890', 'kojiro_01')), say('musashi', T('0890', 'musasi_02', 'musasi_03')),
                   ['fall', 'rocketm'], say('', T('0890', 'stop_02')),
                   ['leave', 'musashi'], say('kojiro', T('0890', 'kojiro_02')),
                   ['leave', 'kojiro'], say('', T('0890', 'stop_03'))]})
    # 0910: Silph Co.: Archer meets you again; a Grunt drops the Card Key.
    s0 = floor_spot(assets, 't011r04', 0, 3)
    add({'id': '0910', 'where': 't011r04', 'trigger': {'at': [s0[0][0], s0[0][2], 5.0]}, 'need': ['TRID_GREEN_01'],
         'cast': [{'role': 'rocketcheif', 'model': model('tr0085_00_rocketcheif'), 'pos': s0[0], 'heading': 180.0},
                  {'role': 'rocketf', 'model': model('tr0056_00_rocketf'), 'pos': s0[1] if len(s0) > 1 else s0[0]},
                  {'role': 'rival', 'model': RIVAL, 'pos': s0[2] if len(s0) > 2 else s0[0]}],
         'steps': [say('rocketcheif', T('0910', 'rocketchief_01')), say('rocketf', T('0910', 'rocketf_01')),
                   say('rival', T('0910', 'rival_01')), say('rocketcheif', T('0910', 'rocketchief_02')),
                   say('rival', T('0910', 'rival_03')), say('rocketf', T('0910', 'rocketf_03')),
                   say('rocketcheif', T('0910', 'rocketchief_03', 'rocketchief_04')), ['leave', 'rocketcheif'],
                   say('rocketf', T('0910', 'rocketf_04')), ['leave', 'rocketf'],
                   say('rival', T('0910', 'rival_04', 'rival_05')),
                   ['give', 'Card Key', 1, T('0910', 'sys_01')[0]], say('rival', T('0910', 'rival_06')),
                   ['leave', 'rival']]})
    # 0960: outside Silph after Giovanni: the rival.
    add({'id': '0960', 'where': 'town011', 'trigger': {'at': [sd[0], sd[2], 6.0]}, 'need': ['TRID_ROCKETBOSS_02'],
         'cast': [{'role': 'rival', 'model': RIVAL, 'pos': [sd[0] + 1.5, 0.0, sd[2] + 1.0], 'heading': 270.0}],
         'steps': [say('rival', T('0960', 'rival_01', 'rival_02', 'rival_03', 'rival_07', 'rival_08', 'rival_04',
                                  'rival_05', 'rival_06')), ['leave', 'rival']]})
    # 1010: the Lapras man teaches Sea Skim (OURS: in the empty Fuchsia house t008r02).
    lp = floor_spot(assets, 't008r02', 0, 1)
    pair({'id': '1010', 'where': 't008r02', 'trigger': {'enter': True}, 'need': ['badges:4'],
          'cast': [{'role': 'muscle', 'model': model('tr0062_00_muscle'), 'pos': lp[0], 'heading': 180.0}]},
         lambda dex: [say('muscle', T('1010', 'muscle_n_01', 'muscle_n_09')), say('', T('1010', 'poke_n_01')),
                      say('muscle', T('1010', 'muscle_n_02', 'muscle_n_03', 'muscle_n_10', 'muscle_n_04',
                                      'muscle_n_11')),
                      say('', T('1010', P(dex, 'partner_a_01', 'partner_b_01'))),
                      say('muscle', T('1010', 'muscle_n_05', 'muscle_n_12')),
                      say('', T('1010', P(dex, 'partner_a_02', 'partner_b_02'))),
                      say('muscle', T('1010', 'muscle_n_06')), ['sound', 'lge_hiden_cut_in'],
                      say('', T('1010', 'sys_n_01')), say('muscle', T('1010', 'muscle_n_07', 'muscle_n_13',
                                                                       'muscle_n_08')),
                      ['mark', 'technique:surf']])
    # 1020: outside GO Park: Jessie and James dig up the warden's Gold Teeth and push them on you.
    gp = door_out(assets, 'town008', 's001r01')
    add({'id': '1020', 'where': 'town008', 'trigger': {'at': [gp[0], gp[2], 5.0]}, 'need': ['badges:4'],
         'cast': [{'role': 'musashi', 'model': JESS, 'pos': [gp[0] - 1.2, 0.0, gp[2] + 1.5], 'heading': 0.0},
                  {'role': 'kojiro', 'model': JAMES, 'pos': [gp[0] + 1.2, 0.0, gp[2] + 1.5], 'heading': 0.0}],
         'steps': [say('musashi', T('1020', 'musashi_01')), say('kojiro', T('1020', 'kojiro_01')),
                   say('', T('1020', 'nyasu_01')), say('musashi', T('1020', 'musashi_02', 'musashi_09')),
                   say('kojiro', T('1020', 'kojiro_03')), say('musashi', T('1020', 'musashi_03', 'musashi_04',
                                                                            'musashi_05')),
                   say('kojiro', T('1020', 'kojiro_05')), say('musashi', T('1020', 'musashi_07')),
                   ['give', 'Gold Teeth', 1, T('1020', 'sys_02')[0]], say('kojiro', T('1020', 'kojiro_06')),
                   say('musashi', T('1020', 'musashi_08')), ['leave', 'musashi'], ['leave', 'kojiro']]})
    # 1025: the warden's house (OURS: t008r05): his teeth back, Strong Push.
    wp = floor_spot(assets, 't008r05', 0, 1)
    add({'id': '1025', 'where': 't008r05', 'trigger': {'enter': True}, 'need': ['key:Gold Teeth'],
         'cast': [{'role': 'safari', 'model': model('tr0081_00_safari'), 'pos': wp[0], 'heading': 180.0}],
         'steps': [say('safari', T('1025', 'safari_08', 'safari_09', 'safari_10')),
                   say('', T('1025', 'sys_01', 'sys_02')), ['take', 20877],
                   ['sayg', 'safari', T('1025', 'safari_01', 'safari_07', 'safari_11', 'safari_13'),
                    T('1025', 'safari_02', 'safari_07', 'safari_12', 'safari_13')],
                   say('safari', T('1025', 'safari_03', 'safari_14', 'safari_15')), ['sound', 'lge_hiden_cut_in'],
                   ['sayg', 'safari', T('1025', 'safari_04', 'safari_06'), T('1025', 'safari_05', 'safari_06')],
                   ['mark', 'technique:push']]})
    # 1220: Viridian: the girl picking flowers (after the seventh Badge).
    vf = near(os.path.join(assets, 'world/town002/chunk.json'), 20.0, -60.0, clear=1)
    pair({'id': '1220', 'where': 'town002', 'trigger': {'at': [vf[0], vf[2], 3.5]}, 'need': ['badges:7'],
          'cast': [{'role': 'young_f', 'model': model('tr0058_00_childf'), 'pos': vf, 'heading': 0.0}]},
         lambda dex: [say('', T('1220', P(dex, 'partner_a_01', 'partner_b_01'))),
                      say('young_f', T('1220', 'young_f_01', 'young_f_02', 'young_f_03', 'young_f_04', 'young_f_05',
                                       'young_f_06'))])
    # 1450: the Pokémon League's door: you and your partner look up at it.
    ld = door_out(assets, 'town010', 't010champ')
    pair({'id': '1450', 'where': 'town010', 'trigger': {'at': [ld[0], ld[2], 3.0]}, 'need': ['badges:8'], 'cast': []},
         lambda dex: [say('', T('1450', 'sys_01', P(dex, 'partner_a_01', 'partner_b_01'))),
                      ['choose', T('1450', 'select_01') + T('1450', 'select_02') + T('1450', 'select_03')],
                      say('', T('1450', P(dex, 'partner_a_02', 'partner_b_02')))])
    # 2000: after the League, the rival calls at your house and comes up (as in the morning), then the rematch.
    pair({'id': '2000', 'where': 't001r01', 'trigger': {'enter': True}, 'need': ['champion'],
          'cast': [{'role': 'rival', 'model': RIVAL, 'pos': [67.5, 0.0, 2.3], 'heading': 180.0}]},
         lambda dex: [['hide', 'rival'], say('', T('2000', 'rival_01', 'rival_02')), ['sound', 'lge_stairs'],
                      ['show', 'rival'], ['walk', 'rival', [66.3, 4.6]], ['face', 'player', 'rival'],
                      say('rival', T('2000', 'rival_03', 'rival_09')),
                      ['battle', 'rival', rv('09', dex)],
                      say('rival', T('2000', 'rival_04')),
                      ['ask', T('2000', 'rival_04')[-1], T('2000', 'sel_01') + T('2000', 'sel_02'),
                       [say('rival', T('2000', 'rival_05'))], [say('rival', T('2000', 'rival_06'))]],
                      say('rival', T('2000', 'rival_07', 'rival_10', 'rival_08', 'rival_11')),
                      ['walk', 'rival', [67.5, 2.3]], ['sound', 'lge_stairs'], ['remove', 'rival']])
    # 2010: Ronny from Route 1 brings news of the Master Trainers (outside your house, once you're Champion).
    hd = door_out(assets, 'town001', 't001r01')
    pair({'id': '2010', 'where': 'town001', 'trigger': {'at': [hd[0], hd[2], 3.0]}, 'need': ['ev_2000'],
          'cast': [{'role': 'shortpants', 'model': model('tr0027_00_shortpants'), 'pos': [hd[0] + 1.5, 0.0, hd[2] + 1.5],
                    'heading': 270.0}]},
         lambda dex: [say('', T('2010', 'system_01', 'system_02')),
                      say('shortpants', T('2010', 'shortpants_01', 'shortpants_02', 'shortpants_03', 'shortpants_04',
                                          P(dex, 'shortpants_11', 'shortpants_12'), 'shortpants_05', 'shortpants_06')),
                      ['ask', T('2010', 'shortpants_06')[-1],
                       T('2010', 'select_01') + T('2010', 'select_02') + T('2010', 'select_03') + T('2010', 'select_04'),
                       [say('shortpants', T('2010', 'shortpants_07'))], [say('shortpants', T('2010', 'shortpants_08'))],
                       [say('shortpants', T('2010', 'shortpants_09'))], []],
                      say('shortpants', T('2010', 'shortpants_10')), ['leave', 'shortpants']])
    return out


def door_out(assets, chunk, dest):
    """Where you stand when you come out of `dest` in an outdoor chunk (its door, 1.5 m out)."""
    c = json.load(open(os.path.join(assets, 'world', chunk, 'chunk.json')))
    for d in c.get('doors', []):
        if d.get('dest') == dest:
            p = d['pos']
            return near(os.path.join(assets, 'world', chunk, 'chunk.json'), p[0], p[2] + 1.6)
    return None


def captain_room(assets):
    for r in sorted(os.listdir(assets)):
        if r.startswith('t006r03') and os.path.isfile(os.path.join(assets, r, 'map.json')):
            m = json.load(open(os.path.join(assets, r, 'map.json')))
            if any(p.get('role') == 'captain' for p in m.get('people', [])):
                return r
    return None


def tower_top(assets, tr):
    p = tr['TRID_WROCKETM_03']['pos']
    return [p[0], p[2] - 3.0, 3.0]


def fuji_spot(assets, tr):
    p = tr['TRID_WROCKETM_03']['pos']
    return near(os.path.join(assets, 't005r03/'), p[0], p[2] - 6.0)


# The places' own people a story scene stands in for (one person per role): Let's Go keeps them for its event scripts.
RULES = {
    't001r03': [{'role': 'rival', 'gone': ['ev_0030']},               # "Professor Oak isn't here" -> until he's back
                {'role': 'doctor', 'need': ['ev_0030']}],             # Oak's out on Route 1 until 0030
    't005r03': [{'role': 'rival', 'need': ['never']}],                # the story's rival (0510) stands in
    't006r0302': [{'role': 'rival', 'need': ['never']}],              # the S.S. Anne rival = the story's (0420)
    't002gym': [{'role': 'green', 'need': ['never']}],                # Blue at the Gym = the story's (1230)
    'town002': [{'role': 'musashi', 'gone': ['badges:1']}, {'role': 'kojiro', 'gone': ['badges:1']}],
    't002fs01': [{'role': 'trainer', 'need': ['never']}],             # an empty spot (no team, no lines)
    't011r04': [{'role': 'rival', 'need': ['never']}, {'role': 'rocketcheif', 'need': ['never']}],  # = the story's
    't010champ': [{'role': 'doctor', 'at': [214.0, 77.2], 'need': ['TRID_BIGFOUR04_01']}],  # Oak after Lance only
}

# Story people's place in the story (lge_story.py put them all out at once): trainer id / once id -> after marks.
GATES = {
    'TRID_PRIVAL_02': None, 'TRID_ERIVAL_02': None,                    # now events 0150 / 0160 / 0060
    'TRID_PRIVAL_03': None, 'TRID_ERIVAL_03': None,
    'TRID_PRIVAL_01': None, 'TRID_ERIVAL_01': None,
    'TRID_WROCKETM_01': None, 'TRID_WROCKETK_01': None,                # event 0190

    'rival_0300': ['ev_0190'],
    'TRID_PRIVAL_04': ['ev_0320'], 'TRID_ERIVAL_04': ['ev_0320'],
    'rival_0355': ['badges:2'],
    'TRID_PRIVAL_05': ['badges:3'], 'TRID_ERIVAL_05': ['badges:3'],
    'TRID_ROCKETLEADER_01': ['badges:3'],
    'TRID_WROCKETM_03': ['ev_0805'], 'TRID_WROCKETK_03': ['ev_0805'],
    'TRID_PRIVAL_06': ['TRID_WROCKETM_03'], 'TRID_ERIVAL_06': ['TRID_WROCKETM_03'], 'TRID_GREEN_01': ['TRID_WROCKETM_03'],
    'TRID_ROCKETLEADER_02': ['TRID_WROCKETM_03'], 'TRID_WROCKETM_04': ['TRID_WROCKETM_03'],
    'TRID_WROCKETK_04': ['TRID_WROCKETM_03'], 'TRID_ROCKETBOSS_02': ['TRID_WROCKETM_03'],
    'TRID_PRIVAL_07': ['badges:8'], 'TRID_ERIVAL_07': ['badges:8'],
    'TRID_PRIVAL_09': None, 'TRID_ERIVAL_09': None,                    # event 2000
}


def main():
    global ROMFS
    romfs, assets = sys.argv[1], sys.argv[2]
    ROMFS = romfs
    sp = os.path.join(assets, 'story.json')
    story = json.load(open(sp))
    # lge_story.py's own output, kept beside the assets folder (not shipped): this tool always starts from it
    base = os.path.join(os.path.dirname(os.path.abspath(assets)), 'story_base.json')
    if 'events' not in story:
        json.dump(story, open(base, 'w'), ensure_ascii=False)
    else:
        story = json.load(open(base))
    T = Text(romfs)
    story['events'] = events(T, story, assets)
    story['items'] = item_table(romfs)
    item_gives(story['events'])
    for e in story['events']:                       # every cast spot on walkable floor (the place's own walk grid)
        f = os.path.join(assets, e['where'], 'map.json')
        f = f if os.path.isfile(f) else os.path.join(assets, 'world', e['where'], 'chunk.json')
        at = e.get('trigger', {}).get('at')
        for c in e.get('cast', []):
            if not c.get('reuse') and not c.get('free'):     # free = off this place's grid (Route 1's grass)
                cx, cz = c['pos'][0], c['pos'][2]
                if at and math.hypot(cx - at[0], cz - at[1]) < 2.0:   # nobody starts where you walk in (on top of you)
                    dx, dz = cx - at[0], cz - at[1]
                    d = math.hypot(dx, dz) or 1.0
                    if d < 0.3:
                        dx, dz, d = 1.0, 0.0, 1.0
                    cx, cz = at[0] + dx / d * 2.4, at[1] + dz / d * 2.4
                x, _, z = near(f, cx, cz, clear=1)
                c['pos'] = [x, c['pos'][1], z]
    story['rules'] = RULES
    dropped = 0
    for place in ('rooms', 'world'):
        for k, ps in story.get(place, {}).items():
            keep = []
            for p in ps:
                gid = (p.get('trainer') or {}).get('id') or p.get('once')
                if gid in GATES:
                    if GATES[gid] is None:
                        dropped += 1
                        continue                       # this scene is an event now
                    p['need'] = GATES[gid]
                keep.append(p)
            ps[:] = keep
    json.dump(story, open(sp, 'w'), ensure_ascii=False)
    print('events: %d (%d scenes now events), rules for %d places' % (len(story['events']), dropped, len(RULES)))
    audit(story, assets)


def audit(story, assets):
    """One person per role: list every place where two people of the same model could stand at once."""
    import glob
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
    issues = []
    places = {}
    for f in glob.glob(os.path.join(assets, '*/map.json')) + glob.glob(os.path.join(assets, 'world/*/chunk.json')):
        k = os.path.basename(os.path.dirname(f))
        try:
            places[k] = json.load(open(f)).get('people', [])
        except Exception:
            pass
    story_models = {}
    for place in ('rooms', 'world'):
        for k, ps in story.get(place, {}).items():
            for p in ps:
                story_models.setdefault(k, []).append(p)
    STORYISH = {'rival', 'green', 'doctor', 'musashi', 'kojiro', 'rocketboss', 'rocketcheif', 'fuji'}
    for k, ps in places.items():
        own = [p for p in ps if p.get('role') in STORYISH and not any(
            r['role'] == p.get('role') for r in RULES.get(k, []))]
        for p in own:
            if any(q.get('model') == p.get('model') for q in story_models.get(k, [])):
                issues.append('%s: own %s at %s and a story %s' % (k, p.get('role'), p.get('pos'), p.get('model')))
        for e in story.get('events', []):
            if e['where'] == k:
                for c in e.get('cast', []):
                    if not c.get('reuse') and any(p.get('model') == c['model'] for p in own):
                        issues.append('%s: event %s brings a %s while the place has its own' % (k, e['id'], c['role']))
    print('duplicate check: %d issue(s)' % len(issues))
    for i in issues:
        print('  ', i)


if __name__ == '__main__':
    main()
