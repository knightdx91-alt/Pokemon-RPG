#!/usr/bin/env python3
"""Every person and trainer Let's Go places in Kanto, with their own (canon) lines: the inventory the story rewrite
works from (owner, 3 Dec 2026: "everyone's lines need written again for the new story"; every trainer battles).

    python3 tools/lge_kanto_people.py <Let's Go romfs> <out.json>

placement.gfpak (zone = a vector entry whose strings name <zone>_zone.gfbcol): section 1 = people {0 object {0 transform
(cm, degrees)}}, section 15 = trainers {0 object, 1 sight range (cm), 2 trainer id hash}, section 17 = look-at spots.
Trainer ids: bin/trainer/trainer_id_hash_table.tbl (AHTB: u32 'AHTB', u32 count, then u64 FNV hash, u16 length, name)
in file order, so entry i = trainer_data_i / trainer_poke_i / trname_i. trainer_data (pkNX TrainerData7b): u16 class
(trtype index), u8 mode, u8 count, ..., u8 money @0x11. trainer_poke: 0x28 per Pokémon (u16 level @0x16, species @0x18,
form @0x1A, moves @0x20..). Lines: message/English/common/trmsg (TRID_<id>_TRMSG_FIGHT_START / _LOSE / _AFTER) and
message/English/script/<zone>.dat (labels msg_<zone>_<role>_NN: one speaker each).
The output holds Let's Go's text, so it stays in the private Books repo, never in this public one.
"""
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import la_gfpak                    # noqa: E402
import sv_fb                       # noqa: E402
from lge_kanto_towns import find_strings, read_text, transform, vec, pages     # noqa: E402

SKIP = re.compile(r'_(kanban|post|test|dummy|note|board|book|select|tv|pc|statue|shelf|map|box|poster|machine|bed|'
                  r'sink|desk)_')


def ahtb(path):
    b = open(path, 'rb').read()
    n = struct.unpack_from('<I', b, 4)[0]
    o, out = 8, []
    for _ in range(n):
        h, l = struct.unpack_from('<QH', b, o)
        o += 10
        out.append((h, b[o:o + l].split(b'\0')[0].decode()))
        o += l
    return out


