#!/usr/bin/env python3
"""Let's Go Pikachu / Eevee characters -> the "Pokémon" app's assets (chara/<name>.glb + .json).

    python3 tools/lge_chara.py <Let's Go romfs> <out dir> [<dir with Legends Z-A's p0_base.trskl + p0_00_00190_rolling01_000.tranm>]

The dodge roll (owner, 12 Dec 2026: "a real roll"): Let's Go's hero has none, so Legends Z-A's player roll
(ik_chara/motion_pc/base/p0_00_00190_rolling01_000.tranm, frames 0-60; name found by hashing guesses) is moved onto each
hero's skeleton by lge_ride.retarget_to_lge -> Godot animation "roll". Fetch the two files with
`python3 tools/za_romfs_get.py <dir> ik_chara/model_pc_base/model/p0_base.trskl ik_chara/motion_pc/base/p0_00_00190_rolling01_000.tranm`.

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
# Riding (Let's Go: any of its 18 mounts): the hero's own pose per mount, ride_<dex> (wait) / ridew_<dex> (walk), and
# fi0160_float01_loop (Sky Dash's take-off / landing float).
RIDES = [6, 53, 59, 68, 78, 85, 93, 95, 111, 112, 115, 121, 128, 130, 131, 142, 143, 149]
for _d in RIDES:
    MOTIONS['ride_%d' % _d] = ['ri%04d_wait01_loop' % _d]
    MOTIONS['ridew_%d' % _d] = ['ri%04d_walk01_loop' % _d]
MOTIONS['float'] = ['fi0160_float01_loop']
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
    za = sys.argv[3] if len(sys.argv) > 3 else None
    for name, pack in CHARAS.items():
        p = la_gfpak.Pack(os.path.join(romfs, 'bin/archive/chara/data/tr', pack + '.gfpak'))
        stem = '_'.join(pack.split('_')[:2])
        mo = dict(MOTIONS)
        if za:
            import sv_anim, sv_skel, lge_ride
            src = sv_anim.read(open(os.path.join(za, 'p0_00_00190_rolling01_000.tranm'), 'rb').read())
            nodes = sv_skel.read(open(os.path.join(za, 'p0_base.trskl'), 'rb').read())['nodes']
            mo['roll'] = dict(lge_ride.retarget_to_lge(src, nodes, p, 0, 60), source='za:p0_00_00190_rolling01_000')
        ok = swsh_models.convert(None, os.path.join(d, name + '.glb'), pack=p, stem=stem, motions=mo, bake_uv=True)
        print(name, 'ok' if ok else 'FAILED')
    for name, pack in PARTNERS.items():
        p = la_gfpak.Pack(os.path.join(romfs, 'bin/archive/chara/data/bd', pack + '.gfpak'))
        stem = '_'.join(pack.split('_')[:2])
        ok = swsh_models.convert(None, os.path.join(d, name + '.glb'), pack=p, stem=stem, motions=PARTNER_MOTIONS,
                                 bake_uv=True)
        print(name, 'ok' if ok else 'FAILED')


if __name__ == '__main__':
    main()
