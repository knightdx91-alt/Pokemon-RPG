extends Node
## Scarlet / Violet models (autoload SvAssets). Like the Pokémon models and the music they live in the game's public
## storage (R2 wayfarers-road, sv/v<N>/<name>.glb, written by tools/sv_town.py + tools/r2_upload.sh), download the first
## time they're needed into user://sv/v<N>/, and load at run time with GLTFDocument.
## What glTF can't express comes in each material's "extras" (tools/sv_model.py):
##   {"sv": "layered", "mask": image, "layer": image, ...}  -> shaders/sv_layered.gdshader (walls / roofs with grime)
##   {"wind": "leaves" | "trunk" | "grass"}                   -> shaders/sv_wind.gdshader (sway)

const VERSION := 4
const BASE := "https://pub-dfcaaedee0214c4c9d3110a38de815f8.r2.dev/sv/v%d/" % VERSION
const DIR := "user://sv/v%d/" % VERSION
const SWAY := {"leaves": 0.035, "trunk": 0.006, "grass": 0.14}

signal progress(done: int, total: int)

var _layered := preload("res://shaders/sv_layered.gdshader")
var _tiled := preload("res://shaders/sv_tiled.gdshader")
var _wind := preload("res://shaders/sv_wind.gdshader")
var _cave := preload("res://shaders/sv_cave.gdshader")
var _templates := {}          # name -> Node3D (materials already swapped), duplicated per use
var _std_shaders := {}        # "cull|alpha" -> Shader (see _standard)

## Every Scarlet surface is drawn with our own shader instead of Godot's StandardMaterial3D: on the Mobile renderer (the
## phone's) StandardMaterial3D surfaces were seen to get no sunlight at all while custom shaders did, so the player, the
## townsfolk and every prop came out dark blue (lit by the sky alone). One shader for all of them also keeps the light the
## same on every renderer.
const STD_CODE := """
shader_type spatial;
render_mode %s;
uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform bool has_tex = false;
uniform vec4 albedo : source_color = vec4(1.0);
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap, repeat_enable;
uniform bool has_normal = false;
uniform sampler2D rough_tex : hint_default_white, filter_linear_mipmap, repeat_enable;
uniform bool has_rough = false;
uniform vec4 rough_channel = vec4(0.0, 1.0, 0.0, 0.0);
uniform float roughness = 0.8;
uniform float alpha_cut = 0.5;
uniform vec4 uv = vec4(1.0, 1.0, 0.0, 0.0);
uniform sampler2D ao_tex : hint_default_white, filter_linear_mipmap, repeat_enable;
uniform bool has_ao = false;
uniform vec3 emission = vec3(0.0);     // lit windows and lamps after 18:00 (night_glow)
uniform float emission_alpha = 0.0;
uniform vec4 wash = vec4(1.0, 1.0, 1.0, 0.0);   // a coat of paint: colour and how much of it covers (meshes_washed)   // see-through panes turn solid enough to show their light
void fragment() {
	vec2 u = UV * uv.xy + uv.zw;
	vec4 c = has_tex ? texture(albedo_tex, u) * albedo : albedo;
	c.rgb = mix(c.rgb, wash.rgb * clamp(0.45 + dot(c.rgb, vec3(0.6)), 0.0, 1.0), wash.a);
	ALBEDO = c.rgb;
	EMISSION = emission * mix(vec3(1.0), c.rgb, 0.35);
	%s
	ROUGHNESS = has_rough ? clamp(dot(texture(rough_tex, u), rough_channel) * roughness, 0.0, 1.0) : roughness;
	if (has_normal) {
		NORMAL_MAP = texture(normal_tex, u).rgb;
	}
	if (has_ao) {
		AO = texture(ao_tex, u).r;
	}
}
"""

func _ready() -> void:
	DirAccess.make_dir_recursive_absolute(DIR)
	# drop older versions' downloads
	var root := DirAccess.open("user://sv")
	if root:
		for d in root.get_directories():
			if d != "v%d" % VERSION:
				_remove_tree("user://sv/" + d)

func _remove_tree(path: String) -> void:
	var d := DirAccess.open(path)
	if d == null:
		return
	for f in d.get_files():
		d.remove(f)
	for sub in d.get_directories():
		_remove_tree(path + "/" + sub)
	DirAccess.remove_absolute(path)

func has(name: String) -> bool:
	return FileAccess.file_exists(DIR + name + ".glb")

