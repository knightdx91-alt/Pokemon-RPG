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
static var next_spawn := {}         # {tile: Vector2i, facing}: a fixed start (a new game's bedroom)
static var resume := false          # CONTINUE: go back to where Story last saved the player
static var next_warp := ""         # the warp to arrive at (set by a door) and the map it belongs to
static var next_warp_map := ""
const MAPS := [["sinnoh", "Sinnoh (whole region)"], ["twinleaf_town", "Twinleaf Town"], ["new_bark", "New Bark Town"], ["pallet_town", "Pallet Town"], ["littleroot", "Littleroot Town"], ["nuvema_town", "Nuvema Town"], ["vaniville_town", "Vaniville Town"], ["iki_town", "Iki Town"], ["sv_pallet", "Pallet Town (new style)"], ["sv_world", "Kanto, open world (new)"], ["sv_paldea", "Twinleaf on Paldea land (Scarlet test)"], ["hisui_area00", "Hisui: Jubilife Village land"], ["hisui_area01", "Hisui: Obsidian Fieldlands"], ["hisui_area02", "Hisui: Crimson Mirelands"], ["hisui_area03", "Hisui: Cobalt Coastlands"], ["hisui_area04", "Hisui: Coronet Highlands"], ["hisui_area05", "Hisui: Alabaster Icelands"], ["sv_test", "Twinleaf, Scarlet style (flat test)"]]   # Menu -> pick a town (pipeline preview)
var map_name := "twinleaf_town"
var gender := "boy"
var player_name := "Lucas"
var rival_name := "Barry"
var _objects := {}                 # local id -> FieldObject (map.json objects)
var _object_defs := {}             # local id -> its event data
var _script: FieldScript
var _last_save := 0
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
	_menu_is_towns = true
	_choice.open(items, 0, 0, 0, 0, true)

var _menu_is_towns := false
func _on_menu(i: int) -> void:
	if not _menu_is_towns:
		return
	_menu_is_towns = false
	if i >= 0 and i < MAPS.size() and MAPS[i][0] == "sv_pallet":
		get_tree().change_scene_to_file("res://scenes/sv_pallet.tscn")
		return
	if i >= 0 and i < MAPS.size() and String(MAPS[i][0]).begins_with("hisui_"):
		load("res://scripts/la_hisui.gd").area = String(MAPS[i][0]).substr(6)
		get_tree().change_scene_to_file("res://scenes/la_hisui.tscn")
		return
	if i >= 0 and i < MAPS.size() and MAPS[i][0] == "sv_world":
		get_tree().change_scene_to_file("res://scenes/sv_world.tscn")
		return
	if i >= 0 and i < MAPS.size() and MAPS[i][0] == "sv_paldea":
		get_tree().change_scene_to_file("res://scenes/sv_paldea.tscn")
		return
	if i >= 0 and i < MAPS.size() and MAPS[i][0] == "sv_test":
		get_tree().change_scene_to_file("res://scenes/sv_field.tscn")
		return
	if i >= 0 and i < MAPS.size() and MAPS[i][0] != map_name:
		next_map = MAPS[i][0]
		get_tree().reload_current_scene()

func _input(e: InputEvent) -> void:
	if UpdateUI.open:
		return                         # the update pop-up keeps its own taps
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
			player_name = String(j.get("name", player_name))
			rival_name = String(j.get("rival", rival_name))
	if resume:
		resume = false
		var loc := Story.get_location()
		if loc.has("map"):
			next_map = String(loc.map)
			next_spawn = {"tile": Vector2i(int(loc.tile[0]), int(loc.tile[1])), "facing": int(loc.get("facing", 1))}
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
	_script = FieldScript.new(self)
	add_child(_script)
	_spawn()
	_setup_partner()
	var ui := CanvasLayer.new()
	ui.layer = 40
	add_child(ui)
	_msg = MessageBox.new()
	ui.add_child(_msg)
	_msg.finished.connect(func(): if not _script.running: _msg.close())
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
	TouchControls.hide_chip("talk")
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
	_map_dir = dir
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
		_cells.append({"col": c.col, "row": c.row, "attrs": c.attrs, "plates": c.plates, "origin": origin, "map": c.get("map", "")})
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
			if DOOR_ANIMS.has(int(p.id)):
				_doors.append({"id": int(p.id), "node": node, "tile": _tile_of(node.position)})
	_fix_materials(_world)
	_load_objects()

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
	if not _objects.is_empty():
		var tp := _tile_of(p)
		for o in _objects.values():
			if o.visible and o.tile == tp:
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
	if not next_spawn.is_empty() and not _oras:
		var t: Vector2i = next_spawn.tile
		facing = int(next_spawn.facing)
		next_spawn = {}
		next_warp = ""
		pos = _tile_centre(t)
		var cell := _cell_at(pos)
		pos.y = height_at(pos, 16.0 + (float(cell.origin.y) if not cell.is_empty() else 0.0))
		_last_tile = t
		_after_arrival.call_deferred()
		return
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
	if _busy:
		_update_sprite(false)
		_update_partner(false)
		if not _cam_hold:
			_history.push_back(pos)
		while _history.size() > CAM_DELAY + 1:
			_history.pop_front()
		_update_camera()
		return
	_update_talk_chip()
	for o in _objects.values():
		if o.visible and not o.invisible:
			o.ambient()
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
	_update_partner(running and moving)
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
var cam_lift := 0.0
var _base_fov := CAM_FOV
var _base_size := 192.0           # target height above the feet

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
		_base_size = _camera.size
	cam_dist = float(c.get("dist", CAM_DIST))
	cam_pitch = float(c.get("pitch", CAM_PITCH))
	cam_lift = float(c.get("lift", 0.0))
	_camera.fov = float(c.get("fov", CAM_FOV))
	_base_fov = _camera.fov
	_camera.near = float(c.get("near", 150.0))
	_camera.far = float(c.get("far", 900.0))

