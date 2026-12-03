#!/usr/bin/env python3
"""Kanto's towns in Scarlet's look: buildings, people and signs where Let's Go has them (WORLD_PLAN.md).

    python3 tools/lge_kanto_towns.py <Let's Go romfs> <Scarlet romfs> [<Legends Z-A romfs>]

Rooms come from Scarlet (field_graphic/common_model) and Legends Z-A (field/model/t1/t1_i: furnished Lumiose rooms; Z-A's
romfs is only needed to convert those the first time).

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
# house rooms in turn: Scarlet's three and Legends Z-A's furnished flats (t1_i005, t1_i001_3, t1_i001_5)
ROOMS = ['a_com_house_a01', 't1_i005', 'a_com_house_a02', 't1_i001_3', 'a_com_house_a03', 't1_i001_5']
LAB_ROOM = 't1_i006_2'                         # Z-A's lab (machines, terminals) for Oak's lab
ZA_ROOM = re.compile(r't1_i\d')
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
    'za_pokecen': {"spawn": [1.3, 0.5, 1.0], "heading": -3 * PI / 4, "floor": 0.5, "staff": [-1.0, -3.95, 0],
                   "spots": [[-4.2, -1.8, PI / 2], [-3.8, 1.4, PI / 2], [2.0, -2.8, -PI / 2]]},
    'a_t01_i01': {"spawn": [0, 0, -1.3], "heading": PI, "spots": [[-2.5, -3.0, 0.97], [3.5, -2.0], [-4, -6.0]]},   # (2, -4.5) was inside the stairs
    'a_com_house_a01': {"spawn": [0, 0, -1.3], "heading": PI, "spots": [[1.3, -4.6, 0.0], [-1.3, -3.4, PI / 2], [1.4, -2.6, -PI / 2]]},
    # Legends Z-A rooms (floor y 0; the way in is the gap in the +z wall; spots found with a floor probe)
    't1_i015': {"spawn": [0.1, 0, 5.6], "heading": PI, "staff": [3.1, 2.0, -PI / 2],
                "spots": [[-3.2, -2.0, PI / 2], [-1.0, -8.0, 0.0], [2.5, -9.0, PI], [-3.0, 3.5, PI / 2]]},
    't1_i006_2': {"spawn": [0.4, 0, -3.2], "heading": 0.0, "staff": [-0.4, -1.6, 0.0],
                  "spots": [[-5.4, 1.4, PI / 2], [4.6, 2.4, -PI / 2]]},
    't1_i005': {"spawn": [-0.9, 0, 5.8], "heading": PI, "spots": [[1.0, 1.5, PI], [-2.5, 0.5, PI / 2], [3.0, -4.3, 0.0]]},
}
ROOMSPEC['t1_i001_3'] = ROOMSPEC['t1_i001_5'] = ROOMSPEC['t1_i005']
ROOMSPEC['a_com_house_a02'] = ROOMSPEC['a_com_house_a03'] = ROOMSPEC['a_com_house_a01']
# Gym lobby by the Gym's type (Scarlet tints its generic lobby per Gym); Pewter gets the League-crest lobby
GYM_ROOM = {'town002': 'a_com_building_a01', 'town003': 'a_t03_g01', 'town004': 'a_com_building_a04',
            'town006': 'a_com_building_a02', 'town007': 'a_com_building_a03', 'town008': 'a_com_building_a02',
            'town009': 'a_com_building_a03', 'town011': 'a_com_building_a01'}
SHOP_ROOM = 'a_t10_i01'                        # Scarlet's store (Z-A's t1_i015 is a café, not a shop)
# Legends Z-A's Pokémon Center (tools/za_pokecen.py -> build/sv/za_pokecen.glb): the same corner building outside and in
PC_ROOM = PC_BUILDING = 'za_pokecen'
PC_DOOR = (2.7, 2.7)                 # the entrance arch (model coordinates), facing (1, 1)
PC_BOUNDS = {"min": [-6.05, 0.0, -6.06], "max": [3.0, 5.9, 3.0]}     # walls only: the arch corner stays reachable
# Let's Go's placed decor (zone sections 2 and 5) -> Scarlet plants / Legends Z-A street pieces in the same spots.
# A Let's Go flower patch is ~1.5 m across; Scarlet's flowers are single plants, so each patch becomes a small cluster.
FLOWERS = ['plants_me_cosmos02_pink', 'plants_me_amapola02_red', 'plants_me_cosmos01_yellow', 'plants_un_geranium02_red',
           'plants_me_cosmos02_blue', 'plants_me_rockpurslane01_purple', 'plants_me_amapola01_white',
           'plants_un_garden_cosmos02_orange', 'plants_me_rockpurslane01_yellow', 'plants_gardenflower01']
DECOR = [(r'flowers?(\d+)', 'flowers'), (r'flowers_arran', 'flowers'), (r'grass0[23]', 'plants_me_pampasgrass01'),
         (r'grass0[45]', 'plants_me_bush01'), (r'iaigiri_tree', 'plants_me_tree_bushtree01'), (r'_lamp0', 'za_lamp01')]
BLOCKS = {'plants_me_tree_bushtree01': 0.8, 'za_lamp01': 0.3}       # radius in metres; flowers and grass don't block
ZA_LAMP = 'field/model/t1/t1_b/t1_b_justice/t1_b_justice_lamp01.trmdl'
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
    return map_wild('MAP_VIRIDIAN_FOREST' if name.startswith('forest') else 'MAP_ROUTE%d' % int(name[4:7]))


WATER_SLOTS = [60, 30, 5, 4, 1]                # FireRed's Surf slots


def map_wild(want, kind='land_mons'):
    """Any FireRed map's land Pokémon (MAP_MT_MOON_1F ...); kind='water_mons' = its Surf table."""
    if not os.path.exists(FRLG_ENC):
        return []
    enc = json.load(open(FRLG_ENC))['wild_encounter_groups'][0]['encounters']
    e = next((e for e in enc if e['map'] == want and e['base_label'].endswith('_FireRed') and kind in e), None)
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
    for i, (mon, w) in enumerate(zip(e[kind]['mons'], SLOTS if kind == 'land_mons' else WATER_SLOTS)):
        key = mon['species'].replace('SPECIES_', '')
        dex = by_name.get(key)
        if dex is None:
            continue
        # land: one entry per species; water: one per slot (Route 21's five Tentacool slots run Lv 5 to 40 at 60 % .. 1 %)
        o = out.setdefault(dex if kind == 'land_mons' else (dex, i), {"dex": dex, "name": sp[str(dex)]['name'].upper(), "w": 0,
                                 "h": round(max(0.25, dexh.get(dex) or float(sp[str(dex)].get('height', 30)) / 100.0), 2),
                                 "speed": round(0.5 + sp[str(dex)]['stats']['spe'] / 80.0, 2),
                                 "min": mon['min_level'], "max": mon['max_level']})
        o['w'] += w
        o['min'] = min(o['min'], mon['min_level']); o['max'] = max(o['max'], mon['max_level'])
    return list(out.values())


