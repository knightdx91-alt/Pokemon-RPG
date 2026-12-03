"""Scarlet / Violet (Trinity engine) model -> glb with PNG-embedded PBR textures.

  python3 tools/sv_model.py <romfs> <path/to/model.trmdl> <out.glb> [--lod N]

Formats (FlatBuffers, read with sv_fb):
  trmdl  1 meshes [{0 file .trmsh}] (one per LOD), 2 skeleton {0 file}, 3 materials [file .trmtr], 4 lods
  trmsh  1 meshes [{0 name, 2 index type (0 u8, 1 u16, 2 u32), 3 vertex layouts [{0 attrs [{1 attribute, 2 layer,
         3 format, 4 offset}], 1 strides [{0 size}]}], 4 parts [{0 index count, 1 first index, 3 material}]}], 2 file .trmbf
  trmbf  1 buffers [{0 index buffers [{0 bytes}], 1 vertex buffers [{0 bytes}]}]  (one per trmsh mesh, same order)
  trmtr  1 materials [{0 name, 1 shaders [{0 name, 1 [{0 key, 1 value}]}], 2 textures [{0 slot name, 1 file .bntx, 2 unit}],
         ... 4 floats [{0 name, 1 value}], 7 float4 [{0 name, 1 struct vec4}]}]
Attribute ids: 1 position, 2 normal, 3 tangent, 5 colour, 6 uv, 7 joints, 8 weights.
Format ids: 20 RGBA8 unorm, 22 RGBA8 uint, 39 RGBA16 unorm, 43 RGBA16 float, 48 RG32 float, 51 RGB32 float, 54 RGBA32 float.
Paths inside a model are relative to the trmdl's folder. Textures: sv_bntx (block-linear + BCn).
"""
import sys, os, io, json, struct
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import sv_fb as fb
import sv_bntx
from sv_trinity import Romfs

FMT = {20: ('u1', 4, True), 22: ('u1', 4, False), 39: ('<u2', 4, True), 43: ('<f2', 4, False),
       48: ('<f4', 2, False), 51: ('<f4', 3, False), 54: ('<f4', 4, False), 36: ('<u4', 1, False)}
MAX_TEX = 0                       # >0: downscale textures so their longest side is at most this
POKEMON = False   # sv_pokemon.py sets it: Pokémon colour layers only tint the painted texture, and no skin tone
SKIN_TONE = [0.62, 0.40, 0.32]   # linear; a light default (the real game lets the player pick)
ATTR = {1: 'pos', 2: 'nrm', 3: 'tan', 5: 'col', 6: 'uv', 7: 'joints', 8: 'weights'}


def read_vertices(vb, layout, count=None):
    attrs = layout.vec_table(0)
    stride = layout.vec_table(1)[0].scalar(0, 'I')
    n = len(vb) // stride
    raw = np.frombuffer(vb[:n * stride], np.uint8).reshape(n, stride)
    out = {}
    for a in attrs:
        kind, layer, fmt, off = a.scalar(1, 'I'), a.scalar(2, 'I'), a.scalar(3, 'I'), a.scalar(4, 'I')
        if fmt not in FMT or kind not in ATTR:
            continue
        dt, comps, norm = FMT[fmt]
        size = np.dtype(dt).itemsize * comps
        v = raw[:, off:off + size].copy().view(dt).reshape(n, comps).astype(np.float32)
        if norm:
            v /= 255.0 if np.dtype(dt).itemsize == 1 else 65535.0
        key = ATTR[kind] + (str(layer) if layer else '')
        out.setdefault(key, v)
    return out


def material_table(rf, base, files):
    mats = {}
    for f in files:
        d = rf.file(base + f)
        if d is None:
            continue
        for m in fb.root(d).vec_table(1):
            info = {'textures': {t.string(0): t.string(1) for t in m.vec_table(2)}, 'shader': {}, 'floats': {}, 'vec4': {}}
            for s in m.vec_table(1):
                info['shader_name'] = s.string(0)
                info['shader'].update({v.string(0): v.string(1) for v in s.vec_table(1)})
            for t in m.vec_table(4):
                info['floats'][t.string(0)] = t.scalar(1, 'f')
            for t in m.vec_table(7):
                o = t.off(1)
                if o:
                    info['vec4'][t.string(0)] = list(struct.unpack_from('<4f', t.b, t.pos + o))
            info['ints'] = {}
            try:
                for t in m.vec_table(9):
                    info['ints'][t.string(0)] = t.scalar(1, 'i')
            except Exception:
                pass
            mats[m.string(0)] = info
    return mats


