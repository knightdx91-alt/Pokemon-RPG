#!/usr/bin/env python3
"""Let's Go Pikachu / Eevee characters -> the "Pokémon" app's assets (chara/<name>.glb + .json).

    python3 tools/lge_chara.py <Let's Go romfs> <out dir>

The hero and heroine (bin/archive/chara/data/tr/tr0001_00_hero.gfpak, tr0002_00_heroine.gfpak) with their own field
motions: idle = fi0001_wait01_loop, walk = fi0010_walk01_loop, run = fi0012_run01_loop (names listed as strings in the
pack). Let's Go keeps model, textures and motions in one pack; the GFBMDL / GFBANM formats are Sword / Shield's, so
tools/swsh_models.convert reads them unchanged (Godot animation names idle / walk / run).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import la_gfpak        # noqa: E402
import swsh_models     # noqa: E402

MOTIONS = {'idle': ['fi0001_wait01_loop'], 'walk': ['fi0010_walk01_loop'], 'run': ['fi0012_run01_loop'],
           'hop_start': ['fi0051_stepjump01_start'], 'hop_end': ['fi0052_stepjump01_end']}
CHARAS = {'lge_hero': 'tr0001_00_hero', 'lge_heroine': 'tr0002_00_heroine'}
# The partners (bin/archive/chara/data/bd): Let's Go's riding Pikachu / Eevee. idle = gg0050_shoulderwait01_loop, the
# motion they play on the player (on the hero's loc_bd_* point), stand / walk / run = their own field motions.
PARTNER_MOTIONS = {'idle': ['gg0050_shoulderwait01_loop'], 'stand': ['fi0001_wait01_loop'],
                   'walk': ['fi0010_walk01_loop'], 'run': ['fi0012_run01_loop'],
                   'cut': ['fi0135_tailswing01'], 'push': ['fi0130_rush01'], 'hop_off': ['fi0250_bdoff01']}
PARTNERS = {'lge_partner_025': 'bd0001_00_pikachu', 'lge_partner_133': 'bd0002_00_eievui'}


def main():
    romfs, out = sys.argv[1], sys.argv[2]
    d = os.path.join(out, 'chara')
    os.makedirs(d, exist_ok=True)
    swsh_models.MAX_TEX = 0
    for name, pack in CHARAS.items():
        p = la_gfpak.Pack(os.path.join(romfs, 'bin/archive/chara/data/tr', pack + '.gfpak'))
        stem = '_'.join(pack.split('_')[:2])
        ok = swsh_models.convert(None, os.path.join(d, name + '.glb'), pack=p, stem=stem, motions=MOTIONS, bake_uv=True)
        print(name, 'ok' if ok else 'FAILED')
    for name, pack in PARTNERS.items():
        p = la_gfpak.Pack(os.path.join(romfs, 'bin/archive/chara/data/bd', pack + '.gfpak'))
        stem = '_'.join(pack.split('_')[:2])
        ok = swsh_models.convert(None, os.path.join(d, name + '.glb'), pack=p, stem=stem, motions=PARTNER_MOTIONS,
                                 bake_uv=True)
        print(name, 'ok' if ok else 'FAILED')


if __name__ == '__main__':
    main()
