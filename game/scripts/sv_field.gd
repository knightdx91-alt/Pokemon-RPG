extends Node3D
## Scarlet / Violet-style test: Twinleaf Town + Route 201 rebuilt from Paldea's own pieces (tools/sv_town.py ->
## assets/sv/twinleaf.json + ground textures in the game; the models download on first use through SvAssets).
## A free 3D camera you turn by dragging on the right half of the screen; the stick (left half) moves relative to it.
## Collision: Platinum's own tile grid (blocked tiles, water) plus each house's footprint.

const DIR := "res://assets/sv/"
## Legends Z-A's field camera: the numbers come from Z-A's own camera file (world/ik_data/field/camera/field_camera,
## FlatBuffers ik.camera.FieldCamera, decoded 2 Dec 2026): look-at point 1.5 m up, stick turn 120 / 75 degrees a second,
## pitch -60..60, auto-turn behind you at 67.5 degrees a second once you've moved 0.35 m without touching the camera for
## 0.7 s, pitch back at 90 degrees a second, wall push-in at speed 10, never closer than 0.3 m to water. The base distance
## and field of view aren't in the file (set in the game's code): matched to Z-A footage.
const ZA_DIST := 4.6
const ZA_FOV := 50.0
const ZA_TARGET_Y := 1.5
const ZA_YAW_SPEED := 120.0
const ZA_PITCH_SPEED := 75.0
const ZA_PITCH_MIN := -30.0         # Z-A allows -60; the ground stops it long before that
const ZA_PITCH_MAX := 60.0
const ZA_PITCH_REST := 14.0
const ZA_AUTO_YAW := 67.5
const ZA_AUTO_PITCH := 90.0
const ZA_AUTO_WAIT := 0.7
const ZA_MOVE_TOL := 0.35
const ZA_RESOLVE := 10.0
const ZA_WATER_GAP := 0.3
var cam_dist := ZA_DIST
var pitch := ZA_PITCH_REST          # degrees, camera above the look-at point
var _since_turn := 9.0              # seconds since the player last turned the camera
var _moved := 0.0                   # metres walked since then
const TURN := 0.35                  # degrees of camera turn per pixel dragged
const RADIUS := 0.35                # the player's foot radius, metres

var L: Dictionary
var tile := 4.0
var ox := 0
var oz := 0
var grid: Array
var player: Node3D
var anim: AnimationPlayer
var cam: Camera3D
var pos := Vector3.ZERO
var heading := 0.0                  # radians, the way the player faces (0 = +z, south)
var yaw := 0.0                      # camera yaw in degrees (0 = behind the player looking north)
var _cam_touch := -1
var _speeds := {"walk": 1.9, "run": 6.0}
var _blockers: Array = []           # [Rect2] house footprints, metres (x, z)
var _current := ""
var _built := false
var _loading: ZaLoading
var heights: Array = []
var layout_file := "twinleaf.json"      # sv_paldea.gd uses paldea/cabo.json
var pad := 0

func _ready() -> void:
	var ribbon := FieldPartyHud.new()      # Z-A's party ribbon, always on the field HUD (field_party_hud.gd)
	ribbon.f = self
	add_child(ribbon)
	L = JSON.parse_string(FileAccess.get_file_as_string(DIR + layout_file))
	heights = L.get("heights", [])
	pad = int(L.get("pad", 0))
	var cl := CanvasLayer.new()
	add_child(cl)
	_loading = ZaLoading.new()                 # Legends Z-A's loading timer + band (transition/loading_timer_00)
	cl.add_child(_loading)
	_loading.show_text("Now loading...")
	var shown := func(d, t): _loading.show_text("Downloading the Scarlet models", "%d / %d" % [d, t])
	SvAssets.progress.connect(shown)
	var names: Array = L.models.keys() + [_player_model()] + extra_models()
	var ok: bool = await SvAssets.fetch_all(names)
	SvAssets.progress.disconnect(shown)        # later downloads (people arriving, sv_field._fetch_late) aren't this screen's
	if not ok:
		_loading.show_text("Couldn't download the models", "Check the internet connection, then open this again.")
		TouchControls.enabled = true
		TouchControls.menu_pressed.connect(_leave)
		TouchControls.back_pressed.connect(_leave)
		return
	_loading.queue_free()
	_build()

## Inside the houses: Paldea's own rooms. "spawn" = just inside the front door (room coordinates); heading 0 faces +z.
## Cabo Poco's house has its real room (living room, kitchen, stairs); the others use Paldea's generic house rooms.
var INTERIORS := {   # a var so a town can add its own rooms (sv_pallet.gd: Oak's lab)
	"player": {"model": "a_t01_i01", "spawn": Vector3(0.0, 0.0, -1.3), "heading": PI},
	"rival": {"model": "a_com_house_a01", "spawn": Vector3(0.0, 0.0, -1.3), "heading": PI},
	"northeast": {"model": "a_com_house_a02", "spawn": Vector3(0.0, 0.0, -1.3), "heading": PI},
	"southwest": {"model": "a_com_house_a03", "spawn": Vector3(0.0, 0.0, -1.3), "heading": PI},
}
const IN_AT := Vector3(4000, 0, 4000)        # rooms are placed far from the town
var inside := ""                             # the house you're in ("" = outdoors)
var _interior: Node3D
var _outdoor: Array = []
var _env: WorldEnvironment
var _sun: DirectionalLight3D
var _out_ambient := 0.45             # the outdoor ambient light, put back on leaving a house
var _fade: ColorRect
var _busy := false

## Models besides the town's: the rooms (and the townspeople, see _people).
func extra_models() -> Array:
	var out := []
	for k in INTERIORS:
		out.append(INTERIORS[k].model)
	return out + people_models()

func _build() -> void:
	tile = float(L.tile)
	ox = int(L.origin_tiles[0])
	oz = int(L.origin_tiles[1])
	grid = L.get("grid", [])
	for k in L.player_speeds:
		_speeds[k] = float(L.player_speeds[k])
	_environment()
	_ground()
	_water()
	_houses()
	_trees()
	_scatter(L.get("grass_tiles", []), ["plants_me_main_grass01", "plants_me_main_grass11", "plants_me_main_grass21"], 26, 1.6, 2.2, Color(0.20, 0.46, 0.15))
	_scatter(L.get("flower_tiles", []), ["plants_gardenflower01", "plants_wildflower01"], 3, 1.0, 1.0, Color(0, 0, 0, 0))
	_player()
	cam = Camera3D.new()
	cam.fov = 55.0
	cam.near = 0.1
	cam.far = 400.0
	add_child(cam)
	var sp: Array = L.spawn
	pos = Vector3(float(sp[0]), 0.0, float(sp[2]))
	heading = 0.0
	for c in get_children():
		if c != cam and c != player and c != _env and c != _sun and not (c is CanvasLayer):
			_outdoor.append(c)
	var cl := CanvasLayer.new()
	cl.layer = 5
	_fade = ColorRect.new()
	_fade.color = Color(0, 0, 0, 0)
	_fade.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_fade.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	cl.add_child(_fade)
	add_child(cl)
	_people()
	_built = true
	TouchControls.enabled = true
	TouchControls.stick_left_only = true
	TouchControls.menu_pressed.connect(_open_menu)
	TouchControls.back_pressed.connect(_open_menu)
	_update_camera(1.0)
	_after_build()

func _exit_tree() -> void:
	TouchControls.stick_left_only = false
	TouchControls.enabled = false
	if TouchControls.menu_pressed.is_connected(_leave):
		TouchControls.menu_pressed.disconnect(_leave)
		TouchControls.back_pressed.disconnect(_leave)
	if TouchControls.menu_pressed.is_connected(_open_menu):
		TouchControls.menu_pressed.disconnect(_open_menu)
		TouchControls.back_pressed.disconnect(_open_menu)

func _leave() -> void:
	get_tree().change_scene_to_file("res://scenes/field.tscn")

## The field menu in Legends Z-A's layout (scripts/za_menu.gd); the Menu / Back button closes it again.
var _menu: ZaMenu

## The field HUD (Z-A's party ribbon) steps aside under menus, talk, battles and while you're inside a ride / flying.
func hud_hidden() -> bool:
	return _busy or get("battle") != null or TouchControls.covered() or (_box != null and _box.visible) \
		or get("flying") == true
func _open_menu() -> void:
	if _menu != null and is_instance_valid(_menu):
		if _menu.visible and _menu._sub == null:
			_menu._pop()
		return
	if not _built or _busy or (_box and _box.visible):
		return
	_play("idle")
	_menu = ZaMenu.open(self)

## Called once the scene is built (a town can start you inside a house, put you back where you saved ...).
func _after_build() -> void:
	pass

# --- building the scene -------------------------------------------------------------------------------------

func _environment() -> void:
	var env := WorldEnvironment.new()
	var e := Environment.new()
	var sky := Sky.new()
	var sm := ProceduralSkyMaterial.new()
	sm.sky_top_color = Color(0.25, 0.52, 0.90)
	sm.sky_horizon_color = Color(0.70, 0.84, 0.96)
	sm.ground_horizon_color = Color(0.70, 0.84, 0.96)
	sm.ground_bottom_color = Color(0.30, 0.36, 0.30)
	sky.sky_material = sm
	e.background_mode = Environment.BG_SKY
	e.sky = sky
	e.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	e.ambient_light_energy = 0.45
	e.tonemap_mode = Environment.TONE_MAPPER_ACES
	e.tonemap_exposure = 0.95
	e.fog_enabled = true
	e.fog_light_color = Color(0.72, 0.84, 0.95)
	e.fog_density = 0.004
	env.environment = e
	add_child(env)
	_env = env
	var sun := DirectionalLight3D.new()
	_sun = sun
	sun.rotation_degrees = Vector3(-52, 35, 0)
	sun.light_energy = 1.0
	sun.light_color = Color(1.0, 0.97, 0.90)
	sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 60.0
	add_child(sun)

