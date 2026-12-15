"""Johto part 5: HGSS's own Gyms (hgss_rooms.build, style 'gym'): each Gym's tiles, trainers and Leader from pokeheartgold,
with the puzzles HGSS runs from scripts / moving parts replaced by fixed stand-ins (OURS, listed here):

  heights   HGSS stacks some Gyms tall (Violet's walkways are 29 m above the lobby, reached by a lift); pk_field has no
            lifts, so every height is squashed to at most 1.5 m from the door's floor (h' = clamp(h - h0, -3, 3) / 2).
  void      only tiles you can reach from the door are drawn (+ walls within 2 tiles of them); HGSS's backdrop tiles go.
  Azalea    the carts that run on the Spinarak rope rails: each rail column is a walkway across the web, and one walkway
            joins the middle platform to the right one (HGSS switches the cart tracks for that).
  Blackthorn the moving platforms over the lava: the four warp panels chain island to island (panel k -> panel k + 1, the
            last back to the first), as pk_field's same-room doors (like cave ladders).
  Mahogany  the ice blocks (objects "ice") are solid stoppers on the ice; room 2's second block is moved (ICE_MOVED).

Leaders: TRAINER_LEADER_* teams / lose lines from trainers.json, intro = the Leader's own map text, Badge on a win (pk_field
_story_win), the Gym battle theme. Models: Let's Go has no Johto Leaders; stand-ins by type below (OURS).
"""
import math

LEADERS = {
    1: ('TRAINER_LEADER_FALKNER_FALKNER', 'Falkner', 'Zephyr Badge', 'npc_tr0059_00_youngm'),
    2: ('TRAINER_LEADER_BUGSY_BUGSY', 'Bugsy', 'Hive Badge', 'npc_tr0026_00_bugcatcher'),
    3: ('TRAINER_LEADER_WHITNEY', 'Whitney', 'Plain Badge', 'npc_tr0028_00_miniskirt'),
    4: ('TRAINER_LEADER_MORTY_MORTY', 'Morty', 'Fog Badge', 'npc_tr0029_00_elitem'),
    5: ('TRAINER_LEADER_CHUCK_CHUCK', 'Chuck', 'Storm Badge', 'npc_tr0031_00_karate'),
    6: ('TRAINER_LEADER_JASMINE_JASMINE', 'Jasmine', 'Mineral Badge', 'npc_tr0033_00_woman'),
    7: ('TRAINER_LEADER_PRYCE_PRYCE', 'Pryce', 'Glacier Badge', 'npc_tr0064_00_oldm'),
    8: ('TRAINER_LEADER_CLAIR_CLAIR', 'Clair', 'Rising Badge', 'npc_tr0030_00_elitef'),
}
WATER = ('WATER', 'SEA', 'POND', 'RIVER', 'WATERFALL')


def leader(o, trainers, charas):
    """The Leader record for a SPRITE_GSLEADER<n> object (Johto's eight), or None."""
    sp = str(o.get('spriteId', ''))
    if not sp.startswith('SPRITE_GSLEADER'):
        return None
    try:
        n = int(sp.replace('SPRITE_GSLEADER', ''))
    except ValueError:
        return None
    if n not in LEADERS or LEADERS[n][0] not in trainers:
        return None
    tid, name, badge, model = LEADERS[n]
    tr = dict(trainers[tid], name='Leader ' + name, music='gym')
    return {'trainer': tr, 'badge': badge, 'model': model if model in charas else None}


ICE_MOVED = {'MAP_MAHOGANY_GYM_ROOM_2': {(8, 10): (7, 6)}}