func _update_camera() -> void:
	var t: Vector3 = _history[0] + Vector3(0, cam_lift, 0)
	var a := deg_to_rad(cam_pitch)
	_camera.position = t + Vector3(0, sin(a), cos(a)) * cam_dist
	_camera.rotation = Vector3(-a, 0, 0)
	_camera.keep_aspect = Camera3D.KEEP_HEIGHT

# --- doors and warps ------------------------------------------------------------------------------------------
# Ported from Platinum's field code (field_control.c Field_CheckMapTransition / Field_CheckTransition, unk_02056B30.c,
# ov5_021D431C.c, field_transition.c). Warps come from the maps' events: x / z in tiles (world tiles on the overworld,
# whose cells[0] sits at its matrix column / row; local tiles inside). Like the game, a warp fires when you PUSH:
#   - into a door tile (behaviour 0x69, blocked) that is a warp: the door opens, you walk in, it closes behind you,
#     then the screen fades to black;
#   - off a door mat / exit tile you stand on (0x62..0x65, 0x6C..0x6F: entrance / warp east, west, south) toward its
#     direction, into the wall: fade to black;
#   - from a stairs landing (0x5E stairs east, 0x5F stairs west) toward the stairs: you walk slowly onto them, fade.
# Stepping onto a "north" entrance (0x64 / 0x6E, cave mouths) or a warp panel (0x67) fires at once.
# Arriving: on a door tile outdoors the door opens while the screen opens from the middle, you walk out one tile and
# it closes; otherwise a 6-frame fade in (a wipe in your walking direction when you come out of a building onto a
# non-door tile). Every count below is in the DS's field frames (30 a second, two of ours).
const NO_TILE := Vector2i(-99999, -99999)
const DS := 2                       # our physics frames per DS field frame
const FADE_STEPS := 6               # StartScreenFade(..., 6, 1): 6 steps of 1 frame
const TB_STAIRS_E := 0x5E
const TB_STAIRS_W := 0x5F
const TB_DOOR := 0x69
const DOOR_ANIMS := {               # door prop model -> [open going in, close behind, open coming out, close after]
	66: ["door_op", "door_cl", "door_op_out", "door_cl_out"], 67: ["door_op", "door_cl", "door_op_out", "door_cl_out"],
	68: ["door_op", "door_cl", "door_op_out", "door_cl_out"], 69: ["door_op", "door_cl", "door_op_out", "door_cl_out"],
	246: ["door_op", "door_cl", "door_op_out", "door_cl_out"], 260: ["door_op", "door_cl", "door_op_out", "door_cl_out"],
	312: ["door_op", "door_cl", "door_op_out", "door_cl_out"], 313: ["door_op", "door_cl", "door_op_out", "door_cl_out"],
	438: ["door_op", "door_cl", "door_op_out", "door_cl_out"], 444: ["door_op", "door_cl", "door_op_out", "door_cl_out"],
	527: ["door_op", "door_cl", "door_op_out", "door_cl_out"],
	70: ["pc_door_op", "pc_door_cl", "pc_door_op", "pc_door_cl"], 427: ["pc_door_op", "pc_door_cl", "pc_door_op", "pc_door_cl"],
	456: ["pc_door_op", "pc_door_cl", "pc_door_op", "pc_door_cl"], 298: ["gym_door00op", "gym_door00cl", "gym_door00op", "gym_door00cl"],
	484: ["gym_door00op", "gym_door00cl", "gym_door00op", "gym_door00cl"], 441: ["d_door_op", "d_door_cl", "d_door_op", "d_door_cl"],
	442: ["d_door_op", "d_door_cl", "d_door_op", "d_door_cl"], 128: ["c_pc04_op", "c_pc04_cl", "c_pc04_op", "c_pc04_cl"],
	75: ["open", "close", "open", "close"],
}
# The elevator door is a texture pattern (prop_animation_051 / 052.nsbtp): [frame, ele_door_N.png] keys over 8 frames.
const ELEVATOR_PATTERN := {"open": [[0, 1], [1, 2], [5, 3], [7, 4]], "close": [[0, 4], [1, 3], [3, 2], [7, 1]]}
# DoorAnimation_GetSoundEffectType: sliding doors whoosh and close silently, the Veilstone store chimes, the rest creak
# open and thud shut. Sounds rendered from the ROM's sound archive by tools/sdat_render.py.
const DOOR_SLIDING := [70, 298, 456, 427, 484, 75]
const DOOR_CHIME := 442
var _map_dir := ""
static var _sfx: Array = []          # kept on the tree root: a sound outlives the map change, as on the DS
static var next_transition := -1    # unk_02056B30.c's transition index of the warp that brought us here
static var next_facing := 0
static var _region_maps := {}
var _busy := false                  # a door / warp sequence owns the player
var _cam_hold := false              # Camera_ReleaseTarget: the camera stops following while you walk in
var _fov_adj := 0                   # Camera_AdjustFOV total, in the DS's 16-bit angle units (half angle)
var _doors: Array = []              # [{id, node, tile}]
var _fade: ColorRect