func _tex(name: String) -> Texture2D:
	return load(DIR + name)

## Ground height at a point (metres), from the corner heights in twinleaf.json (bilinear).
func height_at(x: float, z: float) -> float:
	if heights.is_empty():
		return 0.0
	var fx := x / tile + ox + pad
	var fz := z / tile + oz + pad
	var rows := heights.size() - 1
	var cols := (heights[0] as Array).size() - 1
	var ix := clampi(int(floor(fx)), 0, cols - 1)
	var iz := clampi(int(floor(fz)), 0, rows - 1)
	var u := clampf(fx - ix, 0.0, 1.0)
	var v := clampf(fz - iz, 0.0, 1.0)
	var r0: Array = heights[iz]
	var r1: Array = heights[iz + 1]
	return lerpf(lerpf(float(r0[ix]), float(r0[ix + 1]), u), lerpf(float(r1[ix]), float(r1[ix + 1]), u), v)

func _ground() -> void:
	var size: Array = L.size
	var w := float(size[0])
	var h := float(size[1])
	var origin := Vector2(-ox * tile, -oz * tile)          # where tile (0, 0) of the grid starts, metres
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var rows := heights.size()
	var cols := (heights[0] as Array).size()
	var x0 := (-pad - ox) * tile
	var z0 := (-pad - oz) * tile
	for j in rows:
		var row: Array = heights[j]
		for i in cols:
			st.add_vertex(Vector3(x0 + i * tile, float(row[i]), z0 + j * tile))
	for j in rows - 1:
		for i in cols - 1:
			var a := j * cols + i
			st.add_index(a); st.add_index(a + 1); st.add_index(a + cols)
			st.add_index(a + 1); st.add_index(a + cols + 1); st.add_index(a + cols)
	st.generate_normals()
	var mi := MeshInstance3D.new()
	mi.mesh = st.commit()
	var sh := Shader.new()
	sh.code = """
shader_type spatial;
uniform sampler2D grass_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D dark_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D path_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D paths : filter_linear;
uniform vec2 origin;
uniform vec2 size;
varying vec3 wp;
void vertex() { wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz; }
void fragment() {
	vec2 uv = wp.xz / 4.0;
	vec3 g = texture(grass_tex, uv).rgb;
	vec3 d = texture(dark_tex, uv * 0.7).rgb;
	vec3 p = texture(path_tex, uv * 0.8).rgb;
	vec2 m = (wp.xz - origin) / size;
	float pw = texture(paths, m).r;
	float big = texture(dark_tex, wp.xz / 37.0).g;           // low-frequency variation, so the grass isn't a wallpaper
	vec3 col = mix(g, d, smoothstep(0.35, 0.75, big) * 0.45);
	col = mix(col, p, smoothstep(0.55, 0.95, pw));
	ALBEDO = col;
	ROUGHNESS = 0.95;
}
"""
	var mat := ShaderMaterial.new()
	mat.shader = sh
	mat.set_shader_parameter("grass_tex", _tex("ground_grass.png"))
	mat.set_shader_parameter("dark_tex", _tex("ground_grass_dark.png"))
	mat.set_shader_parameter("path_tex", _tex("ground_path.png"))
	mat.set_shader_parameter("paths", _tex("ground_paths.png"))
	mat.set_shader_parameter("origin", origin)
	mat.set_shader_parameter("size", Vector2(w, h))
	mi.material_override = mat
	add_child(mi)

func _water() -> void:
	var tiles: Array = L.water_tiles
	if tiles.is_empty():
		return
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for p in tiles:
		var x := float(p[0]); var z := float(p[1]); var hlf := tile * 0.5
		var a := Vector3(x - hlf, -0.2, z - hlf); var b := Vector3(x + hlf, -0.2, z - hlf)
		var c := Vector3(x + hlf, -0.2, z + hlf); var d := Vector3(x - hlf, -0.2, z + hlf)
		for v in [a, b, c, a, c, d]:
			st.set_normal(Vector3.UP)
			st.add_vertex(v)
	var mi := MeshInstance3D.new()
	mi.mesh = st.commit()
	mi.material_override = SvAssets.water_material(Color(0.18, 0.45, 0.62, 0.85))
	add_child(mi)

func _model(name: String) -> Node3D:
	return SvAssets.scene(name)

func _houses() -> void:
	for h in L.houses:
		var n: Node3D = _model(h.model)
		n.position = Vector3(float(h.pos[0]), float(h.pos[1]), float(h.pos[2]))
		add_child(n)
		var m: Dictionary = L.models[h.model]
		var mn: Array = m.min
		var mx: Array = m.max
		_blockers.append(Rect2(n.position.x + float(mn[0]) + 0.3, n.position.z + float(mn[2]) + 0.3,
			float(mx[0]) - float(mn[0]) - 0.6, float(mx[2]) - float(mn[2]) - 0.6))

## The mesh(es) of a converted model, for instancing (MultiMesh needs a Mesh, not a scene).
func _meshes(name: String) -> Array:
	return SvAssets.meshes(name)

## Trees in 32 m chunks, one MultiMesh per chunk and model, so the camera culls what it can't see.
func _trees() -> void:
	var chunks := {}
	for t in L.trees:
		var key := Vector2i(int(floor(float(t.pos[0]) / 32.0)), int(floor(float(t.pos[2]) / 32.0)))
		var k2 := [key, t.model]
		chunks[k2] = chunks.get(k2, []) + [t]
	var mesh_cache := {}
	for k2 in chunks:
		var model: String = k2[1]
		if not mesh_cache.has(model):
			mesh_cache[model] = _meshes(model)
		for mesh in mesh_cache[model]:
			var mm := MultiMesh.new()
			mm.transform_format = MultiMesh.TRANSFORM_3D
			mm.mesh = mesh
			var list: Array = chunks[k2]
			mm.instance_count = list.size()
			for i in list.size():
				var t: Dictionary = list[i]
				var s := float(t.scale)
				var b := Basis(Vector3.UP, deg_to_rad(float(t.rot))).scaled(Vector3(s, s, s))
				mm.set_instance_transform(i, Transform3D(b, Vector3(float(t.pos[0]), float(t.pos[1]), float(t.pos[2]))))
			var mmi := MultiMeshInstance3D.new()
			mmi.multimesh = mm
			mmi.visibility_range_end = 140.0
			add_child(mmi)

## Grass / flower clumps scattered over their tiles (count per tile), tinted when a colour is given.
func _scatter(tiles: Array, models: Array, per_tile: int, smin: float, smax: float, tint: Color) -> void:
	if tiles.is_empty():
		return
	var rng := RandomNumberGenerator.new()
	rng.seed = 201
	var meshes := []
	for m in models:
		if SvAssets.has(m):
			meshes.append(_meshes(m))
	if meshes.is_empty():
		return
	var mat: ShaderMaterial = null
	if tint.a > 0:            # one tint for all the grass, shaded per clump, swaying
		mat = ShaderMaterial.new()
		mat.shader = preload("res://shaders/sv_wind.gdshader")
		mat.set_shader_parameter("has_tex", false)
		mat.set_shader_parameter("albedo", tint)
		mat.set_shader_parameter("sway", SvAssets.SWAY.grass)
		mat.set_shader_parameter("use_instance_color", true)
	for mi_list in meshes:
		for mesh in mi_list:
			var mm := MultiMesh.new()
			mm.transform_format = MultiMesh.TRANSFORM_3D
			mm.use_colors = true
			mm.mesh = mesh
			var n := tiles.size() * per_tile / meshes.size()
			mm.instance_count = n
			for i in n:
				var p: Array = tiles[rng.randi() % tiles.size()]
				var x := float(p[0]) + rng.randf_range(-tile * 0.5, tile * 0.5)
				var z := float(p[1]) + rng.randf_range(-tile * 0.5, tile * 0.5)
				var s := rng.randf_range(smin, smax)
				var b := Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3(s, s * rng.randf_range(0.9, 1.3), s))
				mm.set_instance_transform(i, Transform3D(b, Vector3(x, height_at(x, z), z)))
				var v := rng.randf_range(0.75, 1.1)
				mm.set_instance_color(i, Color(v * rng.randf_range(0.9, 1.05), v, v * rng.randf_range(0.85, 1.0)))
			var mmi := MultiMeshInstance3D.new()
			mmi.multimesh = mm
			if mat:
				mmi.material_override = mat
			mmi.visibility_range_end = 90.0
			add_child(mmi)

## The Scarlet player matching the gender picked in the intro (user://intro.json), boy by default.
func _player_model() -> String:
	var g := "boy"
	if FileAccess.file_exists("user://intro.json"):
		var j = JSON.parse_string(FileAccess.get_file_as_string("user://intro.json"))
		if j is Dictionary and String(j.get("gender", "boy")) == "girl":
			g = "girl"
	return "player2_" + g

func _player() -> void:
	player = _model(_player_model())
	add_child(player)
	anim = player.find_children("*", "AnimationPlayer", true, false)[0]
	for n in anim.get_animation_list():
		anim.get_animation(n).loop_mode = Animation.LOOP_LINEAR
	_play("idle")
	_player_blink = _blinker(player)

