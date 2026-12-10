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
		L["people"] = _kanto_people(people)
		_indigo_signs()
	var out: Array = super.people_models()
	for p in L.get("people", []):
		if not out.has(String(p.model)):
			out = out + [String(p.model)]
	if not out.has("npc_oak3"):
		out = out + ["npc_oak3"]
	return out

## The trainers' and townsfolk's looks from Shield / Legends Z-A / Legends Arceus (npc_sh2_ / npc_zx_ / npc_la2_, at the
## games' own texture sizes, Z-A's people in the game's own colour presets): they come down after the world opens, nearest
## first and only within sv_field.LATE_RANGE of you (sv_field._fetch_late).
func late_models() -> Array:
	return people_models().filter(func(m): return m.begins_with("npc_sh2_") or m.begins_with("npc_zx_") or m.begins_with("npc_la2_"))

func room_door(room: String):
	for h in L.get("houses", []):
		if String(h.key) == room and h.has("door"):
			return Vector2(float(h.door[0]), float(h.door[1]))
	return null

func extra_models() -> Array:
	_load_paldea()
	_rooms()
	var late := late_models()
	var out := ["plants_me_main_grass01", "plants_me_level_grass01"] + people_models().filter(func(m): return not late.has(m))
	for k in INTERIORS:
		if not out.has(INTERIORS[k].model) and not bool(INTERIORS[k].get("cave", false)):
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

## A battle while surfing (a water Pokémon or a Swimmer): both Pokémon stand on the water, land is out of bounds.
var water_battle := false

## Platforms you can walk on over water (layout "decks": [x0, z0, x1, z1, y, town], tools/town_dress.py: a jetty's planks).
func _deck_at(x: float, z: float) -> float:
	for d in L.get("decks", []):
		if x >= float(d[0]) and x <= float(d[2]) and z >= float(d[1]) and z <= float(d[3]):
			return float(d[4])
	return NAN

func height_at(x: float, z: float) -> float:
	var dk := _deck_at(x, z)
	if not is_nan(dk) and not water_battle:
		return maxf(dk, _land_height(x, z))
	if water_battle:
		var ws := water_surface(x, z)
		if not is_nan(ws):
			return ws
	return _land_height(x, z)

func _land_height(x: float, z: float) -> float:
	if _cave_xz(x):                                # in a cave: its own floor under the point (battles, wild Pokémon)
		var f := _floor_at(Vector3(x, 0, z), pos.y + 2.0)
		return pos.y if is_nan(f) else f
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
	if water_battle:
		return is_nan(water_surface(x, z))
	if _cave_xz(x):
		var f := _floor_at(Vector3(x, 0, z), pos.y + 2.0)
		return is_nan(f) or absf(f - pos.y) > 2.5
	if _tile_at(x, z).is_empty():
		return true                      # open sea (and tiles still downloading)
	if not is_nan(_deck_at(x, z)):
		return false                     # on a jetty
	var h := height_at(x, z)
	if h < 0.25:
		return true
	var w := water_at(x, z)
	if not is_nan(w) and h < w - 0.3:
		return true
	if _in_building(x, z):
		return true
	if _in_wall(x, z):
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
	# Legends Arceus' spawners (sv_paldea use_spawners): fixed points ~22 m apart, filled within 60 m of you
	use_spawners = true
	wild_max = 32
	wild_near = 12.0
	wild_far = 60.0
	wild_keep = 90.0
	wild_every = 0.3
	# the tiles around the start before the first picture
	var sp: Array = Wd.spawn
	pos = Vector3(float(sp[0]), float(sp[1]), float(sp[2]))
	_x3_save(start)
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
	_day_t -= dt
	if _day_t <= 0.0 and _built:
		_day_t = 5.0
		_daylight()
	if _built:
		_zone_step(dt)
		_watch_trainers(dt)
		_kanto_watch(dt)
	if _built and inside == "":
		_stream(dt)
		_place_mouths()
	if _sea:
		_sea.visible = inside == ""
		_floor.visible = inside == ""
	super._process(dt)
	if _built and _in_cave() and not _busy and get("battle") == null:
		_cave_wild(dt)
	if _built and inside == "":
		_surf_wild(dt)
	if _built:
		_items_step(dt)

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
		for c in ["fly", "rise", "dive", "dash", "flyto", "land", "surf"]:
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
	elif surfing:
		TouchControls.hide_chip("fly")
		var ahead := pos + Vector3(sin(heading), 0, cos(heading)) * 2.2
		if is_nan(water_surface(ahead.x, ahead.z)) and _landable(ahead.x, ahead.z):
			if not TouchControls.has_chip("surf"):
				TouchControls.show_chip("surf", "Get off", _surf_off)
		elif TouchControls.has_chip("surf"):
			TouchControls.hide_chip("surf")
	elif not gliding and _can_fly():
		if not TouchControls.has_chip("fly"):
			var r := _rider_pick()
			TouchControls.show_chip("fly", "Fly" + (" (borrowed Charizard)" if r[1] else ""), _take_off)
		var ahead := pos + Vector3(sin(heading), 0, cos(heading)) * 2.2
		if not is_nan(water_surface(ahead.x, ahead.z)):
			if not TouchControls.has_chip("surf"):
				var sr := _surfer_pick()
				TouchControls.show_chip("surf", "Surf" + (" (borrowed Lapras)" if sr[1] else ""), _surf_on)
		elif TouchControls.has_chip("surf"):
			TouchControls.hide_chip("surf")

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
	if not await _mount(int(r[0]), "fly_00", 1.5, TILT):
		_busy = false
		return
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

## Load a ride (its model at 1.5 x life for flyers), find its seat (its back bone) and put it under you.
func _mount(dex: int, idle: String, big: float, tilt: float, seat_frac := -1.0) -> bool:
	_rider_dex = dex
	var path: String = await ModelCache.fetch(ModelCache.key_for(_rider_dex))
	if path == "" or not is_inside_tree():
		return false
	var pm := PokemonModel.new()
	add_child(pm)
	if not pm.load_model(path):
		pm.queue_free()
		return false
	_lit(pm)
	_rider_tilt = 0.0 if pm.motions().has(idle) else tilt
	pm.play(idle if pm.motions().has(idle) else "battle_00")
	var b := pm.visible_aabb()
	var real := maxf(float(Save.sp(_rider_dex).get("height", 170)) / 100.0, 1.8) * big
	var s := real / maxf(b.size.y, 0.001)
	pm.scale = Vector3.ONE * s
	_rider_seat = Vector3(0, (b.position.y + b.size.y * SEAT) * s, -b.size.z * SEAT_BACK * s)
	_seat_sk = null
	_seat_bone = -1
	if seat_frac > 0.0:                  # a swimmer: the seat is the top of its back (its bones sit low in the body)
		_rider_seat = Vector3(0, (b.position.y + b.size.y * seat_frac) * s, 0)
	for c in (pm.find_children("*", "Skeleton3D", true, false) if seat_frac <= 0.0 else []):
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
	pm.position = pos + Vector3(0, -b.position.y * s, 0)
	pm.rotation.y = heading
	_rider = pm
	_update_seat()
	_rider_top = _rider_seat.y * cos(deg_to_rad(_rider_tilt)) - _sink()
	return true

# --- surfing (Let's Go / Scarlet: ride a big Water-type across lakes, rivers and the sea) -----------------------------
var surfing := false
const SURF_SPEED := 7.0
const SURF_DASH := 1.8

## The water surface at a point, NAN where it's land or too shallow to swim.
func water_surface(x: float, z: float) -> float:
	if inside != "":
		return NAN
	var h := _land_height(x, z)
	var w: float = water_at(x, z)
	if not is_nan(w) and w > h + 0.6:
		return w
	if h < -0.6 and not _tile_at(x, z).is_empty():
		return 0.0
	return NAN

## Your Water type of 1 m or more (Gyarados, Lapras, Blastoise...), else a borrowed Lapras: [dex, borrowed?]
func _surfer_pick() -> Array:
	for p in Save.data.get("party", []):
		var dex := int(p.dex)
		var sp := Save.sp(dex)
		if (sp.get("types", []) as Array).has("Water") and int(sp.get("height", 0)) >= 100 and int(p.get("hp", 1)) > 0:
			return [dex, false]
	return [131, true]

func _surf_on() -> void:
	if surfing or flying or _busy:
		return
	var ahead := pos + Vector3(sin(heading), 0, cos(heading)) * 2.2
	var ws := water_surface(ahead.x, ahead.z)
	if is_nan(ws):
		return
	_busy = true
	TouchControls.hide_chip("surf")
	_clear_fly_chips()
	if not await _mount(int(_surfer_pick()[0]), "field_00", 1.3, 0.0, 0.62):
		_busy = false
		return
	se("seq_se_dp_kaidan2")
	var start := pos
	var t := 0.0
	while t < 0.6 and is_inside_tree():                # hop onto its back
		t += get_process_delta_time()
		var k := clampf(t / 0.6, 0, 1)
		pos = start.lerp(Vector3(ahead.x, ws + _rider_top, ahead.z), k)
		pos.y += sin(k * PI) * 0.8
		_ride_pose()
		_place_flyer()
		await get_tree().process_frame
	surfing = true
	_busy = false

func _surf_off() -> void:
	if not surfing or _busy:
		return
	var ahead := pos + Vector3(sin(heading), 0, cos(heading)) * 2.2
	if not _landable(ahead.x, ahead.z):
		return
	_busy = true
	TouchControls.hide_chip("surf")
	var start := pos
	var land := Vector3(ahead.x, height_at(ahead.x, ahead.z), ahead.z)
	var t := 0.0
	while t < 0.6 and is_inside_tree():
		t += get_process_delta_time()
		var k := clampf(t / 0.6, 0, 1)
		pos = start.lerp(land, k)
		pos.y += sin(k * PI) * 0.8
		player.position = pos
		await get_tree().process_frame
	pos = land
	surfing = false
	if _rider:
		_rider.queue_free()
		_rider = null
	_busy = false
	_play("idle")