## Download the models that aren't here yet (one at a time, emitting progress). Returns false if any failed.
func fetch_all(names: Array) -> bool:
	var missing := names.filter(func(n): return not has(n))
	var ok := true
	for i in missing.size():
		progress.emit(i, missing.size())
		if not await _download(missing[i]):
			ok = false
	progress.emit(missing.size(), missing.size())
	return ok

func _download(name: String) -> bool:
	var http := HTTPRequest.new()
	add_child(http)
	http.download_file = DIR + name + ".glb.part"
	http.request(BASE + name + ".glb")
	var r: Array = await http.request_completed
	http.queue_free()
	if r[0] != HTTPRequest.RESULT_SUCCESS or int(r[1]) != 200:
		DirAccess.remove_absolute(DIR + name + ".glb.part")
		push_warning("SvAssets: couldn't download " + name)
		return false
	DirAccess.rename_absolute(DIR + name + ".glb.part", DIR + name + ".glb")
	return true

## Windows and lamps glow after dark: every standard-shader surface whose material is named like a window pane, a lamp or
## a lit room (Scarlet's own names: ..._glass01, ..._stainedglass01, ..._lamp01 / _lamp1, ..._interior) gets `amount` of
## warm emission. Instances share their model's materials, so this is one switch for the whole world.
var _glow := 0.0
const GLOW_NAMES := ["glass", "lamp", "interior"]
const GLOW_FULL := ["objects_un_t02house01_02", "objects_un_t02house02_02"]      # window panes whose material isn't named for what it is
const GLOW_COLOR := Vector3(1.0, 0.78, 0.42)

func night_glow(amount: float) -> void:
	if is_equal_approx(amount, _glow):
		return
	_glow = amount
	for k in _templates:
		_glow_node(_templates[k])

func _glow_node(root: Node) -> void:
	for mi in root.find_children("*", "MeshInstance3D", true, false):
		var mesh: Mesh = (mi as MeshInstance3D).mesh
		if mesh == null:
			continue
		for i in mesh.get_surface_count():
			var sm := mesh.surface_get_material(i) as ShaderMaterial
			if sm == null or sm.shader == null or not _std_shaders.values().has(sm.shader):
				continue
			# the part's own name: the last word of "<model>_<part>" (objects_un_t01lamp01_lamp1 -> lamp1; its post is _main1)
			var nm := sm.resource_name.to_lower().get_slice("_", sm.resource_name.count("_"))
			if GLOW_FULL.has(sm.resource_name):
				nm = "glass"
			for g in GLOW_NAMES:
				if nm.contains(g):
					sm.set_shader_parameter("emission", GLOW_COLOR * _glow * (1.6 if nm.contains("lamp") else 0.9))
					sm.set_shader_parameter("emission_alpha", 0.0 if nm.contains("lamp") else 0.8 * _glow)
					break

## A fresh copy of a model's scene (already downloaded). Null if it isn't there.
func scene(name: String) -> Node3D:
	if not _templates.has(name):
		var doc := GLTFDocument.new()
		var st := GLTFState.new()
		if not has(name) or doc.append_from_file(DIR + name + ".glb", st) != OK:
			return null
		var root: Node3D = doc.generate_scene(st)
		var images: Array = st.get_images()
		for mi in root.find_children("*", "MeshInstance3D", true, false):
			_toon = name.begins_with("npc_sh2_")      # Pokémon Shield's people: its cel (toon) lighting
			_fix_mesh((mi as MeshInstance3D).mesh, images)
		_toon = false
		_templates[name] = root
		if _glow > 0.0:
			_glow_node(root)
	return (_templates[name] as Node3D).duplicate()

## The meshes of a model (for MultiMesh instancing; materials live on the mesh surfaces).
func meshes(name: String) -> Array:
	var out := []
	var s := scene(name)
	if s == null:
		return out
	for mi in s.find_children("*", "MeshInstance3D", true, false):
		out.append((mi as MeshInstance3D).mesh)
	s.free()
	return out

## A model's meshes with a coat of paint over their own textures (the shading of the wood grain stays): Pallet's white
## picket fence is Scarlet's brown one washed white (owner's pick; no game has a white picket). Copies, so the plain
## model is untouched.
var _washed := {}
func meshes_washed(name: String, col: Color) -> Array:
	var key := "%s|%s" % [name, col.to_html()]
	if not _washed.has(key):
		var out := []
		for mesh in meshes(name):
			var m2: Mesh = (mesh as Mesh).duplicate()
			for i in m2.get_surface_count():
				var sm := m2.surface_get_material(i) as ShaderMaterial
				if sm != null and _std_shaders.values().has(sm.shader):
					var s2: ShaderMaterial = sm.duplicate()
					s2.set_shader_parameter("wash", col)
					m2.surface_set_material(i, s2)
			out.append(m2)
		_washed[key] = out
	return _washed[key]