func _tile_of(p: Vector3) -> Vector2i:
	if _cells.is_empty():
		return NO_TILE
	var c0: Dictionary = _cells[0]
	return Vector2i(int(c0.col) * 32 + int(floor((p.x + HALF) / TILE)), int(c0.row) * 32 + int(floor((p.z + HALF) / TILE)))

func _tile_centre(t: Vector2i) -> Vector3:
	var c0: Dictionary = _cells[0]
	var p := Vector3((t.x - int(c0.col) * 32) * TILE - HALF + TILE / 2.0, pos.y, (t.y - int(c0.row) * 32) * TILE - HALF + TILE / 2.0)
	return p

func _behaviour(t: Vector2i) -> int:
	var p := _tile_centre(t)
	var c := _cell_at(p)
	if c.is_empty():
		return 0
	var l: Vector3 = p - c.origin
	return int(c.attrs[int(floor((l.z + HALF) / TILE)) * 32 + int(floor((l.x + HALF) / TILE))]) & 0xFF

func _warp_at(t: Vector2i):
	if _oras or _busy:
		return null
	for w in _map.get("warps", []):
		if int(w.x) == t.x and int(w.z) == t.y:
			return w
	return null

const DIRS := [Vector2i(0, -1), Vector2i(0, 1), Vector2i(-1, 0), Vector2i(1, 0)]    # N S W E

## A new tile under the feet: only north entrances and warp panels fire just by stepping on them.
var _last_tile := NO_TILE
func _stepped() -> void:
	var t := _tile_of(pos)
	if t == _last_tile:
		return
	_last_tile = t
	_save_place()
	if _map.has("maps"):
		var c := _cell_at(pos)
		if not c.is_empty() and String(c.get("map", "")) != "" and String(c.map) != _music_map:
			update_music()
	for ce in _map.get("coord_events", []):
		if t.x >= int(ce.x) and t.x < int(ce.x) + int(ce.get("width", 1)) and t.y >= int(ce.z) and t.y < int(ce.z) + int(ce.get("length", 1)) \
				and Story.get_var(String(ce["var"])) == int(ce.value):
			if ce.has("map"):
				# overworld coord events run Platinum's own scripts, for the maps whose scenes are ready
				if not String(ce.map) in VM_COORD_MAPS:
					continue
				pos = _tile_centre(t)
				_anim = 0.0
				_script.run_platinum(String(ce.map), String(ce.script))
				return
			pos = _tile_centre(t)       # the game is tile based: the scene starts with you on the tile
			_anim = 0.0
			_script.coord(String(ce.script))
			return
	var b := _behaviour(t)
	if b == 0x64 or b == 0x6E or b == 0x67:
		var w = _warp_at(t)
		if w != null:
			_transition(w, _out_kind(w, 0))

