#!/usr/bin/env python3
"""Sword / Shield Pokemon (romfs/bin/archive/pokemon/pmNNNN_FF[_00].gfpak) -> <dex>_<form>[s].glb + .json, the same pair
tools/usum_models.py writes for Ultra Moon, so scripts/pokemon_model.gd loads them unchanged.

    python3 tools/swsh_models.py <swsh romfs> <out dir> [dex ...]      (no dex list = every species up to 809)

What a pack holds (file names found by hashing, la_gfpak name hashes; the model's own animation list names them):
  pmNNNN_FF.gfbmdl        the model (GFBMDL, read as in lge_model.py) and a second copy using the "_rare" (shiny) textures
  pmNNNN_FF_<motion>.gfbanm  skeletal + material animations (the Trinity .tranm layout: sv_anim reads the bones;
                          field 2 = material tracks {0 material, 2 float tracks {0 name, 1 union type, 2 value}})
  BNTX textures           <name>_col (colour), _amb, _nor, _emi, _col_rare
Bones (model field 9): 0 name, 1 type, 2 parent, 4 skinned flag (u8), 5 scale, 6 rotation (euler XYZ radians, applied
Z*Y*X), 7 translation (inline vectors). Vertex joint indices count the SKINNED bones only, in bone order.
Units are centimetres: positions and translations are scaled to metres (not a scaled root node: Godot's skinned
bounds ignore it).
Faces: eye / mouth materials show one cell of an atlas (ColorUVScaleU/V, e.g. 2 x 2) moved by ColorUVTranslateU/V. The
sidecar carries those as [scale u, scale v, offset u, offset v] (static under 'materials', per frame under each motion's
'uv'); 'layers' = materials with a second colour layer (Layer1Enable: an iris under the eye, the base alpha 0 where it shows):
{material: {image (glTF image index), uv}}, drawn with shaders/swsh_layer.gdshader.
'blink' = the open eye cell and the half / shut cells PokemonModel steps through every few seconds (eye01 is a table of 8
cells, 20 frames each; cells 4..7 are the symmetric pair).
"""
import json, math, os, struct, sys
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(__file__))
import la_gfpak, sv_fb, sv_anim, sv_bntx
from la_gfpak import fnv1a
from sv_model import Glb
from sv_character import mat_quat
from lge_model import read_mesh, euler_q

# our motion -> Shield's, first one the pack has (field_00 = standing about: Pokémon Camp's calm kw01_wait01 when the
# species has one, not the crouched battle stance)
# (273 of our 488 species have kw01_wait01; the rest have only the battle idle, in Shield and in Let's Go alike (Let's Go's
# kw01_wait01 / fi01_wait01 for those species are the battle idle byte for byte), so field_00 eases it: see CALM)
MOTIONS = {'battle_00': ['ba10_waitA01'], 'field_00': ['kw01_wait01', 'fi01_wait02', 'ba10_waitA01'],
           'field_02': ['fi20_walk01'], 'field_03': ['fi21_run01'], 'happy': ['kw32_happyA01', 'kw32_happyB01']}
SKIP_ROOT_MOTION = 1        # bones 0 (the model's root) and 1 (Origin) keep their rest translation
MAX_TEX = 1024
PIVOT = 0.0
BLINK = (3, 1)               # eye01 cells for half shut / shut (cell 0 = open; checked on Pikachu and Eevee renders)
CM = 0.01                   # the files are in centimetres; positions, bone and animation translations are scaled


def vec3(t, i, d):
    return struct.unpack_from('<3f', t.b, t.pos + t.off(i)) if t.has(i) else d


DOUBLE = True
FLIP = False


