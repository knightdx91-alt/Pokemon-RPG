#!/usr/bin/env python3
"""Sword / Shield trainer and townsfolk models -> npc_sh_<name>.glb for the open-world scenes (SvAssets loads them as
plain glTF, like the Scarlet townsfolk: animations "idle", "walk", "run").

    python3 tools/swsh_trainers.py <dir holding bin/archive/chara/data/tr> <out dir> [name ...]

Shield keeps each character in two packs (base game, bin/archive/chara/data/tr/):
  mdl/trNNNN_VV_<name>.gfpak                      the GFBMDL model + BNTX textures (read by swsh_models.convert)
  anm/trNNNN_VV_<name>_trNNNN_VV_field01.gfpak    the field motions, named trNNNN_VV_fiNNNN_<motion>.gfbanm
                                                  (fi0001_wait01_loop, fi0060_walk01_loop, fi0070_run01_loop, speak,
                                                  emotions...; fa* = face tables). Names found by hashing.
The two packs are merged so swsh_models.convert finds the motions by name. Eye / mouth materials show one atlas cell:
baked onto the material (KHR_texture_transform), since SvAssets doesn't read PokemonModel's sidecar.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import la_gfpak            # noqa: E402
import swsh_models         # noqa: E402

# Generic townsfolk leave their colours white in the files: the game picks them per person at run time, from data not
# decoded. They are left out (Legends Z-A's townsfolk, with the game's own colour presets, take their place).
TOWNSFOLK = {'infantM', 'infantF', 'childrenM', 'childrenF', 'youngM', 'youngF', 'middleM', 'middleF', 'oldM', 'oldF',
             'muscle', 'middleMbald', 'clerkM', 'clerkF'}


MOTIONS = {'idle': ['fi0001_wait01_loop'], 'walk': ['fi0060_walk01_loop'], 'run': ['fi0070_run01_loop']}


class Merged:
    """A model pack with an animation pack's files reachable by name hash (indices past the model pack's own)."""
    def __init__(self, mdl, anm):
        self.mdl, self.anm = mdl, anm
        self.entries = mdl.entries
        self.name_hash = dict(mdl.name_hash)
        if anm is not None:
            n = len(mdl.entries)
            for h, i in anm.name_hash.items():
                self.name_hash.setdefault(h, n + i)

    def data(self, i):
        n = len(self.mdl.entries)
        return self.mdl.data(i) if i < n else self.anm.data(i - n)


def convert(root, name, out_glb, tint=None):
    """name = the pack name without .gfpak, e.g. tr0028_00_shortpants."""
    d = os.path.join(root, 'bin/archive/chara/data/tr')
    stem = '_'.join(name.split('_')[:2])                       # tr0028_00
    anm_path = os.path.join(d, 'anm', '%s_%s_field01.gfpak' % (name, stem))
    mdl = la_gfpak.Pack(os.path.join(d, 'mdl', name + '.gfpak'))
    anm = la_gfpak.Pack(anm_path) if os.path.isfile(anm_path) else None
    swsh_models.MAX_TEX = 0            # the game's own textures, at their own size
    return swsh_models.convert(None, out_glb, pack=Merged(mdl, anm), stem=stem, motions=MOTIONS, bake_uv=True, tint=tint)


def main():
    root, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    names = sys.argv[3:] or sorted(f[:-6] for f in os.listdir(os.path.join(root, 'bin/archive/chara/data/tr/mdl')))
    ok = 0
    for n in names:
        try:
            short = n.split('_', 2)[2]
            if short in TOWNSFOLK:          # their colours are picked by the game at run time, not in the files
                continue
            if convert(root, n, os.path.join(out, 'npc_sh2_%s.glb' % short)):
                ok += 1
        except Exception as e:
            print(n, 'failed:', e)
    print(ok, 'of', len(names), '->', out)


if __name__ == '__main__':
    main()
