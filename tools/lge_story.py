#!/usr/bin/env python3
"""The "Pokémon" app's story people: Kanto's eight Gym Leaders, the Elite Four, the Champion and the Hall of Fame,
straight from Let's Go Eevee -> <out>/story.json + their models (chara/npc_<pack>.glb).

    python3 tools/lge_story.py <Let's Go romfs> <out dir (pokemon/assets/v1)>

What comes from Let's Go:
- teams, names, prize class: the trainer tables (bin/trainer: id hash table -> trainer_data / trainer_poke / trname), the
  same reading as tools/lge_people.py (TRID_GYM01_01 Brock ... TRID_BIGFOUR04_01 Lance, TRID_PRIVAL_08 / ERIVAL_08 the
  rival as Champion: PRIVAL = the rival who took Eevee, so it's the one you face when your partner is Pikachu);
- where they stand: the first section-1 spot of each Gym / League room in placement.gfpak (the leader's own spot, facing
  the door; picked by hand per room below, coordinates in cm as Let's Go has them; Giovanni's is 1 m nearer the door:
  his own spot sits on a blocked patch of our walk grid);
- what they say: the story text banks (bin/message/English/script/main_event_8000..8200, 1500, 1510; labels picked by
  hand per leader below: intro before the battle, the badge lines after it, the line for talking again), plus
  trmsg's _TRMSG_FIGHT_LOSE where Let's Go's battle text is the right line;
- the locks: the Pokémon League lets you in with eight Badges (Let's Go's Route 23 guards, main_event_1400 guard_16),
  each Elite Four room's far door opens once its Trainer is beaten (Let's Go walks you through by script).
OURS: the Viridian Gym opens at seven Badges (Let's Go keeps it shut until the story reaches it; the line is ours),
Blaine skips his quiz, the Hall of Fame sends you home to Pallet; rematches (Let's Go's _02 teams) once you're Champion.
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
    ('t002gym', 'TRID_GYM08_01', '8070', 'rocketboss', (750, 0, -1750), 0, 'tr0015_00_rocketboss', 7,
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
# Story scenes in Let's Go's own rooms: (room, floor index (-1 = last), [(trainer id or partner pair, model, bank, speaker,
# intro labels, lose labels)], extra rules). Who stands where in Let's Go is set by its event scripts (not decoded), so the
# spot is OURS: the walkable cell of that floor (1 m clear all round) farthest from its doors (first person), the next ones 1.5-3 m round it.
# `needs` = trainer ids that must be beaten before they appear; villains and the rival leave once beaten (`leaves`).
P_E = lambda n: (('TRID_PRIVAL_%s' % n, 25), ('TRID_ERIVAL_%s' % n, 133))
SCENES = [
    ('r004d01', -1, [('TRID_WROCKETM_01', 'tr0016_00_musashi', '0184', 'musashi', ['01'], []),
                     ('TRID_WROCKETK_01', 'tr0017_00_kojiro', '0186', 'kojiro', ['01'], [])], {}),
    ('t007r08', -1, [('TRID_ROCKETLEADER_01', 'tr0085_00_rocketcheif', '0730', 'rocketchief', ['04', '05', '06'], ['07']),
                     ('TRID_ROCKETBOSS_01', 'tr0015_00_rocketboss', '0740', 'rocketboss', ['01', '02', '05', '06', '07'],
                      ['03', '08', 'sys_01', '04', '09', '10', '11'])], {'chain': True}),
    ('t005r03', 1, [(P_E('05'), 'tr0003_00_rival', '0510', 'rival', ['01', '02', '07', '03'], ['05', '06'])], {}),
    ('t005r03', -1, [('TRID_WROCKETM_03', 'tr0016_00_musashi', '0810', 'musashi', ['01', '04'], ['05', '06']),
                     ('TRID_WROCKETK_03', 'tr0017_00_kojiro', '0810', 'kojiro', ['01', '03'], ['05', '04'])], {}),
    ('t011r04', 6, [('TRID_ROCKETLEADER_02', 'tr0085_00_rocketcheif', '0920', 'rocketchief', ['01', '02'], ['03'])], {}),
    ('t011r04', 9, [('TRID_WROCKETM_04', 'tr0016_00_musashi', '0930', 'kojiro', ['01'], ['03']),
                    ('TRID_WROCKETK_04', 'tr0017_00_kojiro', '0930', 'kojiro', ['02'], ['03'])], {}),
    ('t011r04', -1, [('TRID_ROCKETBOSS_02', 'tr0015_00_rocketboss', '0940', 'rocketboss', ['04', '07'],
                      ['05', '08', '09', '10', '11'])], {}),
    ('r023d01', -1, [(P_E('07'), 'tr0003_00_rival', '1300', 'rival', ['01', '02', '03', '06'], ['04', '05', '07', '08'])], {}),
]
# The rival's other battles and Blue, with Let's Go's own teams and lines; where they stand is OURS (Let's Go places them by
# script): `near` = a point the scene happens at (the walkable cell with room round it closest to it). `where` = a room key
# or a world chunk id ("world:<chunk>"). Rules: champion = only after you're Champion; needs = trainers beaten first;
# battle_if champion = talks before, battles after.
RIVAL_SCENES = [
    # Oak's lab: his first battle (Let's Go: after the parcel; here from the start)
    ('t001r03', (6.0, 6.0), P_E('01'), 'tr0003_00_rival', '0110', 'rival', ['02'], ['05'], {}),
    # Route 22, by the League gate (main_event_0150)
    ('world:road022', (-39.0, -64.0), P_E('02'), 'tr0003_00_rival', '0150', 'rival', ['01', '02', '03', '04'],
     ['05', '06'], {}),
    # Pewter City, the way in from the forest (main_event_0160: "there's a Pokémon Gym up this way")
    ('world:town003', (8.0, -276.0), P_E('03'), 'tr0003_00_rival', '0160', 'rival', ['01', '02', '05'], ['04', '03'], {}),
    # the S.S. Anne, by the stairs up to the captain (main_event_0420)
    ('t006r0303', (6.0, 6.0), P_E('04'), 'tr0003_00_rival', '0420', 'rival', ['01', '02', '06', '03'], ['04', '05'], {}),
    # Silph Co.'s lobby, with Blue (main_event_0900): the rival first
    ('t011r04', None, P_E('06'), 'tr0003_00_rival', '0900', 'rival', ['01', '07', '02'], [], {'floor': 0}),
    # after the League: the rival comes back for a rematch, outside your house (main_event_2000)
    ('world:town001', (18.0, 9.0), P_E('09'), 'tr0003_00_rival', '2000', 'rival', ['03', '09'], [], {'champion': True}),
]
# The rival's scenes without a battle (Let's Go: Route 24-25 by Bill's house, the Underground Path on Route 5, Cinnabar,
# the Viridian Gym's locked door): talk once, then they move on (`once`). Spots OURS, near where the scene happens.
RIVAL_TALKS = [
    ('world:road025', (316.0, -328.0), '0300', ['01', '02', '03', '04', '05', '06', '07'], {}),
    ('world:road005', (262.0, -223.0), '0355', ['01', '02', '03', '06', '07', '08', '15'], {}),
    ('world:town009', (20.0, 134.0), '1110', ['01', '06', '07', '02', '08', '03', '04', '05'], {'badges': 7}),
    ('world:town002', (32.0, -71.0), '1200', ['01', '02', '03', '04', '05', '06', '10'], {'badges': 7}),
]
BLUE_SCENES = [
    # Silph Co.'s lobby: Blue tests you before you take on Team Rocket (main_event_0900 / 0905)
    ('t011r04', None, 'TRID_GREEN_01', '0900', 'green', ['12', '09'], ['04'], {'floor': 0}),
    # the Viridian Gym after Giovanni: Blue takes it over (main_event_1230); he battles you once you're Champion
    ('t002gym', (7.5, -16.5), 'TRID_GREEN_02', '1230', 'green', ['01', '02', '03', '06'], [],
     {'needs': ['TRID_GYM08_01'], 'battle_if': 'champion', 'ready': ['07']}),
]
PRESIDENT = ('t011r04', -1, 'tr0078_00_president', '0950', ['01', '08', '05', '03', '07', '09'], ['04'],
             'TRID_ROCKETBOSS_02')
CHAMPION_SPOT = (800, 0, 16400)
CHAMPION_DOOR = (8.0, 159.0)
HALL_SPOT = (8150, 0, 15550)


def walk_grid(room_dir):
    import base64
    import zlib
    m = json.load(open(os.path.join(room_dir, 'map.json')))
    w = m['walk']
    raw = base64.b64decode(w['walk'])
    try:
        g = zlib.decompress(raw)
    except zlib.error:
        g = zlib.decompress(raw, -15)
    return m, w, g


def spots(room_dir, floor, n):
    """n standing spots on a floor: the walkable cell (with walkable cells all round it) farthest from the floor's doors,
    then cells 1.5 m beside it. Returns [[x, y, z] m] and the heading (degrees) toward the nearest door."""
    import math
    m, w, g = walk_grid(room_dir)
    fl = m['floors'][floor]
    lo, hi = fl['lo'], fl['hi']
    ox, oz, c, W, H = w['origin'][0], w['origin'][1], w['cell'], w['w'], w['h']
    doors = [d['pos'] for d in m.get('doors', []) if lo[0] - 1 <= d['pos'][0] <= hi[0] + 1 and lo[1] - 1 <= d['pos'][2] <= hi[1] + 1]

    def ok(x, z, r=2):
        i, j = int((x - ox) / c), int((z - oz) / c)
        return all(0 <= i + a < W and 0 <= j + b < H and g[(j + b) * W + i + a] == 1
                   for a in range(-r, r + 1) for b in range(-r, r + 1))
    best = None
    for j in range(H):
        for i in range(W):
            x, z = ox + (i + 0.5) * c, oz + (j + 0.5) * c
            if not (lo[0] <= x <= hi[0] and lo[1] <= z <= hi[1]) or g[j * W + i] != 1 or not ok(x, z, 4):
                continue
            dd = min((math.hypot(x - d[0], z - d[2]) for d in doors), default=0.0)
            if best is None or dd > best[0]:
                best = (dd, x, z)
    if best is None:
        return [], 0.0
    _, x, z = best
    near = min(doors, key=lambda d: math.hypot(x - d[0], z - d[2])) if doors else [x, 0, z + 1]
    hd = math.degrees(math.atan2(near[0] - x, near[2] - z))
    out = [[round(x, 2), 0.0, round(z, 2)]]
    for r in (1.5, 2.0, 2.5, 3.0):
        for k in range(16):
            if len(out) >= n:
                break
            ang = math.radians(hd + 90 + k * 22.5)
            px, pz = x + math.sin(ang) * r, z + math.cos(ang) * r
            if ok(px, pz, 2) and all(math.hypot(px - q[0], pz - q[2]) > 1.2 for q in out):
                out.append([round(px, 2), 0.0, round(pz, 2)])
    return out, round(hd, 1)


def near(path, x, z, clear=2):
    """The walkable cell (with `clear` cells walkable all round) closest to (x, z) in a map.json / chunk.json walk grid."""
    import math
    m, w, g = walk_grid(path) if path.endswith('/') else walk_grid_file(path)
    ox, oz, c, W, H = w['origin'][0], w['origin'][1], w['cell'], w['w'], w['h']
    ok = joined(m, w, g)
    best = None
    for j in range(clear, H - clear):
        for i in range(clear, W - clear):
            if g[j * W + i] != 1 or not ok[j * W + i]:
                continue
            if not all(g[(j + b) * W + i + a] == 1 for a in range(-clear, clear + 1) for b in range(-clear, clear + 1)):
                continue
            px, pz = ox + (i + 0.5) * c, oz + (j + 0.5) * c
            d = math.hypot(px - x, pz - z)
            if best is None or d < best[0]:
                best = (d, px, pz)
    return [round(best[1], 2), 0.0, round(best[2], 2)] if best else [x, 0.0, z]


def joined(m, w, g, min_area=40.0):
    """Cells someone can actually walk to: joined (4 ways) to a door of the map, or part of an open area of at least
    `min_area` m2. Leaves out pockets the grid draws inside furniture outlines or fenced pens (a story spot there could
    never be reached: Cerulean's 0475 stood in a pen)."""
    W, H, c = w['w'], w['h'], w['cell']
    comp = [0] * (W * H)
    sizes = [0]
    for start in range(W * H):
        if g[start] != 1 or comp[start]:
            continue
        cid = len(sizes)
        sizes.append(0)
        stack = [start]
        comp[start] = cid
        while stack:
            k = stack.pop()
            sizes[cid] += 1
            i, j = k % W, k // W
            for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                ni, nj = i + a, j + b
                if 0 <= ni < W and 0 <= nj < H:
                    n = nj * W + ni
                    if g[n] == 1 and not comp[n]:
                        comp[n] = cid
                        stack.append(n)
    keep = {cid for cid, n in enumerate(sizes) if cid and n * c * c >= min_area}
    for d in m.get('doors', []):
        p = d.get('pos') or []
        if len(p) < 3:
            continue
        ci, cj = int((p[0] - w['origin'][0]) / c), int((p[2] - w['origin'][1]) / c)
        r = int(2.0 / c) + 1
        best = None
        for j in range(max(cj - r, 0), min(cj + r + 1, H)):
            for i in range(max(ci - r, 0), min(ci + r + 1, W)):
                if comp[j * W + i]:
                    dd = (i - ci) ** 2 + (j - cj) ** 2
                    if best is None or dd < best[0]:
                        best = (dd, comp[j * W + i])
        if best:
            keep.add(best[1])
    return [comp[k] in keep for k in range(W * H)]


def walk_grid_file(fp):
    import base64
    import zlib
    m = json.load(open(fp))
    w = m['walk']
    raw = base64.b64decode(w['walk'])
    try:
        g = zlib.decompress(raw)
    except zlib.error:
        g = zlib.decompress(raw, -15)
    return m, w, g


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
    for room, floor, cast, rules in SCENES:
        pts, hd = spots(os.path.join(out, room), floor, len(cast))
        prev = None
        for (who_id, mdl, n, who, intro, lose_labs), pt in zip(cast, pts):
            pairs = who_id if isinstance(who_id, tuple) else ((who_id, None),)
            for trid, partner in pairs:
                p = {'pos': pt, 'heading': hd, 'model': 'chara/npc_%s.glb' % mdl, 'role': 'story',
                     'trainer': trainer(trid, 'trainer'), 'lines': say(n, who, intro),
                     'lose': lose(trid) + say(n, who, lose_labs), 'after': [], 'leaves': True}
                if partner:
                    p['if_partner'] = partner
                if rules.get('chain') and prev:
                    p['needs'] = [prev]
                rooms.setdefault(room, []).append(p)
            models.add(mdl)
            prev = pairs[0][0]
        print(room, floor, [c[0] for c in cast], pts)
    world = {}

    def place(where, pt, p):
        if where.startswith('world:'):
            world.setdefault(where[6:], []).append(p)
        else:
            rooms.setdefault(where, []).append(p)

    def spot(where, xz, rules):
        if xz is None:
            pts, hd = spots(os.path.join(out, where), rules.get('floor', -1), 2)
            return pts, hd
        fp = os.path.join(out, 'world', where[6:], 'chunk.json') if where.startswith('world:') else \
            os.path.join(out, where, 'map.json')
        a = near(fp, xz[0], xz[1])
        return [a, [a[0] + 1.4, 0.0, a[2]]], 180.0
    for where, xz, pairs, mdl, n, who, intro, lose_labs, rules in RIVAL_SCENES:
        pts, hd = spot(where, xz, rules)
        for trid, partner in pairs:
            p = {'pos': pts[0], 'heading': hd, 'model': 'chara/npc_%s.glb' % mdl, 'role': 'story', 'if_partner': partner,
                 'trainer': trainer(trid, 'trainer'), 'lines': say(n, who, intro),
                 'lose': lose(trid) + say(n, who, lose_labs), 'after': [], 'leaves': True}
            if rules.get('champion'):
                p['champion_only'] = True
            place(where, pts[0], p)
        models.add(mdl)
        print('rival', where, pairs[0][0], pts[0])
    for where, xz, n, labs, rules in RIVAL_TALKS:
        pts, hd = spot(where, xz, rules)
        p = {'pos': pts[0], 'heading': hd, 'model': 'chara/npc_tr0003_00_rival.glb', 'role': 'story',
             'lines': say(n, 'rival', labs), 'once': 'rival_%s' % n}
        if rules.get('badges'):
            p['badges'] = rules['badges']
        place(where, pts[0], p)
        print('rival talk', where, n, pts[0])
    for where, xz, trid, n, who, intro, lose_labs, rules in BLUE_SCENES:
        pts, hd = spot(where, xz, rules)
        p = {'pos': pts[-1], 'heading': hd, 'model': 'chara/npc_tr0023_00_green.glb', 'role': 'story',
             'trainer': trainer(trid, 'gym' if 'GREEN_02' in trid else 'trainer'), 'lines': say(n, who, intro),
             'lose': lose(trid) + say(n, who, lose_labs), 'after': say(n, who, lose_labs) or lose(trid)}
        if rules.get('needs'):
            p['needs'] = rules['needs']
        if rules.get('battle_if'):
            p['battle_if'] = rules['battle_if']
            p['ready'] = say(n, who, rules.get('ready', []))
        else:
            p['leaves'] = True
        place(where, pts[-1], p)
        print('blue', where, trid, pts[-1])
    models.add('tr0023_00_green')
    for p in rooms.get('t002gym', []):
        if p.get('role') == 'leader':
            p['leaves'] = True                   # Giovanni: "Let us meet again someday! Farewell!" (Blue takes over)
    room, floor, mdl, n, labs, after, needs = PRESIDENT
    pts, hd = spots(os.path.join(out, room), floor, 2)
    rooms[room].append({'pos': pts[-1], 'heading': hd, 'model': 'chara/npc_%s.glb' % mdl, 'role': 'president',
                        'lines': say(n, 'president', labs), 'after': say(n, 'president', after), 'needs': [needs],
                        'gift': 1})
    models.add(mdl)
    # rematches: Let's Go's second teams (TRID_GYM0N_02 for seven Leaders: Viridian's has none, Blue takes that Gym;
    # TRID_BIGFOUR0N_02; TRID_GREEN_03 is a Lv. 5 Rattata, not Blue's rematch). OURS: when (once you're Champion, talking to someone you've beaten,
    # as often as you like) and the question; the lose line is Let's Go's (trmsg _TRMSG_FIGHT_LOSE of the second team).
    for ps in rooms.values():
        for p in ps:
            tid = p.get('trainer', {}).get('id', '')
            nxt = tid[:-3] + '_02' if tid.endswith('_01') else ''
            if (tid.startswith('TRID_GYM') or tid.startswith('TRID_BIGFOUR')) and nxt in by_id:
                r = trainer(nxt, p['trainer'].get('music', 'gym'))
                r['name'] = p['trainer']['name']
                p['rematch'] = r
                p['rematch_lose'] = lose(nxt) or p.get('lose', [])
    rooms['t010champ'].append({
        'pos': m(HALL_SPOT), 'heading': 180, 'model': 'chara/npc_tr0004_00_doctor.glb', 'role': 'doctor',
        'lines': say('1510', 'doctor', ['01', '02', '03', '04', '05']), 'action': 'hall'})
    models.add('tr0004_00_doctor')
    # the new game: Oak's opening (common/opening_demo + strinput: every label, the intro picks them) and the morning (the
    # rival wakes you: main_event_0010 in Let's Go's script order)
    intro = {k: v for k, v in read_text(com + 'opening_demo.dat', com + 'opening_demo.tbl') if v.strip()}
    intro.update({k: v for k, v in read_text(com + 'strinput.dat', com + 'strinput.tbl') if v.strip()})
    morning = say('0010', 'rival', ['04', '05', '01', '08', '02', '06', '07', '03'])
    json.dump({'rooms': rooms, 'world': world, 'locks': locks, 'badges': BADGES, 'intro': intro, 'morning': morning},
              open(os.path.join(out, 'story.json'), 'w'),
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