class Glb:
    def __init__(s):
        s.bins, s.views, s.accs, s.mats, s.imgs, s.texs, s.meshes, s.nodes = [], [], [], [], [], [], [], []
        s.off = 0
        s.tex_index = {}

    def view(s, b, target=None):
        b += b'\0' * ((4 - len(b) % 4) % 4)
        v = {'buffer': 0, 'byteOffset': s.off, 'byteLength': len(b)}
        if target:
            v['target'] = target
        s.bins.append(b); s.off += len(b); s.views.append(v)
        return len(s.views) - 1

    def acc(s, arr, ctype, typ, target=34962, minmax=False):
        a = {'bufferView': s.view(arr.tobytes(), target), 'componentType': ctype, 'count': len(arr), 'type': typ}
        if minmax:
            mn, mx = arr.min(0), arr.max(0)
            a['min'] = np.atleast_1d(mn).tolist(); a['max'] = np.atleast_1d(mx).tolist()
        s.accs.append(a)
        return len(s.accs) - 1

    def image(s, key, img):
        """An image in the glb (also ones no glTF material uses: layer textures read by the game's own shaders)."""
        if not hasattr(s, 'img_index'):
            s.img_index = {}
        if key in s.img_index:
            return s.img_index[key]
        if MAX_TEX and max(img.size) > MAX_TEX:
            f = MAX_TEX / max(img.size)
            img = img.resize((max(1, int(img.width * f)), max(1, int(img.height * f))), 1)
        bio = io.BytesIO(); img.save(bio, 'PNG')
        s.imgs.append({'bufferView': s.view(bio.getvalue()), 'mimeType': 'image/png', 'name': key})
        s.img_index[key] = len(s.imgs) - 1
        return s.img_index[key]

    def texture(s, key, img):
        if key in s.tex_index:
            return s.tex_index[key]
        s.texs.append({'source': s.image(key, img), 'sampler': 0})
        s.tex_index[key] = len(s.texs) - 1
        return s.tex_index[key]

    def write(s, path):
        j = {'asset': {'version': '2.0', 'generator': 'sv_model.py'}, 'scene': 0,
             'scenes': [{'nodes': getattr(s, 'scene_roots', None) or list(range(len(s.nodes)))}], 'nodes': s.nodes, 'meshes': s.meshes,
             'materials': s.mats, 'accessors': s.accs, 'bufferViews': s.views,
             'samplers': [{'magFilter': 9729, 'minFilter': 9987, 'wrapS': 10497, 'wrapT': 10497}],
             'buffers': [{'byteLength': s.off}]}
        if s.imgs:
            j['images'] = s.imgs
            if s.texs:
                j['textures'] = s.texs
        if getattr(s, 'skins', None):
            j['skins'] = s.skins
        if getattr(s, 'ext_used', None):
            j['extensionsUsed'] = s.ext_used
        if getattr(s, 'animations', None):
            j['animations'] = s.animations
        js = json.dumps(j).encode(); js += b' ' * ((4 - len(js) % 4) % 4)
        b = b''.join(s.bins)
        with open(path, 'wb') as f:
            f.write(struct.pack('<III', 0x46546C67, 2, 28 + len(js) + len(b)))
            f.write(struct.pack('<II', len(js), 0x4E4F534A)); f.write(js)
            f.write(struct.pack('<II', len(b), 0x004E4942)); f.write(b)


def load_tex(rf, base, name, cache):
    key = __import__('posixpath').normpath(base + name)
    if key in cache:
        return cache[key]
    d = rf.file(key)
    img = None
    if d is not None:
        try:
            img = sv_bntx.read(d)[1]
        except Exception as e:
            print('  texture', name, e)
    cache[key] = img
    return img


