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
    ev.append({'id': '0030', 'where': 'town001', 'trigger': {'at': [20.5, 1.2, 2.2]}, 'need': [],
               'cast': [{'role': 'doctor', 'model': OAK, 'pos': [20.5, 0.0, -7.0], 'heading': 0.0, 'free': True}],
               'steps': [say('doctor', T('0030', 'new_doctor_01', 'new_doctor_09')),
                         ['walk', 'doctor', [20.5, -0.6]],
                         say('doctor', T('0030', 'new_doctor_02', 'new_doctor_10', 'new_doctor_03', 'new_doctor_04',
                                         'new_doctor_06', 'new_doctor_07')),
                         ['go', 't001r03', [6.0, 0.0, 9.0], 180.0]]})
    # 0050 + 0055: in the lab, the rival takes the other Pokémon; Oak gives you both a Pokédex.
    both({'id': '0050', 'where': 't001r03', 'trigger': {'enter': True}, 'need': ['ev_0030'],
          'cast': [{'role': 'doctor', 'model': OAK, 'pos': [6.35, 0.0, 3.66], 'heading': 0.0, 'reuse': True},
                   {'role': 'rival', 'model': RIVAL, 'pos': [7.8, 0.0, 5.4], 'heading': 270.0}]},
         lambda dex: [['player', [5.6, 6.2]],
                      say('doctor', T('0050', 'new_doctor_01')),
                      say('rival', T('0050', 'rival_02', 'sys_03', 'rival_03')),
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
                         say('clerk', T('0100', 'clerkm_03'))]})
    # 0110: Oak gets his parcel; the rival comes in; Razz Berries for both.
    both({'id': '0110', 'where': 't001r03', 'trigger': {'enter': True}, 'need': ['ev_0100'],
          'cast': [{'role': 'doctor', 'model': OAK, 'pos': [6.35, 0.0, 3.66], 'heading': 0.0, 'reuse': True},
                   {'role': 'rival', 'model': RIVAL, 'pos': [6.0, 0.0, 11.2], 'heading': 180.0}]},
         lambda dex: [['player', [5.6, 5.6]],
                      say('doctor', T('0110', 'doctor_01', 'doctor_14', 'doctor_02', 'doctor_03')),
                      say('', T('0110', 'sys_01')),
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
                         say('green', T('1210', 'green_09', 'green_10')),
                         say('doctor', T('1210', 'doctor_07')),
                         say('rival', T('1210', 'rival_05')),
                         ['leave', 'green'], ['leave', 'rival']]})
    return [e for e in ev if e.get('where')]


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
    'TRID_WROCKETM_01': ['badges:1'], 'TRID_WROCKETK_01': ['badges:1'],
    'rival_0300': ['TRID_WROCKETM_01'],
    'TRID_PRIVAL_04': ['ev_0320'], 'TRID_ERIVAL_04': ['ev_0320'],
    'rival_0355': ['badges:2'],
    'TRID_PRIVAL_05': ['badges:3'], 'TRID_ERIVAL_05': ['badges:3'],
    'TRID_ROCKETLEADER_01': ['badges:3'],
    'TRID_WROCKETM_03': ['TRID_ROCKETBOSS_01'], 'TRID_WROCKETK_03': ['TRID_ROCKETBOSS_01'],
    'TRID_PRIVAL_06': ['TRID_WROCKETM_03'], 'TRID_ERIVAL_06': ['TRID_WROCKETM_03'], 'TRID_GREEN_01': ['TRID_WROCKETM_03'],
    'TRID_ROCKETLEADER_02': ['TRID_WROCKETM_03'], 'TRID_WROCKETM_04': ['TRID_WROCKETM_03'],
    'TRID_WROCKETK_04': ['TRID_WROCKETM_03'], 'TRID_ROCKETBOSS_02': ['TRID_WROCKETM_03'],
    'TRID_PRIVAL_07': ['badges:8'], 'TRID_ERIVAL_07': ['badges:8'],
    'TRID_PRIVAL_09': ['champion'], 'TRID_ERIVAL_09': ['champion'],
}


def main():
    romfs, assets = sys.argv[1], sys.argv[2]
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
    for e in story['events']:                       # every cast spot on walkable floor (the place's own walk grid)
        f = os.path.join(assets, e['where'], 'map.json')
        f = f if os.path.isfile(f) else os.path.join(assets, 'world', e['where'], 'chunk.json')
        for c in e.get('cast', []):
            if not c.get('reuse') and not c.get('free'):     # free = off this place's grid (Route 1's grass)
                x, _, z = near(f, c['pos'][0], c['pos'][2], clear=1)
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
