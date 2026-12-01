extends Control
## The overworld, Platinum-style (first map: Twinleaf Town). Data from tools/compose_field.py
## (assets/field/<map>/map.json + land / prop glbs; assets/field/player/{boy,girl}.png).
##
## Rendering: the 3D world is drawn into a SubViewport 192 pixels tall (the DS's height; the width follows the
## window, so a wide screen shows more to the sides like Brilliant Diamond), shown nearest-neighbour, so map
## textures and sprites keep Platinum's pixels. Camera = field_camera.c CAMERA_TYPE_DEFAULT: 666.92 units from the
## target, pitched 59.05 degrees down, vertical FOV 2 x 8.09 degrees (NitroSDK takes the half angle), near 150,
## far 900, following the player (FIELD_CAMERA_DELAY: the target lags 6 frames behind).
##
## The player is a 32x32 billboard (GENERIC_32x32) standing on the ground; frames from pl_boy01c / pl_girl01c:
## walk N, S, W, E then run N, S, W, E, 4 each (stand, step, stand, step). Movement follows the touch rules
## (GAME_PLAN "Touch controls"): free 360-degree movement, full push = 1 tile / 16 frames, past 85% = running;
## collision against the 32x32 terrain attributes (bit 15 = blocked), sliding along walls; height from the BDHC
## plates (the one closest to the current height wins).

const TILE := 16.0
const HALF := 256.0            # a cell is 512 units; its origin is the centre
const CAM_DIST := 666.922119140625
const CAM_PITCH := 59.051513671875
const CAM_FOV := 8.0914306640625 * 2.0
const CAM_DELAY := 6
const VIEW_H := 192
const WALK := 1.0              # units per frame (60 fps): one tile per 16 frames
const RUN_AT := 0.85
const RADIUS := 5.0            # feet half-width for collision

static var next_map := "sinnoh"
static var next_warp := ""         # the warp to arrive at (set by a door) and the map it belongs to
static var next_warp_map := ""
const MAPS := [["sinnoh", "Sinnoh (whole region)"], ["twinleaf_town", "Twinleaf Town"], ["new_bark", "New Bark Town"], ["pallet_town", "Pallet Town"], ["littleroot", "Littleroot Town"], ["nuvema_town", "Nuvema Town"], ["vaniville_town", "Vaniville Town"], ["iki_town", "Iki Town"]]   # Menu -> pick a town (pipeline preview)
var map_name := "twinleaf_town"
var gender := "boy"
var _map: Dictionary
var _cells: Array = []         # [{col, row, attrs, plates, origin: Vector3}]
var _viewport: SubViewport
var _view: TextureRect
var _world: Node3D
var _camera: Camera3D
var _player: Sprite3D
var _shadow: Node3D
var pos := Vector3.ZERO        # the player's feet, world units
var facing := 1                # 0 N, 1 S, 2 W, 3 E
var _anim := 0.0
var _history: Array[Vector3] = []
var _msg: MessageBox
var _menu_box: Control
var _choice: ChoiceBox

## Menu: for now, a list of the towns built so far (each region's starting town proves its map pipeline).
func _open_menu() -> void:
	if _msg.visible or _choice.visible:
		return
	var items := PackedStringArray()
	for m in MAPS:
		items.append(m[1])
	items.append("Cancel")
	_choice.bottom = 186
	_choice.open(items, 0, 0, 0, 0, true)

func _on_menu(i: int) -> void:
	if i >= 0 and i < MAPS.size() and MAPS[i][0] != map_name:
		next_map = MAPS[i][0]
		get_tree().reload_current_scene()

func _input(e: InputEvent) -> void:
	if not _choice or not _choice.visible:
		return
	var tap: bool = (e is InputEventScreenTouch and e.pressed) or (e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT and not DisplayServer.is_touchscreen_available())
	if tap:
		_choice.tap((e.position - _menu_box.position) / _menu_box.scale.x)
		get_viewport().set_input_as_handled()