func _surf_step(dt: float) -> void:
	var v := TouchControls.vector()
	var dir := _cam_dir(v)
	if dir.length() > 1.0:
		dir = dir.normalized()
	var dash := TouchControls.chip_held("dash") or Input.is_physical_key_pressed(KEY_SHIFT)
	var speed := SURF_SPEED * (SURF_DASH if dash else 1.0)
	var nx := pos.x + dir.x * speed * dt
	var nz := pos.z + dir.z * speed * dt
	var ws := water_surface(nx, nz)
	if not is_nan(ws):
		pos.x = nx
		pos.z = nz
	var here := water_surface(pos.x, pos.z)
	var y := (here if not is_nan(here) else 0.0) + _rider_top - 0.35 + sin(Time.get_ticks_msec() * 0.002) * 0.05
	pos.y = lerpf(pos.y, y, 1.0 - exp(-6.0 * dt))
	if dir.length() > 0.1:
		heading = lerp_angle(heading, atan2(dir.x, dir.z), 1.0 - exp(-5.0 * dt))
	_rider_anim("field_02" if dir.length() > 0.1 else "field_00")
	_ride_pose()
	_place_flyer()
	cam_dist = lerpf(cam_dist, ZA_DIST + 2.0, 1.0 - exp(-2.0 * dt))
	_update_chips()
	_update_camera(dt)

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
	if not _built or _busy or inside != "" or piloting():
		super._physics_process(dt)
		return
	if flying:
		_fly_step(dt)
	elif surfing:
		_surf_step(dt)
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
	var m := ZaMenu.open_fly(self, list)          # Z-A's map screen with your visited towns on it
	await m.closed
	if m.picked >= 0:
		_fly_to(list[m.picked])

## The map Z-A's map screen shows (za_menu.gd): Kanto drawn from the world's land (tools/kanto_map.py).
func map_info() -> Dictionary:
	var f := FileAccess.open("res://assets/sv/kanto/map.json", FileAccess.READ)
	var j = JSON.parse_string(f.get_as_text()) if f else null
	if not (j is Dictionary):
		return {}
	return {"image": "res://assets/sv/kanto/map.png", "region": j.region}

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

## Saves from before 0.4.104 hold a position in the old x9 Kanto: the land is x3 now and the map is the same one scaled, so
## the spot is the old one / 3 (the heights didn't change).
static func _x3_save(loc: Dictionary) -> void:
	if loc.has("pos") and not loc.get("kanto_x3", false) and String(loc.get("scene", "")) == "sv_world":
		var p: Array = loc.pos
		loc["pos"] = [float(p[0]) / 3.0, float(p[1]), float(p[2]) / 3.0]
	loc["kanto_x3"] = true

# --- wild zones (tools/wild_zone.py -> layout "wild_zones"; WORLD_DRESSING_PLAN.md section 10) ----------------------------
## Open country beside the routes, built as Legends Arceus / Sword-Shield build theirs: sub-biomes with their own Pokémon
## (each spawner has its biome's table, a level band by distance from the entrance and a behaviour), one strong Pokémon
## walking a patrol, berry trees (picked once a day), a camp (rest: the party is healed), a name banner on the way in.
var _zone_sp := {}                # "i,j" spawner cell -> the zone's spawner there
var _zone_poly := {}              # zone -> PackedVector2Array
var _zone_now := ""
var _zone_t := 0.0
var _strong := {}                 # zone -> {w (a wild entry), i (path point)}
var _banner: Label

func _zones_load() -> void:
	for zn in L.get("wild_zones", {}):
		var Z: Dictionary = L.wild_zones[zn]
		var poly := PackedVector2Array()
		for p in Z.polygon:
			poly.append(Vector2(float(p[0]), float(p[1])))
		_zone_poly[zn] = poly
		for sp in Z.spawners:
			_zone_sp[String(sp.key)] = sp

## A zone's own lights after dark (layout zone "lights"): the camp's fire, the lighthouse's lamp with a slow beam.
var _zone_lights: Array = []

## Inland ponds (layout "ponds": [x, z, r, y, town], tools/land_relief.py `pond`): the sea is one plane at y 0, so
## water above sea level needs its own surface. A flat disc a little wider than the pond; the banks hide its rim.
func _ponds_make() -> void:
	for q in L.get("ponds", []):
		var pm := PlaneMesh.new()
		pm.size = Vector2(float(q[2]), float(q[2])) * 2.0
		var mi := MeshInstance3D.new()
		mi.mesh = pm
		mi.material_override = SvAssets.water_material(Color(0.14, 0.44, 0.58, 0.8))
		mi.position = Vector3(float(q[0]), float(q[3]), float(q[1]))
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(mi)
		_outdoor.append(mi)

func _zone_lights_make() -> void:
	for zn in L.get("wild_zones", {}):
		for l in L.wild_zones[zn].get("lights", []):
			var c: Array = l.get("color", [1.0, 0.8, 0.5])
			var at := Vector3(float(l.pos[0]), float(l.pos[1]), float(l.pos[2]))
			var o := OmniLight3D.new()
			o.position = at
			o.light_color = Color(c[0], c[1], c[2])
			o.omni_range = float(l.get("range", 10.0)) if String(l.kind) == "fire" else 16.0
			o.light_energy = float(l.get("energy", 2.0))
			o.shadow_enabled = false
			o.visible = false
			add_child(o)
			_outdoor.append(o)
			var e := {"omni": o, "kind": String(l.kind), "at": at, "base": float(l.get("energy", 2.0))}
			if String(l.kind) == "beacon":
				var sp := SpotLight3D.new()
				sp.position = at
				sp.light_color = Color(c[0], c[1], c[2])
				sp.spot_range = float(l.get("range", 70.0))
				sp.spot_angle = 16.0
				sp.light_energy = float(l.get("energy", 3.0)) * 2.0
				sp.shadow_enabled = false
				sp.visible = false
				add_child(sp)
				_outdoor.append(sp)
				e["spot"] = sp
				var lamp := MeshInstance3D.new()         # the lantern itself: a small bright ball you can see from the town
				var ball := SphereMesh.new()
				ball.radius = 0.55; ball.height = 1.1; ball.radial_segments = 10; ball.rings = 5
				var bm := StandardMaterial3D.new()
				bm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
				bm.albedo_color = Color(c[0], c[1], c[2]) * 1.6
				ball.material = bm
				lamp.mesh = ball
				lamp.position = at - Vector3(0, 1.3, 0)
				lamp.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
				lamp.visible = false
				add_child(lamp)
				_outdoor.append(lamp)
				e["lamp"] = lamp
			_zone_lights.append(e)

func _zone_lights_step(dt: float) -> void:
	var on: bool = DayClock.lamps_on() and inside == ""
	for e in _zone_lights:
		var near: bool = on and (e.at as Vector3).distance_to(pos) < (400.0 if e.kind == "beacon" else 90.0)
		(e.omni as OmniLight3D).visible = near
		if e.kind == "fire" and near:
			(e.omni as OmniLight3D).light_energy = float(e.base) * (0.85 + 0.15 * sin(Time.get_ticks_msec() * 0.011) + 0.08 * sin(Time.get_ticks_msec() * 0.037))
		if e.has("spot"):
			var sp: SpotLight3D = e.spot
			sp.visible = near
			if e.has("lamp"):
				(e.lamp as MeshInstance3D).visible = near
			if near:
				sp.rotation = Vector3(deg_to_rad(-9.0), Time.get_ticks_msec() * 0.00045, 0.0)     # a turn every ~14 s

func _zone_at(x: float, z: float, margin := 0.0) -> String:
	for zn in _zone_poly:
		var b: Array = L.wild_zones[zn].bounds
		if x < float(b[0]) - margin or x > float(b[2]) + margin or z < float(b[1]) - margin or z > float(b[3]) + margin:
			continue
		if margin > 0.0 or Geometry2D.is_point_in_polygon(Vector2(x, z), _zone_poly[zn]):
			return zn
	return ""

func _spawner_at(i: int, j: int) -> Dictionary:
	var key := "%d,%d" % [i, j]
	if _spawners.has(key):
		return _spawners[key]
	if _zone_sp.has(key):
		var t: Dictionary = _zone_sp[key]
		var sp := {"key": key, "x": float(t.x), "z": float(t.z), "r": float(t.r), "n": int(t.n), "left": int(t.n), "group": {}, "ok": -1,
			"appear": wild_far, "keep": wild_far + 4.0, "table": t.table}
		_spawners[key] = sp
		return sp
	if _zone_at((i + 0.5) * SPAWN_CELL, (j + 0.5) * SPAWN_CELL) != "":
		_spawners[key] = {}                 # inside a zone only its own spawners
		return {}
	return super._spawner_at(i, j)

func _pick_for(spawner: Dictionary) -> Dictionary:
	if not spawner.has("table"):
		return super._pick_for(spawner)
	var night := DayClock.bucket() == "night"
	var table: Array = (spawner.table as Array).filter(func(e): return String(e.get("time", "")) == "" \
		or (String(e.time) == "night") == night)
	if table.is_empty():
		table = spawner.table
	var n := 0
	for e in table:
		n += int(e.w)
	var roll := randi() % maxi(n, 1)
	for e in table:
		roll -= int(e.w)
		if roll < 0:
			return e
	return table[0]