## Pushing into something blocked (Field_CheckMapTransition): a door ahead, or the exit you're standing on.
func _bumped(_ahead: Vector3) -> void:
	if _busy:
		return
	var here := _tile_of(pos)
	var next: Vector2i = here + DIRS[facing]
	var w = _warp_at(next)
	if w != null and _behaviour(next) == TB_DOOR:
		_door_enter(w, next)
		return
	w = _warp_at(here)
	if w == null:
		return
	var b := _behaviour(here)
	var need := {0x62: 3, 0x6C: 3, 0x63: 2, 0x6D: 2, 0x65: 1, 0x6F: 1, TB_STAIRS_E: 3, TB_STAIRS_W: 2}
	if not need.has(b) or need[b] != facing:
		return
	if b == TB_STAIRS_E or b == TB_STAIRS_W:
		_stairs_out(w)
	else:
		_transition(w, _out_kind(w, -1))

func _region_has(map_name: String) -> bool:
	if _region_maps.is_empty():
		var j = JSON.parse_string(FileAccess.get_file_as_string("res://assets/field/sinnoh/map.json"))
		for w in j.get("warps", []):
			_region_maps[String(w.get("map", ""))] = true
	return _region_maps.has(map_name)

func _dest_of(w: Dictionary) -> Array:      # [slug, map name, map type]
	var dest := String(w.dest_header_id).trim_prefix("MAP_HEADER_").to_lower()
	var path := "res://assets/field/interiors/%s/map.json" % dest
	if FileAccess.file_exists(path):
		var j = JSON.parse_string(FileAccess.get_file_as_string(path))
		return ["interiors/" + dest, dest, String(j.get("header", {}).get("mapType", "MAP_TYPE_INDOORS"))]
	if _region_has(dest):
		return ["sinnoh", dest, "MAP_TYPE_OUTDOORS"]
	return ["", dest, ""]

func _type_here() -> String:
	return "MAP_TYPE_OUTDOORS" if not _map.has("header") else String(_map.header.get("mapType", "MAP_TYPE_INDOORS"))

## sub_02056C18: the transition index for a walk-on / push-off warp, from where we are and where we're going.
func _out_kind(w: Dictionary, _unused: int) -> int:
	var from := _kind_of(_type_here())
	var to := _kind_of(_dest_of(w)[2])
	if from == "cave":
		return 6 if to != "out" else 5
	if from == "out":
		return 4 if to == "cave" else 6
	return 0 if to != "building" else 6

func _kind_of(t: String) -> String:
	if t == "MAP_TYPE_CAVE":
		return "cave"
	if t == "MAP_TYPE_OUTDOORS" or t == "MAP_TYPE_TOWN_CITY":
		return "out"
	return "building"

func _ds_frames(n: int) -> void:
	for i in n * DS:
		await get_tree().physics_frame

## A plain transition: the leaving effect for its index (Unk_020EC560), then load the destination.
func _transition(w: Dictionary, kind: int) -> void:
	var d := _dest_of(w)
	if d[0] == "":
		print("warp: no map for ", d[1])
		return
	_busy = true
	match kind:
		4:      # ov5_021D4FA0: a circle closes on you while the camera zooms in
			_sound("seq_se_dp_kaidan2")
			await _fade_run(6, true, true)
		5:      # ov5_021D4F14: the player disappears, fade to black, zoom in
			_sound("seq_se_dp_kaidan2")
			_show_player(false)
			await _fade_run(0, true, true)
		_:      # sub_02056DE4: footsteps on the stairs / out of the door, fade to black
			_sound("seq_se_dp_kaidan2")
			await _fade_run(0, true)
	_leave(w, d, kind)

func _leave(w: Dictionary, d: Array, kind: int) -> void:
	next_map = d[0]
	next_warp = String(w.dest_warp_id)
	next_warp_map = d[1]
	next_transition = kind
	next_facing = facing
	get_tree().reload_current_scene()

## ov5_021D433C: the door opens, you walk in, it closes behind you; then the screen fades to black.
func _door_enter(w: Dictionary, door_tile: Vector2i) -> void:
	var d := _dest_of(w)
	if d[0] == "":
		print("warp: no map for ", d[1])
		return
	_busy = true
	facing = 0
	var door = _door_near(door_tile)
	_cam_hold = door != null and int(door.id) != 75
	if door != null:
		await _play_door(door, 0)
	await _walk_to(_tile_centre(door_tile), 8, true)
	_show_player(false)
	if door != null:
		await _play_door(door, 1)
	await _fade_run(0, true)
	_leave(w, d, 1)

## sub_02056F1C: walk slowly onto the stairs, then fade to black.
func _stairs_out(w: Dictionary) -> void:
	var d := _dest_of(w)
	if d[0] == "":
		return
	_busy = true
	await _walk_to(_tile_centre(_tile_of(pos) + DIRS[facing]), 16, false)
	_sound("seq_se_dp_kaidan2")
	await _fade_run(0, true)
	_leave(w, d, 3)

func _door_near(t: Vector2i):
	for dr in _doors:
		if dr.tile.y == t.y and absi(dr.tile.x - t.x) <= 1:
			return dr
	return null

