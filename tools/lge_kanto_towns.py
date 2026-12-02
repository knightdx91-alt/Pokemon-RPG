#!/usr/bin/env python3
"""Kanto's towns in Scarlet's look: buildings, people and signs where Let's Go has them (WORLD_PLAN.md).

    python3 tools/lge_kanto_towns.py <Let's Go romfs> <Scarlet romfs>

Reads, per town zone (Let's Go bin/archive/field/placement.gfpak: one FlatBuffer per area, root field 0 = the area's
zones; a zone's section 4 = doors {transform, 9 destination room, 10 door model}, section 1 = people, section 17 = things
you look at (signs, mailboxes); every entry's field 0 -> field 0 = transform {0 1 2 position cm, 3 4 5 rotation degrees,
6 7 8 scale}) and the town's text (bin/message/English/script/townNNN.dat + .tbl, Gen 7 text). Writes into
game/assets/sv/world_layout.json (kept by tools/world_tiles.py): houses (a Scarlet building per door, front (+z) facing the
way the door faces, by kind: house / Pokemon Center stand / shop / Gym / lab, styled per town), their rooms, people (Paldea
townsfolk by the line's speaker role, saying the town's own lines) and signs (the town's sign texts). Converts the models into
build/sv (upload: bash tools/r2_upload.sh build/sv sv/v4). Let's Go's art is never used, only where things are.
"""
import math, json, os, re, struct, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import la_gfpak, sv_fb
import lge_kanto

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
LAYOUT = os.path.join(ROOT, 'game/assets/sv/world_layout.json')
MODELS = os.path.join(ROOT, 'build/sv')
U = 'objects_un_'
# town -> (name, house models in turn, shop building)
STYLE = {
    'town001': ('Pallet Town', ['t02house01', 't02house02'], None),
    'town002': ('Viridian City', ['t02house03', 't02house01', 't02house02'], 'c01newcity1building01'),
    'town003': ('Pewter City', ['t04house01', 't04house02'], 'c01newcity1building01'),
    'town004': ('Cerulean City', ['t04house02', 't04house01', 't02house03'], 'c01newcity1building02'),
    'town005': ('Lavender Town', ['t08house01', 't08house02'], 'c01newcity1building02'),
    'town006': ('Vermilion City', ['t01house01', 't02house03', 't02house02'], 'c01newcity1building01'),
    'town007': ('Celadon City', ['c01newcity1building01', 'c01newcity1building02', 'c01newcity1building05',
                                 'c01newcity1building06'], 'c03building04'),
    'town008': ('Fuchsia City', ['t09house01', 't09house02'], 't09shop01'),
    'town009': ('Cinnabar Island', ['t07shophouse01', 't02house01'], 'c01newcity1building02'),
    'town010': ('Indigo Plateau', ['c01squarebuilding01'], 'c01newcity1building01'),
    'town011': ('Saffron City', ['c03building02', 'c03building03', 't06building01', 't06building02'], 'c03building04'),
}
SPECIAL = {'t001r03': 't01house02'}           # Oak's lab: Nemona's white-and-blue house
ROOMS = ['a_com_house_a01', 'a_com_house_a02', 'a_com_house_a03']
PI = math.pi
# Scarlet rooms for the Kanto buildings, in room coordinates (front door at the room's spawn): where you arrive and which
# way you face, and where the staff / leader / guide / visitors stand ([x, z] or [x, z, heading]; heading 0 faces +z).
GYM_LOBBY = {"spawn": [0, 0, -2.4], "heading": PI, "staff": [0, -10.3, 0], "leader": [-5, -6.5, 0], "guide": [3, -3.2, -PI / 2],
             "spots": [[6, -7], [-7, -3.5], [7, -4]]}
