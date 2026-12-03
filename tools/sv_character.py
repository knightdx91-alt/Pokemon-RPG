"""Scarlet / Violet player character -> one skinned, animated glb.

  python3 tools/sv_character.py <romfs> <out.glb> [--parts face,hair,...] [--anims name=path,...]

The player is assembled like the game does: the base skeleton (chara/model_pc_base/model/p0_base.trskl) plus parts
(face, hair, outfit, shoes), each its own trmdl. A part's vertices use joint numbers 0..71 for the base skeleton's
bones and 72.. for the part's own extra bones (its trskl: hair strands, eyes...), whose roots hang off a base node
(found by matching the part root's bind pose). Vertices are in bind (model) space.
Euler rotations are applied Z * Y * X (checked against all 72 inverse bind matrices).
Animations (sv_anim) drive base bones by name; frames are at their own fps (60).
"""
import sys, os, posixpath, re
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import sv_fb as fb
import sv_model, sv_skel, sv_anim
from sv_trinity import Romfs

BASE_SKEL = 'chara/model_pc_base/model/p0_base.trskl'
LOOKS = {   # the player's gender (intro.json) -> parts; Scarlet has one face model, the look comes from hair and outfit
    'boy': ['chara/model_pc/p0_face0000_heroine/p0_face0000_00_face00.trmdl',
            'chara/model_pc/p0_hrs0001_defaultm/p0_hrs0001_00_hrs00.trmdl',
            'chara/model_pc/p1_drs0000_uniform/p1_drs0000_00_drs00.trmdl',
            'chara/model_pc/p0_ftw0000_schoolsneaker/p0_ftw0000_00_ftw00.trmdl',
            'chara/model_pc/p0_glv0000_hand/p0_glv0000_00_glv00.trmdl'],
    'girl': ['chara/model_pc/p0_face0000_heroine/p0_face0000_00_face00.trmdl',
             'chara/model_pc/p0_hrs0000_defaultf/p0_hrs0000_00_hrs00.trmdl',
             'chara/model_pc/p1_drs0000_uniform/p1_drs0000_00_drs01.trmdl',
             'chara/model_pc/p0_ftw0000_schoolsneaker/p0_ftw0000_00_ftw00.trmdl',
             'chara/model_pc/p0_glv0000_hand/p0_glv0000_00_glv00.trmdl',
             'chara/model_pc/p0_lgw0000_barefoot/p0_lgw0000_00_lgw00.trmdl'],
}
DEFAULT_PARTS = [
    'chara/model_pc/p0_face0000_heroine/p0_face0000_00_face00.trmdl',
    'chara/model_pc/p0_hrs0000_defaultf/p0_hrs0000_00_hrs00.trmdl',
    'chara/model_pc/p1_drs0000_uniform/p1_drs0000_00_drs00.trmdl',
    'chara/model_pc/p0_ftw0000_schoolsneaker/p0_ftw0000_00_ftw00.trmdl',
    'chara/model_pc/p0_glv0000_hand/p0_glv0000_00_glv00.trmdl',
]
# where each part type's own bones start in the combined palette (hair 72.., face 93..; others 72..)
PART_SLOT = {'_hrs': 72, '_face': 93, '_drs': 114}
MOTION = 'chara/motion_pc/base/p0_00_%s.tranm'
DEFAULT_ANIMS = {'idle': '00000_defaultwait01_loop', 'walk': '00030_walk01_loop', 'run': '00070_run01_loop',
                 'surprise': '00561_surprise01_loop', 'sit': '00271_sit01_loop'}   # sit: riding a flyer