## Blinking: Scarlet closes the eyes with the face's and eyelashes' "eye_close" blend shapes (tools/sv_model.py exports
## them as the morph target "blink"). Every few seconds, a 0.15 s close and open; now and then a double blink.
func _blinker(n: Node3D) -> Dictionary:
	var list := []
	for mi in n.find_children("*", "MeshInstance3D", true, false):
		var i := (mi as MeshInstance3D).find_blend_shape_by_name("blink")
		if i >= 0:
			list.append([mi, i])
	return {"meshes": list, "next": randf_range(0.5, 4.0), "t": -1.0, "twice": false}

func _blink_step(b: Dictionary, dt: float) -> void:
	if b.is_empty() or b.meshes.is_empty():
		return
	if b.t < 0.0:
		b.next -= dt
		if b.next > 0.0:
			return
		b.t = 0.0
		b.twice = randf() < 0.15
	b.t += dt
	const SHUT := 0.15
	var w := 1.0 - absf(b.t / SHUT * 2.0 - 1.0)            # 0 -> 1 -> 0
	if b.t >= SHUT:
		w = 0.0
		b.t = -1.0
		b.next = 0.12 if b.twice else randf_range(2.0, 5.5)
		b.twice = false
	for m in b.meshes:
		(m[0] as MeshInstance3D).set_blend_shape_value(m[1], clampf(w, 0.0, 1.0))

var _player_blink := {}

func _process(dt: float) -> void:
	if not _built:
		return
	_blink_step(_player_blink, dt)
	_music_t -= dt
	if _music_t <= 0.0:
		_music_t = 1.0
		update_music()
	for n in _npcs:
		_blink_step(n.blink, dt)
		_wander(n, dt)
	_buddy_step(dt)

# --- your lead Pokémon walks with you (Legends Z-A / Scarlet) -------------------------------------------------------
var _buddy: PokemonModel
var _buddy_dex := -1
var _buddy_shiny := false
var _buddy_loading := false
var _buddy_size := 128           # the lead's own size roll (0..255; caught ones keep the wild one's)
var _buddy_h := 0.5
var _buddy_off := 0.0
var _buddy_check := 0.0

## The first Pokémon in the party that can still fight follows a step behind you, at its real size, walking / running as
## you do. Away during battles (it's the one sent out), while flying and when nobody in the party can stand.
func _buddy_step(dt: float) -> void:
	_buddy_check -= dt
	if _buddy_check <= 0.0:
		_buddy_check = 0.5
		var want := -1
		var shiny := false
		var size := 128
		for p in Save.data.get("party", []):
			if int(p.hp) > 0:
				want = int(p.dex)
				shiny = bool(p.get("shiny", false))
				size = int(p.get("size", 128))
				break
		if (want != _buddy_dex or shiny != _buddy_shiny or size != _buddy_size) and not _buddy_loading:
			_buddy_size = size
			_buddy_load(want, shiny)
	if _buddy == null or not is_instance_valid(_buddy):
		return
	var away: bool = get("battle") != null or get("flying") == true or get("gliding") == true or get("riding") == true or get("surfing") == true
	_buddy.visible = not away
	if away:
		return
	var here := _buddy.position - Vector3(0, _buddy_off, 0)
	var back := Vector3(sin(heading), 0, cos(heading))
	var side := Vector3(back.z, 0, -back.x)
	var gap := 0.9 + _buddy_h * 0.45
	var target: Vector3 = pos - back * gap + side * 0.45
	var to := Vector3(target.x - here.x, 0, target.z - here.z)
	var d := to.length()
	if d > 14.0 or absf(here.y - pos.y) > 6.0:
		here = target                                   # through a door, after a warp: just there
		d = 0.0
	var speed := 0.0
	if d > 0.25:
		speed = clampf(d * 2.2, 1.5, 9.0)
		here += to / d * minf(d, speed * dt)
		_buddy.rotation.y = lerp_angle(_buddy.rotation.y, atan2(to.x, to.z), 1.0 - exp(-10.0 * dt))
	else:
		var face := Vector3(pos.x - here.x, 0, pos.z - here.z)
		if face.length() > 0.1:
			_buddy.rotation.y = lerp_angle(_buddy.rotation.y, atan2(face.x, face.z), 1.0 - exp(-3.0 * dt))
	var y := _floor_in(Vector3(here.x, pos.y, here.z)) if inside != "" else height_at(here.x, here.z)
	if absf(y - pos.y) > 3.0:
		y = pos.y
	_buddy.position = Vector3(here.x, y + _buddy_off, here.z)
	var want_anim := "field_00"
	if speed > 4.5:
		want_anim = "field_03"
	elif speed > 0.0:
		want_anim = "field_02"
	var ms := _buddy.motions()
	if not ms.has(want_anim):
		want_anim = "field_02" if want_anim == "field_03" and ms.has("field_02") else ("field_00" if ms.has("field_00") else "battle_00")
	if _buddy.anim_player and _buddy.anim_player.current_animation != want_anim and ms.has(want_anim):
		_buddy.play(want_anim)

func _buddy_load(dex: int, shiny: bool) -> void:
	_buddy_loading = true
	if _buddy and is_instance_valid(_buddy):
		_buddy.queue_free()
	_buddy = null
	_buddy_dex = dex
	_buddy_shiny = shiny
	if dex <= 0:
		_buddy_loading = false
		return
	var path: String = await ModelCache.fetch(ModelCache.key_for(dex, 0, shiny))
	_buddy_loading = false
	if path == "" or not is_inside_tree() or dex != _buddy_dex:
		return
	var n := PokemonModel.new()
	add_child(n)
	if not n.load_model(path):
		n.queue_free()
		return
	if has_method("_lit"):
		call("_lit", n)
	var bb := n.visible_aabb()
	n.play("field_00" if n.motions().has("field_00") else "battle_00")
	var floor_y := n.posed_floor()
	var sc := BattleRules.world_scale(n, dex, _buddy_size, bb)
	var h := bb.size.y * sc
	n.scale = Vector3.ONE * sc
	_buddy_off = -floor_y * sc
	_buddy_h = h
	var back := Vector3(sin(heading), 0, cos(heading))
	n.position = pos - back * (1.0 + h * 0.45) + Vector3(0, _buddy_off, 0)
	_buddy = n

func _play(name: String, speed := 1.0) -> void:
	anim.speed_scale = speed
	if _current != name:
		_current = name
		anim.play(name, 0.18)

# --- input, movement, camera -------------------------------------------------------------------------------

func _input(e: InputEvent) -> void:
	if UpdateUI.open:
		return                         # the update pop-up keeps its own taps
	if _box_input(e):
		return
	var half := get_viewport().get_visible_rect().size.x * 0.5
	if e is InputEventScreenTouch:
		var t := e as InputEventScreenTouch
		if t.pressed and t.position.x >= half and _cam_touch == -1 and t.index != TouchControls.stick_touch() \
				and not _over_ui(t.position):
			_cam_touch = t.index
		elif not t.pressed and t.index == _cam_touch:
			_cam_touch = -1
	elif e is InputEventScreenDrag and (e as InputEventScreenDrag).index == _cam_touch:
		_turn_cam((e as InputEventScreenDrag).relative)
	elif e is InputEventMouseMotion and Input.is_mouse_button_pressed(MOUSE_BUTTON_RIGHT):
		_turn_cam((e as InputEventMouseMotion).relative)

## Battle buttons sit on the right half: a touch there isn't a camera drag (rt_battle.gd).
func _over_ui(p: Vector2) -> bool:
	var b = get("battle")
	return b != null and is_instance_valid(b) and b.over_hud(p)

func _in_battle() -> bool:
	var b = get("battle")
	return b != null and is_instance_valid(b)

func _turn_cam(rel: Vector2) -> void:
	yaw -= rel.x * TURN
	pitch = clampf(pitch + rel.y * TURN * ZA_PITCH_SPEED / ZA_YAW_SPEED, ZA_PITCH_MIN, ZA_PITCH_MAX)
	_since_turn = 0.0
	_moved = 0.0

func blocked_at(x: float, z: float) -> bool:
	var tx := int(floor(x / tile)) + ox
	var tz := int(floor(z / tile)) + oz
	if tz < 0 or tz >= grid.size() or tx < 0 or tx >= (grid[0] as Array).size():
		return true
	var a := int(grid[tz][tx])
	if a < 0 or a & 0x8000 or (a & 0xFF) == 0x10:
		return true
	for r in _blockers:
		if (r as Rect2).has_point(Vector2(x, z)):
			return true
	return false

func _free(p: Vector3) -> bool:
	for n in _npcs:
		if Vector2(p.x, p.z).distance_to(Vector2(n.node.position.x, n.node.position.z)) < 0.7:
			return false
	for o in [Vector2(RADIUS, 0), Vector2(-RADIUS, 0), Vector2(0, RADIUS), Vector2(0, -RADIUS)]:
		if blocked_at(p.x + o.x, p.z + o.y):
			return false
	return true

## A battle where you move your Pokémon yourself (Battle Style: Control): the stick drives it, the camera follows it,
## and you, the trainer, stand back (rt_battle.gd moves you).
func piloting() -> bool:
	var b = get("battle")
	return b != null and is_instance_valid(b) and bool(b.get("pilot")) and b.get("me_node") != null \
		and is_instance_valid(b.me_node)