## Behaviours: skittish ones bolt when you come near, aggressive ones come for you, sleepers don't stir until you are on
## top of them; grazers and flocks wander as wild Pokémon always did.
func _wild_step(w: Dictionary, dt: float) -> void:
	var bh := String(w.sp.get("behave", ""))
	if (bh == "skittish" or bh == "aggressive" or bh == "sleep") and battle == null and float(w.grow) >= 1.0:
		var pm: PokemonModel = w.node
		var here := pm.position - Vector3(0, w.offset, 0)
		var to_me := Vector2(pos.x - here.x, pos.z - here.z)
		var d := to_me.length()
		if d < 0.6 + float(w.get("h", 0.5)) * 0.6:
			_wild_meet(w)
			return
		if bh == "sleep":
			if d > 2.5:
				return
		elif (bh == "skittish" and d < 7.0) or (bh == "aggressive" and d < 11.0 and not flying):
			var dir := to_me / maxf(d, 0.01) * (-1.0 if bh == "skittish" else 1.0)
			var sp := float(w.sp.speed) * (2.4 if bh == "skittish" else 1.9)
			var nx := here.x + dir.x * sp * dt
			var nz := here.z + dir.y * sp * dt
			if w.has("home") and bh == "skittish" and Vector2(nx, nz).distance_to(w.home) > float(w.home_r) + 14.0:
				return                           # cornered at the edge of its range: it stops and watches you
			if not blocked_at(nx, nz) and _roam_ok(nx, nz):
				pm.position = Vector3(nx, height_at(nx, nz) + w.offset, nz)
				pm.rotation.y = lerp_angle(pm.rotation.y, atan2(dir.x, dir.y), 1.0 - exp(-10.0 * dt))
				_wild_anim(w, "field_03")
				w.walking = false
				w.wait = 1.5
			return
	super._wild_step(w, dt)

func _zone_step(dt: float) -> void:
	_zone_t -= dt
	if _zone_t <= 0.0:
		_zone_t = 0.5
		var zn := _zone_at(pos.x, pos.z) if inside == "" else ""
		if zn != _zone_now:
			_zone_now = zn
			if zn != "":
				_show_banner(String(L.wild_zones[zn].name))
		for z2 in L.get("wild_zones", {}):
			_strong_keep(z2)
		_finds()
	for z2 in _strong:
		_strong_walk(z2, dt)
	_zone_lights_step(dt)

func _show_banner(text: String) -> void:
	if _banner == null:
		var cl := CanvasLayer.new()
		cl.layer = 6
		add_child(cl)
		_banner = Label.new()
		_banner.set_anchors_and_offsets_preset(Control.PRESET_CENTER_TOP)
		_banner.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		_banner.mouse_filter = Control.MOUSE_FILTER_IGNORE
		var bf := ZaFont._otf("za_univers_boldcond.otf")
		if bf != null:
			_banner.add_theme_font_override("font", bf)
		_banner.add_theme_color_override("font_color", Color(1, 1, 1))
		_banner.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.7))
		_banner.add_theme_constant_override("outline_size", 10)
		cl.add_child(_banner)
	var short := minf(get_viewport().get_visible_rect().size.x, get_viewport().get_visible_rect().size.y)
	_banner.add_theme_font_size_override("font_size", int(short * 0.07))
	_banner.text = text
	_banner.position.y = short * 0.12
	_banner.modulate.a = 0.0
	var tw := create_tween()
	tw.tween_property(_banner, "modulate:a", 1.0, 0.5)
	tw.tween_interval(2.6)
	tw.tween_property(_banner, "modulate:a", 0.0, 0.8)

## The zone's strong Pokémon: out whenever you are within 150 m of its patrol, walking it point to point.
func _strong_keep(zn: String) -> void:
	var S: Dictionary = L.wild_zones[zn].strong
	var path: Array = S.path
	var p0 := Vector2(float(path[0][0]), float(path[0][1]))
	var near: bool = p0.distance_to(Vector2(pos.x, pos.z)) < 150.0 and inside == "" and not Save.data.get("flags", {}).has("strong_" + zn + "_" + _today())
	if _strong.has(zn):
		var e: Dictionary = _strong[zn]
		if not near or not _wild.has(e.w):
			if _wild.has(e.w):
				_wild_remove(e.w)
			_strong.erase(zn)
		return
	if not near or _wild_loading or _tile_at(p0.x, p0.y).is_empty():
		return
	_strong[zn] = {"w": {}, "i": 1}
	var sp := {"dex": int(S.dex), "name": String(S.get("name", "")), "w": 1, "h": float(S.h), "speed": float(S.speed),
		"min": int(S.lv), "max": int(S.lv), "behave": "strong"}
	var w := await _wild_put(sp, Vector3(p0.x, height_at(p0.x, p0.y), p0.y))
	if w.is_empty() or not _strong.has(zn):
		_strong.erase(zn)
		return
	w.scale = float(w.scale) * float(S.get("scale", 1.2))
	w.h = float(w.h) * float(S.get("scale", 1.2))
	w.offset = float(w.offset) * float(S.get("scale", 1.2))
	w["strong"] = zn
	_strong[zn].w = w

func _strong_walk(zn: String, dt: float) -> void:
	var e: Dictionary = _strong[zn]
	if e.w.is_empty() or not _wild.has(e.w) or battle != null:
		return
	var w: Dictionary = e.w
	var path: Array = L.wild_zones[zn].strong.path
	var t := Vector2(float(path[int(e.i)][0]), float(path[int(e.i)][1]))
	var pm: PokemonModel = w.node
	var here := Vector2(pm.position.x, pm.position.z)
	if here.distance_to(t) < 0.6:
		e.i = (int(e.i) + 1) % path.size()
		return
	var dir := (t - here).normalized()
	here += dir * float(w.sp.speed) * dt
	pm.position = Vector3(here.x, height_at(here.x, here.y) + w.offset, here.y)
	pm.rotation.y = lerp_angle(pm.rotation.y, atan2(dir.x, dir.y), 1.0 - exp(-5.0 * dt))
	_wild_anim(w, "field_02")
	w.walking = true                       # so the usual wandering leaves it alone
	w.target = pm.position
	w.wait = 1.0

func _today() -> String:
	var d := Time.get_date_dict_from_system()
	return "%04d%02d%02d" % [d.year, d.month, d.day]

## Berry trees (once a day each) and the camp: Z-A's floating prompt when you stand by one.
func _finds() -> void:
	if _busy or battle != null or inside != "" or (_box and _box.visible):
		action_help_off("find")
		return
	var me := Vector2(pos.x, pos.z)
	for zn in L.get("wild_zones", {}):
		var Z: Dictionary = L.wild_zones[zn]
		for b in Z.get("berries", []):
			var at := Vector3(float(b.pos[0]), float(b.pos[1]), float(b.pos[2]))
			if me.distance_to(Vector2(at.x, at.z)) < 2.4 and not Save.data.get("flags", {}).has(String(b.id) + "_" + _today()):
				action_help("find", "A", "Pick", at + Vector3(0, 1.6, 0), _pick_berry.bind(b))
				return
		var c = Z.get("camp")
		if c != null:
			var at := Vector3(float(c.pos[0]), float(c.pos[1]), float(c.pos[2]))
			if me.distance_to(Vector2(at.x, at.z)) < 3.0:
				action_help("find", "A", "Rest", at + Vector3(0, 1.4, 0), _camp_rest)
				return
	action_help_off("find")

func _pick_berry(b: Dictionary) -> void:
	action_help_off("find")
	if not Save.data.has("flags"):
		Save.data["flags"] = {}
	Save.data.flags[String(b.id) + "_" + _today()] = true
	Save.add_item(int(b.item), int(b.n))
	Save.save_game()
	se("seq_se_dp_select")
	await _say(["You picked %d %s!" % [int(b.n), String(b.name) if int(b.n) == 1 else String(b.name).replace("Berry", "Berries")]])

func _camp_rest() -> void:
	action_help_off("find")
	for p in Save.data.get("party", []):
		p["hp"] = Save.stats(p).hp
		p["status"] = ""
		for m in p.get("moves", []):
			m["pp"] = int(Save.moves.get(str(m.id), {}).get("pp", m.pp))
	se("seq_asa")
	Save.save_game()
	await _say(["You rested by the fire.\nYour Pokémon are full of energy again!"])

## The towns' daily life (scripts/town_life.gd: routines, ambient walkers, yard Pokémon, lamps) and the light of the hour.
var life: TownLife
var _day_t := 0.0

## Outdoor light by the phone's clock (DayClock.look): the day look is the one the game always had; dusk warms and dims,
## night is blue and dim. Indoors and in caves keep their own light (sv_field._light_inside).
func _daylight() -> void:
	if inside != "" or _env == null:
		return
	var k := DayClock.look()
	var e := _env.environment
	_sun.light_energy = float(k.sun)
	_sun.light_color = k.sun_col
	e.ambient_light_energy = float(k.ambient)
	_out_ambient = float(k.ambient)
	e.fog_light_color = k.fog
	var sky := e.sky.sky_material as ShaderMaterial
	if sky:
		sky.set_shader_parameter("zenith", k.zenith)
		sky.set_shader_parameter("horizon", k.horizon)
		sky.set_shader_parameter("sea", k.sea)
		sky.set_shader_parameter("cloud_light", float(k.clouds))

func _after_build() -> void:
	set_meta("scene_id", "sv_world")
	_daylight()
	life = TownLife.new()
	add_child(life)
	life.setup(self)
	_zones_load()
	_zone_lights_make()
	_ponds_make()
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
	_caves()

