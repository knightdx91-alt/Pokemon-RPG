extends Node3D
## The "Pokémon" app's overworld: ONE Kanto (owner, 11 Dec 2026: open world like The Wayfarer's Road, no screens between
## towns and routes) made of Let's Go's own map pieces, each a chunk (tools/lge_field.py: world/<chunk>/ground.glb + doors
## + decor + chunk.json with its materials and walk grid), placed by game/data/kanto_layout.json, streamed in around the
## player. Let's Go's look through shaders/lge_field.gdshader (scripts/pk_material.gd), the Let's Go hero / heroine with
## their own motions, walking on Let's Go's own floor / wall collision, a fixed-angle camera like Let's Go's overworld.
## Buildings are rooms (<room>/map.json), entered by walking into their doors. Step 1 = Pallet Town + Route 1.

const SAVE := "user://pk_save.json"
const WALK_SPEED := 2.4        # m/s
const RUN_SPEED := 5.2
## The camera: Let's Go's own field camera numbers aren't in the data we have (they're in its program, which isn't in the
## private backup), so these are FITTED to a real Let's Go Pallet Town screenshot (Serebii's): a fixed angle looking down
## on the player, no turning.
const CAM_PITCH := 40.0        # degrees below the horizon
const CAM_DIST := 8.0          # metres from the look-at point
const CAM_FOV := 34.0
const CAM_LOOK_UP := 0.9       # the camera looks at this height over the feet
const CAM_PITCH_IN := 54.0     # rooms: steeper and closer
const CAM_DIST_IN := 7.5
const LOAD_R := 70.0           # chunks whose model bounds come this close get loaded
const DROP_R := 110.0          # and dropped beyond this

static var start := {}         # {gender, map ("world" or a room), pos [x, y, z] | arrive [x, y, z], heading}
const ROOMS := ["t001r01", "t001r02", "t001r03"]

var A: PkAssets
var index := {}                # world/index.json
var map := {}                  # in a room: its map.json
var key := "world"             # "world" or the room's id
var chunks := {}               # id -> {node, data, walk, height, wo, cell, w, h}
var _loading := {}
var _arrived := Vector3.INF     # where a door put us: doors wait until we step 0.6 m away
var _fading := false
var _fade: ColorRect
var player: Node3D
var anim: AnimationPlayer
var cam: Camera3D
var sun: DirectionalLight3D
var env: WorldEnvironment
var pos := Vector3.ZERO
var heading := 0.0
var _label: Label
var _ready_done := false
var _state := ""
var _save_t := 0.0
var _stream_t := 0.0
var _mats := {}
var gender := "boy"
var evening := false

func _ready() -> void:
	A = PkAssets.new()
	add_child(A)
	var cl := CanvasLayer.new()
	add_child(cl)
	_fade = ColorRect.new()
	_fade.color = Color.BLACK
	_fade.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_fade.set_anchors_preset(Control.PRESET_FULL_RECT)
	cl.add_child(_fade)
	_label = Label.new()
	_label.add_theme_font_size_override("font_size", 28)
	_label.position = Vector2(24, 24)
	_label.text = "Loading…"
	cl.add_child(_label)
	var s: Dictionary = start
	if s.is_empty():
		s = _load_save()
	gender = String(s.get("gender", "boy"))
	key = String(s.get("map", "world"))
	if key != "world" and not ROOMS.has(key):
		key = "world"
	A.progress.connect(func(d, t): _label.text = ("Downloading Kanto… %d / %d" % [d, t]) if t > 0 and d < t else "")
	if not await A.load_manifest():
		_label.text = "Couldn't reach the game's files. Connect to the internet and try again."
		return
	await A.fetch(["world/index.json", "tex/", "chara/"] + ROOMS.map(func(r): return r + "/"))
	var j = JSON.parse_string(FileAccess.get_file_as_string(A.path("world/index.json")))
	if typeof(j) != TYPE_DICTIONARY:
		_label.text = "The world didn't load."
		return
	index = j
	if key != "world":
		var m = JSON.parse_string(FileAccess.get_file_as_string(A.path(key + "/map.json")))
		map = m if typeof(m) == TYPE_DICTIONARY else {}
	var p: Array = s.get("pos", [])
	pos = Vector3(p[0], p[1], p[2]) if p.size() == 3 else _spawn()
	if key != "world" and p.size() != 3:
		pos = _room_arrival(key)
		heading = PI
	if s.has("arrive"):
		var a: Array = s.arrive
		pos = Vector3(a[0], 0, a[2])
		_arrived = pos
		heading = float(s.get("heading", 0.0))
	_build()
	if key == "world":
		await _stream(true)
	else:
		_add_chunk(key, map)
	pos.y = height_at(pos.x, pos.z)
	_place_camera(true)
	start = {}
	_label.text = ""
	TouchControls.enabled = true
	_ready_done = true
	var tw := create_tween()
	tw.tween_property(_fade, "color:a", 0.0, 0.3)

