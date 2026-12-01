extends Node3D
## Scarlet / Violet-style test: Twinleaf Town + Route 201 rebuilt from Paldea's own pieces (tools/sv_town.py ->
## assets/sv/: houses, trees, grass, ground textures, the player with idle / walk / run, twinleaf.json).
## A free 3D camera you turn by dragging on the right half of the screen; the stick (left half) moves relative to it.
## Collision: Platinum's own tile grid (blocked tiles, water) plus each house's footprint.

const DIR := "res://assets/sv/"
var cam_dist := 7.0
const CAM_PITCH := 20.0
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

func _ready() -> void:
	L = JSON.parse_string(FileAccess.get_file_as_string(DIR + "twinleaf.json"))
	tile = float(L.tile)
	ox = int(L.origin_tiles[0])
	oz = int(L.origin_tiles[1])
	grid = L.grid
	for k in L.player_speeds:
		_speeds[k] = float(L.player_speeds[k])
	_environment()
	_ground()
	_water()
	_houses()
	_trees()
	_scatter(L.grass_tiles, ["plants_me_main_grass01", "plants_me_main_grass11", "plants_me_main_grass21"], 26, 1.6, 2.2, Color(0.20, 0.46, 0.15))
	_scatter(L.flower_tiles, ["plants_gardenflower01", "plants_wildflower01"], 3, 1.0, 1.0, Color(0, 0, 0, 0))
	_player()
	cam = Camera3D.new()
	cam.fov = 55.0
	cam.near = 0.1
	cam.far = 400.0
	add_child(cam)
	var sp: Array = L.spawn
	pos = Vector3(float(sp[0]), 0.0, float(sp[2]))
	heading = 0.0
	TouchControls.enabled = true
	TouchControls.stick_left_only = true
	TouchControls.menu_pressed.connect(_leave)
	TouchControls.back_pressed.connect(_leave)
	_update_camera(1.0)

func _exit_tree() -> void:
	TouchControls.stick_left_only = false
	TouchControls.enabled = false
	if TouchControls.menu_pressed.is_connected(_leave):
		TouchControls.menu_pressed.disconnect(_leave)
		TouchControls.back_pressed.disconnect(_leave)

func _leave() -> void:
	get_tree().change_scene_to_file("res://scenes/field.tscn")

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
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-52, 35, 0)
	sun.light_energy = 1.0
	sun.light_color = Color(1.0, 0.97, 0.90)
	sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 60.0
	add_child(sun)

func _tex(name: String) -> Texture2D:
	return load(DIR + name)

func _ground() -> void:
	var size: Array = L.size
	var w := float(size[0])
	var h := float(size[1])
	var pm := PlaneMesh.new()
	pm.size = Vector2(w + 160.0, h + 160.0)
	pm.subdivide_width = 8
	pm.subdivide_depth = 8
	var mi := MeshInstance3D.new()
	mi.mesh = pm
	var origin := Vector2(-ox * tile, -oz * tile)          # where tile (0, 0) of the grid starts, metres
	mi.position = Vector3(origin.x + w * 0.5, 0, origin.y + h * 0.5)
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
		var a := Vector3(x - hlf, 0.05, z - hlf); var b := Vector3(x + hlf, 0.05, z - hlf)
		var c := Vector3(x + hlf, 0.05, z + hlf); var d := Vector3(x - hlf, 0.05, z + hlf)
		for v in [a, b, c, a, c, d]:
			st.set_normal(Vector3.UP)
			st.add_vertex(v)
	var mi := MeshInstance3D.new()
	mi.mesh = st.commit()
	var m := StandardMaterial3D.new()
	m.albedo_color = Color(0.18, 0.45, 0.62, 0.85)
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.metallic = 0.2
	m.roughness = 0.08
	mi.material_override = m
	add_child(mi)

func _model(name: String) -> PackedScene:
	return load(DIR + "models/" + name + ".glb")

func _houses() -> void:
	for h in L.houses:
		var n: Node3D = _model(h.model).instantiate()
		n.position = Vector3(float(h.pos[0]), float(h.pos[1]), float(h.pos[2]))
		add_child(n)
		var m: Dictionary = L.models[h.model]
		var mn: Array = m.min
		var mx: Array = m.max
		_blockers.append(Rect2(n.position.x + float(mn[0]) + 0.3, n.position.z + float(mn[2]) + 0.3,
			float(mx[0]) - float(mn[0]) - 0.6, float(mx[2]) - float(mn[2]) - 0.6))