# --- Kanto's caves (tools/lge_caves.py -> data/kanto/caves.json): Let's Go's cave floors drawn with Scarlet's rock ------
## Each cave is one room holding all its floors side by side; ladders and holes are warps inside it, the mouths lead out.
## Its model downloads the first time you go in (sv_field._go_in). Wild Pokémon: FireRed's table for the floor you're on.
var CAVES := {}
var _cave_wild_t := 1.0
const CAVE_WILD_MAX := 5

func _caves() -> void:
	cave_doors = []
	var f := FileAccess.open("res://data/kanto/caves.json", FileAccess.READ)
	if f == null:
		return
	var d = JSON.parse_string(f.get_as_text())
	if not (d is Dictionary):
		return
	CAVES = d
	_buildings()
	for area in CAVES:
		var c: Dictionary = CAVES[area]
		var e0: Dictionary = c.entrances[0] if not (c.entrances as Array).is_empty() else {}
		var sp0: Array = e0.get("spawn", [0.0, 0.0, 0.0])
		INTERIORS[String(area)] = {"model": String(c.model), "spawn": Vector3(float(sp0[0]), float(sp0[1]), float(sp0[2])),
			"heading": 0.0, "cave": true, "name": String(c.name)}
		ROOM_WARPS[String(area)] = c.warps
		for e in c.entrances:
			var sp: Array = e.spawn
			# face away from the nearest way out: into the cave
			var best := INF
			var h := 0.0
			for w in c.warps:
				if not w.has("out"):
					continue
				var q: Array = w.pos
				var dd := Vector2(float(q[0]) - float(sp[0]), float(q[2]) - float(sp[2]))
				if dd.length() < best:
					best = dd.length()
					h = atan2(-dd.x, -dd.y) if dd.length() > 0.1 else 0.0
			cave_doors.append({"key": String(area), "world": e.world, "spawn": sp, "in_heading": h})

## The cave mouths stand where Let's Go's doors are, placed once the land under them has streamed in.
var _mouths: Array = []            # [{node, at: Vector2, placed}]

# --- Kanto's buildings with no house of their own (tools/lge_buildings.py -> data/kanto/buildings.json): the route gates,
## rest houses and Centers, the Underground Path, the S.S. Anne, upper floors, the Game Corner basement, the Elite Four.
## Each floor is a Scarlet / Legends Z-A room; its doors are the chips at the way in.
var BUILDINGS := {}

func _buildings() -> void:
	var f := FileAccess.open("res://data/kanto/buildings.json", FileAccess.READ)
	if f == null:
		return
	var d = JSON.parse_string(f.get_as_text())
	if not (d is Dictionary):
		return
	BUILDINGS = d.get("floors", {})
	for z in BUILDINGS:
		var b: Dictionary = BUILDINGS[z]
		var sp: Array = b.spawn
		INTERIORS[String(z)] = {"model": String(b.model), "spawn": Vector3(float(sp[0]), float(sp[1]), float(sp[2])),
			"heading": float(b.heading), "name": String(b.name)}
		ROOM_EXITS[String(z)] = b.exits
		for e in b.entrances:
			cave_doors.append({"key": String(z), "world": e.world, "spawn": sp, "in_heading": float(b.heading), "building": true})
	var hx: Dictionary = d.get("house_exits", {})
	for k in hx:
		ROOM_EXITS[String(k)] = [{"label": "Go out", "door": true}] + (hx[k] as Array)

## The Indigo Plateau's signs (Let's Go has no look-at spot there): outside the League's door and in each Elite Four room.
func _indigo_signs() -> void:
	var signs: Array = L.get("signs", [])
	for h in L.get("houses", []):
		if String(h.get("key", "")) == "town010_t010champ":
			var d: Array = h.door
			signs.append({"pos": [float(d[0]) + 3.0, 0.0, float(d[1]) + 4.0], "town": "town010",
				"lines": ["INDIGO PLATEAU\nPokémon League Headquarters", "Only Trainers holding all eight Kanto Badges\nmay challenge the Elite Four."]})
	var rooms := {"t010champ02": "WILL\nof the Elite Four", "t010champ03": "KOGA\nof the Elite Four",
		"t010champ04": "BRUNO\nof the Elite Four", "t010champ05": "KAREN\nof the Elite Four",
		"t010champ06": "The Champion's room", "t010champ07": "HALL OF FAME\nThe Champions of the Pokémon League"}
	for z in rooms:
		if BUILDINGS.has(z):
			var sp: Array = BUILDINGS[z].spawn
			signs.append({"pos": [float(sp[0]) + 1.6, 0.0, float(sp[2]) - 1.0], "room": z, "lines": [rooms[z]]})
	L["signs"] = signs

## The League's rules: eight Badges to go in, and each Elite Four member beaten before the next door opens.
func _exit_blocked(e: Dictionary) -> String:
	var to := String(e.get("zone", ""))
	if to == "t010champ02" and (Save.data.get("badges", []) as Array).size() < 8:
		return "League attendant: I'm sorry, only Trainers holding all eight Kanto Badges may go on."
	if inside.begins_with("t010champ0") and to.begins_with("t010champ0") and to > inside:
		var beaten: Array = Save.data.get("beaten", [])
		for n in _npcs:
			var tr: Dictionary = n.get("trainer", {})
			if String(n.get("room", "")) == inside and not tr.is_empty() and not beaten.has(String(tr.get("id", ""))):
				return "The way on stays shut until %s has been beaten." % String(tr.get("name", "this room's Trainer"))
	return ""

## The people standing in those rooms (L.people, added once by people_models).
func _building_people(out: Array) -> void:
	for z in BUILDINGS:
		for p in BUILDINGS[z].people:
			var e: Dictionary = (p as Dictionary).duplicate()
			e["room"] = String(z)
			e["wander"] = false
			if e.has("trainer"):
				e["action"] = "battle"
				e["trainer"] = _trainer_of(e.trainer)
			out.append(e)

# --- Kanto's own songs (HeartGold's Kanto themes, tools/sdat_render.py -> R2 music/v1) ---------------------------------
const TOWN_SONG := {"town001": "seq_gs_t_masara", "town002": "seq_gs_c_tokiwa", "town003": "seq_gs_c_nibi",
	"town004": "seq_gs_c_hanada", "town005": "seq_gs_t_chion", "town006": "seq_gs_c_kuchiba", "town007": "seq_gs_c_tamamushi",
	"town008": "seq_gs_c_sekichiku", "town009": "seq_gs_t_guren", "town010": "seq_gs_pokesen", "town011": "seq_gs_c_yamabuki"}
const CAVE_SONG := {"r023d01": "seq_gs_d_champroad"}
## Routes by the four Kanto route themes of HeartGold (Route 1, Route 3, Route 11, Route 24 families).
func _route_song(r: String) -> String:
	var n := int(r.trim_prefix("road")) if r.begins_with("road") else 0
	if n in [1, 2, 22, 23]:
		return "seq_gs_r_1_26"
	if n in [11, 12, 13, 14, 15, 19, 20, 21]:
		return "seq_gs_r_10_11"
	if n in [24, 25]:
		return "seq_gs_r_12_24"
	return "seq_gs_r_9_03"

const KANTO_SONGS := true

func update_music() -> void:
	if get("battle") != null:
		return                         # the battle has its own song
	var song := ""
	if inside != "":
		if CAVES.has(inside):
			song = CAVE_SONG.get(inside, "seq_gs_d_iwayama")
		elif inside.contains("pc") or inside == "town010_t010champ":
			song = "seq_gs_pokesen"
		elif inside.contains("gym"):
			song = "seq_gs_gym"
		elif inside.contains("fs"):
			song = "seq_gs_fs"
		elif inside == "town001_t001r03":
			song = "seq_gs_ohkido_rabo"
		elif inside.begins_with("t010champ"):
			song = "seq_gs_gym"
		elif inside.begins_with("s001"):
			song = "seq_gs_safari_house"
		elif inside.begins_with("town"):
			song = TOWN_SONG.get(inside.substr(0, 7), "seq_gs_t_masara")
		else:
			song = _route_song(route_here()) if not inside.begins_with("t") else TOWN_SONG.get("town" + inside.substr(1, 3), "seq_gs_pokesen")
	else:
		var best := TOWN_RADIUS
		for h in L.houses:
			if not h.has("door"):
				continue
			var d: Array = h.door
			var dd := Vector2(pos.x, pos.z).distance_to(Vector2(float(d[0]), float(d[1])))
			if dd < best:
				best = dd
				song = TOWN_SONG.get(String(h.get("town", "")), "")
		if song == "":
			var r := route_here()
			song = "seq_gs_d_tokiwanomori3" if r == "forest001" else _route_song(r)
	Music.play(song)

# --- items lying around (tools/kanto_items.py -> data/kanto/items.json: FireRed's item balls) ------------------------
var _items: Array = []              # [{e, node}]
var _item_near = null

func _load_items() -> void:
	var f := FileAccess.open("res://data/kanto/items.json", FileAccess.READ)
	if f == null:
		return
	var d = JSON.parse_string(f.get_as_text())
	if not (d is Array):
		return
	for e in d:
		_items.append({"e": e, "node": null})

func _picked(e: Dictionary) -> bool:
	return (Save.data.get("flags", {}) as Dictionary).has("item_" + String(e.id))

