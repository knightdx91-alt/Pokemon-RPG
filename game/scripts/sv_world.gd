extends "res://scripts/sv_paldea.gd"
## The open world (WORLD_PLAN.md): one planet of 512 m tiles (tools/world_tiles.py), streamed around the player.
## data/world.json lists the tiles (with a version hash each), the regions, fly points and grass settings; each tile is one
## file (world/v<N>/<tx>_<tz>.wt in the public R2 bucket, cached in user://world/v<N>/): heights, coarser heights, water,
## ground layers (Scarlet's 60), trees, grass densities. A tile with no file is open sea.
## Everything Scarlet-land does (terrain shader, trees as MultiMeshes, grass grown near the player, wild Pokémon, sky)
## is inherited from sv_paldea.gd; only where the data comes from changes. Ground near the player is 2 m detail, the
## rest 8 m. Scene coordinates = world metres (no floating origin yet: Kanto is +-1 km; needed once flying crosses oceans).

const WORLD := "res://data/world.json"
const BASE := "https://pub-dfcaaedee0214c4c9d3110a38de815f8.r2.dev/world/v%d/"
const LOAD_R := 1100.0              # tiles whose nearest point is within this are kept loaded
const NEAR_R := 260.0               # ground pieces this close get 2 m detail
const PIECE := 128                  # ground piece size, metres
const KANTO_WILD := [               # where no route's table applies (Route 1's)
	{"dex": 16, "name": "PIDGEY", "w": 50, "h": 0.3, "speed": 1.4},
	{"dex": 19, "name": "RATTATA", "w": 40, "h": 0.3, "speed": 1.6},
	{"dex": 10, "name": "CATERPIE", "w": 10, "h": 0.3, "speed": 0.5},
]

var Wd: Dictionary
var T := 512
var _tiles := {}                    # Vector2i -> {h, water, plants, nodes, pieces{Vector2i: [MeshInstance3D, detail]}}
var _fetching := {}
var _layers_tex: Texture2DArray
var _shader: Shader
var _sea: MeshInstance3D
var _floor: MeshInstance3D
var _stream_t := 0.0
var _piece_queue: Array = []

func _init() -> void:
	layout_file = "world_layout.json"
	INTERIORS = {}
	Wd = JSON.parse_string(FileAccess.get_file_as_string(WORLD))
	T = int(Wd.tile)

# --- the data ---------------------------------------------------------------------------------------------------

func _load_paldea() -> void:
	if not P.is_empty():
		return
	var plist := {}
	for k in Wd.plants:
		plist[k] = Wd.plants[k]
	P = {"sea": 0.0, "plants": {"list": plist, "texel": 0.5}, "instances": {"placed": {}, "scatter": {}},
		"wild": KANTO_WILD, "layer_repeat": 5.0}
	rx0 = -100000; rz0 = -100000; rw = 200000; rh = 200000

## The story's people the Let's Go layout doesn't carry: Professor Oak in his lab (as in sv_pallet.gd).
var _story_people := false
func people_models() -> Array:
	if not _story_people:
		_story_people = true
		var people: Array = L.get("people", [])
		people.append({"id": "PROF_OAK", "model": "npc_oak3", "room": "town001_t001r03", "pos": [-0.4, 0.0, -1.6], "heading": 0.0,
			"wander": false, "lines": ["Oak: Ah, {PLAYER}! Come in, come in.",
			"Oak: Route 1 runs north out of town, all the way to Viridian City. Take your partner and see what's out there!"]})
		L["people"] = people
	var out: Array = super.people_models()
	if not out.has("npc_oak3"):
		out = out + ["npc_oak3"]
	return out

func extra_models() -> Array:
	_load_paldea()
	_rooms()
	var out := ["plants_me_main_grass01", "plants_me_level_grass01"] + people_models()
	for k in INTERIORS:
		if not out.has(INTERIORS[k].model):
			out.append(INTERIORS[k].model)
	for d in L.get("decor", []):
		if not out.has(String(d.model)):
			out.append(String(d.model))
	for name in ["plants_me_tree_oak02", "plants_me_tree_beech04", "plants_me_tree_oak03", "plants_me_tree_beech10_cv00",
			"plants_me_tree_oak06", "plants_me_tree_cypress01", "plants_me_tree_palm01", "plants_me_tree_palm02"]:
		out.append(name)
	return out

func _key(c: Vector2i) -> String:
	return "%d_%d" % [posmod(c.x, int(Wd.width) / T), c.y]

func _path(c: Vector2i) -> String:
	return "user://world/v%d/%s.wt" % [int(Wd.version), _key(c)]

## Download (or read from the cache) one tile and decode it. Tiles not in the index are sea: nothing to load.
func _fetch(c: Vector2i) -> void:
	var key := _key(c)
	if not Wd.tiles.has(key) or _fetching.has(c) or _tiles.has(c):
		return
	_fetching[c] = true
	var want: String = Wd.tiles[key]
	var bytes := PackedByteArray()
	var stamp := _path(c) + ".v"
	if FileAccess.file_exists(_path(c)) and FileAccess.file_exists(stamp) \
			and FileAccess.get_file_as_string(stamp) == want:
		bytes = FileAccess.get_file_as_bytes(_path(c))
	else:
		var http := HTTPRequest.new()
		add_child(http)
		http.request((BASE % int(Wd.version)) + key + ".wt")
		var r: Array = await http.request_completed
		http.queue_free()
		if int(r[0]) != HTTPRequest.RESULT_SUCCESS or int(r[1]) != 200:
			_fetching.erase(c)
			return                       # no connection: tried again on the next pass
		bytes = r[3]
		DirAccess.make_dir_recursive_absolute(_path(c).get_base_dir())
		var f := FileAccess.open(_path(c), FileAccess.WRITE)
		if f:
			f.store_buffer(bytes)
			f.close()
			var s := FileAccess.open(stamp, FileAccess.WRITE)
			s.store_string(want)
	if is_inside_tree():
		_tiles[c] = _decode(c, bytes)
	_fetching.erase(c)

