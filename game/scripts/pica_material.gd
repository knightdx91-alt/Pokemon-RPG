class_name PicaMaterial
extends RefCounted
## The 3DS's own colour mixing for an Ultra Moon material, rebuilt as a Godot shader. tools/usum_models.py exports
## each material's PICA fragment state into the sidecar JSON (`pica`): the six TexEnv combiner stages and their
## buffer, the constant colours each stage reads (GF's constant assignment), the material colours, up to three
## texture units (UV set, transform, wrap, sphere mapping), the bump unit, the reflection LUTs (R / G / B, with their
## input, scale and absolute flag), alpha test, blending and culling. This writes the same maths the PICA does,
## following SPICA's FragmentShaderGenerator (The Unlicense) and Citra's TexEnv rules:
##   sources 0 vertex colour, 1 fragment primary, 2 fragment secondary, 3-5 textures 0-2, 13 buffer, 14 constant,
##   15 previous; the buffer stage i reads is stage i-1's output when that stage updates it, else what stage i-1 read;
##   lighting is one light at the camera (SPICA's viewer default: ambient 0.1, diffuse 0.9, specular 0.8 / 0.4,
##   two-sided diffuse), with GF's IsLUTReflectionEnabled (secondary = specular1 x reflection LUTs R/G/B).
## All maths happens on the raw texture bytes (3DS colour space); the result is converted for Godot's linear output.

static var _shaders: Dictionary = {}     # shader code -> Shader

const LIGHT_AMB := 0.1
const LIGHT_DIF := 0.9
const LIGHT_SPEC0 := 0.8
const LIGHT_SPEC1 := 0.4

static func _c(a: Array) -> Color:
	return Color(a[0] / 255.0, a[1] / 255.0, a[2] / 255.0, a[3] / 255.0)

static func _src(n: int, comp: String) -> String:
	match n:
		0: return "vcol" + comp
		1: return "fpri" + comp
		2: return "fsec" + comp
		3: return "t0" + comp
		4: return "t1" + comp
		5: return "t2" + comp
		13: return "buf" + comp
		14: return "k" + comp
		_: return "prev" + comp

static func _color_arg(src: int, op: int, stage: int) -> String:
	var base := _src(src, "")
	if src == 14:
		base = "k%d" % stage
	var e := ""
	match op & ~1:
		0: e = base + ".rgb"
		2: e = "vec3(" + base + ".a)"
		4: e = "vec3(" + base + ".r)"
		8: e = "vec3(" + base + ".g)"
		12: e = "vec3(" + base + ".b)"
		_: e = base + ".rgb"
	return "(vec3(1.0) - " + e + ")" if op & 1 else e

static func _alpha_arg(src: int, op: int, stage: int) -> String:
	var base := _src(src, "")
	if src == 14:
		base = "k%d" % stage
	var ch: String = ["a", "r", "g", "b"][(op >> 1) & 3]
	var e: String = base + "." + ch
	return "(1.0 - " + e + ")" if op & 1 else e

static func _combine(mode: int, a: Array, one: String, zero: String) -> String:
	match mode:
		0: return a[0]
		1: return "%s * %s" % [a[0], a[1]]
		2: return "min(%s + %s, %s)" % [a[0], a[1], one]
		3: return "clamp(%s + %s - 0.5 * %s, %s, %s)" % [a[0], a[1], one, zero, one]
		4: return "mix(%s, %s, %s)" % [a[1], a[0], a[2]]
		5: return "max(%s - %s, %s)" % [a[0], a[1], zero]
		6, 7: return "%s * clamp(4.0 * dot(%s - 0.5, %s - 0.5), 0.0, 1.0)" % [one, a[0], a[1]]
		8: return "min(%s * %s + %s, %s)" % [a[0], a[1], a[2], one]
		9: return "min(%s + %s, %s) * %s" % [a[0], a[1], one, a[2]]
	return a[0]

