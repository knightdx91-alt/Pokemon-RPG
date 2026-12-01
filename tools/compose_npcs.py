#!/usr/bin/env python3
"""
Overworld people (and other billboard objects) for the field, from the decomp's decoded sprites.

res/graphics/field_sprites/**/<name>.png: 32 pixels wide, frames of 32x32 stacked downward (people: walk N, S, W, E,
4 frames each = stand, step, stand, step; the player has run frames after). Indexed PNGs, colour 0 transparent.
src/overlay005/object_event_gfx_data.c: OBJ_EVENT_TEXTURE(<GFX>, <name>_nsbtx) names each graphics id's texture.
Writes game/assets/field/npc/<name>.png (RGBA, frames left to right, like the player sheets) and gfx.json
{OBJ_EVENT_GFX_<GFX>: [<name>, frames, frame height]}. Also the "!" emote (field_effects/trainer_see, "sisen_ef") as
emote_exclamation.png (via apicula).
Usage: python3 tools/compose_npcs.py <pokeplatinum> <out_dir>
"""
import json, os, re, subprocess, sys, tempfile
from PIL import Image

APICULA = os.path.expanduser('~/tools/apicula/target/release/apicula')


def main():
    repo, out = sys.argv[1:3]
    os.makedirs(out, exist_ok=True)
    src = open(os.path.join(repo, 'src/overlay005/object_event_gfx_data.c')).read()
    pngs = {}
    for root, _, files in os.walk(os.path.join(repo, 'res/graphics/field_sprites')):
        for f in files:
            if f.endswith('.png'):
                pngs.setdefault(f[:-4], os.path.join(root, f))
    table = {}
    for gfx, name in re.findall(r'OBJ_EVENT_TEXTURE\((\w+),\s*(\w+)_nsbtx\)', src):
        p = pngs.get(name)
        if not p:
            continue
        im = Image.open(p)
        w, h = im.size
        if w not in (16, 32, 64) or h % w:
            continue
        rgba = im.convert('RGBA')
        if im.mode == 'P':
            px = im.load()
            out_px = rgba.load()
            for y in range(h):
                for x in range(w):
                    if px[x, y] == 0:
                        out_px[x, y] = (0, 0, 0, 0)
        n = h // w
        strip = Image.new('RGBA', (w * n, w))
        for i in range(n):
            strip.paste(rgba.crop((0, i * w, w, (i + 1) * w)), (i * w, 0))
        strip.save(os.path.join(out, name + '.png'))
        table['OBJ_EVENT_GFX_' + gfx] = [name, n, w]
    json.dump(table, open(os.path.join(out, 'gfx.json'), 'w'), indent=0)
    tmp = tempfile.mkdtemp()
    fx = os.path.join(repo, 'res/graphics/field_effects')
    subprocess.run([APICULA, 'convert', os.path.join(fx, 'trainer_see.nsbmd'), os.path.join(fx, 'trainer_see.nsbtx'),
                    '-o', tmp, '-f', 'glb', '--overwrite'], check=True, capture_output=True)
    Image.open(os.path.join(tmp, 'sisen_ef.png')).save(os.path.join(out, 'emote_exclamation.png'))
    print(len(table), 'sprites ->', out)


if __name__ == '__main__':
    main()
