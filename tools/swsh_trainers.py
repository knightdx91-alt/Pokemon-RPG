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

# Generic townsfolk leave their tints white in the files (the game picks them per person at run time): we bake three
# looks each (a / b / c). Linear colours, as Shield stores them. Named trainer classes keep the file's own colours.
SKIN = {'light': (0.91, 0.61, 0.44), 'medium': (0.58, 0.30, 0.15), 'dark': (0.17, 0.077, 0.036)}
HAIR = {'brown': (0.147, 0.045, 0.034), 'black': (0.02, 0.018, 0.018), 'blonde': (0.75, 0.52, 0.22),
        'auburn': (0.35, 0.08, 0.03), 'grey': (0.42, 0.42, 0.42)}
CLOTH = {'navy': (0.02, 0.035, 0.15), 'red': (0.6, 0.03, 0.03), 'green': (0.04, 0.2, 0.05), 'mustard': (0.6, 0.36, 0.03),
         'grey': (0.12, 0.12, 0.13), 'khaki': (0.42, 0.33, 0.18), 'white': (0.85, 0.85, 0.85), 'sky': (0.2, 0.45, 0.8)}
# look: skin, hair, bottoms / main colour (mask G on clothes), tops / second colour (mask B)
LOOKS = {'a': ('light', 'brown', 'navy', 'white'), 'b': ('medium', 'black', 'grey', 'green'),
         'c': ('dark', 'black', 'khaki', 'mustard')}
LOOKS_FAIR = {'a': ('light', 'blonde', 'navy', 'red'), 'b': ('light', 'auburn', 'khaki', 'sky'),
              'c': ('medium', 'brown', 'grey', 'white')}
TOWNSFOLK = {'infantM', 'infantF', 'childrenM', 'childrenF', 'youngM', 'youngF', 'middleM', 'middleF', 'oldM', 'oldF',
             'muscle', 'middleMbald', 'clerkM', 'clerkF'}


def tints(short):
    """[(suffix, tint)] for one model: three looks for the townsfolk, the file's own colours for everyone else."""
    if short not in TOWNSFOLK:
        return [('', None)]
    out = []
    for k, (sk, hr, c1, c2) in (LOOKS if short[-1] == 'M' or short in ('muscle', 'middleMbald') else LOOKS_FAIR).items():
        if short.startswith('old'):
            hr = 'grey'
        out.append(('_' + k, {'skin': SKIN[sk], 'hair': HAIR[hr], 'cloth1': CLOTH[c1], 'cloth2': CLOTH[c2]}))
    return out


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
    swsh_models.MAX_TEX = 256          # people are small on screen, and a town loads dozens of them
    return swsh_models.convert(None, out_glb, pack=Merged(mdl, anm), stem=stem, motions=MOTIONS, bake_uv=True, tint=tint)


def main():
    root, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    names = sys.argv[3:] or sorted(f[:-6] for f in os.listdir(os.path.join(root, 'bin/archive/chara/data/tr/mdl')))
    ok = 0
    for n in names:
        try:
            short = n.split('_', 2)[2]
            for suf, t in tints(short):
                if convert(root, n, os.path.join(out, 'npc_sh_%s%s.glb' % (short, suf)), t):
                    ok += 1
        except Exception as e:
            print(n, 'failed:', e)
    print(ok, 'of', len(names), '->', out)


if __name__ == '__main__':
    main()
