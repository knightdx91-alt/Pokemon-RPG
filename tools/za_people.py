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
import json
import os
import re
import struct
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


def records(rf):
    """Every person the game defines (ik_chara/sav_cc_vr/<tr>/<tr>.ccdata): {base, motions [(body, pack)], parts {kind:
    (trmdl, trmmt, variation)}, presets [(name, {part: {group: index}})]}. Paths are resolved from the ccdata's folder."""
    import posixpath
    import sv_fb as fb
    out = []
    for k, n in enumerate(rf.names):
        if 'ik_charasavm_cc_vr' not in n:
            continue
        for d in rf.pack(k).values():
            try:
                r = fb.root(d)
                ents = r.vec_table(0)
                names = [e.string(0) for e in ents]
            except Exception:
                continue
            if 'default' not in names:
                continue
            res = lambda q: posixpath.normpath(posixpath.join('ik_chara/sav_cc_vr/x', q)) if q else None
            parts = {e.string(0): (res(e.string(2)), res(e.string(3)), e.string(5)) for e in ents if e.string(0) != 'default'}
            pres = []
            try:
                for pr in r.vec_table(3):
                    pres.append((pr.string(0), {q.string(0): {g.string(0): g.scalar(1, 'I') for g in q.vec_table(2)}
                                                for q in pr.vec_table(1)}))
            except Exception:
                pass
            mo = []
            for a, b in re.findall(rb'motion_cc_base/(\w\w)/(cc\d{4}_\w+?)/', d):
                if (a.decode(), b.decode()) not in mo:
                    mo.append((a.decode(), b.decode()))
            out.append({'base': res(ents[names.index('default')].string(2)), 'motions': mo, 'parts': parts,
                        'presets': pres})
    return out


def _vec(e):
    q = e.pos + e.off(1)
    q += struct.unpack_from('<I', e.b, q)[0]
    return e.b, q + 4, struct.unpack_from('<I', e.b, q)[0]


def trmmt(d):
    """Material variations: {variation: {group: {'mats': {material: {param: [value per variant]}}, 'meshes': [...]}}}"""
    import sv_fb as fb
    out = {}
    for v in fb.root(d).vec_table(2):
        gs = {}
        for g in v.vec_table(3):
            t = g.table(10)
            ent = {'mats': {}, 'meshes': []}
            for m in t.vec_table(1):
                mm = {}
                for p in m.vec_table(3):
                    b, q, n = _vec(p)
                    mm[p.string(0)] = [list(struct.unpack_from('<4f', b, q + 16 * i)) for i in range(n)]
                for p in m.vec_table(4):
                    b, q, n = _vec(p)
                    mm[p.string(0)] = list(struct.unpack_from('<%dI' % n, b, q))
                ent['mats'][m.string(0)] = mm
            try:
                ent['meshes'] = [x.string(0) for x in t.vec_table(2)]
            except Exception:
                pass
            gs[g.string(0)] = ent
        out[v.string(0)] = gs
    return out


def preset_overrides(rf, rec, preset):
    """{material: {param: value}} and the meshes shown / hidden by one of a person's presets."""
    over, shown, hidden = {}, set(), set()
    for kind, groups in preset.items():
        part = rec['parts'].get(kind)
        if not part or not part[1]:
            continue
        d = rf.file(part[1])
        if d is None:
            continue
        var = trmmt(d).get(part[2]) or {}
        for gname, idx in groups.items():
            g = var.get(gname)
            if g is None:
                continue
            for mat, params in g['mats'].items():
                for pn, vals in params.items():
                    if idx < len(vals):
                        over.setdefault(mat, {})[pn] = vals[idx]
            for mesh in g['meshes']:
                (shown if idx == 1 else hidden).add(mesh)
    return over, shown, hidden