func _spawn() -> Vector3:
	var sp: Array = index.get("spawn", [16, 0, 7])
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

# --- building ---------------------------------------------------------------------------------------------------------

func _build() -> void:
	var inside := key != "world"
	env = WorldEnvironment.new()
	var e := Environment.new()
	if inside:
		e.background_mode = Environment.BG_COLOR
		e.background_color = Color.BLACK
	else:
		e.background_mode = Environment.BG_SKY
		var sky := Sky.new()
		sky.sky_material = ProceduralSkyMaterial.new()
		e.sky = sky
		e.fog_enabled = true
		e.fog_density = 0.0015
		e.fog_sky_affect = 0.0
	e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	e.ambient_light_color = Color.BLACK
	e.ambient_light_energy = 0.0
	e.reflected_light_source = Environment.REFLECTION_SOURCE_DISABLED
	e.tonemap_mode = Environment.TONE_MAPPER_LINEAR
	env.environment = e
	add_child(env)
	sun = DirectionalLight3D.new()
	var lights: Dictionary = (map if inside else index).get("light", {})
	var d: Array = lights.get("EnvDirLight1", {}).get("dir", [0.537, -0.769, -0.348])
	var dir := Vector3(d[0], d[1], d[2]).normalized()
	sun.transform = Transform3D(Basis.looking_at(dir, Vector3.UP if absf(dir.y) < 0.99 else Vector3.FORWARD), Vector3.ZERO)
	sun.shadow_enabled = true
	sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS
	sun.directional_shadow_max_distance = 40.0
	sun.shadow_blur = 1.5
	add_child(sun)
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
			(sm as ShaderMaterial).set_shader_parameter("time_of_day", 0.0 if on else 1.0)
	if env and env.environment.sky:
		var psm := env.environment.sky.sky_material as ProceduralSkyMaterial
		psm.sky_top_color = Color(0.35, 0.42, 0.75) if on else Color(0.22, 0.55, 0.95)
		psm.sky_horizon_color = Color(1.0, 0.7, 0.5) if on else Color(0.7, 0.88, 1.0)
		psm.ground_horizon_color = psm.sky_horizon_color
		psm.ground_bottom_color = Color(0.25, 0.5, 0.8)
		psm.sun_angle_max = 0.0
		env.environment.fog_light_color = Color(0.95, 0.72, 0.6) if on else Color(0.74, 0.88, 1.0)
	if sun:
		sun.light_energy = 0.8 if on else 1.0

# --- chunks ---------------------------------------------------------------------------------------------------------------

func _near(b: Array, r: float) -> bool:
	return pos.x > b[0] - r and pos.x < b[2] + r and pos.z > b[1] - r and pos.z < b[3] + r

## Load the chunks near the player and drop far ones. `wait` = await every needed chunk (the first picture).
func _stream(wait := false) -> void:
	var cs: Dictionary = index.get("chunks", {})
	for id in cs:
		var b: Array = cs[id].bounds
		if chunks.has(id):
			if not _near(b, DROP_R):
				(chunks[id].node as Node).queue_free()
				chunks.erase(id)
			continue
		if _near(b, LOAD_R) and not _loading.has(id):
			if wait:
				await _load_chunk(id)
			else:
				_load_chunk(id)

