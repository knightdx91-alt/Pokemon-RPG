class_name DsLook
extends RefCounted
## Swaps an apicula-converted model's materials for the DS-style shader (shaders/ds_lit.gdshader), using
## the NSBMD's own lighting values (tools/ds_materials.py -> materials.json) and texture animations
## (tools/ds_texanim.py -> texanims.json). Then `set_lights` / `set_frame` drive it each DS frame.

const SHADER := preload("res://shaders/ds_lit.gdshader")
const SHADER_BLEND := preload("res://shaders/ds_lit_blend.gdshader")

var mats: Array[ShaderMaterial] = []
var _anim: Dictionary = {}          # material name -> channels
var _frames := 1
var _by_name: Dictionary = {}       # material name -> [ShaderMaterial]

static func load_json(path: String) -> Dictionary:
	var f := FileAccess.open(path, FileAccess.READ)
	return JSON.parse_string(f.get_as_text()) if f else {}

## `blend_names`: materials to draw translucent even when the converter called them solid (fades).
func _init(root: Node, model_key: String, blend_names: Array = [], materials_path := "res://assets/title3d/materials.json",
		anims_path := "res://assets/title3d/texanims.json") -> void:
	var info: Dictionary = load_json(materials_path).get(model_key, {})
	var anims: Dictionary = load_json(anims_path).get(model_key, {})
	_anim = anims.get("materials", {})
	_frames = int(anims.get("frames", 1))
	for node in root.find_children("*", "MeshInstance3D", true, false):
		var mi := node as MeshInstance3D
		for s in mi.mesh.get_surface_count():
			var old := mi.get_active_material(s)
			var name := str(old.resource_name) if old else ""
			var m: Dictionary = info.get(name, {})
			var sm := ShaderMaterial.new()
			var translucent := (old is BaseMaterial3D and (old as BaseMaterial3D).transparency != BaseMaterial3D.TRANSPARENCY_DISABLED) \
				or blend_names.has(name) or (m and int(m.alpha) < 31)
			sm.shader = SHADER_BLEND if translucent else SHADER
			sm.resource_name = name
			var tex: Texture2D = (old as BaseMaterial3D).albedo_texture if old is BaseMaterial3D else null
			sm.set_shader_parameter("has_tex", tex != null)
			if tex:
				sm.set_shader_parameter("tex", tex)
			if m:
				sm.set_shader_parameter("diffuse", _v3(m.diffuse))
				sm.set_shader_parameter("ambient", _v3(m.ambient))
				sm.set_shader_parameter("emission", _v3(m.emission))
				sm.set_shader_parameter("lights_on", int(m.lights))
				sm.set_shader_parameter("mat_alpha", float(m.alpha) / 31.0)
				sm.set_shader_parameter("use_vertex_color", bool(m.vertexColor))
			mi.set_surface_override_material(s, sm)
			mats.append(sm)
			if not _by_name.has(name):
				_by_name[name] = []
			_by_name[name].append(sm)

static func _v3(a: Array) -> Vector3:
	return Vector3(a[0], a[1], a[2])

## Directions (world space) and colours (0..1) of the DS's four lights.
func set_lights(dirs: Array, colors: Array) -> void:
	var d := PackedVector3Array()
	var c := PackedVector3Array()
	for i in 4:
		d.append(dirs[i] if i < dirs.size() else Vector3.DOWN)
		c.append(colors[i] if i < colors.size() else Vector3.ZERO)
	for sm in mats:
		sm.set_shader_parameter("light_dir", d)
		sm.set_shader_parameter("light_color", c)

## Apply the texture animation at DS frame `f` (looping).
func set_frame(f: int) -> void:
	var k := f % maxi(_frames, 1)
	for name in _anim:
		var ch: Dictionary = _anim[name]
		var off := Vector2(_at(ch.transS, k), _at(ch.transT, k))
		var sc := Vector2(_at(ch.scaleS, k), _at(ch.scaleT, k))
		for sm in _by_name.get(name, []):
			sm.set_shader_parameter("uv_offset", off)
			sm.set_shader_parameter("uv_scale", sc)

## Polygon alpha (0..1) of one material, e.g. a fade.
func set_alpha(name: String, a: float) -> void:
	for sm in _by_name.get(name, []):
		sm.set_shader_parameter("mat_alpha", a)

static func _at(v, k: int) -> float:
	if v is Array:
		return float(v[mini(k, v.size() - 1)])
	return float(v)