static func _code(p: Dictionary) -> String:
	var units: Array = p.units
	var luts: Array = p.luts
	var bump := int(p.bump)
	var atest := int(p.atest)
	var blend: bool = p.blend or p.get("blend_add", false)
	var cull: int = int(p.cull)
	# Every material is drawn in Godot's transparent pass so GF's draw order (layer, then priority) holds; depth
	# writes follow GPUREG_DEPTH_COLOR_MASK (blended layers usually don't write depth).
	var depth := int(p.get("depth", 0x1f71))
	var modes := ["unshaded", "depth_draw_always" if depth & 0x1000 else "depth_draw_never"]
	if p.get("blend_add", false):
		modes.append("blend_add")
	if not depth & 1:
		modes.append("depth_test_disabled")
	modes.append(["cull_disabled", "cull_front", "cull_back", "cull_back"][cull & 3])
	var s := "shader_type spatial;\nrender_mode " + ", ".join(modes) + ";\n"
	var sten := int(p.get("stencil", 0))
	if sten & 1:
		# GPUREG_STENCIL_TEST func + ref; GPUREG_STENCIL_OP pass = replace -> write the reference value.
		var cmp: String = ["compare_never", "compare_always", "compare_equal", "compare_not_equal", "compare_less",
			"compare_less_or_equal", "compare_greater", "compare_greater_or_equal"][(sten >> 4) & 7]
		var flags := []
		if (sten >> 4) & 7 != 1:
			flags.append("read")
		if (int(p.get("stencil_op", 0)) >> 8) & 7 == 2 and (sten >> 8) & 255:
			flags.append("write")
		if not flags.is_empty():
			s += "stencil_mode %s, %s, %d;\n" % [", ".join(flags), cmp, (sten >> 16) & 255]
	for i in 3:
		var u = units[i] if i < units.size() else null
		if u == null:
			continue
		var rep := "repeat_disable" if u.clamp[0] and u.clamp[1] else "repeat_enable"
		# map units carry the sampler's filter (TEXUNIT_PARAM); field maps are nearest, no mipmaps
		var filt := "filter_linear_mipmap" if u.get("linear", true) else "filter_nearest"
		s += "uniform sampler2D tex%d : %s, %s;\nuniform vec4 xf%d = vec4(1.0, 1.0, 0.0, 0.0);\n" % [i, filt, rep, i]
	for i in 3:
		if luts[i].h != null:
			s += "uniform sampler2D lut%d : filter_linear, repeat_disable;\n" % i
	for i in 6:
		s += "uniform vec4 k%d;\n" % i
	s += "uniform vec4 bufc;\nuniform vec4 emission;\nuniform vec4 ambient;\nuniform vec4 diffuse;\n"
	s += "uniform vec4 spec0;\nuniform vec4 spec1;\nuniform vec2 uv_scale = vec2(1.0);\nuniform vec2 uv_offset = vec2(0.0);\n"
	s += "varying vec4 vc;\nvarying vec3 rest_n;\nvarying vec3 cur_n;\n"
	s += "void vertex() { vc = COLOR; rest_n = CUSTOM0.xyz; cur_n = NORMAL; }\n"
	s += "void fragment() {\n"
	s += "\tvec4 vcol = vc;\n\tvec3 N = normalize(NORMAL);\n\tvec3 V = normalize(-VERTEX);\n"
	# texture coordinates
	for i in 3:
		var u = units[i] if i < units.size() else null
		if u == null:
			continue
		var uvn := "UV2" if int(u.uv) == 1 else "UV"
		if int(u.uv) == 2 and p.get("vcol", "") == "raw":
			uvn = "rest_n.xy"     # field maps: the third UV set arrives in CUSTOM0 (Pokemon use CUSTOM0 for rest normals)
		var tc := uvn
		if u.env:
			tc = "(NORMAL.xy * vec2(0.5, -0.5) + 0.5)"
		if i == 0:    # unit 0's transform is animated (sidecar UV tracks) through uv_scale / uv_offset
			s += "\tvec2 uv0 = %s * uv_scale + uv_offset;\n" % tc
		else:
			s += "\tvec2 uv%d = %s * xf%d.xy + xf%d.zw;\n" % [i, tc, i, i]
	for i in 3:
		var u = units[i] if i < units.size() else null
		if u == null:
			s += "\tvec4 t%d = vec4(0.0, 0.0, 0.0, 1.0);\n" % i
		else:
			s += "\tvec4 t%d = texture(tex%d, uv%d);\n" % [i, i, i]
	if bump >= 0 and bump < 3 and bump < units.size() and units[bump] != null:
		# GF's bump ("Nor") textures hold MODEL-space normals (checked: they match the mesh's own normals at
		# 0.9-0.99), with flat grey (no data) between islands. Rotate the texel by however far skinning turned this
		# vertex's normal (rest normal in CUSTOM0, added by PokemonModel), then into view space; grey texels keep the
		# mesh normal.
		s += "\tvec3 bn = t%d.rgb * 2.0 - 1.0;\n" % bump
		s += "\tfloat bl = length(bn);\n"
		s += "\tif (bl > 0.3 && length(rest_n) > 0.5) {\n"
		s += "\t\tvec3 a = normalize(rest_n); vec3 b = normalize(cur_n);\n"
		s += "\t\tvec4 q = vec4(cross(a, b), 1.0 + dot(a, b));\n"
		s += "\t\tq = q.w < 1e-4 ? vec4(0.0, 0.0, 0.0, 1.0) : normalize(q);\n"
		s += "\t\tvec3 v = bn / bl; v = v + 2.0 * cross(q.xyz, cross(q.xyz, v) + q.w * v);\n"
		s += "\t\tvec3 nb = normalize((VIEW_MATRIX * MODEL_MATRIX * vec4(v, 0.0)).xyz);\n"
		s += "\t\tN = normalize(mix(N, nb, smoothstep(0.3, 0.8, bl)));\n\t}\n"
	# lighting: one light at the eye (L = V, so H = V too)
	s += "\tfloat ndv = dot(N, V);\n\tfloat dif = abs(ndv);\n"
	if p.get("vcol", "") == "raw":
		# field maps: the scene's light comes from above and in front (the camera's side, +Z). The ground pieces carry a
		# fixed up-normal, so they get full light either way; this only matters for placed models with real normals
		# (doors, windows), which face the camera. The game's scene light values aren't in the map files: chosen so
		# up-facing surfaces stay at full light (0.5 + 0.7 * 0.86 > 1) and front faces at ~0.7.
		s += "\tdif = clamp(dot(N, normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.6, 0.0)).xyz)), 0.0, 1.0);\n"
		s += "\tvec4 fpri = vec4(clamp(emission.rgb + ambient.rgb * 0.5 + diffuse.rgb * 0.7 * dif, 0.0, 1.0), diffuse.a);\n"
	else:
		s += "\tvec4 fpri = vec4(clamp(emission.rgb + ambient.rgb * %f + diffuse.rgb * %f * dif, 0.0, 1.0), diffuse.a);\n" % [LIGHT_AMB, LIGHT_DIF]
	var refl := []
	for i in 3:
		var l: Dictionary = luts[i]
		if l.h == null:
			refl.append("0.0")
			continue
		var inp: String = ["ndv", "1.0", "ndv", "ndv", "ndv", "1.0", "ndv", "ndv"][int(l.in) & 7]
		var x := "clamp(abs(%s), 0.0, 1.0)" % inp if l.abs else "clamp((%s + 1.0) * 0.5, 0.0, 1.0)" % inp
		var sc: float = [1.0, 2.0, 4.0, 8.0, 1.0, 1.0, 0.25, 0.5][int(l.scale) & 7]
		refl.append("texture(lut%d, vec2(%s, 0.5)).r * %f" % [i, x, sc])
	s += "\tvec3 refl = vec3(%s, %s, %s);\n" % refl
	# Two inputs come from Game Freak's engine and aren't in the files; both were fitted to the real game's renders
	# (pokemondb USUM model images of Pyukumuku, Lapras, Eevee, Pikachu, Mimikyu; main-colour error ~10 of 255):
	# - specular1 (GF's bytes are flags): the reflection LUTs at full strength for R (edge mask) and B (facing ramp),
	#   half for G (the sheen; full made everything ~15% too bright);
	# - the combiners' "primary colour" alpha (GF's vertex shader output): 0. Raw vertex alpha turned Lapras white,
	#   and a rim light from it gave Pyukumuku's spikes a glow the game doesn't have.
	s += "\tvec4 fsec = vec4(clamp(refl * vec3(1.0, 0.5, 1.0), 0.0, 1.0), 1.0);\n"
	if p.get("vcol", "") != "raw":
		s += "\tvcol.a = 0.0;\n"      # Pokémon: GF's vertex-shader alpha (see above); field maps keep their vertex colours
	# combiner stages
	s += "\tvec4 buf = bufc;\n\tvec4 prev = vcol;\n\tvec4 nbuf = bufc;\n"
	var stages: Array = p.stages
	for i in 6:
		var st: Dictionary = stages[i]
		var ca := []
		var aa := []
		for j in 3:
			ca.append(_color_arg(int(st.sc[j]), int(st.oc[j]), i))
			aa.append(_alpha_arg(int(st.sa[j]), int(st.oa[j]), i))
		var cs := float(1 << int(st.xc))
		var as_ := float(1 << int(st.xa))
		var cexp := _combine(int(st.cc), ca, "vec3(1.0)", "vec3(0.0)")
		var aexp := _combine(int(st.ca), aa, "1.0", "0.0")
		if int(st.cc) == 7:
			aexp = "clamp(4.0 * dot(%s - 0.5, %s - 0.5), 0.0, 1.0)" % [ca[0], ca[1]]
		s += "\t{ vec3 c = clamp((%s) * %f, 0.0, 1.0);\n\t  float a = clamp((%s) * %f, 0.0, 1.0);\n" % [cexp, cs, aexp, as_]
		# Citra's order: the stage reads the buffer, THEN the buffer takes the pending value, THEN (if this stage's update
		# bit is set; stored on the next stage as "uc"/"ua") the pending value becomes this stage's output. So a stage's
		# output reaches the buffer read two stages later (until Dec 2026 this ran a stage early: Melemele's grass
		# material read its own mask instead of the grass, and drew black).
		s += "\t  buf = nbuf;\n"
		var upd_c: bool = i + 1 < 5 and stages[i + 1].get("uc", false)
		var upd_a: bool = i + 1 < 5 and stages[i + 1].get("ua", false)
		if upd_c:
			s += "\t  nbuf.rgb = c;\n"
		if upd_a:
			s += "\t  nbuf.a = a;\n"
		s += "\t  prev = vec4(c, a); }\n"
	if atest & 1:
		var fn := (atest >> 4) & 7
		var ref := float((atest >> 8) & 255) / 255.0
		var ops := ["false", "true", "prev.a == %f", "prev.a != %f", "prev.a < %f", "prev.a <= %f", "prev.a > %f", "prev.a >= %f"]
		var cond: String = ops[fn] if fn < 2 else ops[fn] % ref
		s += "\tif (!(%s)) discard;\n" % cond
	s += "\tALBEDO = prev.rgb;\n"
	s += "\tALPHA = %s;\n" % ("prev.a" if blend else "1.0")
	s += "}\n"
	return s

