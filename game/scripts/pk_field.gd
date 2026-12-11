extends Node3D
## The "Pokémon" app's overworld: a Let's Go map as Let's Go has it (tools/lge_field.py: its models, textures, materials
## through shaders/lge_field.gdshader, collision, doors and decor), the Let's Go hero / heroine with their own motions,
## walking on the map's own floor / wall collision (map.json "walk" grid), a fixed-angle camera like Let's Go's overworld.
## Step 1 = Pallet Town (town001; its pack also brings the sea, Route 1 and Route 21 pieces round it).

const SAVE := "user://pk_save.json"
const WALK_SPEED := 2.4        # m/s (fitted to the walk motion's stride: no foot slide at this speed)
const RUN_SPEED := 5.2
## The camera: Let's Go's own field camera numbers aren't in the data we have (they're in its program, not in the backup),
## so these are fitted to Let's Go's overworld screenshots: a fixed angle looking down on the player, no turning.
const CAM_PITCH := 42.0        # degrees below the horizon
const CAM_DIST := 11.0         # metres from the player's middle
const CAM_FOV := 30.0
const CAM_LOOK_UP := 0.7       # the camera looks at this height over the feet
const CAM_PITCH_IN := 52.0     # rooms: steeper and closer
const CAM_DIST_IN := 8.0

static var start := {}         # {gender, pos [x, y, z], map} from the title (Continue / New Game) or a door
const TOWN := "town001"
const ROOMS := ["t001r01", "t001r02", "t001r03"]

var A: PkAssets
var map := {}
var key := TOWN
var _arrived := Vector3.INF     # where a door put us: its doors wait until we step 1.2 m away
var _fading := false
var _fade: ColorRect
var player: Node3D
var anim: AnimationPlayer
var cam: Camera3D
var sun: DirectionalLight3D
var env: WorldEnvironment
var pos := Vector3.ZERO
var heading := 0.0
var _walk: PackedByteArray
var _height: PackedFloat32Array
var _wo := Vector2.ZERO
var _wcell := 0.25
var _ww := 0
var _wh := 0
var _label: Label
var _ready_done := false
var _state := ""
var _save_t := 0.0
var _mats := {}
var gender := "boy"
var evening := false          # tests: the evening light

func _ready() -> void:
	A = PkAssets.new()
	add_child(A)
	var cl := CanvasLayer.new()
	add_child(cl)
	_label = Label.new()
	_label.add_theme_font_size_override("font_size", 28)
	_label.position = Vector2(24, 24)
	_label.text = "Loading…"
	cl.add_child(_label)
	var s: Dictionary = start
	if s.is_empty():
		s = _load_save()
	gender = String(s.get("gender", "boy"))
	key = String(s.get("map", TOWN))
	if key != TOWN and not ROOMS.has(key):
		key = TOWN
	_fade = ColorRect.new()
	_fade.color = Color.BLACK
	_fade.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_fade.set_anchors_preset(Control.PRESET_FULL_RECT)
	cl.add_child(_fade)
	cl.move_child(_fade, 0)
	A.progress.connect(func(d, t): _label.text = "Downloading Pallet Town… %d / %d" % [d, t])
	if not await A.load_manifest():
		_label.text = "Couldn't reach the game's files. Connect to the internet and try again."
		return
	await A.fetch([TOWN + "/", "tex/", "chara/"] + ROOMS.map(func(r): return r + "/"))
	var j = JSON.parse_string(FileAccess.get_file_as_string(A.path(key + "/map.json")))
	if typeof(j) != TYPE_DICTIONARY:
		_label.text = "The map didn't load."
		return
	map = j
	_build()
	var p: Array = s.get("pos", [])
	pos = Vector3(p[0], p[1], p[2]) if p.size() == 3 else _spawn()
	if s.has("arrive"):
		var a: Array = s.arrive
		pos = Vector3(a[0], 0, a[2])
		_arrived = pos
		heading = float(s.get("heading", 0.0))
	pos.y = height_at(pos.x, pos.z)
	start = {}
	var tw := create_tween()
	tw.tween_property(_fade, "color:a", 0.0, 0.3)
	_place_camera(true)
	_label.text = ""
	TouchControls.enabled = true
	_ready_done = true

