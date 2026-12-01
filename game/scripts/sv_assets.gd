extends Node
## Scarlet / Violet models (autoload SvAssets). Like the Pokémon models and the music they live in the game's public
## storage (R2 wayfarers-road, sv/v<N>/<name>.glb, written by tools/sv_town.py + tools/r2_upload.sh), download the first
## time they're needed into user://sv/v<N>/, and load at run time with GLTFDocument.
## What glTF can't express comes in each material's "extras" (tools/sv_model.py):
##   {"sv": "layered", "mask": image, "layer": image, ...}  -> shaders/sv_layered.gdshader (walls / roofs with grime)
##   {"wind": "leaves" | "trunk" | "grass"}                   -> shaders/sv_wind.gdshader (sway)

const VERSION := 2
const BASE := "https://pub-dfcaaedee0214c4c9d3110a38de815f8.r2.dev/sv/v%d/" % VERSION
const DIR := "user://sv/v%d/" % VERSION
const SWAY := {"leaves": 0.035, "trunk": 0.006, "grass": 0.14}

signal progress(done: int, total: int)

var _layered := preload("res://shaders/sv_layered.gdshader")
var _wind := preload("res://shaders/sv_wind.gdshader")
var _templates := {}          # name -> Node3D (materials already swapped), duplicated per use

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
			_fix_mesh((mi as MeshInstance3D).mesh, images)
		_templates[name] = root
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

func _fix_mesh(mesh: Mesh, images: Array) -> void:
	if mesh == null:
		return
	for i in mesh.get_surface_count():
		var m := mesh.surface_get_material(i) as BaseMaterial3D
		if m == null or not m.has_meta("extras"):
			continue
		var ex: Dictionary = m.get_meta("extras")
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
			mesh.surface_set_material(i, wind_material(m, String(ex.wind)))

func wind_material(m: BaseMaterial3D, kind: String) -> ShaderMaterial:
	var sm := ShaderMaterial.new()
	sm.shader = _wind
	sm.set_shader_parameter("albedo_tex", m.albedo_texture)
	sm.set_shader_parameter("has_tex", m.albedo_texture != null)
	sm.set_shader_parameter("albedo", m.albedo_color)
	if m.transparency == BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR:
		sm.set_shader_parameter("alpha_cut", m.alpha_scissor_threshold)
	sm.set_shader_parameter("sway", SWAY.get(kind, 0.02))
	return sm