## The mesh(es) of a converted model, for instancing (MultiMesh needs a Mesh, not a scene).
func _meshes(name: String) -> Array:
	var root: Node = _model(name).instantiate()
	var out := []
	for mi in root.find_children("*", "MeshInstance3D", true, false):
		out.append(mi.mesh)
	root.free()
	return out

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
				mm.set_instance_transform(i, Transform3D(b, Vector3(float(t.pos[0]), 0, float(t.pos[2]))))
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
		if ResourceLoader.exists(DIR + "models/" + m + ".glb"):
			meshes.append(_meshes(m))
	if meshes.is_empty():
		return
	var mat: StandardMaterial3D = null
	if tint.a > 0:
		mat = StandardMaterial3D.new()
		mat.albedo_color = tint
		mat.cull_mode = BaseMaterial3D.CULL_DISABLED
		mat.roughness = 0.9
		mat.vertex_color_use_as_albedo = true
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
				mm.set_instance_transform(i, Transform3D(b, Vector3(x, 0, z)))
				var v := rng.randf_range(0.75, 1.1)
				mm.set_instance_color(i, Color(v * rng.randf_range(0.9, 1.05), v, v * rng.randf_range(0.85, 1.0)))
			var mmi := MultiMeshInstance3D.new()
			mmi.multimesh = mm
			if mat:
				mmi.material_override = mat
			mmi.visibility_range_end = 90.0
			add_child(mmi)

func _player() -> void:
	player = _model("player").instantiate()
	add_child(player)
	anim = player.find_children("*", "AnimationPlayer", true, false)[0]
	for n in anim.get_animation_list():
		anim.get_animation(n).loop_mode = Animation.LOOP_LINEAR
	_play("idle")

func _play(name: String, speed := 1.0) -> void:
	anim.speed_scale = speed
	if _current != name:
		_current = name
		anim.play(name, 0.18)

# --- input, movement, camera -------------------------------------------------------------------------------

func _input(e: InputEvent) -> void:
	var half := get_viewport().get_visible_rect().size.x * 0.5
	if e is InputEventScreenTouch:
		var t := e as InputEventScreenTouch
		if t.pressed and t.position.x >= half and _cam_touch == -1 and t.index != TouchControls.stick_touch():
			_cam_touch = t.index
		elif not t.pressed and t.index == _cam_touch:
			_cam_touch = -1
	elif e is InputEventScreenDrag and (e as InputEventScreenDrag).index == _cam_touch:
		yaw -= (e as InputEventScreenDrag).relative.x * TURN
	elif e is InputEventMouseMotion and Input.is_mouse_button_pressed(MOUSE_BUTTON_RIGHT):
		yaw -= (e as InputEventMouseMotion).relative.x * TURN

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
	for o in [Vector2(RADIUS, 0), Vector2(-RADIUS, 0), Vector2(0, RADIUS), Vector2(0, -RADIUS)]:
		if blocked_at(p.x + o.x, p.z + o.y):
			return false
	return true

func _physics_process(dt: float) -> void:
	var v := TouchControls.vector()
	if Input.is_physical_key_pressed(KEY_Q):
		yaw += 90.0 * dt
	if Input.is_physical_key_pressed(KEY_E):
		yaw -= 90.0 * dt
	var moving := v.length() > 0.15
	if moving:
		var running := TouchControls.running()
		var speed: float = _speeds.run if running else _speeds.walk
		# the stick is relative to the camera: up = away from the camera
		var fwd := Vector3(-sin(deg_to_rad(yaw)), 0, -cos(deg_to_rad(yaw)))
		var right := Vector3(-fwd.z, 0, fwd.x)
		var dir := (right * v.x + fwd * -v.y).normalized()
		var step := dir * speed * dt
		var nx := pos + Vector3(step.x, 0, 0)
		if _free(nx):
			pos = nx
		var nz := pos + Vector3(0, 0, step.z)
		if _free(nz):
			pos = nz
		heading = lerp_angle(heading, atan2(dir.x, dir.z), 1.0 - exp(-14.0 * dt))
		_play("run" if running else "walk")
	else:
		_play("idle")
	player.position = pos
	player.rotation = Vector3(0, heading, 0)
	_update_camera(dt)

func _update_camera(dt: float) -> void:
	var target := pos + Vector3(0, 1.3, 0)
	var y := deg_to_rad(yaw)
	var p := deg_to_rad(CAM_PITCH)
	var back := Vector3(sin(y) * cos(p), sin(p), cos(y) * cos(p))
	# pull the camera in front of trees and walls between it and the player (checked on the tile grid)
	var d := cam_dist
	var k := 1.5
	while k <= cam_dist:
		var q := target + back * k
		if blocked_at(q.x, q.z) and q.y < 9.0:
			d = maxf(1.6, k - 0.6)
			break
		k += 0.5
	var want := target + back * d
	cam.position = cam.position.lerp(want, 1.0 - exp(-10.0 * dt)) if dt < 1.0 else want
	cam.look_at(target, Vector3.UP)
