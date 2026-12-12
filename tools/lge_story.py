#!/usr/bin/env python3
"""The "Pokémon" app's story people: Kanto's eight Gym Leaders, the Elite Four, the Champion and the Hall of Fame,
straight from Let's Go Eevee -> <out>/story.json + their models (chara/npc_<pack>.glb).

    python3 tools/lge_story.py <Let's Go romfs> <out dir (pokemon/assets/v1)>

What comes from Let's Go:
- teams, names, prize class: the trainer tables (bin/trainer: id hash table -> trainer_data / trainer_poke / trname), the
  same reading as tools/lge_people.py (TRID_GYM01_01 Brock ... TRID_BIGFOUR04_01 Lance, TRID_PRIVAL_08 / ERIVAL_08 the
  rival as Champion: PRIVAL = the rival who took Eevee, so it's the one you face when your partner is Pikachu);
- where they stand: the first section-1 spot of each Gym / League room in placement.gfpak (the leader's own spot, facing
  the door; picked by hand per room below, coordinates in cm as Let's Go has them);
- what they say: the story text banks (bin/message/English/script/main_event_8000..8200, 1500, 1510; labels picked by
  hand per leader below: intro before the battle, the badge lines after it, the line for talking again), plus
  trmsg's _TRMSG_FIGHT_LOSE where Let's Go's battle text is the right line;
- the locks: the Pokémon League lets you in with eight Badges (Let's Go's Route 23 guards, main_event_1400 guard_16),
  each Elite Four room's far door opens once its Trainer is beaten (Let's Go walks you through by script).
OURS: the Viridian Gym opens at seven Badges (Let's Go keeps it shut until the story reaches it; the line is ours),
Blaine skips his quiz, the Hall of Fame sends you home to Pallet, no rematch teams yet (TRID_GYM0N_02 are there).
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import la_gfpak            # noqa: E402
import swsh_models         # noqa: E402
from lge_kanto_towns import read_text, pages      # noqa: E402
from lge_kanto_people import ahtb                 # noqa: E402

MOTIONS = {'idle': ['fi0001_wait01_loop'], 'walk': ['fi0010_walk01_loop'], 'speak': ['fi0025_speak01_loop']}
BADGES = ['Boulder Badge', 'Cascade Badge', 'Thunder Badge', 'Rainbow Badge', 'Soul Badge', 'Marsh Badge',
          'Volcano Badge', 'Earth Badge']

# room, trainer id, text bank, speaker prefix, spot (cm), heading, model pack, badge, intro / win / after label numbers
LEADERS = [
    ('t003gym', 'TRID_GYM01_01', '8000', 'rock', (548, 130, -900), 0, 'tr0008_00_rock', 0,
     ['01', '06', '07', '08', '09'], ['02', 'sys_01'], ['05']),
    ('t004gym', 'TRID_GYM02_01', '8010', 'water', (850, 0, -850), 0, 'tr0009_00_water', 1,
     ['01', '05', '06', '07', '08'], ['02', 'sys_01'], ['04']),
    ('t006gym', 'TRID_GYM03_01', '8020', 'volt', (550, 25, -1220), 0, 'tr0010_00_volt', 2,
     ['01', '07', '08', '09', '10'], ['02', 'sys_01'], ['06']),
    ('t007gym', 'TRID_GYM04_01', '8030', 'grass', (0, 50, 650), 0, 'tr0011_00_grass', 3,
     ['01', '06', '07', '08', '09', '10', '11'], ['02', 'sys_01'], ['05']),
    ('t008gym', 'TRID_GYM06_01', '8050', 'poison', (550, 85, 5), 0, 'tr0012_00_poison', 4,
     ['01', '06', '07', '08'], ['02', 'sys_01'], ['05']),
    ('t011gym', 'TRID_GYM05_01', '8040', 'esper', (0, 1600, -900), 0, 'tr0013_00_esper', 5,
     ['01', '06', '07', '08'], ['02', 'sys_01'], ['05']),
    ('t009gym', 'TRID_GYM07_01', '8060', 'fire', (1200, 36, -300), -45, 'tr0014_00_fire', 6,
     ['26', '27', '28'], ['23', 'sys_08'], ['22']),
    ('t002gym', 'TRID_GYM08_01', '8070', 'rocketboss', (750, 0, -1850), 0, 'tr0015_00_rocketboss', 7,
     ['01', '06', '07', '08', '09'], ['02', 'sys_01', '10'], ['05', '13']),
]
# The Elite Four: their rooms are floors of t010champ, side by side; you come in at z 89.5 and leave by the door at 78.2.
ELITE = [
    ('TRID_BIGFOUR01_01', '8100', 'ice', (750, 0, 8120), 'tr0018_00_ice', ['01', '05', '06', '07', '08'], [], ['04'],
     (7.5, 78.2)),
    ('TRID_BIGFOUR02_01', '8110', 'combat', (8250, 0, 8120), 'tr0019_00_combat', ['01', '05', '06', '07', '08', '09'],
     ['02'], ['04'], (82.5, 78.2)),
    ('TRID_BIGFOUR03_01', '8120', 'ghost', (15750, 0, 8120), 'tr0020_00_ghost', ['01', '05', '06', '07', '08', '09'],
     ['02', '10'], ['04', '12'], (157.5, 78.2)),
    ('TRID_BIGFOUR04_01', '8130', 'dragon', (23250, 0, 8200), 'tr0021_00_dragon',
     ['01', '10', '11', '12', '13', '14', '15'], ['02', '26', '16', '17', '18'], ['07'], (232.5, 78.2)),
]
CHAMPION_SPOT = (800, 0, 16400)
CHAMPION_DOOR = (8.0, 159.0)
HALL_SPOT = (8150, 0, 15550)


def main():
    romfs, out = sys.argv[1], sys.argv[2]
    td = os.path.join(romfs, 'bin/message/English/script/')
    com = os.path.join(romfs, 'bin/message/English/common/')
    msgs = dict(read_text(com + 'trmsg.dat', com + 'trmsg.tbl'))
    names = dict(read_text(com + 'trname.dat', com + 'trname.tbl'))
    types = [t for _, t in read_text(com + 'trtype.dat', com + 'trtype.tbl')]
    ids = ahtb(os.path.join(romfs, 'bin/trainer/trainer_id_hash_table.tbl'))
    by_id = {s: k for k, (h, s) in enumerate(ids)}
    banks = {}

    def bank(n):
        if n not in banks:
            banks[n] = dict(read_text(td + 'main_event_%s.dat' % n, td + 'main_event_%s.tbl' % n))
        return banks[n]

    def say(n, who, nums):
        out_ = []
        for x in nums:
            lab = 'msg_main%s_%s' % (n, x if x.startswith('sys') else '%s_%s' % (who, x))
            t = bank(n).get(lab, '')
            if t.startswith(': '):
                t = '{RIVAL}' + t                  # the rival speaks with an empty name in Let's Go's text
            out_ += pages(t)
        return out_

    def trainer(trid, music):
        k = by_id[trid]
        d = open(os.path.join(romfs, 'bin/trainer/trainer_data/trainer_data_%03d.bin' % k), 'rb').read()
        pk = open(os.path.join(romfs, 'bin/trainer/trainer_poke/trainer_poke_%03d.bin' % k), 'rb').read()
        cls, count = struct.unpack_from('<H', d, 0)[0], d[3]
        team = [list(struct.unpack_from('<HH', pk, i * 0x28 + 0x16))[::-1] for i in range(count)]
        cname = types[cls] if cls < len(types) else ''
        nm = names.get('trname_%d' % k, '')
        return {'id': trid, 'name': '%s %s' % (cname, nm) if nm != 'Rival' else '%s {RIVAL}' % cname, 'team': team,
                'prize': int(d[0x11]) * max(1, team[-1][1] if team else 5), 'sight': -1.0, 'music': music}

    def lose(trid):
        return pages(msgs.get(trid + '_TRMSG_FIGHT_LOSE', ''))

    m = lambda p: [round(p[0] / 100.0, 3), round(p[1] / 100.0, 3), round(p[2] / 100.0, 3)]
    rooms = {}
    models = set()
    for room, trid, n, who, spot, hd, mdl, badge, intro, win, after in LEADERS:
        rooms.setdefault(room, []).append({
            'pos': m(spot), 'heading': hd, 'model': 'chara/npc_%s.glb' % mdl, 'role': 'leader',
            'trainer': trainer(trid, 'gym'), 'lines': say(n, who, intro), 'lose': say(n, who, win),
            'after': say(n, who, after), 'badge': BADGES[badge]})
        models.add(mdl)
    locks = [{'room': 't002gym', 'badges': 7,
              'lines': ["The Gym's doors are locked tight.", "It doesn't look like anyone's here."]},
             {'room': 't010champ', 'from': 'world', 'badges': 8,
              'lines': pages(bank('1400').get('msg_main1400_guard_16', ''))}]
    for trid, n, who, spot, mdl, intro, win, after, door in ELITE:
        rooms.setdefault('t010champ', []).append({
            'pos': m(spot), 'heading': 0, 'model': 'chara/npc_%s.glb' % mdl, 'role': 'elite',
            'trainer': trainer(trid, 'elite'), 'lines': say(n, who, intro), 'lose': lose(trid) + say(n, who, win),
            'after': say(n, who, after)})
        models.add(mdl)
        locks.append({'room': 't010champ', 'door': list(door), 'beaten': trid,
                      'lines': ['The door is shut.', 'You have to win here first!']})
    # the Champion: the rival with the other partner (PRIVAL took Eevee: you face it when your partner is Pikachu)
    for trid, partner in (('TRID_PRIVAL_08', 25), ('TRID_ERIVAL_08', 133)):
        rooms['t010champ'].append({
            'pos': m(CHAMPION_SPOT), 'heading': 0, 'model': 'chara/npc_tr0003_00_rival.glb', 'role': 'champion',
            'if_partner': partner, 'trainer': trainer(trid, 'champion'),
            'lines': say('8200', 'rival', ['01', '02', '07', '03', '08', '04']),
            'lose': lose(trid) + say('1500', 'rival', ['01', '04']), 'after': say('1500', 'rival', ['03']),
            'champion': True})
    models.add('tr0003_00_rival')
    locks.append({'room': 't010champ', 'door': list(CHAMPION_DOOR), 'beaten': ['TRID_PRIVAL_08', 'TRID_ERIVAL_08'],
                  'lines': ['The door is shut.', 'You have to win here first!']})
    rooms['t010champ'].append({
        'pos': m(HALL_SPOT), 'heading': 180, 'model': 'chara/npc_tr0004_00_doctor.glb', 'role': 'doctor',
        'lines': say('1510', 'doctor', ['01', '02', '03', '04', '05']), 'action': 'hall'})
    models.add('tr0004_00_doctor')
    json.dump({'rooms': rooms, 'locks': locks, 'badges': BADGES}, open(os.path.join(out, 'story.json'), 'w'),
              indent=1, ensure_ascii=False)
    print('story.json:', {r: len(p) for r, p in rooms.items()}, len(locks), 'locks')
    swsh_models.MAX_TEX = 0
    os.makedirs(os.path.join(out, 'chara'), exist_ok=True)
    for mdl in sorted(models):
        dst = os.path.join(out, 'chara', 'npc_%s.glb' % mdl)
        if os.path.isfile(dst):
            continue
        p = la_gfpak.Pack(os.path.join(romfs, 'bin/archive/chara/data/tr', mdl + '.gfpak'))
        ok = swsh_models.convert(None, dst, pack=p, stem='_'.join(mdl.split('_')[:2]), motions=MOTIONS, bake_uv=True)
        print(mdl, 'ok' if ok else 'FAILED')


if __name__ == '__main__':
    main()