ROOMSPEC = {
    'a_t03_g01': {"spawn": [0, 0, -0.8], "heading": PI, "staff": [-4.5, -10.4, 0], "leader": [0, -7.5, 0],
                  "guide": [2.5, -2.2, -PI / 2], "spots": [[5, -6], [-5, -5], [6, -3]]},
    'a_com_building_a01': GYM_LOBBY, 'a_com_building_a02': GYM_LOBBY, 'a_com_building_a03': GYM_LOBBY,
    'a_com_building_a04': GYM_LOBBY,
    'a_t10_i01': {"spawn": [-3.5, 0, -5.5], "heading": PI, "staff": [1.5, -12.8, 0], "spots": [[-6, -8.5], [2, -9], [5, -8], [-8, -11]]},
    'a_t01_i01': {"spawn": [0, 0, -1.3], "heading": PI, "spots": [[2, -4.5], [-2, -4.5], [0, -6.5]]},
    'a_com_house_a01': {"spawn": [0, 0, -5], "heading": 0, "spots": [[2, -2.5], [-2, -2.5], [0, -1]]},
}
ROOMSPEC['a_com_house_a02'] = ROOMSPEC['a_com_house_a03'] = ROOMSPEC['a_com_house_a01']
# Gym lobby by the Gym's type (Scarlet tints its generic lobby per Gym); Pewter gets the League-crest lobby
GYM_ROOM = {'town002': 'a_com_building_a01', 'town003': 'a_t03_g01', 'town004': 'a_com_building_a04',
            'town006': 'a_com_building_a02', 'town007': 'a_com_building_a03', 'town008': 'a_com_building_a02',
            'town009': 'a_com_building_a03', 'town011': 'a_com_building_a01'}
SHOP_ROOM = 'a_t10_i01'
# Poké Mart stock (item ids of data/sv/items.json): more as you go further from Pallet
MART_BASIC = [4, 17, 18, 22, 21]
MART_MID = [4, 3, 17, 26, 18, 22, 21, 19, 20]
MART_LATE = [4, 3, 2, 17, 26, 25, 27, 28, 18, 22, 21, 19, 20]
MART = {'town002': MART_BASIC, 'town003': MART_BASIC, 'town004': MART_MID, 'town005': MART_MID, 'town006': MART_MID,
        'town007': MART_LATE, 'town008': MART_LATE, 'town009': MART_LATE, 'town010': MART_LATE + [24, 23],
        'town011': MART_LATE}
NURSE = ["Welcome to the Pokémon Center.\nWould you like to rest your Pokémon?"]   # Let's Go's pokemoncenter text
NURSE_AFTER = ["I'll take your Pokémon for a few seconds, then.", "Thanks for waiting!\nYour Pokémon should be all better now!",
               "We hope to see you again!"]
STAFF_PC, STAFF_SHOP = 'tr1510_villagerf', 'tr1380_villagefs'   # (tr1370_villagepc has no idle motion)
OBJECT_LABEL = r'_(note|board|book|select|tv|pc|statue|shelf|map|box|poster|kanban|post|test|dummy|machine|bed|sink|desk)_'
# speaker role (in the line's label) -> Paldea townsperson
ROLE = [('oldman|grandpa|gramps', 'tr1350_grandfather'), ('oldwoman|granny|grandma|oba', 'tr1360_grandmother'),
        ('girl|lass|youngf|woman_?y', 'tr1340_jyouthf'), ('boy|kid|child|youngm', 'tr1320_jchildm'),
        ('woman|lady|mother|mama|f_', 'tr1510_villagerf'), ('scien|research|prof', 'tr1400_breseacher'),
        ('clerk|shop|mart', 'tr1380_villagefs'), ('nurse|joy|pc', 'tr1370_villagepc'),
        ('fat|man|gentle|fisher|sailor|worker|m_', 'tr1500_villagerm')]
FALLBACK = ['tr1500_villagerm', 'tr1510_villagerf', 'tr1000_brother', 'tr1010_sister', 'tr1340_jyouthf',
            'tr1320_jchildm', 'tr1350_grandfather', 'tr1360_grandmother']