def bake_layers(img, mask, layers, tint=False):
    """Colour layers: each LayerMaskMap channel (R, G, B, A) blends the albedo toward BaseColorLayer1..4. The layer
    colour replaces the albedo's hue; the albedo's brightness (relative to its average under that mask) is kept as
    shading, so a grey iris turns amber and an already skin-coloured arm stays the chosen tone."""
    from PIL import Image
    a = np.asarray(img.convert('RGBA'), np.float32) / 255.0
    # resize each channel alone: PIL premultiplies RGBA by alpha when resizing, and Legends Arceus' masks have an
    # all-zero alpha channel (it would wipe the mask)
    mk = np.dstack([np.asarray(ch.resize(img.size), np.float32) for ch in mask.convert('RGBA').split()]) / 255.0
    lum = a[..., :3] @ np.array([0.299, 0.587, 0.114], np.float32)
    out = a[..., :3].copy()
    if tint:
        # Pokémon (0.4.84): the albedo is already painted; a layer colour multiplies it where its mask is (white = as
        # painted). Replacing the hue turned Magmar's red body (all four layers white) pale cream.
        for k, c in enumerate(layers):
            if c is None or k == 3:
                continue
            w = mk[..., k][..., None]
            lin = np.clip(np.array(c[:3], np.float32), 0, 1)
            col = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)
            out = out * (1 - w + w * col)
        a[..., :3] = out
        return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    for k, c in enumerate(layers):
        if c is None:
            continue
        w = mk[..., k]
        sel = w > 0.5
        if not sel.any() or k == 3:     # the alpha channel drives emission / highlights, not colour
            continue
        shade = np.clip(lum / max(float(lum[sel].mean()), 1e-3), 0, 2)[..., None]
        lin = np.clip(np.array(c[:3], np.float32), 0, 1)        # material colours are linear; the texture is sRGB
        col = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055) * shade
        out = out * (1 - w[..., None]) + col * w[..., None]
    a[..., :3] = out
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))


# Legends Z-A people (tools/za_people.py): the colours a person wears. IkCharacter materials blend five colours under
# the LayerMaskMap (decompiled ik_character.bnsh pixel shader):
#     m_k = lym channel k (R, G, B, A) x LayerMaskScale_k,  w = clamp(1 - sum m_k)
#     c = albedo x BaseColor x w;  then for k = 1..4: c = c + m_k x (L_k - c)
#     L_k = albedo x colour_k when BaseColorMultiply is True, else the flat colour_k (hair)
# colour_k is BaseColorLayer_k, or with EnableColorTableMap the ColorTableMap entry BaseColorIndex_k (1-based; the
# table is DivideNumber entries of 2 px across, the top rows lit). A person's preset (ccdata -> trmmt) replaces the
# BaseColorIndex / BaseColorLayer values per material. All in linear colour; textures are sRGB.
# ZA_PRESET = {material name: {param: value}} for the person being built, or None (not a Z-A person).
ZA_PRESET = None


def _lin(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def _srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)