def flip(f):
    """Triangle winding: GF's front faces wind the other way from glTF's."""
    if not FLIP:
        return f
    t = f[:len(f) // 3 * 3].reshape(-1, 3)
    return np.ascontiguousarray(t[:, ::-1].reshape(-1))


_lge = {}
# Species with no calm idle in Shield or Let's Go stand about in their battle stance. For those, field_00 is the battle idle
# eased part of the way back to the rest pose on the body and legs (not the arms: their rest pose is a T-pose), hips raised
# to match: the same breathing motion, less of a crouch.
CALM = 0.65
CALM_BONES = __import__('re').compile(r'^(Waist|Hips|Spine\d*|Neck\d*|[LR](Thigh|Leg|Knee|Foot|Ankle)\w*)$')


def calm_toward(vals, path, bone, f):
    """Move a track's values a fraction f toward the bone's rest value."""
    if path == 'rotation':
        q = mat_quat(euler_q(*vec3(bone, 6, (0, 0, 0))))
        q = np.array(q, np.float32)
        out = []
        for v in vals:
            r = q if np.dot(v, q) >= 0 else -q
            m = v * (1 - f) + r * f
            out.append(m / np.linalg.norm(m))
        return np.array(out, np.float32)
    if path == 'translation':
        rest = np.array(vec3(bone, 7, (0, 0, 0)), np.float32) * CM
        return vals * (1 - f) + rest * f
    return vals


def motion_file(pack, stem, choice):
    """A motion from the Shield pack, or with 'lge:' from Let's Go's pack of the same species (when that ROM is there)."""
    if not choice.startswith('lge:'):
        return find(pack, '%s_%s.gfbanm' % (stem, choice))
    path = os.path.join(os.environ.get('LGE_ROMFS', '/tmp/lge/romfs'), 'bin/archive/pokemon', stem + '.gfpak')
    if path not in _lge:
        _lge[path] = la_gfpak.Pack(path) if os.path.isfile(path) else None
    p = _lge[path]
    return None if p is None else find(p, '%s_%s.gfbanm' % (stem, choice[4:]))


def find(pack, name):
    i = pack.name_hash.get(fnv1a(name))
    return None if i is None else pack.data(i)


def model_files(pack):
    """The pack's GFBMDLs: (normal, shiny)."""
    out = []
    for i in range(len(pack.entries)):
        d = pack.data(i)
        if d[:4] in (b'BNTX', b'BNSH') or len(d) < 64:
            continue
        try:
            r = sv_fb.root(d)
            if r.vlen >= 24 and r.vec_table(8) and r.vec_table(9):
                out.append((any(n.endswith('_rare') for n in r.vec_string(2)), d))
        except Exception:
            pass
    normal = next((d for rare, d in out if not rare), None)
    shiny = next((d for rare, d in out if rare), None)
    return normal, shiny


def textures(pack):
    out = {}
    for i in range(len(pack.entries)):
        d = pack.data(i)
        if d[:4] == b'BNTX':
            try:
                name, img, _ = sv_bntx.read(d)
                if MAX_TEX and max(img.size) > MAX_TEX:
                    f = MAX_TEX / max(img.size)
                    img = img.resize((int(img.width * f), int(img.height * f)), Image.LANCZOS)
                out[name] = img
            except Exception:
                pass
    return out


def col_wrap(m, sampler='Col0Tex'):
    """Wrap modes of a texture's sampler (texture map field 2 = params: 1 = U, 2 = V; 0 repeat, 1 clamp, 2 mirror)."""
    for t in m.vec_table(11):
        if t.string(0) == sampler:
            p = t.table(2)
            if p:
                return p.scalar(1, 'I', 0), p.scalar(2, 'I', 0)
    return 0, 0


def mirrored(img, mu, mv):
    """Godot has no mirrored-repeat for 3D: bake one mirrored period into a double-size image."""
    if mu:
        w, h = img.size
        n = Image.new(img.mode, (w * 2, h)); n.paste(img, (0, 0)); n.paste(img.transpose(Image.FLIP_LEFT_RIGHT), (w, 0))
        img = n
    if mv:
        w, h = img.size
        n = Image.new(img.mode, (w, h * 2)); n.paste(img, (0, 0)); n.paste(img.transpose(Image.FLIP_TOP_BOTTOM), (0, h))
        img = n
    return img


def to_godot(uv, mu, mv, pivot=PIVOT):
    """GF samples at uv * scale + translate (pivot 0), with V running up the image. The glTF UVs are already flipped
    (v' = 1 - v), so for Godot (uv' * scale + offset): offset_u = pivot (1 - scale) + translate_u and
    offset_v = 1 - scale_v - (pivot (1 - scale_v) + translate_v). A mirrored axis uses the doubled image: halve."""
    su, sv, tu, tv = uv
    ou = pivot * (1 - su) + tu
    tv2 = pivot * (1 - sv) + tv
    ov = 1.0 - sv - tv2
    if mu:
        su, ou = su / 2, ou / 2
    if mv:          # doubled image: GF's v in [0, 2) maps to image rows top-down after the flip
        sv, ov = sv / 2, (2.0 - sv - tv2) / 2
    return [su, sv, ou, ov]


def mat_floats(m):
    return {f.string(0): f.scalar(1, 'f', 0.0) for f in m.vec_table(13)}


def uv_of(fl):
    """[scale u, scale v, translate u, translate v]; the translate includes the material's ColorBaseU / V (the eyes'
    -0.5 puts both eyes on the same atlas column, one through the mirror)."""
    return [fl.get('ColorUVScaleU', 1.0), fl.get('ColorUVScaleV', 1.0),
            fl.get('ColorUVTranslateU', 0.0) + fl.get('ColorBaseU', 0.0),
            fl.get('ColorUVTranslateV', 0.0) + fl.get('ColorBaseV', 0.0)]


def track_values(s, frames):
    """A float track (union type 1 fixed, 2 per frame, 3 / 4 keyed by u16 / u8 frame) sampled at every frame."""
    typ, v = s.scalar(1, 'B'), s.table(2)
    if v is None:
        return None
    if typ == 1:
        return [v.scalar(0, 'f', 0.0)] * (frames + 1)
    if typ == 2:
        vals = v.vec_scalar(0, 'f')
        return [vals[min(k, len(vals) - 1)] for k in range(frames + 1)] if vals else None
    if typ in (3, 4):
        keys = v.vec_scalar(0, 'H' if typ == 3 else 'B')
        vals = v.vec_scalar(1, 'f')
        if not keys or not vals:
            return None
        return list(np.interp(np.arange(frames + 1), keys, vals[:len(keys)]))
    return None


def material_uv(anim, frames, base, bases=None):
    """{material: [[su, sv, tu, tv] per frame]} for materials whose colour UV moves in this animation."""
    r = sv_fb.root(anim)
    mt = r.table(2)
    out = {}
    if mt is None:
        return out
    for t in mt.vec_table(0):
        name = t.string(0)
        ch = {}
        for s in t.vec_table(2):
            n = s.string(0)
            if n in ('ColorUVScaleU', 'ColorUVScaleV', 'ColorUVTranslateU', 'ColorUVTranslateV'):
                ch[n] = track_values(s, frames)
        if not any(v and len(set(round(x, 5) for x in v)) > 1 for v in ch.values()):
            continue
        b = base.get(name, [1, 1, 0, 0])
        add = (bases or {}).get(name, (0.0, 0.0))
        keys = ['ColorUVScaleU', 'ColorUVScaleV', 'ColorUVTranslateU', 'ColorUVTranslateV']
        plus = [0.0, 0.0, add[0], add[1]]
        out[name] = [[float(ch[k][f]) + plus[i] if ch.get(k) else b[i] for i, k in enumerate(keys)]
                     for f in range(frames + 1)]
    return out


def mat_colors(m):
    """Material field 14: named colours {name, inline struct of floats} (Col0SkinColor, Col0PrimaryColor, ...)."""
    out = {}
    for c in m.vec_table(14):
        o = c.off(1)
        if o:
            out[c.string(0)] = struct.unpack_from('<3f', c.b, c.pos + o)
    return out


def color_change(img, msk, colors):
    """Shield's Col0ColorChange: the mask's R / G / B mark where the skin / primary / secondary colour tints the
    colour texture (multiplied; the colours are linear, the texture sRGB). Baked into the image."""
    a = np.asarray(img.convert('RGBA'), np.float32) / 255.0
    k = np.asarray(msk.convert('RGBA').resize(img.size), np.float32) / 255.0
    rgb = a[..., :3]
    for ch, name in enumerate(('Col0SkinColor', 'Col0PrimaryColor', 'Col0SecondaryColor')):
        c = np.array(colors.get(name, (1, 1, 1)), np.float32) ** (1 / 2.2)
        rgb = rgb * (1 - k[..., ch:ch + 1]) + rgb * c * k[..., ch:ch + 1]
    a[..., :3] = rgb
    return Image.fromarray(np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8), 'RGBA')


