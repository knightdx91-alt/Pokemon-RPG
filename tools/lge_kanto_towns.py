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
                'lab' if dest in SPECIAL else 'house' if re.match(r't\d{3}r\d', dest) else None
            if kind is None:
                continue
            m = gym if kind == 'gym' else model(SPECIAL[dest]) if kind == 'lab' else \
                model(shop) if kind == 'shop' and shop else model(styles[k % len(styles)])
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
            key = '%s_%s' % (town, dest)
            hs = {"key": key, "model": m, "pos": [round(cx, 2), door[1], round(cz, 2)], "rot": round(float(a), 4),
                  "door": [round(door[0] + fwd[0] * 1.5, 2), round(door[2] + fwd[1] * 1.5, 2)], "kind": kind, "town": town}
            if kind == 'house':
                hs["room"] = 'a_t01_i01' if dest == 't001r01' else ROOMS[(k - 1) % len(ROOMS)]
            houses.append(hs)
            if kind == 'pc':                                 # the stand's machine and screen
                for part, off in ((pc_parts[1], (0.0, 0.0)), (pc_parts[2], (1.6, 0.4))):
                    if part:
                        houses.append({"key": key + '_' + part, "model": part, "pos": [round(cx + off[0], 2), door[1],
                                       round(cz + off[1], 2)], "rot": round(float(a), 4), "kind": "prop", "town": town})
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
    for hh in houses:
        b = bounds[hh['model']]
        models[hh['model']] = {"min": b['min'], "max": b['max']}
    L = json.load(open(LAYOUT))
    L.update({"houses": houses, "people": people, "people_models": sorted(npc_models), "signs": signs, "models": models,
              "rooms": ROOMS + ['a_t01_i01']})
    for hh in houses:            # start on the doorstep of the player's house (Pallet, t001r01)
        if hh['key'] == 'town001_t001r01':
            a = hh['rot']
            L['spawn'] = [round(hh['door'][0] + math.sin(a) * 2, 2), round(hh['pos'][1], 2), round(hh['door'][1] + math.cos(a) * 2, 2)]
    json.dump(L, open(LAYOUT, 'w'), indent=1)
    print('%d buildings, %d people, %d signs -> %s' % (len(houses), len(people), len(signs), LAYOUT))


if __name__ == '__main__':
    main()