func _decode(c: Vector2i, b: PackedByteArray) -> Dictionary:
	var hl := b.decode_u32(4)
	var head: Dictionary = JSON.parse_string(b.slice(8, 8 + hl).get_string_from_utf8())
	var base := 8 + hl
	var sec: Dictionary = head.sections
	var part := func(name: String) -> PackedByteArray:
		var s: Array = sec[name]
		return b.slice(base + int(s[0]), base + int(s[0]) + int(s[1]))
	var t := {"c": c, "nodes": [], "pieces": {}, "plants": {}, "objs": {}}
	var hb: PackedByteArray = part.call("h")
	var h := PackedFloat32Array(); h.resize(hb.size() / 2)
	for i in h.size():
		h[i] = hb.decode_half(i * 2)
	t.h = h
	var wb: PackedByteArray = part.call("water")
	var w := PackedFloat32Array(); w.resize(wb.size() / 2)
	for i in w.size():
		w[i] = wb.decode_half(i * 2)
	t.water = w
	var img := Image.new()
	img.load_png_from_buffer(part.call("splat"))
	t.splat = ImageTexture.create_from_image(img)
	for k in sec:
		var ks := String(k)
		if ks.begins_with("plant_"):
			t.plants[ks.substr(6)] = (part.call(ks) as PackedByteArray).decompress(T * T * 4, FileAccess.COMPRESSION_DEFLATE)
		elif ks.begins_with("obj_"):
			t.objs[ks.substr(4)] = (part.call(ks) as PackedByteArray).to_float32_array()
	return t

func _tile_at(x: float, z: float) -> Dictionary:
	return _tiles.get(Vector2i(int(floor(x / T)), int(floor(z / T))), {})

func height_at(x: float, z: float) -> float:
	var t := _tile_at(x, z)
	if t.is_empty():
		return float(Wd.sea_floor)
	var c: Vector2i = t.c
	var fx := clampf(x - c.x * T, 0.0, T - 0.001)
	var fz := clampf(z - c.y * T, 0.0, T - 0.001)
	var i := int(fx); var j := int(fz)
	var u := fx - i; var v := fz - j
	var n := T + 1
	var h: PackedFloat32Array = t.h
	return lerpf(lerpf(h[j * n + i], h[j * n + i + 1], u), lerpf(h[(j + 1) * n + i], h[(j + 1) * n + i + 1], u), v)

func water_at(x: float, z: float) -> float:
	var t := _tile_at(x, z)
	if t.is_empty():
		return 0.0
	var c: Vector2i = t.c
	var i := clampi(int((x - c.x * T) / 2.0), 0, T / 2 - 1)
	var j := clampi(int((z - c.y * T) / 2.0), 0, T / 2 - 1)
	return (t.water as PackedFloat32Array)[j * (T / 2) + i]

func blocked_at(x: float, z: float) -> bool:
	if _tile_at(x, z).is_empty():
		return true                      # open sea (and tiles still downloading)
	var h := height_at(x, z)
	if h < 0.25:
		return true
	var w := water_at(x, z)
	if not is_nan(w) and h < w - 0.3:
		return true
	if _in_building(x, z):
		return true
	var cell := Vector2i(int(floor(x / 4.0)), int(floor(z / 4.0)))
	for dz in range(-1, 2):
		for dx in range(-1, 2):
			for tr in _trunks.get(cell + Vector2i(dx, dz), []):
				if (tr as Vector2).distance_to(Vector2(x, z)) < 1.0:
					return true
			for b in _dblock.get(cell + Vector2i(dx, dz), []):
				if Vector2(b.x, b.y).distance_to(Vector2(x, z)) < b.z:
					return true
	return false

# --- streaming --------------------------------------------------------------------------------------------------

func _ready() -> void:
	# Legends Arceus-busy land (owner, 3 Dec 2026: "raise the spawn rate, like it is in Arceus"): up to 26 around you, one
	# every 0.4 s, a third of them in herds of 2-3 of the same species
	wild_max = 26
	wild_near = 8.0
	wild_far = 50.0
	wild_keep = 80.0
	wild_every = 0.4
	herd_chance = 0.35
	# the tiles around the start before the first picture
	var sp: Array = Wd.spawn
	pos = Vector3(float(sp[0]), float(sp[1]), float(sp[2]))
	if start.has("pos") and String(start.get("scene", "")) == "sv_world" and String(start.get("inside", "")) == "":
		var p: Array = start.pos
		pos = Vector3(float(p[0]), float(p[1]), float(p[2]))
	var c := Vector2i(int(floor(pos.x / T)), int(floor(pos.z / T)))
	for dz in range(-1, 2):
		for dx in range(-1, 2):
			_fetch(c + Vector2i(dx, dz))
	var waited := 0.0
	while not _fetching.is_empty() and waited < 30.0:
		await get_tree().process_frame
		waited += get_process_delta_time()
	super._ready()

func _ground() -> void:
	_load_paldea()
	var strip: Image = (load("res://assets/sv/paldea/layers.png") as Texture2D).get_image()
	strip.decompress()
	strip.convert(Image.FORMAT_RGBA8)
	var layers: Array[Image] = []
	for k in int(Wd.get("layers", 60)):
		var im := strip.get_region(Rect2i(0, 256 * k, 256, 256))
		im.generate_mipmaps()
		layers.append(im)
	_layers_tex = Texture2DArray.new()
	_layers_tex.create_from_images(layers)
	_shader = Shader.new()
	_shader.code = """
shader_type spatial;
// Scarlet's terrain, one tile: per metre two of the 60 ground layers and their weights (splat R, G = layers, B, A =
// weights), each repeating every 5 m, blended between the four nearest texels; steep ground projected from the side.
uniform sampler2DArray layers : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D splat : filter_nearest;
uniform vec2 origin;
uniform float repeat_m = 5.0;
varying vec3 wp;
varying vec3 wn;
void vertex() { wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz; wn = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz); }
vec3 layer(float k) {
	vec3 w = pow(abs(wn), vec3(4.0));
	w /= (w.x + w.y + w.z);
	vec3 c = texture(layers, vec3(wp.xz / repeat_m, k)).rgb * w.y;
	if (w.y < 0.98) {
		c += texture(layers, vec3(wp.zy / repeat_m, k)).rgb * w.x + texture(layers, vec3(wp.xy / repeat_m, k)).rgb * w.z;
	}
	return c;
}
vec3 texel(ivec2 c) {
	vec4 s = texelFetch(splat, clamp(c, ivec2(0), ivec2(511)), 0);
	vec3 a = layer(floor(s.r * 255.0 + 0.5));
	vec3 b = layer(floor(s.g * 255.0 + 0.5));
	return (a * s.b + b * s.a) / max(s.b + s.a, 0.001);
}
void fragment() {
	vec2 f = wp.xz - origin - 0.5;
	ivec2 c = ivec2(floor(f));
	vec2 t = fract(f);
	ALBEDO = mix(mix(texel(c), texel(c + ivec2(1, 0)), t.x), mix(texel(c + ivec2(0, 1)), texel(c + ivec2(1, 1)), t.x), t.y);
	ROUGHNESS = 0.92;
}
"""
	for c in _tiles.keys():
		_tile_ready(c)
	_queue_pieces(true)