def prepare(mname, L):
    """Changes L (an hgss_rooms.map_layout) in place as the docstring says; returns the warp panels [(gx, gz)] in chain
    order (Blackthorn) for hgss_rooms.build to turn into same-room doors."""
    c0 = min(c['col'] for c in L['cells'])
    r0 = min(c['row'] for c in L['cells'])
    at = {}
    for c in L['cells']:
        for i in range(1024):
            at[((c['col'] - c0) * 32 + i % 32, (c['row'] - r0) * 32 + i // 32)] = (c, i)
    m = L['maps'][mname]

    def get(t, k):
        c, i = at[t]
        return c[k][i]

    def put(t, k, v):
        c, i = at[t]
        c[k][i] = v

    def drawn(t):
        return t in at and bool(get(t, 'tex_top'))

    def open_(t):
        return drawn(t) and not get(t, 'block') and t not in people
    people = set()
    starts = [(w['x'], w['z']) for w in m['warps'] if (w['x'], w['z']) in at]
    # Mahogany: the ice blocks are stoppers. HGSS lets you push them; ours stay put, so room 2's second block stands
    # where the puzzle needs it (ICE_MOVED, OURS: with both at their HGSS spots the leader room's door can't be reached)
    for o in m['objects']:
        mv = ICE_MOVED.get(mname, {}).get((o['x'], o['z']))
        if mv and str(o.get('id', '')).endswith(('_ice', '_ice_2')):
            o['x'], o['z'] = mv
    for o in m['objects']:
        oid = str(o.get('id', ''))
        if (oid.endswith('_ice') or '_ice_' in oid) and (o['x'], o['z']) in at:
            put((o['x'], o['z']), 'block', 1)
    # Azalea: rope rails = walkways
    if mname == 'MAP_AZALEA_GYM':
        rails = {}
        for t in at:
            if str(get(t, 'tex_top')).startswith('g5rope'):
                rails.setdefault(t[0], []).append(t[1])
        for x, zs in rails.items():
            lo, hi = min(zs), max(zs)
            for sx, sz in starts:
                if sx == x:
                    hi = max(hi, sz)
                    lo = min(lo, sz)
            for z in range(lo, hi + 1):
                t = (x, z)
                if t not in at:
                    continue
                if get(t, 'block') or not get(t, 'tex_top'):
                    put(t, 'block', 0)
                    put(t, 'tex_top', 'bridge_floor')
                    put(t, 'h', 0.0)
        # HGSS switches the cart tracks to reach the right-hand platforms; here one walkway joins the middle platform to
        # the right one at z 20 (OURS), so the right rail (and its two trainers) can be reached
        for x in range(11, 15):
            t = (x, 20)
            if t in at and (get(t, 'block') or not get(t, 'tex_top')):
                put(t, 'block', 0)
                put(t, 'tex_top', 'bridge_floor')
                put(t, 'h', 0.0)
    # warp panels (Blackthorn): bottom island first, chained upward
    panels = sorted((t for t in at if get(t, 'beh') == 'WARP_PANEL'), key=lambda t: (-t[1], t[0]))
    # heights from the door's floor, squashed
    h0 = get(starts[0], 'h') if starts else 0.0
    for t in at:
        if drawn(t):
            put(t, 'h', round(max(-3.0, min(3.0, get(t, 'h') - h0)) * 0.5, 3))
    # what you can reach from the door (ice slides, panel jumps)
    # people on or beside the ice stand in the way and stop slides (HGSS; elsewhere a Gym's trainers stand on narrow paths
    # you're meant to pass after the battle, e.g. Ecruteak's, so they don't block there: OURS)
    people = {(o['x'], o['z']) for o in m['objects'] if any(
        (o['x'] + a, o['z'] + b) in at and get((o['x'] + a, o['z'] + b), 'beh') == 'ICE'
        for a, b in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)))}
    passed = set()
    seen = set(s for s in starts if open_(s))
    q = list(seen)
    while q:
        x, z = q.pop()
        nxt = []
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (x + dx, z + dz)
            if not open_(n):
                continue
            if get(n, 'beh') == 'ICE':
                while get(n, 'beh') == 'ICE':
                    passed.add(n)
                    nn = (n[0] + dx, n[1] + dz)
                    if not open_(nn):
                        break
                    n = nn
            nxt.append(n)
        if (x, z) in panels:
            p = panels[(panels.index((x, z)) + 1) % len(panels)]
            nxt += [(p[0] + a, p[1] + b) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)) if open_((p[0] + a, p[1] + b))]
        for n in nxt:
            if n not in seen:
                seen.add(n)
                q.append(n)
    seen |= passed
    keep = set(seen)
    for (x, z) in seen:
        for a in range(-2, 3):
            for b in range(-2, 3):
                t = (x + a, z + b)
                if drawn(t) and get(t, 'block'):
                    keep.add(t)
    for (x, z) in people:                        # the floor people stand on
        if drawn((x, z)) and any((x + a, z + b) in seen for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            keep.add((x, z))
    for t in at:
        if drawn(t) and get(t, 'beh') == 'ICE':     # the whole ice field stays (a pruned tile would become a stopper)
            keep.add(t)
    for t in at:
        if t not in keep:
            put(t, 'tex_top', '')
        if not get(t, 'tex_top'):
            put(t, 'h', math.nan)
    return panels, sorted(people)