## What the camera looks at: you, or your Pokémon while you control it.
func cam_point() -> Vector3:
	if piloting():
		var b = get("battle")
		var h := float(b.get("me_h"))
		return (b.me_node as Node3D).position - Vector3(0, float(b.me_off) + ZA_TARGET_Y - clampf(h * 0.55 + 0.4, 0.6, 2.4), 0)
	return pos

func _physics_process(dt: float) -> void:
	if not _built or _busy:
		return
	if piloting():
		if get("surfing") != true:
			pos.y = _floor_in(pos) if inside != "" else height_at(pos.x, pos.z)
		player.position = pos
		player.rotation = Vector3(0, heading, 0)
		_update_chips()
		_update_camera(dt)
		_ah_place()
		return
	var v := TouchControls.vector()
	if Input.is_physical_key_pressed(KEY_Q):
		yaw += ZA_YAW_SPEED * dt
		_since_turn = 0.0
	if Input.is_physical_key_pressed(KEY_E):
		yaw -= ZA_YAW_SPEED * dt
		_since_turn = 0.0
	var moving := v.length() > 0.15
	if moving:
		var running := TouchControls.running()
		var speed: float = _speeds.run if running else _speeds.walk
		# the stick is relative to the camera: up = away from the camera
		var fwd := Vector3(-sin(deg_to_rad(yaw)), 0, -cos(deg_to_rad(yaw)))
		var right := Vector3(-fwd.z, 0, fwd.x)
		var dir := (right * v.x + fwd * -v.y).normalized()
		_move_dir = Vector2(dir.x, dir.z)
		if inside != "":
			speed = minf(speed, 3.0)          # no sprinting indoors
		var step := dir * speed * dt
		var nx := pos + Vector3(step.x, 0, 0)
		if (_free_in(nx) if inside != "" else _free(nx)):
			pos = nx
		var nz := pos + Vector3(0, 0, step.z)
		if (_free_in(nz) if inside != "" else _free(nz)):
			pos = nz
		heading = lerp_angle(heading, atan2(dir.x, dir.z), 1.0 - exp(-14.0 * dt))
		_play("run" if running else "walk")
	else:
		_move_dir = Vector2.ZERO
		_play("idle")
	pos.y = _floor_in(pos) if inside != "" else height_at(pos.x, pos.z)
	player.position = pos
	_update_chips()
	player.rotation = Vector3(0, heading, 0)
	_update_camera(dt)
	_ah_place()

var _cam_last := Vector3.INF

## Z-A's orbit: once you've walked 0.35 m without touching the camera for 0.7 s it swings round behind you.
func _auto_orbit(dt: float) -> void:
	if dt >= 1.0:
		return
	_since_turn += dt
	if _cam_last != Vector3.INF:
		_moved += Vector2(pos.x - _cam_last.x, pos.z - _cam_last.z).length()
	_cam_last = pos
	if _cam_touch != -1 or _since_turn < ZA_AUTO_WAIT or _moved < ZA_MOVE_TOL or _in_battle():
		return
	if TouchControls.vector().length() < 0.15:
		_moved = 0.0
		return
	var behind := rad_to_deg(heading) + 180.0
	var diff := wrapf(behind - yaw, -180.0, 180.0)
	yaw += clampf(diff, -ZA_AUTO_YAW * dt, ZA_AUTO_YAW * dt) * minf(1.0, absf(diff) / 45.0)
	pitch = move_toward(pitch, ZA_PITCH_REST, ZA_AUTO_PITCH * dt * 0.25)

func _update_camera(dt: float) -> void:
	if cam.fov != ZA_FOV and inside == "":
		cam.fov = ZA_FOV
	_auto_orbit(dt)
	var target := cam_point() + Vector3(0, ZA_TARGET_Y, 0)
	var y := deg_to_rad(yaw)
	var p := deg_to_rad(pitch)
	var back := Vector3(sin(y) * cos(p), sin(p), cos(y) * cos(p))
	var d := cam_dist
	var ease := 1.0 - exp(-ZA_RESOLVE * dt)
	if inside != "":            # indoors: a little closer and higher, kept in front of walls by a ray (Z-A's collision)
		p = deg_to_rad(maxf(pitch, 32.0))
		back = Vector3(sin(y) * cos(p), sin(p), cos(y) * cos(p))
		d = 3.2
		# stay under the ceiling; rooms without one (Scarlet's house rooms) count their wall tops, ~1.5 m over the head
		var space := get_world_3d().direct_space_state
		var up := space.intersect_ray(PhysicsRayQueryParameters3D.create(target, target + Vector3.UP * 6.0))
		var top: float = (float(up.position.y) - 0.3) if up else target.y + 1.4
		var q := PhysicsRayQueryParameters3D.create(target, target + back * d)
		var hit := space.intersect_ray(q)
		if hit:
			d = maxf(0.4, target.distance_to(hit.position) - 0.3)
		if target.y + sin(p) * d > top:
			p = asin(clampf((top - target.y) / d, 0.08, 1.0))
			back = Vector3(sin(y) * cos(p), sin(p), cos(y) * cos(p))
		var want_in := target + back * d
		cam.position = cam.position.lerp(want_in, ease) if dt < 1.0 else want_in
		cam.look_at(target, Vector3.UP)
		return
	# pull the camera in front of trees and walls between it and the player (checked on the tile grid)
	# fine steps from right behind the head, so the camera never ends up inside a wall (and shows a building's hollow inside)
	var k := 0.3
	while k <= cam_dist:
		var q := target + back * k
		if cam_blocked(q):
			d = maxf(0.45, k - 0.4)
			break
		k += 0.25
	var want := target + back * d
	var wy := water_at(want.x, want.z)
	if not is_nan(wy) and not is_inf(wy):
		want.y = maxf(want.y, wy + ZA_WATER_GAP)
	cam.position = cam.position.lerp(want, ease) if dt < 1.0 else want
	cam.look_at(target, Vector3.UP)

## Would the camera be inside something solid here? (Towns override it with their buildings' boxes.)
func cam_blocked(q: Vector3) -> bool:
	return blocked_at(q.x, q.z) and q.y < 9.0

## The water surface under a point (-INF where there's none); maps with water override it.
func water_at(_x: float, _z: float) -> float:
	return -INF

# --- going inside ----------------------------------------------------------------------------------------------

## Kanto's caves (sv_world: data/kanto/caves.json): [{key, world [x, y, z], spawn [x, y, z] room metres, heading}]. A cave is
## one room holding all its floors; inside, ROOM_WARPS[key] = [{pos, to | out, label, heading}] jump between floors or lead out.
var cave_doors: Array = []
var ROOM_WARPS := {}
## Rooms with more than one way on (gates, the floors of a tower, the Underground Path, the Elite Four): at the way in, one
## chip (or "Where to?" and a list) for {label, out [x, y, z], heading} = out to the world, {zone} = another floor's room,
## {house} = a town house's room, {door: true} = the house's own door.
var ROOM_EXITS := {}
var _enter_spawn = null

func _near_door() -> String:
	_enter_spawn = null
	for c in cave_doors:
		var w: Array = c.world
		if Vector2(pos.x, pos.z).distance_to(Vector2(float(w[0]), float(w[2]))) < 4.0:
			_enter_spawn = c
			return String(c.key)
	for h in L.houses:
		var d: Array = h.door
		if Vector2(pos.x, pos.z).distance_to(Vector2(float(d[0]), float(d[1]))) < 3.0:
			return String(h.key)
	return ""

func _update_chips() -> void:
	if _in_battle():
		return
	if inside != "" and ROOM_WARPS.has(inside):
		var best = null
		var bd := 2.4
		for w in ROOM_WARPS[inside]:
			var q: Array = w.pos
			var d := Vector2(pos.x, pos.z).distance_to(Vector2(IN_AT.x + float(q[0]), IN_AT.z + float(q[2])))
			if d < bd and absf(pos.y - (IN_AT.y + float(q[1]))) < 3.0:
				bd = d
				best = w
		if TouchControls.has_chip("door") and not _door_prompt_on:
			TouchControls.hide_chip("door")
		if best != null:
			_warp_shown = best
			var q: Array = best.pos
			_door_prompt("warp:%d" % hash(best), _warp_word(String(best.label)),
				IN_AT + Vector3(float(q[0]), float(q[1]) + 1.2, float(q[2])), _room_warp.bind(best))
		else:
			_warp_shown = null
			_door_prompt_off()
		_update_talk()
		return
	# Doors work as in Legends Z-A: walk into one to go in, walk back out the way you came in to leave (no button)
	if TouchControls.has_chip("door") and not _door_prompt_on:
		TouchControls.hide_chip("door")
	_warp_shown = null
	if inside != "":
		var sp: Vector3 = IN_AT + INTERIORS[inside].spawn
		var h := float(INTERIORS[inside].get("heading", 0.0))
		var out := -Vector2(sin(h), cos(h))
		var rel := Vector2(pos.x - sp.x, pos.z - sp.z)
		var along := rel.dot(out)
		# you arrive on the spot facing into the room; pushing back the way you came, on that spot or past it toward the
		# doorway (within 2 m of the line through it), takes you out
		if _move_dir != Vector2.ZERO and not _busy:
			if _move_dir.dot(out) > 0.6 and absf(rel.cross(out)) < 2.0 and (rel.length() < 1.5 or along > 0.15):
				_door_prompt_off()
				_room_exit()
				return
		# and Z-A's "Ⓐ Leave" floats at the way out while you're near it (tap it instead of walking out)
		if rel.length() < 2.2 or (along > 0.0 and along < 3.0 and absf(rel.cross(out)) < 2.0):
			var w := sp + Vector3(out.x, 0.0, out.y) * 0.9
			_door_prompt("out:" + inside, "Leave", Vector3(w.x, pos.y + 1.2, w.z), _room_exit)
		else:
			_door_prompt_off()
		_update_talk()                      # people in rooms (it used to return first: Mom had no Talk)
		return
	var near := _near_door()
	if near != "" and INTERIORS.has(near):
		if _walks_in(near) and not _busy:
			_door_prompt_off()
			_go_in(near)
			return
		_door_prompt("in:" + near, "Enter", _door_point(near), _go_in.bind(near))
	else:
		_door_prompt_off()
	_update_talk()

