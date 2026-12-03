class_name PokemonModel
extends Node3D
## One Pokémon's Ultra Moon 3D model (tools/usum_models.py -> <name>.glb + <name>.json), loaded at run time so
## models can come from a download cache later. Plays a motion (glTF animation, 30 fps) and drives what glTF can't
## carry: each material's texture transform per frame (eyes and mouths are atlases picked by UV animation) from
## the sidecar JSON. Materials with exported PICA state get the 3DS's own colour mixing (PicaMaterial); older
## sidecars fall back to unlit base textures.

var anim_player: AnimationPlayer
var motion := ""
var _side: Dictionary = {}
var _mats: Dictionary = {}   # material name -> [BaseMaterial3D]
var _meshes: Dictionary = {} # mesh name -> MeshInstance3D (visibility tracks)
const ENV_SHADER := preload("res://shaders/pokemon_env.gdshader")
const LAYER_SHADER := preload("res://shaders/swsh_layer.gdshader")
const BASE_SHADER := preload("res://shaders/swsh_base.gdshader")
const GAS_SHADER := preload("res://shaders/pokemon_gas.gdshader")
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
	var env: Array = _side.get("env", [])
	var pica: Dictionary = _side.get("pica", {})
	var luts: Dictionary = _side.get("luts", {})
	var images: Array = st.get_images()
	for mi in _scene.find_children("*", "MeshInstance3D", true, false):
		var m := mi as MeshInstance3D
		_meshes[String(m.name)] = m
		for s in m.mesh.get_surface_count():
			var mat := m.mesh.surface_get_material(s) as BaseMaterial3D
			if mat == null:
				continue
			if pica.has(mat.resource_name):
				var pm := PicaMaterial.build(pica[mat.resource_name], luts, images)
				pm.resource_name = mat.resource_name
				m.set_surface_override_material(s, pm)
				_mats.get_or_add(pm.resource_name, []).append(pm)
				continue
			var layers: Dictionary = _side.get("layers", {})
			if layers.has(mat.resource_name):
				var L: Dictionary = layers[mat.resource_name]
				var lm := ShaderMaterial.new()
				lm.shader = LAYER_SHADER
				lm.set_shader_parameter("base_tex", mat.albedo_texture)
				lm.set_shader_parameter("layer_tex", images[int(L.image)])
				var lu: Array = L.uv
				lm.set_shader_parameter("layer_scale", Vector2(lu[0], lu[1]))
				lm.set_shader_parameter("layer_offset", Vector2(lu[2], lu[3]))
				lm.resource_name = mat.resource_name
				m.set_surface_override_material(s, lm)
				_mats.get_or_add(lm.resource_name, []).append(lm)
				continue
			if mat.resource_name in env:
				var sm := ShaderMaterial.new()
				sm.shader = ENV_SHADER
				sm.set_shader_parameter("tex", mat.albedo_texture)
				sm.resource_name = mat.resource_name
				m.set_surface_override_material(s, sm)
				_mats.get_or_add(sm.resource_name, []).append(sm)
				continue
			if String(_side.get("source", "")) in ["swsh", "sv"] and mat.resource_name.to_lower().contains("smoke"):
				var gm := ShaderMaterial.new()
				gm.shader = GAS_SHADER
				if mat.resource_name.to_lower().contains("core"):
					gm.set_shader_parameter("density", 0.8)
					gm.set_shader_parameter("rim", 1.2)
				gm.resource_name = mat.resource_name
				m.set_surface_override_material(s, gm)
				continue
			if String(_side.get("source", "")) in ["swsh", "sv"] and mat.transparency != BaseMaterial3D.TRANSPARENCY_ALPHA \
					and not mat.emission_enabled and mat.shading_mode != BaseMaterial3D.SHADING_MODE_UNSHADED:
				var bm := ShaderMaterial.new()
				bm.shader = BASE_SHADER
				bm.set_shader_parameter("tex", mat.albedo_texture)
				bm.set_shader_parameter("has_tex", mat.albedo_texture != null)
				bm.set_shader_parameter("albedo", mat.albedo_color)
				if mat.transparency == BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR:
					bm.set_shader_parameter("alpha_cut", mat.alpha_scissor_threshold)
				bm.resource_name = mat.resource_name
				m.set_surface_override_material(s, bm)
				_mats.get_or_add(bm.resource_name, []).append(bm)
				continue
			mat = mat.duplicate()
			mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
			m.set_surface_override_material(s, mat)
			_mats.get_or_add(mat.resource_name, []).append(mat)
	_add_rest_normals(pica)
	for name in _side.get("materials", {}):
		_apply_uv(name, _side.materials[name])
	anim_player = _scene.find_child("AnimationPlayer", true, false) as AnimationPlayer
	return true