func _fix_mesh(mesh: Mesh, images: Array) -> void:
	if mesh == null:
		return
	for i in mesh.get_surface_count():
		var m := mesh.surface_get_material(i) as BaseMaterial3D
		if m == null:
			continue
		if not m.has_meta("extras"):
			mesh.surface_set_material(i, standard(m))
			continue
		var ex: Dictionary = m.get_meta("extras")
		if ex.get("sv", "") == "cave":           # Kanto's caves (tools/lge_caves.py)
			var cm := ShaderMaterial.new()
			cm.shader = _cave
			cm.set_shader_parameter("wall_tex", images[int(ex.wall)])
			cm.set_shader_parameter("wall2_tex", images[int(ex.wall2)])
			cm.set_shader_parameter("floor_tex", images[int(ex.floor)])
			cm.set_shader_parameter("repeat_m", float(ex.get("repeat", 5.0)))
			mesh.surface_set_material(i, cm)
			continue
		if ex.get("sv", "") == "water":
			mesh.surface_set_material(i, water_material(Color(0.1, 0.27, 0.34, 0.82)))
			continue
		if ex.get("sv", "") == "tiled":
			var tm := ShaderMaterial.new()
			tm.shader = _tiled
			tm.set_shader_parameter("base_tex", m.albedo_texture)
			tm.set_shader_parameter("tiling", float(ex.get("tiling", 1.0)))
			tm.set_shader_parameter("roughness", m.roughness)
			if ex.has("gray"):
				tm.set_shader_parameter("gray_tex", images[int(ex.gray)])
				tm.set_shader_parameter("has_gray", true)
				tm.set_shader_parameter("gray_strength", float(ex.get("gray_strength", 1.0)))
			mesh.surface_set_material(i, tm)
			continue
		if ex.get("sv", "") == "layered":
			var sm := ShaderMaterial.new()
			sm.shader = _layered
			sm.set_shader_parameter("base_tex", m.albedo_texture)
			sm.set_shader_parameter("layer_tex", images[int(ex.layer)])
			sm.set_shader_parameter("mask_tex", images[int(ex.mask)])
			if m.normal_enabled and m.normal_texture:
				sm.set_shader_parameter("normal_tex", m.normal_texture)
				sm.set_shader_parameter("has_normal", true)
			sm.set_shader_parameter("mask_scale", float(ex.get("mask_scale", 1.0)))
			var lc: Array = ex.get("layer_color", [1, 1, 1])
			sm.set_shader_parameter("layer_color", Vector3(lc[0], lc[1], lc[2]))
			var u: Array = ex.get("uv", [1, 1, 0, 0])
			var lu: Array = ex.get("layer_uv", [1, 1, 0, 0])
			sm.set_shader_parameter("uv", Vector4(u[0], u[1], u[2], u[3]))
			sm.set_shader_parameter("layer_uv", Vector4(lu[0], lu[1], lu[2], lu[3]))
			mesh.surface_set_material(i, sm)
		elif ex.has("wind"):
			var wm := wind_material(m, String(ex.wind))
			if ex.has("grass"):
				_grass_settings(wm, ex.grass, mesh)
			mesh.surface_set_material(i, wm)
		else:
			mesh.surface_set_material(i, standard(m))

## Our shader with a glTF material's settings (colour, texture, normal map, roughness map, alpha, culling, UV transform).
var _toon := false