## Z-A's "Ⓐ Enter" / "Ⓐ Leave" / "Ⓐ Climb Down" at a way in or out: phones have no A button, so the prompt itself is the
## button (walking in still works too). A person to talk to wins the one prompt.
var _door_prompt_on := false

func _door_prompt(key: String, label: String, at: Vector3, cb: Callable) -> void:
	if _box.visible or not _nearest_talk().is_empty():
		_door_prompt_off()
		return
	_door_prompt_on = true
	action_help("door", key, label, at, cb)

func _door_prompt_off() -> void:
	if _door_prompt_on:
		_door_prompt_on = false
		action_help_off("door")

func _door_point(key: String) -> Vector3:
	if _enter_spawn != null and String(_enter_spawn.key) == key:
		var w: Array = _enter_spawn.world
		return Vector3(float(w[0]), float(w[1]) + 2.0, float(w[2]))
	for h in L.get("houses", []):
		if String(h.key) == key:
			var d: Array = h.door
			return Vector3(float(d[0]), height_at(float(d[0]), float(d[1])) + 2.0, float(d[1]))
	return pos + Vector3(0, 1.6, 0)

## Ladders and holes speak Z-A's words where they fit ("Climb Down"), otherwise their own label ("Go to Will's room").
func _warp_word(label: String) -> String:
	var l := label.to_lower()
	if l.begins_with("go down") or l.begins_with("climb down"):
		return "Climb Down"
	if l.begins_with("go up") or l.begins_with("climb up"):
		return "Climb Up"
	if l.begins_with("go out") or l.begins_with("leave"):
		return "Leave"
	return label

var _load_label: ZaLoading
func _show_loading(t: String) -> void:
	if _load_label == null:
		_load_label = ZaLoading.new()
		_fade.get_parent().add_child(_load_label)
	_load_label.show_text(t)

func _fade_to(a: float) -> void:
	var tw := create_tween()
	tw.tween_property(_fade, "color:a", a, 0.25)
	await tw.finished

var _move_dir := Vector2.ZERO          # where the stick is taking you (x, z), zero when standing

## Walking into the door of `key` (near it, the stick pointing in): a house door within 2 m in front of it and 1.1 m of
## its middle, pushing in against its facing; a cave mouth / gate within 2.5 m, pushing toward it.
func _walks_in(key: String) -> bool:
	if _move_dir == Vector2.ZERO:
		return false
	var me := Vector2(pos.x, pos.z)
	if _enter_spawn != null and String(_enter_spawn.key) == key:
		var w: Array = _enter_spawn.world
		var to := Vector2(float(w[0]), float(w[2])) - me
		return to.length() < 2.5 and (to.length() < 0.3 or _move_dir.dot(to.normalized()) > 0.6)
	for h in L.get("houses", []):
		if String(h.key) == key:
			var dp: Array = h.door
			var a := float((_exit_at(key) as Array)[1])
			var out := Vector2(sin(a), cos(a))
			var rel := me - Vector2(float(dp[0]), float(dp[1]))
			var along := rel.dot(out)
			return along < 2.0 and along > -1.0 and absf(rel.cross(out)) < 1.1 and _move_dir.dot(-out) > 0.6
	return false

func _go_in(key: String) -> void:
	if _busy:
		return
	_busy = true
	TouchControls.hide_chip("door")
	_play("idle")
	se("seq_se_dp_door_open")
	await _fade_to(1.0)
	var model := String(INTERIORS[key].model)
	if not SvAssets.has(model):                 # caves come down the first time you go in
		_show_loading("Getting " + String(INTERIORS[key].get("name", "the room")) + " ready…")
		var ok: bool = await SvAssets.fetch_all([model])
		_show_loading("")
		if not ok:
			await _fade_to(0.0)
			_busy = false
			await _say(["Couldn't download this place. Check the connection and try again."])
			return
	se("seq_se_dp_door_close2")
	_outdoor = _outdoor.filter(func(o): return is_instance_valid(o))   # streamed land can be gone by now
	for n in _outdoor:
		n.visible = false
	_interior = _model(INTERIORS[key].model)
	_interior.position = IN_AT
	add_child(_interior)
	for mi in _interior.find_children("*", "MeshInstance3D", true, false):
		var body := StaticBody3D.new()
		if _see_through(mi as MeshInstance3D):
			# glows, drop shadows, glass and blinds are pictures, not walls: they only stop the camera (layer 2, which
			# the walking tests leave out), so it never ends up behind the window blinds
			body.collision_layer = 2
		var cs := CollisionShape3D.new()
		cs.shape = (mi as MeshInstance3D).mesh.create_trimesh_shape()
		body.add_child(cs)
		_interior.add_child(body)
		body.global_transform = (mi as MeshInstance3D).global_transform
	inside = key
	for n in _npcs + _rprops:
		if String(n.get("room", "")) != "":
			(n.node as Node3D).visible = String(n.room) == key
	var cave := bool(INTERIORS[key].get("cave", false))
	_light_inside(true, cave)
	pos = IN_AT + INTERIORS[key].spawn
	heading = float(INTERIORS[key].heading)
	if _enter_spawn != null and String(_enter_spawn.key) == key:
		var sp: Array = _enter_spawn.spawn
		pos = IN_AT + Vector3(float(sp[0]), float(sp[1]), float(sp[2]))
		heading = float(_enter_spawn.get("in_heading", heading))
	yaw = rad_to_deg(heading) + 180.0
	await get_tree().physics_frame          # let the room's collision settle before standing on it
	if cave:
		pos.y = _cave_floor(pos)
		_room_floor = -INF                   # a cave has floors above and below the way in
	else:
		pos.y = _floor_in(pos)
		_room_floor = pos.y
		_dress_room()
	_unstick()
	player.position = pos
	player.rotation = Vector3(0, heading, 0)
	_update_camera(1.0)
	await _fade_to(0.0)
	_busy = false

func _go_out() -> void:
	if _busy or inside == "":
		return
	_busy = true
	TouchControls.hide_chip("door")
	_play("idle")
	se("seq_se_dp_kaidan2")                   # Platinum's footsteps on leaving through the door mat
	await _fade_to(1.0)
	var key := inside
	for n in _npcs + _rprops:
		if String(n.get("room", "")) != "":
			(n.node as Node3D).visible = false
	inside = ""
	_interior.queue_free()
	_interior = null
	_room_floor = -INF
	if _yard:
		_yard.visible = false
	_outdoor = _outdoor.filter(func(o): return is_instance_valid(o))
	for n in _outdoor:
		n.visible = true
	_light_inside(false)
	var out := _exit_at(key)
	if _exit_override != null:
		out = _exit_override
		_exit_override = null
	_warp_shown = null
	pos = out[0]
	heading = out[1]                          # facing away from the door
	yaw = rad_to_deg(heading) + 180.0
	pos.y = height_at(pos.x, pos.z)
	player.position = pos
	player.rotation = Vector3(0, heading, 0)
	_update_camera(1.0)
	se("seq_se_dp_door_close2")
	await _fade_to(0.0)
	_busy = false

## Rooms are lit like Scarlet / Z-A interiors: no sun (it came through the roof and blew white floors out), a soft
## ceiling light from above and in front, warm even ambient light, a touch less exposure. Outdoors gets its own back.
var _room_light: DirectionalLight3D
var _out_light := {}

func _light_inside(on: bool, cave := false) -> void:
	var e := _env.environment
	if on and cave:                              # caves: cool and dim, no sky; Let's Go's shading does the rest
		_out_light = {"amb_src": e.ambient_light_source, "amb": e.ambient_light_energy, "amb_col": e.ambient_light_color,
			"fog": e.fog_enabled, "exp": e.tonemap_exposure, "bg": e.background_mode}
		_out_ambient = e.ambient_light_energy
		_sun.visible = false
		e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
		e.ambient_light_color = Color(0.82, 0.86, 1.0)
		e.ambient_light_energy = 0.5
		e.fog_enabled = false
		e.tonemap_exposure = 0.95
		e.background_mode = Environment.BG_COLOR
		e.background_color = Color(0.015, 0.015, 0.02)
		if _room_light == null:
			_room_light = DirectionalLight3D.new()
			_room_light.light_color = Color(1.0, 0.97, 0.92)
			_room_light.shadow_enabled = false
			add_child(_room_light)
		_room_light.rotation_degrees = Vector3(-72, 20, 0)
		_room_light.light_energy = 0.45
		_room_light.visible = true
		return
	if on:
		_out_light = {"amb_src": e.ambient_light_source, "amb": e.ambient_light_energy, "amb_col": e.ambient_light_color,
			"fog": e.fog_enabled, "exp": e.tonemap_exposure}
		_out_ambient = e.ambient_light_energy
		_sun.visible = false
		e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
		e.ambient_light_color = Color(1.0, 0.96, 0.9)
		e.ambient_light_energy = 0.62
		e.fog_enabled = false
		e.tonemap_exposure = 0.85
		_out_light["bg"] = e.background_mode         # the sky stays: rooms look out on it (and on _yard's lawn)
		if _room_light == null:
			_room_light = DirectionalLight3D.new()
			_room_light.rotation_degrees = Vector3(-72, 20, 0)
			_room_light.light_energy = 0.55
			_room_light.light_color = Color(1.0, 0.97, 0.92)
			_room_light.shadow_enabled = false
			add_child(_room_light)
		_room_light.light_energy = 0.55
		_room_light.visible = true
	else:
		_sun.visible = true
		if _room_light:
			_room_light.visible = false
		if not _out_light.is_empty():
			e.ambient_light_source = _out_light.amb_src
			e.ambient_light_energy = _out_light.amb
			e.ambient_light_color = _out_light.amb_col
			e.fog_enabled = _out_light.fog
			e.tonemap_exposure = _out_light.exp
			e.background_mode = _out_light.get("bg", Environment.BG_SKY)

