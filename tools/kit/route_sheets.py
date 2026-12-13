"""Side-by-side top-downs of every route of a composed region: HGSS's own land (tools/kit/hgss_top.gd over
tools/kit/hgss_render.py's cells) left, ours (tools/kit/region_top.gd) right, one picture per 96 m window.

  python3 tools/kit/route_sheets.py <assets (pk/v1)> <region> <hgss cells.json> <out dir> [route_29 ...]

Needs Godot at ~/tools/godot and xvfb-run; our region must be copied into Godot's user://pk/v1 first."""
import json
import math
import os
import subprocess
import sys

from PIL import Image, ImageDraw

GODOT = os.path.expanduser('~/tools/godot')
WIN = 96.0
GAME = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'game')


def windows(index, only):
    groups = {}
    for cid, c in index['chunks'].items():
        name = cid.rsplit('_', 2)[0]
        if not name.startswith('route_') or (only and name not in only):
            continue
        b = c['bounds']
        g = groups.setdefault(name, list(b))
        g[0], g[1], g[2], g[3] = min(g[0], b[0]), min(g[1], b[1]), max(g[2], b[2]), max(g[3], b[3])
    out = []
    for name in sorted(groups, key=lambda s: int(s.split('_')[1])):
        x0, z0, x1, z1 = groups[name]
        nx, nz = max(1, math.ceil((x1 - x0) / WIN)), max(1, math.ceil((z1 - z0) / WIN))
        for a in range(nx):
            for b in range(nz):
                cx = x0 + (x1 - x0) * (a + 0.5) / nx
                cz = z0 + (z1 - z0) * (b + 0.5) / nz
                size = max((x1 - x0) / nx, (z1 - z0) / nz) + 8
                out.append(('%s_%d%d' % (name, a, b), cx, cz, size))
    return out


def run(script, args):
    cmd = ['xvfb-run', '-a', '-s', '-screen 0 1400x1100x24', GODOT, '--rendering-driver', 'vulkan', '--rendering-method',
           'mobile', '--path', GAME, '-s', script, '--'] + args
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3600)


def main():
    assets, region, cells, out = sys.argv[1:5]
    only = set(sys.argv[5:])
    os.makedirs(out, exist_ok=True)
    index = json.load(open(os.path.join(assets, region, 'index.json')))
    W = windows(index, only)
    h_args, o_args = [cells], [region]
    for name, cx, cz, size in W:
        h_args += [os.path.join(out, name + '_hgss.png'), str(cx), str(cz), str(size)]
        o_args += [os.path.join(out, name + '_ours.png'), str(cx), str(cz), str(size)]
    run('../tools/kit/hgss_top.gd', h_args)
    run('../tools/kit/region_top.gd', o_args)
    for name, cx, cz, size in W:
        a, b = os.path.join(out, name + '_hgss.png'), os.path.join(out, name + '_ours.png')
        if not (os.path.isfile(a) and os.path.isfile(b)):
            print('missing', name)
            continue
        S = 640
        im = Image.new('RGB', (2 * S + 10, S + 34), (20, 20, 20))
        im.paste(Image.open(a).convert('RGB').resize((S, S)), (0, 34))
        im.paste(Image.open(b).convert('RGB').resize((S, S)), (S + 10, 34))
        d = ImageDraw.Draw(im)
        d.text((8, 10), '%s  HGSS (HeartGold land model)' % name, fill=(255, 255, 255))
        d.text((S + 18, 10), 'ours (Let\'s Go kit)   centre %.0f, %.0f  %.0f m across' % (cx, cz, size),
               fill=(255, 255, 255))
        im.save(os.path.join(out, name + '.jpg'), quality=88)
        os.remove(a)
        os.remove(b)
        print(name)


if __name__ == '__main__':
    main()