static func _lut_texture(table: Array, absolute: bool) -> ImageTexture:
	# PICA LUT index: signed input uses two's complement layout (0..127 = 0..1, 128..255 = -1..0); laid out here so
	# the shader can sample at (x + 1) / 2. Absolute input: 256 entries over 0..1.
	var img := Image.create(256, 1, false, Image.FORMAT_RF)
	for i in 256:
		var v := 0.0
		if absolute:
			v = table[i]
		else:
			var x := i / 127.5 - 1.0
			var idx := int(round(x * 127.0)) if x >= 0.0 else 256 + int(round(x * 128.0))
			v = table[clampi(idx, 0, 255)]
		img.set_pixel(i, 0, Color(v, 0, 0))
	return ImageTexture.create_from_image(img)

## A ShaderMaterial for one material. `images` = the glTF's images (GLTFState.get_images()), `luts` = sidecar luts.
## `dir`: where units that name a PNG ("file", field maps from tools/oras_map.py) are loaded from.
static func build(p: Dictionary, luts: Dictionary, images: Array, dir := "") -> ShaderMaterial:
	var code := _code(p)
	var sh: Shader = _shaders.get(code)
	if sh == null:
		sh = Shader.new()
		sh.code = code
		_shaders[code] = sh
	var m := ShaderMaterial.new()
	m.shader = sh
	var units: Array = p.units
	for i in 3:
		var u = units[i] if i < units.size() else null
		if u == null:
			continue
		if u.has("file"):
			m.set_shader_parameter("tex%d" % i, load(dir + String(u.file)))
		else:
			var img := int(u.img)
			if img >= 0 and img < images.size():
				m.set_shader_parameter("tex%d" % i, images[img])
		m.set_shader_parameter("xf%d" % i, Vector4(u.xf[0], u.xf[1], u.xf[2], u.xf[3]))
		if i == 0 and u.has("file"):     # no UV animation tracks on maps: unit 0's static transform goes here
			m.set_shader_parameter("uv_scale", Vector2(u.xf[0], u.xf[1]))
			m.set_shader_parameter("uv_offset", Vector2(u.xf[2], u.xf[3]))
	var assign: Array = p.assign
	for i in 6:
		m.set_shader_parameter("k%d" % i, _c(p.consts[int(assign[i]) if i < assign.size() else i]))
	m.set_shader_parameter("bufc", _c(p.buffer))
	for k in ["emission", "ambient", "diffuse", "spec0", "spec1"]:
		var c := _c(p[k])
		if k == "diffuse":
			c.a = 1.0      # SPICA: diffuse alpha is usually 0 on Sun / Moon
		m.set_shader_parameter(k, c)
	for i in 3:
		var l: Dictionary = p.luts[i]
		if l.h != null and luts.has(l.h):
			m.set_shader_parameter("lut%d" % i, _lut_texture(luts[l.h], l.abs))
	m.render_priority = clampi(int(p.get("layer", 0)) * 16 + int(p.get("prio", 0)) - 64, -128, 127)
	return m