def lge_chara_albedo(m, maps, texs, src):
    """Let's Go characters (CharaDefaultShader / CharaEyeShader). CharaEyeShader: the eye texture (L0: skin, brows, lids;
    an atlas of open / half / closed rows) has HOLES (alpha 0) where the eyes are, and the iris sheet (L1ColTex: eye whites
    with the irises) shows through them, sampled at the eye's UV x (L1ScaleU, L1ScaleV) (2 x 4 on the hero), repeating,
    mirrored on a mirror-wrapped axis. Baked as L0 over the tiled L1, opaque. (Before 12 Dec 2026 L1 was multiplied over L0:
    black eyes.) Townsfolk use the blank chara_d_alpha as L1: their eyes are painted in L0, nothing to do.
    AmbientTex is not used: its G channel is a mask of the nose / ears / hands, not occlusion."""
    from PIL import Image
    src = src.convert('RGBA')
    l1 = texs.get(maps.get('L1ColTex'))
    if (m.string(1) or '') == 'CharaEyeShader' and l1 is not None and maps.get('L1ColTex') != 'chara_d_alpha':
        fl = mat_floats(m)
        su, sv = max(1, int(round(fl.get('L1ScaleU', 1.0)))), max(1, int(round(fl.get('L1ScaleV', 1.0))))
        mu, mv = (x == 2 for x in col_wrap(m, 'L1ColTex'))
        cell = l1.convert('RGBA').resize((src.width // su, src.height // sv), Image.LANCZOS)
        white = Image.new('RGBA', cell.size, (255, 255, 255, 255))
        cell = Image.alpha_composite(white, cell)
        under = Image.new('RGBA', src.size, (255, 255, 255, 255))
        for i in range(su):
            for k in range(sv):
                c = cell
                if mu and i % 2:
                    c = c.transpose(Image.FLIP_LEFT_RIGHT)
                if mv and k % 2:
                    c = c.transpose(Image.FLIP_TOP_BOTTOM)
                under.paste(c, (i * cell.width, k * cell.height))
        src = Image.alpha_composite(under, src)
    return src


def convert(pack_path, out_glb, shiny=False, pack=None, stem=None, motions=None, bake_uv=False, tint=None):
    """pack / stem / motions: another pack layout (swsh_trainers.py: model + animation packs merged, motions named
    fi0001_wait01_loop...). bake_uv: put each material's static UV cell on the material (KHR_texture_transform), for
    models loaded as plain glTF (townsfolk through SvAssets) rather than through PokemonModel's sidecar."""
    pack = pack or la_gfpak.Pack(pack_path)
    stem = stem or os.path.basename(pack_path)[:-6]          # pm0025_00 / pm0891_00_00
    pm = '_'.join(stem.split('_')[:2])
    normal, rare = model_files(pack)
    data = rare if shiny and rare else normal
    if data is None:
        return False
    r = sv_fb.root(data)
    tex_names, mats, texs = r.vec_string(2), r.vec_table(6), textures(pack)
    g = Glb()
    # skeleton
    bones = r.vec_table(9)
    for b in bones:
        rot = vec3(b, 6, (0, 0, 0))
        g.nodes.append({'name': b.string(0), 'translation': [float(x) * CM for x in vec3(b, 7, (0, 0, 0))],
                        'rotation': [float(x) for x in mat_quat(euler_q(*rot))],
                        'scale': [float(x) for x in vec3(b, 5, (1, 1, 1))]})
    parent = [b.scalar(2, 'i', -1) for b in bones]
    roots = []
    for i, p in enumerate(parent):
        if 0 <= p < len(bones) and p != i:
            g.nodes[p].setdefault('children', []).append(i)
        else:
            roots.append(i)
    local = []
    for n in g.nodes:
        m = np.eye(4)
        m[:3, :3] = euler_q(*vec3(bones[len(local)], 6, (0, 0, 0))) @ np.diag(n['scale'])
        m[:3, 3] = n['translation']
        local.append(m)
    world = [None] * len(bones)

    def w(i):
        if world[i] is None:
            world[i] = local[i] if i in roots else w(parent[i]) @ local[i]
        return world[i]
    skinned = [i for i, b in enumerate(bones) if b.has(4) and b.scalar(4, 'B')]
    # Pokémon number vertex joints over the skinned bones only; trainers (swsh_trainers.py) over every bone (a
    # shortpants vertex uses joint 136 = bone RThighEX, past the 125 skinned ones). A joint past the skinned list = all.
    top = 0
    for m_ in r.vec_table(8):
        v_, _ = read_mesh(m_)
        if 11 in v_:
            top = max(top, int(np.rint(v_[11][:, :4] * 255).max()))
    if top >= len(skinned):
        skinned = list(range(len(bones)))
    ibm = np.array([np.linalg.inv(w(i)).T.reshape(-1) for i in skinned], np.float32)
    # materials
    mat_index = {}
    layers = {}

    def material(mi):
        if mi in mat_index:
            return mat_index[mi]
        m = mats[mi]
        gm = {'name': m.string(0), 'pbrMetallicRoughness': {'metallicFactor': 0.0, 'roughnessFactor': 0.8},
              'doubleSided': DOUBLE}
        shader = m.string(1) or ''
        if 'Fire' in shader:                    # PokeFireCore / FireMask shaders draw flames procedurally: a glow here
            core = 'Core' in shader
            gm['pbrMetallicRoughness']['baseColorFactor'] = [1.0, 0.75, 0.2, 1.0] if core else [1.0, 0.4, 0.05, 0.55]
            gm['emissiveFactor'] = [1.0, 0.6, 0.15] if core else [0.9, 0.3, 0.05]
            if not core:
                gm['alphaMode'] = 'BLEND'
            g.mats.append(gm)
            mat_index[mi] = len(g.mats) - 1
            return mat_index[mi]
        maps = {t.string(0): tex_names[t.scalar(1, 'I')] for t in m.vec_table(11) if t.scalar(1, 'I') < len(tex_names)}
        col = maps.get('Col0Tex') or maps.get('L0ColTex')         # Let's Go characters: L0ColTex
        switches = {sw.string(0): sw.scalar(1, 'B') for sw in m.vec_table(12)}
        lay = maps.get('LyCol0Tex') if switches.get('Layer1Enable') else None
        if col in texs:
            mu, mv = (x == 2 for x in col_wrap(m, 'Col0Tex' if 'Col0Tex' in maps else 'L0ColTex'))
            src = texs[col]
            if 'L0ColTex' in maps:
                src = lge_chara_albedo(m, maps, texs, src)
                # Let's Go's own per-material toon colours (linear), for the app's character shader (PkMaterial.chara)
                lc = mat_colors(m)
                gm['extras'] = {'lge': {k: [round(float(x), 4) for x in lc[k]]
                                        for k in ('ShadowColor', 'DeepShadowColor', 'RimColor', 'RimColorShadow') if k in lc}}
            key = '%s_%d%d' % (col, mu, mv)
            if 'L0ColTex' in maps and (m.string(1) or '') == 'CharaEyeShader' and maps.get('L1ColTex') in texs:
                key += '_eye'     # the eyes' baked copy: the face's skin shares this atlas and must keep the plain one
            msk = maps.get('Col0ColChangeTex')
            if switches.get('UseCol0ColorChange') and msk in texs:     # trainers / townsfolk: tints baked in
                cols = mat_colors(m)
                if tint and 'eye' not in m.string(0).lower():      # townsfolk looks (swsh_trainers.tints)
                    hair = 'hair' in m.string(0).lower()
                    pick = {'Col0SkinColor': tint.get('skin'),
                            'Col0PrimaryColor': tint.get('hair') if hair else tint.get('cloth1'),
                            'Col0SecondaryColor': tint.get('hair') if hair else tint.get('cloth2')}
                    cols.update({k: v for k, v in pick.items() if v is not None})
                src = color_change(src, texs[msk], cols)
                key += '_%08x' % (hash(tuple(sorted(cols.items()))) & 0xffffffff)
            img = mirrored(src, mu, mv)
            gm['pbrMetallicRoughness']['baseColorTexture'] = {'index': g.texture(key, img)}
            sdw = maps.get('ColSdw0Tex')
            if shader == 'CharaBuddyShader' and sdw in texs:
                # Let's Go's partners (Pikachu / Eevee on your head): the shadow side shows its own colour texture
                # (ColSdw0Tex: Eevee's fur is brown there, its lit texture a light tan), switched by the light table
                # (LightTblTex row 0: red / green / blue = shadow / mid / highlight weights across N.L). The shadow texture rides in the emissive slot
                # (factor 0: no glow) and the table's red ramp in extras; PkMaterial.chara reads both.
                gm['emissiveTexture'] = {'index': g.texture('%s_%d%d' % (sdw, mu, mv), mirrored(texs[sdw], mu, mv))}
                gm['emissiveFactor'] = [0.0, 0.0, 0.0]
                ex = gm.setdefault('extras', {}).setdefault('lge', {})
                ex['sdw'] = True
                lt = texs.get(maps.get('LightTblTex'))
                if lt is not None:
                    row = lt.convert('RGBA')
                    # lit weight per N.L step: the table's blue band (highlight) + half its green band (mid tones);
                    # red = the shadow texture. Halving the mid band is OURS (the BNSH code isn't decoded): with the mid
                    # band lit, Eevee stayed the tan of its lit texture, not the brown it is in Let's Go.
                    px = [row.getpixel((int(i * (row.size[0] - 1) / 31), 0)) for i in range(32)]
                    ex['lt'] = [round(min(1.0, (c[2] + 0.5 * c[1]) / 255.0), 3) for c in px]
            if lay in texs:
                lu, lv = (x == 2 for x in col_wrap(m, 'LyCol0Tex'))
                fl = mat_floats(m)
                layers[m.string(0)] = {
                    'image': g.image('%s_%d%d' % (lay, lu, lv), mirrored(texs[lay], lu, lv)),
                    'uv': to_godot([fl.get('Layer1UVScaleU', 1.0), fl.get('Layer1UVScaleV', 1.0),
                                    fl.get('Layer1UVTranslateU', 0.0) + fl.get('Layer1BaseU', 0.0),
                                    fl.get('Layer1UVTranslateV', 0.0) + fl.get('Layer1BaseV', 0.0)], lu, lv)}
            elif img.mode == 'RGBA' and img.getextrema()[3][0] < 128:
                gm['alphaMode'] = 'MASK'
        g.mats.append(gm)
        mat_index[mi] = len(g.mats) - 1
        return mat_index[mi]
    # meshes
    meshes = r.vec_table(8)
    mesh_nodes = []
    for grp in r.vec_table(7):
        gb = grp.scalar(0, 'I', 0)
        if grp.has(3) and grp.scalar(3, 'I') == 1 and gb < len(bones) and bones[gb].string(0).endswith('_vis'):
            continue                            # trainers' "_vis" face parts (closed eyes, blush...): shown on cue
        mi = grp.scalar(1, 'I')
        if mi >= len(meshes):
            continue
        v, polys = read_mesh(meshes[mi])
        if 0 not in v:
            continue
        attrs = {'POSITION': g.acc(np.ascontiguousarray(v[0][:, :3] * CM, np.float32), 5126, 'VEC3', minmax=True)}
        if 1 in v:
            nrm = v[1][:, :3].astype(np.float32)
            l = np.linalg.norm(nrm, axis=1, keepdims=True); l[l == 0] = 1
            attrs['NORMAL'] = g.acc(np.ascontiguousarray(nrm / l), 5126, 'VEC3')
        if 3 in v:
            uv = v[3][:, :2].astype(np.float32).copy()
            uv[:, 1] = 1.0 - uv[:, 1]
            attrs['TEXCOORD_0'] = g.acc(np.ascontiguousarray(uv), 5126, 'VEC2')
        skin = 11 in v and 12 in v
        if skin:
            j = np.rint(v[11][:, :4] * 255).astype(np.uint16)
            wt = v[12][:, :4].astype(np.float32)
            s = wt.sum(1, keepdims=True); s[s == 0] = 1
            j[j >= len(skinned)] = 0
            attrs['JOINTS_0'] = g.acc(np.ascontiguousarray(j), 5123, 'VEC4')
            attrs['WEIGHTS_0'] = g.acc(np.ascontiguousarray(wt / s), 5126, 'VEC4')
        prims = [{'attributes': attrs, 'indices': g.acc(flip(f), 5125, 'SCALAR', 34963), 'material': material(m)}
                 for m, f in polys if len(f)]
        names = sorted({mats[m].string(0) for m, _ in polys if m < len(mats)})
        g.meshes.append({'name': '_'.join(names) or 'mesh%d' % mi, 'primitives': prims})
        node = {'name': g.meshes[-1]['name'], 'mesh': len(g.meshes) - 1}
        if skin:
            node['skin'] = 0
        g.nodes.append(node)
        mesh_nodes.append(len(g.nodes) - 1)
    g.skins = [{'joints': skinned, 'inverseBindMatrices': g.acc(ibm.reshape(-1, 16), 5126, 'MAT4', target=None),
                'skeleton': roots[0]}]
    # animations + sidecar
    base_uv = {m.string(0): uv_of(mat_floats(m)) for m in mats}
    wraps = {m.string(0): tuple(x == 2 for x in col_wrap(m, 'L0ColTex' if any(t.string(0) == 'L0ColTex' for t in
                                                                           m.vec_table(11)) else 'Col0Tex')) for m in mats}
    bases = {m.string(0): (mat_floats(m).get('ColorBaseU', 0.0), mat_floats(m).get('ColorBaseV', 0.0)) for m in mats}

    def godot(table):
        return {k: [to_godot(f, *wraps.get(k, (False, False))) for f in v] for k, v in table.items()}
    side = {'materials': {k: to_godot(v, *wraps[k]) for k, v in base_uv.items()}, 'motions': {}, 'source': 'swsh',
            'layers': layers}
    g.animations = []
    by_name = {b.string(0): i for i, b in enumerate(bones)}
    if bake_uv:
        for gm in g.mats:
            t = gm.get('pbrMetallicRoughness', {}).get('baseColorTexture')
            uv = base_uv.get(gm['name'])
            mirror = any(wraps.get(gm['name'], (False, False)))
            # a mirror-wrapped texture is baked at double size: its UVs must be halved even with no UV offsets of its own
            # (Let's Go's character skin: without this the face sampled a squeezed, shifted atlas: owner's 12 Dec shots)
            if t is not None and uv and (uv != [1.0, 1.0, 0.0, 0.0] or mirror):
                su, sv, ou, ov = to_godot(uv, *wraps.get(gm['name'], (False, False)))
                t['extensions'] = {'KHR_texture_transform': {'offset': [ou, ov], 'scale': [su, sv]}}
                g.ext_used = ['KHR_texture_transform']
    for ours, choices in (motions or MOTIONS).items():
        if isinstance(choices, dict):          # a ready-made motion (another game's, retargeted: lge_ride.retarget_to_lge)
            d, used, a = None, choices.get('source', 'retargeted'), choices
        else:
            d, used = next(((x, c) for x, c in ((motion_file(pack, stem, c), c) for c in choices)
                            if x is not None), (None, None))
            if d is None:
                continue
            a = sv_anim.read(d)
        side.setdefault('motion_src', {})[ours] = used
        calm = ours == 'field_00' and used == 'ba10_waitA01'     # no calm idle anywhere: ease the battle stance
        fps = float(a['fps'])
        chans, samps = [], []
        for bone, tr in a['tracks'].items():
            nid = by_name.get(bone)
            if nid is None:
                continue
            for prop, path in (('pos', 'translation'), ('rot', 'rotation')) + ((('scale', 'scale'),) if not os.environ.get('NOSCALE') else ()):
                t = tr[prop]
                if not t or (path == 'translation' and nid <= SKIP_ROOT_MOTION):
                    continue
                times = np.array(t['times'], np.float32) / fps
                vals = np.array(t['values'], np.float32)
                if path == 'translation':
                    vals = vals * CM
                if len(times) == 1:
                    times = np.array([0, max(a['frames'], 1) / fps], np.float32)
                    vals = np.repeat(vals, 2, axis=0)
                if calm and CALM_BONES.search(bone):
                    vals = calm_toward(vals, path, bones[nid], CALM)
                if path == 'rotation':
                    for k in range(1, len(vals)):
                        if np.dot(vals[k], vals[k - 1]) < 0:
                            vals[k] = -vals[k]
                samps.append({'input': g.acc(times.reshape(-1), 5126, 'SCALAR', target=None, minmax=True),
                              'output': g.acc(vals, 5126, 'VEC4' if path == 'rotation' else 'VEC3', target=None),
                              'interpolation': 'LINEAR'})
                chans.append({'sampler': len(samps) - 1, 'target': {'node': nid, 'path': path}})
        g.animations.append({'name': ours, 'channels': chans, 'samplers': samps})
        side['motions'][ours] = {'frames': a['frames'], 'fps': fps, 'loop': ours not in ('happy', 'roll'),
                                 'uv': godot(material_uv(d, a['frames'], base_uv, bases)) if d is not None else {},
                                 'vis': {}}
    eye = find(pack, '%s_eye01.gfbanm' % stem)
    if eye is not None:
        # eye01 is a table, not a clip: 8 cells of 20 frames each. Cells 4..7 use one atlas column for both eyes (the
        # pair the game shows normally): 4 open, 5 half shut, 6 shut. Rest = cell 4; a blink = 5, 6, 5.
        info = sv_fb.root(eye).table(0)
        frames = info.scalar(1, 'I')
        uv = godot(material_uv(eye, frames, base_uv, bases))
        cell = lambda k: {m: v[min(k * 20, len(v) - 1)] for m, v in uv.items()}
        if uv and frames >= 120:
            side['blink'] = {'open': cell(0), 'steps': [cell(BLINK[0]), cell(BLINK[1]), cell(BLINK[0])], 'step_time': 0.05}
    g.scene_roots = roots + mesh_nodes
    g.write(out_glb)
    json.dump(side, open(out_glb[:-4] + '.json', 'w'), separators=(',', ':'))
    return True


def packs(romfs):
    d = os.path.join(romfs, 'bin/archive/pokemon')
    out = {}
    for f in sorted(os.listdir(d)):
        p = f[:-6].split('_')
        if not f.endswith('.gfpak') or not p[0].startswith('pm') or len(p) < 2:
            continue
        dex, form = int(p[0][2:]), int(p[1])
        if 1 <= dex <= 809 and form == 0:
            out.setdefault(dex, os.path.join(d, f))
    return out


def main():
    romfs, out = sys.argv[1], sys.argv[2]
    want = [int(x) for x in sys.argv[3:]]
    os.makedirs(out, exist_ok=True)
    ok = []
    for dex, path in packs(romfs).items():
        if want and dex not in want:
            continue
        for shiny in (False, True):
            name = '%03d_0%s.glb' % (dex, 's' if shiny else '')
            # Let's Go's mounts carry their own riding motions (ri<dex>_wait01_loop / walk01_loop, played under the hero's
            # matching ri motion); Shield's packs have none, so this adds nothing there
            mo = dict(MOTIONS, ride_00=['ri%04d_wait01_loop' % dex], ride_02=['ri%04d_walk01_loop' % dex])
            try:
                if convert(path, os.path.join(out, name), shiny, motions=mo):
                    ok.append(name)
            except Exception as e:
                print(dex, shiny, 'failed:', e)
    print(len(ok), 'models ->', out)


if __name__ == '__main__':
    main()
