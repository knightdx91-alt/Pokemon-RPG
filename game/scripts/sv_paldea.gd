extends "res://scripts/sv_field.gd"
## Twinleaf on real Paldea land: Cabo Poco and the start of Poco Path exactly as Scarlet builds them
## (tools/sv_paldea.py -> assets/sv/paldea/): the heightmap terrain, its ground painted from Scarlet's 60 ground
## materials by the splat map (two materials and their weights per metre, each repeating every 5 m), the tiles' own trees,
## Cabo Poco's garden plants and props at their real positions, and the ground plants (Poco Path's tall grass, flowers)
## scattered from the terrain's density maps. Twinleaf's houses, people and signs from cabo.json.
## Walking: anywhere the slope isn't too steep, above the sea, inside the region, not into houses or tree trunks.

const PDIR := "res://assets/sv/paldea/"
const MAX_SLOPE := 1.1          # rise per metre you can walk up (~48 degrees)
const CHUNK := 64               # terrain / instance chunk size, metres

var P: Dictionary
var rx0 := 0
var rz0 := 0
var rw := 0
var rh := 0
var hdata := PackedFloat32Array()
var _trunks := {}               # Vector2i cell (4 m) -> [Vector2 trunk positions]

func _init() -> void:
	layout_file = "paldea/cabo.json"

func _load_paldea() -> void:
	if not P.is_empty():
		return
	P = JSON.parse_string(FileAccess.get_file_as_string(PDIR + "paldea.json"))
	var r: Array = P.region
	rx0 = int(r[0]); rz0 = int(r[2]); rw = int(r[1]) - rx0; rh = int(r[3]) - rz0
	var raw := FileAccess.get_file_as_bytes(PDIR + "heights.bin")
	hdata.resize((rw + 1) * (rh + 1))
	for i in hdata.size():
		hdata[i] = raw.decode_half(i * 2)

func extra_models() -> Array:
	_load_paldea()
	var out := super.extra_models()
	for k in P.instances.placed:
		out.append(k)
	for k in P.instances.scatter:
		out.append(k)
	return out

func height_at(x: float, z: float) -> float:
	if hdata.is_empty():
		return 0.0
	var fx := clampf(x - rx0, 0.0, rw - 0.001)
	var fz := clampf(z - rz0, 0.0, rh - 0.001)
	var i := int(fx); var j := int(fz)
	var u := fx - i; var v := fz - j
	var w := rw + 1
	var a := hdata[j * w + i]; var b := hdata[j * w + i + 1]
	var c := hdata[(j + 1) * w + i]; var d := hdata[(j + 1) * w + i + 1]
	return lerpf(lerpf(a, b, u), lerpf(c, d, u), v)

func blocked_at(x: float, z: float) -> bool:
	if x < rx0 + 2 or z < rz0 + 2 or x > rx0 + rw - 2 or z > rz0 + rh - 2:
		return true
	var h := height_at(x, z)
	if h < float(P.sea) + 0.25:
		return true                      # the sea
	for r in _blockers:
		if (r as Rect2).has_point(Vector2(x, z)):
			return true
	var cell := Vector2i(int(floor(x / 4.0)), int(floor(z / 4.0)))
	for dz in range(-1, 2):
		for dx in range(-1, 2):
			for t in _trunks.get(cell + Vector2i(dx, dz), []):
				if (t as Vector2).distance_to(Vector2(x, z)) < 1.0:
					return true
	return false

func _free(p: Vector3) -> bool:
	if not super._free(p):
		return false
	# too steep to walk up or down
	return absf(height_at(p.x, p.z) - height_at(pos.x, pos.z)) <= MAX_SLOPE * maxf(Vector2(p.x - pos.x, p.z - pos.z).length(), 0.05) + 0.02

# --- ground ---------------------------------------------------------------------------------------------------

