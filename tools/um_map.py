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


def convert(root, area, out_dir, slug):
    d = open(os.path.join(root, 'a/0/8/3/%04d.bin' % (area * 11 + 1)), 'rb').read()
    subs = bg(d)
    textures = {}
    for td in (bg(subs[0]) if len(subs[0]) > 8 else []):
        if td[:4] == b'\x13\x12\x04\x15':
            try:
                name, img, fmt = um.read_texture(td)
                textures[name] = img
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
            model = um.read_model(md)
            name = 'm%d_%d' % (si, mi)
            path = os.path.join(dest, name + '.glb')
            um.build_glb(model, textures, path, (), shaders)
            # the sidecar's units point at glb images; give them files (PicaMaterial loads "file" units)
            side = json.load(open(os.path.join(dest, name + '.json')))
            imgs = glb_images(path)
            for k, png in enumerate(imgs):
                open(os.path.join(dest, '%s_img%d.png' % (name, k)), 'wb').write(png)
            for p in side.get('pica', {}).values():
                p['vcol'] = 'raw'
                for u in p['units']:
                    if u is not None and 'img' in u:
                        u['file'] = '%s_img%d.png' % (name, u.pop('img'))
            json.dump(side, open(os.path.join(dest, name + '.json'), 'w'), separators=(',', ':'))
            glbs.append(name)
            print(name, len(model['meshes']), 'meshes', len(model['materials']), 'materials')
    json.dump({'name': slug, 'game': 'um', 'area': area, 'glbs': glbs, 'scale': 1.0, 'spawn': [0, 0],
               'warps': [], 'objects': [], 'bg_events': []}, open(os.path.join(dest, 'map.json'), 'w'))


if __name__ == '__main__':
    convert(sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4])