func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	set_anchors_preset(Control.PRESET_FULL_RECT)
	if FileAccess.file_exists("user://intro.json"):
		var j = JSON.parse_string(FileAccess.get_file_as_string("user://intro.json"))
		if j is Dictionary:
			gender = String(j.get("gender", "boy"))
	_viewport = SubViewport.new()
	_viewport.size = Vector2i(256, VIEW_H)
	_viewport.own_world_3d = true
	_viewport.msaa_3d = Viewport.MSAA_DISABLED
	_viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	add_child(_viewport)
	_view = TextureRect.new()
	_view.texture = _viewport.get_texture()
	_view.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	_view.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_view.stretch_mode = TextureRect.STRETCH_SCALE
	_view.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_view)
	_world = Node3D.new()
	_viewport.add_child(_world)
	var env := WorldEnvironment.new()
	env.environment = Environment.new()
	env.environment.background_mode = Environment.BG_COLOR
	env.environment.background_color = Color.BLACK
	_world.add_child(env)
	_camera = Camera3D.new()
	_camera.fov = CAM_FOV
	_camera.near = 150.0
	_camera.far = 900.0
	_world.add_child(_camera)
	map_name = next_map
	_load_map(map_name)
	_apply_map_camera()
	_player = Sprite3D.new()
	_player.texture = load("res://assets/field/player/%s.png" % gender)
	_player.region_enabled = true
	_player.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	_player.texture_filter = BaseMaterial3D.TEXTURE_FILTER_NEAREST
	_player.alpha_cut = SpriteBase3D.ALPHA_CUT_DISCARD
	_player.shaded = false
	_player.pixel_size = 1.0
	_world.add_child(_player)
	# Platinum's shadow under the player: field_effects/shadow.nsbmd ("kage", a 16x16 quad at y 3, alpha 19/31),
	# drawn at the object's position + (-0.5, -4, +1) with the sprite billboard at + (0, 0, 6) (ov5_021F134C.c,
	# ov5_021ECE40.c). Our billboard stands at the feet and leans toward the camera, so at the DS offsets the sprite hides
	# the shadow; it sits 2 units above the ground and 5 in front of the feet instead (placed by eye), drawn after
	# every map layer.
	_shadow = (load("res://assets/field/player/kage.glb") as PackedScene).instantiate()
	for mi in _shadow.find_children("*", "MeshInstance3D", true, false):
		var m := (mi as MeshInstance3D).mesh.surface_get_material(0) as BaseMaterial3D
		if m:
			m = m.duplicate()
			m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_NEAREST
			m.render_priority = 120
			(mi as MeshInstance3D).set_surface_override_material(0, m)
	_world.add_child(_shadow)
	_spawn()
	var ui := CanvasLayer.new()
	ui.layer = 40
	add_child(ui)
	_msg = MessageBox.new()
	ui.add_child(_msg)
	_msg.finished.connect(func(): _msg.close())
	TouchControls.enabled = true
	TouchControls.back_pressed.connect(func(): if _msg.visible: _msg.close())
	TouchControls.menu_pressed.connect(_open_menu)
	_menu_box = Control.new()
	_menu_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	ui.add_child(_menu_box)
	_choice = ChoiceBox.new()
	_menu_box.add_child(_choice)
	_choice.chosen.connect(_on_menu)
	get_viewport().size_changed.connect(_layout)
	_layout()
	_update_sprite(false)
	for i in CAM_DELAY + 1:
		_history.append(pos)
	_update_camera()

func _exit_tree() -> void:
	TouchControls.enabled = false