func _load_chunk(id: String) -> void:
	_loading[id] = true
	await A.fetch(["world/%s/" % id])
	if _ready_done:
		_label.text = ""
	var j = JSON.parse_string(FileAccess.get_file_as_string(A.path("world/%s/chunk.json" % id)))
	_loading.erase(id)
	if typeof(j) != TYPE_DICTIONARY or chunks.has(id):
		return
	_add_chunk(id, j)

func _add_chunk(id: String, data: Dictionary) -> void:
	var node := Node3D.new()
	node.name = id
	add_child(node)
	var mats: Dictionary = data.get("materials", {})
	for pc in data.get("pieces", []):
		_add_model(node, String(pc.file), mats, id)
	for dr in data.get("doors", []):
		if dr.has("model"):
			_add_model(node, String(dr.model), mats, id)
	for dc in data.get("decor", []):
		_add_model(node, String(dc.file), mats, id)
	var grass: Dictionary = data.get("grass", {})
	for rel in grass:
		_add_grass(node, String(rel), grass[rel], mats, id)
	var c := {"node": node, "data": data}
	var w: Dictionary = data.get("walk", {}) if data.get("walk") != null else {}
	if not w.is_empty():
		c.wo = Vector2(w.origin[0], w.origin[1])
		c.cell = float(w.cell)
		c.w = int(w.w)
		c.h = int(w.h)
		c.walk = Marshalls.base64_to_raw(String(w.walk)).decompress(c.w * c.h, FileAccess.COMPRESSION_DEFLATE)
		var hb := Marshalls.base64_to_raw(String(w.height)).decompress(c.w * c.h * 2, FileAccess.COMPRESSION_DEFLATE)
		c.hb = hb
	chunks[id] = c

func _material(scope: String, name: String, mats: Dictionary) -> ShaderMaterial:
	var k := scope + "|" + name
	if not _mats.has(k):
		_mats[k] = PkMaterial.build(mats.get(name, {}), A) if mats.has(name) else null
		if _mats[k]:
			(_mats[k] as ShaderMaterial).set_shader_parameter("time_of_day", 0.0 if evening else 1.0)
	return _mats[k]

func _add_model(parent: Node3D, rel: String, mats: Dictionary, scope: String) -> void:
	var n := A.glb(rel)
	if n == null:
		push_warning("PkField: missing " + rel)
		return
	parent.add_child(n)
	for mi in n.find_children("*", "MeshInstance3D", true, false):
		var inst := mi as MeshInstance3D
		var mesh: Mesh = inst.mesh
		var shadow_only := true
		for i in mesh.get_surface_count():
			var nm := String(mesh.surface_get_material(i).resource_name) if mesh.surface_get_material(i) else String(inst.name)
			var info: Dictionary = mats.get(nm, {})
			if String(info.get("shader", "")) == "FieldShadowOnlyShader":
				mesh.surface_set_material(i, StandardMaterial3D.new())
				continue
			shadow_only = false
			var sm := _material(scope, nm, mats)
			if sm == null:
				var fallback := StandardMaterial3D.new()
				fallback.albedo_color = Color(1, 0, 1)
				mesh.surface_set_material(i, fallback)
			else:
				mesh.surface_set_material(i, sm)
		if shadow_only:
			inst.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY

## Tall grass: Let's Go grows one clump in each 1 m square of an encounter area (tools/lge_field.py "grass").
func _add_grass(parent: Node3D, rel: String, cells: Array, mats: Dictionary, scope: String) -> void:
	var n := A.glb(rel)
	if n == null:
		return
	for mi in n.find_children("*", "MeshInstance3D", true, false):
		var mesh: Mesh = (mi as MeshInstance3D).mesh
		for i in mesh.get_surface_count():
			var nm := String(mesh.surface_get_material(i).resource_name) if mesh.surface_get_material(i) else ""
			var sm := _material(scope, nm, mats)
			if sm:
				mesh.surface_set_material(i, sm)
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.mesh = mesh
		mm.instance_count = cells.size()
		for k in cells.size():
			var p: Array = cells[k]
			mm.set_instance_transform(k, Transform3D(Basis(), Vector3(p[0], p[1], p[2])))
		var inst := MultiMeshInstance3D.new()
		inst.multimesh = mm
		inst.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		parent.add_child(inst)
	n.free()