## Where you stand after leaving a building: [position, heading]. Twinleaf's doors all face south.
func _exit_at(key: String) -> Array:
	for h in L.houses:
		if String(h.key) == key:
			var d: Array = h.door
			return [Vector3(float(d[0]), 0.0, float(d[1]) + tile * 0.6), 0.0]
	return [pos, 0.0]

## Indoors: the room's own geometry blocks. Stairs (Cabo Poco's house: 0.25 m steps, 0.4 m deep) are climbed like a
## character controller does it: the floor ahead may be up to STEP_UP higher (one step; a sofa seat, a TV stand or a
## loft's low wall is taller) or up to STEP_DOWN lower (never off the loft's edge), and the body is tested above that floor. The old test
## put a ball at a fixed height over the CURRENT floor, which touched the step after next, so stairs were a wall.
const STEP_UP := 0.32
const STEP_DOWN := 0.6

var _warp_shown = null
var _exit_override = null

## The highest cave floor at most 4 m above p (arrivals can be on a ledge a little above the warp's height).
func _cave_floor(p: Vector3) -> float:
	var f := _floor_at(p, p.y + 4.0)
	return p.y if is_nan(f) else f

## Leave a room with several ways on: pick one (a list when there are more than one).
func _room_exit() -> void:
	if _busy or inside == "":
		return
	var ex: Array = ROOM_EXITS.get(inside, [])
	if ex.is_empty():
		await _go_out()
		return
	var i := 0
	if ex.size() > 1:
		_busy = true
		var m := ZaMenu.open_list(self, ex.map(func(e): return String(e.label)), "Where to?")
		await m.closed
		_busy = false
		i = m.picked
		if i < 0 or i >= ex.size():
			return
	var e: Dictionary = ex[i]
	if has_method("_exit_blocked"):
		var why: String = call("_exit_blocked", e)
		if why != "":
			await _say([why])
			return
	if e.has("out"):
		var o: Array = e.out
		_exit_override = [Vector3(float(o[0]), float(o[1]), float(o[2])), float(e.get("heading", 0.0))]
		await _go_out()
	elif e.has("zone") or e.has("house"):
		await _go_room(String(e.get("zone", e.get("house", ""))))
	else:
		await _go_out()

## From one room straight into another (stairs, a lift, the next Elite Four room): no outdoor step in between.
func _go_room(key: String) -> void:
	if not INTERIORS.has(key):
		return
	_busy = true
	TouchControls.hide_chip("door")
	_play("idle")
	se("seq_se_dp_kaidan2")
	await _fade_to(1.0)
	for n in _npcs + _rprops:
		if String(n.get("room", "")) != "":
			(n.node as Node3D).visible = false
	if _interior:
		_interior.queue_free()
		_interior = null
	inside = ""
	_warp_shown = null
	_enter_spawn = null
	_busy = false
	await _go_in(key)

## A jump to another floor of the same cave, or out to the open world.
func _room_warp(w: Dictionary) -> void:
	if _busy or inside == "":
		return
	if w.has("out"):
		var o: Array = w.out
		_exit_override = [Vector3(float(o[0]), float(o[1]), float(o[2])), float(w.get("heading", 0.0))]
		await _go_out()
		return
	_busy = true
	TouchControls.hide_chip("door")
	_warp_shown = null
	_play("idle")
	se("seq_se_dp_kaidan2")
	await _fade_to(1.0)
	var t: Array = w.to
	pos = IN_AT + Vector3(float(t[0]), float(t[1]), float(t[2]))
	pos.y = _cave_floor(pos)
	_unstick()
	player.position = pos
	_update_camera(1.0)
	await _fade_to(0.0)
	_busy = false

func _see_through(mi: MeshInstance3D) -> bool:
	for i in mi.mesh.get_surface_count():
		var m := mi.mesh.surface_get_material(i)
		var blended := (m is ShaderMaterial and (m as ShaderMaterial).shader and "blend_mix" in (m as ShaderMaterial).shader.code) \
			or (m is BaseMaterial3D and (m as BaseMaterial3D).transparency == BaseMaterial3D.TRANSPARENCY_ALPHA)
		if not blended:
			return false
	return mi.mesh.get_surface_count() > 0

## A room's arrival spot can touch furniture (a desk, a sofa): step to the nearest free floor around it (rings of 0.25 m).
func _unstick() -> void:
	if _free_in(pos):
		return
	var y := pos.y
	for ring in range(1, 13):
		var r := ring * 0.25
		for k in 16:
			var a := TAU * k / 16.0
			var p := Vector3(pos.x + cos(a) * r, y, pos.z + sin(a) * r)
			var f := _floor_at(p, y + STEP_UP + 0.05)
			if is_nan(f) or absf(f - y) > STEP_UP:
				continue
			p.y = f
			if _free_in(p):
				pos = p
				return

var _room_floor := -INF
var _yard: MeshInstance3D

## Paldea / Lumiose rooms are built for a camera that never looks outside their walls: beyond them is a bare ground a
## step below the floor, drawn black. It is hidden (any surface lying wholly below the arrival floor), and a lawn at that
## height under the open sky takes its place, so open sides, windows and the view down from a loft show outdoors; the
## walking tests never go below the arrival floor (_free_in), so you can't step out onto it.
func _dress_room() -> void:
	var low := _room_floor - 0.3
	var hide := ShaderMaterial.new()
	hide.shader = Shader.new()
	hide.shader.code = "shader_type spatial;\nrender_mode unshaded, cull_disabled;\nvoid fragment() { discard; }\n"
	for m in _interior.find_children("*", "MeshInstance3D", true, false):
		var mi := m as MeshInstance3D
		for i in mi.mesh.get_surface_count():
			var a: Array = mi.mesh.surface_get_arrays(i)
			var vs: PackedVector3Array = a[Mesh.ARRAY_VERTEX]
			if vs.is_empty():
				continue
			var top := -INF
			var bot := INF
			for v in vs:
				var w := mi.global_transform * v
				top = maxf(top, w.y)
				bot = minf(bot, w.y)
			if top < _room_floor - 0.12:
				mi.set_surface_override_material(i, hide)
				low = minf(low, bot)
	if _yard == null:
		_yard = MeshInstance3D.new()
		var pm := PlaneMesh.new()
		pm.size = Vector2(600, 600)
		_yard.mesh = pm
		var sm := ShaderMaterial.new()
		sm.shader = Shader.new()
		sm.shader.code = """shader_type spatial;
render_mode unshaded;
varying vec3 wp;
float h(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float n(vec2 p) { vec2 i = floor(p); vec2 f = fract(p); f = f * f * (3.0 - 2.0 * f);
	return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + vec2(1, 1)), f.x), f.y); }
void vertex() { wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz; }
void fragment() {
	float g = n(wp.xz * 0.35) * 0.55 + n(wp.xz * 2.1) * 0.3 + n(wp.xz * 9.0) * 0.15;
	vec3 c = mix(vec3(0.22, 0.42, 0.16), vec3(0.42, 0.62, 0.26), g);
	float far = clamp(length(wp.xz - CAMERA_POSITION_WORLD.xz) / 220.0, 0.0, 1.0);
	ALBEDO = mix(c, vec3(0.62, 0.74, 0.82), far * far);
}"""
		_yard.material_override = sm
		add_child(_yard)
	_yard.position = Vector3(IN_AT.x, low - 0.02, IN_AT.z)
	_yard.visible = true

func _free_in(p: Vector3) -> bool:
	var f := _floor_at(p, pos.y + STEP_UP + 0.05)
	if is_nan(f) or f - pos.y > STEP_UP or pos.y - f > STEP_DOWN or f < _room_floor - 0.12:
		return false
	var space := get_world_3d().direct_space_state
	var q := PhysicsShapeQueryParameters3D.new()
	var sh := SphereShape3D.new()
	sh.radius = 0.25
	q.shape = sh
	q.collision_mask = 1
	for hgt in [0.8, 1.4]:
		q.transform = Transform3D(Basis(), Vector3(p.x, f + hgt, p.z))
		if not space.intersect_shape(q, 1).is_empty():
			return false
	return true