func _spawn() -> Vector3:
	var sp: Array = map.get("spawn", [20, 0, 10])
	return Vector3(sp[0], sp[1], sp[2])

func _load_save() -> Dictionary:
	if not FileAccess.file_exists(SAVE):
		return {}
	var j = JSON.parse_string(FileAccess.get_file_as_string(SAVE))
	return j if typeof(j) == TYPE_DICTIONARY else {}

func save() -> void:
	var f := FileAccess.open(SAVE, FileAccess.WRITE)
	if f:
		f.store_string(JSON.stringify({"gender": gender, "map": key, "pos": [pos.x, pos.y, pos.z]}))

# --- doors (placement.gfpak doors: a town door's dest = the building; inside, "area.." = out, the building's own key =
# the stairs to its other floor) ------------------------------------------------------------------------------------------

func _check_doors(moving: Vector3) -> void:
	if _fading:
		return
	if _arrived != Vector3.INF:
		if Vector2(pos.x - _arrived.x, pos.z - _arrived.z).length() > 1.2:
			_arrived = Vector3.INF
		return
	if moving == Vector3.ZERO:
		return
	for d in map.get("doors", []):
		var dp := Vector3(d.pos[0], 0, d.pos[2])
		var off := Vector2(dp.x - pos.x, dp.z - pos.z)
		if off.length() > 1.1:
			continue
		var dest := String(d.get("dest", ""))
		if dest == "":
			continue
		if not map.get("interior", false):
			if moving.z < -0.3:          # walking north into the door
				_go(dest, _room_arrival(dest), PI)
				return
		elif dest.begins_with("area"):
			if moving.z > 0.3:           # out through the mat
				_go(TOWN, _town_arrival(key), 0.0)
				return
		elif dest == key:
			for o in map.get("doors", []):
				if o != d and String(o.get("dest", "")) == key:
					_go(key, Vector3(o.pos[0], 0, o.pos[2] + 1.0), 0.0)
					return

func _room_arrival(room: String) -> Vector3:
	var j = JSON.parse_string(FileAccess.get_file_as_string(A.path(room + "/map.json")))
	if typeof(j) == TYPE_DICTIONARY:
		for d in j.get("doors", []):
			if String(d.get("dest", "")).begins_with("area"):
				return Vector3(d.pos[0], 0, d.pos[2] - 0.8)
	return Vector3.ZERO

func _town_arrival(room: String) -> Vector3:
	var j = JSON.parse_string(FileAccess.get_file_as_string(A.path(TOWN + "/map.json")))
	if typeof(j) == TYPE_DICTIONARY:
		for d in j.get("doors", []):
			if String(d.get("dest", "")) == room:
				return Vector3(d.pos[0], 0, d.pos[2] + 1.3)
	return _spawn()

func _go(to: String, at: Vector3, face: float) -> void:
	_fading = true
	var tw := create_tween()
	tw.tween_property(_fade, "color:a", 1.0, 0.25)
	await tw.finished
	if to == key:
		pos = at
		pos.y = height_at(at.x, at.z)
		_arrived = pos
		heading = face
		_place_camera(true)
		var t2 := create_tween()
		t2.tween_property(_fade, "color:a", 0.0, 0.25)
		await t2.finished
		_fading = false
		return
	start = {"gender": gender, "map": to, "arrive": [at.x, 0, at.z], "heading": face}
	key = to
	pos = at
	save()
	get_tree().reload_current_scene()

# --- building ---------------------------------------------------------------------------------------------------------

