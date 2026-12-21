class_name PkMaterial
extends RefCounted
## Builds the Let's Go field look (shaders/lge_field.gdshader) for one material of tools/lge_field.py's map.json:
## {shader, tex {sampler: texture}, wrap, floats, colors}. Which sampler goes to which slot depends on Let's Go's shader
## family (the material's shader name), as listed below.

const SHADER := preload("res://shaders/lge_field.gdshader")
static var _two_sided: Shader
static var _glow: Shader

## The light cones Let's Go lays over rooms and doorways (bm_comlight*): added on top, faint, unlit.
static func glow() -> Shader:
	if _glow == null:
		_glow = Shader.new()
		_glow.code = SHADER.code.replace("render_mode depth_draw_opaque, cull_back, diffuse_lambert, specular_disabled;",
			"render_mode blend_add, depth_draw_never, cull_disabled, unshaded;")
	return _glow
## The same shader, drawn from both sides (grass and leaf cards are single planes).
static var _soft: Shader

## Lawn edges / grass strips (modes 4, 6): their mask fades them into the ground in Let's Go; cut at 0.5 they showed as
## hard-edged lighter rectangles. Blended by the mask instead, drawn after the ground, no depth write.
static func soft() -> Shader:
	if _soft == null:
		_soft = Shader.new()
		_soft.code = SHADER.code.replace("render_mode depth_draw_opaque, cull_back,", "render_mode depth_draw_never, cull_disabled,") \
			.replace("ALPHA_SCISSOR_THRESHOLD = alpha_cut;", "")
	return _soft

static func two_sided() -> Shader:
	if _two_sided == null:
		_two_sided = Shader.new()
		_two_sided.code = SHADER.code.replace("cull_back", "cull_disabled")
	return _two_sided
const MODES := {
	"FieldDefaultShader": 0, "FieldObjectShader": 0, "FieldObjectShader_Emission": 0, "FieldObjectShader_room": 0,
	"FieldTreeShader01": 0,
	"FieldGroundShader01": 1, "FieldCliffShader01": 2, "FieldRockShader": 2,
	"FieldCliffShader02": 2, "FieldRockShader02": 2,     # Mt. Moon / Seafoam variants (drew magenta before)
	"FieldTreeShader02": 3, "FieldTreeShader04": 3, "FieldTreeShader05": 3,
	"FieldGrassShader01": 4, "FieldGrassShader02": 4, "FieldGrassShader04": 5, "FieldGrassShader05": 6,
	"FieldWindowShader": 7, "FieldWaterShader01": 8, "FieldWaterShader02": 9, "FieldEncGrassShader01": 11,
	"FieldForestShadowShader": 12,
}

static func _first(tex: Dictionary, names: Array) -> String:
	for n in names:
		if tex.has(n):
			return tex[n]
	return ""

static func _col(c: Dictionary, names: Array, d := Vector3.ZERO) -> Vector3:
	for n in names:
		if c.has(n):
			var a: Array = c[n]
			return Vector3(a[0], a[1], a[2])
	return d

static var _edge_cache := {}

## A BlendTex whose border is opaque (Mt. Moon's rockmask03: a crater ring on an opaque sheet) is the inverse of the
## usual edge-strip atlas (detail opaque on clear): drawn as is, its whole square took the other ground texture and
## showed as a grey square on the cave floor. Such masks are read inverted, so their border matches the floor round
## them (OURS: Let's Go's ground shader isn't decoded).
static func _edge_opaque(A: PkAssets, name: String) -> bool:
	if name == "" or not name.begins_with("rockmask"):    # cave rock masks only (an outdoor mask, glassmask01_area02,
		return false                                     # also has an opaque border and is right as it is)
	if not _edge_cache.has(name):
		var t := A.tex(name)
		var img: Image = t.get_image() if t != null else null
		var yes := false
		if img != null and not img.is_empty():
			if img.is_compressed():
				img = img.duplicate()
				img.decompress()
			var w := img.get_width()
			var h := img.get_height()
			var lo := 1.0
			for k in 16:
				var u := int((w - 1) * k / 15.0)
				var v := int((h - 1) * k / 15.0)
				lo = minf(lo, minf(minf(img.get_pixel(u, 0).a, img.get_pixel(u, h - 1).a),
						minf(img.get_pixel(0, v).a, img.get_pixel(w - 1, v).a)))
			yes = lo > 0.97
		_edge_cache[name] = yes
	return _edge_cache[name]

