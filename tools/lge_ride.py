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
    return retarget(lge_romfs, sv_romfs, HERO, 'tr0001_00_' + motion, BASE_SKEL, seated=True)


FINGERS = {'A': 'thumb', 'B': 'index', 'C': 'middle', 'D': 'ring', 'E': 'pinky'}


def retarget(lge_romfs, sv_romfs, pack_path, motion, target_skel=BASE_SKEL, seated=False):
    """Any Let's Go trainer motion (pack_path = .../tr/trNNNN_00_<name>.gfpak, motion = its .gfbanm name without the
    extension) on a Scarlet skeleton by world rotation. Standing motions (seated False) also carry the waist's rise and
    fall, scaled by the hip-height ratio, and the fingers (Let's Go finger A..E = thumb..pinky)."""
    pack = la_gfpak.Pack(os.path.join(lge_romfs, pack_path))
    L = lge_skeleton(pack)
    li = {n['name']: k for k, n in enumerate(L)}
    a = sv_anim.read(pack.data(pack.name_hash[fnv1a('%s.gfbanm' % motion)]))
    rf = sv_romfs if not isinstance(sv_romfs, str) else Romfs(sv_romfs)
    S = sv_skel.read(rf.file(target_skel))['nodes']
    names = {n['name'] for n in S}
    MAPX = {k: v for k, v in MAP.items() if k in li and v in names}
    if not seated:
        for s, t in (('L', 'left'), ('R', 'right')):
            for f, w in FINGERS.items():
                for j in (1, 2, 3):
                    if s + 'Finger%s%d' % (f, j) in li and '%s_%s_%02d' % (t, w, j) in names:
                        MAPX[s + 'Finger%s%d' % (f, j)] = '%s_%s_%02d' % (t, w, j)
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
    tracks = {MAPX[k]: {'pos': None, 'rot': {'times': [], 'values': []}, 'scale': None} for k in MAPX}
    tracks['waist']['pos'] = {'times': [], 'values': []}
    for f in range(frames):
        loc = []
        for n in L:
            tr = a['tracks'].get(n['name'], {})
            R = quat_mat(sample(tr.get('rot'), f, mat_quat(n['rot']))) if tr.get('rot') else n['rot']
            t = sample(tr.get('pos'), f, n['pos']) if tr.get('pos') else n['pos']
            loc.append((R, np.array(t, float)))
        lw = world(L, loc)
        D = {MAPX[k]: lw[li[k]][0] @ l_rest[li[k]][0].T for k in MAPX}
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
        for k, name in MAPX.items():
            i = si[name]
            p = S[i]['parent']
            pr = np.eye(3) if p < 0 or p >= len(S) or p == i else sw[p]
            loc_r = pr.T @ sw[i]
            tracks[name]['rot']['times'].append(f)
            tracks[name]['rot']['values'].append([float(x) for x in mat_quat(loc_r)])
        if not seated:
            o = li.get('Origin', li['Waist'])
            dw = ((lw[li['Waist']][1] - lw[o][1]) - (l_rest[li['Waist']][1] - l_rest[o][1])) * ratio
            wi = si['waist']
            pp = S[wi]['parent']
            PR, pt = (np.eye(3), np.zeros(3)) if pp < 0 or pp == wi else s_rest[pp]
            tracks['waist']['pos']['times'].append(f)
            tracks['waist']['pos']['values'].append([float(x) for x in PR.T @ (s_rest[wi][1] + dw - pt)])
    # Let's Go's waist track carries the rider's height above the ride (1.69 m up): left out, the game seats the hips
    if seated:
        tracks['waist']['pos'] = None
    return {'frames': frames, 'fps': a['fps'], 'tracks': tracks, 'hip_height': float(hip_s)}


if __name__ == '__main__':
    r = ride_anim(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else 'ri0006_wait01_loop')
    print(r['frames'], r['fps'], {k: v['rot']['values'][0] for k, v in list(r['tracks'].items())[:4]})
    print('waist', r['tracks']['waist']['pos']['values'][0])


