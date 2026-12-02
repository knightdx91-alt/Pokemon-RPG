"""Let's Go's riding pose on Scarlet's player skeleton (owner, 2 Dec 2026: "Let's Go Eevee should have a straddling one").

    import lge_ride; anim = lge_ride.ride_anim(lge_romfs, sv_romfs, 'ri0006_wait01_loop')

Let's Go's hero (bin/archive/chara/data/tr/tr0001_00_hero.gfpak) has a riding motion per ride Pokémon, tr0001_00_ri<dex>_
wait01_loop / walk01_loop (ri0006 = Charizard, ri0142 Aerodactyl, ri0149 Dragonite...). Scarlet's player has none (its
Koraidon riding lives in the game code). The two skeletons differ in proportions and rest pose, so the motion is moved over
by WORLD rotation: for each mapped bone, D = (animated world rotation) x (rest world rotation)^-1 in Let's Go, and Scarlet's
bone gets D x (its own rest world rotation); unmapped Scarlet bones keep their rest pose relative to their parent. The waist
stays at its rest height: the game puts the hips on the seat ('hip_height'). Returns an animation dict in sv_anim.read's
shape (frames, fps, tracks {bone: {pos, rot, scale}}) for sv_character.build.
"""
import os, struct, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import la_gfpak, sv_fb, sv_anim, sv_skel
from sv_trinity import fnv1a, Romfs
from lge_model import euler_q
from sv_character import mat_quat, BASE_SKEL

HERO = 'bin/archive/chara/data/tr/tr0001_00_hero.gfpak'
MAP = {'Waist': 'waist', 'Spine1': 'spine_01', 'Spine2': 'spine_02', 'Spine3': 'spine_03', 'Neck': 'neck', 'Head': 'head',
       'Hips': 'hips'}
for s, t in (('L', 'left'), ('R', 'right')):
    MAP.update({s + 'Shoulder': t + '_shoulder', s + 'Arm': t + '_arm_01', s + 'ForeArm': t + '_arm_02', s + 'Hand': t + '_hand',
                s + 'Thigh': t + '_leg_01', s + 'Leg': t + '_leg_02', s + 'Foot': t + '_foot', s + 'Toe': t + '_toe'})


def quat_mat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def sample(t, f, default):
    """A track's value at frame f (linear; quaternions normalised)."""
    if not t:
        return np.array(default, float)
    times, vals = t['times'], np.array(t['values'], float)
    if len(times) == 1 or f <= times[0]:
        return vals[0]
    if f >= times[-1]:
        return vals[-1]
    k = int(np.searchsorted(times, f, side='right')) - 1
    a = (f - times[k]) / max(times[k + 1] - times[k], 1e-6)
    b = vals[k + 1] if len(vals[k]) < 4 or np.dot(vals[k], vals[k + 1]) >= 0 else -vals[k + 1]
    v = vals[k] * (1 - a) + b * a
    return v / np.linalg.norm(v) if len(v) == 4 else v


def lge_skeleton(pack):
    for i in range(len(pack.entries)):
        d = pack.data(i)
        try:
            r = sv_fb.root(d)
            if r.vlen >= 24 and r.vec_table(8) and r.vec_table(9):
                out = []
                for b in r.vec_table(9):
                    s = struct.unpack_from('<3f', b.b, b.pos + b.off(5)) if b.has(5) else (1, 1, 1)
                    e = struct.unpack_from('<3f', b.b, b.pos + b.off(6)) if b.has(6) else (0, 0, 0)
                    t = struct.unpack_from('<3f', b.b, b.pos + b.off(7)) if b.has(7) else (0, 0, 0)
                    out.append({'name': b.string(0), 'parent': b.scalar(2, 'i', -1), 'rot': euler_q(*e),
                                'pos': np.array(t, float), 'scale': np.array(s, float)})
                return out
        except Exception:
            pass
    raise ValueError('no model in the hero pack')