func _play_door(door: Dictionary, which: int) -> void:
	var id := int(door.id)
	var opening := which == 0 or which == 2
	if opening:
		_sound("seq_se_dp_door10" if id in DOOR_SLIDING else ("seq_se_pl_door_open5" if id == DOOR_CHIME else "seq_se_dp_door_open"))
	elif not (id in DOOR_SLIDING or id == DOOR_CHIME):
		_sound("seq_se_dp_door_close2")
	if id == 75:
		await _play_pattern(door, "open" if opening else "close")
		return
	var names: Array = DOOR_ANIMS.get(id, [])
	var ap: AnimationPlayer = null
	for a in (door.node as Node).find_children("*", "AnimationPlayer", true, false):
		ap = a
	if ap == null or names.is_empty() or not ap.has_animation(names[which]):
		return
	var anim: String = names[which]
	ap.play(anim, -1, 0.5)    # apicula times frames at 60 a second; map prop animations step once per field frame
	await get_tree().create_timer(ap.get_animation(anim).length / 0.5, false, true).timeout
	await get_tree().physics_frame

func _play_pattern(door: Dictionary, which: String) -> void:
	var keys: Array = ELEVATOR_PATTERN[which]
	var mats: Array = []
	for mi in (door.node as Node).find_children("*", "MeshInstance3D", true, false):
		var m := mi as MeshInstance3D
		for si in m.mesh.get_surface_count():
			var mat := m.get_active_material(si) as BaseMaterial3D
			if mat:
				mat = mat.duplicate()
				m.set_surface_override_material(si, mat)
				mats.append(mat)
	for f in 8:
		for k in keys:
			if int(k[0]) == f:
				var tex := load(_map_dir + "ele_door_%d.png" % int(k[1])) as Texture2D
				for mat in mats:
					mat.albedo_texture = tex
		await _ds_frames(1)

## A sound effect (several can play at once, like the DS's channels).
func _sound(sname: String) -> void:
	var stream := load("res://assets/sound/se/%s.wav" % sname) as AudioStream
	if stream == null:
		return
	var p: AudioStreamPlayer = null
	for q in _sfx:
		if is_instance_valid(q) and not q.playing:
			p = q
	if p == null:
		p = AudioStreamPlayer.new()
		get_tree().root.add_child(p)
		_sfx.append(p)
	p.stream = stream
	p.play()

## MOVEMENT_ACTION_WALK_NORMAL_* (8 field frames a tile) / WALK_SLOW (16), straight to a tile centre.
func _walk_to(target: Vector3, frames: int, zoom_in: bool) -> void:
	var start := pos
	for i in frames * DS:
		var f := float(i + 1) / float(frames * DS)
		pos = start.lerp(target, f)
		pos.y = height_at(pos, pos.y)
		_anim += 2.0 / float(frames * DS)     # a 4-frame cycle every two tiles
		if zoom_in and i % DS == 0 and i / DS < 8:
			_zoom(-12)      # ov5_021D4798: 12 units a frame, 96 in all
		await get_tree().physics_frame
	_anim = 0.0

func _zoom(units: int) -> void:
	_fov_adj += units
	var half := deg_to_rad(_base_fov / 2.0) + float(_fov_adj) * TAU / 65536.0
	if _camera.projection == Camera3D.PROJECTION_ORTHOGONAL:
		_camera.size = _base_size * tan(half) / tan(deg_to_rad(_base_fov / 2.0))
	else:
		_camera.fov = rad_to_deg(half) * 2.0

func _show_player(on: bool) -> void:
	_player.visible = on
	_shadow.visible = on

# --- the screen fade (screen_fade.c) ----------------------------------------------------------------------------
# kinds: 0 brightness, 3 reveal downward, 5 reveal upward, 7 reveal left to right, 39 reveal right to left, 9 open
# from the middle (doors), 6 circle closing (into caves). `out` = toward black. 6 steps of one field frame.
const FADE_SHADER := "shader_type canvas_item;
uniform int kind = 0;
uniform float t = 0.0;          // 0 = all visible, 1 = all black
uniform vec2 px = vec2(256.0, 192.0);
void fragment() {
	vec2 uv = SCREEN_UV;
	float cover = 0.0;
	if (kind == 0) { cover = t; }
	else if (kind == 3) { cover = step(1.0 - t, uv.y); }
	else if (kind == 5) { cover = step(uv.y, t); }
	else if (kind == 7) { cover = step(1.0 - t, uv.x); }
	else if (kind == 39) { cover = step(uv.x, t); }
	else if (kind == 9) { cover = step(1.0 - t, abs(uv.y - 0.5) * 2.0); }
	else if (kind == 6) { vec2 d = (uv - 0.5) * vec2(px.x / px.y, 1.0) * 192.0; cover = step((1.0 - t) * 256.0, length(d)); }
	COLOR = vec4(0.0, 0.0, 0.0, cover);
}"