# --- Let's Go's text (Gen 7: per line key 0x7C89 + i * 0x2983, rotated left 3 per unit; 0x0010 = a command) ----------
def read_text(dat, tbl):
    d = open(dat, 'rb').read()
    n_lines = struct.unpack_from('<H', d, 2)[0]
    sec = struct.unpack_from('<I', d, 12)[0]
    out = []
    for i in range(n_lines):
        off, ln = struct.unpack_from('<IH', d, sec + 4 + i * 8)
        key = (0x7C89 + i * 0x2983) & 0xFFFF
        units = []
        for k in range(ln):
            units.append(struct.unpack_from('<H', d, sec + off + k * 2)[0] ^ key)
            key = ((key << 3) | (key >> 13)) & 0xFFFF
        s, k = [], 0
        while k < len(units):
            v = units[k]; k += 1
            if v == 0:
                break
            if v == 0x10 and k + 1 < len(units):
                cnt, cmd = units[k], units[k + 1]
                k += 1 + cnt
                if cmd == 0x0100:
                    s.append('{PLAYER}')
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
    t = open(tbl, 'rb').read()
    labels, o = [], 8
    for _ in range(struct.unpack_from('<I', t, 4)[0]):
        ln = struct.unpack_from('<H', t, o + 8)[0]
        labels.append(t[o + 10:o + 10 + ln].rstrip(b'\0').decode())
        o += 10 + ln
    return list(zip(labels, out))


def pages(text):
    return [p.replace('\n', ' ').strip() for p in text.split('\f') if p.strip()]


# --- placement ---------------------------------------------------------------------------------------------------
def nfields(t):
    vt = t.pos - struct.unpack_from('<i', t.b, t.pos)[0]
    return (struct.unpack_from('<H', t.b, vt)[0] - 4) // 2


def transform(entry):
    t = entry.table(0).table(0)
    f = [t.scalar(i, 'f', 1.0 if i >= 6 else 0.0) for i in range(9)]
    return f[0:3], f[3:6]


def find_strings(t, depth=0, out=None):
    out = [] if out is None else out
    if depth > 4:
        return out
    for i in range(min(nfields(t), 40)):
        if not t.has(i):
            continue
        try:
            s = t.string(i)
            if s and len(s) < 100 and all(32 <= ord(c) < 127 for c in s):
                out.append(s); continue
        except Exception:
            pass
        for get in (lambda: t.vec_table(i)[:1], lambda: [t.table(i)]):
            try:
                for sub in get():
                    if nfields(sub) < 40:
                        find_strings(sub, depth + 1, out)
                break
            except Exception:
                continue
    return out


def vec(z, i):
    try:
        return z.vec_table(i) if z.has(i) else []
    except Exception:
        return []


def zones(romfs):
    p = la_gfpak.Pack(os.path.join(romfs, 'bin/archive/field/placement.gfpak'))
    for i in range(len(p.entries)):
        try:
            r = sv_fb.root(p.data(i))
            zs = r.vec_table(0)
        except Exception:
            continue
        for z in zs:
            ss = find_strings(z)
            zone = next((s for s in ss if s.endswith('_zone.gfbcol')), None)
            if not zone:
                continue
            m = re.search(r'model/(area\d\d|forest)/(town\d{3})_', zone)
            if m:
                yield m.group(1), m.group(2), z


def route_zones(romfs):
    """Let's Go's route zones (road001.., road002_1/_2 halves, forest001) with every placed thing's position in them."""
    p = la_gfpak.Pack(os.path.join(romfs, 'bin/archive/field/placement.gfpak'))
    for i in range(len(p.entries)):
        try:
            zs = sv_fb.root(p.data(i)).vec_table(0)
        except Exception:
            continue
        for z in zs:
            zone = next((s for s in find_strings(z) if s.endswith('_zone.gfbcol')), None)
            m = zone and re.search(r'model/(area\d\d|forest)/((road|forest)(\d{3}))', zone)
            if not m:
                continue
            pts = []
            for sec in range(0, 24):
                try:
                    for e in vec(z, sec):
                        (x, y, zz), _ = transform(e)
                        pts.append((x, zz))
                except Exception:
                    pass
            yield m.group(1), m.group(2), pts


# FireRed's land slots (pokefirered: 20 20 10 10 10 10 5 5 4 4 1 1 %)
SLOTS = [20, 20, 10, 10, 10, 10, 5, 5, 4, 4, 1, 1]
FRLG_ENC = '/home/user/Pokemon-Game/data/encounters/kanto.json'