func _layout() -> void:
	var vs := get_viewport_rect().size
	var w := maxi(256, int(round(VIEW_H * vs.x / vs.y)))
	if vs.x / vs.y < 4.0 / 3.0:
		w = 256                       # tall screens: keep the DS's width of view, letterboxed top and bottom
	_viewport.size = Vector2i(w, VIEW_H)
	var sc := minf(vs.x / w, vs.y / VIEW_H)
	_view.size = Vector2(w, VIEW_H) * sc
	_view.position = ((vs - _view.size) / 2.0).floor()
	var ms := vs.x / 256.0
	_msg.scale = Vector2(ms, ms)
	_msg.position = Vector2(0, vs.y - 48.0 * ms - vs.y * 0.03)
	if _menu_box:
		var cs := minf(vs.x / 256.0, vs.y / 192.0)
		_menu_box.scale = Vector2(cs, cs)
		_menu_box.position = Vector2(vs.x - 256.0 * cs, 0)

# --- the map -------------------------------------------------------------------------------------------------

func _load_map(name: String) -> void:
	var dir := "res://assets/field/%s/" % name
	_map = JSON.parse_string(FileAccess.get_file_as_string(dir + "map.json"))
	if _map.get("game", "") in ["oras", "um"]:
		_load_oras(dir)
		return
	# Black / White (tools/bw_field.py): blocked tiles from the land grid like Platinum, but no BDHC plates: the
	# height comes from the land model itself (a ray down).
	_ray_height = _map.get("height", "") == "ray"
	var c0: Dictionary = _map.cells[0]
	for c in _map.cells:
		var origin := Vector3((c.col - c0.col) * 2.0 * HALF, float(c.get("y", 0.0)), (c.row - c0.row) * 2.0 * HALF)
		_cells.append({"col": c.col, "row": c.row, "attrs": c.attrs, "plates": c.plates, "origin": origin})
		var land: Node3D = (load(dir + c.model + ".glb") as PackedScene).instantiate()
		land.position = origin
		_world.add_child(land)
		if _ray_height:
			for mi in land.find_children("*", "MeshInstance3D", true, false):
				(mi as MeshInstance3D).create_trimesh_collision()
		for p in c.props:
			var node: Node3D = (load(dir + String(p.get("glb", "prop_%d" % int(p.id))) + ".glb") as PackedScene).instantiate()
			node.position = origin + Vector3(p.pos[0], p.pos[1], p.pos[2])
			node.rotation_degrees = Vector3(p.rot[0], p.rot[1], p.rot[2])
			node.scale = Vector3(p.scale[0], p.scale[1], p.scale[2])
			_world.add_child(node)
	_fix_materials(_world)

## Omega Ruby maps (tools/oras_map.py): one glb + land.json with each material's 3DS shading (PicaMaterial, the
## same generator the Ultra Moon Pokémon use), scaled to Platinum's 16-unit tiles (ORAS tiles are 18). Collision for
## now comes from the geometry (the map's own 'coll' polygons aren't decoded yet): opaque meshes get trimesh bodies,
## a ray down finds the ground, and a surface much higher than the feet (walls, roofs, trees) blocks.
var _oras := false
var _oras_scale := 1.0
var _need_spawn_height := false
var _ray_height := false
const STEP := 10.0

func _load_oras(dir: String) -> void:
	_oras = true
	_oras_scale = float(_map.get("scale", 1.0))
	var root := Node3D.new()
	root.scale = Vector3.ONE * _oras_scale
	_world.add_child(root)
	# Omega Ruby / X: one land.glb + land.json; Ultra Moon (tools/um_map.py): several glbs, each with its sidecar
	var parts: Array = []
	if _map.has("glbs"):
		for g in _map.glbs:
			parts.append([g + ".glb", g + ".json"])
	else:
		parts.append([String(_map.glb), "land.json"])
	for part in parts:
		_load_oras_part(root, dir, part[0], part[1])
	var sp: Array = _map.get("spawn", [0, 0])
	pos = Vector3(sp[0], 200.0, sp[1]) * Vector3(_oras_scale, 1, _oras_scale)
	_need_spawn_height = true