## A Poké Ball on the ground with Scarlet's sparkle over it.
func _ball_node() -> Node3D:
	var n := Node3D.new()
	for half in 2:
		var mi := MeshInstance3D.new()
		var sm := SphereMesh.new()
		sm.radius = 0.16
		sm.height = 0.16
		sm.is_hemisphere = true
		mi.mesh = sm
		var m := StandardMaterial3D.new()
		m.albedo_color = Color(0.86, 0.1, 0.12) if half == 0 else Color(0.95, 0.95, 0.95)
		m.roughness = 0.35
		mi.material_override = m
		mi.rotation.x = 0.0 if half == 0 else PI
		mi.position.y = 0.16
		n.add_child(mi)
	var glint := MeshInstance3D.new()
	var q := QuadMesh.new()
	q.size = Vector2(0.7, 0.7)
	glint.mesh = q
	var gm := StandardMaterial3D.new()
	gm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	gm.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	gm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	gm.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	var img := Image.create(32, 32, false, Image.FORMAT_RGBA8)
	for y in 32:
		for x in 32:
			var dx := absf(x - 15.5) / 15.5
			var dy := absf(y - 15.5) / 15.5
			var a := clampf(1.0 - minf(dx, dy) * 9.0, 0, 1) * clampf(1.0 - maxf(dx, dy), 0, 1) + clampf(0.6 - Vector2(dx, dy).length(), 0, 1)
			img.set_pixel(x, y, Color(1.0, 0.95, 0.7, clampf(a, 0, 1)))
	gm.albedo_texture = ImageTexture.create_from_image(img)
	glint.material_override = gm
	glint.position.y = 0.55
	glint.name = "glint"
	n.add_child(glint)
	return n

func _items_step(dt: float) -> void:
	var t := Time.get_ticks_msec() * 0.003
	_item_near = null
	for it in _items:
		var e: Dictionary = it.e
		var room := String(e.get("room", ""))
		if it.node == null:
			if _picked(e):
				continue
			var p: Array = e.pos
			if room == "":
				if _tile_at(float(p[0]), float(p[2])).is_empty():
					continue
				var n := _ball_node()
				n.position = Vector3(float(p[0]), height_at(float(p[0]), float(p[2])), float(p[2]))
				add_child(n)
				it.node = n
			elif room == inside:
				var at := IN_AT + Vector3(float(p[0]), 0.0, float(p[2]))
				var y = p[1]
				if y == null:                    # a cave floor: the ground under the spot
					var q := PhysicsRayQueryParameters3D.create(at + Vector3(0, 80, 0), at + Vector3(0, -80, 0), 1)
					var hit := get_world_3d().direct_space_state.intersect_ray(q)
					if not hit:
						continue
					at.y = float(hit.position.y)
				else:
					at.y = IN_AT.y + float(y)
				var n := _ball_node()
				n.position = at
				add_child(n)
				it.node = n
			else:
				continue
		var nd: Node3D = it.node
		nd.visible = room == inside
		if room != "" and room != inside:
			nd.queue_free()                         # rebuilt next time you're in that room
			it.node = null
			continue
		var g := nd.get_node("glint") as Node3D
		g.scale = Vector3.ONE * (0.75 + 0.25 * sin(t + nd.position.x))
		if nd.visible and Vector2(pos.x - nd.position.x, pos.z - nd.position.z).length() < 1.6 and absf(pos.y - nd.position.y) < 1.5:
			_item_near = it
	if _item_near != null and not _busy and get("battle") == null:
		var nd2: Node3D = _item_near.node
		action_help("item", "item:%d" % nd2.get_instance_id(), "Pick Up", nd2.global_position + Vector3(0, 0.6, 0), _pick_up)
	else:
		action_help_off("item")

func _pick_up() -> void:
	var it = _item_near
	if it == null or _busy:
		return
	var e: Dictionary = it.e
	var flags: Dictionary = Save.data.get("flags", {})
	flags["item_" + String(e.id)] = true
	Save.data["flags"] = flags
	Save.add_item(int(e.item), 1)
	action_help_off("item")
	if it.node:
		(it.node as Node3D).queue_free()
		it.node = null
	_play("idle")
	se("seq_fanfa1")
	await _say(["You found a %s!\nYou put it in your Bag." % String(Save.item(int(e.item)).get("name", e.name))])
	Save.save_game()

func cave_mouths() -> void:
	for c in cave_doors:
		if c.get("building", false):
			continue                 # a gate's or rest house's door is part of the land's own building shapes
		var w: Array = c.world
		var m := _mouth()
		m.visible = false
		add_child(m)
		_mouths.append({"node": m, "at": Vector2(float(w[0]), float(w[2])), "placed": false})

func _place_mouths() -> void:
	for m in _mouths:
		if m.placed or _tile_at(m.at.x, m.at.y).is_empty():
			continue
		var at := Vector3(m.at.x, height_at(m.at.x, m.at.y), m.at.y)
		# the opening faces the open ground: the way with the most level, walkable land in front of it
		var best := -INF
		var a := 0.0
		for i in 16:
			var t := TAU * i / 16.0
			var fx := at.x + sin(t) * 6.0
			var fz := at.z + cos(t) * 6.0
			var score := -absf(height_at(fx, fz) - at.y) - (100.0 if blocked_at(fx, fz) else 0.0)
			if score > best:
				best = score
				a = t
		var n: Node3D = m.node
		n.rotation.y = a
		n.position = at - Vector3(sin(a), 0, cos(a)) * 1.2
		n.visible = inside == ""
		m.placed = true

## A cave mouth: a dark opening under a rough rock arch (Scarlet's cliff rock, layer 42 of the land's strip).
func _mouth() -> Node3D:
	var n := Node3D.new()
	var rock := StandardMaterial3D.new()
	rock.albedo_color = Color(0.42, 0.38, 0.34)
	rock.roughness = 1.0
	var dark := StandardMaterial3D.new()
	dark.albedo_color = Color(0.02, 0.02, 0.03)
	dark.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	var hole := MeshInstance3D.new()
	var q := QuadMesh.new()
	q.size = Vector2(3.0, 3.2)
	hole.mesh = q
	hole.material_override = dark
	hole.position = Vector3(0, 1.6, -0.6)
	n.add_child(hole)
	var rng := RandomNumberGenerator.new()
	rng.seed = 7
	for i in 9:                                   # boulders around the opening
		var t := PI * (i / 8.0)
		var b := MeshInstance3D.new()
		var sm := SphereMesh.new()
		var r := rng.randf_range(0.9, 1.5)
		sm.radius = r
		sm.height = r * 1.7
		sm.radial_segments = 7
		sm.rings = 4
		b.mesh = sm
		b.material_override = rock
		b.position = Vector3(cos(t) * 2.3, sin(t) * 2.6 + 0.2, -0.9 + rng.randf_range(-0.3, 0.3))
		b.rotation = Vector3(rng.randf() * TAU, rng.randf() * TAU, rng.randf() * TAU)
		n.add_child(b)
	return n

func _in_cave() -> bool:
	return inside != "" and bool(INTERIORS.get(inside, {}).get("cave", false))

func _cave_xz(x: float) -> bool:
	return _in_cave() and x > IN_AT.x - 2000.0

## The floor of the cave you're in (room coordinates) and its FireRed table.
func _cave_floor_here() -> Dictionary:
	var c: Dictionary = CAVES.get(inside, {})
	var lx := pos.x - IN_AT.x
	var lz := pos.z - IN_AT.z
	for z in c.get("floors", {}):
		var fl: Dictionary = c.floors[z]
		var b: Array = fl.box
		if lx >= float(b[0]) and lz >= float(b[1]) and lx <= float(b[2]) and lz <= float(b[3]):
			return fl
	return {}

func _cave_wild(dt: float) -> void:
	for w in _wild.duplicate():
		if String(w.get("cave", "")) == inside:
			_wild_step(w, dt)
	_cave_wild_t -= dt
	if _cave_wild_t > 0.0 or _wild_loading:
		return
	_cave_wild_t = 0.8
	for w in _wild.duplicate():
		if String(w.get("cave", "")) == inside and (w.node as Node3D).position.distance_to(pos) > 30.0:
			_wild_remove(w)
	if _wild.filter(func(w): return String(w.get("cave", "")) == inside).size() >= CAVE_WILD_MAX:
		return
	var fl := _cave_floor_here()
	var table: Array = fl.get("wild", [])
	if table.is_empty():
		return
	for _try in 12:
		var a := randf() * TAU
		var r := randf_range(6.0, 18.0)
		var x := pos.x + cos(a) * r
		var z := pos.z + sin(a) * r
		var y := _floor_at(Vector3(x, 0, z), pos.y + 3.0)
		if is_nan(y) or absf(y - pos.y) > 2.5:
			continue
		var n := 0
		for sp in table:
			n += int(sp.w)
		var roll := randi() % maxi(n, 1)
		var pick: Dictionary = table[0]
		for sp in table:
			roll -= int(sp.w)
			if roll < 0:
				pick = sp
				break
		var key := inside
		var w := await _wild_put(pick, Vector3(x, y, z))
		if w.is_empty():
			return
		if inside != key:
			_wild_remove(w)
			return
		w["cave"] = key
		w["home"] = Vector2(x, z)
		w["home_r"] = 6.0
		return

# --- Surf encounters (FireRed's water tables, tools/kanto_surf.py) ------------------------------------------------------
## While you surf, Pokémon surface around you on the water (up to SURF_WILD_MAX, 10-28 m off) and swim about; swim into
## one and the battle happens right there on the water (water_battle). The table: the nearest route's (within 250 m),
## else a town's with water (within 260 m of its middle), else the open sea's. They dive away when you get off.
const SURF_WILD_MAX := 4
var _surf_wild_t := 0.0

func _surf_table() -> Array:
	var zn := _zone_at(pos.x, pos.z, 40.0)
	if zn != "" and not (L.wild_zones[zn].swimmers as Array).is_empty():
		return L.wild_zones[zn].swimmers       # a wild zone's own swimmers
	var best := 260.0
	var table: Array = []
	var st: Dictionary = L.get("surf_towns", {})
	for k in st:
		var d := Vector2(float(st[k].at[0]) - pos.x, float(st[k].at[1]) - pos.z).length()
		if d < best:
			best = d
			table = st[k].wild
	if table.is_empty():
		var r := route_here()
		if r != "":
			table = L.routes[r].get("surf", [])
	if table.is_empty():
		table = L.get("surf_sea", [])
	return table