def route_wild(name):
    """Route's grass Pokémon from FireRed (pokefirered's wild_encounters.json): [{dex, name, w, h, speed, min, max}]."""
    if not os.path.exists(FRLG_ENC):
        return []
    want = 'MAP_VIRIDIAN_FOREST' if name.startswith('forest') else 'MAP_ROUTE%d' % int(name[4:7])
    enc = json.load(open(FRLG_ENC))['wild_encounter_groups'][0]['encounters']
    e = next((e for e in enc if e['map'] == want and e['base_label'].endswith('_FireRed') and 'land_mons' in e), None)
    if not e:
        return []
    sp = json.load(open(os.path.join(ROOT, 'game/data/sv/species.json')))
    dexh = {}                                   # real heights (game/data/sv/species.json's are rounded off)
    pd = '/home/user/Pokemon-Game/data/pokemon/pokedex.json'
    if os.path.exists(pd):
        dexh = {int(v['num']): float(v.get('height_m') or 0) for v in json.load(open(pd)).values() if 'num' in v}
    by_name = {v['name'].upper().replace('\u2019', '').replace("'", '').replace('. ', '_').replace('.', '').replace(' ', '_')
               .replace('\u2640', '_F').replace('\u2642', '_M'): int(k) for k, v in sp.items()}
    out = {}
    for mon, w in zip(e['land_mons']['mons'], SLOTS):
        key = mon['species'].replace('SPECIES_', '')
        dex = by_name.get(key)
        if dex is None:
            continue
        o = out.setdefault(dex, {"dex": dex, "name": sp[str(dex)]['name'].upper(), "w": 0,
                                 "h": round(max(0.25, dexh.get(dex) or float(sp[str(dex)].get('height', 30)) / 100.0), 2),
                                 "speed": round(0.5 + sp[str(dex)]['stats']['spe'] / 80.0, 2),
                                 "min": mon['min_level'], "max": mon['max_level']})
        o['w'] += w
        o['min'] = min(o['min'], mon['min_level']); o['max'] = max(o['max'], mon['max_level'])
    return list(out.values())


