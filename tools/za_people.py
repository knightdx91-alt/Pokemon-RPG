#!/usr/bin/env python3
"""Legends Z-A townsfolk and trainer looks -> npc_za_<name>.glb (plain glTF for SvAssets, animations idle / walk / run).

    python3 tools/za_people.py <Z-A romfs> <out dir> [name ...]

Z-A builds its people from parts, as Scarlet builds the player (sv_character.build): a body base per build
(ik_chara/model_cc_base/<b>/<b>_base.trskl + .trmdl: bu child, dm / df adult man / woman, em heavy man, fm muscled man,
gm / gf tall man / woman) plus a face (model_cc_vr/face/<b>_faceNNNN_VV_<kind>/<b>_faceNNNN_VV.trmdl), hair (hrs) and outfit
(drs, named for the role: elite, backpacker, battlegirl, occult, police, jogger, driver...).
Motions: ik_chara/motion_cc_base/<b>/<cc>/ (one pack per build). Only the idles have names that hash
(<ccNNNN>_00_00001_defaultwait01_loop.tranm); the walk and run are found by what they do: the looping clips whose root
moves 1.2-2.2 m/s (walk) and 3.5-7 m/s (run).
"""
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sv_anim             # noqa: E402
import sv_character        # noqa: E402
import sv_model            # noqa: E402
from sv_trinity import Romfs, fnv1a   # noqa: E402

MOTION_PACK = {'dm': 'cc0003_adl_m', 'df': 'cc0004_adl_f', 'em': 'cc0009_fat_m', 'fm': 'cc0010_msl_m',
               'gm': 'cc0007_tal_m', 'gf': 'cc0008_tal_f', 'ff': 'cc0010_msl_m'}
MOTION_BODY = {'ff': 'fm'}                     # the muscled woman moves with the muscled man's pack
SKEL = {'df': 'dm', 'ff': 'fm', 'gf': 'gm'}
NAME = re.compile(r'^(([a-z]{2})_(drs|hrs|face)(\d{4})_(\d\d)_([a-z0-9_]+?))\2_\3\4_\5')     # the women's builds have no base skeleton of their own: they hang on
                                              # the men's (df on dm: checked, rv's proportions stretch them)
# bu (children) has two motion packs: boys cc0001_kid_m, girls cc0002_kid_f


def motions(rf, body, cc):
    """{idle, walk, run} as sv_anim dicts for one build's motion pack."""
    base = 'ik_chara/motion_cc_base/%s/%s/' % (body, cc)
    num = cc.split('_')[0]
    pi = rf.pack_of(base + '%s_00_base.trmdt' % num)
    if pi is None:
        return {}
    files = rf.pack(pi)
    out = {}
    idle = files.get(fnv1a(base + '%s_00_00001_defaultwait01_loop.tranm' % num))
    if idle is not None:
        out['idle'] = sv_anim.read(idle)
    moving = []
    for h, d in files.items():
        try:
            a = sv_anim.read(d)
        except Exception:
            continue
        o = a['tracks'].get('origin', {}).get('pos')
        if not a.get('loop') or len(a['tracks']) < 10 or not o or len(o['values']) < 2:
            continue
        dist = float(np.linalg.norm(np.array(o['values'][-1]) - np.array(o['values'][0])))
        moving.append((dist / max(a['frames'] / float(a['fps']), 1e-3), a['frames'], a))
    for name, lo, hi in (('walk', 1.2, 2.2), ('run', 3.5, 7.0)):
        c = sorted((f, sp, a) for sp, f, a in moving if lo <= sp <= hi)
        if c:
            out[name] = c[0][2]
    return out


def skip(name):
    """Z-A faces carry overlays the game shows on cue (face_parts: blush, sweat) and optional eyewear (eyw_*)."""
    n = name.replace('_mesh_shape', '')
    return n.startswith('face_parts') or n.startswith('eyw_') or sv_character.extra_mesh(name)