func _surf_wild(dt: float) -> void:
	var mine := _wild.filter(func(w): return w.get("water", false))
	if not surfing:
		if get("battle") == null and not water_battle:
			for w in mine:
				_wild_remove(w)                       # they dive when you leave the water
		return
	for w in mine:
		_surf_swim(w, dt)
	if _busy or get("battle") != null:
		return
	_surf_wild_t -= dt
	if _surf_wild_t > 0.0 or _wild_loading:
		return
	_surf_wild_t = 1.0
	for w in mine:
		if (w.node as Node3D).position.distance_to(pos) > 45.0:
			_wild_remove(w)
	if mine.size() >= SURF_WILD_MAX:
		return
	var table := _surf_table()
	if table.is_empty():
		return
	for _try in 10:
		var a := randf() * TAU
		var r := randf_range(10.0, 28.0)
		var x := pos.x + cos(a) * r
		var z := pos.z + sin(a) * r
		var ws := water_surface(x, z)
		if is_nan(ws):
			continue
		var n := 0
		for sp in table:
			n += int(sp.w)
		var roll := randi() % maxi(n, 1)
		var pick: Dictionary = table[0]
		for sp in table:
			roll -= int(sp.w)
			if roll < 0:
				pick = sp
				break
		var w := await _wild_put(pick, Vector3(x, ws, z))
		if w.is_empty():
			return
		if not surfing:
			_wild_remove(w)
			return
		w["water"] = true
		w["home"] = Vector2(x, z)
		w["home_r"] = 9.0
		w.offset = float(w.offset) - float(w.h) * 0.35   # half in the water
		return

func _surf_swim(w: Dictionary, dt: float) -> void:
	var pm: PokemonModel = w.node
	if not is_instance_valid(pm):
		_wild.erase(w)
		return
	if w.grow < 1.0:                                  # comes up out of the water
		w.grow = minf(1.0, w.grow + dt / 0.5)
		pm.scale = Vector3.ONE * float(w.scale) * w.grow
	var here := pm.position - Vector3(0, w.offset, 0)
	var to_me := Vector2(pos.x - here.x, pos.z - here.z)
	if to_me.length() < 1.2 + float(w.get("h", 0.5)) * 0.6 and get("battle") == null and not _busy:
		water_battle = true
		_wild_meet(w)
		if get("battle") == null:
			water_battle = false
		else:
			get("battle").finished.connect(func(_r): water_battle = false)
		return
	var bob := sin(Time.get_ticks_msec() * 0.0025 + float(w.roll)) * 0.06
	if to_me.length() < 8.0:                          # it has noticed you
		pm.rotation.y = lerp_angle(pm.rotation.y, atan2(to_me.x, to_me.y), 1.0 - exp(-4.0 * dt))
	if not w.walking:
		w.wait -= dt
		if w.wait <= 0.0:
			for _try in 6:
				var a := randf() * TAU
				var t := here + Vector3(cos(a), 0, sin(a)) * randf_range(2.0, 6.0)
				if Vector2(t.x, t.z).distance_to(w.home) < float(w.home_r) and not is_nan(water_surface(t.x, t.z)):
					w.target = t
					w.walking = true
					_wild_anim(w, "field_02")
					break
			if not w.walking:
				w.wait = randf_range(1.0, 3.0)
	else:
		var d := Vector2(w.target.x - here.x, w.target.z - here.z)
		if d.length() < 0.15:
			w.walking = false
			w.wait = randf_range(1.5, 4.0)
			_wild_anim(w, "field_00")
		else:
			var st := d.normalized() * minf(float(w.sp.speed) * 0.8 * dt, d.length())
			here.x += st.x
			here.z += st.y
			pm.rotation.y = lerp_angle(pm.rotation.y, atan2(d.x, d.y), 1.0 - exp(-6.0 * dt))
	var ws := water_surface(here.x, here.z)
	pm.position = Vector3(here.x, (ws if not is_nan(ws) else here.y) + w.offset + bob, here.z)

func _clear_cave_wild() -> void:
	for w in _wild.duplicate():
		if String(w.get("cave", "")) != "":
			_wild.erase(w)
			(w.node as Node3D).queue_free()

func _go_out() -> void:
	var was := inside
	await super._go_out()
	if was != "" and inside == "":
		_clear_cave_wild()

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
	cave_mouths()
	_load_items()

## The towns' flowers, grass tufts, street lamps and cuttable trees, where Let's Go places its own (layout "decor"; Scarlet
## plants, Legends Z-A lamps), as one MultiMesh per model and chunk. Trees and lamps block like trunks.
var _dblock := {}                   # Vector2i 4 m cell -> [Vector3(x, z, radius)] (kept when tiles stream out)

func _decor() -> void:
	var by := {}
	var cat := {}
	for d in L.get("decor", []):
		var m := String(d.model)
		if d.has("wash"):                          # painted pieces are their own group: "<model>|r,g,b,a"
			m += "|%s,%s,%s,%s" % [d.wash[0], d.wash[1], d.wash[2], d.wash[3]]
		if not by.has(m):
			by[m] = [] as Array[Transform3D]
			cat[m] = String(d.get("cat", ""))
		var s := float(d.get("scale", 1.0))
		var p := Vector3(float(d.pos[0]), float(d.pos[1]), float(d.pos[2]))
		# "sx": a fence piece stretched along its own length to fill its run (tools/town_dress.py)
		var b := Basis(Vector3.UP, float(d.get("rot", 0.0))) * Basis.from_scale(Vector3(s * float(d.get("sx", 1.0)), s, s))
		(by[m] as Array[Transform3D]).append(Transform3D(b, p))
		if d.has("block"):
			var cell := Vector2i(int(floor(p.x / 4.0)), int(floor(p.z / 4.0)))
			if not _dblock.has(cell):
				_dblock[cell] = []
			_dblock[cell].append(Vector3(p.x, p.z, float(d.block)))
	for b in L.get("blocks", []):                   # hedges and other walls (tools/kanto_yards.py): circles [x, z, r]
		var cell := Vector2i(int(floor(float(b[0]) / 4.0)), int(floor(float(b[1]) / 4.0)))
		if not _dblock.has(cell):
			_dblock[cell] = []
		_dblock[cell].append(Vector3(float(b[0]), float(b[1]), float(b[2])))
	for w in L.get("walls", []):                    # fences, benches, laundry lines: bars [x1, z1, x2, z2, half thickness]
		var a := Vector2(float(w[0]), float(w[1])); var e := Vector2(float(w[2]), float(w[3]))
		var bar := [a, e, float(w[4])]
		var c0 := Vector2i(int(floor(minf(a.x, e.x) / 4.0)), int(floor(minf(a.y, e.y) / 4.0)))
		var c1 := Vector2i(int(floor(maxf(a.x, e.x) / 4.0)), int(floor(maxf(a.y, e.y) / 4.0)))
		for cz in range(c0.y, c1.y + 1):
			for cx in range(c0.x, c1.x + 1):
				var k := Vector2i(cx, cz)
				if not _wblock.has(k):
					_wblock[k] = []
				_wblock[k].append(bar)
	for m in by:
		# how far each kind is drawn (WORLD_DRESSING_PLAN.md step 6): small things 40-70 m, fences 80 m, trees 160 m
		var far := 70.0
		if m.begins_with("plants_me_tree") or m.begins_with("za_") or cat[m] == "jetty" or cat[m] == "boat":
			far = 160.0
		elif cat[m] == "landmark":
			far = 600.0                           # a wild zone's landmarks are what you steer by
		elif cat[m] == "rock" or cat[m] == "driftwood" or cat[m] == "camp" or cat[m] == "berry":
			far = 140.0
		elif cat[m] == "fence" or cat[m] == "street_lamp" or cat[m] == "hay" or cat[m] == "bush" or cat[m] == "laundry":
			far = 90.0
		elif cat[m] == "scatter" or cat[m] == "crop" or cat[m] == "stones" or cat[m] == "tools" or cat[m] == "edge":
			far = 40.0
		var use: Array = []
		var name := String(m)
		if name.contains("|"):
			var w := name.get_slice("|", 1).split_floats(",")
			name = name.get_slice("|", 0)
			use = SvAssets.meshes_washed(name, Color(w[0], w[1], w[2], w[3]))
		_instance(name, by[m], far,
			not m.contains("cosmos") and not m.contains("amapola") and not m.contains("purslane") and not m.contains("flower")
			and cat[m] != "scatter" and cat[m] != "crop" and cat[m] != "stones" and cat[m] != "edge", use)

var _wblock := {}                   # Vector2i 4 m cell -> [[Vector2 a, Vector2 b, half thickness]] (layout "walls")

## Is (x, z) inside one of the layout's wall bars (fence runs)?
func _in_wall(x: float, z: float, margin := 0.0) -> bool:
	var p := Vector2(x, z)
	var cell := Vector2i(int(floor(x / 4.0)), int(floor(z / 4.0)))
	for dz in range(-1, 2):
		for dx in range(-1, 2):
			for w in _wblock.get(cell + Vector2i(dx, dz), []):
				var a: Vector2 = w[0]; var b: Vector2 = w[1]
				var ab := b - a
				var t := clampf((p - a).dot(ab) / maxf(ab.length_squared(), 0.0001), 0.0, 1.0)
				if p.distance_to(a + ab * t) < float(w[2]) + margin:
					return true
	return false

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
	_enter_spawn = null
	for c in cave_doors:                  # cave mouths, gates, rest houses (it skipped these: no way in)
		var w: Array = c.world
		if Vector2(pos.x, pos.z).distance_to(Vector2(float(w[0]), float(w[2]))) < 4.0:
			_enter_spawn = c
			return String(c.key)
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
				return                                   # their "again" lines were what they just said
			var able := (Save.data.get("party", []) as Array).filter(func(p): return int(p.hp) > 0)
			if able.is_empty():
				await _say(["Your Pok\u00e9mon can't battle right now. Heal them at a Pok\u00e9mon Center first."])
				return
			await trainer_battle(_scaled(_with_lines(tr)), n.node)

