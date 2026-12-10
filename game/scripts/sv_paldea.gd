extends "res://scripts/sv_field.gd"
## Twinleaf on real Paldea land: Cabo Poco and the start of Poco Path exactly as Scarlet builds them
## (tools/sv_paldea.py -> assets/sv/paldea/): the heightmap terrain, its ground painted from Scarlet's 60 ground
## materials by the splat map (two materials and their weights per metre, each repeating every 5 m), the tiles' own trees,
## Cabo Poco's garden plants and props at their real positions, and the ground plants (Poco Path's tall grass, flowers)
## scattered from the terrain's density maps. Twinleaf's houses, people and signs from cabo.json.
## Walking: anywhere the slope isn't too steep, above the sea, inside the region, not into houses or tree trunks.

var PDIR := "res://assets/sv/paldea/"   # la_hisui.gd points it at a Hisui area
const MAX_SLOPE := 1.1          # rise per metre you can walk up (~48 degrees)
const CHUNK := 64               # terrain / instance chunk size, metres

var P: Dictionary
var rx0 := 0
var rz0 := 0
var rw := 0
var rh := 0
var hdata := PackedFloat32Array()
var _trunks := {}               # Vector2i cell (4 m) -> [Vector2 trunk positions]
var _tall := {}                 # Vector2i cell (4 m) -> tall-grass clumps in it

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
	for k in P.get("plants", {}).get("list", {}):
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
	var nl := int(P.get("layers", 60))
	for k in nl:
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
uniform float reps[64];          // per-layer repeat (Legends Arceus' SplatST); 0 = repeat_m
varying vec3 wp;
varying vec3 wn;
void vertex() { wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz; wn = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz); }
// on steep ground the materials are projected from the side (no stretching down cliffs)
vec3 layer(float k) {
	float rm = reps[int(k)] > 0.0 ? reps[int(k)] : repeat_m;
	vec3 w = pow(abs(wn), vec3(4.0));
	w /= (w.x + w.y + w.z);
	vec3 c = texture(layers, vec3(wp.xz / rm, k)).rgb * w.y;
	if (w.y < 0.98) {
		c += texture(layers, vec3(wp.zy / rm, k)).rgb * w.x + texture(layers, vec3(wp.xy / rm, k)).rgb * w.z;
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
	var reps := PackedFloat32Array(); reps.resize(64)
	var lr: Array = P.get("layer_repeats", [])
	for k in lr.size():
		reps[k] = float(lr[k])
	mat.set_shader_parameter("reps", reps)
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
	var sky := ShaderMaterial.new()
	sky.shader = preload("res://shaders/sv_sky.gdshader")
	e.sky.sky_material = sky
	e.tonemap_mode = Environment.TONE_MAPPER_ACES
	e.tonemap_exposure = 0.9
	e.ambient_light_energy = 0.75
	e.fog_density = 0.0012
	e.fog_light_color = Color(0.66, 0.80, 0.95)
	e.fog_sky_affect = 0.1
	e.adjustment_enabled = true
	e.adjustment_saturation = 1.0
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
	# the raised garden beds: plants inside them stand on the beds' soil, not on the ground
	var beds: Array[Vector2] = []
	for name in P.instances.placed:
		if String(name).contains("_farm"):
			var e: Array = P.instances.placed[name]
			for k in int(e[1]):
				var o := int(e[0]) + k * 64
				beds.append(Vector2(blob.decode_float(o + 48), blob.decode_float(o + 56)))
	for name in P.instances.placed:
		var e: Array = P.instances.placed[name]
		var off := int(e[0]); var cnt := int(e[1])
		var xf: Array[Transform3D] = []
		for k in cnt:
			var o := off + k * 64
			var f := func(i): return blob.decode_float(o + i * 4)
			var b := Basis(Vector3(f.call(0), f.call(1), f.call(2)), Vector3(f.call(4), f.call(5), f.call(6)),
				Vector3(f.call(8), f.call(9), f.call(10)))
			var at := Vector3(f.call(12), f.call(13), f.call(14))
			if _settles(String(name)) and at.y - height_at(at.x, at.z) > 0.3:
				var in_bed := false
				for bd in beds:
					if bd.distance_to(Vector2(at.x, at.z)) < 2.2:
						in_bed = true
						break
				if not in_bed:
					# stood on a wall, terrace or windowsill that isn't in this scene: put it on the ground
					at.y = height_at(at.x, at.z)
			xf.append(Transform3D(b, at))
			if String(name).contains("hedge"):
				# Scarlet's garden hedge (4.35 x 3.4 m): solid, as its box turned with the instance (a bit inside the leaves)
				var ex := (b * Vector3(1.95, 0, 0)).abs() + (b * Vector3(0, 0, 1.5)).abs()
				_blockers.append(Rect2(at.x - ex.x, at.z - ex.z, ex.x * 2.0, ex.z * 2.0))
			if String(name).contains("tree") or String(name).contains("palm"):
				var cell := Vector2i(int(floor(f.call(12) / 4.0)), int(floor(f.call(14) / 4.0)))
				_trunks[cell] = _trunks.get(cell, []) + [Vector2(f.call(12), f.call(14))]
		var range_m := float(e[2]) if e.size() > 2 else (260.0 if String(name).contains("tree") else 120.0)
		_instance(String(name), xf, range_m)
	for name in P.instances.scatter:
		var e: Array = P.instances.scatter[name]
		var off := int(e[0]); var cnt := int(e[1])
		var xf: Array[Transform3D] = []
		var tall := String(name).begins_with("plants_me_main_grass")
		for k in cnt:
			var o := off + k * 20
			if tall:                     # encounter grass: count clumps per 4 m cell
				var c := Vector2i(int(floor(blob.decode_float(o) / 4.0)), int(floor(blob.decode_float(o + 8) / 4.0)))
				_tall[c] = int(_tall.get(c, 0)) + 1
			var s := blob.decode_float(o + 16)
			var b := Basis(Vector3.UP, blob.decode_float(o + 12)).scaled(Vector3(s, s, s))
			xf.append(Transform3D(b, Vector3(blob.decode_float(o), blob.decode_float(o + 4), blob.decode_float(o + 8))))
		_instance(String(name), xf, 70.0, false)

## Small plants and pots (not trees, hedges, lamps or garden beds) that should sit on whatever is under them.
func _settles(name: String) -> bool:
	if name.contains("tree") or name.contains("palm") or name.contains("hedge") or name.contains("light") \
			or name.contains("_farm"):
		return false
	return name.begins_with("plants_") or name.contains("pot_") or name.contains("bucket") or name.contains("bowl") \
		or name.contains("_plant")

## One MultiMesh per model and 64 m chunk, hidden beyond `range_m`.
func _instance(name: String, xf: Array[Transform3D], range_m: float, shadows := true, use: Array = []) -> void:
	var meshes := _meshes(name) if use.is_empty() else use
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
			cam.look_at(pos + Vector3(0, ZA_TARGET_Y, 0), Vector3.UP)

# --- wild Pokémon in the tall grass ----------------------------------------------------------------------------
## Scarlet shows wild Pokémon walking about in the grass. Which ones and how often: Route 201's Platinum table
## (data/encounters: slots 20/20/10/10/10/10/5/5/4/4/1/1 -> Starly 50 %, Bidoof 40 %, Kricketot 10 %, levels 2-3).
## The models are the Ultra Moon ones the partner uses (owner's pick for every Pokémon), at their real height.
## Walking into one starts an encounter; battles aren't built yet, so it says so and the Pokémon runs off.
const WILD := [
	{"dex": 396, "name": "STARLY", "w": 50, "h": 0.3, "speed": 1.4},
	{"dex": 399, "name": "BIDOOF", "w": 40, "h": 0.5, "speed": 0.8},
	{"dex": 401, "name": "KRICKETOT", "w": 10, "h": 0.3, "speed": 0.7},
]
const WILD_MAX := 6
var wild_max := WILD_MAX         # sv_world raises it: Pokémon roam the open land there
var wild_near := 12.0
var wild_far := 35.0
var wild_keep := 55.0
const TALL_MIN := 6                 # clumps that make a 4 m cell tall grass
var _wild: Array = []               # [{node, sp, target, wait, walking, offset, grow}]
var _wild_t := 2.0
var _wild_loading := false
var wild_every := 1.5               # seconds between spawns (sv_world: 0.4, Legends Arceus' busy fields)
var herd_chance := 0.0              # chance a spawn brings 1-2 more of the same species next to it (sv_world 0.35)
var _herd: Dictionary = {}          # {sp, spot, left}: the rest of a herd still to appear

func _process(dt: float) -> void:
	super._process(dt)
	if not _built:
		return
	if inside == "":
		_grow_plants(1)
	for w in _wild:
		(w.node as Node3D).visible = inside == String(w.get("cave", ""))
	if inside != "" or _busy:
		return
	_ball_chip()
	_wild_t -= dt
	if _wild_t <= 0.0:
		_wild_t = wild_every
		if use_spawners:
			_spawner_tick()
		else:
			_wild_spawn()
	for w in _wild.duplicate():
		if not w.get("water", false):          # water Pokémon swim on their own (sv_world _surf_wild)
			_wild_step(w, dt)

func _is_tall(x: float, z: float) -> bool:
	# tall grass = where Scarlet's encounter grass grows thickly
	for name in ["plants_me_main_grass01", "plants_me_main_grass02", "plants_me_main_grass03"]:
		if _density(name, x, z) > 0.45:
			return true
	return false

## Where a wild Pokémon may appear / wander: tall grass here; sv_world opens the whole land outside towns.
func _spawn_ok(x: float, z: float) -> bool:
	return _is_tall(x, z)

func _roam_ok(x: float, z: float) -> bool:
	return _is_tall(x, z)

func _wild_pick() -> Dictionary:
	var table: Array = P.get("wild", WILD)      # a town's own grass Pokémon (paldea.json "wild"), else Route 201's
	var r := randi() % 100
	for sp in table:
		r -= int(sp.w)
		if r < 0:
			return sp
	return table[0]

## Legends Arceus' spawners (its PlacementSpawner data, resident_release.gfpak): fixed points across the land, a median
## 17-29 m apart, each with a radius of 3-15 m and a count of Pokémon it keeps there: mostly 1, often 1-2, now and then a
## group of 4 of one species. A spawner fills when it comes into range and stays empty once its Pokémon are caught or
## beaten, until you've gone far away. Species: the table's weights (BaseProbability) times the time-of-day multiplier of
## Legends Arceus' slots (la_time.json: 0 = never at that time, e.g. Zubat only at night, Starly only by day).
var use_spawners := false
const SPAWN_CELL := 22.0
## Pokémon Shield's own spawner numbers (placement.gfpak, PlacementZone field 20, 2,088 spawners; [value, how many]):
## the radius they stand in (m) and how many each holds. Shield's appear distances (10-40 m, mostly 18) are a Switch-era
## draw range: here they appear within wild_far (Legends Arceus' open-world range) and, as in Shield, go 4 m further out.
const SHIELD_RADIUS := [[1.5, 35], [2.0, 29], [2.5, 86], [3.0, 70], [3.5, 47], [4.0, 137], [4.5, 40], [5.0, 186], [5.5, 22],
	[6.0, 228], [6.5, 18], [7.0, 64], [8.0, 579], [9.0, 41], [10.0, 33], [12.0, 84], [15.0, 29], [20.0, 35]]
const SHIELD_COUNT := [[1, 1371], [2, 674], [3, 8]]

static func _shield_pick(rng: RandomNumberGenerator, table: Array) -> float:
	var n := 0
	for e in table:
		n += int(e[1])
	var r := rng.randi() % n
	for e in table:
		r -= int(e[1])
		if r < 0:
			return float(e[0])
	return float(table[0][0])
var _spawners: Dictionary = {}        # "i,j" -> {c, r, left, group}
static var _la_time: Dictionary = {}

func _spawner_at(i: int, j: int) -> Dictionary:
	var key := "%d,%d" % [i, j]
	if _spawners.has(key):
		return _spawners[key]
	var rng := RandomNumberGenerator.new()
	rng.seed = hash(key + ":spawner")
	var sp := {}
	if rng.randf() < 0.8:
		var x := (i + rng.randf_range(0.15, 0.85)) * SPAWN_CELL
		var z := (j + rng.randf_range(0.15, 0.85)) * SPAWN_CELL
		var n := int(_shield_pick(rng, SHIELD_COUNT))
		if rng.randf() < 0.03:
			n = 4                                       # Legends Arceus' 4/4 groups of one species
		sp = {"key": key, "x": x, "z": z, "r": _shield_pick(rng, SHIELD_RADIUS), "n": n, "left": n, "group": {}, "ok": -1,
			"appear": wild_far, "keep": wild_far + 4.0}
	_spawners[key] = sp
	return sp

func _time_period() -> int:
	var h: int = Time.get_datetime_dict_from_system().hour
	if h >= 20 or h < 4:
		return 3
	if h < 10:
		return 0
	return 1 if h < 17 else 2

func _pick_timed() -> Dictionary:
	if _la_time.is_empty():
		var f := FileAccess.open("res://data/la_time.json", FileAccess.READ)
		_la_time = JSON.parse_string(f.get_as_text()) if f else {"_": 0}
	var t := _time_period()
	var sp := {}
	for _try in 12:
		sp = _wild_pick()
		var m: Array = _la_time.get(str(int(sp.dex)), [])
		if m.is_empty() or randf() < float(m[t]):
			return sp
	return sp

## Which Pokémon a spawner puts out (the open world's wild zones give each spawner its own table).
func _pick_for(_spawner: Dictionary) -> Dictionary:
	return _pick_timed()

func _spawner_tick() -> void:
	var ci := floori(pos.x / SPAWN_CELL)
	var cj := floori(pos.z / SPAWN_CELL)
	var reach := ceili(maxf(wild_far, 40.0) / SPAWN_CELL) + 1
	# far away: its Pokémon go and the spawner can fill again next time
	for key in _spawners.keys():
		var s: Dictionary = _spawners[key]
		if s.is_empty():
			if absi(int(key.get_slice(",", 0)) - ci) > reach + 3 or absi(int(key.get_slice(",", 1)) - cj) > reach + 3:
				_spawners.erase(key)
			continue
		if Vector2(s.x - pos.x, s.z - pos.z).length() > float(s.get("keep", wild_keep)):
			for w in _wild.duplicate():
				if w.get("spawner", "") == key:
					_wild_remove(w)
			_spawners.erase(key)
	if _wild_loading or _wild.size() >= wild_max:
		return
	# the nearest spawner in range that still has Pokémon to put out
	var best := {}
	var bd := 1e9
	for i in range(ci - reach, ci + reach + 1):
		for j in range(cj - reach, cj + reach + 1):
			var s := _spawner_at(i, j)
			if s.is_empty() or int(s.left) <= 0:
				continue
			var d := Vector2(s.x - pos.x, s.z - pos.z).length()
			if d >= bd or d < wild_near or d > float(s.appear):
				continue
			if int(s.ok) == -1:
				s.ok = 1 if _roam_ok(s.x, s.z) and not blocked_at(s.x, s.z) else 0
			if int(s.ok) == 1:
				bd = d
				best = s
	if best.is_empty():
		return
	var spot := Vector3.INF
	for _try in 10:
		var a := randf() * TAU
		var r := sqrt(randf()) * float(best.r)
		var x := float(best.x) + cos(a) * r
		var z := float(best.z) + sin(a) * r
		if _roam_ok(x, z) and not blocked_at(x, z):
			spot = Vector3(x, height_at(x, z), z)
			break
	best.left = int(best.left) - 1
	if spot == Vector3.INF:
		return
	var sp: Dictionary = best.group if int(best.n) == 4 and not best.group.is_empty() else _pick_for(best)
	best.group = sp
	var w := await _wild_put(sp, spot)
	if not w.is_empty():
		w["spawner"] = best.key
		w["home"] = Vector2(best.x, best.z)
		w["home_r"] = float(best.r) + 3.0

func _wild_spawn() -> void:
	# drop the ones left far behind
	for w in _wild.duplicate():
		if (w.node as Node3D).position.distance_to(pos) > wild_keep:
			_wild_remove(w)
	if _wild_loading or _wild.size() >= wild_max:
		return
	# a tall-grass cell 12 to 35 m away (or next to the herd that just appeared)
	var spot := Vector3.INF
	var herd_sp: Dictionary = {}
	if not _herd.is_empty():
		herd_sp = _herd.sp
		var c: Vector3 = _herd.spot
		_herd.left = int(_herd.left) - 1
		if int(_herd.left) <= 0:
			_herd = {}
		for _try in 10:
			var a := randf() * TAU
			var x := c.x + cos(a) * randf_range(1.5, 4.0)
			var z := c.z + sin(a) * randf_range(1.5, 4.0)
			if _roam_ok(x, z) and not blocked_at(x, z):
				spot = Vector3(x, height_at(x, z), z)
				break
	for _try in (0 if spot != Vector3.INF else 20):
		var a := randf() * TAU
		var r := randf_range(wild_near, wild_far)
		var x := pos.x + cos(a) * r
		var z := pos.z + sin(a) * r
		if _spawn_ok(x, z) and not blocked_at(x, z):
			spot = Vector3(x, height_at(x, z), z)
			break
	if spot == Vector3.INF:
		return
	var sp := herd_sp if not herd_sp.is_empty() else _wild_pick()
	if herd_sp.is_empty() and randf() < herd_chance and _wild.size() + 3 <= wild_max:
		_herd = {"sp": sp, "spot": spot, "left": 1 + randi() % 2}
	await _wild_put(sp, spot)

func _wild_put(sp: Dictionary, spot: Vector3) -> Dictionary:
	_wild_loading = true
	var path: String = await ModelCache.fetch(ModelCache.key_for(int(sp.dex)))
	_wild_loading = false
	if path == "" or not is_inside_tree():
		return {}
	var pm := PokemonModel.new()
	add_child(pm)
	if not pm.load_model(path):
		pm.queue_free()
		return {}
	_lit(pm)
	var b := pm.visible_aabb()
	var roll := randi() % 256               # this one's own size (Scarlet / Z-A: between the species' MinScale and MaxScale)
	var s := BattleRules.world_scale(pm, int(sp.dex), roll, b)
	var w := {"node": pm, "sp": sp, "target": spot, "wait": randf_range(0.5, 3.0), "walking": false,
		"offset": -pm.mesh_floor() * s, "scale": s, "grow": 0.0, "roll": roll, "h": b.size.y * s}
	pm.scale = Vector3.ONE * 0.001
	pm.rotation.y = randf() * TAU
	_wild_anim(w, "field_00")
	w.offset = -pm.posed_floor() * s          # in its standing pose (some bind poses are mid-flight)
	pm.position = spot + Vector3(0, w.offset, 0)
	_wild.append(w)
	return w

func _wild_anim(w: Dictionary, name: String) -> void:
	var pm: PokemonModel = w.node
	var ms := pm.motions()
	if not ms.has(name):
		name = "field_00" if ms.has("field_00") else "battle_00"
	if pm.motion != name and ms.has(name):
		pm.play(name)

func _wild_step(w: Dictionary, dt: float) -> void:
	var pm: PokemonModel = w.node
	if w.grow < 1.0:                    # pops up out of the grass
		w.grow = minf(1.0, w.grow + dt / 0.4)
		pm.scale = Vector3.ONE * float(w.scale) * w.grow
	var here := pm.position - Vector3(0, w.offset, 0)
	var to_me := Vector2(pos.x - here.x, pos.z - here.z)
	if to_me.length() < 0.6 + float(w.get("h", 0.5)) * 0.6 and battle == null:
		_wild_meet(w)
		return
	if to_me.length() < 6.0 and not w.walking:            # it has noticed you
		pm.rotation.y = lerp_angle(pm.rotation.y, atan2(to_me.x, to_me.y), 1.0 - exp(-4.0 * dt))
	if not w.walking:
		w.wait -= dt
		if w.wait > 0.0:
			return
		for _try in 8:
			var a := randf() * TAU
			var r := randf_range(1.5, 5.0)
			var t := here + Vector3(cos(a) * r, 0, sin(a) * r)
			if w.has("home") and Vector2(t.x, t.z).distance_to(w.home) > float(w.home_r):
				continue                    # stays around its spawner, as in Legends Arceus
			if _roam_ok(t.x, t.z) and not blocked_at(t.x, t.z) \
					and absf(height_at(t.x, t.z) - here.y) < 0.8 * r + 0.3:
				w.target = t
				w.walking = true
				_wild_anim(w, "field_02")
				return
		w.wait = randf_range(1.0, 3.0)
		return
	var d := Vector2(w.target.x - here.x, w.target.z - here.z)
	if d.length() < 0.1:
		w.walking = false
		w.wait = randf_range(1.5, 5.0)
		_wild_anim(w, "field_00")
		return
	var step := d.normalized() * minf(float(w.sp.speed) * dt, d.length())
	var nx := here.x + step.x
	var nz := here.z + step.y
	pm.position = Vector3(nx, height_at(nx, nz) + w.offset, nz)
	pm.rotation.y = lerp_angle(pm.rotation.y, atan2(d.x, d.y), 1.0 - exp(-8.0 * dt))

## Walking into a wild Pokémon starts a real-time battle right there (rt_battle.gd, Legends Z-A's way).
var battle: RtBattle

func _wild_level(w: Dictionary) -> int:
	return randi_range(int(w.sp.get("min", 2)), int(w.sp.get("max", 3)))

func _wild_meet(w: Dictionary, line := "", mon := {}) -> void:
	if battle != null or get("flying") == true or get("gliding") == true or (get("surfing") == true and not w.get("water", false)):
		return
	_wild.erase(w)
	w.node.scale = Vector3.ONE * float(w.scale)
	TouchControls.hide_chip("ball")
	TouchControls.hide_chip("talk")
	TouchControls.hide_chip("door")
	_play("idle")
	battle = RtBattle.begin(self, w, _wild_level(w), line, mon)
	battle.finished.connect(func(result: String):
		battle = null
		var pm: Node3D = w.node
		if is_instance_valid(pm) and result == "run":
			var tw := create_tween()
			tw.tween_property(pm, "scale", Vector3.ONE * 0.001, 0.4)
			tw.tween_callback(pm.queue_free)
		elif is_instance_valid(pm) and result != "lose":
			pm.queue_free()
		elif is_instance_valid(pm):
			pm.queue_free())

## A battle with a trainer standing in the field (Gym Leaders): their team one after another; win and they're beaten
## for good (Save "beaten"), Gym Leaders hand over their badge.
func trainer_battle(tr: Dictionary, node: Node3D) -> void:
	if battle != null:
		return
	TouchControls.hide_chip("ball")
	TouchControls.hide_chip("talk")
	TouchControls.hide_chip("door")
	_play("idle")
	_busy = false
	battle = RtBattle.begin_trainer(self, tr, node)
	var result: String = await battle.finished
	battle = null
	if result == "win":
		var beaten: Array = Save.data.get("beaten", [])
		if not beaten.has(String(tr.id)):
			beaten.append(String(tr.id))
		Save.data["beaten"] = beaten
		var badge := String(tr.get("badge", ""))
		if badge != "":
			var have: Array = Save.data.get("badges", [])
			if not have.has(badge):
				have.append(badge)
			Save.data["badges"] = have
		Save.save_game()
		if is_instance_valid(node):
			await _say(tr.get("win", ["You win!"]))
			if badge != "":
				se("seq_fanfa5")
				await _say(["{PLAYER} received the %s!" % badge])

## Before a battle a ball can be thrown at a wild Pokémon nearby (Z-A): from behind, while it isn't looking, the
## catch gets a bonus; if it breaks free, it battles you.
func _near_wild() -> Dictionary:
	var best := {}
	var bd := 12.0
	for w in _wild:
		var d := Vector2(w.node.position.x - pos.x, w.node.position.z - pos.z).length()
		if d < bd and float(w.grow) >= 1.0:
			bd = d
			best = w
	return best

func _ball_chip() -> void:
	if battle != null or get("flying") == true:
		TouchControls.hide_chip("ball")
		return
	var has := false
	for b in [4, 3, 2, 1]:
		if int(Save.data.get("bag", {}).get(str(b), 0)) > 0:
			has = true
	var w := _near_wild()
	if has and not w.is_empty() and Save.data.get("party", []).size() > 0:
		if not TouchControls.has_chip("ball"):
			TouchControls.show_chip("ball", "Throw ball", _throw_free)
	elif TouchControls.has_chip("ball"):
		TouchControls.hide_chip("ball")

func _throw_free() -> void:
	var w := _near_wild()
	if w.is_empty() or battle != null or _busy:
		return
	var ball := 4
	for b in [4, 3, 2, 1]:
		if int(Save.data.get("bag", {}).get(str(b), 0)) > 0:
			ball = b
			break
	TouchControls.hide_chip("ball")
	_wild.erase(w)
	_busy = true
	_play("idle")
	var pm: Node3D = w.node
	var to_me := Vector2(pos.x - pm.position.x, pos.z - pm.position.z).normalized()
	var facing := Vector2(sin(pm.rotation.y), cos(pm.rotation.y))
	var bonus := 2.0 if facing.dot(to_me) < 0.0 else 1.0          # Z-A's back strike
	BattleRules.init()
	var mon := BattleRules.wild_mon(int(w.sp.dex), _wild_level(w))
	var b := BattleRules.make(mon, true)
	var caught := await RtBattle.throw_at(self, pm, float(w.offset), float(w.sp.get("h", 0.5)), b, ball, bonus, self)
	_busy = false
	if caught:
		RtBattle.add_caught(mon, ball)
		Save.save_game()
		await _say(["Gotcha! %s was caught!" % Save.display_name(mon) + (" (A surprise throw from behind!)" if bonus > 1.0 else ""),
			("%s joined your team." if Save.data.party.has(mon) else "%s was sent to the box.") % Save.display_name(mon)])
		pm.queue_free()
		return
	_wild_meet(w, "Oh no! The wild %s broke free and noticed you!" % Save.display_name(mon), mon)

## Losing every battle: back home, everyone healed.
func blackout() -> void:
	var tw := create_tween()
	tw.tween_property(_fade, "color:a", 1.0, 0.5)
	await tw.finished
	var sp: Array = L.spawn
	pos = Vector3(float(sp[0]), 0.0, float(sp[2]))
	pos.y = height_at(pos.x, pos.z)
	player.position = pos
	_update_camera(1.0)
	await get_tree().create_timer(0.4).timeout
	tw = create_tween()
	tw.tween_property(_fade, "color:a", 0.0, 0.5)

func _wild_remove(w: Dictionary) -> void:
	_wild.erase(w)
	var pm: PokemonModel = w.node
	var tw := create_tween()
	tw.tween_property(pm, "scale", Vector3.ONE * 0.001, 0.3)
	tw.tween_callback(pm.queue_free)

## The Ultra Moon materials are drawn "unshaded" with the 3DS's raw colours, right for the DS-style field and the intro
## but pale and flat in a sunlit Paldea: here they're lit by the sun and the sky like everything else, with their colours
## turned from the screen's colour space into Godot's light space (so a brown Bidoof stays brown).
var _lit_shaders := {}

func _lit(pm: Node3D) -> void:
	for mi in pm.find_children("*", "MeshInstance3D", true, false):
		var m := mi as MeshInstance3D
		for i in m.mesh.get_surface_count():
			var sm := m.get_surface_override_material(i) as ShaderMaterial
			if sm == null or sm.shader == null or not sm.shader.code.contains("unshaded"):
				continue
			var key := sm.shader.get_rid()
			if not _lit_shaders.has(key):
				var sh := Shader.new()
				sh.code = sm.shader.code.replace("unshaded, ", "").replace("ALBEDO = prev.rgb;",
					"ALBEDO = pow(clamp(prev.rgb, 0.0, 1.0), vec3(2.2));\n\tROUGHNESS = 0.75;")
				_lit_shaders[key] = sh
			sm.shader = _lit_shaders[key]      # in place: PokemonModel keeps animating these materials' eye / mouth UVs

# --- ground plants, grown around the player ---------------------------------------------------------------------
## Scarlet doesn't store its grass and flowers as a list: each terrain tile has a density map per ground plant (one byte
## a ~0.49 m texel) and the game grows them near the camera. Each plant's settings (tools/sv_paldea.py plant_fields):
## draw distance, the most / fewest clumps per texel at full density, the clumps' scale range. Same here: the region's
## density grids (plants.bin) are grown in 16 m chunks inside each plant's draw distance, nearest first, ~3 ms of
## building a frame. Phone budget: every clump within 30 m, a third of them beyond (the rest sit in a second MultiMesh that hides
## past 30 m).
const PCHUNK := 16.0
const NEAR_FULL := 30.0
var _grids := {}                # plant -> PackedByteArray (gx x gz)
var _gx := 0
var _gz := 0
var _texel := 0.5
var _pchunks := {}              # "<plant>|cx|cz" -> [MultiMeshInstance3D]
var _pmeshes := {}              # plant -> meshes
var _grow_t := 0.0
var _grow_queue: Array = []

func _load_plants() -> void:
	var info: Dictionary = P.get("plants", {})
	if info.is_empty():
		return
	_gx = int(info.size[0]); _gz = int(info.size[1]); _texel = float(info.texel)
	var blob := FileAccess.get_file_as_bytes(PDIR + "plants.bin")
	for name in info.list:
		var d: Array = info.list[name].data
		var z := blob.slice(int(d[0]), int(d[0]) + int(d[1]))
		_grids[name] = z.decompress(_gx * _gz, FileAccess.COMPRESSION_DEFLATE)
		_pmeshes[name] = _meshes(String(name))

func _density(name: String, x: float, z: float) -> float:
	var g: PackedByteArray = _grids.get(name, PackedByteArray())
	if g.is_empty():
		return 0.0
	var i := int((x - rx0) / _texel)
	var j := int((z - rz0) / _texel)
	if i < 0 or j < 0 or i >= _gx or j >= _gz:
		return 0.0
	return g[j * _gx + i] / 255.0

## Keep the chunks inside each plant's draw distance built, the rest freed. `budget` = chunks to build this frame.
func _grow_plants(budget: int) -> void:
	if _grids.is_empty():
		_load_plants()
		if _grids.is_empty():
			return
		_plan_chunks()                             # everything close by before the first picture
		while not _grow_queue.is_empty() and float(_grow_queue[0][3]) < 40.0:
			var job: Array = _grow_queue.pop_front()
			_pchunks[key_of(String(job[0]), int(job[1]), int(job[2]))] = _build_chunk(String(job[0]), int(job[1]), int(job[2]))
		_grow_t = 0.3
	_grow_t -= get_process_delta_time()
	if _grow_t <= 0.0:
		_grow_t = 0.3
		_plan_chunks()
	var until := Time.get_ticks_usec() + budget * 3000      # ~3 ms a frame, at least one chunk
	while not _grow_queue.is_empty():
		var job: Array = _grow_queue.pop_front()
		var key := "%s|%d|%d" % [job[0], job[1], job[2]]
		if not _pchunks.has(key):
			_pchunks[key] = _build_chunk(String(job[0]), int(job[1]), int(job[2]))
		if Time.get_ticks_usec() > until:
			break

func _plan_chunks() -> void:
	var want := {}
	var jobs := []
	var me := Vector2(pos.x, pos.z)
	for name in _grids:
		var r := float(P.plants.list[name].range)
		var c0 := Vector2i(int(floor((me.x - r) / PCHUNK)), int(floor((me.y - r) / PCHUNK)))
		var c1 := Vector2i(int(floor((me.x + r) / PCHUNK)), int(floor((me.y + r) / PCHUNK)))
		for cz in range(c0.y, c1.y + 1):
			for cx in range(c0.x, c1.x + 1):
				var d := me.distance_to(Vector2((cx + 0.5) * PCHUNK, (cz + 0.5) * PCHUNK))
				if d > r + PCHUNK * 0.75:
					continue
				var key := "%s|%d|%d" % [name, cx, cz]
				want[key] = true
				if not _pchunks.has(key):
					jobs.append([name, cx, cz, d])
	for key in _pchunks.keys():                   # leave a margin before freeing, so chunks don't flicker at the edge
		if not want.has(key):
			var parts := String(key).split("|")
			var r := float(P.plants.list[parts[0]].range)
			var d := me.distance_to(Vector2((int(parts[1]) + 0.5) * PCHUNK, (int(parts[2]) + 0.5) * PCHUNK))
			if d > r + PCHUNK * 1.5:
				for n in _pchunks[key]:
					(n as Node).queue_free()
				_pchunks.erase(key)
	jobs.sort_custom(func(a, b): return a[3] < b[3])
	_grow_queue = jobs

func _build_chunk(name: String, cx: int, cz: int) -> Array:
	var info: Dictionary = P.plants.list[name]
	var most := float(info.most)
	var fewest := float(info.fewest)
	var smin := float(info.scale[0])
	var smax := float(info.scale[1])
	var g: PackedByteArray = _grids[name]
	var origin := Vector3((cx + 0.5) * PCHUNK, 0.0, (cz + 0.5) * PCHUNK)
	var rng := RandomNumberGenerator.new()
	rng.seed = hash(key_of(name, cx, cz))
	var core := PackedFloat32Array()
	var extra := PackedFloat32Array()
	var i0 := maxi(int((cx * PCHUNK - rx0) / _texel), 0)
	var i1 := mini(int(((cx + 1) * PCHUNK - rx0) / _texel), _gx)
	var j0 := maxi(int((cz * PCHUNK - rz0) / _texel), 0)
	var j1 := mini(int(((cz + 1) * PCHUNK - rz0) / _texel), _gz)
	var sea := float(P.sea) + 0.2
	for j in range(j0, j1):
		var row := j * _gx
		for i in range(i0, i1):
			var v := g[row + i]
			if v == 0:
				continue
			var n := int(floor(v / 255.0 * rng.randf_range(fewest, most) + rng.randf()))
			for _k in n:
				var x := rx0 + (i + rng.randf()) * _texel
				var z := rz0 + (j + rng.randf()) * _texel
				var y := height_at(x, z)
				if y < sea:
					continue
				var a := rng.randf() * TAU
				var sc := rng.randf_range(smin, smax)
				var c := cos(a) * sc
				var sn := sin(a) * sc
				var arr := core if rng.randf() < 0.34 else extra
				arr.append_array([c, 0.0, sn, x - origin.x, 0.0, sc, 0.0, y, -sn, 0.0, c, z - origin.z])
	var out := []
	for pair in [[core, float(info.range)], [extra, NEAR_FULL]]:
		var buf: PackedFloat32Array = pair[0]
		if buf.is_empty():
			continue
		for mesh in _pmeshes.get(name, []):
			var mm := MultiMesh.new()
			mm.transform_format = MultiMesh.TRANSFORM_3D
			mm.mesh = mesh
			mm.instance_count = buf.size() / 12
			mm.buffer = buf
			var mmi := MultiMeshInstance3D.new()
			mmi.multimesh = mm
			mmi.position = origin
			mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			mmi.visibility_range_end = float(pair[1]) + PCHUNK * 0.5
			add_child(mmi)
			out.append(mmi)
	return out

func key_of(name: String, cx: int, cz: int) -> String:
	return "%s|%d|%d" % [name, cx, cz]