def person(rf, out, rec, preset, body, cc, skel=None):
    """One of the game's people (a ccdata record) in one of its colour presets, textures at their own size."""
    sv_model.MAX_TEX = 0
    over, shown, hidden = preset_overrides(rf, rec, preset)
    sv_model.ZA_PRESET = over
    parts = [rec['parts'][k][0] for k in ('face', 'hrs', 'drs') if k in rec['parts']]
    slots = {}
    for p in parts:
        k = next(x for x in ('_face', '_hrs', '_drs') if x in p.rsplit('/', 1)[-1])
        sl = part_slot(rf, p)
        if sl is not None:
            slots[k] = sl

    def sk(name):
        n = name.replace('_mesh_shape', '')
        if n in shown or name in shown:
            return sv_character.extra_mesh(name)
        if n in hidden or name in hidden:
            return True
        return skip(name)
    sb = skel or SKEL.get(body, body)
    try:
        return sv_character.build(rf, out, parts, motions(rf, MOTION_BODY.get(body, body), cc), skip=sk,
                                  base_skel='ik_chara/model_cc_base/%s/%s_base.trskl' % (sb, sb), part_slot=slots)
    finally:
        sv_model.ZA_PRESET = None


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
    """One person per outfit: the game's record that dresses it with its own face and hair (folder role = the outfit's),
    the one with the most colour presets. -> [(name, body, motion pack, record, [(preset name, preset)])]"""
    role = lambda p: re.sub(r'^.*/(?:drs|hrs|face)/[a-z]{2}_(?:drs|hrs|face)\d{4}_\d\d_', '', p.rsplit('/', 1)[0])
    best = {}
    for rec in records(rf):
        P = rec['parts']
        if not all(k in P for k in ('drs', 'face', 'hrs')):
            continue
        r = role(P['drs'][0])
        if role(P['face'][0]) != r or role(P['hrs'][0]) != r:
            continue
        m = NAME.match(P['drs'][0].rsplit('/', 2)[1] + '/' + P['drs'][0].rsplit('/', 1)[1])
        folder = P['drs'][0].rsplit('/', 2)[1]
        mm = re.match(r'([a-z]{2})_drs(\d{4})_(\d\d)_(.+)$', folder)
        b, var = mm.group(1), mm.group(3)
        name = '%s_%s%s' % (b, mm.group(4), '' if var == '00' else '_' + var)
        pres = [(n, p) for n, p in rec['presets'] if re.fullmatch(r'ra\d\d', n)] or rec['presets'][:1] or [('ra00', {})]
        if name not in best or len(pres) > len(best[name][4]):
            mo = rec['motions']
            want = MOTION_PACK.get(b)
            cc = want if any(x[1] == want for x in mo) else None
            if b == 'bu':
                cc = 'cc0002_kid_f' if name.split('_')[-1] == 'f' or '_f_' in name else 'cc0001_kid_m'
            if cc is None:
                own = [x[1] for x in mo if x[0] == MOTION_BODY.get(b, b)]
                cc = own[0] if own else (mo[0][1] if mo else MOTION_PACK.get(b))
            best[name] = (name, b, cc, rec, pres)
    return [best[k] for k in sorted(best)]


def main():
    rf = Romfs(sys.argv[1])
    out = sys.argv[2]
    os.makedirs(out, exist_ok=True)
    want = set(sys.argv[3:])
    ok = 0
    L = looks(rf)
    if not want:
        # how many colour presets each look has (tools/kanto_story.py picks one per person)
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'game/data/za_people.json'), 'w') as f:
            json.dump({name: min(4, len(pres)) for name, b, cc, rec, pres in L}, f, indent=0, sort_keys=True)
    for name, b, cc, rec, pres in L:
        if want and name not in want:
            continue
        for k, (pn, p) in enumerate(pres[:4]):
            try:
                person(rf, os.path.join(out, 'npc_zx_%s_%d.glb' % (name, k)), rec, p, b, cc)
                ok += 1
                print('ok', name, pn, cc)
            except Exception as e:
                print(name, pn, 'failed:', e)
    print(ok, '->', out)


if __name__ == '__main__':
    main()