func standard(m: BaseMaterial3D) -> ShaderMaterial:
	var cull := m.cull_mode == BaseMaterial3D.CULL_DISABLED
	var alpha := 0
	if m.transparency == BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR:
		alpha = 1
	elif m.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED:
		alpha = 2
	var key := "%s|%d|%s" % [cull, alpha, _toon]
	if not _std_shaders.has(key):
		var modes := ["cull_disabled" if cull else "cull_back"]
		if _toon:
			modes.append("diffuse_toon")          # Shield draws its people with a two-tone light ramp
			modes.append("specular_toon")
		var a := ""
		if alpha == 1:
			a = "if (c.a < alpha_cut) { discard; }"
		elif alpha == 2:
			modes.append("blend_mix")
			modes.append("depth_draw_opaque")
			a = "ALPHA = max(c.a, emission_alpha);"
		var sh := Shader.new()
		sh.code = STD_CODE % [", ".join(modes), a]
		_std_shaders[key] = sh
	var sm := ShaderMaterial.new()
	sm.shader = _std_shaders[key]
	sm.render_priority = m.render_priority
	sm.resource_name = m.resource_name
	sm.set_shader_parameter("albedo", m.albedo_color)
	sm.set_shader_parameter("has_tex", m.albedo_texture != null)
	if m.albedo_texture:
		sm.set_shader_parameter("albedo_tex", m.albedo_texture)
	if m.normal_enabled and m.normal_texture:
		sm.set_shader_parameter("normal_tex", m.normal_texture)
		sm.set_shader_parameter("has_normal", true)
	sm.set_shader_parameter("roughness", m.roughness)
	if m.roughness_texture:
		sm.set_shader_parameter("rough_tex", m.roughness_texture)
		sm.set_shader_parameter("has_rough", true)
		var ch := [Vector4(1, 0, 0, 0), Vector4(0, 1, 0, 0), Vector4(0, 0, 1, 0), Vector4(0, 0, 0, 1), Vector4(0.3, 0.59, 0.11, 0)]
		sm.set_shader_parameter("rough_channel", ch[clampi(int(m.roughness_texture_channel), 0, 4)])
	if m.ao_enabled and m.ao_texture:
		sm.set_shader_parameter("ao_tex", m.ao_texture)
		sm.set_shader_parameter("has_ao", true)
	sm.set_shader_parameter("alpha_cut", m.alpha_scissor_threshold)
	sm.set_shader_parameter("uv", Vector4(m.uv1_scale.x, m.uv1_scale.y, m.uv1_offset.x, m.uv1_offset.y))
	return sm

func wind_material(m: BaseMaterial3D, kind: String) -> ShaderMaterial:
	var sm := ShaderMaterial.new()
	sm.shader = _wind
	sm.set_shader_parameter("albedo_tex", m.albedo_texture)
	sm.set_shader_parameter("has_tex", m.albedo_texture != null)
	sm.set_shader_parameter("albedo", m.albedo_color)
	if m.transparency == BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR:
		sm.set_shader_parameter("alpha_cut", m.alpha_scissor_threshold)
	sm.set_shader_parameter("sway", SWAY.get(kind, 0.02))
	if kind == "grass":
		sm.set_shader_parameter("ground_normal", true)
	if kind == "leaves":
		sm.set_shader_parameter("foliage", true)
	return sm

## Scarlet's Grass shader settings for one grass model (see shaders/sv_wind.gdshader).
func _grass_settings(sm: ShaderMaterial, g: Dictionary, mesh: Mesh) -> void:
	sm.set_shader_parameter("billboard", String(g.get("billboard", "")) != "")
	var sx: Array = g.get("scale_xz", [1, 1])
	sm.set_shader_parameter("scale_xz", Vector2(float(sx[0]), float(sx[1])))
	var c: Array = g.get("shade_color", [0, 0, 0])
	sm.set_shader_parameter("shade_color", Color(float(c[0]), float(c[1]), float(c[2])))
	sm.set_shader_parameter("shade_power", float(g.get("shade_power", 1.0)))
	sm.set_shader_parameter("shade_scale", float(g.get("shade_scale", 1.0)))
	sm.set_shader_parameter("shade_threshold", float(g.get("shade_threshold", 1.0)))
	var hh: Array = g.get("shade_height", [0.3, 0.7])
	sm.set_shader_parameter("shade_height", Vector2(float(hh[0]), float(hh[1])))
	sm.set_shader_parameter("noise_scale", float(g.get("noise_scale", 1.0)))
	sm.set_shader_parameter("model_height", maxf(mesh.get_aabb().end.y, 0.05))

## The sea / pond surface: see-through blue with a sharp sun glint (our shader, for the same reason as standard()).
func water_material(color: Color) -> ShaderMaterial:
	var sh := Shader.new()
	sh.code = """
shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back;
uniform vec4 color : source_color;
void fragment() {
	ALBEDO = color.rgb;
	ALPHA = color.a;
	METALLIC = 0.2;
	ROUGHNESS = 0.08;
	SPECULAR = 0.6;
}
"""
	var sm := ShaderMaterial.new()
	sm.shader = sh
	sm.set_shader_parameter("color", color)
	return sm
