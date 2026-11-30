class_name PokemonModel
extends Node3D
## One Pokémon's Ultra Moon 3D model (tools/usum_models.py -> <name>.glb + <name>.json), loaded at run time so
## models can come from a download cache later. Plays a motion (glTF animation, 30 fps) and drives what glTF can't
## carry: each material's texture transform per frame (eyes and mouths are atlases picked by UV animation) from
## the sidecar JSON. Materials are unlit, like the source's baked look.

var anim_player: AnimationPlayer
var motion := ""
var _side: Dictionary = {}
var _mats: Dictionary = {}   # material name -> [BaseMaterial3D]
var _scene: Node3D
var _t := 0.0
var aabb := AABB()

func load_model(glb_path: String) -> bool:
	var doc := GLTFDocument.new()
	var st := GLTFState.new()
	if doc.append_from_file(glb_path, st) != OK:
		return false
	_scene = doc.generate_scene(st) as Node3D
	add_child(_scene)
	var jp := glb_path.get_basename() + ".json"
	if FileAccess.file_exists(jp):
		_side = JSON.parse_string(FileAccess.get_file_as_string(jp))
	var first := true
	for mi in _scene.find_children("*", "MeshInstance3D", true, false):
		var m := mi as MeshInstance3D
		for s in m.mesh.get_surface_count():
			var mat := m.mesh.surface_get_material(s) as BaseMaterial3D
			if mat == null:
				continue
			mat = mat.duplicate()
			mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
			m.set_surface_override_material(s, mat)
			_mats.get_or_add(mat.resource_name, []).append(mat)
		var b := m.transform * m.get_aabb()
		aabb = b if first else aabb.merge(b)
		first = false
	for name in _side.get("materials", {}):
		_apply_uv(name, _side.materials[name])
	anim_player = _scene.find_child("AnimationPlayer", true, false) as AnimationPlayer
	return true

func motions() -> PackedStringArray:
	return anim_player.get_animation_list() if anim_player else PackedStringArray()

func play(name: String) -> void:
	motion = name
	_t = 0.0
	if anim_player and anim_player.has_animation(name):
		var a := anim_player.get_animation(name)
		a.loop_mode = Animation.LOOP_LINEAR if _side.get("motions", {}).get(name, {}).get("loop", true) else Animation.LOOP_NONE
		anim_player.play(name)
	_step(0.0)

func _process(d: float) -> void:
	_step(d)

func _step(d: float) -> void:
	var m: Dictionary = _side.get("motions", {}).get(motion, {})
	if m.is_empty():
		return
	_t += d
	var frames := int(m.frames)
	var f := int(_t * float(m.fps))
	f = f % (frames + 1) if m.loop else mini(f, frames)
	for name in m.uv:
		var track: Array = m.uv[name]
		_apply_uv(name, track[mini(f, track.size() - 1)])

func _apply_uv(name: String, v: Array) -> void:
	for mat in _mats.get(name, []):
		mat.uv1_scale = Vector3(v[0], v[1], 1)
		mat.uv1_offset = Vector3(v[2], v[3], 0)