## The highest surface under (x, z) starting from `top` (NAN = nothing below: the void around a room).
func _floor_at(p: Vector3, top: float) -> float:
	var q := PhysicsRayQueryParameters3D.create(Vector3(p.x, top, p.z), Vector3(p.x, top - 6.0, p.z), 1)
	var hit := get_world_3d().direct_space_state.intersect_ray(q)
	return float(hit.position.y) if hit else NAN

func _floor_in(p: Vector3) -> float:
	var f := _floor_at(p, pos.y + STEP_UP + 0.05)
	return pos.y if is_nan(f) else f

# --- people and signs ------------------------------------------------------------------------------------------

var _npcs: Array = []           # [{node, anim, lines, heading}]
var _box: ZaMsgBox
var _pages: Array = []
var _talking: Dictionary = {}
var _last_talk := ""                       # who you spoke to last ("<room>:<node id>"): a second talk in a row says their `again` lines

func people_models() -> Array:
	return L.get("people_models", [])

func _names() -> Array:
	var me := "Lucas"
	var rival := "Barry"
	if FileAccess.file_exists("user://intro.json"):
		var j = JSON.parse_string(FileAccess.get_file_as_string("user://intro.json"))
		if j is Dictionary:
			me = String(j.get("name", "Dawn" if String(j.get("gender", "boy")) == "girl" else "Lucas"))
			rival = String(j.get("rival", "Barry"))
	return [me, rival]

## Things standing in a room (layout "room_props": a Center's healing machine and screen), shown only in their room.
var _rprops: Array = []

func _room_props() -> void:
	for r in L.get("room_props", []):
		var n := _model(String(r.model))
		if n == null:
			continue
		n.position = IN_AT + Vector3(float(r.pos[0]), float(r.pos[1]), float(r.pos[2]))
		n.rotation.y = float(r.get("rot", 0.0))
		n.visible = false
		add_child(n)
		_rprops.append({"node": n, "room": String(r.room)})

## Models of people that may arrive after the world opens (downloaded nearest first): a scene with many people
## (the open-world Kanto: 96 looks) would otherwise download all of them before the player can move.
func late_models() -> Array:
	return []

var _late: Array = []

func _people() -> void:
	_room_props()
	var late := late_models()
	for p in L.get("people", []):
		if not _add_person(p) and late.has(String(p.model)) and not SvAssets.has(String(p.model)):
			_late.append(p)
	# the speech box: bottom of the screen, tap to go on
	var cl := CanvasLayer.new()
	cl.layer = 4
	_box = ZaMsgBox.new()
	_box.visible = false
	cl.add_child(_box)
	add_child(cl)
	if not _late.is_empty():
		_fetch_late()

## Download the people who weren't there yet, the model of whoever is nearest first, and put them in.
const LATE_RANGE := 350.0              # people farther than this get their model when you come nearer

## Where a room's building stands outdoors (its door), for fetching its people's models; null when unknown.
func room_door(_room: String):
	return null

func _fetch_late() -> void:
	while not _late.is_empty():
		var best := ""
		var bd := INF
		var me := Vector2(pos.x, pos.z)
		for p in _late:
			var room := String(p.get("room", ""))
			var d := INF
			if room == "":
				d = me.distance_to(Vector2(float(p.pos[0]), float(p.pos[2])))
			elif room == inside:
				d = 0.0
			else:
				var door = room_door(room)
				if door != null:
					d = me.distance_to(door) + 20.0
			if d < bd:
				bd = d
				best = String(p.model)
		if bd > LATE_RANGE:
			await get_tree().create_timer(2.0).timeout      # nobody near: look again when you've moved
			if not is_inside_tree():
				return
			continue
		await SvAssets.fetch_all([best])
		if not is_inside_tree():
			return
		var rest: Array = []
		for p in _late:
			if String(p.model) != best:
				rest.append(p)
			elif SvAssets.has(best):
				_add_person(p)
		_late = rest

func _add_person(p: Dictionary) -> bool:
	var n := _model(String(p.model))
	if n == null:
		return false
	var room := String(p.get("room", ""))          # people inside a house stand in its room (IN_AT + pos)
	n.position = Vector3(float(p.pos[0]), float(p.pos[1]), float(p.pos[2])) + (IN_AT if room != "" else Vector3.ZERO)
	n.rotation.y = float(p.heading)
	add_child(n)
	if room == "":
		_outdoor.append(n)
	else:
		n.visible = room == inside        # a late arrival in the room you're standing in shows at once
	var ap: AnimationPlayer = null
	var aps := n.find_children("*", "AnimationPlayer", true, false)
	if not aps.is_empty():
		ap = aps[0]
		for a in ap.get_animation_list():
			ap.get_animation(a).loop_mode = Animation.LOOP_LINEAR
		ap.play("idle")
		ap.seek(randf() * 2.0, true)      # so they don't breathe in step
	var home := n.position
	_npcs.append({"node": n, "anim": ap, "lines": p.lines, "heading": float(p.heading), "blink": _blinker(n),
		"show_if": String(p.get("show_if", "")), "hide_if": String(p.get("hide_if", "")), "snap": bool(p.get("snap", false)),
		"action": String(p.get("action", "")), "shop": p.get("shop", []), "after": p.get("after", []),
		"trainer": p.get("trainer", {}), "who": String(p.get("who", "")), "zone": String(p.get("zone", "")), "again": p.get("again", {}), "night": p.get("night", {}),
		"home": home, "target": home, "wait": randf_range(1.0, 6.0), "walking": false,
		"radius": 0.0 if room != "" else (4.5 if bool(p.get("wander", false)) else 2.5), "room": room})
	return true

func _nearest_talk() -> Dictionary:
	var me := Vector2(pos.x, pos.z)
	var face := Vector2(sin(heading), cos(heading))
	var best := {}
	var bd := 2.4
	for n in _npcs:
		if String(n.get("room", "")) != inside or not n.node.visible:
			continue
		var q := Vector2(n.node.position.x, n.node.position.z)
		var d := me.distance_to(q)
		if d < bd and (q - me).normalized().dot(face) > 0.2:
			bd = d
			best = {"kind": "talk", "npc": n, "lines": n.lines}
	for sgn in L.get("signs", []):
		if String(sgn.get("room", "")) != inside:
			continue
		var q := Vector2(float(sgn.pos[0]), float(sgn.pos[2]))
		if inside != "":
			q += Vector2(IN_AT.x, IN_AT.z)
		var d := me.distance_to(q)
		if d < minf(bd, 2.6) and (q - me).normalized().dot(face) > 0.2:
			bd = d
			best = {"kind": "read", "lines": sgn.lines, "x": q.x, "z": q.y}
	return best

func _update_talk() -> void:
	if _box.visible:
		action_help_off("talk")
		return
	var t := _nearest_talk()
	if t.is_empty():
		action_help_off("talk")
		return
	var at: Vector3
	var key := ""
	if t.kind == "talk":
		var nd: Node3D = t.npc.node
		at = nd.global_position + Vector3(0, 1.75, 0)
		key = "talk:%d" % nd.get_instance_id()
	else:
		at = Vector3(float(t.get("x", pos.x)), pos.y + 1.4, float(t.get("z", pos.z)))
		key = "read:%d" % hash(t.lines)
	# Legends Z-A's own words (field_action_help.mstxt): Talk, and Investigate for things you look at
	action_help("talk", key, "Talk" if t.kind == "talk" else "Investigate", at, _talk.bind(t))

# --- Legends Z-A's action prompt (ui field_action_help: field_action_help_interact_00): "Ⓐ Talk" floating beside the person
## or thing you can use, placed as the game places it (the interact part sits at (39, -68) from the target's point in
## field_action_help_00). Tap it, or press A / Enter (a hidden chip keeps the keys working).
var _ah_layer: CanvasLayer
var _ah: Ui2d
var _ah_btn: Button
var _ah_slot := ""
var _ah_key := ""
var _ah_point := Vector3.ZERO
var _ah_cb := Callable()
var _ah_w := 120.0

func action_help(slot: String, key: String, label: String, at: Vector3, cb: Callable) -> void:
	if _ah_slot != "" and _ah_slot != slot:
		return                              # one prompt at a time; the first holder keeps it
	if _ah == null:
		_ah_layer = CanvasLayer.new()
		_ah_layer.layer = 45
		add_child(_ah_layer)
		_ah = Ui2d.make("field_action_help", "field_action_help_interact_00")
		_ah_layer.add_child(_ah)
		_ah_btn = Button.new()
		_ah_btn.flat = true
		_ah_btn.focus_mode = Control.FOCUS_NONE
		var empty := StyleBoxEmpty.new()
		for st in ["normal", "hover", "pressed", "focus"]:
			_ah_btn.add_theme_stylebox_override(st, empty)
		_ah_btn.pressed.connect(func(): if _ah_cb.is_valid() and not _busy: _ah_cb.call())
		_ah_layer.add_child(_ah_btn)
	_ah_point = at
	if _ah_slot == slot and _ah_key == key:
		if not TouchControls.has_chip(slot):      # chips cleared (a battle, a menu): keep A / Enter working
			TouchControls.show_chip(slot, String(_ah.pane("T_action_00").text) if _ah.pane("T_action_00") else "Talk", cb, true)
		return
	_ah_slot = slot
	_ah_key = key
	_ah_cb = cb
	var tl := _ah.pane("T_action_00")
	if tl:
		tl.text = label
		tl.apply()
		_ah_w = tl.text_width()
	var nm := _ah.pane("T_name_00")
	if nm:
		nm.force_hidden = true
		nm.apply()
	for n in ["W_bg_01"]:
		var pn := _ah.pane(n)
		if pn:
			pn.force_hidden = true
			pn.apply()
	_ah.visible = true
	_ah_btn.visible = true
	_ah.play("in")
	_ah.play("keep", true)
	TouchControls.show_chip(slot, label, cb, true)
	_ah_place()