## A newly loaded tile: its material, trees and tree trunks.
func _tile_ready(c: Vector2i) -> void:
	var t: Dictionary = _tiles[c]
	if t.has("mat"):
		return
	var mat := ShaderMaterial.new()
	mat.shader = _shader
	mat.set_shader_parameter("layers", _layers_tex)
	mat.set_shader_parameter("splat", t.splat)
	mat.set_shader_parameter("origin", Vector2(c.x * T, c.y * T))
	t.mat = mat
	var o := Vector3(c.x * T, 0, c.y * T)
	for name in t.objs:
		var a: PackedFloat32Array = t.objs[name]
		var xf: Array[Transform3D] = []
		for k in a.size() / 16:
			var m := k * 16
			var at := Vector3(a[m + 12], a[m + 13], a[m + 14]) + o
			if _in_building(at.x, at.z, 3.0):
				continue                     # Let's Go's trees didn't know where Scarlet's buildings would stand
			xf.append(Transform3D(Basis(Vector3(a[m], a[m + 1], a[m + 2]), Vector3(a[m + 4], a[m + 5], a[m + 6]),
				Vector3(a[m + 8], a[m + 9], a[m + 10])), at))
			var cell := Vector2i(int(floor(at.x / 4.0)), int(floor(at.z / 4.0)))
			_trunks[cell] = _trunks.get(cell, []) + [Vector2(at.x, at.z)]
		var before := get_child_count()
		_instance(String(name), xf, 380.0)
		for i in range(before, get_child_count()):
			t.nodes.append(get_child(i))

## Which ground pieces should exist and at what detail; jobs go in a queue, nearest first.
func _queue_pieces(now := false) -> void:
	var me := Vector2(pos.x, pos.z)
	var jobs := []
	for c in _tiles:
		var t: Dictionary = _tiles[c]
		if not t.has("mat"):
			continue
		for pj in T / PIECE:
			for pi in T / PIECE:
				var p := Vector2i(pi, pj)
				var ctr := Vector2(c.x * T + (pi + 0.5) * PIECE, c.y * T + (pj + 0.5) * PIECE)
				var d := me.distance_to(ctr)
				var detail := 2 if d < NEAR_R else 8
				var have = t.pieces.get(p)
				if have == null or int(have[1]) != detail:
					jobs.append([c, p, detail, d])
	jobs.sort_custom(func(a, b): return a[3] < b[3])
	_piece_queue = jobs
	if now:
		for j in jobs:
			_build_piece(j[0], j[1], int(j[2]))
		_piece_queue = []

func _build_piece(c: Vector2i, p: Vector2i, step: int) -> void:
	if not _tiles.has(c):
		return
	var t: Dictionary = _tiles[c]
	var h: PackedFloat32Array = t.h
	var n := PIECE / step + 1
	var verts := PackedVector3Array(); verts.resize(n * n)
	var norms := PackedVector3Array(); norms.resize(n * n)
	var bx := p.x * PIECE; var bz := p.y * PIECE
	var W := T + 1
	for j in n:
		for i in n:
			var x := bx + i * step; var z := bz + j * step
			var y := h[z * W + x]
			verts[j * n + i] = Vector3(c.x * T + x, y, c.y * T + z)
			var xl := maxi(x - step, 0); var xr := mini(x + step, T)
			var zu := maxi(z - step, 0); var zd := mini(z + step, T)
			norms[j * n + i] = Vector3(h[z * W + xl] - h[z * W + xr], float(xr - xl), h[zu * W + x] - h[zd * W + x]).normalized()
	var idx := PackedInt32Array(); idx.resize((n - 1) * (n - 1) * 6)
	var k := 0
	for j in n - 1:
		for i in n - 1:
			var a := j * n + i
			idx[k] = a; idx[k + 1] = a + 1; idx[k + 2] = a + n
			idx[k + 3] = a + 1; idx[k + 4] = a + n + 1; idx[k + 5] = a + n
			k += 6
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = verts
	arr[Mesh.ARRAY_NORMAL] = norms
	arr[Mesh.ARRAY_INDEX] = idx
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	mi.material_override = t.mat
	add_child(mi)
	var old = t.pieces.get(p)
	if old != null:
		(old[0] as Node).queue_free()
	t.pieces[p] = [mi, step]

func _stream(dt: float) -> void:
	_stream_t -= dt
	if _stream_t <= 0.0:
		_stream_t = 0.5
		var me := Vector2(pos.x, pos.z)
		var c0 := Vector2i(int(floor((me.x - LOAD_R) / T)), int(floor((me.y - LOAD_R) / T)))
		var c1 := Vector2i(int(floor((me.x + LOAD_R) / T)), int(floor((me.y + LOAD_R) / T)))
		var want := {}
		for cz in range(c0.y, c1.y + 1):
			for cx in range(c0.x, c1.x + 1):
				var c := Vector2i(cx, cz)
				var r := Rect2(c.x * T, c.y * T, T, T)
				var near := Vector2(clampf(me.x, r.position.x, r.end.x), clampf(me.y, r.position.y, r.end.y))
				if near.distance_to(me) <= LOAD_R:
					want[c] = true
					if not _tiles.has(c):
						_fetch(c)
		for c in _tiles.keys():
			if not want.has(c):
				_drop(c)
			elif not (_tiles[c] as Dictionary).has("mat"):
				_tile_ready(c)
		_queue_pieces()
		_sea.position = Vector3(pos.x, 0.0, pos.z)
		_floor.position = Vector3(pos.x, float(Wd.sea_floor), pos.z)
	var until := Time.get_ticks_usec() + 4000
	while not _piece_queue.is_empty() and Time.get_ticks_usec() < until:
		var j: Array = _piece_queue.pop_front()
		_build_piece(j[0], j[1], int(j[2]))