func _build() -> void:
	env = WorldEnvironment.new()
	var e := Environment.new()
	e.background_mode = Environment.BG_SKY
	var sky := Sky.new()
	var psm := ProceduralSkyMaterial.new()
	psm.sky_top_color = Color(0.28, 0.6, 0.95)
	psm.sky_horizon_color = Color(0.72, 0.88, 0.98)
	psm.ground_horizon_color = Color(0.72, 0.88, 0.98)
	psm.ground_bottom_color = Color(0.3, 0.55, 0.8)
	psm.sun_angle_max = 0.0
	sky.sky_material = psm
	e.sky = sky
	e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	e.ambient_light_color = Color.BLACK
	e.ambient_light_energy = 0.0
	e.reflected_light_source = Environment.REFLECTION_SOURCE_DISABLED
	e.tonemap_mode = Environment.TONE_MAPPER_LINEAR
	e.fog_enabled = true
	e.fog_light_color = Color(0.75, 0.88, 0.98)
	e.fog_density = 0.004
	e.fog_sky_affect = 0.0
	env.environment = e
	add_child(env)
	sun = DirectionalLight3D.new()
	if map.get("interior", false):
		e.background_mode = Environment.BG_COLOR
		e.background_color = Color.BLACK
		e.fog_enabled = false
	var L: Dictionary = map.get("light", {}).get("EnvDirLight1", {})
	var d: Array = L.get("dir", [0.537, -0.769, -0.348])
	var dir := Vector3(d[0], d[1], d[2]).normalized()
	sun.transform = Transform3D(Basis.looking_at(dir, Vector3.UP if absf(dir.y) < 0.99 else Vector3.FORWARD), Vector3.ZERO)
	sun.light_energy = 1.0
	sun.shadow_enabled = true
	sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS
	sun.directional_shadow_max_distance = 45.0
	sun.shadow_blur = 1.5
	add_child(sun)
	var mats: Dictionary = map.get("materials", {})
	for pc in map.get("pieces", []):
		_add_model(String(pc.file), mats)
	for dr in map.get("doors", []):
		if dr.has("model"):
			_add_model(String(dr.model), mats)
	for dc in map.get("decor", []):
		_add_model(String(dc.file), mats)
	_load_walk()
	player = Node3D.new()
	add_child(player)
	var m := A.glb("chara/%s.glb" % ("lge_heroine" if gender == "girl" else "lge_hero"))
	if m:
		player.add_child(m)
		for mi in m.find_children("*", "MeshInstance3D", true, false):
			var mesh: Mesh = (mi as MeshInstance3D).mesh
			for i in mesh.get_surface_count():
				mesh.surface_set_material(i, PkMaterial.chara(mesh.surface_get_material(i) as BaseMaterial3D, A))
		var aps := m.find_children("*", "AnimationPlayer", true, false)
		if aps.size() > 0:
			anim = aps[0]
			for n in ["idle", "walk", "run"]:
				if anim.has_animation(n):
					anim.get_animation(n).loop_mode = Animation.LOOP_LINEAR
			_play("idle")
	cam = Camera3D.new()
	cam.fov = CAM_FOV
	cam.near = 0.3
	cam.far = 400.0
	add_child(cam)
	cam.make_current()
	set_evening(evening)

func set_evening(on: bool) -> void:
	evening = on
	for sm in _mats.values():
		if sm:
			(sm as ShaderMaterial).set_shader_parameter("time_of_day", 0.25 if on else 1.0)
	if env:
		var psm := env.environment.sky.sky_material as ProceduralSkyMaterial
		psm.sky_top_color = Color(0.35, 0.42, 0.75) if on else Color(0.28, 0.6, 0.95)
		psm.sky_horizon_color = Color(1.0, 0.7, 0.5) if on else Color(0.72, 0.88, 0.98)
		psm.ground_horizon_color = psm.sky_horizon_color
		env.environment.fog_light_color = Color(0.95, 0.72, 0.6) if on else Color(0.75, 0.88, 0.98)
	if sun:
		sun.light_energy = 0.85 if on else 1.0

func _material(name: String, mats: Dictionary) -> ShaderMaterial:
	if not _mats.has(name):
		_mats[name] = PkMaterial.build(mats.get(name, {}), A) if mats.has(name) else null
	return _mats[name]

func _add_model(rel: String, mats: Dictionary) -> void:
	var n := A.glb(rel)
	if n == null:
		push_warning("PkField: missing " + rel)
		return
	add_child(n)
	for mi in n.find_children("*", "MeshInstance3D", true, false):
		var inst := mi as MeshInstance3D
		var mesh: Mesh = inst.mesh
		var shadow_only := true
		for i in mesh.get_surface_count():
			var nm := String(mesh.surface_get_material(i).resource_name) if mesh.surface_get_material(i) else inst.name
			var info: Dictionary = mats.get(nm, {})
			if String(info.get("shader", "")) == "FieldShadowOnlyShader":
				mesh.surface_set_material(i, StandardMaterial3D.new())
				continue
			shadow_only = false
			var sm := _material(nm, mats)
			if sm == null:
				var fallback := StandardMaterial3D.new()
				fallback.albedo_color = Color(1, 0, 1)
				mesh.surface_set_material(i, fallback)
			else:
				mesh.surface_set_material(i, sm)
		if shadow_only:
			inst.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY

