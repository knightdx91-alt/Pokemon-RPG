#!/usr/bin/env python3
"""
Ultra Sun / Ultra Moon (3DS) field areas -> glbs + PicaMaterial sidecars for the game's overworld.

Input: the ROM's romfs unpacked by Pokemon-Game's tools/3ds_decomp.py (ephemeral, /tmp; never committed).
  a/0/8/3 holds the field areas in groups of 11 members per area: ED, BG (the models), TR, AC, AS, aa, AE, ZS, ZI, EA,
  BG (small). The model BG ('BG', u16 count, u32 offsets) has: [0] the area's GFTextures, [1] its GFShaders, [2] extra
  models (sea, effects), [3]/[4] the terrain model (one GFModel), [5]/[6] animations. Melemele Island = areas 0-12
  (texture prefix f0102); area 29 (f0102r0101) is the player's house inside.
Models, textures and shaders go through tools/usum_models.py (the Ultra Moon Pokemon converter: same GFL2 formats), so
the maps get the same PICA shading (PicaMaterial) as the Pokemon, with `vcol: raw` like the other 3DS maps.

Usage: python3 tools/um_map.py <unpacked_root> <area> <out_dir> <slug>
"""
import io, json, os, struct, sys
sys.path.insert(0, os.path.dirname(__file__))
import usum_models as um


def bg(d, base=0):
    n = struct.unpack_from('<H', d, base + 2)[0]
    offs = [(struct.unpack_from('<I', d, base + 4 + 4 * i)[0] & 0x7fffffff) + base for i in range(n + 1)]
    return [d[offs[i]:offs[i + 1]] for i in range(n)]


def glb_images(path):
    """The PNGs embedded in a glb, in image order."""
    b = open(path, 'rb').read()
    jl = struct.unpack_from('<I', b, 12)[0]
    j = json.loads(b[20:20 + jl])
    bin_ = b[20 + jl + 8:]
    out = []
    for im in j.get('images', []):
        v = j['bufferViews'][im['bufferView']]
        out.append(bin_[v.get('byteOffset', 0):v.get('byteOffset', 0) + v['byteLength']])
    return out


# Ultra Moon field units are about a centimetre: a dirt path is ~270 wide, a house ~600 tall. The game's field works in
# Platinum's 16-unit tiles (about a metre), so the area is scaled by 0.16.
SCALE = 0.16
SPAWN = {'iki_town': [16960, 12150]}    # Ultra Moon units: in front of Iki Town's stage
# same camera as the Omega Ruby / X maps for now
CAMERA = {'pitch': 38.0, 'fov': 32.0, 'dist': 300.0, 'lift': 10.0, 'near': 10.0, 'far': 3000.0}


def area_bounds(path):
    b = open(path, 'rb').read()
    jl = struct.unpack_from('<I', b, 12)[0]
    j = json.loads(b[20:20 + jl])
    mins = [a['min'] for a in j['accessors'] if len(a.get('min', [])) == 3]
    maxs = [a['max'] for a in j['accessors'] if len(a.get('max', [])) == 3]
    return [min(m[k] for m in mins) for k in range(3)], [max(m[k] for m in maxs) for k in range(3)]


def add_model(model, name, dest, textures, shaders, glbs):
    path = os.path.join(dest, name + '.glb')
    um.build_glb(model, textures, path, (), shaders)
    # the sidecar's units point at glb images; give them files (PicaMaterial loads "file" units)
    side = json.load(open(os.path.join(dest, name + '.json')))
    for k, png in enumerate(glb_images(path)):
        open(os.path.join(dest, '%s_img%d.png' % (name, k)), 'wb').write(png)
    coords = {m['name']: [c['name'] for c in m['coords'][:3]] for m in model['materials']}
    for mname, p in side.get('pica', {}).items():
        p['vcol'] = 'raw'
        names = [c for c in coords.get(mname, []) if c in textures and c != 'DummyTex.tga']
        for u in p['units']:
            if u is not None and 'img' in u:
                u['file'] = '%s_img%d.png' % (name, u.pop('img'))
                # nearest, no mipmaps: mipmaps blend the alpha-0 texels (black / magenta fill) into cut-out edges, and the
                # alpha test (> 0) then keeps them: black outlines on the bridge and the arch, magenta lines on roofs
                u['linear'] = False
                # ETC textures decode upside down compared with the raw formats (see oras_map.ETC_FORMATS): flip V
                # on those (Iki Town is all ETC: unflipped, the stage showed the bottom of f0102_r01matome02)
                tn = names.pop(0) if names else None
                if tn is None or FORMATS.get(tn, 'ETC1') in ('ETC1', 'ETC1A4'):
                    x = u['xf']
                    u['xf'] = [x[0], -x[1], x[2], 1.0 - x[3]]
    json.dump(side, open(os.path.join(dest, name + '.json'), 'w'), separators=(',', ':'))
    glbs.append(name)
    print(name, len(model['meshes']), 'meshes', len(model['materials']), 'materials')