func _ground() -> void:
	_load_paldea()
	var splat_img: Image = (load(PDIR + "splat.png") as Texture2D).get_image()
	splat_img.decompress()
	var splat := ImageTexture.create_from_image(splat_img)
	var strip: Image = (load(PDIR + "layers.png") as Texture2D).get_image()
	strip.decompress()
	strip.convert(Image.FORMAT_RGBA8)
	var layers: Array[Image] = []
	for k in 60:
		var im := strip.get_region(Rect2i(0, 256 * k, 256, 256))
		im.generate_mipmaps()
		layers.append(im)
	var arr := Texture2DArray.new()
	arr.create_from_images(layers)
	var sh := Shader.new()
	sh.code = """
shader_type spatial;
// Scarlet's terrain: per metre two of 60 ground materials and their weights (splat R, G = layers, B, A = weights),
// each material repeating every 5 m. Blended between the four nearest splat texels so edges are soft.
uniform sampler2DArray layers : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D splat : filter_nearest;
uniform vec2 origin;
uniform vec2 size;
uniform float repeat_m = 5.0;
varying vec3 wp;
varying vec3 wn;
void vertex() { wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz; wn = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz); }
// on steep ground the materials are projected from the side (no stretching down cliffs)
vec3 layer(float k) {
	vec3 w = pow(abs(wn), vec3(4.0));
	w /= (w.x + w.y + w.z);
	vec3 c = texture(layers, vec3(wp.xz / repeat_m, k)).rgb * w.y;
	if (w.y < 0.98) {
		c += texture(layers, vec3(wp.zy / repeat_m, k)).rgb * w.x + texture(layers, vec3(wp.xy / repeat_m, k)).rgb * w.z;
	}
	return c;
}
vec3 texel(ivec2 c, vec2 uv) {
	vec4 s = texelFetch(splat, clamp(c, ivec2(0), ivec2(size) - 1), 0);
	vec3 a = layer(floor(s.r * 255.0 + 0.5));
	vec3 b = layer(floor(s.g * 255.0 + 0.5));
	return (a * s.b + b * s.a) / max(s.b + s.a, 0.001);
}
void fragment() {
	vec2 uv = wp.xz / repeat_m;
	vec2 f = wp.xz - origin - 0.5;
	ivec2 c = ivec2(floor(f));
	vec2 t = fract(f);
	vec3 col = mix(mix(texel(c, uv), texel(c + ivec2(1, 0), uv), t.x),
	               mix(texel(c + ivec2(0, 1), uv), texel(c + ivec2(1, 1), uv), t.x), t.y);
	ALBEDO = col;
	ROUGHNESS = 0.92;
}
"""
	var mat := ShaderMaterial.new()
	mat.shader = sh
	mat.set_shader_parameter("layers", arr)
	mat.set_shader_parameter("splat", splat)
	mat.set_shader_parameter("origin", Vector2(rx0, rz0))
	mat.set_shader_parameter("size", Vector2(rw, rh))
	mat.set_shader_parameter("repeat_m", float(P.get("layer_repeat", 5.0)))
	# mesh: 2 m grid in 64 m chunks (frustum culling); heights from the 1 m corner grid
	var step := 2
	for cz in range(0, rh, CHUNK):
		for cx in range(0, rw, CHUNK):
			var st := SurfaceTool.new()
			st.begin(Mesh.PRIMITIVE_TRIANGLES)
			var n := CHUNK / step + 1
			for j in n:
				for i in n:
					var x := mini(cx + i * step, rw); var z := mini(cz + j * step, rh)
					st.add_vertex(Vector3(rx0 + x, hdata[z * (rw + 1) + x], rz0 + z))
			for j in n - 1:
				for i in n - 1:
					var a := j * n + i
					st.add_index(a); st.add_index(a + 1); st.add_index(a + n)
					st.add_index(a + 1); st.add_index(a + n + 1); st.add_index(a + n)
			st.generate_normals()
			var mi := MeshInstance3D.new()
			mi.mesh = st.commit()
			mi.material_override = mat
			add_child(mi)

func _environment() -> void:
	super._environment()
	var e := _env.environment
	# A clear, sunny Paldea day: deep blue sky, warm sun, shadows lifted by the sky light (Scarlet's shadows are soft and
	# bluish, never black), a little haze in the distance that doesn't grey out the sky.
	var sm := e.sky.sky_material as ProceduralSkyMaterial
	sm.sky_top_color = Color(0.16, 0.42, 0.86)
	sm.sky_horizon_color = Color(0.62, 0.80, 0.97)
	sm.ground_horizon_color = Color(0.62, 0.80, 0.97)
	sm.ground_bottom_color = Color(0.50, 0.70, 0.90)      # below the horizon, past the sea plane: the far sea's colour
	e.tonemap_mode = Environment.TONE_MAPPER_ACES
	e.tonemap_exposure = 0.9
	e.ambient_light_energy = 0.75
	e.fog_density = 0.0012
	e.fog_light_color = Color(0.66, 0.80, 0.95)
	e.fog_sky_affect = 0.1
	e.adjustment_enabled = true
	e.adjustment_saturation = 1.08
	_sun.light_energy = 1.15
	_sun.light_color = Color(1.0, 0.95, 0.86)
	_sun.directional_shadow_max_distance = 80.0