func _load_walk() -> void:
	var w: Dictionary = map.get("walk", {})
	if w.is_empty():
		return
	_wo = Vector2(w.origin[0], w.origin[1])
	_wcell = float(w.cell)
	_ww = int(w.w)
	_wh = int(w.h)
	_walk = Marshalls.base64_to_raw(String(w.walk)).decompress(_ww * _wh, FileAccess.COMPRESSION_DEFLATE)
	var hb := Marshalls.base64_to_raw(String(w.height)).decompress(_ww * _wh * 2, FileAccess.COMPRESSION_DEFLATE)
	_height = PackedFloat32Array()
	_height.resize(_ww * _wh)
	for k in _ww * _wh:
		_height[k] = hb.decode_half(k * 2)

# --- collision ----------------------------------------------------------------------------------------------------------

func _cell(x: float, z: float) -> int:
	var i := int(floor((x - _wo.x) / _wcell))
	var j := int(floor((z - _wo.y) / _wcell))
	if i < 0 or j < 0 or i >= _ww or j >= _wh:
		return -1
	return j * _ww + i

func walkable(x: float, z: float) -> bool:
	var c := _cell(x, z)
	return c >= 0 and _walk.size() > c and _walk[c] == 1

func height_at(x: float, z: float) -> float:
	var c := _cell(x, z)
	return _height[c] if c >= 0 and c < _height.size() else 0.0

# --- per frame ----------------------------------------------------------------------------------------------------------

func _play(n: String, speed := 1.0) -> void:
	if anim == null or not anim.has_animation(n):
		return
	if _state != n:
		anim.play(n, 0.15)
		_state = n
	anim.speed_scale = speed

func _physics_process(dt: float) -> void:
	if not _ready_done:
		return
	var v := TouchControls.vector()
	var moving := v.length() > 0.1
	if moving:
		var run := TouchControls.running()
		# screen up = north (-z): the camera never turns
		var dir := Vector3(v.x, 0, v.y).normalized()
		var sp := (RUN_SPEED if run else WALK_SPEED) * minf(v.length() * 1.25, 1.0)
		var step := dir * sp * dt
		var nx := pos + Vector3(step.x, 0, 0)
		if walkable(nx.x, nx.z):
			pos.x = nx.x
		var nz := pos + Vector3(0, 0, step.z)
		if walkable(nz.x, nz.z):
			pos.z = nz.z
		heading = lerp_angle(heading, atan2(dir.x, dir.z), minf(1.0, dt * 14.0))
		_play("run" if run else "walk", sp / (RUN_SPEED if run else WALK_SPEED))
		_check_doors(dir)
	else:
		_play("idle")
	pos.y = lerpf(pos.y, height_at(pos.x, pos.z), minf(1.0, dt * 12.0))
	player.position = pos
	player.rotation.y = heading
	_place_camera(false, dt)
	_save_t += dt
	if _save_t > 3.0:
		_save_t = 0.0
		save()

func _place_camera(snap: bool, dt := 0.0) -> void:
	var target := pos + Vector3(0, CAM_LOOK_UP, 0)
	var inside: bool = map.get("interior", false)
	var p := deg_to_rad(CAM_PITCH_IN if inside else CAM_PITCH)
	var want := target + Vector3(0, sin(p), cos(p)) * (CAM_DIST_IN if inside else CAM_DIST)
	cam.position = want if snap else cam.position.lerp(want, minf(1.0, dt * 8.0))
	cam.look_at(cam.position - Vector3(0, sin(p), cos(p)), Vector3.UP)

func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_CLOSE_REQUEST or what == NOTIFICATION_APPLICATION_PAUSED:
		if _ready_done:
			save()