def main():
    lge, svr = sys.argv[1], sys.argv[2]
    zar = sys.argv[3] if len(sys.argv) > 3 else None
    lay = json.load(open(os.path.join(ROOT, 'game/data/kanto_layout.json')))['areas']
    world = json.load(open(os.path.join(ROOT, 'game/data/world.json')))
    reg = next(r for r in world['regions'] if r['id'] == 'kanto')
    rox, roz = reg['origin']
    npz = np.load(os.path.join(ROOT, 'build/world/kanto.npz'))
    h, water, splat, tall = npz['h'], npz['water'], npz['splat'], npz['tall']

    def to_world(area, x, z):
        ox, oz = lay[area]
        gx, gz = lge_kanto.warp(x + ox, z + oz)
        gx, gz = float(gx), float(gz)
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
        if folder == 'tr0350_researcher':           # Professor Oak: the trainer model with mouth shapes + Let's Go Oak's motions
            dst = os.path.join(MODELS, 'npc_oak3.glb')
            if not os.path.exists(dst):
                sv_character.oak_lge(rf, lge, dst)
            return 'npc_oak3'
        name = 'npc_' + folder
        dst = os.path.join(MODELS, name + '.glb')
        if not os.path.exists(dst):
            sv_character.townsperson(rf, dst, folder)
        return name

    houses, people, signs, models, npc_models, room_props = [], [], [], {}, set(), []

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

    def visitors(lines, spots, room, i0=0, y=0.0):
        for i, ((label, text), sp) in enumerate(zip(talkers(lines), spots)):
            role = label.split('_')[2] if label.count('_') >= 2 else ''
            folder = next((f for pat, f in ROLE if re.search(pat, role)), FALLBACK[(i + i0) % len(FALLBACK)])
            add(folder, [sp[0], y, sp[1]], sp[2] if len(sp) > 2 else 0.0, pages(text), room)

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
            gym = json.load(open(os.path.join(os.path.dirname(__file__), 'kanto_gym_teams.json'))).get(town)
            if gym:      # a battle (FireRed's teams, tools/kanto_gym_teams.json)
                leader = gym['name']
                add('tr1000_brother', [ld[0], 0.0, ld[1]], ld[2], ["I'm %s, the Gym Leader of %s." % (leader, tname),
                    "Show me what you and your Pokémon can do!"], key, action="battle", trainer={
                        'name': 'Gym Leader ' + leader, 'id': 'gym_' + town, 'badge': gym['badge'], 'team': gym['team'],
                        'prize': 100 * max(l for _, l in gym['team']),
                        'win': ["Well done. You've earned the %s." % gym['badge']],
                        'again': ["You've already beaten me. Keep going, there are more Gyms out there!"]})
            else:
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
        elif kind == 'pc':      # the nurse behind Z-A's counter (the machine is part of the model), Let's Go's visitors
            st = spec["staff"]; fy = spec.get("floor", 0.0)
            add(STAFF_PC, [st[0], fy, st[1]], st[2], NURSE, key, action="heal", after=NURSE_AFTER)
            visitors(script_lines(dest, exact=True), spec["spots"], key, y=fy)
        elif kind == 'house':
            visitors(script_lines(dest), spec["spots"], key, i0=len(key))
        elif kind == 'lab':     # Professor Oak and his aides (Let's Go's lab text)
            st = spec["staff"]
            add('tr0350_researcher', [st[0], 0.0, st[1]], st[2], ["Ah, there you are! The world of Pokémon awaits.",
                "Come and see me whenever you like. I'm always glad to hear how your Pokédex is coming along."], key)
            visitors(script_lines(dest), spec["spots"], key)

    rox_, roz_ = rox, roz
    PATHS = {20, 14, 52}             # lge_kanto's path / soil / paving layers: keep the town's roads clear

    def free_spot(x, z, a, b, others):
        """Can a building with bounds b turned by a stand at world (x, z)? Flat dry open ground, off paths and grass."""
        mn, mx = b['min'], b['max']
        hx, hz = (mx[0] - mn[0]) / 2 + 2.5, (mx[2] - mn[2]) / 2 + 2.5
        R = np.hypot(hx, hz)
        for o in others:
            if np.hypot(x - o[0], z - o[1]) < R + o[2]:
                return False
        ca, sa = np.cos(a), np.sin(a)
        hs_ = []
        on_path = 0
        for u in np.linspace(-hx, hx, 7):
            for v in np.linspace(-hz, hz + 3.0, 8):          # +3 m: the doorstep in front stays clear too
                gx, gz = x - rox_ + u * ca + v * sa, z - roz_ - u * sa + v * ca
                i, j = int(gz), int(gx)
                if not (0 <= i < h.shape[0] - 1 and 0 <= j < h.shape[1] - 1):
                    return False
                hv = float(h[i, j])
                w = water[min(i // 2, water.shape[0] - 1), min(j // 2, water.shape[1] - 1)]
                if hv < 0.6 or (not np.isnan(w) and w > hv - 0.3):
                    return False
                sp_ = splat[min(i, splat.shape[0] - 1), min(j, splat.shape[1] - 1)]
                if int(sp_[1]) in PATHS and int(sp_[3]) > 110:
                    on_path += 1
                if tall[min(i * 2, tall.shape[0] - 1), min(j * 2, tall.shape[1] - 1)] > 0:
                    return False
                hs_.append(hv)
        return max(hs_) - min(hs_) < 1.2      # (towns are paved / soil almost everywhere, so paths can't be told apart)

    def add_extras(town, tname, styles, talk):
        """More houses than Let's Go has (owner: "make the towns bigger, add more buildings"), each with a room and residents."""
        mine = [hh for hh in houses if hh['town'] == town and 'door' in hh]
        if not mine or town in ('town010',):
            return
        cx = float(np.mean([hh['door'][0] for hh in mine])); cz = float(np.mean([hh['door'][1] for hh in mine]))
        rad = max(np.hypot(hh['door'][0] - cx, hh['door'][1] - cz) for hh in mine) + 12.0
        others = []
        for hh in houses:
            if hh['town'] == town:
                b = bounds[hh['model']]
                others.append((hh['pos'][0], hh['pos'][2], np.hypot(b['max'][0] - b['min'][0], b['max'][2] - b['min'][2]) / 2 + 2))
                if 'door' in hh:
                    others.append((hh['door'][0], hh['door'][1], 4.0))
        for p_ in people + signs:            # keep clear of where Let's Go puts its people and signs (they mark the streets)
            if p_.get('town') == town and 'room' not in p_:
                others.append((p_['pos'][0], p_['pos'][2], 3.0))
        want = max(6, int(len(mine) * 1.6))
        rng = np.random.default_rng(int(town[4:]) * 31)
        pts = [(cx + r_ * np.cos(t_), cz + r_ * np.sin(t_)) for r_ in np.arange(14.0, rad, 7.0)
               for t_ in np.linspace(0, 2 * PI, max(8, int(2 * PI * r_ / 7.0)), endpoint=False)]
        rng.shuffle(pts)
        n = 0
        for x, z in pts:
            if n >= want:
                break
            m = model(styles[n % len(styles)])
            if not m:
                continue
            a = float(np.arctan2(cx - x, cz - z))           # front door toward the town's middle
            a = round(a / (PI / 2)) * (PI / 2) if rng.random() < 0.7 else a     # mostly on the town's grid
            if not free_spot(x, z, a, bounds[m], others):
                continue
            b = bounds[m]
            depth = b['max'][2]
            fwd = (np.sin(a), np.cos(a))
            y = float(h[int(z - roz_), int(x - rox_)])
            key = '%s_extra%02d' % (town, n)
            room = ROOMS[(n + len(mine)) % len(ROOMS)]
            spec = ROOMSPEC[room]
            hs = {"key": key, "model": m, "pos": [round(x, 2), round(y, 2), round(z, 2)], "rot": round(a, 4),
                  "door": [round(x + fwd[0] * (depth + 1.5), 2), round(z + fwd[1] * (depth + 1.5), 2)], "kind": "house",
                  "town": town, "room": room, "room_spawn": spec["spawn"], "room_heading": round(spec["heading"], 4)}
            houses.append(hs)
            others.append((x, z, np.hypot(b['max'][0] - b['min'][0], b['max'][2] - b['min'][2]) / 2 + 2))
            others.append((hs['door'][0], hs['door'][1], 4.0))
            if talk:
                visitors([talk[(n * 2 + k) % len(talk)] for k in range(2)], spec["spots"], key, i0=n + 3)
            n += 1
        print('  %s: %d extra houses' % (tname, n), flush=True)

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
                m = PC_BUILDING
                bounds[m] = PC_BOUNDS
            if not m:
                continue
            a = np.radians(ry)
            fwd = np.array([np.sin(a), np.cos(a)])           # the way the door faces (+z when 0)
            door = to_world(area, x, zz)
            b = bounds[m]
            depth = b['max'][2]                              # the model's front is its +z face
            cx, cz = door[0] - fwd[0] * depth, door[2] - fwd[1] * depth
            rot = a
            if kind == 'pc':                                 # Z-A's Center: its arch looks along (1, 1), not +z
                rot = a - PI / 4
                cx = door[0] - (PC_DOOR[0] * np.cos(rot) + PC_DOOR[1] * np.sin(rot))
                cz = door[2] - (-PC_DOOR[0] * np.sin(rot) + PC_DOOR[1] * np.cos(rot))
            key = '%s_%s' % (town, dest)
            hs = {"key": key, "model": m, "pos": [round(cx, 2), door[1], round(cz, 2)], "rot": round(float(rot), 4),
                  "door": [round(door[0] + fwd[0] * 1.5, 2), round(door[2] + fwd[1] * 1.5, 2)], "kind": kind, "town": town}
            if rot != a:
                hs["face"] = round(float(a), 4)
            if kind == 'house':
                hs["room"] = 'a_t01_i01' if dest == 't001r01' else ROOMS[(k - 1) % len(ROOMS)]
            elif kind == 'gym':
                hs["room"] = GYM_ROOM.get(town, 'a_com_building_a01')
            elif kind in ('shop', 'league'):
                hs["room"] = SHOP_ROOM
            elif kind == 'pc':
                hs["room"] = PC_ROOM
            elif kind == 'lab':
                hs["room"] = LAB_ROOM
            houses.append(hs)
            if "room" in hs:
                spec = ROOMSPEC[hs["room"]]
                hs["room_spawn"], hs["room_heading"] = spec["spawn"], round(spec["heading"], 4)
                inside_people(hs, spec, dest, kind, town, name)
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
        add_extras(town, name, styles, talk)
        print(town, name, '%d buildings, %d people, %d lines, %d signs' % (
            sum(1 for hh in houses if hh['town'] == town), len(spots), len(talk),
            sum(1 for s in signs if s['town'] == town)), flush=True)
    import sv_model
    zrf = None
    for room in sorted({hh["room"] for hh in houses if "room" in hh}):      # the rooms' own models
        dst = os.path.join(MODELS, room + '.glb')
        if room == PC_ROOM:
            continue                     # made by tools/za_pokecen.py from Legends Z-A
        if ZA_ROOM.match(room):
            if not os.path.exists(dst):
                zrf = zrf or sv_trinity.Romfs(zar)
                sv_model.MAX_TEX = 512
                sv_model.convert(zrf, 'field/model/t1/t1_i/%s/%s.trmdl' % (room, room), dst)
            continue
        if not os.path.exists(dst):
            sv_model.MAX_TEX = 256 if room in ('a_t01_i01', SHOP_ROOM) else 1024
            sv_model.convert(rf, 'field_graphic/common_model/%s/%s.trmdl' % (room, room), dst)
    for hh in houses + room_props:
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
    # decor
    decor = []
    for area, town, z in zones(lge):
        for sec in (2, 5):
            for i, e in enumerate(vec(z, sec)):
                ss = find_strings(e)
                src = next((x for x in ss if 'buildmodel/' in x), '')
                m = next((mm for pat, mm in DECOR if re.search(pat, src)), None)
                if not m:
                    continue
                (x, y, zz), rot = transform(e)
                w = to_world(area, x, zz)
                a = round(float(np.radians(rot[1])), 3)
                if any(np.hypot(w[0] - hh['door'][0], w[2] - hh['door'][1]) < 2.0 for hh in houses if 'door' in hh):
                    continue                                   # never on a doorstep
                if m == 'flowers':
                    num = int((re.search(r'(\d+)', src.split('/')[-1]) or [0, len(decor)])[1])
                    rng = np.random.default_rng(int(abs(x * 7 + zz * 13)) % 100000)
                    for k in range(5):
                        dx, dz = rng.uniform(-0.7, 0.7, 2)
                        decor.append({"model": FLOWERS[(num + k // 3) % len(FLOWERS)], "pos": [round(w[0] + dx, 2), w[1],
                                      round(w[2] + dz, 2)], "rot": round(float(rng.uniform(0, 6.28)), 2),
                                      "scale": round(float(rng.uniform(0.9, 1.2)), 2), "town": town})
                else:
                    d = {"model": m, "pos": w, "rot": a, "town": town}
                    if m in BLOCKS:
                        d["block"] = BLOCKS[m]
                    decor.append(d)
    # flower patches from tools/lge_kanto.py (meadows, town lawns): 3-5 Scarlet flowers each, clear of buildings and doors
    fl = npz['flowers'] if 'flowers' in npz.files else np.zeros((0, 3), np.float32)
    rng = np.random.default_rng(31)
    if len(fl) > 20000:                       # a phone budget: ~80k flowers over the region
        fl = fl[rng.choice(len(fl), 20000, replace=False)]
    hp = np.array([[hh['pos'][0], hh['pos'][2]] for hh in houses]) if houses else np.zeros((0, 2))
    dp = np.array([hh['door'] for hh in houses if 'door' in hh]) if houses else np.zeros((0, 2))
    added = 0
    for gx, y, gz in fl:
        wx, wz = rox + float(gx), roz + float(gz)
        if len(hp) and np.min(np.hypot(hp[:, 0] - wx, hp[:, 1] - wz)) < 9.0:
            continue
        if len(dp) and np.min(np.hypot(dp[:, 0] - wx, dp[:, 1] - wz)) < 4.0:
            continue
        pick = int(rng.integers(len(FLOWERS)))
        for k in range(int(rng.integers(3, 6))):
            dx, dz = rng.uniform(-0.8, 0.8, 2)
            decor.append({"model": FLOWERS[(pick + k // 3) % len(FLOWERS)], "pos": [round(wx + dx, 2), round(float(y), 2),
                          round(wz + dz, 2)], "rot": round(float(rng.uniform(0, 6.28)), 2),
                          "scale": round(float(rng.uniform(0.9, 1.25)), 2)})
            added += 1
    print('flower patches ->', added, 'flowers')
    if not os.path.exists(os.path.join(MODELS, 'za_lamp01.glb')) and zar:
        zrf = zrf or sv_trinity.Romfs(zar)
        sv_model.MAX_TEX = 512
        sv_model.convert(zrf, ZA_LAMP, os.path.join(MODELS, 'za_lamp01.glb'))
    print('decor:', len(decor), dict(__import__('collections').Counter(d['model'] for d in decor)))
    # paving in front of every door and a footpath from it to the nearest street, painted into the region's splat
    # (tools/world_tiles.py, run after this, cuts the tiles from it)
    PAVE = 52
    sp = npz['splat'].copy()
    street = (sp[..., 1] == PAVE) & (sp[..., 3] > 128)
    sz, sx = np.nonzero(street)
    N_ = sp.shape[0]

    def paint(cx, cz, r):
        x0, x1 = max(int(cx - r - 1), 0), min(int(cx + r + 2), N_)
        z0, z1 = max(int(cz - r - 1), 0), min(int(cz + r + 2), N_)
        if x0 >= x1 or z0 >= z1:
            return
        gz_, gx_ = np.mgrid[z0:z1, x0:x1]
        a = np.clip((r - np.hypot(gx_ + 0.5 - cx, gz_ + 0.5 - cz)) / 1.2 + 0.5, 0, 1)
        sub = sp[z0:z1, x0:x1]
        w = np.maximum(sub[..., 3] * (sub[..., 1] == PAVE), a * 255)
        on = a > 0
        sub[..., 1] = np.where(on, PAVE, sub[..., 1])
        sub[..., 3] = np.where(on, w, sub[..., 3]).astype(np.uint8)
        sub[..., 2] = np.where(on, 255 - sub[..., 3], sub[..., 2]).astype(np.uint8)
    painted = 0
    for hh in houses:
        if 'door' not in hh:
            continue
        dx, dz = hh['door'][0] - rox, hh['door'][1] - roz
        a_ = float(hh.get('rot', 0.0))
        fx, fz = math.sin(a_), math.cos(a_)                   # the front (+z of the model) after its turn
        cx, cz = dx + fx * 2.5, dz + fz * 2.5
        paint(cx, cz, 3.2)
        if len(sx):
            k = int(np.argmin((sx - cx) ** 2 + (sz - cz) ** 2))
            tx, tz = float(sx[k]), float(sz[k])
            d = math.hypot(tx - cx, tz - cz)
            if d < 45:
                for t_ in np.linspace(0, 1, max(int(d), 2)):
                    paint(cx + (tx - cx) * t_, cz + (tz - cz) * t_, 1.4)
        painted += 1
    np.savez_compressed(os.path.join(ROOT, 'build/world/kanto.npz'), **{k: (sp if k == 'splat' else npz[k]) for k in npz.files})
    print('paved door fronts + footpaths:', painted)
    L = json.load(open(LAYOUT))
    L["decor"] = decor
    L["routes"] = routes
    L["room_props"] = room_props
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