func _fade_node() -> ColorRect:
	if _fade == null:
		var layer := CanvasLayer.new()
		layer.layer = 30
		add_child(layer)
		_fade = ColorRect.new()
		_fade.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_fade.set_anchors_preset(Control.PRESET_FULL_RECT)
		var sh := Shader.new()
		sh.code = FADE_SHADER
		var m := ShaderMaterial.new()
		m.shader = sh
		_fade.material = m
		layer.add_child(_fade)
	return _fade

func _fade_set(kind: int, t: float) -> void:
	var m := _fade_node().material as ShaderMaterial
	m.set_shader_parameter("kind", kind)
	m.set_shader_parameter("t", t)
	m.set_shader_parameter("px", get_viewport_rect().size)

## out: 0 -> 1 (to black); in: 1 -> 0. zoom: also turn the camera's FOV (+16 a frame back out on the way in,
## -12 a frame on the way out, ov5_021D47DC / ov5_021D4798).
func _fade_run(kind: int, out: bool, zoom := false) -> void:
	for s in range(1, FADE_STEPS + 1):
		var f := float(s) / FADE_STEPS
		_fade_set(kind, f if out else 1.0 - f)
		if zoom:
			_zoom(-12 if out else 16)
		await _ds_frames(1)

var _fade_done := true
func _fade_bg(kind: int, out: bool, zoom: bool) -> void:
	_fade_done = false
	await _fade_run(kind, out, zoom)
	_fade_done = true

func _fade_wait() -> void:
	while not _fade_done:
		await get_tree().physics_frame

func _spawn_at_warp(id: String) -> bool:
	for w in _map.get("warps", []):
		if String(w.id) != id or (w.has("map") and String(w.map) != next_warp_map):
			continue
		var t := Vector2i(int(w.x), int(w.z))
		facing = next_facing
		pos = _tile_centre(t)
		var cell := _cell_at(pos)
		pos.y = height_at(pos, 16.0 + (float(cell.origin.y) if not cell.is_empty() else 0.0))
		_last_tile = t
		_fade_set(0, 1.0)      # start black; the arrival sequence brings the picture in
		var b := _behaviour(t)
		if b == TB_DOOR or facing == 1:
			_show_player(false)      # stepping out of a doorway: hidden until the door is open
		if next_transition == 3 and (b == TB_STAIRS_E or b == TB_STAIRS_W):
			# sub_02057368: one tile toward the stairs, facing away; then walk slowly back off them while fading in
			facing = 2 if b == TB_STAIRS_E else 3
			pos = _tile_centre(t + (Vector2i(1, 0) if b == TB_STAIRS_E else Vector2i(-1, 0)))
			pos.y = height_at(pos, pos.y)
		_arrive.call_deferred(t, b)
		return true
	return false

func _arrive(t: Vector2i, b: int) -> void:
	_busy = true
	await get_tree().physics_frame
	var kind := next_transition
	if b == TB_DOOR and (kind == 0 or kind == 1 or kind == 6):
		await _door_exit(t)
	elif kind == 3:
		_fade_bg(0, false, false)        # sub_02057218: fade in while walking slowly off the stairs
		await _walk_to(_tile_centre(t), 16, false)
		await _fade_wait()
	elif kind == 0:
		# ov5_021D5020: a wipe in the walking direction, the camera zooming back out
		_zoom(-96)
		await _arrive_walk([3, 5, 7, 39][facing], true)
	elif kind == 5:
		_zoom(-96)
		await _arrive_walk(0, true)    # ov5_021D4E10
	else:
		await _arrive_walk(0, false)   # ov5_021D5150
	_fade_set(0, 0.0)
	_busy = false
	_after_arrival()

## Fade in; if you're facing south you appear and walk one tile south (stepping out of a doorway).
func _arrive_walk(kind: int, zoom: bool) -> void:
	if facing == 1:
		_show_player(false)
	await _fade_run(kind, false, zoom)
	if facing == 1:
		_show_player(true)
		await _walk_to(_tile_centre(_tile_of(pos) + DIRS[1]), 8, false)

## ov5_021D453C: on the door tile, hidden; the screen opens from the middle while the door opens, you walk out
## one tile and the door closes.
func _door_exit(t: Vector2i) -> void:
	_show_player(false)
	facing = 1
	var door = _door_near(t)
	if door != null and int(door.id) != 75:
		_zoom(-96)
	_fade_bg(9, false, door != null and int(door.id) != 75)
	if door != null:
		await _play_door(door, 2)
	_show_player(true)
	await _walk_to(_tile_centre(t + DIRS[1]), 8, false)
	if door != null:
		await _play_door(door, 3)
	await _fade_wait()
	while _fov_adj < 0:
		_zoom(mini(16, -_fov_adj))
		await _ds_frames(1)