func _drop(c: Vector2i) -> void:
	var t: Dictionary = _tiles[c]
	for n in t.nodes:
		(n as Node).queue_free()
	for p in t.pieces:
		(t.pieces[p][0] as Node).queue_free()
	for cell in _trunks.keys():
		var v := Vector2i(int(floor(cell.x * 4.0 / T)), int(floor(cell.y * 4.0 / T)))
		if v == c:
			_trunks.erase(cell)
	_tiles.erase(c)

func _water() -> void:
	# the sea: one surface and one sea floor that follow the player (open sea is everywhere a tile isn't)
	var pm := PlaneMesh.new()
	pm.size = Vector2(3000, 3000)
	_sea = MeshInstance3D.new()
	_sea.mesh = pm
	_sea.material_override = SvAssets.water_material(Color(0.12, 0.42, 0.62, 0.82))
	add_child(_sea)
	var fm := PlaneMesh.new()
	fm.size = Vector2(3000, 3000)
	_floor = MeshInstance3D.new()
	_floor.mesh = fm
	var m := StandardMaterial3D.new()
	m.albedo_color = Color(0.55, 0.5, 0.38)
	_floor.material_override = m
	add_child(_floor)
	_sea.position = Vector3(pos.x, 0.0, pos.z)
	_floor.position = Vector3(pos.x, float(Wd.sea_floor), pos.z)

func _trees() -> void:
	pass                                 # per tile (_tile_ready)

func _process(dt: float) -> void:
	if _built and inside == "":
		_stream(dt)
	if _sea:
		_sea.visible = inside == ""
		_floor.visible = inside == ""
	super._process(dt)

# --- grass from the tiles ---------------------------------------------------------------------------------------

func _load_plants() -> void:
	for name in P.plants.list:
		_grids[name] = PackedByteArray([1])            # a marker: the real grids live in the tiles
		_pmeshes[name] = _meshes(String(name))

func _density(name: String, x: float, z: float) -> float:
	if _in_town(x, z):
		return 0.0                  # no wild Pokémon in town
	var t := _tile_at(x, z)
	if t.is_empty() or not t.plants.has(name):
		return 0.0
	var c: Vector2i = t.c
	var i := clampi(int((x - c.x * T) * 2.0), 0, T * 2 - 1)
	var j := clampi(int((z - c.y * T) * 2.0), 0, T * 2 - 1)
	return (t.plants[name] as PackedByteArray)[j * T * 2 + i] / 255.0

func _build_chunk(name: String, cx: int, cz: int) -> Array:
	var info: Dictionary = P.plants.list[name]
	var most := float(info.most); var fewest := float(info.fewest)
	var smin := float(info.scale[0]); var smax := float(info.scale[1])
	var origin := Vector3((cx + 0.5) * PCHUNK, 0.0, (cz + 0.5) * PCHUNK)
	var t := _tile_at(origin.x, origin.z)
	if t.is_empty() or not t.plants.has(name):
		return []
	var g: PackedByteArray = t.plants[name]
	var tc: Vector2i = t.c
	var rng := RandomNumberGenerator.new()
	rng.seed = hash(key_of(name, cx, cz))
	var tall := name == "plants_me_main_grass01"
	var core := PackedFloat32Array()
	var extra := PackedFloat32Array()
	var lx := cx * PCHUNK - tc.x * T; var lz := cz * PCHUNK - tc.y * T     # chunk corner in tile metres (16 m fits a tile)
	for j in range(int(lz * 2), int((lz + PCHUNK) * 2)):
		for i in range(int(lx * 2), int((lx + PCHUNK) * 2)):
			var v := g[j * T * 2 + i]
			if v == 0:
				continue
			var cnt := int(floor(v / 255.0 * rng.randf_range(fewest, most) + rng.randf()))
			for _k in cnt:
				var x := tc.x * T + (i + rng.randf()) * 0.5
				var z := tc.y * T + (j + rng.randf()) * 0.5
				var y := height_at(x, z)
				if y < 0.2:
					continue
				if tall and _in_town(x, z):
					continue            # Let's Go's flower-bed tufts aren't Scarlet's tall grass
				var a := rng.randf() * TAU
				var sc := rng.randf_range(smin, smax)
				var co := cos(a) * sc; var sn := sin(a) * sc
				var arr := core if rng.randf() < 0.34 else extra
				arr.append_array([co, 0.0, sn, x - origin.x, 0.0, sc, 0.0, y, -sn, 0.0, co, z - origin.z])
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

# --- flying (WORLD_PLAN.md §6) -----------------------------------------------------------------------------------
## Let's Go's free flight on your own large flying Pokémon, with Scarlet's dash, glide, climb and map flying.
## Riders: party Pokémon of the Flying type at least 1.5 m tall, or one of the big Dragons below. Until the party has one,
## a borrowed Charizard carries you so flying can be tried (said on the chip).
const RIDER_DRAGONS := [6, 130, 142, 149, 249, 250, 330, 334, 373, 380, 381, 384, 445, 635, 643, 644, 715, 887]
const FLY_SPEED := 22.0             # m/s
const DASH_MUL := 1.8
const RISE := 9.0                   # m/s up / down
const FLY_MAX := 400.0              # metres over the ground below
const CLOUDS := 350.0
const GLIDE_FWD := 7.5
const GLIDE_SINK := 2.6
const CLIMB_SPEED := 1.4

var flying := false
var gliding := false
var stamina := 1.0
var _rider: Node3D
var _rider_dex := 0
var _rider_top := 1.6
var _travel := false
var _dash := false

## The Pokémon that carries you: [dex, borrowed?]
func _rider_pick() -> Array:
	for p in Save.data.get("party", []):
		var dex := int(p.dex)
		var s := Save.sp(dex)
		if (s.get("types", []).has("Flying") and int(s.get("height", 0)) >= 150) or RIDER_DRAGONS.has(dex):
			return [dex, false]
	return [6, true]

func _can_fly() -> bool:
	return inside == "" and not _busy and not _travel