## null = don't draw (shadow-only casters are made by the caller).
static func build(m: Dictionary, A: PkAssets) -> ShaderMaterial:
	var sh := String(m.get("shader", ""))
	if not MODES.has(sh):
		return null
	var mode: int = MODES[sh]
	var tex: Dictionary = m.get("tex", {})
	var fl: Dictionary = m.get("floats", {})
	var co: Dictionary = m.get("colors", {})
	var sm := ShaderMaterial.new()
	sm.shader = SHADER
	sm.set_shader_parameter("mode", mode)
	var set_t := func(slot: String, name: String) -> bool:
		if name == "":
			return false
		var t := A.tex(name)
		if t == null:
			return false
		sm.set_shader_parameter(slot, t)
		return true
	match mode:
		0:
			set_t.call("t0", _first(tex, ["Texture01", "TextureMap01", "Texture"]))
			if sh != "FieldTreeShader01":
				sm.set_shader_parameter("has_t1", set_t.call("t1", _first(tex, ["Texture02", "HighlightMap"])))
		1:
			set_t.call("t0", _first(tex, ["GrassTex01"]))
			set_t.call("t1", _first(tex, ["GrassTex02", "GrassTex01"]))
			set_t.call("t2", _first(tex, ["GroundTex01"]))
			set_t.call("t3", _first(tex, ["GroundTex02", "GroundTex01"]))
			set_t.call("m0", _first(tex, ["BlendTex"]))
			set_t.call("m1", _first(tex, ["GrassBlendTex"]))
			sm.set_shader_parameter("alpha_light", _col(co, ["Alpha_light"], Vector3.ONE))
			sm.set_shader_parameter("blend_invert", _edge_opaque(A, _first(tex, ["BlendTex"])))
		2:
			set_t.call("t0", _first(tex, ["CliffTex01", "Rock_tex"]))
			set_t.call("t1", _first(tex, ["GroundTex01"]))
			sm.set_shader_parameter("has_t2", set_t.call("t2", _first(tex, ["GroundTex02"])))
			set_t.call("m0", _first(tex, ["BorderTex"]))
			set_t.call("m1", _first(tex, ["BlendTex"]))
			sm.set_shader_parameter("m0_uv", 2 if tex.has("CliffTex01") else 0)
		3:
			sm.set_shader_parameter("tree_colour", sh == "FieldTreeShader02")
			set_t.call("t0", _first(tex, ["Texture01"]))
			set_t.call("t1", _first(tex, ["Texture02"]))
			sm.set_shader_parameter("has_t2", set_t.call("t2", _first(tex, ["Texture03"])))
			if co.has("Color01"):
				sm.set_shader_parameter("color_a", _col(co, ["Color01"], Vector3.ONE))
		4, 6:
			set_t.call("t0", _first(tex, ["TextureMap01"]))
			sm.set_shader_parameter("has_t1", set_t.call("t1", _first(tex, ["TextureMap02"])))
			set_t.call("m0", _first(tex, ["green_hikari", "alpha01"]))
			set_t.call("m1", _first(tex, ["green_blend"]))
		5:
			set_t.call("t0", _first(tex, ["Texture01"]))
			sm.set_shader_parameter("has_t1", set_t.call("t1", _first(tex, ["Texture02"])))
		7:
			set_t.call("t0", _first(tex, ["TextureMap01", "Texture01"]))
			sm.set_shader_parameter("color_a", _col(co, ["Color01"], Vector3.ONE))
			sm.set_shader_parameter("color_b", _col(co, ["Color02"], Vector3.ONE))
		8:
			set_t.call("t0", _first(tex, ["WaterNetTex01"]))
			set_t.call("t1", _first(tex, ["WaterNetTex02"]))
			sm.set_shader_parameter("color_a", _col(co, ["Base_Color1"], Vector3(0, 0.19, 0.9)))
			sm.set_shader_parameter("color_b", _col(co, ["Base_Color2"], Vector3(0, 0.29, 1.0)))
			sm.set_shader_parameter("scroll", Vector4(fl.get("tex01_U", 0.0), fl.get("tex01_V", 0.0), fl.get("tex02_U", 0.0), fl.get("tex02_V", 0.0)))
			sm.set_shader_parameter("shore", bool(m.get("shore", false)))
		11:
			set_t.call("t0", _first(tex, ["Texture01"]))
			set_t.call("t1", _first(tex, ["Texture02"]))
		9:
			set_t.call("t0", _first(tex, ["Texture01"]))
			sm.set_shader_parameter("scroll", Vector4(fl.get("Tex01_Translate_U", 0.0) * 0.1, fl.get("Tex01_Translate_V", 0.0), 0, 0))
	set_t.call("toon", _first(tex, ["ShadowToonTable"]))
	sm.set_shader_parameter("has_light_toon", set_t.call("light_toon", _first(tex, ["lightToonTable"])))
	set_t.call("cloud", _first(tex, ["LightProjMap"]))
	sm.set_shader_parameter("shadow_color", _col(co, ["Shadow_Color", "ShadowColor"], Vector3(0.235, 0.361, 0.391)))
	sm.set_shader_parameter("light_color", _col(co, ["lightColor", "LightColor", "DirlightColor"]))
	sm.set_shader_parameter("rim_color", _col(co, ["RimColor"]))
	sm.set_shader_parameter("rim", Vector4(fl.get("RimLight_Min", 1.0), fl.get("RimLight_Max", 1.0), fl.get("RimLight_Strength", 0.0), 0))
	if fl.has("Tex01_Scale_U") and float(fl.get("Tex01_Scale_U", 0.0)) != 0.0:
		sm.set_shader_parameter("uv_a", Vector4(fl.get("Tex01_Scale_U", 1.0), fl.get("Tex01_Scale_V", 1.0), fl.get("Tex01_Translate_U", 0.0), fl.get("Tex01_Translate_V", 0.0)))
	if String(tex.get("Texture01", "")).begins_with("bm_signboard03") or String(tex.get("Texture01", "")) in ["tree06_01", "tree07_01", "tree21_01", "tree22_01"]:
		# bm_signboard03, tree06_01 (Pallet hedge), tree07_01 (Viridian bush), and tree21_01/tree22_01 (pine trees)
		# have UVs running the other way in V: without flipping V, pine tops sample bark/white blobs and hedges draw teal shards.
		sm.set_shader_parameter("uv_a", Vector4(1.0, -1.0, 0.0, 1.0))
	var cut := 0.0
	if mode == 4 and String(tex.get("green_hikari", "")).begins_with("grassdecoration") \
			and String(tex.get("TextureMap01", "")).begins_with("grass"):
		# Let's Go's decoration cards (tufts along terrace edges, bushes, flowers) are cut out by the atlas's alpha; the
		# forest's floor / banks (colour floor01_forest, same atlas) stay solid (0.1.2's holes). Owner's 12 Dec shots: flat
		# squares. The shape is the atlas's alpha on UV set 1 (on set 2 every card sampled a solid patch).
		sm.set_shader_parameter("deco", true)
		cut = 0.5
		sm.shader = two_sided()
	if mode == 4 and String(tex.get("green_hikari", "")).begins_with("rockmask"):
		# cave pebble decals (Mt. Moon's rockmask02: pebble shapes on a clear sheet) lie on the floor; drawn solid, each
		# card showed as a grey square on the cave floor (parent's report, 14 Dec 2026). Blended by the shapes' alpha.
		sm.set_shader_parameter("deco", true)
		sm.set_shader_parameter("deco_set2", true)
		cut = 0.5                       # (the soft shader drops the scissor; a cut value makes the shader write ALPHA)
		sm.shader = soft()
	if mode in [3, 5, 6, 11] or sh == "FieldTreeShader01":
		cut = clampf(float(fl.get("DiscardValuie", 0.5)), 0.35, 0.9) if sh == "FieldTreeShader01" else 0.5
		sm.shader = two_sided()
	if mode in [4, 5, 6, 11]:
		sm.set_shader_parameter("up_normal", true)
	if mode == 6 or mode == 12:
		sm.shader = soft()
	if mode == 12:
		sm.render_priority = 1
	elif mode == 0 and (float(fl.get("Transparent", 1.0)) < 1.0 or m.get("cutout", false)):
		cut = 0.5                       # flower cards, fences with see-through parts: the texture's own alpha
		sm.shader = two_sided()
	if mode == 12:
		cut = 0.01                      # (the soft shader only writes ALPHA when alpha_cut > 0)
	sm.set_shader_parameter("alpha_cut", cut)
	if "comlight" in String(tex.get("Texture01", "")):
		sm.shader = glow()
		sm.set_shader_parameter("alpha_cut", 0.0)
		sm.set_shader_parameter("glow_gain", 0.22)
		sm.render_priority = 2
	if mode == 9:
		sm.shader = soft()
		sm.set_shader_parameter("alpha_cut", 0.01)
		sm.render_priority = 1
	return sm

