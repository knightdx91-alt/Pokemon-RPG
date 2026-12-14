"""The Magnet Train between Kanto (Saffron) and Johto (Goldenrod), as in HGSS.

  python3 tools/kit/magnet_train.py <assets (pk/v1)> <kit dir> <pokeheartgold>

Run after the Kanto world (tools/lge_field.py) and Johto (tools/kit/hgss_rooms.py + compose_region.py) are built; safe to
run again. Let's Go's Saffron has no station, so one of its doorless offices on the north street (HGSS has the station on
Saffron's north side) gets Let's Go's Route 22 gatehouse door and leads into `saffron_station`, a copy of Let's Go's Route 2 gate
room (r002g02). Goldenrod's station (hgss_rooms builds it in the same gate room) and Saffron's each get an attendant
(Let's Go's staff model) with HGSS's own station lines (msg T25R0501 Goldenrod, T11R0601 Saffron): talking to them offers
the ride (pk_field action "train"), which takes you to the other station in front of its attendant and plays HGSS's
arrival line. OURS: the spot of Saffron's station, the room, the attendant's place, and no Magnet Train Pass (HGSS needs
one: its "Here is your Pass back." line is left out)."""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glb_read  # noqa: E402

TEMPLATE = 'r002g02'                    # Let's Go's Route 2 gate: doors north (z 0.7) and south (z 11.0)
KANTO_ROOM = 'saffron_station'
JOHTO_ROOM = 'johto/rooms/goldenrod_magnet_train_station_1f'
SAFFRON_CHUNK, SAFFRON_AREA = 'town011', 'area07'
DOOR_AT = [242.6, 0.0, -169.1]          # the middle of the office between t011r01 and the north gate; it faces south
DOOR_GLB = 'kit/door_road022_door01.glb'   # Let's Go's Route 22 gatehouse door
ATTENDANT = [6.0, 0.0, 3.0]             # in the gate room: by the north door, facing south (heading 0)
ARRIVE = [6.0, 4.6]                     # where the train lets you out: in front of the attendant, facing north
STAFF = 'chara/npc_tr0079_00_staffm.glb'


def hgss_msg(hg, name):
    """HGSS message file -> list of messages, each a list of pages (\\r ends a page; \\n / \\f break lines)."""
    d = json.load(open(os.path.join(hg, 'files/msgdata/msg', name)))
    out = []
    for m in (d['messages'] if isinstance(d, dict) else d):
        t = m.get('en_US', '')
        t = ''.join(t) if isinstance(t, list) else t
        pages = [p.replace('\n', ' ').replace('\f', ' ').strip() for p in t.split('\r')]
        out.append([p for p in pages if p])
    return out


def attendant(msgs, other_msgs, city, region, room):
    """An attendant: msg 3 = the ticket gate line, 4 = leaving (its Pass sentence left out), 5 = enjoy, other station's 6 =
    the arrival announcement."""
    depart = [p for p in msgs[4] if 'Pass' not in p] + msgs[5]
    return {'pos': ATTENDANT, 'heading': 0.0, 'model': STAFF, 'role': 'staffm', 'lines': msgs[3], 'action': 'train',
            'train': {'city': city, 'region': region, 'map': room, 'at': ARRIVE, 'heading': 3.14159,
                      'depart': depart, 'arrive': other_msgs[6]},
            'source': 'OURS: Magnet Train attendant (HGSS lines)'}


def main():
    out, kit, hg = sys.argv[1:4]
    gold = hgss_msg(hg, 'msg_0587_T25R0501.json')
    saff = hgss_msg(hg, 'msg_0535_T11R0601.json')
    # --- Kanto: the room ---
    tm = json.load(open(os.path.join(out, TEMPLATE, 'map.json')))
    off = json.load(open(os.path.join(out, 'world/index.json')))['offsets'][SAFFRON_AREA]
    south = next(d for d in tm['doors'] if d['pos'][2] > 5)
    rm = dict(tm, name=KANTO_ROOM, people=[attendant(saff, gold, 'Goldenrod City', 'johto', JOHTO_ROOM)], spots=[])
    rm['doors'] = [dict(south, dest=SAFFRON_AREA,
                        to=[round(DOOR_AT[0] - off[0] / 100, 2), 0.0, round(DOOR_AT[2] + 0.9 - off[1] / 100, 2)])]
    os.makedirs(os.path.join(out, KANTO_ROOM), exist_ok=True)
    json.dump(rm, open(os.path.join(out, KANTO_ROOM, 'map.json'), 'w'), separators=(',', ':'))
    # --- Kanto: the door on Saffron's street ---
    cp = os.path.join(out, 'world', SAFFRON_CHUNK, 'chunk.json')
    c = json.load(open(cp))
    dst = 'world/%s/door_station.glb' % SAFFRON_CHUNK
    shutil.copy(os.path.join(kit, DOOR_GLB), os.path.join(out, dst))
    kmats = json.load(open(os.path.join(kit, 'kit/index.json')))['materials']
    for pr in glb_read.load(os.path.join(kit, DOOR_GLB)).values():
        if pr['mat'] in kmats:
            c.setdefault('materials', {})[pr['mat']] = kmats[pr['mat']]
    c['doors'] = [d for d in c['doors'] if d.get('dest') != KANTO_ROOM] + [
        {'pos': DOOR_AT, 'rot': [0, 0, 0], 'dest': KANTO_ROOM, 'to': [south['pos'][0], 0.0, south['pos'][2] - 1.0]}]
    c['decor'] = [d for d in c['decor'] if d.get('file') != dst] + [
        {'file': dst, 'at': [DOOR_AT[0], 0.0, DOOR_AT[2] - 0.05], 'rot': 0.0, 'model': 'door_station'}]
    json.dump(c, open(cp, 'w'), separators=(',', ':'))
    ip = os.path.join(out, 'world/index.json')
    idx = json.load(open(ip))
    ent = idx['chunks'][SAFFRON_CHUNK]
    ent['doors'] = sorted(set(ent.get('doors', [])) | {KANTO_ROOM})
    if KANTO_ROOM not in idx.get('rooms', []):
        idx['rooms'] = idx.get('rooms', []) + [KANTO_ROOM]
    json.dump(idx, open(ip, 'w'), separators=(',', ':'))
    # --- Johto: Goldenrod's attendant ---
    jp = os.path.join(out, JOHTO_ROOM, 'map.json')
    j = json.load(open(jp))
    j['people'] = [p for p in j['people'] if p.get('action') != 'train'] + [
        attendant(gold, saff, 'Saffron City', 'world', KANTO_ROOM)]
    json.dump(j, open(jp, 'w'), separators=(',', ':'))
    print('Magnet Train: %s <-> %s' % (KANTO_ROOM, JOHTO_ROOM))


if __name__ == '__main__':
    main()