func _load_oras_part(root: Node3D, dir: String, glb: String, side_file: String) -> void:
	var land: Node3D = (load(dir + glb) as PackedScene).instantiate()
	root.add_child(land)
	var side: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(dir + side_file))
	var pica: Dictionary = side.get("pica", {})
	var luts: Dictionary = side.get("luts", {})
	for mi in land.find_children("*", "MeshInstance3D", true, false):
		var m := mi as MeshInstance3D
		var solid := true
		for s in m.mesh.get_surface_count():
			var mat := m.mesh.surface_get_material(s)
			var key: String = mat.resource_name if mat else ""
			if pica.has(key):
				m.set_surface_override_material(s, PicaMaterial.build(pica[key], luts, [], dir))
				if pica[key].get("blend", false):
					solid = false
		if solid:
			m.create_trimesh_collision()

func _ray_ground(p: Vector3, from_y: float) -> Variant:
	var q := PhysicsRayQueryParameters3D.create(Vector3(p.x, from_y, p.z), Vector3(p.x, -500.0, p.z))
	var hit := _world.get_world_3d().direct_space_state.intersect_ray(q)
	return null if hit.is_empty() else float(hit.position.y)

## apicula's materials: nearest filtering and alpha scissor, like the DS.
func _fix_materials(n: Node) -> void:
	for mi in n.find_children("*", "MeshInstance3D", true, false):
		var m := mi as MeshInstance3D
		for s in m.mesh.get_surface_count():
			var mat := m.mesh.surface_get_material(s) as BaseMaterial3D
			if mat:
				mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_NEAREST

func _cell_at(p: Vector3) -> Dictionary:
	for c in _cells:
		var l: Vector3 = p - c.origin
		if l.x >= -HALF and l.x < HALF and l.z >= -HALF and l.z < HALF:
			return c
	return {}

func blocked(p: Vector3) -> bool:
	if _oras:
		var g = _ray_ground(p, pos.y + 400.0)
		return g == null or absf(float(g) - pos.y) > STEP
	var c := _cell_at(p)
	if c.is_empty():
		return true
	var l: Vector3 = p - c.origin
	var tx := int(floor((l.x + HALF) / TILE))
	var tz := int(floor((l.z + HALF) / TILE))
	if (int(c.attrs[tz * 32 + tx]) & 0x8000) != 0:
		return true
	if _ray_height:            # no plates: also stop at a drop or a wall the grid doesn't mark (shore, ledges)
		var g = _ray_ground(p, pos.y + STEP)
		return g == null or absf(float(g) - pos.y) > STEP
	return false

## BDHC: every plate holding the point gives a height; the one closest to `near` wins.
func height_at(p: Vector3, near: float) -> float:
	if _oras or _ray_height:
		var g = _ray_ground(p, near + STEP)
		return near if g == null else float(g)
	var c := _cell_at(p)
	if c.is_empty():
		return near
	var l: Vector3 = p - c.origin
	var best := near
	var found := false
	near -= c.origin.y          # plates are in the cell's own heights; the cell sits at its matrix altitude
	best -= c.origin.y
	for pl in c.plates:
		if l.x >= pl[0] and l.x <= pl[2] and l.z >= pl[1] and l.z <= pl[3]:
			var y: float = -(pl[4] * l.x + pl[6] * l.z + pl[7]) / pl[5]
			if not found or absf(y - near) < absf(best - near):
				best = y
				found = true
	return best + c.origin.y

func _spawn() -> void:
	var arrive := next_warp
	next_warp = ""
	if arrive != "" and _spawn_at_warp(arrive):
		return
	if _oras:
		return
	if _map.get("spawn") != null:
		pos = Vector3(_map.spawn[0], 30.0, _map.spawn[1])
		_need_spawn_height = true
		return
	# outside the player's house door for now (the morning in the room comes next)
	for w in _map.warps:
		if String(w.id).ends_with("PLAYER_HOUSE_1F") or String(w.id).ends_with("REDS_HOUSE_1F"):
			var c: Dictionary = _cells[0]
			var tx := int(w.x) - int(c.col) * 32
			var tz := int(w.z) - int(c.row) * 32 + 1
			pos = Vector3(tx * TILE - HALF + TILE / 2.0, 0, tz * TILE - HALF + TILE / 2.0)
	pos.y = height_at(pos, 16.0)