## The characters' look: their own textures (StandardMaterial3D from the glb) through the same toon light.
static func chara(std: BaseMaterial3D, A: PkAssets) -> ShaderMaterial:
	var sm := ShaderMaterial.new()
	sm.shader = SHADER
	sm.set_shader_parameter("mode", 10)
	sm.set_shader_parameter("use_vcol", false)
	if std and std.albedo_texture:
		sm.set_shader_parameter("t0", std.albedo_texture)
	if std:
		sm.set_shader_parameter("uv_a", Vector4(std.uv1_scale.x, std.uv1_scale.y, std.uv1_offset.x, std.uv1_offset.y))
		if std.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED:
			sm.set_shader_parameter("alpha_cut", 0.4)
	var t := A.tex("shadowtable01_t")
	if t:
		sm.set_shader_parameter("toon", t)
	sm.set_shader_parameter("rim_color", Vector3(0.35, 0.35, 0.35))
	sm.set_shader_parameter("rim", Vector4(0.6, 1.0, 0.6, 0))
	sm.set_shader_parameter("cloud_amount", 0.0)
	# Let's Go's own per-material colours (tools/swsh_models.py writes them as glTF extras "lge"): the skin's shadow is a warm
	# red, not the field's teal (with the teal, skin showed grey / reddish blotches)
	var ex = std.get_meta("extras", {}) if std else {}
	if ex is Dictionary and (ex as Dictionary).has("lge"):
		var lc: Dictionary = ex.lge
		if lc.has("ShadowColor"):
			var c: Array = lc.ShadowColor
			sm.set_shader_parameter("shadow_color", Vector3(c[0], c[1], c[2]))
		if lc.has("RimColor"):
			var r: Array = lc.RimColor
			sm.set_shader_parameter("rim_color", Vector3(r[0], r[1], r[2]) * 0.5)
		# Let's Go's partners (CharaBuddyShader, tools/swsh_models.py): the shadow side shows their own shadow texture
		# (in the emissive slot), switched by their own light table (its red ramp)
		if lc.get("sdw", false) and std.emission_texture:
			sm.set_shader_parameter("t2", std.emission_texture)
			sm.set_shader_parameter("has_t2", true)
		if lc.has("lt"):
			var img := Image.create(32, 1, false, Image.FORMAT_RF)
			var lt: Array = lc.lt
			for i in mini(32, lt.size()):
				img.set_pixel(i, 0, Color(float(lt[i]), 0, 0))
			sm.set_shader_parameter("toon", ImageTexture.create_from_image(img))
			sm.set_shader_parameter("chara_lt", true)
	return sm