# --- collision: a point is walkable when some loaded chunk's grid says so -----------------------------------------------

func _cell(c: Dictionary, x: float, z: float) -> int:
	if not c.has("walk"):
		return -1
	var i := int(floor((x - c.wo.x) / c.cell))
	var j := int(floor((z - c.wo.y) / c.cell))
	if i < 0 or j < 0 or i >= c.w or j >= c.h:
		return -1
	return j * c.w + i

func walkable(x: float, z: float) -> bool:
	for id in chunks:
		var c: Dictionary = chunks[id]
		var k := _cell(c, x, z)
		if k >= 0 and (c.walk as PackedByteArray)[k] == 1:
			return true
	return false

func height_at(x: float, z: float) -> float:
	for id in chunks:
		var c: Dictionary = chunks[id]
		var k := _cell(c, x, z)
		if k >= 0 and (c.walk as PackedByteArray)[k] == 1:
			return (c.hb as PackedByteArray).decode_half(k * 2)
	return pos.y

# --- doors (placement.gfpak: a town door's dest = the building; inside, "area.." = out, the building's own id = the
# stairs to its other floor) --------------------------------------------------------------------------------------------

func _doors() -> Array:
	if key != "world":
		return map.get("doors", [])
	var out := []
	for id in chunks:
		out.append_array((chunks[id].data as Dictionary).get("doors", []))
	return out

func _check_doors(moving: Vector3) -> void:
	if _fading:
		return
	if _arrived != Vector3.INF:
		if Vector2(pos.x - _arrived.x, pos.z - _arrived.z).length() > 0.6:
			_arrived = Vector3.INF
		return
	for d in _doors():
		var dp := Vector3(d.pos[0], 0, d.pos[2])
		if Vector2(dp.x - pos.x, dp.z - pos.z).length() > 1.1:
			continue
		var dest := String(d.get("dest", ""))
		if dest == "":
			continue
		if key == "world":
			if moving.z < -0.3 and ROOMS.has(dest):     # walking north into the door
				_go(dest, _room_arrival(dest), PI)
				return
		elif dest.begins_with("area"):
			if moving.z > 0.3:                          # out through the mat
				_go("world", _town_arrival(key), 0.0)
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
				return Vector3(d.pos[0], 0, d.pos[2] - 1.3)
	return Vector3.ZERO

func _town_arrival(room: String) -> Vector3:
	for id in index.get("chunks", {}):
		if (index.chunks[id].get("doors", []) as Array).has(room):
			var j = JSON.parse_string(FileAccess.get_file_as_string(A.path("world/%s/chunk.json" % id)))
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
	if v.length() > 0.1 and not _fading:
		var run := TouchControls.running()
		var dir := Vector3(v.x, 0, v.y).normalized()     # screen up = north (-z): the camera never turns
		var sp := (RUN_SPEED if run else WALK_SPEED) * minf(v.length() * 1.25, 1.0)
		var step := dir * sp * dt
		if walkable(pos.x + step.x, pos.z):
			pos.x += step.x
		if walkable(pos.x, pos.z + step.z):
			pos.z += step.z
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
	_stream_t += dt
	if key == "world" and _stream_t > 0.5:
		_stream_t = 0.0
		_stream()

func _place_camera(snap: bool, dt := 0.0) -> void:
	var target := pos + Vector3(0, CAM_LOOK_UP, 0)
	var inside := key != "world"
	var p := deg_to_rad(CAM_PITCH_IN if inside else CAM_PITCH)
	var back := Vector3(0, sin(p), cos(p))
	var want := target + back * (CAM_DIST_IN if inside else CAM_DIST)
	cam.position = want if snap else cam.position.lerp(want, minf(1.0, dt * 8.0))
	cam.look_at(cam.position - back, Vector3.UP)

func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_CLOSE_REQUEST or what == NOTIFICATION_APPLICATION_PAUSED:
		if _ready_done:
			save()