# --- people and map scripts --------------------------------------------------------------------------------------
# Objects come from the map's events (map.json objects: local tiles, graphics id, facing, the flag that hides them,
# their script). For now inside buildings only; outdoors comes with "people and signs". An object with a hide flag
# stays hidden until a script clears the flag (Platinum's new game sets them). You can't walk into people; talking =
# the Talk chip (or Enter / pad A) while you face one.

const DIR_NAMES := {"DIR_NORTH": 0, "DIR_SOUTH": 1, "DIR_WEST": 2, "DIR_EAST": 3}
# Overworld maps whose coord-event scenes run (the rest wait for battles / the later story: Route 201 starts Lake Verity)
const VM_COORD_MAPS := ["twinleaf_town"]
static var _gfx := {}

func _object_tile(od: Dictionary) -> Vector2i:
	if od.has("map") and _map.get("region", false):
		return Vector2i(int(od.x), int(od.z))      # overworld events are in world tiles
	var c0: Dictionary = _cells[0]
	return Vector2i(int(od.x) + int(c0.col) * 32, int(od.z) + int(c0.row) * 32)

func _load_objects() -> void:
	if _gfx.is_empty():
		_gfx = JSON.parse_string(FileAccess.get_file_as_string("res://assets/field/npc/gfx.json"))
	if _oras:
		return
	for od in _map.get("objects", []):
		if not od.has("id"):
			continue
		var g = _gfx.get(String(od.graphics_id))
		var o := FieldObject.new()
		o.field = self
		o.local_id = (String(od.map) + ":" if od.has("map") else "") + String(od.id)
		_world.add_child(o)
		# signposts and other objects without a sprite (the board is part of the map model) stay invisible but are
		# there to block and to read
		if g == null or not o.setup(String(g[0])):
			o.invisible = true
		o.movement = String(od.get("movement_type", ""))
		o.range = Vector2i(int(od.get("movement_range_x", 0)), int(od.get("movement_range_z", 0)))
		o.place(_object_tile(od), int(DIR_NAMES.get(String(od.initial_dir), 1)))
		var hf := String(od.get("hidden_flag", "0"))
		o.visible = hf == "0" or not Story.flag(hf)
		o.home = o.tile
		_objects[o.local_id] = o
		_object_defs[o.local_id] = od

func _show_object(id: String, on: bool) -> void:
	if not _objects.has(id) and id.contains(":"):
		id = id.get_slice(":", 1)
	if _objects.has(id):
		var o: FieldObject = _objects[id]
		if on:
			var od: Dictionary = _object_defs[id]
			o.place(_object_tile(od), int(DIR_NAMES.get(String(od.initial_dir), 1)))
		o.visible = on

func _script_map() -> String:
	return map_name.trim_prefix("interiors/")

func _after_arrival() -> void:
	_save_place(true)
	if not _script.on_transition(_script_map()):
		update_music()
	await _script.on_frame(_script_map())
	_save_place(true)

func _save_place(force := false) -> void:
	if _oras or (_busy and not force):
		return
	var now := Time.get_ticks_msec()
	if force or now - _last_save > 2000:
		_last_save = now
		Story.set_location(map_name, _tile_of(pos), facing)

func _facing_object() -> FieldObject:
	var t: Vector2i = _tile_of(pos) + DIRS[facing]
	for o in _objects.values():
		if o.visible and o.tile == t:
			return o
	return null

func _update_talk_chip() -> void:
	var o: FieldObject = null if (_busy or _msg.visible) else _facing_object()
	var sc := ""
	if o != null:
		sc = String(_object_defs.get(o.local_id, {}).get("script", ""))
	if sc != "" and not TouchControls.has_chip("talk"):
		TouchControls.show_chip("talk", "Talk", _talk)
	elif sc == "" and TouchControls.has_chip("talk"):
		TouchControls.hide_chip("talk")

func _talk() -> void:
	var o := _facing_object()
	if o == null or _busy:
		return
	TouchControls.hide_chip("talk")
	var od: Dictionary = _object_defs[o.local_id]
	var smap := String(od.get("script_map", od.get("map", _script_map())))
	await _script.talk(String(od.get("script", "")), o, smap)

# --- music ------------------------------------------------------------------------------------------------------
# field_bgm.c: the map header's day or night song (IsNight: 20:00-3:59 by the phone's clock); outdoors the map is the one
# the cell under you belongs to. A script can hold the music (rival theme...) until it calls play_default_music.
var _music_map := ""
var music_hold := false