func _update_chips() -> void:
	if _in_battle():
		for c in ["fly", "rise", "dive", "dash", "flyto", "land"]:
			TouchControls.hide_chip(c)
		return
	super._update_chips()
	if inside != "" and TouchControls.has_chip("fly"):
		TouchControls.hide_chip("fly")           # no flying indoors
	if not _built or inside != "":
		return
	if flying:
		if not TouchControls.has_chip("rise"):
			TouchControls.hide_chip("fly")
			TouchControls.show_chip("rise", "Rise", func(): pass)
			TouchControls.show_chip("dive", "Dive", func(): pass)
			TouchControls.show_chip("dash", "Dash", func(): _dash = true)
			TouchControls.show_chip("flyto", "Fly to...", _fly_to_menu)
		var low := pos.y - height_at(pos.x, pos.z) < 8.0
		if low and _landable(pos.x, pos.z):
			if not TouchControls.has_chip("land"):
				TouchControls.show_chip("land", "Land", _land)
		elif TouchControls.has_chip("land"):
			TouchControls.hide_chip("land")
	elif not gliding and _can_fly():
		if not TouchControls.has_chip("fly"):
			var r := _rider_pick()
			TouchControls.show_chip("fly", "Fly" + (" (borrowed Charizard)" if r[1] else ""), _take_off)

func _landable(x: float, z: float) -> bool:
	if blocked_at(x, z):
		return false
	var h := height_at(x, z)
	return absf(height_at(x + 1.5, z) - h) < 1.2 and absf(height_at(x, z + 1.5) - h) < 1.2

func _clear_fly_chips() -> void:
	for id in ["rise", "dive", "dash", "flyto", "land", "fly"]:
		TouchControls.hide_chip(id)

var SEAT := 0.65          # the seat: this fraction of the ride's height (its battle stance)
var SEAT_SINK := 0.5      # your feet go this far below the seat when standing astride (old player models without "sit")
const SIT_SINK := 0.82     # with the riding pose (Let's Go's, moved onto Scarlet's player): the hips (0.82 m up) sit on the seat
var TILT := 20.0          # degrees the ride leans forward: flyers' battle stance is upright, a ride's back is level
var SEAT_BACK := 0.05     # how far behind its middle line the seat is, as a fraction of its length
var _rider_seat := Vector3.ZERO
var _rider_tilt := 20.0   # 0 when the ride has Scarlet's in-flight motions (already flying level)

func _sink() -> float:
	return SIT_SINK if anim.has_animation("ride") else SEAT_SINK

func _ride_pose() -> void:
	_play("ride" if anim.has_animation("ride") else "idle")

func _take_off() -> void:
	if flying or not _can_fly():
		return
	_busy = true
	_clear_fly_chips()
	var r := _rider_pick()
	_rider_dex = int(r[0])
	var path: String = await ModelCache.fetch(ModelCache.key_for(_rider_dex))
	if path == "" or not is_inside_tree():
		_busy = false
		return
	var pm := PokemonModel.new()
	add_child(pm)
	if not pm.load_model(path):
		pm.queue_free()
		_busy = false
		return
	_lit(pm)
	_rider_tilt = 0.0 if pm.motions().has("fly_00") else TILT
	pm.play("fly_00" if pm.motions().has("fly_00") else "battle_00")
	var b := pm.visible_aabb()
	# a ride is drawn bigger than life (Let's Go / Scarlet do the same) so you sit on its back, not on its head
	var real := maxf(float(Save.sp(_rider_dex).get("height", 170)) / 100.0, 1.8) * 1.5
	var s := real / maxf(b.size.y, 0.001)
	pm.scale = Vector3.ONE * s
	# your feet go just under the middle of its body (its back), so you sit astride instead of standing on top
	_rider_seat = Vector3(0, (b.position.y + b.size.y * SEAT) * s, -b.size.z * SEAT_BACK * s)   # behind the neck (it faces +z)
	# Scarlet's in-air motions lift and lean the body far from its rest place (Charizard's hover: 0.7 m up), which the
	# mesh box doesn't follow: the seat follows the back bone (spine_02, below the shoulders) every frame instead
	_seat_sk = null
	_seat_bone = -1
	for c in pm.find_children("*", "Skeleton3D", true, false):
		for bn in ["spine_02", "spine_01", "waist", "hips"]:
			var i := (c as Skeleton3D).find_bone(bn)
			if i >= 0:
				_seat_sk = c
				_seat_bone = i
				_seat_rel = pm.global_transform.affine_inverse() * (c as Skeleton3D).global_transform
				_seat_back = b.size.y * 0.12
				_seat_up = b.size.y * 0.1
				break
		break
	_rider_top = _rider_seat.y * cos(deg_to_rad(_rider_tilt)) - _sink()
	pm.position = pos + Vector3(0, -b.position.y * s, 0)
	pm.rotation.y = heading
	_rider = pm
	_update_seat()
	_rider_top = _rider_seat.y * cos(deg_to_rad(_rider_tilt)) - _sink()
	_rider_anim("fly_00")
	_ride_pose()
	# climb onto it and lift off (2 s)
	var t := 0.0
	var start := pos.y
	while t < 2.0 and is_inside_tree():
		t += get_process_delta_time()
		pos.y = start + _rider_top * clampf(t / 0.5, 0, 1) + 6.0 * clampf((t - 0.6) / 1.4, 0, 1)
		_place_flyer()
		await get_tree().process_frame
	flying = true
	stamina = 1.0
	_busy = false
	_ride_pose()

func _rider_anim(name: String) -> void:
	if _rider == null:
		return
	var pm: PokemonModel = _rider
	var ms := pm.motions()
	if not ms.has(name):
		name = "fly_00" if ms.has("fly_00") else "battle_00"
	if ms.has(name) and pm.motion != name:
		pm.play(name)

var _seat_sk: Skeleton3D
var _seat_bone := -1
var _seat_rel := Transform3D()
var _seat_back := 0.0
var _seat_up := 0.0       # the back bone is inside the body: the seat is this far above it (the back's top)

## The seat on the ride's back, from its back bone as posed right now (model space x the ride's scale), a little behind
## the bone (the back's surface; the ride faces +z).
func _update_seat() -> void:
	if _rider == null or _seat_bone < 0 or not is_instance_valid(_seat_sk):
		return
	var o: Vector3 = _seat_rel * _seat_sk.get_bone_global_pose(_seat_bone).origin
	_rider_seat = (o + Vector3(0, _seat_up, -_seat_back)) * float(_rider.scale.x)

