extends "res://scripts/sv_paldea.gd"
## Scarlet-style land from a folder of tools/sv_paldea.py-format files (heights.bin, splat.png, layers.png, instances.bin,
## plants.bin, paldea.json) plus a layout file (houses, people, signs, spawn): Hisui's areas (tools/la_terrain.py --game)
## and the new towns (tools/sv_pallet.py). paldea.json may add: `blockers` (oriented boxes [x, z, angle, half x, half z]),
## `water_grid` (+ water.bin, water surface heights), `wild` (the grass's Pokémon), `layer_repeats`. A water.glb in the
## folder is drawn as the water; placed objects named *_water0* / *waterfall* get the water shader.

static var land := "hisui_area01"            # folder under assets/sv/
static var layout_name := "layout.json"

var _boxes := {}            # Vector2i 16 m cell -> [[x, z, cos, sin, hx, hz]]
var _water_h := PackedFloat32Array()
var _wn := 0
var _wcell := 2.0

func _init() -> void:
	PDIR = "res://assets/sv/%s/" % land
	layout_file = "%s/%s" % [land, layout_name]

func _load_paldea() -> void:
	var first := P.is_empty()
	super._load_paldea()
	if not first:
		return
	for b in P.get("blockers", []):
		var c := cos(float(b[2])); var s := sin(float(b[2]))
		var r := maxf(float(b[3]), float(b[4]))
		var x := float(b[0]); var z := float(b[1])
		for cz in range(int(floor((z - r) / 16.0)), int(floor((z + r) / 16.0)) + 1):
			for cx in range(int(floor((x - r) / 16.0)), int(floor((x + r) / 16.0)) + 1):
				var k := Vector2i(cx, cz)
				if not _boxes.has(k):
					_boxes[k] = []
				_boxes[k].append([x, z, c, s, float(b[3]), float(b[4])])
	var wg = P.get("water_grid")
	if wg != null:
		_wn = int(wg[0]); _wcell = float(wg[1])
		var raw := FileAccess.get_file_as_bytes(PDIR + "water.bin")
		_water_h.resize(_wn * _wn)
		for i in _water_h.size():
			_water_h[i] = raw.decode_half(i * 2)

## Water surface height here (NAN where there's no water).
func water_at(x: float, z: float) -> float:
	if _wn == 0:
		return NAN
	var i := int(x / _wcell); var j := int(z / _wcell)
	if i < 0 or j < 0 or i >= _wn or j >= _wn:
		return NAN
	return _water_h[j * _wn + i]

func blocked_at(x: float, z: float) -> bool:
	if super.blocked_at(x, z):
		return true
	var w := water_at(x, z)
	if not is_nan(w) and height_at(x, z) < w - 0.3:
		return true                          # a lake or river deeper than ankle height
	for b in _boxes.get(Vector2i(int(floor(x / 16.0)), int(floor(z / 16.0))), []):
		var dx := x - float(b[0]); var dz := z - float(b[1])
		var u := dx * float(b[2]) + dz * float(b[3])
		var v := -dx * float(b[3]) + dz * float(b[2])
		if absf(u) < float(b[4]) and absf(v) < float(b[5]):
			return true
	return false

func _water() -> void:
	if not ResourceLoader.exists(PDIR + "water.glb"):
		super._water()
		return
	var w: Node3D = (load(PDIR + "water.glb") as PackedScene).instantiate()
	add_child(w)
	for m in w.find_children("*", "MeshInstance3D", true, false):
		(m as MeshInstance3D).material_override = _water_mat()

var _wmat: ShaderMaterial
## Legends Arceus' water meshes keep other data in their normals (flow), so the surface is lit as facing straight up.
func _water_mat() -> ShaderMaterial:
	if _wmat:
		return _wmat
	var sh := Shader.new()
	sh.code = """
shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled;
uniform vec4 color : source_color;
void fragment() {
	NORMAL = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
	ALBEDO = color.rgb;
	ALPHA = color.a;
	METALLIC = 0.2;
	ROUGHNESS = 0.08;
	SPECULAR = 0.6;
}
"""
	_wmat = ShaderMaterial.new()
	_wmat.shader = sh
	_wmat.set_shader_parameter("color", Color(0.12, 0.42, 0.62, 0.82))
	return _wmat

## Placed river / pond surfaces (ground_<area>_waterNN, waterfalls) get the water shader instead of their game material.
func _instance(name: String, xf: Array[Transform3D], range_m: float, shadows := true, use: Array = []) -> void:
	if not (name.contains("_water0") or name.contains("waterfall")):
		super._instance(name, xf, range_m, shadows, use)
		return
	for mesh in _meshes(name):
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.mesh = mesh
		mm.instance_count = xf.size()
		for i in xf.size():
			mm.set_instance_transform(i, xf[i])
		var mmi := MultiMeshInstance3D.new()
		mmi.multimesh = mm
		mmi.material_override = _water_mat()
		mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(mmi)