def part_slot(rf, path, nbase=74):
    """Where a part's own bones start in the joint palette (faces 164..., skirts and hair their own): the lowest joint
    its meshes use past the base skeleton's (74 bones)."""
    import sv_fb as fb
    base = path.rsplit('/', 1)[0] + '/'
    r = fb.root(rf.file(path))
    msh = fb.root(rf.file(base + r.vec_table(1)[0].string(0)))
    buf = fb.root(rf.file(base + msh.string(2)))
    lo = None
    for me, bb in zip(msh.vec_table(1), buf.vec_table(1)):
        v = sv_model.read_vertices(bb.vec_table(1)[0].vec_bytes(0), me.vec_table(3)[0])
        if 'joints' in v:
            j = v['joints'][:, :4].astype(int)
            w = v['weights'][:, :4]
            big = j[(w > 0) & (j >= nbase)]
            if big.size:
                lo = int(big.min()) if lo is None else min(lo, int(big.min()))
    return lo


def person(rf, out, body, cc, face, hair, dress, max_tex=256, pick=None, skel=None):
    """One look: body base + face + hair + outfit (paths under model_cc_vr); pick = colour-table blocks
    (sv_model.ZA_PICK: skin, hair, cloth [layer 0..4])."""
    sv_model.MAX_TEX = max_tex
    sv_model.ZA_PICK = pick or {'skin': 0, 'hair': 0, 'cloth': [0, 1, 2, 3, 4]}
    parts = []                      # the base trmdl holds no meshes: it is the skeleton the parts hang on
    for kind, p in (('face', face), ('hrs', hair), ('drs', dress)):
        if p:
            parts.append('ik_chara/model_cc_vr/%s/%s' % (kind, p))
    slots = {}
    for p in parts:
        k = next(x for x in ('_face', '_hrs', '_drs') if x in p.rsplit('/', 1)[-1])
        sl = part_slot(rf, p)
        if sl is not None:
            slots[k] = sl
    sk = skel or SKEL.get(body, body)
    return sv_character.build(rf, out, parts, motions(rf, MOTION_BODY.get(body, body), cc), skip=skip,
                              base_skel='ik_chara/model_cc_base/%s/%s_base.trskl' % (sk, sk), part_slot=slots)


def catalogue(rf):
    """{(kind, body, number, variant): folder} for every face / hair / outfit part in the romfs (folder names come back
    from the pack names: <folder><file stem>)."""
    out = {}
    for n in rf.names:
        if 'model_cc_vr' not in n:
            continue
        for kind in ('drs', 'hrs', 'face'):
            if 'cc_vr' + kind in n:
                m = NAME.match(n.split('cc_vr' + kind, 1)[1])
                if m:
                    out[(kind, m.group(2), m.group(4), m.group(5))] = (m.group(1), m.group(6))
    return out


def looks(rf):
    """One look per outfit: its own hair and face when the game has them (same number), else the body's first."""
    cat = catalogue(rf)
    res = []
    for (kind, b, num, var), (folder, role) in sorted(cat.items()):
        if kind != 'drs':
            continue
        def part(k):
            for key in ((k, b, num, var), (k, b, num, '00')):
                if key in cat and cat[key][1] == role:
                    return key
            same = sorted(x for x in cat if x[0] == k and x[1] == b and cat[x][1] == role)
            if same:
                return same[0]
            c = sorted(x for x in cat if x[0] == k and x[1] == b)
            return c[0] if c else None
        bits = {}
        for k in ('face', 'hrs'):
            key = part(k)
            if key:
                bits[k] = '%s/%s_%s%s_%s.trmdl' % (cat[key][0], b, k, key[2], key[3])
        cc = MOTION_PACK.get(b) or ('cc0002_kid_f' if role.endswith('_f') else 'cc0001_kid_m')
        res.append(('%s_%s%s' % (b, role, '' if var == '00' else '_' + var), b, cc, bits.get('face'), bits.get('hrs'),
                    '%s/%s_drs%s_%s.trmdl' % (folder, b, num, var)))
    return res


def main():
    rf = Romfs(sys.argv[1])
    out = sys.argv[2]
    os.makedirs(out, exist_ok=True)
    want = set(sys.argv[3:])
    ok = 0
    for name, b, cc, face, hair, dress in looks(rf):
        if want and name not in want:
            continue
        try:
            person(rf, os.path.join(out, 'npc_za_%s.glb' % name), b, cc, face, hair, dress)
            ok += 1
            print('ok', name)
        except Exception as e:
            print(name, 'failed:', e)
    print(ok, '->', out)


if __name__ == '__main__':
    main()