func action_help_off(slot: String) -> void:
	if TouchControls.has_chip(slot):
		TouchControls.hide_chip(slot)
	if _ah_slot != slot:
		return
	_ah_slot = ""
	_ah_key = ""
	_ah_cb = Callable()
	if _ah:
		_ah.visible = false
		_ah_btn.visible = false

func _ah_place() -> void:
	if _ah == null or _ah_slot == "":
		return
	var covered := TouchControls.covered() or _busy or _in_battle()
	if cam == null or cam.is_position_behind(_ah_point) or covered:
		_ah.visible = false
		_ah_btn.visible = false
		return
	var vs := get_viewport().get_visible_rect().size
	var s := clampf(minf(vs.x, vs.y) / 1080.0, 0.6, 3.0)
	var p := cam.unproject_position(_ah_point)
	var origin := p + Vector2(39.0, 68.0) * s           # the interact part's place in field_action_help_00 (y down here)
	_ah.scale = Vector2.ONE * s
	_ah.position = origin - Vector2(960.0, 540.0) * s
	_ah.visible = true
	_ah_btn.visible = true
	_ah_btn.position = origin + Vector2(-40.0, -44.0) * s
	_ah_btn.size = Vector2(_ah_w + 120.0, 88.0) * s

func _talk(t: Dictionary) -> void:
	if _box.visible or _busy:
		return
	var nm := _names()
	_pages = []
	var said = t.lines
	if t.kind == "talk" and not (t.npc.get("trainer", {}) as Dictionary).is_empty():     # a trainer: before / after battling
		var tr: Dictionary = t.npc.trainer
		said = StoryState.trainer_lines(tr, "again" if (Save.data.get("beaten", []) as Array).has(String(tr.get("id", ""))) else "start")
	elif t.kind == "talk":                   # tools/town_recipes/LINES_BRIEF.md: night first, then `again`, else their lines
		var key := "%s:%d" % [inside, (t.npc.node as Node).get_instance_id()]
		var extra = {}
		if key == _last_talk:
			extra = t.npc.get("again", {})
		elif DayClock.bucket() == "night":
			extra = t.npc.get("night", {})
		if not StoryState.pick(extra).is_empty():
			said = extra
		_last_talk = key
	if t.kind != "talk":
		_last_talk = ""
	for l in StoryState.pick(said):
		_pages.append_array(_box.paginate(StoryState.fill(String(l), nm[0], nm[1])))
	if t.kind == "talk":                     # turn to face the player
		var n: Dictionary = t.npc
		var to := Vector2(pos.x, pos.z) - Vector2(n.node.position.x, n.node.position.z)
		n.node.rotation.y = atan2(to.x, to.y)
		_npc_stop(n)
	_talking = t
	action_help_off("talk")
	TouchControls.hide_chip("door")
	_play("idle")
	_busy = true
	_next_page()

func _next_page() -> void:
	if _pages.is_empty():
		_box.visible = false
		var done := _talking
		if _talking.get("kind", "") == "talk":
			var n: Dictionary = _talking.npc
			n.wait = randf_range(2.0, 4.0)          # stay a moment after talking, then stroll on
		_talking = {}
		_busy = false
		if done.get("kind", "") == "talk" and String(done.npc.get("action", "")) != "":
			_run_action(done.npc)
		return
	_box.show_page(_pages.pop_front())
	se("seq_se_dp_select")                    # Platinum's text sound (SE_CONFIRM)
	_box.visible = true

## People with something to do after talking (the Center's nurse heals, the Mart's clerk sells): see sv_world.gd.
func _run_action(n: Dictionary) -> void:
	_busy = true
	await _npc_action(n)
	_busy = false
	if not (n.get("after", []) as Array).is_empty():
		await _say(n.after)

func _npc_action(_n: Dictionary) -> void:
	pass

## Show lines in the speech box and wait until they're read.
func _say(lines: Array) -> void:
	var nm := _names()
	_pages = []
	for l in StoryState.pick(lines):
		_pages.append_array(_box.paginate(StoryState.fill(String(l), nm[0], nm[1])))
	_talking = {"kind": "say"}
	action_help_off("talk")
	_busy = true
	_next_page()
	while _box.visible and is_inside_tree():
		await get_tree().process_frame

func _box_input(e: InputEvent) -> bool:
	if e is InputEventMouseButton and e.device == InputEvent.DEVICE_ID_EMULATION:
		return false
	if not _box or not _box.visible:
		return false
	var tap: bool = (e is InputEventScreenTouch and e.pressed) or (e is InputEventMouseButton and e.pressed) \
		or e.is_action_pressed("ui_accept")
	if tap:
		get_viewport().set_input_as_handled()
		_next_page()
	return true

# --- people strolling about ------------------------------------------------------------------------------------
const NPC_WALK := 1.1               # metres a second (an easy stroll)
const NPC_ANIM_WALK := 1.3          # the townsfolk walk motion's own pace, for its playback speed

## Townsfolk stroll around where they stand (Platinum's wanderers further): pick a free spot nearby, walk there, stop a
## while. They stop for the player, for each other and while talking.
func _wander(n: Dictionary, dt: float) -> void:
	if inside != "" or _talking.get("npc") == n or float(n.radius) <= 0.0:
		return
	var node: Node3D = n.node
	if not n.walking:
		n.wait -= dt
		if n.wait > 0.0:
			return
		for _try in 8:
			var a := randf() * TAU
			var r := randf_range(1.0, float(n.radius))
			var t: Vector3 = n.home + Vector3(cos(a) * r, 0, sin(a) * r)
			if _npc_path_free(node.position, t):
				n.target = t
				n.walking = true
				_npc_anim(n, "walk", NPC_WALK / NPC_ANIM_WALK)
				return
		n.wait = randf_range(1.0, 3.0)
		return
	var to: Vector3 = n.target - node.position
	to.y = 0.0
	var d := to.length()
	if d < 0.15:
		_npc_stop(n)
		return
	var step := to / d * minf(NPC_WALK * dt, d)
	var nxt := node.position + step
	if not _npc_spot_free(nxt, n):
		_npc_stop(n)                       # someone in the way: wait, then pick again
		return
	node.position = Vector3(nxt.x, height_at(nxt.x, nxt.z), nxt.z)
	node.rotation.y = lerp_angle(node.rotation.y, atan2(to.x, to.z), 1.0 - exp(-8.0 * dt))

func _npc_stop(n: Dictionary) -> void:
	n.walking = false
	n.wait = randf_range(2.0, 7.0)
	_npc_anim(n, "idle", 1.0)

func _npc_anim(n: Dictionary, name: String, speed: float) -> void:
	var ap: AnimationPlayer = n.anim
	if ap == null or not ap.has_animation(name):
		return
	ap.speed_scale = speed
	if ap.current_animation != name:
		ap.play(name, 0.25)

func _npc_path_free(a: Vector3, b: Vector3) -> bool:
	var steps := maxi(1, int(ceil(a.distance_to(b) / 0.5)))
	for i in range(1, steps + 1):
		var p := a.lerp(b, float(i) / steps)
		if blocked_at(p.x, p.z) or blocked_at(p.x + 0.4, p.z) or blocked_at(p.x - 0.4, p.z) \
				or blocked_at(p.x, p.z + 0.4) or blocked_at(p.x, p.z - 0.4):
			return false
		if absf(height_at(p.x, p.z) - height_at(a.x, a.z)) > 1.2 * a.distance_to(p) + 0.3:
			return false                     # too steep
	return true

func _npc_spot_free(p: Vector3, me: Dictionary) -> bool:
	if Vector2(p.x, p.z).distance_to(Vector2(pos.x, pos.z)) < 0.9:
		return false
	for o in _npcs:
		if o != me and Vector2(p.x, p.z).distance_to(Vector2(o.node.position.x, o.node.position.z)) < 0.8:
			return false
	return true

# --- music and sounds ------------------------------------------------------------------------------------------
## Twinleaf's songs from its map header (Platinum's own, the Music autoload): SEQ_TOWN01 in town and in the houses,
## Route 201's SEQ_ROAD_A once you're out among the fields; the night versions from 20:00 to 3:59 (rtc.c IsNight).
const TOWN_RADIUS := 55.0           # metres from the nearest house that still count as town
var _music_t := 0.0

func update_music() -> void:
	var town := inside != ""
	if not town:
		for h in L.houses:
			if not h.has("door"):
				continue                          # props (a Center's machine, a lighthouse)
			var d: Array = h.door
			if Vector2(pos.x, pos.z).distance_to(Vector2(float(d[0]), float(d[1]))) < TOWN_RADIUS:
				town = true
				break
	var hour := int(Time.get_datetime_dict_from_system().hour)
	var night := hour >= 20 or hour < 4
	Music.play(("seq_town01_" if town else "seq_road_a_") + ("n" if night else "d"))

## A Platinum sound effect (assets/sound/se/<name>.wav), on the tree's root so it outlives a scene change.
func se(name: String) -> void:
	var st = load("res://assets/sound/se/%s.wav" % name)
	if st == null:
		return
	var p := AudioStreamPlayer.new()
	p.stream = st
	get_tree().root.add_child(p)
	p.finished.connect(p.queue_free)
	p.play()