def main():
    romfs, out = sys.argv[1], sys.argv[2]
    com = os.path.join(romfs, 'bin/message/English/common/')
    names = dict(read_text(com + 'trname.dat', com + 'trname.tbl'))
    types = [t for _, t in read_text(com + 'trtype.dat', com + 'trtype.tbl')]
    msgs = dict(read_text(com + 'trmsg.dat', com + 'trmsg.tbl'))
    species = [t for _, t in read_text(com + 'monsname.dat', com + 'monsname.tbl')]
    ids = ahtb(os.path.join(romfs, 'bin/trainer/trainer_id_hash_table.tbl'))
    by_hash = {h: (i, s) for i, (h, s) in enumerate(ids)}
    tdir = os.path.join(romfs, 'bin/trainer')

    def trainer(i, trid):
        d = open(os.path.join(tdir, 'trainer_data/trainer_data_%03d.bin' % i), 'rb').read()
        p = open(os.path.join(tdir, 'trainer_poke/trainer_poke_%03d.bin' % i), 'rb').read()
        cls, count = struct.unpack_from('<H', d, 0)[0], d[3]
        team = []
        for k in range(count):
            lv, sp, form = struct.unpack_from('<HHH', p, k * 0x28 + 0x16)
            team.append({"dex": sp, "species": species[sp] if sp < len(species) else str(sp), "level": lv,
                         "form": form})
        key = trid[len('TRID_'):]
        return {"trid": trid, "class": types[cls] if cls < len(types) else '', "name": names.get('trname_%d' % i, ''),
                "money": d[0x11], "double": d[2] != 0, "team": team,
                "start": pages(msgs.get(trid + '_TRMSG_FIGHT_START', '')),
                "lose": pages(msgs.get(trid + '_TRMSG_FIGHT_LOSE', '')),
                "after": pages(msgs.get(trid + '_TRMSG_FIGHT_AFTER', ''))}

    sdir = os.path.join(romfs, 'bin/message/English/script')
    pack = la_gfpak.Pack(os.path.join(romfs, 'bin/archive/field/placement.gfpak'))
    zones = {}
    for i in range(len(pack.entries)):
        try:
            zs = sv_fb.root(pack.data(i)).vec_table(0)
        except Exception:
            continue
        for z in zs:
            zf = next((s for s in find_strings(z) if s.endswith('_zone.gfbcol')), None)
            m = zf and re.search(r'model/([a-z0-9_]+)/([a-z0-9_]+?)_\d\d_zone', zf)
            if not m:
                continue
            area, zone = m.group(1), m.group(2)
            people = []
            for e in vec(z, 1):
                (x, y, zz), rot = transform(e)
                people.append({"pos": [round(x, 1), round(y, 1), round(zz, 1)], "heading": round(rot[1], 1)})
            trainers = []
            for e in vec(z, 15):
                (x, y, zz), rot = transform(e.table(0))          # trainers nest their object one level deeper
                h = e.scalar(2, 'Q')
                if h not in by_hash:
                    continue
                k, trid = by_hash[h]
                t = trainer(k, trid)
                t.update({"pos": [round(x, 1), round(y, 1), round(zz, 1)], "heading": round(rot[1], 1),
                          "sight": round(e.scalar(1, 'f') / 100.0, 2)})
                trainers.append(t)
            looks = [transform(e)[0] for e in vec(z, 17)]
            zones.setdefault(zone, {"area": area, "people": [], "trainers": [], "looks": [], "speakers": [],
                                    "signs": []})
            Z = zones[zone]
            Z["people"] += people
            Z["trainers"] += trainers
            Z["looks"] += [[round(v, 1) for v in l] for l in looks]
    # each zone's own text file and the room / building files that start with the same short id
    files = sorted(f[:-4] for f in os.listdir(sdir) if f.endswith('.dat'))
    for zone, Z in zones.items():
        base = re.sub(r'_\d$', '', zone)                     # road023_2 -> road023's text
        short = re.sub(r'^town(\d{3})', r't\1', base)
        if base != zone and base in zones:
            continue                                          # the split half's text stays with its first half
        mine = [f for f in files if f == base or f == short]
        for f in mine:
            for label, text in read_text(os.path.join(sdir, f + '.dat'), os.path.join(sdir, f + '.tbl')):
                if not text.strip() or text.startswith('뷿'):
                    continue
                entry = {"file": f, "label": label, "lines": pages(text)}
                (Z["signs"] if re.search(r'_(kanban|post)_', label) else
                 Z["speakers"] if not SKIP.search(label) else Z.setdefault("things", [])).append(entry)
    rooms = {}
    for f in files:
        m = re.match(r'(t\d{3}|r\d{3}|d\d{3})', f)
        if m and f not in [re.sub(r'^town(\d{3})', r't\1', z) for z in zones]:
            rooms.setdefault(f, [])
            for label, text in read_text(os.path.join(sdir, f + '.dat'), os.path.join(sdir, f + '.tbl')):
                if text.strip() and not text.startswith('뷿') and not SKIP.search(label):
                    rooms[f].append({"label": label, "lines": pages(text)})
    json.dump({"zones": zones, "rooms": rooms}, open(out, 'w'), ensure_ascii=False, indent=1)
    nt = sum(len(Z["trainers"]) for Z in zones.values())
    npp = sum(len(Z["people"]) for Z in zones.values())
    ns = sum(len(Z["speakers"]) for Z in zones.values()) + sum(len(v) for v in rooms.values())
    print('%d zones, %d people spots, %d trainers, %d speakers, %d rooms -> %s' % (len(zones), npp, nt, ns, len(rooms), out))


if __name__ == '__main__':
    main()