func _place_flyer() -> void:
	player.position = pos
	player.rotation = Vector3(0, heading, 0)
	if _rider:
		_update_seat()
		# lean it forward and put its seat point under you
		var bs := Basis(Vector3.UP, heading) * Basis(Vector3.RIGHT, deg_to_rad(_rider_tilt))
		var sc: Vector3 = _rider.scale
		_rider.transform = Transform3D(bs.scaled(sc), pos + Vector3(0, _sink(), 0) - bs * _rider_seat)   # your origin is _sink() below the seat

func _land() -> void:
	if not flying or not _landable(pos.x, pos.z):
		return
	_busy = true
	_clear_fly_chips()
	var g := height_at(pos.x, pos.z)
	while pos.y > g + _rider_top + 0.05 and is_inside_tree():
		pos.y = maxf(g + _rider_top, pos.y - RISE * get_process_delta_time())
		_place_flyer()
		await get_tree().process_frame
	pos.y = g
	flying = false
	if _rider:
		_rider.queue_free()
		_rider = null
	_busy = false

func _physics_process(dt: float) -> void:
	if not _built or _busy or inside != "":
		super._physics_process(dt)
		return
	if flying:
		_fly_step(dt)
	elif gliding:
		_glide_step(dt)
	else:
		cam_dist = lerpf(cam_dist, ZA_DIST, 1.0 - exp(-2.0 * dt))   # back to Z-A's distance after flying
		super._physics_process(dt)
		_visit_check()

func _cam_dir(v: Vector2) -> Vector3:
	var fwd := Vector3(-sin(deg_to_rad(yaw)), 0, -cos(deg_to_rad(yaw)))
	var right := Vector3(-fwd.z, 0, fwd.x)
	return right * v.x + fwd * -v.y

func _fly_step(dt: float) -> void:
	var v := TouchControls.vector()
	var dash := (_dash or Input.is_physical_key_pressed(KEY_SHIFT)) and stamina > 0.02
	_dash = false if not TouchControls.chip_held("dash") else _dash
	if dash:
		stamina = maxf(0.0, stamina - dt / 6.0)
	else:
		stamina = minf(1.0, stamina + dt / 10.0)
	var speed := FLY_SPEED * (DASH_MUL if dash else 1.0)
	var dir := _cam_dir(v)
	if dir.length() > 1.0:
		dir = dir.normalized()
	pos.x += dir.x * speed * dt
	pos.z += dir.z * speed * dt
	var up := float(TouchControls.chip_held("rise") or Input.is_physical_key_pressed(KEY_SPACE)) \
		- float(TouchControls.chip_held("dive") or Input.is_physical_key_pressed(KEY_C))
	pos.y += up * RISE * dt
	var g := maxf(height_at(pos.x, pos.z), 0.0)
	pos.y = clampf(pos.y, g + _rider_top + 1.5, g + FLY_MAX)
	if dir.length() > 0.1:
		heading = lerp_angle(heading, atan2(dir.x, dir.z), 1.0 - exp(-6.0 * dt))
	# Scarlet's in-flight motions: hovering, flying forward, flying fast (older models: the hovering battle stance)
	_rider_anim("fly_03" if dash and dir.length() > 0.1 else ("fly_02" if dir.length() > 0.1 else "fly_00"))
	_ride_pose()
	_place_flyer()
	cam_dist = lerpf(cam_dist, 9.0 + speed * 0.25, 1.0 - exp(-2.0 * dt))
	_update_chips()
	_update_camera(dt)

## On foot: walking off a drop with a flyer in the party glides (Scarlet); a slope too steep to walk is climbed.
func _free(p: Vector3) -> bool:
	if super._free(p):
		return true
	if inside != "" or flying or gliding:
		return false
	var here := height_at(pos.x, pos.z)
	var there := height_at(p.x, p.z)
	var base_ok := not blocked_at(p.x, p.z)
	if base_ok and there < here - 2.0:
		gliding = true                     # off the edge
		_clear_fly_chips()
		return true
	if base_ok and there > here:
		return true                        # climbing (a flyer is always at hand: yours or the borrowed one)
	return false

func _glide_step(dt: float) -> void:
	var dir := _cam_dir(TouchControls.vector())
	if dir.length() < 0.2:
		dir = Vector3(sin(heading), 0, cos(heading))
	dir = dir.normalized()
	var nx := pos + dir * GLIDE_FWD * dt
	if not blocked_at(nx.x, nx.z):
		pos.x = nx.x; pos.z = nx.z
	heading = lerp_angle(heading, atan2(dir.x, dir.z), 1.0 - exp(-5.0 * dt))
	pos.y -= GLIDE_SINK * dt
	var g := height_at(pos.x, pos.z)
	if pos.y <= g:
		pos.y = g
		gliding = false
	_play("idle")
	player.position = pos
	player.rotation = Vector3(0, heading, 0)
	_update_camera(dt)

## Fly points become available once you've been there (within 90 m).
func _visit_check() -> void:
	if Save.data.is_empty():
		return
	var flags: Dictionary = Save.data.get("flags", {})
	for f in Wd.fly_points:
		var k := "visited_" + String(f.id)
		if not flags.has(k) and Vector2(pos.x, pos.z).distance_to(Vector2(float(f.pos[0]), float(f.pos[2]))) < 90.0:
			flags[k] = true
			Save.data["flags"] = flags

func _fly_to_menu() -> void:
	var flags: Dictionary = Save.data.get("flags", {}) if not Save.data.is_empty() else {}
	var list := []
	for f in Wd.fly_points:
		if flags.has("visited_" + String(f.id)) or Save.data.is_empty():
			list.append(f)
	if list.is_empty():
		return
	var names := list.map(func(f): return String(f.name))
	var pick := await _pick(names)
	if pick >= 0:
		_fly_to(list[pick])

## A list of choices on Z-A's list layout (ZaMenu.open_list); -1 = backed out.
func _pick(names: Array, title := "", _cancel := "Cancel") -> int:
	var m := ZaMenu.open_list(self, names, title if title != "" else "Fly to")
	await m.closed
	return m.picked