## The Poké Mart: Legends Z-A's shop screen (ZaMenu.open_shop), then the clerk's goodbye.
func _shop(ids: Array) -> void:
	_busy = true
	var t := func(k: String) -> String: return Ui2d.msg("shop.mstxt:" + k).replace("\n", " ")
	await _say([t.call("msg_friendly_00")])
	while true:
		# Z-A's clerk choice (shop_00 buy / shop_01 sell / shop_02 leave) as its pop-up choice menu
		var layer := CanvasLayer.new()
		layer.layer = 20
		add_child(layer)
		var vp := get_viewport().get_visible_rect().size
		var s := minf(vp.x / 1920.0, vp.y / 1080.0)
		var holder := Node2D.new()
		holder.scale = Vector2(s, s)
		layer.add_child(holder)
		var c := ZaContextMenu.open(holder, Vector2(1920.0 * 0.66, 1080.0 * 0.42), [t.call("shop_00"), t.call("shop_01"), t.call("shop_02")])
		var k: int = await c.chosen
		layer.queue_free()
		if k < 0 or k == 2:
			break
		var m := ZaMenu.open_shop(self, ids, "buy" if k == 0 else "sell")
		await m.closed
		_busy = true
		await _say([t.call("msg_friendly_09")])
	Save.save_game()
	await _say([t.call("msg_friendly_10")])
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
	if _cave_xz(x):
		return true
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

# --- The Last Order's Kanto people and trainers (game/data/kanto/people.json, tools/kanto_story.py) --------------------
## Every Let's Go spot's person with their rewritten lines ({state: pages}, StoryState.pick), every trainer where they
## stood. Outdoors they replace the layout's own town people; in a room the visitors take the new looks and lines in turn
## (the nurse and the clerk keep their jobs); in a Gym the leader gets Let's Go's team and lines and the Gym's trainers
## stand in two rows between the door and the leader.
func _kanto_people(people: Array) -> Array:
	var f := FileAccess.open("res://data/kanto/people.json", FileAccess.READ)
	if f == null:
		return people
	var K = JSON.parse_string(f.get_as_text())
	if not (K is Dictionary):
		return people
	var out: Array = people.filter(func(p): return p.has("room") or String(p.get("id", "")) == "PROF_OAK")
	for p in K.get("outdoor", []):
		var e := {"model": p.model, "pos": p.pos, "heading": p.heading, "lines": p.lines, "wander": not p.has("trainer"),
			"zone": p.get("zone", ""), "who": p.get("who", ""), "again": p.get("again", {}), "night": p.get("night", {})}
		if p.has("trainer"):
			e["action"] = "battle"
			e["trainer"] = _trainer_of(p.trainer)
			e["wander"] = false
		out.append(e)
	out.append({"model": "npc_tr1500_villagerm", "pos": [-184.7, 0.0, 696.3], "heading": PI, "wander": false,
		"hide_if": "seafoam", "who": "Lt. Surge", "snap": true,
		"lines": ["Lt. Surge: My Raichu’s out on that bridge\nwith the Electabuzz. Won’t come home.",
			"It was with me in the war. Guess it\nremembers them better than I did."]})
	out.append({"model": "npc_zx_dm_businessman_m_0", "pos": [595.3, 0.0, -438.0], "heading": PI / 2, "wander": false,
		"show_if": "signal", "hide_if": "powerplant", "who": "Team Rocket grunt", "action": "battle", "snap": true,
		"lines": [], "trainer": {"id": "rocket_powerplant", "name": "Team Rocket Grunt",
			"team": [[109, 24], [100, 24], [24, 25]], "prize": 600, "sight": 9.0,
			"start": ["Rocket: They sit when we say sit.\nBest guard dogs we never fed."],
			"win": ["...It didn’t even look at us.\nNot once."],
			"again": ["The signal works on the radio.\nThis old ball just won’t listen."], "variants": {}}})
	for area in K.get("caves", {}):                # cave floors' people and trainers at their Let's Go spots (room coordinates)
		for p in K.caves[area]:
			var e := {"model": p.model, "pos": p.pos, "heading": p.heading, "lines": p.lines, "wander": false,
				"room": String(area), "who": p.get("who", ""), "zone": p.get("zone", ""), "again": p.get("again", {}), "night": p.get("night", {})}
			if p.has("trainer"):
				e["action"] = "battle"
				e["trainer"] = _trainer_of(p.trainer)
				if String(p.trainer.get("name", "")) == "{RIVAL}":     # Victory Road (D34): the rival's own model
					e["model"] = "npc_tr1010_sister" if String(Save.data.get("rival_gender", "boy")) == "girl" else "npc_tr1000_brother"
					e["who"] = String(e.trainer.name)
					e["show_if"] = "badges:8"                  # after the Viridian Gym: on the way to the League
			out.append(e)
	if BUILDINGS.is_empty():
		_rooms()
	_building_people(out)
	var rooms: Dictionary = K.get("rooms", {})
	var used := {}
	var extra: Array = []                          # a room's spare spots beyond its written residents stay empty
	for p in out:
		var key := String(p.get("room", ""))
		if key == "" or not rooms.has(key) or String(p.get("action", "")) != "":
			continue
		var i := int(used.get(key, 0))
		if i >= (rooms[key] as Array).size():
			extra.append(p)
			continue
		var r: Dictionary = rooms[key][i]
		used[key] = i + 1
		p["model"] = r.model
		p["lines"] = r.lines
		p["again"] = r.get("again", {})
		p["night"] = r.get("night", {})
		if r.has("trainer"):
			p["action"] = "battle"
			p["trainer"] = _trainer_of(r.trainer)
	for p in extra:
		out.erase(p)
	var gyms: Dictionary = K.get("gyms", {})
	for key in gyms:
		var g: Dictionary = gyms[key]
		var leader := {}
		for p in out:
			if String(p.get("room", "")) == key and String(p.get("action", "")) == "battle":
				leader = p
		var house := {}
		for hh in L.get("houses", []):
			if String(hh.get("key", "")) == key:
				house = hh
		if leader.is_empty() or house.is_empty():
			continue
		if g.get("leader") is Dictionary:
			var lt := _trainer_of(g.leader.trainer)
			var old: Dictionary = leader.trainer
			lt["id"] = old.get("id", lt.id)                # keep the Gym's id and badge
			lt["badge"] = old.get("badge", "")
			lt["leader"] = true
			if (lt.team as Array).is_empty():
				lt["team"] = old.get("team", [])           # the Gym's own team when the writers gave none
			leader["trainer"] = lt
			leader["lines"] = g.leader.lines
			if String(g.leader.trainer.get("name", "")) == "{RIVAL}":     # Viridian: the rival leads the Gym (D32)
				leader["model"] = "npc_tr1010_sister" if String(Save.data.get("rival_gender", "boy")) == "girl" else "npc_tr1000_brother"
		var a := Vector2(float(house.get("room_spawn", [0, 0, 0])[0]), float(house.get("room_spawn", [0, 0, 0])[2]))
		var b := Vector2(float(leader.pos[0]), float(leader.pos[2]))
		var tr_list: Array = g.get("trainers", [])
		var n := tr_list.size()
		var side := (b - a).normalized().orthogonal()
		for k in n:
			var t: Dictionary = tr_list[k]
			var along := float(k / 2 + 1) / float((n + 1) / 2 + 1)
			var q := a.lerp(b, along) + side * (1.6 if k % 2 == 0 else -1.6)
			var face := -side if k % 2 == 0 else side
			out.append({"model": t.model, "room": key, "pos": [q.x, 0.0, q.y], "heading": atan2(face.x, face.y),
				"lines": t.lines, "wander": false, "action": "battle", "trainer": _trainer_of(t.trainer)})
	return out

## A trainer as RtBattle / trainer_battle take it: "Class Name", team [[dex, level]], prize, lines by moment.
func _trainer_of(t: Dictionary) -> Dictionary:
	var name := String(t.get("name", ""))
	var cls := String(t.get("class", ""))
	var nm := _names()
	return {"id": String(t.get("id", name)), "name": StoryState.fill((cls + " " + name).strip_edges(), nm[0], nm[1]), "team": t.get("team", []),
		"prize": int(t.get("prize", 100)), "sight": float(t.get("sight", 8.0)), "start": t.get("start", []),
		"win": t.get("win", []), "again": t.get("again", []), "variants": t.get("variants", {})}

## Balancing (GAME_PLAN): trainers fight at the party's average level - 2 (Gym Leaders + 2), never below their own.
func _scaled(tr: Dictionary) -> Dictionary:
	var party: Array = Save.data.get("party", [])
	if party.is_empty():
		return tr
	var avg := 0.0
	for p in party:
		avg += float(p.get("level", 5))
	avg /= party.size()
	var off := 2 if bool(tr.get("leader", false)) or String(tr.get("id", "")).begins_with("gym") else -2
	var t := tr.duplicate(true)
	for m in t.team:
		m[1] = maxi(int(m[1]), int(round(avg)) + off)
	return t

## Trainers who see you come over and battle (the old games' line of sight): you within their sight, in front of them.
var _watch_t := 0.0

