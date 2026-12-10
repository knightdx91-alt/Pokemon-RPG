#!/usr/bin/env python3
"""Dress the world in patch mode: start from the undressed base tiles, then run every recipe once, in order.

    python3 tools/dress_all.py [--base build/world/v1_base] [--tiles build/world/v1]

The base tiles are the world as lge_kanto -> world_tiles -> lge_kanto_towns -> world_tiles leaves it (kept in the private
bucket: `python3 tools/r2_private.py down wayfarer/world_base/v1 build/world/v1_base`). Towns and wild zones reshape
heights, and several share a tile (Pallet and Viridian are both in 124_0), so one town can't be re-run alone: this
copies ALL base tiles and their hashes back, then runs each entry of tools/town_recipes/ORDER.json:
[["town_dress", "town001"], ["wild_zone", "pallet_coast"], ...]. After it: tools/kanto_routines.py, then upload the
tiles whose hash changed (it prints them).
"""
import hashlib, json, os, shutil, subprocess, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')


def main():
    arg = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
    base = arg('--base', os.path.join(ROOT, 'build/world/v1_base'))
    tiles = arg('--tiles', os.path.join(ROOT, 'build/world/v1'))
    if not os.path.isdir(base):
        raise SystemExit('no base tiles in ' + base)
    os.makedirs(tiles, exist_ok=True)
    wp = os.path.join(ROOT, 'game/data/world.json')
    W = json.load(open(wp))
    for f in sorted(os.listdir(base)):
        if f.endswith('.wt'):
            shutil.copy(os.path.join(base, f), os.path.join(tiles, f))
            W['tiles'][f[:-3]] = hashlib.sha1(open(os.path.join(base, f), 'rb').read()).hexdigest()[:12]
    before = dict(W['tiles'])
    json.dump(W, open(wp, 'w'), indent=1)
    for tool, name in json.load(open(os.path.join(ROOT, 'tools/town_recipes/ORDER.json'))):
        print('---', tool, name, flush=True)
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', tool + '.py'), name, '--tiles', tiles])
        if r.returncode:
            raise SystemExit('%s %s failed' % (tool, name))
    after = json.load(open(wp))['tiles']
    print('tiles that differ from the base (upload these):', sorted(k for k in after if after[k] != before.get(k)))


if __name__ == '__main__':
    main()