def retarget_to_lge(src_anim, src_nodes, lge_pack, f0=0, f1=None, fingers=True):
    """The other way round: a Scarlet / Legends Z-A player motion (sv_anim.read shape on a Trinity skeleton, src_nodes =
    sv_skel.read(...)['nodes']) onto Let's Go's hero skeleton (lge_pack = the hero's gfpak), by world rotation per mapped
    bone (MAP, fingers too). The root's travel ('origin') is left out; the waist keeps its rise and fall, scaled by the
    hip-height ratio. Frames f0..f1. Returns sv_anim's shape keyed by Let's Go bone names (for swsh_models.convert)."""
    L = lge_skeleton(lge_pack)
    li = {n['name']: k for k, n in enumerate(L)}
    S = [dict(n) for n in src_nodes]
    for n in S:
        e = sv_skel.euler(*n['rot'])
        n['R'] = e[:3, :3] if np.shape(e) == (4, 4) else e
        n['t'] = np.array(n['pos'], float)
    si = {n['name']: k for k, n in enumerate(S)}
    pairs = {k: v for k, v in MAP.items() if k in li and v in si}
    if fingers:
        for s, t in (('L', 'left'), ('R', 'right')):
            for f, w in FINGERS.items():
                for j in (1, 2, 3):
                    a_, b_ = s + 'Finger%s%d' % (f, j), '%s_%s_%02d' % (t, w, j)
                    if a_ in li and b_ in si:
                        pairs[a_] = b_
    l_rest = world(L, [(n['rot'], n['pos']) for n in L])
    s_rest = world(S, [(n['R'], n['t']) for n in S])
    hip_l = l_rest[li['Hips']][1][1] - (l_rest[li['Origin']][1][1] if 'Origin' in li else 0.0)
    hip_s = s_rest[si['hips']][1][1] - (s_rest[si['origin']][1][1] if 'origin' in si else 0.0)
    ratio = hip_l / hip_s
    f1 = int(src_anim['frames']) if f1 is None else f1
    tracks = {k: {'pos': None, 'rot': {'times': [], 'values': []}, 'scale': None} for k in pairs}
    tracks['Waist']['pos'] = {'times': [], 'values': []}
    for f in range(f0, f1):
        loc = []
        for n in S:
            tr = src_anim['tracks'].get(n['name'], {})
            R = quat_mat(sample(tr.get('rot'), f, mat_quat(n['R']))) if tr.get('rot') else n['R']
            t = n['t'] if n['name'] in ('origin', 'chara_root') else \
                (np.array(sample(tr.get('pos'), f, n['t'])) if tr.get('pos') else n['t'])
            loc.append((R, np.array(t, float)))
        sw = world(S, loc)
        D = {k: sw[si[v]][0] @ s_rest[si[v]][0].T for k, v in pairs.items()}
        lw = [None] * len(L)

        def g(i):
            if lw[i] is None:
                n = L[i]
                p = n['parent']
                pr = np.eye(3) if p < 0 or p >= len(L) or p == i else g(p)
                lw[i] = D[n['name']] @ l_rest[i][0] if n['name'] in D else pr @ n['rot']
            return lw[i]
        for i in range(len(L)):
            g(i)
        for k in pairs:
            i = li[k]
            p = L[i]['parent']
            pr = np.eye(3) if p < 0 or p >= len(L) or p == i else lw[p]
            tracks[k]['rot']['times'].append(f - f0)
            tracks[k]['rot']['values'].append([float(x) for x in mat_quat(pr.T @ lw[i])])
        o = si.get('origin', si['waist'])
        dw = ((sw[si['waist']][1] - sw[o][1]) - (s_rest[si['waist']][1] - s_rest[o][1])) * ratio
        wi = li['Waist']
        pp = L[wi]['parent']
        PR, pt = (np.eye(3), np.zeros(3)) if pp < 0 or pp == wi else l_rest[pp]
        tracks['Waist']['pos']['times'].append(f - f0)
        tracks['Waist']['pos']['values'].append([float(x) for x in PR.T @ (l_rest[wi][1] + dw - pt)])
    return {'frames': f1 - f0, 'fps': src_anim['fps'], 'tracks': tracks}