def main():
    lge, svr = sys.argv[1], sys.argv[2]
    lay = json.load(open(os.path.join(ROOT, 'game/data/kanto_layout.json')))['areas']
    world = json.load(open(os.path.join(ROOT, 'game/data/world.json')))
    reg = next(r for r in world['regions'] if r['id'] == 'kanto')
    rox, roz = reg['origin']
    h = np.load(os.path.join(ROOT, 'build/world/kanto.npz'))['h']

    def to_world(area, x, z):
        ox, oz = lay[area]
        gx = (x + ox - lge_kanto.X0) / 100.0 * lge_kanto.SCALE
        gz = (z + oz - lge_kanto.Z0) / 100.0 * lge_kanto.SCALE
        y = float(h[int(np.clip(gz, 0, h.shape[0] - 1)), int(np.clip(gx, 0, h.shape[1] - 1))])
        return [round(rox + gx, 2), round(y, 2), round(roz + gz, 2)]

    import sv_trinity, sv_town, sv_character
    rf = sv_trinity.Romfs(svr)
    os.makedirs(MODELS, exist_ok=True)
    bounds = {}

    def model(name, tex=1024):
        full = U + name
        if full not in bounds:
            bounds[full] = sv_town.convert(rf, full, MODELS, tex)
        return full if bounds[full] else None

    def person(folder):
        name = 'npc_' + folder
        dst = os.path.join(MODELS, name + '.glb')
        if not os.path.exists(dst):
            sv_character.townsperson(rf, dst, folder)
        return name

    houses, people, signs, models, npc_models = [], [], [], {}, set()

    def script_lines(prefix, exact=False):
        out = []
        d = os.path.join(lge, 'bin/message/English/script')
        for f in sorted(os.listdir(d)):
            if f.endswith('.dat') and (f[:-4] == prefix if exact else f.startswith(prefix)):
                out += read_text(os.path.join(d, f), os.path.join(d, f[:-4] + '.tbl'))
        return [(l, t) for l, t in out if t.strip() and not t.startswith('뷿')]

    def talkers(lines):
        return [(l, t) for l, t in lines if not re.search(OBJECT_LABEL, l) and len(pages(t)) <= 5]

    def add(folder, at, heading, lines, room=None, **extra):
        nm = person(folder)
        npc_models.add(nm)
        e = {"model": nm, "pos": [round(at[0], 2), at[1], round(at[2], 2)], "heading": round(float(heading), 4),
             "lines": lines, "wander": False}
        if room:
            e["room"] = room
        e.update(extra)
        people.append(e)

    def visitors(lines, spots, room, i0=0):
        for i, ((label, text), sp) in enumerate(zip(talkers(lines), spots)):
            role = label.split('_')[2] if label.count('_') >= 2 else ''
            folder = next((f for pat, f in ROLE if re.search(pat, role)), FALLBACK[(i + i0) % len(FALLBACK)])
            add(folder, [sp[0], 0.0, sp[1]], sp[2] if len(sp) > 2 else 0.0, pages(text), room)

    def inside_people(hs, spec, dest, kind, town, tname):
        key = hs["key"]
        if kind == 'gym':
            lines = script_lines(dest + '01', exact=True)
            by = dict(lines)
            statue = next((t for l, t in lines if '_statue_01' in l), '')
            leader = (re.search(r'Gym Leader: ([^\n/]+)', statue) or [None, 'the Gym Leader'])[1].strip()
            advice = pages(by.get('msg_%s01_gym_03' % dest, '')) or ["Fight hard, champ to be!"]
            g = spec["guide"]; ld = spec["leader"]; st = spec["staff"]
            add('tr1500_villagerm', [g[0], 0.0, g[1]], g[2], pages(by.get('msg_%s01_gym_01' % dest, '')).copy()[:1] + advice, key)
            add('tr1000_brother', [ld[0], 0.0, ld[1]], ld[2], ["I'm %s, the Gym Leader of %s." % (leader, tname),
                "Our battle will have to wait: Gym battles aren't in the game yet."], key)
            add('tr1510_villagerf', [st[0], 0.0, st[1]], st[2], ["Welcome to the %s Pokémon Gym!" % tname.replace(' City', '').replace(' Island', ''),
                "The Gym Leader is %s." % leader], key)
            if statue:
                signs.append({"pos": [st[0] + 3.0, 0.0, st[1] + 2.5], "lines": pages(statue), "room": key, "town": town})
        elif kind in ('shop', 'league'):
            st = spec["staff"]
            add(STAFF_SHOP, [st[0], 0.0, st[1]], st[2], ["Welcome!\nMay I help you?"], key, action="shop",
                shop=MART.get(town, MART_BASIC))
            lines = script_lines(dest + '01', exact=True) if kind == 'shop' else script_lines('t010champ01', exact=True)
            if kind == 'league':
                sp = spec["spots"][0]
                add(STAFF_PC, [sp[0], 0.0, sp[1]], 0.0, NURSE, key, action="heal", after=NURSE_AFTER)
                visitors(lines, spec["spots"][1:], key)
            else:
                visitors(lines, spec["spots"], key)
        elif kind == 'house':
            visitors(script_lines(dest), spec["spots"], key, i0=len(key))

    def stand_people(hs, a, fwd, door, dest, town):
        c = [hs["pad"][0], hs["pos"][1], hs["pad"][1]]
        nurse = [c[0] - fwd[0] * 1.7, c[1], c[2] - fwd[1] * 1.7]
        add(STAFF_PC, nurse, a, NURSE, action="heal", after=NURSE_AFTER, town=town)
        side = np.array([fwd[1], -fwd[0]])
        spots = []
        for k, (u, v) in enumerate(((5, 4), (-5, 4), (6, -1), (-6, -1))):
            spots.append([c[0] + side[0] * u + fwd[0] * v, c[2] + side[1] * u + fwd[1] * v, a + (k % 2) * 0.6])
        for i, ((label, text), sp) in enumerate(zip(talkers(script_lines(dest, exact=True)), spots)):
            role = label.split('_')[2] if label.count('_') >= 2 else ''
            folder = next((f for pat, f in ROLE if re.search(pat, role)), FALLBACK[i % len(FALLBACK)])
            add(folder, [sp[0], c[1], sp[1]], sp[2], pages(text), town=town)

    pc_parts = [model('pokecen01_circle01'), model('pokecen01_machine01'), model('pokecen01_tablet01')]
    gym = model('gym01')
    lighthouse = model('lighthouse01')
    for area, town, z in zones(lge):
        name, styles, shop = STYLE.get(town, (town, ['t02house01'], None))
        doors = []
        for e in vec(z, 4):
            (x, y, zz), rot = transform(e)
            dest = e.table(0).string(9) or ''
            doors.append((x, zz, rot[1], dest))
        k = 0
        for x, zz, ry, dest in doors:
            kind = 'pc' if 'pc0' in dest else 'shop' if 'fs0' in dest else 'gym' if 'gym' in dest else \
                'lab' if dest in SPECIAL else 'house' if re.match(r't\d{3}r\d', dest) else \
                'league' if 'champ' in dest else None
            if kind is None:
                continue
            m = gym if kind == 'gym' else model(SPECIAL[dest]) if kind == 'lab' else \
                model(shop) if kind in ('shop', 'league') and shop else model(styles[k % len(styles)])
            if kind == 'house':
                k += 1
            if kind == 'pc':
                m = pc_parts[0]
            if not m:
                continue
            a = np.radians(ry)
            fwd = np.array([np.sin(a), np.cos(a)])           # the way the door faces (+z when 0)
            door = to_world(area, x, zz)
            b = bounds[m]
            depth = b['max'][2]                              # the model's front is its +z face
            cx, cz = door[0] - fwd[0] * depth, door[2] - fwd[1] * depth
            if kind == 'pc':     # the Center pad's model sits off its origin: put the pad's middle there instead
                lx, lz = (b['min'][0] + b['max'][0]) / 2, (b['min'][2] + b['max'][2]) / 2
                pad = (door[0] - fwd[0] * 3.0, door[2] - fwd[1] * 3.0)
                cx = pad[0] - (lx * np.cos(a) + lz * np.sin(a))
                cz = pad[1] - (-lx * np.sin(a) + lz * np.cos(a))
            key = '%s_%s' % (town, dest)
            hs = {"key": key, "model": m, "pos": [round(cx, 2), door[1], round(cz, 2)], "rot": round(float(a), 4),
                  "door": [round(door[0] + fwd[0] * 1.5, 2), round(door[2] + fwd[1] * 1.5, 2)], "kind": kind, "town": town}
            if kind == 'pc':
                hs["pad"] = [round(pad[0], 2), round(pad[1], 2)]
            if kind == 'house':
                hs["room"] = 'a_t01_i01' if dest == 't001r01' else ROOMS[(k - 1) % len(ROOMS)]
            elif kind == 'gym':
                hs["room"] = GYM_ROOM.get(town, 'a_com_building_a01')
            elif kind in ('shop', 'league'):
                hs["room"] = SHOP_ROOM
            houses.append(hs)
            if "room" in hs:
                spec = ROOMSPEC[hs["room"]]
                hs["room_spawn"], hs["room_heading"] = spec["spawn"], round(spec["heading"], 4)
                inside_people(hs, spec, dest, kind, town, name)
            if kind == 'pc':
                stand_people(hs, a, fwd, door, dest, town)
            if kind == 'pc':                                 # the pad's machine (the nurse's counter) and the screen
                side = np.array([fwd[1], -fwd[0]])
                for part, (u, v) in ((pc_parts[1], (0.0, 0.0)), (pc_parts[2], (1.8, 0.6))):
                    if part:
                        px = pad[0] + side[0] * u + fwd[0] * v; pz = pad[1] + side[1] * u + fwd[1] * v
                        houses.append({"key": key + '_' + part, "model": part, "pos": [round(px, 2), door[1], round(pz, 2)],
                                       "rot": round(float(a), 4), "kind": "prop", "town": town})
        if town == 'town006' and lighthouse:                 # Vermilion's harbour light, on the sea side of town
            px = [d[0] for d in doors] or [0]; pz = [d[1] for d in doors] or [0]
            spot = to_world(area, max(px) + 900, max(pz) + 900)
            houses.append({"key": "town006_lighthouse", "model": lighthouse, "pos": spot, "rot": 0.0, "kind": "prop",
                           "town": town})
        # the town's text
        dat = os.path.join(lge, 'bin/message/English/script/%s.dat' % town)
        lines = read_text(dat, dat[:-4] + '.tbl') if os.path.exists(dat) else []
        sign_txt = [(l, t) for l, t in lines if '_kanban_' in l]
        post_txt = [(l, t) for l, t in lines if '_post_' in l]
        talk = [(l, t) for l, t in lines if not re.search(r'_(kanban|post|test|dummy)_', l) and t.strip() and
                not t.startswith('뷿') and len(pages(t)) <= 4]
        # people: each Let's Go person spot gets a townsperson and the town's lines in turn
        spots = vec(z, 1)
        for i, e in enumerate(spots):
            (x, y, zz), rot = transform(e)
            p = to_world(area, x, zz)
            label, text = talk[i % len(talk)] if talk else ('', '')
            role = label.split('_')[2] if label.count('_') >= 2 else ''
            folder = next((f for pat, f in ROLE if re.search(pat, role)), FALLBACK[i % len(FALLBACK)])
            nm = person(folder)
            npc_models.add(nm)
            people.append({"model": nm, "pos": p, "heading": round(float(np.radians(rot[1])), 4),
                           "lines": pages(text) if text else ["Welcome to %s!" % name], "wander": i % 3 == 0,
                           "town": town})
        # signs: the town sign at the look-at spot farthest from any door, the rest nearest the doors
        looks = [transform(e)[0] for e in vec(z, 17)]
        if looks:
            dd = [min([np.hypot(l[0] - d[0], l[2] - d[1]) for d in doors] or [0]) for l in looks]
            order = list(np.argsort(dd))
            texts = [t for _, t in sign_txt[:1]]
            texts_far = texts
            rest = [t for _, t in sign_txt[1:]] + [t for _, t in post_txt]
            if order:
                far = order[-1]
                for t in [t for t in texts_far if pages(t)]:
                    signs.append({"pos": to_world(area, looks[far][0], looks[far][2]), "lines": pages(t), "town": town})
                for j, t in zip(order[:-1], [t for t in rest if pages(t)]):
                    signs.append({"pos": to_world(area, looks[j][0], looks[j][2]), "lines": pages(t), "town": town})
        print(town, name, '%d buildings, %d people, %d lines, %d signs' % (
            sum(1 for hh in houses if hh['town'] == town), len(spots), len(talk),
            sum(1 for s in signs if s['town'] == town)), flush=True)
    import sv_model
    for room in sorted({hh["room"] for hh in houses if "room" in hh}):      # the rooms' own models
        dst = os.path.join(MODELS, room + '.glb')
        if not os.path.exists(dst):
            sv_model.MAX_TEX = 256 if room in ('a_t01_i01', SHOP_ROOM) else 1024
            sv_model.convert(rf, 'field_graphic/common_model/%s/%s.trmdl' % (room, room), dst)
    for hh in houses:
        b = bounds[hh['model']]
        models[hh['model']] = {"min": b['min'], "max": b['max']}
    # routes: sample points (to tell which route you're on) + FireRed's grass Pokémon
    routes = {}
    for area, rname, pts in route_zones(lge):
        if area not in lay:
            continue
        key = rname[:7] if rname.startswith('road') else rname
        r = routes.setdefault(key, {"name": ('Route %d' % int(key[4:7])) if key.startswith('road') else 'Viridian Forest',
                                    "pts": [], "wild": route_wild(key)})
        for x, zz in pts[::max(1, len(pts) // 60)]:
            w = to_world(area, x, zz)
            r["pts"].append([round(w[0], 1), round(w[2], 1)])
    routes = {k: v for k, v in routes.items() if v["pts"] and v["wild"]}
    print('routes with wild tables:', ', '.join(sorted(routes)))
    L = json.load(open(LAYOUT))
    L["routes"] = routes
    L.update({"houses": houses, "people": people, "people_models": sorted(npc_models), "signs": signs, "models": models,
              "rooms": sorted({hh["room"] for hh in houses if "room" in hh})})
    for hh in houses:            # start on the doorstep of the player's house (Pallet, t001r01)
        if hh['key'] == 'town001_t001r01':
            a = hh['rot']
            L['spawn'] = [round(hh['door'][0] + math.sin(a) * 2, 2), round(hh['pos'][1], 2), round(hh['door'][1] + math.cos(a) * 2, 2)]
    json.dump(L, open(LAYOUT, 'w'), indent=1)
    print('%d buildings, %d people, %d signs -> %s' % (len(houses), len(people), len(signs), LAYOUT))


if __name__ == '__main__':
    main()
