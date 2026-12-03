#!/usr/bin/env python3
"""Legends Arceus trainer models -> npc_la_<name>.glb (plain glTF for SvAssets, animations idle / walk).

    python3 tools/la_trainers.py <dir holding bin/archive/chara/data/tr> <out dir> [name ...]

Each Hisui trainer is one GFLXPACK, bin/archive/chara/data/tr/trNNNN_VV_<name>.gfpak, holding the Trinity model
(bin/chara/data/tr/<name>/<name>.trmdl + .trskl, as Scarlet's: sv_model / sv_character read it) and its motions as
.tranm files whose names don't hash from any guess tried. They're told apart by what they do: the idle is the longest
looping clip whose root stays put; the walk the shortest looping clip whose root moves 0.5-2.2 m/s.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import la_gfpak            # noqa: E402
import sv_anim             # noqa: E402
import sv_character        # noqa: E402
import sv_model            # noqa: E402


class PackFs:
    """The romfs interface sv_model / sv_character use (file(path)), over one gfpak."""
    def __init__(self, pack):
        self.p = pack

    def file(self, path):
        i = self.p.index_of(path)
        return None if i is None else self.p.data(i)


def motions(pack):
    idle, walk = [], []
    for i in range(len(pack.entries)):
        try:
            a = sv_anim.read(pack.data(i))
        except Exception:
            continue
        if not a.get('loop') or len(a['tracks']) < 20 or a['frames'] < 20:
            continue
        ws = a['tracks'].get('waist', {}).get('scale')
        if ws is not None and min(abs(x) for x in (ws['values'][0] if isinstance(ws, dict) else ws)) < 0.5:
            continue                   # additive / hiding clips (bones scaled to nothing)
        o = a['tracks'].get('origin', {}).get('pos')
        sp = 0.0
        if o and len(o['values']) > 1:
            sp = float(np.linalg.norm(np.array(o['values'][-1]) - np.array(o['values'][0]))) / (a['frames'] / float(a['fps']))
        if sp < 0.05:
            idle.append((-a['frames'], i, a))
        elif 0.5 <= sp <= 2.2:
            walk.append((a['frames'], i, a))
    out = {}
    if idle:
        out['idle'] = sorted(idle, key=lambda t: t[:2])[0][2]
    if walk:
        out['walk'] = sorted(walk, key=lambda t: t[:2])[0][2]
    return out


def convert(root, name, out, max_tex=0):
    pack = la_gfpak.Pack(os.path.join(root, 'bin/archive/chara/data/tr', name + '.gfpak'))
    base = 'bin/chara/data/tr/%s/%s' % (name, name)
    sv_model.MAX_TEX = max_tex
    sv_model.ZA_PRESET = None
    return sv_character.build(PackFs(pack), out, [base + '.trmdl'], motions(pack), base_skel=base + '.trskl',
                              skip=sv_character.extra_mesh)


def main():
    root, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    for n in sys.argv[3:]:
        try:
            convert(root, n, os.path.join(out, 'npc_la2_%s.glb' % n.split('_', 2)[2]))
            print('ok', n)
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(n, 'failed:', e)


if __name__ == '__main__':
    main()