def world(nodes, local):
    """local[i] = (R 3x3, t) -> world [(R, t)]."""
    out = [None] * len(nodes)

    def w(i):
        if out[i] is None:
            p = nodes[i]['parent']
            R, t = local[i]
            if p < 0 or p >= len(nodes) or p == i:
                out[i] = (R, t)
            else:
                PR, pt = w(p)
                out[i] = (PR @ R, PR @ t + pt)
        return out[i]
    for i in range(len(nodes)):
        w(i)
    return out


def ride_anim(lge_romfs, sv_romfs, motion='ri0006_wait01_loop'):
    pack = la_gfpak.Pack(os.path.join(lge_romfs, HERO))
    L = lge_skeleton(pack)
    li = {n['name']: k for k, n in enumerate(L)}
    a = sv_anim.read(pack.data(pack.name_hash[fnv1a('tr0001_00_%s.gfbanm' % motion)]))
    rf = sv_romfs if not isinstance(sv_romfs, str) else Romfs(sv_romfs)
    S = sv_skel.read(rf.file(BASE_SKEL))['nodes']
    for n in S:
        n['R'] = sv_skel.euler(*n['rot'])[:3, :3] if np.shape(sv_skel.euler(*n['rot'])) == (4, 4) else sv_skel.euler(*n['rot'])
        n['t'] = np.array(n['pos'], float)
    si = {n['name']: k for k, n in enumerate(S)}
    l_rest = world(L, [(n['rot'], n['pos']) for n in L])
    s_rest = world(S, [(n['R'], n['t']) for n in S])
    hip_l = l_rest[li['Hips']][1][1] - l_rest[li['Origin']][1][1] if 'Origin' in li else l_rest[li['Hips']][1][1]
    hip_s = s_rest[si['hips']][1][1]
    ratio = hip_s / hip_l
    frames = int(a['frames'])
    tracks = {MAP[k]: {'pos': None, 'rot': {'times': [], 'values': []}, 'scale': None} for k in MAP}
    tracks['waist']['pos'] = {'times': [], 'values': []}
    for f in range(frames):
        loc = []
        for n in L:
            tr = a['tracks'].get(n['name'], {})
            R = quat_mat(sample(tr.get('rot'), f, mat_quat(n['rot']))) if tr.get('rot') else n['rot']
            t = sample(tr.get('pos'), f, n['pos']) if tr.get('pos') else n['pos']
            loc.append((R, np.array(t, float)))
        lw = world(L, loc)
        D = {MAP[k]: lw[li[k]][0] @ l_rest[li[k]][0].T for k in MAP}
        sw = [None] * len(S)

        def g(i):
            if sw[i] is None:
                n = S[i]
                p = n['parent']
                pr = np.eye(3) if p < 0 or p >= len(S) or p == i else g(p)
                sw[i] = D[n['name']] @ s_rest[i][0] if n['name'] in D else pr @ n['R']
            return sw[i]
        for i in range(len(S)):
            g(i)
        for k, name in MAP.items():
            i = si[name]
            p = S[i]['parent']
            pr = np.eye(3) if p < 0 or p >= len(S) or p == i else sw[p]
            loc_r = pr.T @ sw[i]
            tracks[name]['rot']['times'].append(f)
            tracks[name]['rot']['values'].append([float(x) for x in mat_quat(loc_r)])
    # Let's Go's waist track carries the rider's height above the ride (1.69 m up): left out, the game seats the hips
    tracks['waist']['pos'] = None
    return {'frames': frames, 'fps': a['fps'], 'tracks': tracks, 'hip_height': float(hip_s)}


if __name__ == '__main__':
    r = ride_anim(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else 'ri0006_wait01_loop')
    print(r['frames'], r['fps'], {k: v['rot']['values'][0] for k, v in list(r['tracks'].items())[:4]})
    print('waist', r['tracks']['waist']['pos']['values'][0])