def mat_quat(R):
    t = np.trace(R)
    if t > 0:
        s = np.sqrt(t + 1) * 2
        return [(R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s, s / 4]
    i = int(np.argmax([R[0, 0], R[1, 1], R[2, 2]]))
    j, k = (i + 1) % 3, (i + 2) % 3
    s = np.sqrt(1 + R[i, i] - R[j, j] - R[k, k]) * 2
    q = [0, 0, 0, 0]
    q[i] = s / 4
    q[j] = (R[j, i] + R[i, j]) / s
    q[k] = (R[k, i] + R[i, k]) / s
    q[3] = (R[k, j] - R[j, k]) / s
    return q


def ibm4(b):
    m = np.eye(4)
    m[:3, :3] = b['ibm'][:3].T
    m[:3, 3] = b['ibm'][3]
    return m


def build(rf, out, parts=DEFAULT_PARTS, anims=DEFAULT_ANIMS, base_skel=BASE_SKEL, motion=MOTION, skip=None, part_slot=None):
    """part_slot: where each part type's own bones start ({} = right after the base's: Legends Z-A's people)."""
    g = sv_model.Glb()
    cache = {}
    base = sv_skel.read(rf.file(base_skel))
    bw = sv_skel.world_matrices(base['nodes'])
    node_of = {}                     # (owner, node index) -> glTF node
    name_node = {}
    # base skeleton nodes
    for i, n in enumerate(base['nodes']):
        g.nodes.append({'name': n['name'], 'translation': [float(x) for x in n['pos']],
                        'rotation': [float(x) for x in mat_quat(sv_skel.euler(*n['rot']))],
                        'scale': [float(x) for x in n['scale']]})
        node_of[('base', i)] = len(g.nodes) - 1
        name_node.setdefault(n['name'], len(g.nodes) - 1)
    for i, n in enumerate(base['nodes']):
        p = n['parent']
        if 0 <= p < len(base['nodes']) and p != i:
            g.nodes[node_of[('base', p)]].setdefault('children', []).append(node_of[('base', i)])
    base_bone = {n['bone']: i for i, n in enumerate(base['nodes']) if n['bone'] >= 0}
    nbase = len(base['bones'])
    scene_roots = [node_of[('base', i)] for i, n in enumerate(base['nodes']) if n['parent'] < 0 or n['parent'] == i]
    for pi, mdl in enumerate(parts):
        dirn = mdl.rsplit('/', 1)[0] + '/'
        mr = fb.root(rf.file(mdl))
        skl = mr.table(2).string(0) if mr.table(2) else None
        part = sv_skel.read(rf.file(dirn + skl)) if skl and rf.file(dirn + skl) and dirn + skl != base_skel else {'nodes': [], 'bones': []}
        pw = sv_skel.world_matrices(part['nodes'])
        # attach the part's roots to the base node whose world matrix explains their bind pose
        for i, n in enumerate(part['nodes']):
            g.nodes.append({'name': n['name'], 'translation': [float(x) for x in n['pos']],
                            'rotation': [float(x) for x in mat_quat(sv_skel.euler(*n['rot']))],
                            'scale': [float(x) for x in n['scale']]})
            node_of[(pi, i)] = len(g.nodes) - 1
        for i, n in enumerate(part['nodes']):
            p = n['parent']
            if 0 <= p < len(part['nodes']) and p != i:
                g.nodes[node_of[(pi, p)]].setdefault('children', []).append(node_of[(pi, i)])
                continue
            bind = None
            if n['bone'] >= 0 and part['bones'][n['bone']]['ibm'] is not None:
                bind = np.linalg.inv(ibm4(part['bones'][n['bone']]))
            best, err = name_node.get('head'), 1e9
            if bind is not None:
                L = sv_skel.local_matrix(n)
                for bi, W in enumerate(bw):
                    e = np.abs(W @ L - bind).max()
                    if e < err:
                        best, err = node_of[('base', bi)], e
            g.nodes[best].setdefault('children', []).append(node_of[(pi, i)])
        part_bone = {n['bone']: i for i, n in enumerate(part['nodes']) if n['bone'] >= 0}
        # skin: base bones, then (from the part type's slot) the part's own bones
        joints, ibms = [], []
        for b in range(nbase):
            joints.append(node_of[('base', base_bone[b])] if b in base_bone else scene_roots[0])
            ibms.append(ibm4(base['bones'][b]) if base['bones'][b]['ibm'] is not None else np.eye(4))
        slot = next((v for k, v in (PART_SLOT if part_slot is None else part_slot).items() if k in mdl.rsplit('/', 1)[-1]), nbase)
        while len(joints) < slot:                 # unused slots: bound to the head with an identity bind
            joints.append(name_node['head']); ibms.append(np.linalg.inv(bw[base['nodes'].index(next(n for n in base['nodes'] if n['name'] == 'head'))]))
        for b in range(len(part['bones'])):
            joints.append(node_of[(pi, part_bone[b])] if b in part_bone else joints[0])
            ibms.append(ibm4(part['bones'][b]) if part['bones'][b]['ibm'] is not None else np.eye(4))
        ibm_acc = g.acc(np.array([m.T.reshape(-1) for m in ibms], np.float32), 5126, 'MAT4', target=None)
        g.skins = getattr(g, 'skins', [])
        g.skins.append({'joints': joints, 'inverseBindMatrices': ibm_acc, 'skeleton': scene_roots[0]})
        n_before = len(g.nodes)
        sv_model.convert(rf, mdl, None, glb=g, tex_cache=cache, skinned=True, skip=skip)
        for k in range(n_before, len(g.nodes)):
            g.nodes[k]['skin'] = len(g.skins) - 1
            scene_roots.append(k)
    # animations
    g.animations = []
    speeds = {}
    for aname, key in anims.items():
        if isinstance(key, dict):              # an animation made elsewhere (tools/lge_ride.py), in sv_anim's shape
            a = key
        else:
            d = rf.file(motion % key)
            if d is None:
                print('missing motion', key)
                continue
            a = sv_anim.read(d)
        chans, samps = [], []
        fps = float(a['fps'])
        org = a['tracks'].get('origin', {}).get('pos')
        if org and len(org['values']) > 1:     # root motion: the game moves the player; keep its speed (m/s)
            dist = np.linalg.norm(np.array(org['values'][-1]) - np.array(org['values'][0]))
            speeds[aname] = float(dist / (max(org['times'][-1], 1) / float(a['fps'])))
        for bone, tr in a['tracks'].items():
            nid = name_node.get(bone)
            if nid is None:
                continue
            if bone in ('origin', 'chara_root', 'chara_root_exp'):
                continue
            for prop, path in (('pos', 'translation'), ('rot', 'rotation'), ('scale', 'scale')):
                t = tr[prop]
                if not t:
                    continue
                times = np.array(t['times'], np.float32) / fps
                vals = np.array(t['values'], np.float32)
                if len(times) == 1:          # fixed value: hold it across the clip
                    times = np.array([0, max(a['frames'] - 1, 1) / fps], np.float32)
                    vals = np.repeat(vals, 2, axis=0)
                if path == 'rotation':       # keep successive quaternions on the same hemisphere
                    for k in range(1, len(vals)):
                        if np.dot(vals[k], vals[k - 1]) < 0:
                            vals[k] = -vals[k]
                ti = g.acc(times.reshape(-1), 5126, 'SCALAR', target=None, minmax=True)
                vi = g.acc(vals, 5126, 'VEC4' if path == 'rotation' else 'VEC3', target=None)
                samps.append({'input': ti, 'output': vi, 'interpolation': 'LINEAR'})
                chans.append({'sampler': len(samps) - 1, 'target': {'node': nid, 'path': path}})
        g.animations.append({'name': aname, 'channels': chans, 'samplers': samps})
    g.scene_roots = scene_roots
    g.write(out)
    return speeds


if __name__ == '__main__':
    rf = Romfs(sys.argv[1])
    sp = build(rf, sys.argv[2])
    import json
    json.dump({'speeds': sp}, open(sys.argv[2].rsplit('.', 1)[0] + '.json', 'w'), indent=1)
    print('root speeds (m/s):', sp)


def townsperson(rf, out, folder, max_tex=512):
    """A Paldea townsperson (chara/model_uq/<folder>/): one model on its own skeleton, idle + walk."""
    num = folder.split('_')[0]
    base = 'chara/model_uq/%s/%s_00' % (folder, num)
    sv_model.MAX_TEX = max_tex
    return build(rf, out, [base + '.trmdl'], {'idle': '00000_defaultwait01_loop', 'walk': '00030_walk01_loop'},
                 base_skel=base + '.trskl', motion='chara/motion_uq/%s/%s_00_%%s.tranm' % (folder, num), skip=extra_mesh)


def oak(rf, out, max_tex=1024):
    """Professor Oak = Scarlet's researcher trainer (chara/model_tr/tr0350_researcher), with the adult man's common
    motions (chara/motion_cc_base/cc0004_adl_m: wait, walk, speak, glad, laugh, think) and the face's mouth shapes
    (mouth_a / i / u / o morph targets, sv_model.FACE_SHAPES) for lip sync."""
    base = 'chara/model_tr/tr0350_researcher/tr0350_00'
    sv_model.MAX_TEX = max_tex
    return build(rf, out, [base + '.trmdl'],
                 {'idle': '00000_defaultwait01_loop', 'walk': '00030_walk01_loop', 'speak': '00531_speak01_loop',
                  'speak2': '00534_speak02_loop', 'speak3': '04015_speak03_loop', 'speak4': '04232_speak04_loop',
                  'speak5': '04024_speak02_loop', 'yes': '00340_yes01', 'listen': '04017_listen01_loop',
                  'glad': '00551_glad01_loop', 'laugh': '00571_laugh01_loop', 'think': '00567_think01_loop',
                  'surprise': '00561_surprise01_loop'},
                 base_skel=base + '.trskl', motion='chara/motion_cc_base/cc0004_adl_m/cc0004_adl_m_%s.tranm', skip=extra_mesh)


LGE_OAK = 'bin/archive/chara/data/tr/tr0004_00_doctor.gfpak'
LGE_OAK_MOTIONS = {'idle': 'fi0001_wait01_loop', 'walk': 'fi0010_walk01_loop', 'speak_start': 'fi0024_speak01_start',
                   'speak': 'fi0025_speak01_loop', 'speak_end': 'fi0026_speak01_end', 'yes': 'ev9999_yes01',
                   'no': 'ev9999_no01', 'give': 'ev9999_get01', 'surprise_start': 'ev9999_surprised01_start',
                   'surprise': 'ev9999_surprised01_loop', 'surprise_end': 'ev9999_surprised01_end'}


def oak_lge(rf, lge_romfs, out, max_tex=1024):
    """Professor Oak = Scarlet's researcher model with LET'S GO's own Oak motions (owner, 2 Dec 2026: "use the motions
    from the Let's Go Eevee one"): tr0004_00_doctor.gfpak's wait, walk, speak (start / loop / end), yes, no, get and
    surprised, moved onto the researcher's skeleton by tools/lge_ride.retarget. Mouth shapes as in oak()."""
    import lge_ride
    base = 'chara/model_tr/tr0350_researcher/tr0350_00'
    sv_model.MAX_TEX = max_tex
    anims = {k: lge_ride.retarget(lge_romfs, rf, LGE_OAK, 'tr0004_00_' + m, base + '.trskl') for k, m in LGE_OAK_MOTIONS.items()}
    return build(rf, out, [base + '.trmdl'], anims, base_skel=base + '.trskl', skip=extra_mesh)


def extra_mesh(name):
    """Townsfolk models carry variations the game switches on: masks, props (obj_..., towel), alternative hair.
    Keep the first of each: hair00 / hairstyle1 / front1 / sleeve01, drop the rest."""
    n = name.replace('_mesh_shape', '')
    if 'mask' in n or n.startswith('obj_') or 'towel' in n:
        return True
    if re.search(r'(hair|hairup|hairstyle|sleeve)0?[1-9]$', n) and not re.search(r'(hairstyle|hairup|hair|sleeve)(1|01)$', n):
        return True
    if re.search(r'(hair\d*|hairup\d*|hairstyle\d*)$', n) and re.search(r'0[1-9]$', n):
        return True
    if re.match(r'(front|back)[2-9]', n):
        return True
    return False