def ik_colours(info, table, over):
    """The four layer colours (linear rgb or None) of an IkCharacter material with a preset's overrides applied."""
    ints = dict(info.get('ints', {})); ints.update({k: v for k, v in over.items() if isinstance(v, int)})
    vec = dict(info['vec4']); vec.update({k: v for k, v in over.items() if not isinstance(v, int)})
    t = None
    if table is not None and info['shader'].get('EnableColorTableMap', 'False') == 'True':
        t = _lin(np.asarray(table.convert('RGB'), np.float32) / 255.0)
        n = max(1, int(ints.get('ColorTableDivideNumber', t.shape[1] // 2) or 1))
        ew = t.shape[1] / n
    cols = []
    for k in range(1, 5):
        if t is not None:
            i = int(ints.get('BaseColorIndex%d' % k, 1) or 1) - 1
            i = min(max(i, 0), n - 1)
            x = min(int(i * ew + ew / 2), t.shape[1] - 1)
            cols.append(t[0:max(1, t.shape[0] // 2), x].mean(axis=0))
        else:
            v = vec.get('BaseColorLayer%d' % k)
            cols.append(np.array(v[:3], np.float32) if v is not None else None)
    return cols


def ik_bake(img, mask, info, table, over):
    from PIL import Image
    a = np.asarray(img.convert('RGBA'), np.float32) / 255.0
    alb = _lin(a[..., :3])
    if mask is not None:
        mk = np.dstack([np.asarray(ch.resize(img.size, Image.BILINEAR), np.float32)
                        for ch in mask.convert('RGBA').split()]) / 255.0
    else:
        mk = np.zeros(a.shape[:2] + (4,), np.float32)
    fl = info['floats']
    sc = [float(fl.get('LayerMaskScale%d' % k, 0) or 0) for k in range(1, 5)]
    m = [mk[..., k] * sc[k] for k in range(4)]
    w = np.clip(1 - sum(m), 0, 1)[..., None]
    bc = dict(info['vec4']); bc.update({k: v for k, v in over.items() if not isinstance(v, int)})
    base = np.array((bc.get('BaseColor') or [1, 1, 1])[:3], np.float32)
    mult = info['shader'].get('BaseColorMultiply', 'False') == 'True'
    c = alb * base * w
    for k, col in enumerate(ik_colours(info, table, over)):
        if col is None or sc[k] == 0:
            continue
        L = alb * col if mult else np.broadcast_to(col, alb.shape)
        c = c + m[k][..., None] * (L - c)
    a[..., :3] = _srgb(c)
    return Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8))


def mat_gltf(g, rf, base, name, info, cache):
    m = {'name': name, 'pbrMetallicRoughness': {'metallicFactor': 0.0, 'roughnessFactor': 0.8}, 'doubleSided': False}
    if info is None:
        if 'skin' in name:     # skin materials come from the player's chosen tone at run time
            m['pbrMetallicRoughness']['baseColorFactor'] = SKIN_TONE + [1.0]
            m['pbrMetallicRoughness']['roughnessFactor'] = 0.6
        return m
    tx = info['textures']
    sh = info['shader']
    if name.endswith('shadow_mat') or info.get('shader_name', '') in ('Shadow', 'Decal'):
        return None          # shadow casters and ground decals (soft shadows blended into the terrain) aren't drawn
    if sh.get('EnableBaseColorMap', 'True') == 'True' and 'BaseColorMap' in tx:
        img = load_tex(rf, base, tx['BaseColorMap'], cache)
        layers = [info['vec4'].get('BaseColorLayer%d' % k) for k in range(1, 5)]
        if info.get('shader_name') == 'SSS' and layers[0] is not None and not POKEMON:
            if layers[2] is not None and np.allclose(layers[2][:3], layers[0][:3], atol=0.05):
                layers[2] = SKIN_TONE + [1.0]      # layer 3 repeats the skin tone (knees, knuckles)
            layers[0] = SKIN_TONE + [1.0]      # one skin tone for face, arms and legs (the player picks it in the real game)
        if img is not None and 'LayerMaskMap' in tx and any(layers) and not (ZA_PRESET is not None and info.get('shader_name') == 'IkCharacter'):
            mask = load_tex(rf, base, tx['LayerMaskMap'], cache)
            if mask is not None:
                img = bake_layers(img, mask, layers, tint=POKEMON)
        if img is not None and ZA_PRESET is not None and info.get('shader_name') == 'IkCharacter':
            table = load_tex(rf, base, tx['ColorTableMap'], cache) if 'ColorTableMap' in tx else None
            mask = load_tex(rf, base, tx['LayerMaskMap'], cache) if 'LayerMaskMap' in tx else None
            img = ik_bake(img, mask, info, table, ZA_PRESET.get(name, {}))
            info['vec4'].pop('BaseColor', None)        # already in the baked colour
            if sh.get('EnableAOMap', 'False') == 'True' and 'OcclusionMap' in tx:
                ao = load_tex(rf, base, tx['OcclusionMap'], cache)
                if ao is not None:
                    m['occlusionTexture'] = {'index': g.texture(base + tx['OcclusionMap'] + '#ao', ao)}
        if img is not None:
            m['pbrMetallicRoughness']['baseColorTexture'] = {'index': g.texture(base + tx['BaseColorMap'] + '#' + name, img)}
    tiled = None
    if 'baseColorTexture' not in m['pbrMetallicRoughness'] and 'BaseColorMap1' in tx \
            and int(sh.get('NumMaterialLayer', '1') or 1) < 2:
        # Legends Z-A's BuildingTiling* shaders: the colour is a tiling texture (BaseColorMap1, x Tiling) and the
        # surface's baked light / AO is a grey map (GrayAlbedoMap) on the second UV set; no BaseColorMap at all
        img = load_tex(rf, base, tx['BaseColorMap1'], cache)
        if img is not None:
            m['pbrMetallicRoughness']['baseColorTexture'] = {'index': g.texture(base + tx['BaseColorMap1'] + '#' + name, img)}
            tiled = {'sv': 'tiled', 'tiling': float(info['floats'].get('Tiling', 1.0) or 1.0)}
            if sh.get('EnableGrayAlbedoMap', 'False') == 'True' and 'GrayAlbedoMap' in tx:
                ao = load_tex(rf, base, tx['GrayAlbedoMap'], cache)
                if ao is not None:
                    tiled['gray'] = g.image(base + tx['GrayAlbedoMap'], ao)
                    tiled['gray_strength'] = float(info['floats'].get('AOIntensity', 1.0))
    bc = info['vec4'].get('BaseColor')
    if bc:
        m['pbrMetallicRoughness']['baseColorFactor'] = [min(1.0, max(0.0, c)) for c in bc[:3]] + [1.0]
    if sh.get('EnableNormalMap', 'False') == 'True' and 'NormalMap' in tx:
        img = load_tex(rf, base, tx['NormalMap'], cache)
        if img is not None:
            # BC5 normal maps carry X, Y; rebuild Z for glTF
            a = np.asarray(img.convert('RGBA'), np.float32) / 255.0
            x, y = a[..., 0] * 2 - 1, a[..., 1] * 2 - 1
            z = np.sqrt(np.clip(1 - x * x - y * y, 0, 1))
            n = np.dstack([a[..., 0], a[..., 1], (z + 1) / 2, np.ones_like(z)])
            from PIL import Image
            m['normalTexture'] = {'index': g.texture(base + tx['NormalMap'] + '#n', Image.fromarray((n * 255).astype(np.uint8)))}
    if sh.get('EnableRoughnessMap', 'False') == 'True' and 'RoughnessMap' in tx:
        img = load_tex(rf, base, tx['RoughnessMap'], cache)
        if img is not None:
            a = np.asarray(img.convert('RGBA'), np.uint8)
            mr = np.dstack([np.zeros_like(a[..., 0]), a[..., 0], np.zeros_like(a[..., 0]), np.full_like(a[..., 0], 255)])
            from PIL import Image
            m['pbrMetallicRoughness']['metallicRoughnessTexture'] = {'index': g.texture(base + tx['RoughnessMap'] + '#r', Image.fromarray(mr))}
            m['pbrMetallicRoughness']['roughnessFactor'] = 1.0
    if info.get('shader_name') == 'Transparent':
        m['alphaMode'] = 'BLEND'
    if sh.get('EnableAlphaTest', 'False') == 'True':
        m['alphaMode'] = 'MASK'; m['alphaCutoff'] = info['floats'].get('DiscardValue', 0.5) or 0.5
        m['doubleSided'] = True
    elif info.get('shader_name') == 'Grass' and 'BaseColorMap' in tx:
        # Legends Arceus' Grass shader always cuts out by the texture's alpha (no EnableAlphaTest flag); only when the
        # texture really has see-through pixels, so Scarlet's solid grass blades stay as they were
        img = load_tex(rf, base, tx['BaseColorMap'], cache)
        if img is not None and np.asarray(img.convert('RGBA'))[..., 3].min() < 64:
            m['alphaMode'] = 'MASK'; m['alphaCutoff'] = 0.5
            m['doubleSided'] = True
    # what glTF can't say goes in extras, read by the game (scripts/sv_assets.gd)
    ex = {}
    if int(sh.get('NumMaterialLayer', '1') or 1) >= 2 and 'LayerMaskMap' in tx and 'BaseColorMap1' in tx \
            and sh.get('LayerMaskSource', 'Texture') == 'Texture':
        mask = load_tex(rf, base, tx['LayerMaskMap'], cache)
        lay = load_tex(rf, base, tx['BaseColorMap1'], cache)
        if mask is not None and lay is not None:
            ex = {'sv': 'layered', 'mask': g.image(base + tx['LayerMaskMap'], mask),
                  'layer': g.image(base + tx['BaseColorMap1'], lay),
                  'mask_scale': float(info['floats'].get('LayerMaskScale1', 1.0)),
                  'layer_color': (info['vec4'].get('BaseColorLayer1') or [1, 1, 1, 1])[:3],
                  'layer_uv': list(info['vec4'].get('UVScaleOffset1') or [1, 1, 0, 0]),
                  'uv': list(info['vec4'].get('UVScaleOffset') or [1, 1, 0, 0])}
    if tiled:
        ex = tiled
    if info.get('shader_name') in ('Tree', 'BGWind') or 'WindMaskMap' in tx:
        ex['wind'] = 'leaves' if (sh.get('EnableAlphaTest') == 'True' or 'WindMaskMap' in tx) else 'trunk'
    if info.get('shader_name') == 'Grass':
        ex['wind'] = 'grass'
        fl = info['floats']
        # Scarlet's Grass shader settings: the clump turns to face the camera (BillboardType), is widened at random
        # (GrassMin/MaxScaleXZ), and the wind passing over it lightens it (GrassWindShade*, between two heights).
        ex['grass'] = {'billboard': sh.get('BillboardType', ''),
                       'scale_xz': [float(fl.get('GrassMinScaleXZ', 1.0)), float(fl.get('GrassMaxScaleXZ', 1.0))],
                       'shade_color': (info['vec4'].get('GrassWindShadeColor') or [1, 1, 1, 1])[:3],
                       'shade_power': float(fl.get('GrassWindShadePower', 1.0)),
                       'shade_scale': float(fl.get('GrassWindShadeScale', 1.0)),
                       'shade_threshold': float(fl.get('GrassWindShadeThreshold', 1.0)),
                       'shade_height': [float(fl.get('GrassWindShadeHeightMin', 0.3)), float(fl.get('GrassWindShadeHeightMax', 0.7))],
                       'wind_scale': float(fl.get('GlobalWindScale', 0.1)),
                       'noise_scale': float(fl.get('GlobalWindNoiseScale', 1.0))}
    if ex:
        m['extras'] = ex
    return m


def _morph_names(me):
    """A mesh's blend-shape names in layout order (field 11: {0 layout number, 1 name})."""
    out = {}
    if not me.has(11):
        return out
    try:
        for x in me.vec_table(11):
            if x.has(1):
                out[x.scalar(0, 'I')] = x.string(1)
    except Exception:
        return {}
    return out


def shape_number(msh, prefix):
    """The number of a named face shape ("eye_close_", "mouth_a_" ...) among the face's shapes: the eyelashes, teeth and
    tongue name theirs (field 11), and the face's own regions keep the same numbers. None when no mesh names it."""
    for me in msh.vec_table(1):
        for k, nm in _morph_names(me).items():
            if nm.startswith(prefix):
                return k
    return None


def blink_number(msh):
    return shape_number(msh, 'eye_close_')


def shape_delta(me, bb, pos, number, prefix, regions):
    """Position offsets of one face shape for one mesh, or None. Meshes that name their shapes (eyelashes, teeth,
    tongue): that layout holds the shape's absolute positions. The face: its trmbf entry (field 2) holds regions m1
    (mouth), m2 and m3 (the eyes), m4 (brows), each a list of vertex numbers (u32, ending 0xFFFFFFFF) then one 28-byte
    record per vertex and shape (position offset 3 x f32, normal and tangent offsets 8 x f16). `regions` picks them
    (blink: 1, 2; mouth: 0)."""
    names = _morph_names(me)
    for k, nm in names.items():
        if nm.startswith(prefix):
            lay = me.vec_table(3)
            vb = bb.vec_table(1)
            if k < len(lay) and k < len(vb):
                shaped = read_vertices(vb[k].vec_bytes(0), lay[k])['pos'][:, :3]
                if len(shaped) == len(pos):
                    return (shaped - pos).astype(np.float32)
    if number is None or not bb.has(2) or names:
        return None
    try:
        regs = bb.vec_table(2)
    except Exception:
        return None
    d = np.zeros((len(pos), 3), np.float32)
    found = False
    if regions == 'm1':
        # the mouth: the region with one record per shape the teeth / tongue name (m1), plus the vertex list
        regions = [i for i, r in enumerate(regs) if len(r.vec_table(0)) - 1 == M1_COUNT[0]][:1]
    for ri in regions:
        if ri >= len(regs):
            continue
        v = regs[ri].vec_table(0)
        if number >= len(v):
            continue
        idx = np.frombuffer(v[0].vec_bytes(0), '<u4')
        rec = np.frombuffer(v[number].vec_bytes(0), np.uint8)
        if len(rec) != len(idx) * 28:
            continue
        off = np.frombuffer(rec.reshape(len(idx), 28)[:, :12].tobytes(), '<f4').reshape(-1, 3)
        ok = idx < len(pos)
        d[idx[ok]] += off[ok]
        found = True
    return d if found else None


def blink_delta(me, bb, pos, number):
    return shape_delta(me, bb, pos, number, 'eye_close_', (1, 2))


# the face shapes exported as glTF morph targets: (target name, shape name prefix, face regions)
FACE_SHAPES = [('blink', 'eye_close_', (1, 2)), ('mouth_a', 'mouth_a_', 'm1'), ('mouth_i', 'mouth_i_', 'm1'),
               ('mouth_u', 'mouth_u_', 'm1'), ('mouth_o', 'mouth_o_', 'm1')]
M1_COUNT = [0]     # how many mouth (m1) shapes the current model's teeth / tongue name


def convert(rf, mdl_path, out, lod=0, glb=None, transform=None, tex_cache=None, skinned=False, skip=None):
    """Add one model to `glb` (or a new one, written to `out`). `transform` = 4x4 world matrix for the node."""
    base = mdl_path.rsplit('/', 1)[0] + '/' if '/' in mdl_path else ''
    d = rf.file(mdl_path)
    if d is None:
        raise FileNotFoundError(mdl_path)
    r = fb.root(d)
    msh_files = [t.string(0) for t in r.vec_table(1)]
    mats = material_table(rf, base, r.vec_string(3))
    own = glb is None
    g = glb or Glb()
    cache = {} if tex_cache is None else tex_cache
    msh_d = rf.file(base + msh_files[min(lod, len(msh_files) - 1)])
    msh = fb.root(msh_d)
    buf = fb.root(rf.file(base + msh.string(2)))
    mat_index = {}
    prims = []
    shape_nos = [shape_number(msh, pre) for _, pre, _ in FACE_SHAPES]
    M1_COUNT[0] = max([len(_morph_names(me)) for me in msh.vec_table(1)
                       if any('_m1_' in x for x in _morph_names(me).values())] or [0])
    for me, bb in zip(msh.vec_table(1), buf.vec_table(1)):
        if skip and skip(me.string(0)):
            continue
        itype = me.scalar(2, 'I')
        idt = {0: np.uint8, 1: '<u2', 2: '<u4'}[itype]
        idx_all = np.frombuffer(bb.vec_table(0)[0].vec_bytes(0), idt).astype(np.uint32)
        layouts = me.vec_table(3)
        verts = {}
        # layout 0 = the mesh; any further layouts are blend shapes (morph targets), not used yet
        verts = read_vertices(bb.vec_table(1)[0].vec_bytes(0), layouts[0])
        pos = verts['pos'][:, :3]
        shapes = [shape_delta(me, bb, pos, no, pre, regs) for no, (_, pre, regs) in zip(shape_nos, FACE_SHAPES)]
        attrs = {'POSITION': g.acc(pos.astype(np.float32), 5126, 'VEC3', minmax=True)}
        if 'nrm' in verts:
            n = verts['nrm'][:, :3]
            n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
            attrs['NORMAL'] = g.acc(n.astype(np.float32), 5126, 'VEC3')
        if 'tan' in verts and 'nrm' in verts:
            t = verts['tan'][:, :4].copy()
            t[:, :3] /= np.maximum(np.linalg.norm(t[:, :3], axis=1, keepdims=True), 1e-6)
            t[:, 3] = np.where(t[:, 3] < 0, -1.0, 1.0)
            attrs['TANGENT'] = g.acc(t.astype(np.float32), 5126, 'VEC4')
        if skinned and 'joints' in verts and 'weights' in verts:
            jn = verts['joints'][:, :4].astype(np.uint16)
            wt = verts['weights'][:, :4].astype(np.float32)
            wt /= np.maximum(wt.sum(1, keepdims=True), 1e-6)
            attrs['JOINTS_0'] = g.acc(jn, 5123, 'VEC4')
            attrs['WEIGHTS_0'] = g.acc(wt, 5126, 'VEC4')
        # Trinity's V runs up the image (teeth at v ~0 sit on the bottom rows); glTF's runs down
        for src, dst in (('uv', 'TEXCOORD_0'), ('uv1', 'TEXCOORD_1')):
            if src in verts:
                uv = verts[src][:, :2].astype(np.float32).copy()
                uv[:, 1] = 1.0 - uv[:, 1]
                attrs[dst] = g.acc(uv, 5126, 'VEC2')
        for part in me.vec_table(4):
            cnt, first, mname = part.scalar(0, 'I'), part.scalar(1, 'I'), part.string(3)
            if mname not in mat_index:
                info = mats.get(mname)
                if info is None and mname.endswith('_skin') and mname[:-5] in mats:
                    info = mats[mname[:-5]]          # face_skin: the face's own texture (skin, blush, mouth)
                mg = mat_gltf(g, rf, base, mname, info, cache)
                if mg is None:
                    mat_index[mname] = None
                else:
                    g.mats.append(mg); mat_index[mname] = len(g.mats) - 1
            if mat_index[mname] is None:
                continue
            idx = idx_all[first:first + cnt]
            prims.append({'attributes': attrs, 'indices': g.acc(idx, 5125, 'SCALAR', 34963), 'material': mat_index[mname],
                          '_shapes': (shapes, len(pos))})
    if not prims:
        return g
    # face shapes (eyes closing = "blink", the mouth's a / i / u / o for talking): one morph target each for the whole
    # mesh (glTF wants the same targets on every primitive); only the shapes some primitive has
    used = [j for j in range(len(FACE_SHAPES)) if any(p['_shapes'][0][j] is not None for p in prims)]
    tacc = {}
    for p in prims:
        ds, n = p.pop('_shapes')
        if used:
            k = id(p['attributes'])
            if k not in tacc:
                tacc[k] = [g.acc((ds[j] if ds[j] is not None else np.zeros((n, 3), np.float32)).astype(np.float32),
                                 5126, 'VEC3', minmax=True) for j in used]
            p['targets'] = [{'POSITION': a} for a in tacc[k]]
    mesh = {'name': mdl_path.rsplit('/', 1)[-1], 'primitives': prims}
    if used:
        mesh['weights'] = [0.0] * len(used)
        mesh['extras'] = {'targetNames': [FACE_SHAPES[j][0] for j in used]}
    g.meshes.append(mesh)
    node = {'mesh': len(g.meshes) - 1, 'name': mdl_path.rsplit('/', 1)[-1]}
    if transform is not None:
        node['matrix'] = [float(x) for x in np.asarray(transform, np.float64).T.reshape(-1)]
    g.nodes.append(node)
    if own:
        g.write(out)
    return g


if __name__ == '__main__':
    rf = Romfs(sys.argv[1])
    lod = int(sys.argv[sys.argv.index('--lod') + 1]) if '--lod' in sys.argv else 0
    convert(rf, sys.argv[2], sys.argv[3], lod)