func _water() -> void:
	var pm := PlaneMesh.new()
	pm.size = Vector2(rw + 1600, rh + 1600)   # reaches past the camera's 400 m far plane from any edge
	var mi := MeshInstance3D.new()
	mi.mesh = pm
	mi.position = Vector3(rx0 + rw * 0.5, float(P.sea), rz0 + rh * 0.5)
	mi.material_override = SvAssets.water_material(Color(0.12, 0.42, 0.62, 0.82))
	add_child(mi)

# --- trees, props, ground plants ------------------------------------------------------------------------------

func _trees() -> void:
	var blob := FileAccess.get_file_as_bytes(PDIR + "instances.bin")
	for name in P.instances.placed:
		var e: Array = P.instances.placed[name]
		var off := int(e[0]); var cnt := int(e[1])
		var xf: Array[Transform3D] = []
		for k in cnt:
			var o := off + k * 64
			var f := func(i): return blob.decode_float(o + i * 4)
			var b := Basis(Vector3(f.call(0), f.call(1), f.call(2)), Vector3(f.call(4), f.call(5), f.call(6)),
				Vector3(f.call(8), f.call(9), f.call(10)))
			xf.append(Transform3D(b, Vector3(f.call(12), f.call(13), f.call(14))))
			if String(name).contains("tree") or String(name).contains("palm"):
				var cell := Vector2i(int(floor(f.call(12) / 4.0)), int(floor(f.call(14) / 4.0)))
				_trunks[cell] = _trunks.get(cell, []) + [Vector2(f.call(12), f.call(14))]
		_instance(String(name), xf, 260.0 if String(name).contains("tree") else 120.0)
	for name in P.instances.scatter:
		var e: Array = P.instances.scatter[name]
		var off := int(e[0]); var cnt := int(e[1])
		var xf: Array[Transform3D] = []
		for k in cnt:
			var o := off + k * 20
			var s := blob.decode_float(o + 16)
			var b := Basis(Vector3.UP, blob.decode_float(o + 12)).scaled(Vector3(s, s, s))
			xf.append(Transform3D(b, Vector3(blob.decode_float(o), blob.decode_float(o + 4), blob.decode_float(o + 8))))
		_instance(String(name), xf, 70.0, false)

## One MultiMesh per model and 64 m chunk, hidden beyond `range_m`.
func _instance(name: String, xf: Array[Transform3D], range_m: float, shadows := true) -> void:
	var meshes := _meshes(name)
	if meshes.is_empty() or xf.is_empty():
		return
	var chunks := {}
	for t in xf:
		var key := Vector2i(int(floor(t.origin.x / CHUNK)), int(floor(t.origin.z / CHUNK)))
		if not chunks.has(key):
			chunks[key] = []
		chunks[key].append(t)
	for key in chunks:
		var list: Array = chunks[key]
		for mesh in meshes:
			var mm := MultiMesh.new()
			mm.transform_format = MultiMesh.TRANSFORM_3D
			mm.mesh = mesh
			mm.instance_count = list.size()
			for i in list.size():
				mm.set_instance_transform(i, list[i])
			var mmi := MultiMeshInstance3D.new()
			mmi.multimesh = mm
			mmi.visibility_range_end = range_m
			if not shadows:              # ground plants: blades shading each other made the fields dark
				mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			mmi.visibility_range_end_margin = 10.0
			# no fade: on the Mobile renderer (the phone) FADE_SELF left these invisible, drawing only their shadows
			add_child(mmi)

func _scatter(_tiles: Array, _models: Array, _per: int, _smin: float, _smax: float, _tint: Color) -> void:
	pass          # ground plants come from the terrain's density maps (_trees)

func _update_camera(dt: float) -> void:
	super._update_camera(dt)
	if inside == "":                     # stay above the hills between the camera and the player
		var floor_y := height_at(cam.position.x, cam.position.z) + 0.8
		if cam.position.y < floor_y:
			cam.position.y = floor_y
			cam.look_at(pos + Vector3(0, 1.3, 0), Vector3.UP)