## Map flying without a loading screen: climb into the clouds, cross above them while the place's tiles stream in, dive
## down through the clouds and land.
func _fly_to(f: Dictionary) -> void:
	if _travel:
		return
	_travel = true
	_busy = true
	_clear_fly_chips()
	var cloud := ColorRect.new()
	cloud.color = Color(1, 1, 1, 0)
	cloud.mouse_filter = Control.MOUSE_FILTER_IGNORE
	cloud.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	var cl := CanvasLayer.new()
	cl.layer = 6
	cl.add_child(cloud)
	add_child(cl)
	var target := Vector3(float(f.pos[0]), float(f.pos[1]), float(f.pos[2]))
	# up into the clouds
	while pos.y < CLOUDS and is_inside_tree():
		var dt := get_process_delta_time()
		pos.y += 60.0 * dt
		cloud.color.a = clampf((pos.y - (CLOUDS - 120.0)) / 120.0, 0.0, 0.95)
		_rider_anim("fly_00")
		_place_flyer()
		_update_camera(dt)
		await get_tree().process_frame
	# above the clouds: cross over and let the tiles there arrive
	pos = Vector3(target.x, CLOUDS, target.z + 40.0)
	_stream_t = 0.0
	_stream(0.0)
	var waited := 0.0
	while (not _fetching.is_empty() or not _piece_queue.is_empty() or _tile_at(target.x, target.z).is_empty()) \
			and waited < 25.0 and is_inside_tree():
		waited += get_process_delta_time()
		_stream(get_process_delta_time())
		_place_flyer()
		await get_tree().process_frame
	# down through the clouds to the place
	var g := height_at(target.x, target.z)
	while pos.y > g + _rider_top + 4.0 and is_inside_tree():
		var dt := get_process_delta_time()
		pos.y -= 70.0 * dt
		pos.z = lerpf(pos.z, target.z, 1.0 - exp(-1.5 * dt))
		cloud.color.a = clampf((pos.y - (CLOUDS - 120.0)) / 120.0, 0.0, 0.95)
		heading = PI
		_rider_anim("fly_00")
		_place_flyer()
		_update_camera(dt)
		await get_tree().process_frame
	cl.queue_free()
	_busy = false
	_travel = false
	if _landable(pos.x, pos.z):
		await _land()

# --- towns (tools/lge_kanto_towns.py -> world_layout.json) ---------------------------------------------------------
## Scarlet buildings where Let's Go has its buildings, turned the way their doors face; houses have rooms (Paldea's own),
## the Pokemon Center is Scarlet's open-air stand, shops and Gyms have no rooms yet.
var _hbox := {}                     # Vector2i 16 m cell -> [[x, z, cos, sin, half x, half z]]

## Kanto is far bigger than the Paldea test piece: Paldea's haze washed everything (and a ride) out from the air
func _environment() -> void:
	super._environment()
	_env.environment.fog_density = 0.0005

## Where to start (the main game since 0.4.84; owner: "I can't get to the next town"): {"inside": "player"} after the
## intro = your room in Pallet, or a saved location {"scene": "sv_world", "inside", "pos", "heading"} from the menu's save.
## Saves made in the old Pallet-only scene start you on your doorstep.
static var start := {}
const HOME := "town001_t001r01"

func _after_build() -> void:
	set_meta("scene_id", "sv_world")
	var loc: Dictionary = start
	start = {}
	if loc.is_empty():
		return
	var inside := String(loc.get("inside", ""))
	if inside == "player":
		inside = HOME
	if String(loc.get("scene", "sv_world")) != "sv_world" and inside != HOME:
		return
	if inside != "" and INTERIORS.has(inside):
		_go_in(inside)
	elif loc.has("pos"):
		heading = float(loc.get("heading", 0.0))
		_update_camera(1.0)

func _rooms() -> void:
	INTERIORS = {}
	for h in L.get("houses", []):
		if h.has("room"):
			var sp: Array = h.get("room_spawn", [0.0, 0.0, -5.0])
			INTERIORS[String(h.key)] = {"model": String(h.room), "spawn": Vector3(float(sp[0]), float(sp[1]), float(sp[2])),
				"heading": float(h.get("room_heading", 0.0))}

## Each town as a circle around its doors (+15 m): no tall grass and no wild Pokémon inside.
var _towns: Array = []            # [x, z, radius]

func _in_town(x: float, z: float) -> bool:
	for t in _towns:
		if Vector2(x - t[0], z - t[1]).length() < t[2]:
			return true
	return false

func _houses() -> void:
	var by := {}
	for h in L.get("houses", []):
		if h.has("door"):
			if not by.has(h.town):
				by[h.town] = []
			by[h.town].append(Vector2(float(h.door[0]), float(h.door[1])))
	for k in by:
		var c := Vector2.ZERO
		for p in by[k]:
			c += p
		c /= by[k].size()
		var r := 0.0
		for p in by[k]:
			r = maxf(r, c.distance_to(p))
		_towns.append([c.x, c.y, r + 15.0])
	for h in L.get("houses", []):
		var n: Node3D = _model(String(h.model))
		if n == null:
			continue
		var a := float(h.get("rot", 0.0))
		n.position = Vector3(float(h.pos[0]), float(h.pos[1]), float(h.pos[2]))
		n.rotation.y = a
		add_child(n)
		if String(h.get("kind", "")) == "prop" and not String(h.model).contains("lighthouse"):
			continue                     # the Center's machine and screen don't block
		var m: Dictionary = L.models[h.model]
		var mn: Array = m.min; var mx: Array = m.max
		var c := Vector2((float(mn[0]) + float(mx[0])) * 0.5, (float(mn[2]) + float(mx[2])) * 0.5)
		var hx := (float(mx[0]) - float(mn[0])) * 0.5 - 0.3
		var hz := (float(mx[2]) - float(mn[2])) * 0.5 - 0.3
		var ca := cos(a); var sa := sin(a)
		var wx := n.position.x + c.x * ca + c.y * sa
		var wz := n.position.z - c.x * sa + c.y * ca
		var r := maxf(hx, hz)
		var box := [wx, wz, ca, sa, hx, hz]
		for cz in range(int(floor((wz - r) / 16.0)), int(floor((wz + r) / 16.0)) + 1):
			for cx in range(int(floor((wx - r) / 16.0)), int(floor((wx + r) / 16.0)) + 1):
				var k := Vector2i(cx, cz)
				if not _hbox.has(k):
					_hbox[k] = []
				_hbox[k].append(box)

	_decor()

