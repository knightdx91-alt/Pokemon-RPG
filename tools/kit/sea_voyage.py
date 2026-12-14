"""The sea between Kanto (+ Sevii) and Johto: the S.S. Aqua, the Seagallop's Olivine stop and the Sea Skim crossing.

  python3 tools/kit/sea_voyage.py <assets (pk/v1)> <pokeheartgold>

Run after Johto (compose_region) and the Sevii Islands (tools/kit/frlg_sevii.py, which lays the sea lane from Six Island
north to JOHTO_SEA); safe to run again.
- The S.S. Aqua (HGSS): Olivine's port receptionist (johto/rooms/ss_aqua_olivine_port_interior) and a new S.S. Aqua sailor
  on Vermilion's pier beside the Seagallop sailor (OURS: his spot) ride Olivine <-> Vermilion (pk_field action "train").
  HGSS's words (msg P01R0101 Olivine port, P01R0103 Vermilion port), the Ticket sentences left out (no passes: OURS).
- The Seagallop (FireRed's ferry, frlg_sevii): Olivine is a stop on every Seagallop sailor's list, and Olivine's port
  offers Vermilion (S.S. Aqua) and the Sevii harbours (OURS: HGSS has no Sevii ferry).
- Sea Skim: index "sea_links" in both regions: Johto's Route 41 sea reaches its south edge at x -352..-320; Kanto's lane
  meets it where the sea plan puts Johto (Kanto (x, z) = Johto (x + 319, z - 47)). Skimming across swaps the region and you
  carry on, still on the water (pk_field _check_sea_links). OURS: the crossing's place.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from frlg_sevii import walkable_near, HARBORS, VERMILION_DOCK  # noqa: E402
from magnet_train import hgss_msg  # noqa: E402

PORT = 'johto/rooms/ss_aqua_olivine_port_interior'
K2J = (319.0, -47.0)                      # Kanto -> Johto (the sea plan: Route 22's west ends meet)
J_EDGE = (-352.0, -320.0, 128.0)          # Johto's Route 41 sea at its south edge (x0, x1, z)
SRC = 'OURS: S.S. Aqua sailor'


def main():
    out, hg = sys.argv[1:3]
    olv = hgss_msg(hg, 'msg_0255_P01R0101.json')
    ver = hgss_msg(hg, 'msg_0257_P01R0103.json')
    depart = [p for p in olv[5] if 'Ticket' not in p]          # "We're departing soon. Get on board quick!"
    # --- Olivine's port: the receptionist ---
    pp = os.path.join(out, PORT, 'map.json')
    pm = json.load(open(pp))
    rec = min((p for p in pm['people'] if p.get('role', '').startswith('seaman')), key=lambda p: p['pos'][2])
    ax, az = walkable_near(pm, rec['pos'][0] - 1.3, rec['pos'][2])
    olivine = {'city': 'Olivine City', 'region': 'johto', 'map': PORT, 'at': [round(ax, 2), round(az, 2)],
               'heading': round(math.atan2(rec['pos'][0] - ax, rec['pos'][2] - az), 3), 'depart': depart}
    # --- Vermilion's pier: the S.S. Aqua sailor, 2 m east of the Seagallop sailor ---
    cid, (vx, vz) = VERMILION_DOCK
    cp = os.path.join(out, 'world', cid, 'chunk.json')
    c = json.load(open(cp))
    sx, sz = walkable_near(c, vx + 2.0, vz)
    bx, bz = walkable_near(c, sx, sz + 1.3)
    vermilion = {'city': 'Vermilion City', 'region': 'world', 'map': 'world', 'at': [round(bx, 2), round(bz, 2)],
                 'heading': round(math.atan2(sx - bx, sz - bz), 3), 'depart': depart}
    seagallop = None
    for p in c['people']:
        if p.get('role') == 'sailor' and p.get('action') == 'train' and p.get('source') != SRC:
            seagallop = p
    c['people'] = [p for p in c['people'] if p.get('source') != SRC] + [{
        'pos': [round(sx, 2), 0.0, round(sz, 2)], 'heading': 0.0, 'model': seagallop['model'] if seagallop else rec['model'],
        'role': 'sailor', 'lines': ver[0][:1], 'action': 'train', 'title': 'S.S. Aqua',
        'train': dict(olivine, arrive=[]), 'source': SRC}]
    # --- the Seagallop: Olivine on every list; Olivine's port lists Vermilion (S.S. Aqua) + the harbours ---
    sea_stop = dict(olivine, depart=(seagallop or {}).get('ferry', [{}])[0].get('depart', depart))
    if seagallop:
        seagallop['ferry'] = [s for s in seagallop['ferry'] if s.get('city') != 'Olivine City'] + [sea_stop]
    harbours = []
    for key, city in HARBORS:
        mp = os.path.join(out, key, 'map.json')
        if not os.path.isfile(mp):
            continue
        m = json.load(open(mp))
        for p in m['people']:
            if p.get('action') == 'train' and p.get('ferry') is not None:
                p['ferry'] = [s for s in p['ferry'] if s.get('city') != 'Olivine City'] + [sea_stop]
                harbours = harbours or [s for s in p['ferry'] if s.get('map') not in ('world', PORT)]
                own = next((s for s in (seagallop or {}).get('ferry', []) if s.get('map') == key), None)
                if own:
                    harbours.append(own)
        json.dump(m, open(mp, 'w'), separators=(',', ':'))
    json.dump(c, open(cp, 'w'), separators=(',', ':'))
    seen, stops = set(), []
    for s in harbours:
        if s['map'] not in seen:
            seen.add(s['map'])
            stops.append(s)
    rec['action'] = 'train'
    rec['title'] = 'S.S. Aqua / Seagallop'
    rec['lines'] = olv[1][:1]                                  # "Welcome to Fast Ship S.S. Aqua."
    rec['ferry'] = [vermilion] + sorted(stops, key=lambda s: s['city'])
    json.dump(pm, open(pp, 'w'), separators=(',', ':'))
    # --- Sea Skim across: the links ---
    x0, x1, z = J_EDGE
    links = {
        'johto': {'rect': [x0, z - 3.0, x1, z + 4.0], 'region': 'world', 'move': [-K2J[0], -K2J[1] + 8.0]},
        'world': {'rect': [x0 - K2J[0], z - K2J[1] - 40.0, x1 - K2J[0], z - K2J[1] - 6.0], 'region': 'johto',
                  'move': [K2J[0], K2J[1] - 2.0]},
    }
    for reg, l in links.items():
        ip = os.path.join(out, reg, 'index.json')
        idx = json.load(open(ip))
        idx['sea_links'] = [l]
        json.dump(idx, open(ip, 'w'), separators=(',', ':'))
    print('S.S. Aqua: %s <-> Vermilion; Seagallop + Olivine (%d stops at the port); sea links %s' %
          (PORT, len(rec['ferry']), links))


if __name__ == '__main__':
    main()