func _music_header() -> Dictionary:
	if _map.has("header"):
		_music_map = _script_map()
		return _map.header
	var c := _cell_at(pos)
	var m := String(c.get("map", "")) if not c.is_empty() else ""
	if m == "" or not _map.get("maps", {}).has(m):
		return {}
	_music_map = m
	return _map.maps[m]

func default_music() -> String:
	var h := _music_header()
	var hour := int(Time.get_datetime_dict_from_system().hour)
	var night := hour >= 20 or hour < 4
	return String(h.get("musicNight" if night else "musicDay", ""))

func update_music() -> void:
	if music_hold or _oras:
		return
	var m := default_music()
	if m != "":
		Music.play(m)

# --- the partner ------------------------------------------------------------------------------------------------
# GAME_PLAN: "the partner always stays and always follows you". The partner from the intro (user://intro.json) walks
# your path about a tile behind, as its Ultra Moon model (the same files the intro downloads, models/v3 has the field
# motions: field_00 standing, field_02 walking, field_03 running). Its height follows its real size on the DS scale
# (a 32-unit-tall player ~ 1.5 m, so ~21 units a metre), kept between 18 and 36 units so nothing is lost or towers.
const FOLLOW := 18.0
var _partner: PokemonModel
var _trail: Array[Vector3] = []
var _partner_dex := 0
var _partner_shiny := false

func _setup_partner() -> void:
	if not FileAccess.file_exists("user://intro.json"):
		return
	var j = JSON.parse_string(FileAccess.get_file_as_string("user://intro.json"))
	if not (j is Dictionary) or int(j.get("partner", 0)) <= 0:
		return
	_partner_dex = int(j.partner)
	_partner_shiny = bool(j.get("shiny", false))
	var key := ModelCache.key_for(_partner_dex, 0, _partner_shiny)
	var path: String = await ModelCache.fetch(key)
	if path == "" or not is_inside_tree():
		return
	var pm := PokemonModel.new()
	_world.add_child(pm)
	if not pm.load_model(path):
		pm.queue_free()
		return
	_partner = pm
	_partner_anim("field_00")
	var b := pm.visible_aabb()
	var h := clampf(b.size.y * 0.21, 18.0, 36.0)
	var s := h / maxf(b.size.y, 0.001)
	pm.scale = Vector3.ONE * s
	_partner_offset = -b.position.y * s
	_place_partner_behind()

var _partner_offset := 0.0

func _partner_anim(name: String) -> void:
	if _partner == null:
		return
	var ms := _partner.motions()
	if not ms.has(name):
		name = "field_00" if ms.has("field_00") else "battle_00"
	if _partner.motion != name and ms.has(name):
		_partner.play(name)

## Behind the player, opposite to where they face (after a warp or a new map).
func _place_partner_behind() -> void:
	_trail.clear()
	if _partner == null:
		return
	var dirs: Array[Vector3] = [Vector3(0, 0, -1), Vector3(0, 0, 1), Vector3(-1, 0, 0), Vector3(1, 0, 0)]
	var back: Vector3 = -dirs[facing] * FOLLOW
	var p := pos + back
	p.y = height_at(p, pos.y)
	_partner.position = p + Vector3(0, _partner_offset, 0)
	_partner.rotation.y = atan2(-back.x, -back.z)
	_trail.append(p)
	_trail.append(pos)

func _update_partner(running: bool) -> void:
	if _partner == null:
		return
	_partner.visible = _player.visible
	if _trail.is_empty() or pos.distance_to(_trail[-1]) > 1.0:
		_trail.append(pos)
		while _trail.size() > 200:
			_trail.pop_front()
	# the point FOLLOW units back along the trail
	var left := FOLLOW
	var target := _trail[0]
	for i in range(_trail.size() - 1, 0, -1):
		var seg := _trail[i].distance_to(_trail[i - 1])
		if seg >= left:
			target = _trail[i].lerp(_trail[i - 1], left / maxf(seg, 0.001))
			break
		left -= seg
	var cur := _partner.position - Vector3(0, _partner_offset, 0)
	if cur.distance_to(target) > FOLLOW * 4:
		_place_partner_behind()
		return
	var d := target - cur
	d.y = 0
	var speed := d.length()
	if speed > 0.05:
		var step := minf(speed, (WALK * 2.5) if running else WALK * 1.25)
		cur += d.normalized() * step
		cur.y = height_at(cur, cur.y)
		_partner.rotation.y = lerp_angle(_partner.rotation.y, atan2(d.x, d.z), 0.35)
		_partner_anim("field_03" if running else "field_02")
	else:
		_partner_anim("field_00")
	_partner.position = cur + Vector3(0, _partner_offset, 0)