## Bounds of what is showing in the current pose (call after play()): the visible meshes' rest bounds, moved by
## how far the skeleton's bones moved on average (a battle idle can lift a Pokémon well off the ground), merged
## with the posed bone positions.
## Lowest point of the visible meshes in their bind pose (the feet): bones are left out, since rigs carry
## helper bones below the body that would lift the model off the ground.
func mesh_floor() -> float:
	var y := INF
	for n in _meshes:
		var m: MeshInstance3D = _meshes[n]
		if m.visible:
			y = minf(y, (m.transform * m.get_aabb()).position.y)
	return 0.0 if y == INF else y

## Lowest point of the body in the pose the current motion shows right now, in this node's own space (before its
## scale): the visible meshes skinned on the CPU (every 3rd vertex). Models whose bind pose isn't standing (Aerodactyl's is
## mid-flight, legs drawn up) float when measured by mesh_floor(); bones alone dip below the feet (helper bones).
func posed_floor() -> float:
	if anim_player and anim_player.is_playing():
		anim_player.advance(0.0)
	var inv := global_transform.affine_inverse()
	var y := INF
	for n in _meshes:
		var m: MeshInstance3D = _meshes[n]
		if not m.visible or m.mesh == null:
			continue
		var sk := m.get_node_or_null(m.skeleton) as Skeleton3D
		var skin := m.skin
		var to_local := inv * m.global_transform
		for si in m.mesh.get_surface_count():
			var arr := m.mesh.surface_get_arrays(si)
			var verts: PackedVector3Array = arr[Mesh.ARRAY_VERTEX]
			if sk == null or skin == null or arr[Mesh.ARRAY_BONES] == null or arr[Mesh.ARRAY_WEIGHTS] == null:
				for i in range(0, verts.size(), 3):
					y = minf(y, (to_local * verts[i]).y)
				continue
			var bones: PackedInt32Array = arr[Mesh.ARRAY_BONES]
			var weights: PackedFloat32Array = arr[Mesh.ARRAY_WEIGHTS]
			var per := bones.size() / maxi(verts.size(), 1)
			var mats: Array[Transform3D] = []
			for b in skin.get_bind_count():
				var bi := skin.get_bind_bone(b)
				if bi < 0:
					bi = sk.find_bone(skin.get_bind_name(b))
				var pose := sk.get_bone_global_pose(bi) if bi >= 0 else Transform3D.IDENTITY
				mats.append(inv * sk.global_transform * pose * skin.get_bind_pose(b))
			for i in range(0, verts.size(), 3):
				var v := verts[i]
				var acc := Vector3.ZERO
				var wsum := 0.0
				for k in per:
					var w := weights[i * per + k]
					if w <= 0.0:
						continue
					var bidx := bones[i * per + k]
					if bidx < mats.size():
						acc += (mats[bidx] * v) * w
						wsum += w
				if wsum > 0.0:
					y = minf(y, acc.y / wsum)
	return mesh_floor() if y == INF else y

func visible_aabb() -> AABB:
	if anim_player and anim_player.is_playing():
		anim_player.advance(0.0)
	var out := AABB()
	var first := true
	for n in _meshes:
		var m: MeshInstance3D = _meshes[n]
		if not m.visible:
			continue
		var b := m.transform * m.get_aabb()
		out = b if first else out.merge(b)
		first = false
	if _scene == null:
		aabb = out
		return out
	var sk := _scene.find_child("*", true, false) as Skeleton3D
	for c in _scene.find_children("*", "Skeleton3D", true, false):
		sk = c
		break
	if sk and sk.get_bone_count() > 0:
		var delta := Vector3.ZERO
		var pts: Array[Vector3] = []
		for i in sk.get_bone_count():
			var posed := sk.get_bone_global_pose(i).origin
			delta += posed - sk.get_bone_global_rest(i).origin
			pts.append(sk.transform * posed)
		delta /= sk.get_bone_count()
		out.position += sk.transform.basis * delta
		for p in pts:
			out = out.expand(p)
	aabb = out
	return out