## The towns' flowers, grass tufts, street lamps and cuttable trees, where Let's Go places its own (layout "decor"; Scarlet
## plants, Legends Z-A lamps), as one MultiMesh per model and chunk. Trees and lamps block like trunks.
var _dblock := {}                   # Vector2i 4 m cell -> [Vector3(x, z, radius)] (kept when tiles stream out)

func _decor() -> void:
	var by := {}
	for d in L.get("decor", []):
		var m := String(d.model)
		if not by.has(m):
			by[m] = [] as Array[Transform3D]
		var s := float(d.get("scale", 1.0))
		var p := Vector3(float(d.pos[0]), float(d.pos[1]), float(d.pos[2]))
		(by[m] as Array[Transform3D]).append(Transform3D(Basis(Vector3.UP, float(d.get("rot", 0.0))).scaled(Vector3.ONE * s), p))
		if d.has("block"):
			var cell := Vector2i(int(floor(p.x / 4.0)), int(floor(p.z / 4.0)))
			if not _dblock.has(cell):
				_dblock[cell] = []
			_dblock[cell].append(Vector3(p.x, p.z, float(d.block)))
	for m in by:
		_instance(m, by[m], 160.0 if m.begins_with("plants_me_tree") or m.begins_with("za_") else 70.0,
			not m.contains("cosmos") and not m.contains("amapola") and not m.contains("purslane") and not m.contains("flower"))

## Outdoors the camera keeps out of buildings with room to spare (their boxes are drawn 0.3 m inside the walls) and out
## of tree trunks / lamps; open ground, sea and slopes don't stop it.
func cam_blocked(q: Vector3) -> bool:
	if inside != "":
		return false
	if q.y < height_at(q.x, q.z) + 14.0 and _in_building(q.x, q.z, 0.75):     # (hills: sv_paldea lifts the camera)
		return true
	return false

func _in_building(x: float, z: float, margin := 0.0) -> bool:
	for b in _hbox.get(Vector2i(int(floor(x / 16.0)), int(floor(z / 16.0))), []):
		var dx := x - float(b[0]); var dz := z - float(b[1])
		var u := dx * float(b[2]) - dz * float(b[3])
		var v := dx * float(b[3]) + dz * float(b[2])
		if absf(u) < float(b[4]) + margin and absf(v) < float(b[5]) + margin:
			return true
	return false

func _near_door() -> String:
	for h in L.get("houses", []):
		if not h.has("room"):
			continue
		var d: Array = h.door
		if Vector2(pos.x, pos.z).distance_to(Vector2(float(d[0]), float(d[1]))) < 3.0:
			return String(h.key)
	return ""

func _exit_at(key: String) -> Array:
	for h in L.get("houses", []):
		if String(h.key) == key:
			var d: Array = h.door
			var a := float(h.get("face", h.get("rot", 0.0)))      # "face" when the model's front isn't its +z (Z-A's Center)
			return [Vector3(float(d[0]) + sin(a), 0.0, float(d[1]) + cos(a)), a]
	return [pos, 0.0]

# --- what the Center's nurse and the Mart's clerk do (people with an "action") -------------------------------------
func _npc_action(n: Dictionary) -> void:
	match String(n.get("action", "")):
		"heal":
			var party: Array = Save.data.get("party", [])
			for p in party:
				p["hp"] = Save.stats(p).hp
				p["status"] = ""
				for m in p.get("moves", []):
					m["pp"] = int(Save.moves.get(str(m.id), {}).get("pp", m.pp))
			se("seq_asa")                       # Platinum's healing jingle
			await get_tree().create_timer(2.4).timeout
			Save.save_game()
		"shop":
			await _shop(n.get("shop", []))
		"battle":
			var tr: Dictionary = n.get("trainer", {})
			if (Save.data.get("beaten", []) as Array).has(String(tr.get("id", ""))):
				await _say(tr.get("again", ["Good battle!"]))
				return
			var able := (Save.data.get("party", []) as Array).filter(func(p): return int(p.hp) > 0)
			if able.is_empty():
				await _say(["Your Pok\u00e9mon can't battle right now. Heal them at a Pok\u00e9mon Center first."])
				return
			await trainer_battle(tr, n.node)

## The Poké Mart: Legends Z-A's shop screen (ZaMenu.open_shop), then the clerk's goodbye.
func _shop(ids: Array) -> void:
	_busy = true
	var m := ZaMenu.open_shop(self, ids)
	await m.closed
	Save.save_game()
	await _say(["Please come again!"])
	_busy = false

# --- which route you're on: its own grass Pokémon (FireRed's tables, tools/lge_kanto_towns.py -> layout "routes") ------
var _route_at := Vector2.INF
var _route := ""

func route_here() -> String:
	if Vector2(pos.x, pos.z).distance_to(_route_at) < 8.0:
		return _route
	_route_at = Vector2(pos.x, pos.z)
	var best := 250.0
	_route = ""
	var rs: Dictionary = L.get("routes", {})
	for k in rs:
		for pt in rs[k].pts:
			var d := Vector2(float(pt[0]) - pos.x, float(pt[1]) - pos.z).length()
			if d < best:
				best = d
				_route = k
	return _route

## Pokémon roam the open land as in Legends Arceus, not only the tall grass: half appear in tall grass, the rest
## anywhere on dry, walkable ground outside towns; they wander wherever they can walk.
func _roam_ok(x: float, z: float) -> bool:
	if _in_town(x, z):
		return false
	var y := height_at(x, z)
	if y < 0.4:
		return false
	var wy: float = water_at(x, z)
	return is_nan(wy) or wy < y - 0.2

func _spawn_ok(x: float, z: float) -> bool:
	if randf() < 0.5:
		return _is_tall(x, z)
	return _roam_ok(x, z)

func _wild_pick() -> Dictionary:
	var r := route_here()
	var table: Array = L.routes[r].wild if r != "" else KANTO_WILD
	var n := 0
	for sp in table:
		n += int(sp.w)
	var roll := randi() % maxi(n, 1)
	for sp in table:
		roll -= int(sp.w)
		if roll < 0:
			return sp
	return table[0]