func _watch_trainers(dt: float) -> void:
	_watch_t -= dt
	if _watch_t > 0.0 or _busy or get("battle") != null or get("flying") == true or (_box != null and _box.visible):
		return
	_watch_t = 0.15
	var beaten: Array = Save.data.get("beaten", [])
	var able := (Save.data.get("party", []) as Array).filter(func(p): return int(p.get("hp", 0)) > 0)
	if able.is_empty():
		return
	for n in _npcs:
		var tr: Dictionary = n.get("trainer", {})
		if tr.is_empty() or String(n.get("room", "")) != inside or beaten.has(String(tr.get("id", ""))) or not n.node.visible:
			continue
		var at: Vector3 = n.node.position
		if surfing and is_nan(water_surface(at.x, at.z)):
			continue                                 # surfing: only Swimmers out on the water see you
		var to := Vector2(pos.x - at.x, pos.z - at.z)
		var d := to.length()
		if d > float(tr.get("sight", 8.0)) or d < 0.5:
			continue
		var face := Vector2(sin(n.node.rotation.y), cos(n.node.rotation.y))
		if face.dot(to / d) < 0.85 or absf(pos.y - at.y) > 2.5:
			continue
		_challenge(n)
		return

func _challenge(n: Dictionary) -> void:
	_busy = true
	_play("idle")
	_npc_stop(n)
	se("seq_se_dp_decide")                          # the "!" ding
	var at: Vector3 = n.node.position
	var to := Vector3(pos.x - at.x, 0, pos.z - at.z)
	n.node.rotation.y = atan2(to.x, to.z)
	heading = atan2(-to.x, -to.z)
	await get_tree().create_timer(0.6).timeout
	water_battle = surfing                           # a Swimmer: the battle stays on the water
	var stop := at + to.normalized() * maxf(0.0, to.length() - 1.4)
	stop.y = height_at(stop.x, stop.z) if inside == "" else at.y
	_npc_anim(n, "walk", 1.0)
	var tw := create_tween()
	tw.tween_property(n.node, "position", stop, maxf(0.2, at.distance_to(stop) / 3.0))
	await tw.finished
	_npc_anim(n, "idle", 1.0)
	n.home = stop
	n.target = stop
	var tr: Dictionary = n.trainer
	await _say(StoryState.trainer_lines(tr, "start"))
	_busy = false
	await trainer_battle(_scaled(_with_lines(tr)), n.node)
	water_battle = false

## trainer_battle reads "win" (what they say when you win) and "again" (later): with this state's variants.
func _with_lines(tr: Dictionary) -> Dictionary:
	var t := tr.duplicate(true)
	t["win"] = StoryState.trainer_lines(tr, "win")
	t["again"] = StoryState.trainer_lines(tr, "again")
	return t

# --- The Watch in Kanto (Books repo outline §2, text-plan §2.6, §5.1, §9; D29) ---------------------------------------
## The Seafoam bridge post (two Electabuzz of Surge's old outfit, a Magneton relay, Surge's Raichu) between the Seafoam
## Islands' two entrances on Route 20, and the Power Plant outpost (an old Electrode by the plant's door on Route 10).
## Walk up, they test you (a battle), then your partner sits with them and they go home: StoryState site relieved.
## The morning news plays the first time you're in your room (the opening, moved to Pallet: D29).
const NEWS := ["Announcer: And now, the news.",
	"Announcer: In Kanto, Lt. Surge’s Raichu\nleft Vermilion Gym last night.",
	"It was found this morning on the\nold Seafoam bridge,",
	"standing with the two Electabuzz\nof the Watch who guard the crossing.",
	"Reporter: The Gym Leader has tried\nto bring it home all morning.",
	"Lt. Surge: No comment. Get that\ncamera off my Raichu.",
	"Reporter: Fishermen say every\nsentry on every crossing stood up",
	"at the same moment last night.\nNobody can say why."]
const WATCH := {
	"seafoam": {"at": Vector2(-186, 697.3), "species": "Electabuzz", "name": "The Watch",
		"sentries": [[125, -1.6, 0.0], [125, 1.6, 0.0], [82, 0.0, -2.6], [26, 0.0, 1.8]], "team": [125, 125, 82]},
	"powerplant": {"at": Vector2(596.7, -439.3), "species": "Electrode", "name": "The Watch",
		"sentries": [[101, 0.0, 0.0]], "team": [101]},
}
var _sentries := {}            # site -> [PokemonModel]
var _sentry_loading := false
var _kw_t := 0.0

func _sight_lines(sp: String) -> Array:
	return ["An %s stands in the road.\nIts eyes follow {PLAYER}." % sp if sp[0] in "AEIOU" else
		"A %s stands in the road.\nIts eyes follow {PLAYER}." % sp,
		"It has not moved in a long time.\nGrass grows around its feet."]

func _relief_lines(sp: String) -> Array:
	return ["{S} walks up to the\n%s and sits down beside it." % sp,
		"The %s looks down the road\nfor a long time." % sp,
		"Then it lowers its arms.",
		"A small green light rises from the\nstones where it stood, and is gone."]

func _kanto_watch(dt: float) -> void:
	_kw_t -= dt
	if _kw_t > 0.0:
		return
	_kw_t = 0.3
	if inside == HOME and not StoryState.flag("news_seen") and not _busy and get("battle") == null:
		StoryState.set_flag("news_seen")
		Save.save_game()
		_say(NEWS)
		return
	for n in _npcs:                                   # story people who come and go with the state (Surge, the Rocket remnant,
		var sh := String(n.get("show_if", ""))        # the rival in Victory Road): outdoors, or in the room / cave you're in
		var hi := String(n.get("hide_if", ""))
		if (sh == "" and hi == "") or String(n.get("room", "")) != inside:
			continue
		n.node.visible = (sh == "" or StoryState.active(sh)) and (hi == "" or not StoryState.active(hi))
		if inside == "" and n.get("snap", false) and Vector2(pos.x, pos.z).distance_to(Vector2(n.node.position.x, n.node.position.z)) < 150.0:
			n.node.position.y = height_at(n.node.position.x, n.node.position.z)
	for site in WATCH:
		var w: Dictionary = WATCH[site]
		var at: Vector2 = w.at
		var d := Vector2(pos.x, pos.z).distance_to(at)
		if StoryState.site(site) or inside != "":
			continue
		if d < 120.0 and not _sentries.has(site) and not _sentry_loading:
			_spawn_sentries(site)
		elif d > 200.0 and _sentries.has(site):
			for n in _sentries[site]:
				n.queue_free()
			_sentries.erase(site)
		if not _sentries.has(site) or _busy or get("battle") != null:
			continue
		if d < 14.0 and not StoryState.flag("seen_" + site):
			StoryState.set_flag("seen_" + site)
			_say(_sight_lines(String(w.species)))
			return
		if d < 5.0:
			if not TouchControls.has_chip("watch"):
				TouchControls.show_chip("watch", "Approach", _watch_test.bind(site))
		elif TouchControls.has_chip("watch") and _watch_near() == "":
			TouchControls.hide_chip("watch")

func _watch_near() -> String:
	for site in _sentries:
		if Vector2(pos.x, pos.z).distance_to(WATCH[site].at) < 5.0:
			return site
	return ""

func _spawn_sentries(site: String) -> void:
	_sentry_loading = true
	var w: Dictionary = WATCH[site]
	var list := []
	var at: Vector2 = w.at
	for e in w.sentries:
		var path: String = await ModelCache.fetch(ModelCache.key_for(int(e[0])))
		if path == "" or not is_inside_tree():
			continue
		var pm := PokemonModel.new()
		add_child(pm)
		if not pm.load_model(path):
			pm.queue_free()
			continue
		_lit(pm)
		var s := BattleRules.world_scale(pm, int(e[0]), 128, pm.visible_aabb())
		pm.scale = Vector3.ONE * s
		var ms := pm.motions()
		pm.play("field_00" if ms.has("field_00") else "battle_00")
		var x := at.x + float(e[1])
		var z := at.y + float(e[2])
		var y := height_at(x, z)
		var wy: float = water_at(x, z)
		if not is_nan(wy) and wy > y:
			y = wy
		pm.position = Vector3(x, y - pm.posed_floor() * s, z)
		pm.rotation.y = PI                   # facing down the road, toward Fuchsia / the plant's door
		list.append(pm)
	_sentries[site] = list
	_sentry_loading = false

func _watch_test(site: String) -> void:
	if _busy or get("battle") != null:
		return
	TouchControls.hide_chip("watch")
	var able := (Save.data.get("party", []) as Array).filter(func(p): return int(p.get("hp", 0)) > 0)
	if able.is_empty():
		await _say(["Your Pokémon can’t battle right now.\nHeal them at a Pokémon Center first."])
		return
	var w: Dictionary = WATCH[site]
	var team := []
	for dex in w.team:
		team.append([dex, 20])
	var tr := _scaled({"id": "watch_" + site, "name": String(w.name), "team": team, "prize": 0, "leader": true,
		"win": _relief_lines(String(w.species)), "again": []})
	await trainer_battle(tr, (_sentries[site] as Array)[0] if _sentries.has(site) and not (_sentries[site] as Array).is_empty() else null)
	if (Save.data.get("beaten", []) as Array).has("watch_" + site):
		StoryState.set_site(site)
		Save.save_game()
		if _sentries.has(site):                      # they go home, down the road
			for n in _sentries[site]:
				var tw := create_tween()
				tw.tween_property(n, "position", n.position + Vector3(0, 0, -30), 6.0)
				tw.parallel().tween_property(n, "scale", Vector3.ONE * 0.001, 6.0)
				tw.tween_callback(n.queue_free)
			_sentries.erase(site)