## Where the model came from: "sv" (Scarlet / Legends Z-A, authored at the official height in metres), "swsh", or "" (Ultra Moon).
func source() -> String:
	return String(_side.get("source", ""))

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
	_blink(d)

var _blink_wait := randf_range(1.5, 4.0)
var _blink_step := -1
var _blink_t := 0.0

## Sword / Shield models: the eyes rest on the open cell and blink every 2-5 s (sidecar "blink": open + steps).
func _blink(d: float) -> void:
	var b: Dictionary = _side.get("blink", {})
	if b.is_empty():
		return
	if _blink_step < 0:
		_blink_wait -= d
		if _blink_wait <= 0.0:
			_blink_step = 0
			_blink_t = 0.0
		return
	_blink_t += d
	var steps: Array = b.steps
	var k := int(_blink_t / float(b.get("step_time", 0.05)))
	if k >= steps.size():
		for m in b.open:
			_apply_uv(m, b.open[m])
		_blink_step = -1
		_blink_wait = randf_range(2.0, 5.0)
		return
	for m in steps[k]:
		_apply_uv(m, steps[k][m])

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
	for name in m.get("vis", {}):
		if _meshes.has(name):
			var vals: Array = m.vis[name]
			_meshes[name].visible = vals[mini(f, vals.size() - 1)]

func _apply_uv(name: String, v: Array) -> void:
	for mat in _mats.get(name, []):
		if mat is ShaderMaterial:
			mat.set_shader_parameter("uv_scale", Vector2(v[0], v[1]))
			mat.set_shader_parameter("uv_offset", Vector2(v[2], v[3]))
		else:
			mat.uv1_scale = Vector3(v[0], v[1], 1)
			mat.uv1_offset = Vector3(v[2], v[3], 0)

## PicaMaterial's model-space bump maps need each vertex's rest normal next to the skinned one: copy NORMAL into
## CUSTOM0 for surfaces whose material uses a bump texture.
func _add_rest_normals(pica: Dictionary) -> void:
	for n in _meshes:
		var mi: MeshInstance3D = _meshes[n]
		var src := mi.mesh as ArrayMesh
		if src == null:
			continue
		var need := false
		for s in src.get_surface_count():
			var mat := src.surface_get_material(s)
			if mat and pica.has(mat.resource_name) and int(pica[mat.resource_name].bump) >= 0:
				need = true
		if not need:
			continue
		var dst := ArrayMesh.new()
		var over := []
		for s in src.get_surface_count():
			var arr := src.surface_get_arrays(s)
			var nrm: PackedVector3Array = arr[Mesh.ARRAY_NORMAL]
			var c := PackedFloat32Array()
			c.resize(nrm.size() * 4)
			for i in nrm.size():
				c[i * 4] = nrm[i].x
				c[i * 4 + 1] = nrm[i].y
				c[i * 4 + 2] = nrm[i].z
			arr[Mesh.ARRAY_CUSTOM0] = c
			var fmt := src.surface_get_format(s) & ~Mesh.ARRAY_FORMAT_CUSTOM0
			fmt |= Mesh.ARRAY_FORMAT_CUSTOM0 | (Mesh.ARRAY_CUSTOM_RGBA_FLOAT << Mesh.ARRAY_FORMAT_CUSTOM0_SHIFT)
			dst.add_surface_from_arrays(src.surface_get_primitive_type(s), arr, [], {}, fmt)
			dst.surface_set_material(s, src.surface_get_material(s))
			dst.surface_set_name(s, src.surface_get_name(s))
			over.append(mi.get_surface_override_material(s))
		mi.mesh = dst
		for s in over.size():
			mi.set_surface_override_material(s, over[s])