# --- moving --------------------------------------------------------------------------------------------------

func _physics_process(_d: float) -> void:
	if _need_spawn_height:
		var g = _ray_ground(pos, float(_map.get("spawn_ray", 30.0)))   # town level, below roofs and treetops
		if g != null:
			pos.y = float(g)
			_need_spawn_height = false
			_history.clear()
			for i in CAM_DELAY + 1:
				_history.append(pos)
	var v := Vector2.ZERO if _msg.visible or _choice.visible else TouchControls.vector()
	var moving := v.length() > 0.15
	var running := TouchControls.running()
	if moving:
		var dir := v.normalized()
		if absf(dir.x) > absf(dir.y):
			facing = 3 if dir.x > 0 else 2
		else:
			facing = 1 if dir.y > 0 else 0
		var speed := WALK * (2.0 if running else minf(1.0, v.length() / RUN_AT))
		var step := Vector3(dir.x, 0, dir.y) * speed
		_try_move(Vector3(step.x, 0, 0))
		_try_move(Vector3(0, 0, step.z))
		pos.y = height_at(pos, pos.y)
		_anim += speed / (TILE * 2.0) * 4.0     # one 4-frame cycle every two tiles
	else:
		_anim = 0.0
	_update_sprite(running and moving)
	_stepped()
	_history.push_back(pos)
	while _history.size() > CAM_DELAY + 1:
		_history.pop_front()
	_update_camera()

func _try_move(step: Vector3) -> void:
	if step.length() == 0.0:
		return
	var n := pos + step
	var ahead := n + step.normalized() * RADIUS
	var side := Vector3(step.z, 0, step.x).normalized() * (RADIUS - 1.0)
	if blocked(ahead + side) or blocked(ahead - side):
		_bumped(ahead)
		return
	pos = n

func _update_sprite(running: bool) -> void:
	var frame := int(_anim) % 4
	var idx := facing * 4 + frame + (16 if running else 0)
	_player.region_rect = Rect2(idx * 32, 0, 32, 32)
	_player.position = pos + Vector3(0, 16, 0)
	_shadow.position = pos + Vector3(-0.5, 2.0 - 3.0, 5.0)

var cam_dist := CAM_DIST
var cam_pitch := CAM_PITCH
var cam_lift := 0.0           # target height above the feet

## A map can bring its own camera (map.json "camera": {dist, pitch, fov, near, far, lift}); Omega Ruby's is lower,
## closer and wider than Platinum's.
func _apply_map_camera() -> void:
	var c = _map.get("camera")
	if not (c is Dictionary):
		c = {}
	if c.has("ortho"):
		# CAMERA_TYPE_INTERIOR_ORTHOGRAPHIC (most houses and shops): an orthographic view, 192.4 units tall
		_camera.projection = Camera3D.PROJECTION_ORTHOGONAL
		_camera.size = float(c.ortho)
	cam_dist = float(c.get("dist", CAM_DIST))
	cam_pitch = float(c.get("pitch", CAM_PITCH))
	cam_lift = float(c.get("lift", 0.0))
	_camera.fov = float(c.get("fov", CAM_FOV))
	_camera.near = float(c.get("near", 150.0))
	_camera.far = float(c.get("far", 900.0))

func _update_camera() -> void:
	var t: Vector3 = _history[0] + Vector3(0, cam_lift, 0)
	var a := deg_to_rad(cam_pitch)
	_camera.position = t + Vector3(0, sin(a), cos(a)) * cam_dist
	_camera.rotation = Vector3(-a, 0, 0)
	_camera.keep_aspect = Camera3D.KEEP_HEIGHT