_TEX_INDEX = {}
FORMATS = {}    # texture name -> pixel format


def other_texture(root, name, areas=range(0, 40)):
    """A texture by name from any area's texture set (Melemele = the first areas); indexed once."""
    if not _TEX_INDEX:
        for a in areas:
            p = os.path.join(root, 'a/0/8/3/%04d.bin' % (a * 11 + 1))
            if not os.path.exists(p):
                continue
            d = open(p, 'rb').read()
            if d[:2] != b'BG':
                continue
            subs = bg(d)
            for td in (bg(subs[0]) if len(subs[0]) > 8 else []):
                if td[:4] == b'\x13\x12\x04\x15':
                    try:
                        n, img, fmt = um.read_texture(td)
                        _TEX_INDEX.setdefault(n, img)
                        FORMATS.setdefault(n, fmt)
                    except Exception:
                        pass
    return _TEX_INDEX.get(name)


def convert(root, area, out_dir, slug):
    d = open(os.path.join(root, 'a/0/8/3/%04d.bin' % (area * 11 + 1)), 'rb').read()
    subs = bg(d)
    textures = {}
    for td in (bg(subs[0]) if len(subs[0]) > 8 else []):
        if td[:4] == b'\x13\x12\x04\x15':
            try:
                name, img, fmt = um.read_texture(td)
                textures[name] = img
                FORMATS[name] = fmt
            except Exception as e:
                print('texture', e)
    shaders = um.read_shaders(subs[1]) if len(subs[1]) > 8 else {}
    dest = os.path.join(out_dir, slug)
    os.makedirs(dest, exist_ok=True)
    glbs = []
    for si in (2, 4):
        if len(subs) <= si or len(subs[si]) <= 8:
            continue
        for mi, md in enumerate(bg(subs[si])):
            if md[:4] != b'\x17\x21\x12\x15':
                continue
            add_model(um.read_model(md), 'm%d_%d' % (si, mi), dest, textures, shaders, glbs)
    # detail chunks (a/0/8/6): buildings, plants, signs and finer ground, stored at world positions on a grid of
    # 4200-unit squares, 7 per column (member = column * 7 + row on Melemele). Every chunk overlapping the area's terrain
    # is added, its models taking the area's textures and shaders.
    lo, hi = area_bounds(os.path.join(dest, glbs[-1] + '.glb')) if glbs else (None, None)
    for cm in range(int(os.environ.get('CHUNKS', '70'))):
        cp = os.path.join(root, 'a/0/8/6/%04d.bin' % cm)
        if lo is None or not os.path.exists(cp):
            continue
        cd = open(cp, 'rb').read()
        if cd[:2] != b'BG':
            continue
        cx, cz = (cm // 7) * 4200, (cm % 7) * 4200
        if cx > hi[0] or cx + 4200 < lo[0] or cz > hi[2] or cz + 4200 < lo[2]:
            continue
        for si, md in enumerate(bg(cd)[:2]):
            if md[:4] != b'\x17\x21\x12\x15':
                continue
            model = um.read_model(md)
            # a chunk can use textures kept with a neighbouring area (the bridge's f0102_r02matome01): look them up there
            for mt in model['materials']:
                for c in mt['coords']:
                    if c['name'] not in textures:
                        img = other_texture(root, c['name'])
                        if img is not None:
                            textures[c['name']] = img
            add_model(model, 'c%d_%d' % (cm, si), dest, textures, shaders, glbs)
    json.dump({'name': slug, 'game': 'um', 'area': area, 'glbs': glbs, 'scale': SCALE, 'spawn': SPAWN.get(slug, [0, 0]),
               'spawn_ray': 400.0, 'camera': CAMERA,
               'warps': [], 'objects': [], 'bg_events': []}, open(os.path.join(dest, 'map.json'), 'w'))


if __name__ == '__main__':
    convert(sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4])