# --- doors and warps ------------------------------------------------------------------------------------------
# Warps come from the maps' events (Platinum events.json): x / z in tiles, world tiles on the overworld (cells[0] sits at
# its matrix column / row) and local tiles inside (cells[0] = (0, 0)). Stepping onto a warp tile, or walking into one
# (doors and door mats sit on blocked tiles), fades to black and loads the destination at its matching warp, like the
# games' short door fade. The overworld itself never has a loading screen (the whole region is loaded).
const NO_TILE := Vector2i(-99999, -99999)
var _arrival := NO_TILE      # the tile we arrived on: it doesn't fire until we've stepped off it
var _warping := false
static var _region_maps := {}

func _tile_of(p: Vector3) -> Vector2i:
	if _cells.is_empty():
		return NO_TILE
	var c0: Dictionary = _cells[0]
	return Vector2i(int(c0.col) * 32 + int(floor((p.x + HALF) / TILE)), int(c0.row) * 32 + int(floor((p.z + HALF) / TILE)))

func _warp_at(t: Vector2i):
	if _oras or _warping:
		return null
	for w in _map.get("warps", []):
		if int(w.x) == t.x and int(w.z) == t.y:
			return w
	return null

func _stepped() -> void:
	var t := _tile_of(pos)
	if t == _arrival:
		return
	_arrival = NO_TILE
	var w = _warp_at(t)
	if w != null:
		_go_through(w)

func _bumped(ahead: Vector3) -> void:
	# walking into a door (blocked tile), or off a door mat into the wall below it
	var w = _warp_at(_tile_of(ahead))
	if w == null:
		w = _warp_at(_tile_of(pos))
	if w != null:
		_go_through(w)

func _region_has(map_name: String) -> bool:
	if _region_maps.is_empty():
		var j = JSON.parse_string(FileAccess.get_file_as_string("res://assets/field/sinnoh/map.json"))
		for w in j.get("warps", []):
			_region_maps[String(w.get("map", ""))] = true
	return _region_maps.has(map_name)

func _go_through(w: Dictionary) -> void:
	var dest := String(w.dest_header_id).trim_prefix("MAP_HEADER_").to_lower()
	var slug := ""
	if FileAccess.file_exists("res://assets/field/interiors/%s/map.json" % dest):
		slug = "interiors/" + dest
	elif _region_has(dest):
		slug = "sinnoh"
	if slug == "":
		print("warp: no map for ", dest)
		return
	_warping = true
	next_map = slug
	next_warp = String(w.dest_warp_id)
	next_warp_map = dest
	var tw := create_tween()
	tw.tween_property(_fade_rect(0.0), "color:a", 1.0, 0.25)
	tw.tween_callback(func(): get_tree().reload_current_scene())

func _fade_rect(a: float) -> ColorRect:
	var layer := CanvasLayer.new()
	layer.layer = 50
	add_child(layer)
	var r := ColorRect.new()
	r.color = Color(0, 0, 0, a)
	r.mouse_filter = Control.MOUSE_FILTER_IGNORE
	r.set_anchors_preset(Control.PRESET_FULL_RECT)
	layer.add_child(r)
	return r

func _spawn_at_warp(id: String) -> bool:
	for w in _map.get("warps", []):
		if String(w.id) != id or (w.has("map") and String(w.map) != next_warp_map):
			continue
		var c0: Dictionary = _cells[0]
		var t := Vector2i(int(w.x), int(w.z))
		if _map.get("interior", false):
			facing = 0          # inside: on the mat (or the stairs), facing into the room
		else:
			t.y += 1            # outside: one step in front of the door, facing away from it
			facing = 1
		_arrival = t
		pos = Vector3((t.x - int(c0.col) * 32) * TILE - HALF + TILE / 2.0, 0, (t.y - int(c0.row) * 32) * TILE - HALF + TILE / 2.0)
		var cell := _cell_at(pos)
		pos.y = height_at(pos, 16.0 + (float(cell.origin.y) if not cell.is_empty() else 0.0))
		var tw := create_tween()
		tw.tween_property(_fade_rect(1.0), "color:a", 0.0, 0.25)
		return true
	return false
