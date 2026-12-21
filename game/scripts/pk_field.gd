extends Node3D
## The "Pokémon" app's overworld: ONE Kanto (owner, 11 Dec 2026: open world like The Wayfarer's Road, no screens between
## towns and routes) made of Let's Go's own map pieces, each a chunk (tools/lge_field.py: world/<chunk>/ground.glb + doors
## + decor + chunk.json with its materials and walk grid), placed by game/data/kanto_layout.json, streamed in around the
## player. Let's Go's look through shaders/lge_field.gdshader (scripts/pk_material.gd), the Let's Go hero / heroine with
## their own motions, walking on Let's Go's own floor / wall collision, a fixed-angle camera like Let's Go's overworld.
## Buildings are rooms (<room>/map.json), entered by walking into their doors. Step 1 = Pallet Town + Route 1.

const WALK_SPEED := 2.4        # m/s
var scripted_walk := false     # PkEvents is walking you (its walk motion stays on)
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

static var start := {}         # {gender, map ("world" or a room), region, pos [x, y, z] | arrive [x, y, z], heading}
## The outdoor world's folder: "world" = Kanto (tools/lge_field.py), "johto" ... = a region composed by the region kit
## (tools/kit/compose_region.py) in the same chunk format; key "world" still means "outdoors" in whichever it is.
static var region := "world"
func region_name() -> String:
	return region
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
var inside := ""                  # ZaMenu reads where you are: "" outdoors, else the room's id
var _busy := false                # a menu / talk is open: no walking
var _menu: ZaMenu
# what RtBattle (Wayfarer's real-time battle) reads from the field it runs in
var battle: RtBattle
var face_foe_always := true      # RtBattle: your Pokémon faces its foe while it moves (owner, 12 Dec 2026)
var yaw := 0.0                   # degrees: the camera's turn as RtBattle reads / eases it (= cam_yaw, kept in step)
var _yaw_seen := 0.0
var cam_dist := 4.6
var _since_turn := 0.0
var _cam_touch := -1
var _wild: Array = []            # [{node, sp, target, wait, walking, offset, scale, h, home}]
var _wild_t := 0.0
static var quiet := false     # tests only: no wild Pokémon, trainers don't look (the on-foot walk check)
var _wild_loading := false
var _sounds := {}
## Let's Go's own music (Wwise BGM_Common: the field switch's states masara / road1 / labo / pokecen ..., the battle
## switch's vs_wild / vs_trainer, the win segments), rendered by tools/lge_music.py.
const ZONE_SONGS := {"gogo_park": "lge_go_park", "gogo_play": "lge_go_park", "town001": "lge_masara", "road001": "lge_road1", "t001r01": "lge_masara", "t001r02": "lge_masara",
	"t001r03": "lge_labo", "town002": "lge_tokiwa", "road002_1": "lge_road1", "road002_2": "lge_road1",
	"r002g01": "lge_road1", "r002g02": "lge_road1", "r002g03": "lge_road1", "r002r01": "lge_road1",
	"forest001": "lge_road2", "road003": "lge_road2", "road004_1": "lge_road2", "town003": "lge_nibi",
	"r004d01": "lge_otsukimi", "town004": "lge_hanada", "road004_2": "lge_road4", "road024": "lge_road4",
	"road025": "lge_road4", "road005": "lge_road4", "road009": "lge_road4", "road010_2": "lge_road4",
	"river_area04": "lge_road4", "town006": "lge_kuchiba", "t006r0301": "lge_kuchiba", "road006": "lge_road4",
	"road011_1": "lge_road4", "r005u01": "lge_road4", "r006u01": "lge_road4", "com_chika": "lge_road4",
	"town005": "lge_shion", "t005r03": "lge_shion", "r010d01": "lge_otsukimi", "road008": "lge_road4", "road010_1": "lge_road4",
	"road011_2": "lge_road4", "road012": "lge_road4", "road012_2": "lge_road4", "road012_3": "lge_road4", "road013": "lge_road4",
	"road014": "lge_road4", "road015_1": "lge_road4", "r012g01": "lge_road4", "r012r01": "lge_road4", "r011g01": "lge_road4",
	"town007": "lge_tamamushi", "town011": "lge_nibi", "road007": "lge_road4", "road016_2": "lge_cycling",
	"r016g01": "lge_road4", "r016g02": "lge_road4", "r016r01": "lge_road4", "r007u01": "lge_road4",
	"r008u01": "lge_road4", "com_chika2": "lge_road4", "r011d01": "lge_otsukimi", "t007r06": "lge_game_corner",
	"t007r08": "lge_ajito", "t011r04": "lge_ajito",
	"town008": "lge_hanada", "town009": "lge_road4", "road015_2": "lge_road4", "road018_2": "lge_road4", "road019": "lge_road4",
	"road020": "lge_road4", "road020_2": "lge_road4", "road021": "lge_road4", "road022": "lge_road4", "road016_1": "lge_cycling",
	"road017": "lge_cycling", "road018_1": "lge_cycling", "r020d01": "lge_otsukimi", "t004d01": "lge_otsukimi",
	"s001r01": "lge_go_park", "r015g01": "lge_road4", "r018g01": "lge_road4", "r022g01": "lge_road4",
	"road023": "lge_road4", "road023_2": "lge_road4", "r023d01": "lge_otsukimi", "town010": "lge_pokecen", "t010champ": "lge_gym"}
## Buildings by kind (a room's name ends in it): Centers, Gyms, Marts; houses take their town's song (t00N -> town00N).
const KIND_SONGS := {"pc01": "lge_pokecen", "gym": "lge_gym"}
const BATTLE_SONGS := {"wild": "lge_vs_wild", "trainer": "lge_vs_trainer", "gym": "lge_vs_gymleader",
	"elite": "lge_vs_gymleader", "champion": "lge_vs_champ",
	"win_wild": "lge_win_wild", "win_trainer": "lge_win_trainer"}
var _music_t := 0.0
var _guide_t := 0.0

func _ready() -> void:
	ModelCache.prefer = "lge"         # Let's Go's own Pokémon models (model_cache.gd)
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
	set_meta("scene_id", "pk_field")
	var s: Dictionary = start
	var opening: Array = s.get("say", [])        # the new game's first lines (pk_intro: the rival wakes you)
	if s.is_empty():
		s = _load_save()
	gender = String(s.get("gender", "boy"))
	region = String(s.get("region", region))
	key = String(s.get("map", "world"))
	if key != "world" and not FileAccess.file_exists(PkAssets.dir() + key + "/map.json"):
		key = "world"
	inside = "" if key == "world" else key
	if is_center(key) and not Save.data.is_empty():
		Save.data["pk_last_pc"] = key          # where a blackout brings you back (blackout())
		Save.data["pk_last_pc_region"] = region
	A.progress.connect(func(d, t): _label.text = ("Downloading Kanto… %d / %d" % [d, t]) if t > 0 and d < t else "")
	if not await A.load_manifest():
		_label.text = "Couldn't reach the game's files. Connect to the internet and try again."
		return
	await A.fetch([region + "/index.json", "tex/", "chara/", "sound/"])
	if region != "world" and not FileAccess.file_exists(A.path(region + "/index.json")):
		region = "world"
		key = "world"
		inside = ""
		await A.fetch(["world/index.json"])
	var j = JSON.parse_string(FileAccess.get_file_as_string(A.path(region + "/index.json")))
	if typeof(j) != TYPE_DICTIONARY:
		_label.text = "The world didn't load."
		return
	index = j
	_loaded_region = region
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
	events = PkEvents.new()
	events.f = self
	add_child(events)
	follower = PkFollower.new()
	follower.f = self
	add_child(follower)
	out = PkOut.new(self)
	out.prepare()                          # the partner's standing model, for when ▲ sends it out
	var ribbon := FieldPartyHud.new()      # Z-A's party ribbon, always on the field HUD (field_party_hud.gd)
	ribbon.f = self
	add_child(ribbon)
	if PkNet.mode != "":                   # online (tools/pokemon/multiplayer.md): other players in this area
		net = PkNet.new()
		add_child(net)
		remote = PkRemote.new()
		add_child(remote)
		remote.setup(self, net)
		net.failed.connect(func(tx: String): _net_note(tx))
		net.start(region, _net_state(true))
		_chat_button()
	if key == "world":
		await _stream(true)
	else:
		_add_chunk(key, map)
		_add_story_people()
		_ensure_nurse()
	pos.y = height_at(pos.x, pos.z)
	_place_camera(true)
	start = {}
	_label.text = ""
	TouchControls.enabled = true
	TouchControls.stick_left_only = true       # the right half (and a second finger) turns the camera
	if not TouchControls.menu_pressed.is_connected(_open_menu):
		TouchControls.menu_pressed.connect(_open_menu)
	if key == "world":
		_push_on.clear()                     # out of the cave: the next visit starts with the prompt again
	if DARK_ROOMS.has(key) and not _lit_rooms.has(key):
		_make_dark()
	if start_surf:
		start_surf = false
		var sm := PkAbilities.who("surf")
		if not sm.is_empty():
			_skim_busy = true
			await _mount(sm, "surf")
			_skim_busy = false
	_ready_done = true
	var tw := create_tween()
	tw.tween_property(_fade, "color:a", 0.0, 0.3)
	if not opening.is_empty():
		await tw.finished
		_say(opening)

func _spawn() -> Vector3:
	var sp: Array = index.get("spawn", [16, 0, 7])
	return Vector3(sp[0], sp[1], sp[2])

## Where you are and who you are: the shared save (autoload Save; this app has its own user:// on the phone). Its
## "location" {scene "pk_field", inside (room id or ""), pos, heading} is what the title's Continue resumes.
func _load_save() -> Dictionary:
	var loc: Dictionary = Save.data.get("location", {})
	if String(loc.get("scene", "")) != "pk_field":
		return {"gender": String(Save.data.get("gender", "boy"))}
	var room := String(loc.get("inside", ""))
	return {"gender": String(Save.data.get("gender", "boy")), "map": room if room != "" else "world",
		"pos": loc.get("pos", []), "heading": float(loc.get("heading", 0.0)), "region": String(loc.get("region", "world"))}

## Keeps the save's location up to date (the file is written by the menu's Save, as in Z-A).
func save() -> void:
	if Save.data.is_empty():
		return
	var loc: Dictionary = Save.data.get("location", {})
	Save.data["location"] = {"scene": "pk_field", "inside": inside, "pos": [pos.x, pos.y, pos.z], "heading": heading,
		"name": String(loc.get("name", "Pallet Town")), "region": region}

func _open_menu() -> void:
	if _menu != null and is_instance_valid(_menu):
		if _menu.visible and _menu._sub == null:
			_menu._pop()
		return
	if not _ready_done or _busy or _fading:
		return
	out_back()
	_play("idle")
	save()
	se("lge_menu_open")
	_menu = ZaMenu.open(self)

func _exit_tree() -> void:
	TouchControls.stick_left_only = false
	if TouchControls.menu_pressed.is_connected(_open_menu):
		TouchControls.menu_pressed.disconnect(_open_menu)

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
	if inside:
		e.tonemap_mode = Environment.TONE_MAPPER_LINEAR
	else:
		e.tonemap_mode = Environment.TONE_MAPPER_FILMIC
		e.tonemap_exposure = 0.94
		e.tonemap_white = 1.25
		e.glow_enabled = true
		e.glow_intensity = 0.35
		e.glow_strength = 0.65
		e.glow_bloom = 0.08
		e.glow_hdr_threshold = 1.15
	env.environment = e
	add_child(env)
	sun = DirectionalLight3D.new()
	var lights: Dictionary = (map if inside else index).get("light", {})
	var d: Array = lights.get("EnvDirLight1", {}).get("dir", [0.537, -0.769, -0.348])
	var dir := Vector3(d[0], d[1], d[2]).normalized()
	sun.transform = Transform3D(Basis.looking_at(dir, Vector3.UP if absf(dir.y) < 0.99 else Vector3.FORWARD), Vector3.ZERO)
	sun.shadow_enabled = true
	sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS
	sun.directional_shadow_max_distance = 68.0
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
		_partner_ride(m)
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
	await A.fetch(["%s/%s/" % [region, id]])
	if _ready_done:
		_label.text = ""
	var j = JSON.parse_string(FileAccess.get_file_as_string(A.path("%s/%s/chunk.json" % [region, id])))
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
		var dn := _add_own(node, String(dc.file)) if dc.get("own", false) else _add_model(node, String(dc.file), mats, id)
		if dn != null and dc.has("spin"):
			_spin_part(dn, dc.spin)
		if dn != null and dc.has("at"):            # a region kit piece: one shared model, placed (compose_region.py)
			var at: Array = dc.at
			dn.position = Vector3(at[0], at[1], at[2])
			dn.rotation.y = deg_to_rad(float(dc.get("rot", 0.0)))
			dn.scale = Vector3.ONE * float(dc.get("scale", 1.0))
		if dn != null and String(dc.get("model", "")).begins_with("iaigiri_tree"):
			var tp: Array = dc.pos
			_trees.append({"node": dn, "pos": Vector3(tp[0], tp[1], tp[2]), "cut": false})
	for i in (data.get("rocks", []) as Array).size():
		var rk: Dictionary = data.rocks[i]
		var rn := _add_model(node, String(rk.model), mats, id)
		if rn != null:
			var rp := Vector3(rk.pos[0], rk.pos[1], rk.pos[2])
			rn.position = rp
			rn.rotation.y = deg_to_rad(float(rk.get("rot", 0.0)))
			_rocks.append({"node": rn, "pos": rp, "busy": false})
	for it in data.get("items", []):              # Johto part 2: HGSS's item balls + hidden items (field_objects.py)
		_add_item(node, it)
	_smash = _smash.filter(func(r): return is_instance_valid(r.node))       # a reloaded place brings its own again
	for sm in data.get("smash", []):              # Rock Smash rocks
		var sn := _add_own(node, String(sm.model)) if sm.get("own", false) else _add_model(node, String(sm.model), mats, id)
		if sn != null:
			var spp := Vector3(sm.pos[0], sm.pos[1], sm.pos[2])
			sn.position = spp + Vector3(0, float(sm.get("lift", 0.0)), 0)
			sn.scale = Vector3.ONE * float(sm.get("scale", 0.72))
			sn.rotation.y = randf() * TAU
			_smash.append({"node": sn, "pos": spp, "broken": false})
	var grass: Dictionary = data.get("grass", {})
	for rel in grass:
		_add_grass(node, String(rel), grass[rel], mats, id)
	var inst: Dictionary = data.get("instances", {})
	for rel in inst:
		_add_instances(node, String(rel), inst[rel], mats, id)
	for p in data.get("people", []):
		_add_person(node, p)
	_load_story()
	for p in (_story.get("world", {}) as Dictionary).get(id, []):
		if _story_ok(p):
			_add_person(node, p)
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
	var rf: Dictionary = data.get("roof", {}) if data.get("roof") != null else {}
	if not rf.is_empty():                       # tools/lge_roofs.py: the top of everything solid, 1 m cells
		c.ro = Vector2(rf.origin[0], rf.origin[1])
		c.rcell = float(rf.cell)
		c.rw = int(rf.w)
		c.rh = int(rf.h)
		c.rtop = Marshalls.base64_to_raw(String(rf.top)).decompress(c.rw * c.rh * 2, FileAccess.COMPRESSION_DEFLATE)
	chunks[id] = c

## Let's Go's partner rides on you: Eevee on your head (the hero's loc_bd_02 point), Pikachu on your left shoulder
## (loc_bd_01), playing its own gg0050_shoulderwait01_loop (tools/lge_chara.py). Only the lead Pokémon, when it's
## one of the two and has HP; otherwise nothing rides.
static var PARTNER_POINT := {133: "loc_bd_02", 25: "loc_bd_01"}
static var PARTNER_NUDGE := {133: Vector3(0.11, 0.05, 0.13), 25: Vector3(0, 0, 0.06)}
## Drawn bigger than Let's Go's own size (owner, 17 Dec 2026: "much bigger"): the model grows about its own origin, which
## the ride motion keeps at the hero's point, so it stays seated; the nudge grows with it. OUR scale, set from renders.
static var PARTNER_SCALE := {133: 1.7, 25: 1.7}
static var PARTNER_LIFT := {133: 0.0, 25: 0.0}      # extra rise (m, in the point's space) once scaled
var partner: Node3D

func _partner_ride(hero: Node3D) -> void:
	var party: Array = Save.data.get("party", [])
	if party.is_empty():
		return
	var lead := {}
	for m0 in party:                 # your partner rides you whenever it's in the party and able (owner, 14 Dec 2026:
		if int(m0.get("dex", 0)) == partner_dex() and int(m0.get("hp", 1)) > 0:     # another lead follows on foot)
			lead = m0
			break
	var dex := int(lead.get("dex", 0))
	var m := attach_partner(hero, dex)
	if m != null:
		partner = m
		# Let's Go's story: you meet your partner outside the lab (event 0030) and it's yours in the lab (0050):
		# nobody rides you before that (an old save that's past it keeps its partner)
		if not (Save.data.get("story_marks", []) as Array).has("ev_0050"):
			partner.visible = false

## The partner (Pikachu / Eevee) on a trainer model's head / shoulder; also used for other players (pk_remote.gd).
func attach_partner(hero: Node3D, dex: int) -> Node3D:
	if not PARTNER_POINT.has(dex):
		return null
	var sk: Skeleton3D = null
	for s in hero.find_children("*", "Skeleton3D", true, false):
		if (s as Skeleton3D).find_bone(PARTNER_POINT[dex]) >= 0:
			sk = s
	if sk == null:
		return null
	var m := A.glb("chara/lge_partner_%03d.glb" % dex)
	if m == null:
		return null
	for mi in m.find_children("*", "MeshInstance3D", true, false):
		var mesh: Mesh = (mi as MeshInstance3D).mesh
		for i in mesh.get_surface_count():
			mesh.surface_set_material(i, PkMaterial.chara(mesh.surface_get_material(i) as BaseMaterial3D, A))
	var at := BoneAttachment3D.new()
	at.bone_name = PARTNER_POINT[dex]
	sk.add_child(at)
	at.add_child(m)
	# Let's Go's attachment code isn't decoded: with its motion as-is the partner hangs ~11 cm to the side and 5 cm behind
	# the point (the motion's Waist offset), so the model is moved back over the head. OUR offset, set from renders.
	var sc: float = PARTNER_SCALE.get(dex, 1.0)
	m.scale = Vector3.ONE * sc
	m.position = PARTNER_NUDGE.get(dex, Vector3.ZERO) * sc + Vector3(0, PARTNER_LIFT.get(dex, 0.0), 0)
	var aps := m.find_children("*", "AnimationPlayer", true, false)
	if aps.size() > 0:
		var ap: AnimationPlayer = aps[0]
		if ap.has_animation("idle"):
			ap.get_animation("idle").loop_mode = Animation.LOOP_LINEAR
			ap.play("idle")
	return m

static var SOLID_RE := RegEx.create_from_string("(^|_)(floor|tile|bridge|roof|cliff)")
func _material(scope: String, name: String, mats: Dictionary) -> ShaderMaterial:
	var k := scope + "|" + name
	if not _mats.has(k):
		var md: Dictionary = mats.get(name, {})
		if md.get("cutout", false) and SOLID_RE.search(name) != null:
			md = md.duplicate()
			md["cutout"] = false      # floors / tiles / bridges / roofs / cliffs: their alpha is a wear / blend mask, not
			# holes (Bill's cottage floor drew black streaks where it was cut out; owner's report, 14 Dec 2026)
		_mats[k] = PkMaterial.build(md, A) if mats.has(name) else null
		if _mats[k]:
			(_mats[k] as ShaderMaterial).set_shader_parameter("time_of_day", 0.0 if evening else 1.0)
			if int((_mats[k] as ShaderMaterial).get_shader_parameter("mode")) == 3:
				_tree_mats.append(_mats[k])
	return _mats[k]

var _tree_mats: Array = []

## Trees between the camera and you thin out (lge_field.gdshader see_*).
func _see_through() -> void:
	var to := pos + Vector3(0, 0.8, 0)
	var r := 1.3
	if events != null and events.running and battle == null and _scene_key != Vector4.INF:
		to = _scene_mid                      # a scene: trees thin out over the whole group (its width + a margin)
		r = clampf(_scene_key.z * 0.6 + 1.6, 1.6, 4.0)
	var full := events != null and events.running and battle == null and _scene_key != Vector4.INF
	for m in _tree_mats:
		(m as ShaderMaterial).set_shader_parameter("see_full", full)    # a scene: trees in front go away entirely
		(m as ShaderMaterial).set_shader_parameter("see_from", cam.global_position)
		(m as ShaderMaterial).set_shader_parameter("see_to", to)
		(m as ShaderMaterial).set_shader_parameter("see_r", r if key == "world" else 0.0)
	# people between the camera and you, or right in front of the lens, step out of the picture (OURS)
	var c := cam.global_position
	var seg := to - c
	var sl := seg.length_squared()
	for e in people:
		if not is_instance_valid(e["node"]):        # check before the cast: casting a freed object is an error
			continue
		var n := e["node"] as Node3D
		if events != null and events.running and events._cast.values().has(e):
			continue                                  # a scene's cast stays on stage (the scene camera frames them)
		var head := n.global_position + Vector3(0, 1.2, 0)
		var t := clampf((head - c).dot(seg) / maxf(sl, 0.001), 0.0, 1.0)
		var near := head.distance_to(c) < 1.8 or (t < 0.85 and head.distance_to(c + seg * t) < 0.55)
		if near == n.visible and not e.get("hidden_by_story", false):
			n.visible = not near

func _add_model(parent: Node3D, rel: String, mats: Dictionary, scope: String) -> Node3D:
	var n := A.glb(rel)
	if n == null:
		push_warning("PkField: missing " + rel)
		return null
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
	return n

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

## A borrowed model that keeps its own textures (a region kit piece from another game: Scarlet's wind turbine), shaded
## with Let's Go's character toon look (PkMaterial.chara) so it sits with the rest.
func _add_own(parent: Node3D, rel: String) -> Node3D:
	var n := A.glb(rel)
	if n == null:
		push_warning("PkField: missing " + rel)
		return null
	parent.add_child(n)
	for mi in n.find_children("*", "MeshInstance3D", true, false):
		var mesh: Mesh = (mi as MeshInstance3D).mesh
		for i in mesh.get_surface_count():
			var m := mesh.surface_get_material(i) as BaseMaterial3D
			if m:
				mesh.surface_set_material(i, PkMaterial.chara(m, A))
	return n

## One surface of a placed model turns about a pivot (decor "spin": {surface, pivot [x, y, z] in the model, axis, speed deg/s}):
## the surface is moved into its own mesh under a pivot node; _spin_step() turns them.
var _spinners: Array = []
func _spin_part(n: Node3D, sp: Dictionary) -> void:
	var mis := n.find_children("*", "MeshInstance3D", true, false)
	if mis.is_empty():
		return
	var mi := mis[0] as MeshInstance3D
	var src := mi.mesh
	var k := int(sp.get("surface", 0))
	if src == null or k >= src.get_surface_count():
		return
	var piv: Array = sp.get("pivot", [0, 0, 0])
	var pv := Vector3(piv[0], piv[1], piv[2])
	var rest := ArrayMesh.new()
	var part := ArrayMesh.new()
	for i in src.get_surface_count():
		var arr := src.surface_get_arrays(i)
		if i == k:
			var v: PackedVector3Array = arr[Mesh.ARRAY_VERTEX]
			for j in v.size():
				v[j] -= pv
			arr[Mesh.ARRAY_VERTEX] = v
			part.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
			part.surface_set_material(0, src.surface_get_material(i))
		else:
			rest.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
			rest.surface_set_material(rest.get_surface_count() - 1, src.surface_get_material(i))
	mi.mesh = rest
	var pivot := Node3D.new()
	pivot.position = pv
	mi.add_child(pivot)
	var pm := MeshInstance3D.new()
	pm.mesh = part
	pivot.add_child(pm)
	var ax: Array = sp.get("axis", [0, 0, 1])
	_spinners.append({"node": pivot, "axis": Vector3(ax[0], ax[1], ax[2]).normalized(), "speed": deg_to_rad(float(sp.get("speed", 40.0)))})

func _spin_step(dt: float) -> void:
	for s in _spinners.duplicate():
		if not is_instance_valid(s.node):
			_spinners.erase(s)
			continue
		(s.node as Node3D).rotate_object_local(s.axis, s.speed * dt)

## Many copies of one model (a region's trees): [x, y, z, yaw degrees, scale] each, one MultiMesh per mesh.
func _add_instances(parent: Node3D, rel: String, list: Array, mats: Dictionary, scope: String) -> void:
	var n := A.glb(rel)
	if n == null:
		return
	for mi in n.find_children("*", "MeshInstance3D", true, false):
		var src := mi as MeshInstance3D
		var mesh: Mesh = src.mesh.duplicate()
		var shadow_only := true
		for i in mesh.get_surface_count():
			var nm := String(mesh.surface_get_material(i).resource_name) if mesh.surface_get_material(i) else String(src.name)
			if String((mats.get(nm, {}) as Dictionary).get("shader", "")) == "FieldShadowOnlyShader":
				mesh.surface_set_material(i, StandardMaterial3D.new())
				continue
			shadow_only = false
			var sm := _material(scope, nm, mats)
			if sm:
				mesh.surface_set_material(i, sm)
		var local := src.transform
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.mesh = mesh
		mm.instance_count = list.size()
		for k in list.size():
			var p: Array = list[k]
			var b := Basis(Vector3.UP, deg_to_rad(float(p[3]))).scaled(Vector3.ONE * float(p[4]))
			mm.set_instance_transform(k, Transform3D(b, Vector3(p[0], p[1], p[2])) * local)
		var mmi := MultiMeshInstance3D.new()
		mmi.multimesh = mm
		if shadow_only:
			mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY
		parent.add_child(mmi)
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
	for t in _trees:
		if not t.cut and Vector2(x - t.pos.x, z - t.pos.z).length() < TREE_R:
			return false
	for r in _rocks:
		if absf(x - r.pos.x) < ROCK_HALF and absf(z - r.pos.z) < ROCK_HALF:
			return false
	for r in _smash:
		if not r.broken and Vector2(x - r.pos.x, z - r.pos.z).length() < SMASH_R:
			return false
	for id in chunks:
		var c: Dictionary = chunks[id]
		var k := _cell(c, x, z)
		if k >= 0 and _can_stand(int((c.walk as PackedByteArray)[k])):
			return true
	return false

## The points a scripted walk goes through from `from` to `to` on the loaded walk grids (PkPath: AStar, never through a
## wall, ending on open floor joined to where you stand). Placed things (uncut trees, boulders, unbroken rocks) block too.
func walk_path(from: Vector3, to: Vector3) -> PackedVector3Array:
	var grids: Array = []
	for id in chunks:
		if (chunks[id] as Dictionary).has("walk"):
			grids.append(chunks[id])
	return PkPath.find(grids, from, to, pos, _placed_block)

func snap_spot(p: Vector3) -> Vector3:
	var grids: Array = []
	for id in chunks:
		if (chunks[id] as Dictionary).has("walk"):
			grids.append(chunks[id])
	return PkPath.snap(grids, p, pos)

## Where a battle Pokémon can stand: open floor joined to you with `room` metres clear round it (RtBattle asks this for
## send-out spots and anyone stuck at the start).
func battle_spot(p: Vector3, room: float) -> Vector3:
	var grids: Array = []
	for id in chunks:
		if (chunks[id] as Dictionary).has("walk"):
			grids.append(chunks[id])
	return PkPath.snap(grids, p, pos, room, _placed_block)

func _placed_block(x: float, z: float) -> bool:
	for t in _trees:
		if not t.cut and Vector2(x - t.pos.x, z - t.pos.z).length() < TREE_R:
			return true
	for r in _rocks:
		if absf(x - r.pos.x) < ROCK_HALF and absf(z - r.pos.z) < ROCK_HALF:
			return true
	for r in _smash:
		if not r.broken and Vector2(x - r.pos.x, z - r.pos.z).length() < SMASH_R:
			return true
	return false

## Walk-grid values: 1 ground, 2 ledge, 3 water, 4 shore (tools/lge_field.py walk_grid). On foot only 1; on Sea Skim 3 / 4.
func _can_stand(v: int) -> bool:
	if surfing:
		return v == 3 or v == 4
	return v == 1 or v == ICE or (v == CLIMB and _climb_ok)

## HGSS's Rock Climb walls (walk value 10, tools/kit/hgss_rooms.py / compose_region.py): walked up and down while a party
## Pokémon can climb (PkAbilities "climb"; checked twice a second, walkable() runs too often to ask each time).
const CLIMB := 10
var _climb_ok := false
var _climb_t := 0.0

func height_at(x: float, z: float) -> float:
	for id in chunks:
		var c: Dictionary = chunks[id]
		var k := _cell(c, x, z)
		if k >= 0 and _can_stand(int((c.walk as PackedByteArray)[k])):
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
	var dz := signf(moving.z) if absf(moving.z) > 0.3 else 0.0
	if dz == 0.0 and absf(moving.x) <= 0.3:
		return
	for d in _doors():
		var dp := Vector3(d.pos[0], 0, d.pos[2])
		var dist := Vector2(dp.x - pos.x, dp.z - pos.z).length()
		if dist > 1.1:
			continue
		var dest := String(d.get("dest", ""))
		if dest == "":
			continue
		var to := _door_to(d)
		var dreg := String(d.get("region", region))
		if dreg != region:
			# into another region (the League Reception Gate, tools/kit/land_link.py): a gate front outdoors leads into
			# the other region's room; a side door of the room leads out into the other region's outdoors
			var sx := absf(moving.x) > 0.3 and (dp.x - pos.x) * signf(moving.x) > -0.2
			var inward := (dz != 0.0 and (dp.z - pos.z) * dz > -0.2) or (bool(d.get("side", false)) and sx)
			if key != "world" and bool(d.get("side", false)):
				inward = absf(moving.x) > 0.3 and (dp.x - _room_middle_x()) * signf(moving.x) > 0.0
			if not inward or to == Vector3.INF:
				continue
			se("lge_door_open" if key == "world" else "lge_door_close")
			region = dreg
			var face := (PI if dz < 0.0 else 0.0) if key == "world" else _away(d)
			if key == "world" and bool(d.get("side", false)):
				face = -PI / 2 if moving.x < 0.0 else PI / 2
			if d.has("face"):
				face = float(d.face)
			_go(dest if key == "world" else "world", to, face)
			return
		if key == "world":
			# into a building: walking toward its door (north into town buildings; either way into a gate / cave)
			var side := bool(d.get("side", false)) and absf(moving.x) > 0.3 and (dp.x - pos.x) * signf(moving.x) > -0.2
			if rooms().has(dest) and ((dz != 0.0 and (dp.z - pos.z) * dz > -0.2) or side):
				if _door_locked(dest, d, moving):
					return
				se("lge_door_open")
				_go(dest, to if to != Vector3.INF else _room_arrival(dest, _area_at(dp), dz), PI if dz < 0.0 else 0.0)
				return
		elif _is_outside(dest):
			# out: walking through the exit away from the room's middle (south out of a house; a gate's far side too)
			if dz != 0.0 and (dp.z - _room_middle_z()) * dz > 0.0:
				se("lge_door_close")
				_go("world", to if to != Vector3.INF else _town_arrival(key, dest, dp, dz), 0.0 if dz > 0.0 else PI)
				return
		elif dest != key and rooms().has(dest):
			# a room leading to another room (the Underground Path's stairs down to its tunnel): step onto it
			if dist <= 0.8 and to != Vector3.INF:
				se("lge_stairs")
				_go(dest, to, heading)
				return
		elif dest == key:
			# stairs / a cave's ladders: step onto them (Let's Go names the exact spot they lead to)
			if dist > 0.7:
				continue
			if _door_locked(dest, d, moving):
				return
			if to != Vector3.INF:
				se("lge_stairs")
				_go(key, to, heading)
				return
			for o in map.get("doors", []):
				if o != d and String(o.get("dest", "")) == key:
					se("lge_stairs")
					_go(key, Vector3(o.pos[0], 0, o.pos[2] + 1.0), 0.0)
					return

## Where a door leads, in this scene's coordinates (Let's Go's own target: rooms in their own space, the outside in its
## area's space + the area's place in the world), or INF when the data has none.
func _door_to(d: Dictionary) -> Vector3:
	var t: Array = d.get("to", [])
	if t.size() < 3 or (float(t[0]) == 0.0 and float(t[2]) == 0.0):
		return Vector3.INF
	var p := Vector3(t[0], 0, t[2])
	if String(d.get("region", region)) != region:
		return p
	var dest := String(d.get("dest", ""))
	if _is_outside(dest):
		var off: Array = (index.get("offsets", {}) as Dictionary).get(dest, [])
		if off.size() < 2:
			return Vector3.INF
		p += Vector3(float(off[0]) * 0.01, 0, float(off[1]) * 0.01)
	return p

## A cross-region door's own target is already in the other region's coordinates.
## (_door_to's offsets are this region's.)
func _room_middle_x() -> float:
	var fl: Array = map.get("floors", [])
	if fl.is_empty():
		return 0.0
	return (float(fl[0].lo[0]) + float(fl[0].hi[0])) * 0.5

## Facing on the far side of a door: the way its outdoor front points (rot y, degrees; 0 = +z, south).
func _away(d: Dictionary) -> float:
	var r: Array = d.get("to_rot", [])
	return deg_to_rad(float(r[1])) if r.size() >= 2 else 0.0

static func _is_outside(dest: String) -> bool:
	return dest.begins_with("area") or dest == "forest"

func rooms() -> Array:
	return index.get("rooms", ROOMS)

## The Let's Go area of the world chunk a point is in ("area02", "forest" ...).
func _area_at(p: Vector3) -> String:
	var any := ""
	for id in chunks:
		var c: Dictionary = chunks[id]
		var k := _cell(c, p.x, p.z)
		if k < 0:
			continue
		var ar := String((index.chunks.get(id, {}) as Dictionary).get("area", ""))
		if int((c.walk as PackedByteArray)[k]) >= 1:
			return ar                    # the chunk you're standing on (grids overlap at their edges)
		if any == "":
			any = ar
	return any

func _room_middle_z() -> float:
	var ds: Array = map.get("doors", [])
	var outs := ds.filter(func(d): return _is_outside(String(d.get("dest", ""))))
	if outs.size() < 2:
		return -1e6 if outs.is_empty() else float(outs[0].pos[2]) - 3.0     # one exit: the room lies north of it
	var z := 0.0
	for d in outs:
		z += float(d.pos[2])
	return z / outs.size()

## Into a room: at its exit toward the area you came from, one step in, the way you were walking.
func _room_arrival(room: String, from_area := "", dz := -1.0) -> Vector3:
	var j = JSON.parse_string(FileAccess.get_file_as_string(A.path(room + "/map.json")))
	if typeof(j) == TYPE_DICTIONARY:
		var best = null
		for d in j.get("doors", []):
			var dd := String(d.get("dest", ""))
			if _is_outside(dd) and (best == null or dd == from_area):
				best = d
		if best != null:
			return Vector3(best.pos[0], 0, best.pos[2] + 1.3 * signf(dz if dz != 0.0 else -1.0))
		var ds: Array = j.get("doors", [])
		if not ds.is_empty():          # no way outside (the Rocket Hideout): open floor by its first door, not (0, 0)
			return open_spot(j, Vector3(float(ds[0].pos[0]), 0, float(ds[0].pos[2])))
	return Vector3.ZERO

## Out of a room through an exit into `area`: the world door of this room in that area nearest `near` (a gate has one
## on each side), one step on the way you were walking.
func _town_arrival(room: String, area := "", near := Vector3.INF, dz := 1.0) -> Vector3:
	var best := Vector3.INF
	var bestd := INF
	for id in index.get("chunks", {}):
		var c: Dictionary = index.chunks[id]
		if not (c.get("doors", []) as Array).has(room):
			continue
		if area != "" and String(c.get("area", "")) != area:
			continue
		var j = JSON.parse_string(FileAccess.get_file_as_string(A.path("%s/%s/chunk.json" % [region, id])))
		if typeof(j) != TYPE_DICTIONARY:
			continue
		for d in j.get("doors", []):
			if String(d.get("dest", "")) == room:
				var p := Vector3(d.pos[0], 0, d.pos[2])
				var k := 0.0 if near == Vector3.INF else p.distance_to(near)
				if k < bestd:
					bestd = k
					best = p
	if best == Vector3.INF:
		return _spawn()
	return best + Vector3(0, 0, 1.3 * signf(dz))

func _go(to: String, at: Vector3, face: float, say: Array = []) -> void:
	out_back(true)
	_fading = true
	var tw := create_tween()
	tw.tween_property(_fade, "color:a", 1.0, 0.25)
	await tw.finished
	if to == key and region == _loaded_region:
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
	start = {"gender": gender, "map": to, "arrive": [at.x, 0, at.z], "heading": face, "region": region}
	if not say.is_empty():
		start["say"] = say
	key = to
	inside = "" if to == "world" else to
	pos = at
	save()
	get_tree().reload_current_scene()

# --- per frame ----------------------------------------------------------------------------------------------------------

func _play(n: String, speed := 1.0) -> void:
	if out != null and out.active:
		return                     # your Pokémon is out: PkOut walks the trainer (_play_hero)
	_play_hero(n, speed)

func _play_hero(n: String, speed := 1.0) -> void:
	if anim == null or not anim.has_animation(n):
		return
	if _state != n:
		anim.play(n, 0.15)
		_state = n
	anim.speed_scale = speed

func _physics_process(dt: float) -> void:
	if not _ready_done:
		return
	_spin_step(dt)
	if net != null:
		net.send_state(_net_state())
		if _chat_ui != null:
			_chat_ui.visible = not hud_hidden()
	if events != null and not _hopping:
		events.tick()
	if out != null and out.active and (battle != null or _busy or _fading or TouchControls.covered() or riding != "" \
			or surfing or (events != null and events.running)):
		out.back()                    # a menu, talk, battle, scene or mount: your Pokémon comes back (pk_out.gd)
	if not _after_battle.is_empty() and battle == null and not _fading:
		var ab: Array = _after_battle
		_after_battle = []
		_go(String(ab[0]), ab[1], 0.0)
		return
	_push_cd = maxf(0.0, _push_cd - dt)
	_climb_t -= dt
	if _climb_t <= 0.0:
		_climb_t = 0.5
		_climb_ok = not PkAbilities.who("climb").is_empty()
	var v := TouchControls.vector() if not _busy and not _hopping and not piloting() else Vector2.ZERO
	if _slide_to != Vector3.INF:
		_slide_step(dt)
	elif _hopping:
		pass
	elif v.length() > 0.1 and not _fading:
		var run := TouchControls.running()
		var dir := Vector3(v.x, 0, v.y).normalized().rotated(Vector3.UP, cam_yaw)   # screen up = away from the camera
		var sp := (RUN_SPEED if run else WALK_SPEED) * minf(v.length() * 1.25, 1.0) * (SKIM_SPEED if surfing else 1.0) \
			* (RIDE_SPEED if riding == "land" else 1.0)
		var step := dir * sp * dt
		if surfing and not _skim_busy and _cell_val(pos.x + dir.x * 0.6, pos.z + dir.z * 0.6) == 1:
			_skim_off(dir)
		var moved := false
		if not surfing and _ice_start(dir):
			step = Vector3.ZERO
		elif walkable(pos.x + step.x, pos.z):
			pos.x += step.x
			moved = true
		if step != Vector3.ZERO and walkable(pos.x, pos.z + step.z):
			pos.z += step.z
			moved = moved or absf(step.z) > 0.0
		if _slide_to != Vector3.INF:
			moved = true
		if _push_on.has(key) and not walkable(pos.x + dir.x * 0.25, pos.z + dir.z * 0.25):
			var rk := _rock_ahead()
			if not rk.is_empty():
				_push_rock(rk)
		if not moved or _ledge_ahead(dir):
			_try_hop(dir)
		heading = lerp_angle(heading, atan2(dir.x, dir.z), minf(1.0, dt * 14.0))
		if _ride != null:
			_ride_anim(true)
		else:
			_play("run" if run else "walk", sp / (RUN_SPEED if run else WALK_SPEED))
		_check_doors(dir)
		if surfing and not _skim_busy and key == "world":
			_check_sea_links()
		_grass_steps(dt, "lge_run_grass" if run else "lge_walk_grass")
	elif not _hopping and not piloting() and not scripted_walk:   # RtBattle / PkEvents walk you themselves
		if _ride != null:
			if not _airborne:
				_ride_anim(false)
		else:
			_play("idle")
		_grass_steps(dt, "")
	if not _hopping and not _airborne:
		pos.y = lerpf(pos.y, height_at(pos.x, pos.z), minf(1.0, dt * 12.0))
	player.position = pos
	player.rotation.y = heading
	if out != null and out.active:
		out.step(dt)                  # pos is your Pokémon: it's drawn there, the trainer on its trail
	if _ride != null:
		_ride.position = pos + Vector3(0, _ride_float, 0)
		if _ride_tilt != 0.0:
			_ride.basis = (Basis(Vector3.UP, heading) * Basis(Vector3.RIGHT, deg_to_rad(_ride_tilt))).scaled(_ride.scale)
		else:
			_ride.rotation.y = heading
		if not _ride_native and _seat_bone >= 0 and is_instance_valid(_seat_sk):
			var o: Vector3 = _ride.global_transform * (_seat_rel * _seat_sk.get_bone_global_pose(_seat_bone).origin)
			var at := o + Vector3(0, _seat_up, 0) - Basis(Vector3.UP, heading) * (RIDE_HIP[_ride_m] as Vector3)
			if _ride_tilt != 0.0:          # leaning flyers turn about the seat: you stay put (0.9 m up), it moves under you
				var want := pos + Vector3(0, 0.9, 0)
				_ride.position += want - at
				at = want
			player.position = at
			_ride_lift = player.position.y - pos.y
		else:
			player.position.y += _ride_lift
	_place_camera(false, dt)
	_see_through()
	_save_t += dt
	if _save_t > 3.0:
		_save_t = 0.0
		save()
	_stream_t += dt
	if key == "world" and _stream_t > 0.5:
		_stream_t = 0.0
		_stream()
	if key == "world" or map.has("floors"):
		_wild_tick(dt)
	_people_tick(dt)
	_music_t -= dt
	if _music_t <= 0.0:
		_music_t = 1.0
		_music_here()
		_visit()
	_guide_t -= dt
	if _guide_t <= 0.0:
		_guide_t = 0.25
		_mount_guides()

var _talk_with: Node3D = null      # while talking: the camera frames you and them side by side

func _place_camera(snap: bool, dt := 0.0) -> void:
	if events != null and events.running and battle == null and not _scene_members().is_empty():
		_scene_camera(dt)                    # a story scene: one steady shot of everyone in it
		_cam_blend = 0.0
		return
	_scene_key = Vector4.INF
	if _talk_with != null and is_instance_valid(_talk_with) and _talk_with.global_position.distance_to(pos) < 14.0:
		_talk_camera(dt)
		_cam_blend = 0.0
		return
	if absf(yaw - _yaw_seen) > 0.001:       # RtBattle turned the camera (toward the foe, lock-on)
		cam_yaw = deg_to_rad(yaw)
	_cam_pad(dt)
	_cam_clamp()
	yaw = rad_to_deg(cam_yaw)
	_yaw_seen = yaw
	_cam_touch = 0 if not _cam_fingers.is_empty() else -1     # RtBattle stops its turn when you touch the camera
	_auto_turn(dt)
	var target := cam_point()
	var inside := key != "world"
	# Legends Z-A's feel (Wayfarer's sv_field): the wanted yaw / tilt / zoom follow the finger or stick at once, the camera
	# eases toward them (ZA_RESOLVE 10 a second), the look-at point follows you smoothly, and the pull-in distance eases in
	# quickly and back out slowly, so nothing snaps or jitters.
	var e := 1.0 if snap or dt >= 1.0 else 1.0 - exp(-ZA_RESOLVE * dt)
	if snap or _c_target == Vector3.INF:
		_c_yaw = cam_yaw
		_c_tilt = cam_tilt
		_c_zoom = cam_zoom
		_c_target = target
	else:
		_c_yaw += wrapf(cam_yaw - _c_yaw, -PI, PI) * e
		_c_tilt = lerpf(_c_tilt, cam_tilt, e)
		_c_zoom = lerpf(_c_zoom, cam_zoom, e)
		_c_target = target if _airborne else _c_target.lerp(target, 1.0 - exp(-ZA_FOLLOW * dt))
	_out_k = move_toward(_out_k, 1.0 if out_on() else 0.0, dt * 2.0 if not snap else 1.0)
	var dist := (CAM_DIST_IN if inside else CAM_DIST) * _c_zoom * lerpf(1.0, out.cam_zoom() if out != null else 1.0, _out_k)
	var base_p := (CAM_PITCH_IN if inside else CAM_PITCH) + _c_tilt
	# a roof or a cliff between you and the camera: rather than ending up in your face, the camera rises over it (the
	# lowest extra tilt, 6 degree steps up to 80 degrees, that keeps most of the distance), eased (OURS)
	var lift := 0.0
	if not _airborne:
		var b0 := deg_to_rad(base_p)
		if _cam_room(_c_target, Vector3(sin(_c_yaw) * cos(b0), sin(b0), cos(_c_yaw) * cos(b0)), dist) < dist * 0.7:
			var a := base_p + 6.0
			while a <= 80.0:
				var ar := deg_to_rad(a)
				if _cam_room(_c_target, Vector3(sin(_c_yaw) * cos(ar), sin(ar), cos(_c_yaw) * cos(ar)), dist) >= dist * 0.7:
					lift = a - base_p
					break
				a += 6.0
	_c_lift = lift if snap else lerpf(_c_lift, lift, 1.0 - exp(-ZA_RESOLVE * 0.5 * dt))
	var p := deg_to_rad(minf(base_p + _c_lift, 82.0))
	var back := Vector3(sin(_c_yaw) * cos(p), sin(p), cos(_c_yaw) * cos(p))
	var want_d := dist if _airborne else _cam_room(_c_target, back, dist)     # Sky Dash: nothing up there to pull in for
	if snap or _c_dist < 0.0:
		_c_dist = want_d
	else:
		var rate := ZA_RESOLVE if want_d < _c_dist else ZA_RESOLVE * 0.35      # in fast, out gently
		_c_dist = lerpf(_c_dist, want_d, 1.0 - exp(-rate * dt))
	var goal := _c_target + back * _c_dist
	if _cam_blend < 1.0 and not snap and dt < 1.0:      # coming back from the talk camera: ease over half a second
		_cam_blend = minf(1.0, _cam_blend + dt * 2.0)
		cam.position = cam.position.lerp(goal, 1.0 - exp(-ZA_RESOLVE * dt))
		cam.look_at(_c_target, Vector3.UP)
	else:
		_cam_blend = 1.0
		cam.position = goal
		cam.look_at(_c_target, Vector3.UP)
	if _dark != null:
		_dark_follow()

const ZA_RESOLVE := 10.0           # Legends Z-A's camera ease (Wayfarer sv_field.gd ZA_RESOLVE)
const ZA_FOLLOW := 14.0            # how fast the look-at point follows you (OURS: smooths steps and hops)
const ZA_YAW_SPEED := 120.0        # Z-A: degrees a second on the right stick
const ZA_PITCH_SPEED := 75.0
const ZA_AUTO_YAW := 67.5          # Z-A: swings behind you at this speed...
const ZA_AUTO_WAIT := 0.7          # ...once you've left the camera alone this long...
const ZA_MOVE_TOL := 0.35          # ...and walked this far
const TURN_DEG := 0.35             # degrees of turn per pixel dragged at 1080 px (Wayfarer's TURN): the drag follows 1:1
var _c_yaw := 0.0
var _c_tilt := 0.0
var _c_zoom := 1.0
var _cam_blend := 1.0
var _c_dist := -1.0
var _c_lift := 0.0                 # extra tilt the camera takes to clear a roof (degrees)
var _c_target := Vector3.INF
var _moved := 0.0
var _cam_last := Vector3.INF
var _cam_free := false             # you've turned the camera yourself (Let's Go's fixed view until then)

## Z-A's auto-turn: once you've walked 0.35 m without touching the camera for 0.7 s, it swings round behind you. Only after
## you've turned the camera yourself: Let's Go's own view (the default) never moves on its own (owner's ask).
func _auto_turn(dt: float) -> void:
	if dt >= 1.0:
		return
	_since_turn += dt
	if _cam_last != Vector3.INF:
		_moved += Vector2(pos.x - _cam_last.x, pos.z - _cam_last.z).length()
	_cam_last = pos
	if not _cam_free or not _cam_fingers.is_empty() or _since_turn < ZA_AUTO_WAIT or _moved < ZA_MOVE_TOL \
			or battle != null or key != "world":
		return
	if TouchControls.vector().length() < 0.15:
		_moved = 0.0
		return
	var behind := heading + PI
	var diff := wrapf(behind - cam_yaw, -PI, PI)
	var step := deg_to_rad(ZA_AUTO_YAW) * dt * minf(1.0, absf(diff) / deg_to_rad(45.0))
	cam_yaw += clampf(diff, -step, step)

func _cam_turned() -> void:
	_since_turn = 0.0
	_moved = 0.0
	_cam_free = true

# --- the player's camera (owner's ask): Let's Go's view is the default; drag the right half / a second finger to turn and
# tilt, pinch to zoom, double tap to reset; gamepad right stick turns / tilts, clicking it resets. Limits are OURS. -------

static var cam_yaw := 0.0          # radians round the player (0 = Let's Go's view from the south)
static var cam_tilt := 0.0         # degrees added to the default pitch
static var cam_zoom := 1.0         # x the default distance
const CAM_TILT := [-25.0, 30.0]    # outdoors: 15 .. 70 degrees below the horizon
const CAM_TILT_IN := [-14.0, 16.0] # rooms: tighter
const CAM_ZOOM := [0.5, 1.6]
const CAM_ZOOM_IN := [0.65, 1.1]
const CAM_YAW_IN := 0.6            # rooms: +- 34 degrees (their open side faces the default camera)
var _cam_fingers := {}               # index -> position, touches that aren't the stick or a button
var _cam_pinch := 0.0
var _cam_tap_t := -10.0
var _cam_tap_at := Vector2.ZERO
var _cam_moved := 0.0

func cam_reset() -> void:
	cam_yaw = 0.0
	cam_tilt = 0.0
	cam_zoom = 1.0
	_cam_free = false

func _cam_clamp() -> void:
	var inside := key != "world"
	var t: Array = CAM_TILT_IN if inside else CAM_TILT
	var z: Array = CAM_ZOOM_IN if inside else CAM_ZOOM
	cam_tilt = clampf(cam_tilt, t[0], t[1])
	cam_zoom = clampf(cam_zoom, z[0], z[1])
	cam_yaw = wrapf(cam_yaw, -PI, PI)
	if inside:
		cam_yaw = clampf(cam_yaw, -CAM_YAW_IN, CAM_YAW_IN)

func _cam_pad(dt: float) -> void:
	if _busy or battle != null:
		return
	var rx := Input.get_joy_axis(0, JOY_AXIS_RIGHT_X)
	var ry := Input.get_joy_axis(0, JOY_AXIS_RIGHT_Y)
	if absf(rx) > 0.2:
		cam_yaw -= rx * deg_to_rad(ZA_YAW_SPEED) * dt
		_cam_turned()
	if absf(ry) > 0.2:
		cam_tilt += ry * ZA_PITCH_SPEED * dt
		_cam_turned()

## Pulls the camera in (as Wayfarer's sv_field does) where the line to it would pass under the ground, or through a low
## block (a blocked walk-grid cell with the line under 1.2 m over the ground there). The walk grid has no heights for walls
## and also blocks water, ledges and invisible edges, so a higher test pulled the camera into your face; roofs it can't see.
func _cam_room(target: Vector3, back: Vector3, dist: float) -> float:
	var d := 0.6
	while d <= dist:
		var q := target + back * d
		if _cam_solid(q, d * Vector2(back.x, back.z).length()):
			return maxf(0.6, d - 0.3)       # the ground, a wall, a roof / cliff, furniture, or a battling Pokémon
		d += 0.25
	return dist

## The highest solid surface over a point (houses' roofs, cliffs; tools/lge_roofs.py), -INF where no chunk says.
func roof_at(x: float, z: float) -> float:
	var best := -INF
	for id in chunks:
		var c: Dictionary = chunks[id]
		if not c.has("rtop"):
			continue
		var i := int(floor((x - c.ro.x) / c.rcell))
		var j := int(floor((z - c.ro.y) / c.rcell))
		if i < 0 or j < 0 or i >= c.rw or j >= c.rh:
			continue
		var v := (c.rtop as PackedByteArray).decode_u16((j * c.rw + i) * 2)
		if v > 0:
			best = maxf(best, (float(v) - 1000.0) / 10.0)
	return best

## The walk grid's value under a point: -1 off every grid, else 0 blocked / 1 walkable / 2 ledge.
func _cell_any(x: float, z: float) -> int:
	var seen := false
	for id in chunks:
		var c: Dictionary = chunks[id]
		var k := _cell(c, x, z)
		if k < 0:
			continue
		var v := int((c.walk as PackedByteArray)[k])
		if v >= 1:
			return v
		seen = true
	return 0 if seen else -1

func _unhandled_input(e: InputEvent) -> void:
	if not _ready_done or UpdateUI.open or (_box != null and _box.visible) or _menu != null:
		return
	if e is InputEventJoypadButton and e.pressed and e.button_index == JOY_BUTTON_RIGHT_STICK:
		cam_reset()
		return
	if e is InputEventScreenTouch:
		var t := e as InputEventScreenTouch
		if t.index == TouchControls.stick_touch():
			return
		if t.pressed:
			_cam_fingers[t.index] = t.position
			_cam_moved = 0.0
			_cam_pinch = _pinch_len()          # a second finger starts a fresh pinch: no jump
		else:
			_cam_fingers.erase(t.index)
			_cam_pinch = _pinch_len()          # lifting one: the other carries on dragging from where it is
			if _cam_moved < 12.0 and _cam_fingers.is_empty():
				var now := Time.get_ticks_msec() / 1000.0
				if now - _cam_tap_t < 0.35 and t.position.distance_to(_cam_tap_at) < 80.0:
					cam_reset()
					_cam_tap_t = -10.0
				else:
					_cam_tap_t = now
					_cam_tap_at = t.position
	elif e is InputEventScreenDrag:
		var d := e as InputEventScreenDrag
		if not _cam_fingers.has(d.index):
			return
		_cam_fingers[d.index] = d.position
		_cam_moved += d.relative.length()
		if _cam_fingers.size() >= 2:
			var l := _pinch_len()
			if _cam_pinch > 1.0 and l > 1.0:
				cam_zoom *= _cam_pinch / l          # the wanted zoom; the camera eases to it (_place_camera)
				_cam_turned()
			_cam_pinch = l
		else:
			var vs := get_viewport().get_visible_rect().size
			var k := TURN_DEG * 1080.0 / maxf(1.0, minf(vs.x, vs.y))
			cam_yaw -= deg_to_rad(d.relative.x * k)
			cam_tilt += d.relative.y * k * ZA_PITCH_SPEED / ZA_YAW_SPEED
			_cam_turned()

func _pinch_len() -> float:
	var ps := _cam_fingers.values()
	return (ps[0] as Vector2).distance_to(ps[1]) if ps.size() >= 2 else 0.0

## Talking: the camera turns side-on to the pair (perpendicular to the line between you, on the side nearer the usual
## camera), lower and closer, so the two stand side by side as Wayfarer frames a talk. OUR framing (Let's Go's talk camera
## isn't decoded).
func _talk_camera(dt: float) -> void:
	var o: Vector3 = _talk_with.global_position
	var d := Vector2(o.x - pos.x, o.z - pos.z)
	var n := Vector2(-d.y, d.x).normalized() if d.length() > 0.05 else Vector2(0, 1)
	if n.y < 0.0:
		n = -n                                   # the south side, where the field camera is
	var mid := (pos + o) * 0.5 + Vector3(0, 1.0, 0)
	var dist := maxf(3.6, d.length() * 1.4 + 2.6)
	# a clear spot (owner's recording, 16 Dec 2026: the bedroom / lab talks put the camera behind a wardrobe, inside a
	# wall or a pillar): picked once per conversation and again when either of you moves, OURS
	if _talk_spot_key != _talk_with or _talk_spot_mid.distance_to(mid) > 0.5:
		_talk_spot_key = _talk_with
		_talk_spot_mid = mid
		_talk_spot = _clear_spot(mid, n, dist)
	var want := _talk_spot
	cam.position = cam.position.lerp(want, minf(1.0, dt * 5.0)) if dt > 0.0 else want
	cam.look_at(mid, Vector3.UP)

## Everyone on stage in a story scene (PkEvents' cast that's visible and within 9 m of you), as standing points.
## The way someone in a scene faces (you: your heading; the cast: their model's front, +z), flat.
func _facing_at(q: Vector3) -> Vector3:
	if Vector2(q.x - pos.x, q.z - pos.z).length() < 0.05:
		return Vector3(sin(heading), 0, cos(heading))
	if events != null:
		for n in events._cast.values():
			var nd = n.get("node")
			if nd != null and is_instance_valid(nd):
				var p2: Vector3 = (nd as Node3D).global_position
				if Vector2(p2.x - q.x, p2.z - q.z).length() < 0.05:
					var r := (nd as Node3D).global_rotation.y
					return Vector3(sin(r), 0, cos(r))
	return Vector3.ZERO

func _scene_members() -> Array:
	var out: Array = []
	for n in events._cast.values():
		var nd = n.get("node")
		if nd == null or not is_instance_valid(nd) or not (nd as Node3D).is_visible_in_tree():
			continue
		var q: Vector3 = (nd as Node3D).global_position - Vector3(0, float(n.get("off", 0.0)), 0)
		var d := Vector2(q.x - pos.x, q.z - pos.z).length()
		if d < 6.0 or (nd == _talk_with and d < 14.0):   # someone running off leaves the shot; the speaker never does
			out.append(q)
	return out

## The scene's shot (lab_scene, owner 17 Dec 2026: "frame each shot so both speakers are fully in view, nothing between,
## steady"): you and the cast in one frame, picked once and again only when someone has walked (the group's middle or
## width moved 0.8 m), eased there; every person must be in the frame with a margin and in clear view of the lens. OURS.
var _scene_key := Vector4.INF
var _scene_spot := Vector3.ZERO
var _scene_mid := Vector3.ZERO

func _scene_camera(dt: float) -> void:
	var pts: Array = [pos]
	pts.append_array(_scene_members())
	var lo := Vector2(INF, INF)
	var hi := Vector2(-INF, -INF)
	var c := Vector3.ZERO
	for q in pts:
		c += q
		lo = Vector2(minf(lo.x, q.x), minf(lo.y, q.z))
		hi = Vector2(maxf(hi.x, q.x), maxf(hi.y, q.z))
	c /= float(pts.size())
	var spread := (hi - lo).length()
	var key := Vector4(c.x, c.z, spread, float(pts.size()))
	if _scene_key == Vector4.INF or Vector2(key.x - _scene_key.x, key.y - _scene_key.y).length() > 0.8 \
			or absf(key.z - _scene_key.z) > 0.8 or key.w != _scene_key.w:
		_scene_key = key
		_scene_mid = c + Vector3(0, 0.9, 0)
		# the side square to the line through the group's two farthest-apart people, south first (the field's side)
		var a: Vector3 = pts[0]
		var b: Vector3 = pts[0]
		var far := -1.0
		for p1 in pts:
			for p2 in pts:
				var dd := Vector2(p1.x - p2.x, p1.z - p2.z).length()
				if dd > far:
					far = dd
					a = p1
					b = p2
		var ax := Vector2(b.x - a.x, b.z - a.z)
		var n := Vector2(-ax.y, ax.x).normalized() if ax.length() > 0.05 else Vector2(0, 1)
		if n.y < 0.0:
			n = -n
		_scene_spot = _group_spot(_scene_mid, n, maxf(3.6, spread * 1.3 + 2.4), pts, true)
		if _scene_spot == Vector3.INF and pts.size() > 2:
			# the group won't fit at a talking angle: you and whoever is speaking (else the nearest of them)
			var other: Vector3 = pts[1]
			if _talk_with != null and is_instance_valid(_talk_with):
				other = _talk_with.global_position
			else:
				for q in pts.slice(1):
					if Vector2(q.x - pos.x, q.z - pos.z).length() < Vector2(other.x - pos.x, other.z - pos.z).length():
						other = q
			var two: Array = [pos, other]
			_scene_mid = (pos + other) * 0.5 + Vector3(0, 0.9, 0)
			var ax2 := Vector2(other.x - pos.x, other.z - pos.z)
			var n2 := Vector2(-ax2.y, ax2.x).normalized() if ax2.length() > 0.05 else Vector2(0, 1)
			if n2.y < 0.0:
				n2 = -n2
			_scene_spot = _group_spot(_scene_mid, n2, maxf(3.6, ax2.length() * 1.3 + 2.4), two, true)
			if _scene_spot == Vector3.INF:     # too far apart for one shot: the speaker first, you if you fit
				_scene_mid = other + Vector3(0, 0.9, 0)
				_scene_spot = _group_spot(_scene_mid, n2, 4.2, [other, pos], false, [2.0, 1.0])
		elif _scene_spot == Vector3.INF:          # only you and one other, too far apart: them first, you if you fit
			var wts: Array = [1.0]
			for q in pts.slice(1):
				wts.append(2.0)
			_scene_spot = _group_spot(_scene_mid, n, maxf(3.6, spread * 1.3 + 2.4), pts, false, wts)
		if dt <= 0.0:
			cam.position = _scene_spot
	cam.position = cam.position.lerp(_scene_spot, minf(1.0, dt * 3.0)) if dt > 0.0 else _scene_spot
	cam.look_at(_scene_mid, Vector3.UP)

## Like _clear_spot, but every person is checked: in the frame (within 80 % of the half field of view, feet to head)
## and with a clear line from the lens to their chest; farther back first when the group doesn't fit.
func _group_spot(mid: Vector3, n: Vector2, dist: float, pts: Array, strict := false, weights := []) -> Vector3:
	var base := atan2(n.x, n.y)
	var vs := get_viewport().get_visible_rect().size
	var keep := cam.global_transform
	# a conversation's angle, as Let's Go stages its scenes: 28-40 degrees down, faces visible (owner via parent,
	# 17 Dec 2026: the lab shots looked straight down on the tops of heads)
	var pitches := [34.0, 28.0, 40.0]
	var best := Vector3.INF
	var best_score := -INF
	var found := false
	var faces: Array = []                        # which way each person faces (to prefer shots that show faces)
	for q in pts:
		faces.append(_facing_at(q))
	var best_fit_score := -INF
	for dd in [dist, dist * 1.25, dist * 1.5, dist * 1.9, dist * 2.4, dist * 0.8]:
		var fits: Array = []
		var offs := [0.0, 20.0, -20.0, 40.0, -40.0, 60.0, -60.0, 80.0, -80.0] if key != "world" else [0.0, 20.0, -20.0, 40.0, -40.0, 60.0, -60.0]
		for pitch in pitches:
			for side in [0.0, PI]:
				for off in offs:
					var ang: float = base + side + deg_to_rad(off)
					var pr := deg_to_rad(pitch)
					var back := Vector3(sin(ang) * cos(pr), sin(pr), cos(ang) * cos(pr))
					var spot: Vector3 = mid + back * dd
					if not _clear_line(mid, back, dd, true):
						continue
					cam.global_transform = Transform3D(Basis(), spot).looking_at(mid, Vector3.UP)
					var score := 0.0                     # people wholly on screen, above the talk box, in clear view
					for q in pts:
						var ok := true
						var rt: Vector3 = cam.global_transform.basis.x * 0.4      # a body's width either side
						for w3 in [q + Vector3(0, 0.05, 0) - rt, q + Vector3(0, 0.05, 0) + rt, q + Vector3(0, 1.75, 0) - rt,
								q + Vector3(0, 1.75, 0) + rt]:
							if cam.is_position_behind(w3):
								ok = false
								break
							var sp := cam.unproject_position(w3)
							if sp.x < vs.x * 0.05 or sp.x > vs.x * 0.95 or sp.y < vs.y * 0.05 or sp.y > vs.y * 0.70:
								ok = false
						if ok and _seg_clear(spot, q + Vector3(0, 1.1, 0)):
							score += float(weights[pts.find(q)]) if weights.size() == pts.size() else 1.0
					var whole := 0.0
					for wv in (weights if weights.size() == pts.size() else pts.map(func(_x): return 1.0)):
						whole += float(wv)
					var vc := _void_corners(mid.y - 0.9, vs)
					if score >= whole - 0.001:
						fits.append([spot, pitch, vc])
						continue
					score -= dd * 0.01 + pitch * 0.001 + float(vc) * 0.25         # of equal fits: nearer, lower, no void
					if score > best_score:
						best_score = score
						best = spot
		if not fits.is_empty():                 # of the shots that fit everyone: keep void out of frame, then most faces
			var best_vc := 99
			for fit in fits:
				var sp2: Vector3 = fit[0]
				var vc2 := int(fit[2])
				var fs: float = -absf(float(fit[1]) - 34.0) * 0.004 - float(vc2) * 4.0 - float(dd) * 0.02
				if key != "world" and (sp2.z - mid.z) > 0.2:
					fs += 3.0
				for k in pts.size():
					var to_cam: Vector3 = sp2 - (pts[k] as Vector3)
					to_cam.y = 0.0
					fs += maxf(0.0, (faces[k] as Vector3).dot(to_cam.normalized()))
				if fs > best_fit_score:
					best_fit_score = fs
					best = sp2
				if vc2 < best_vc:
					best_vc = vc2
			found = true
			if best_vc == 0:
				break
	cam.global_transform = keep
	if strict and not found:
		return Vector3.INF
	return best if best != Vector3.INF else _clear_spot(mid, n, dist)

## Counts how many screen-edge rays land in the black void outside an indoor room's floor and walls.
func _void_corners(floor_y: float, vs: Vector2) -> int:
	if key == "world":
		return 0
	var bad := 0
	for uv in [Vector2(0.02, 0.02), Vector2(0.50, 0.02), Vector2(0.98, 0.02), Vector2(0.02, 0.72), Vector2(0.98, 0.72)]:
		var sp := Vector2(vs.x * uv.x, vs.y * uv.y)
		var orig := cam.project_ray_origin(sp)
		var dir := cam.project_ray_normal(sp)
		if dir.y >= -0.02:
			bad += 1
			continue
		var t_floor := (floor_y - orig.y) / dir.y
		var hit_f := orig + dir * t_floor
		if t_floor <= 0.0 or _cell_any(hit_f.x, hit_f.z) <= 0:
			# Also check mid-wall height: a wall rising above the floor still fills the top edge cleanly.
			var t_wall := (floor_y + 1.5 - orig.y) / dir.y
			var hit_w := orig + dir * t_wall
			if t_wall <= 0.0 or (_cell_any(hit_w.x, hit_w.z) <= 0 and roof_at(hit_w.x, hit_w.z) == -INF):
				bad += 1
	return bad

## Nothing solid between the lens at `a` and the point `b` (sampled every 0.2 m, the last 0.5 m before b not checked).
func _seg_clear(a: Vector3, b: Vector3) -> bool:
	var d := b - a
	var L := d.length()
	var t := 0.0
	while t < L - 0.5:
		var q := a + d * (t / L)
		if _cam_solid(q, Vector2(q.x - b.x, q.z - b.z).length(), true):
			return false
		t += 0.2
	return true

var _talk_spot_key: Node3D = null
var _talk_spot_mid := Vector3.INF
var _talk_spot := Vector3.ZERO

## A camera spot looking at `mid` with nothing solid in between (the roof grids, tools/lge_roofs.py; both battle Pokémon):
## first the asked side at 22 degrees, then swinging round (up to 75 degrees either way, then the far side), tilting up,
## and coming closer; the last resort is straight above.
func _clear_spot(mid: Vector3, n: Vector2, dist: float) -> Vector3:
	var base := atan2(n.x, n.y)
	for dd in [dist, dist * 0.8, 2.6, 2.0]:
		for pitch in [22.0, 35.0, 50.0, 65.0]:
			for side in [0.0, PI]:
				for off in [0.0, 25.0, -25.0, 50.0, -50.0, 75.0, -75.0]:
					var a: float = base + side + deg_to_rad(off)
					var p := deg_to_rad(pitch)
					var back := Vector3(sin(a) * cos(p), sin(p), cos(a) * cos(p))
					if _clear_line(mid, back, dd):
						return mid + back * dd
	return mid + Vector3(0, 1, 0.15).normalized() * 2.0

func _clear_line(from: Vector3, dir: Vector3, dist: float, scene := false) -> bool:
	var d := 0.6
	while d <= dist + 0.3:
		var q := from + dir * d
		if _cam_solid(q, d * Vector2(dir.x, dir.z).length(), scene):
			return false
		d += 0.2
	return true

## A camera point inside something: under the ground, low over a blocked cell, inside a roof / wall / piece of furniture
## (not within 1.2 m of the look-at point: an eave or a shelf over you), or inside a battling Pokémon.
func _cam_solid(q: Vector3, flat: float, scene := false) -> bool:
	var g := height_at(q.x, q.z)
	if q.y < g + 0.35:
		return true
	var rf := roof_at(q.x, q.z) if scene else -INF
	if scene:                                  # a scene shot may pass over a hedge / counter, not through a wall / bush
		if rf > -INF and q.y < rf + 0.3:
			return true
		var cv := _cell_any(q.x, q.z)
		if q.y < g + 1.0 and cv == 0:
			return true
		if key != "world" and cv <= 0 and rf == -INF and q.z <= pos.z:
			return true                          # a room: stay inside the north/side walls, allow the south cutaway side
	elif q.y < g + 1.2 and _cell_any(q.x, q.z) == 0:
		return true
	if flat > 1.2 and q.y < roof_at(q.x, q.z) + 0.4:
		return true
	var b = battle
	if b != null and is_instance_valid(b):
		for side in [["me_node", "me_h", "me_off"], ["foe_node", "foe_h", "foe_off"]]:
			var nd = b.get(side[0])
			if nd != null and is_instance_valid(nd):
				var h := float(b.get(side[1]))
				var c: Vector3 = (nd as Node3D).global_position - Vector3(0, float(b.get(side[2])), 0) + Vector3(0, h * 0.5, 0)
				if q.distance_to(c) < maxf(0.6, h * 0.75):
					return true
	return false

# --- people (tools/lge_people.py: Let's Go's spots, models and lines) ------------------------------------------------

var people: Array = []            # [{node, data, anim, home}]
var _box: ZaMsgBox
var _pages: Array = []
var _talking := {}
var _ah_layer: CanvasLayer
var _ah: Ui2d
var _ah_btn: Button
var _ah_slot := ""
var _ah_point := Vector3.ZERO
var _ah_cb := Callable()
var _ah_w := 120.0
var _watching := {}                # a trainer who has seen you and is walking up

## A sign in front of you (chunk / room "signs": [{pos, lines}], the region kit writes them with the game's own words).
func _sign_ahead(fwd: Vector2) -> Dictionary:
	var list: Array = []
	if key != "world":
		list = map.get("signs", [])
	else:
		for id in chunks:
			list.append_array((chunks[id].data as Dictionary).get("signs", []))
	var best := {}
	var bd := 1.4
	for sg in list:
		var sp: Array = sg.pos
		var to := Vector2(float(sp[0]) - pos.x, float(sp[2]) - pos.z)
		var d := to.length()
		if d < bd and (d < 0.5 or fwd.dot(to.normalized()) > 0.4):
			bd = d
			best = sg
	return best

func _add_person(parent: Node3D, p: Dictionary) -> void:
	if not p.has("model"):
		return                    # a bare Let's Go spot nobody has been placed on yet (towns past Route 1)
	_load_story()
	if not PkEvents.person_ok(_story, String(parent.name), p):
		return                    # not at this point of the story (pk_events.gd: after / until, story.json rules)
	if bool(p.get("champion_only", false)) and not bool(Save.data.get("champion", false)):
		return                    # Let's Go's Master Trainers come out once you're Champion (tools/lge_people.py)
	var n := A.glb(String(p.model))
	if n == null:
		return
	var holder := Node3D.new()
	parent.add_child(holder)
	holder.add_child(n)
	var pp: Array = p.pos
	holder.position = Vector3(pp[0], pp[1], pp[2])
	holder.position.y = height_at(holder.position.x, holder.position.z) if walkable(holder.position.x, holder.position.z) else holder.position.y
	holder.rotation.y = deg_to_rad(float(p.get("heading", 0.0)))
	for mi in n.find_children("*", "MeshInstance3D", true, false):
		var mesh: Mesh = (mi as MeshInstance3D).mesh
		for i in mesh.get_surface_count():
			mesh.surface_set_material(i, PkMaterial.chara(mesh.surface_get_material(i) as BaseMaterial3D, A))
	var ap: AnimationPlayer = null
	var aps := n.find_children("*", "AnimationPlayer", true, false)
	if aps.size() > 0:
		ap = aps[0]
		for a in ["idle", "walk", "speak"]:
			if ap.has_animation(a):
				ap.get_animation(a).loop_mode = Animation.LOOP_LINEAR
		if ap.has_animation("idle"):
			ap.play("idle")
	people.append({"node": holder, "data": p, "anim": ap, "home": holder.position, "fought": false})

func _npc_anim(n: Dictionary, a: String) -> void:
	var ap: AnimationPlayer = n.anim
	if ap and ap.has_animation(a) and ap.current_animation != a:
		ap.play(a, 0.2)

func _names() -> Array:
	return [String(Save.data.get("name", "Red")), String(Save.data.get("rival", "Trace"))]

func _fill(t: String) -> String:
	var nm := _names()
	var pd := partner_dex()                    # Let's Go's text names your partner and the one the rival took
	t = t.replace("{PARTNER}", "Pikachu" if pd == 25 else "Eevee").replace("{RIVALMON}", "Eevee" if pd == 25 else "Pikachu")
	return gendered(t.replace("{PLAYER}", nm[0]).replace("{RIVAL}", nm[1]), String(Save.data.get("gender", "boy")))

## Let's Go's text carries both words where the player's gender changes them ("my boygirl", "hiser", "young manlady"):
## its program picks one. These are the pairs seen in its English banks.
const GENDER_PAIRS := [["boygirl", "boy", "girl"], ["boyschildren", "boys", "children"], ["hiser", "his", "her"],
	["himher", "him", "her"], ["manlady", "man", "lady"], ["fellowlady", "fellow", "lady"], ["pallady", "pal", "lady"]]
static func gendered(t: String, g: String) -> String:
	for pr in GENDER_PAIRS:
		t = t.replace(pr[0], pr[2] if g == "girl" else pr[1])
	return t

func _people_tick(dt: float) -> void:
	for n in people.duplicate():
		if not is_instance_valid(n.node):
			people.erase(n)
	if _busy or battle != null or _fading:
		_ah_hide()
		return
	_watch_trainers(dt)
	# who's in front of you, close enough to talk
	var best = null
	var bd := 99.0
	var fwd := Vector2(sin(heading), cos(heading))
	for n in people:
		var q: Vector3 = (n.node as Node3D).position
		var to := Vector2(q.x - pos.x, q.z - pos.z)
		var d := to.length()
		# staff behind a counter (the nurse, clerks) are talked to across it, as in Let's Go: the counter keeps you
		# 2.1 m from a Center's nurse (owner's report, 14 Dec 2026: no Talk prompt for her)
		var reach := COUNTER_REACH if String(n.data.get("action", "")) in ["heal", "shop", "train"] else 1.7
		if d < reach and d < bd and (d < 0.6 or fwd.dot(to.normalized()) > 0.3):
			bd = d
			best = n
	if best == null:
		var it := _item_ahead(fwd)
		if not it.is_empty():
			action_help_off("tech")
			var ip: Vector3 = it.pos
			action_help("talk", "Investigate" if it.hidden else "Pick Up", ip + Vector3(0, 0.9, 0), func(): _pick_up(it))
			_ah_place()
			return
		var sg := _sign_ahead(fwd)
		if not sg.is_empty():
			action_help_off("tech")
			var sp: Array = sg.pos
			action_help("talk", "Investigate", Vector3(sp[0], float(sp[1]) + 1.2, sp[2]), func(): _say(sg.lines))
			return
		action_help_off("talk")
		_technique_prompt()
		return
	action_help_off("tech")
	var who: Dictionary = best
	action_help("talk", "Talk", (who.node as Node3D).position + Vector3(0, 1.5, 0), func(): _talk(who))
	_ah_place()

func _talk(n: Dictionary) -> void:
	if _busy:
		return
	out_back()
	if events != null and events.talked(n):
		return                    # this talk starts a story event (pk_events.gd)
	if String(n.data.get("role", "")) == "online" and remote != null:
		remote.interact(String(n.data.get("online_id", "")))       # another player (pk_remote.gd)
		return
	var p: Dictionary = n.data
	var tr: Dictionary = p.get("trainer", {})
	var lines: Array = p.get("lines", [])
	if not tr.is_empty() and ((Save.data.get("beaten", []) as Array).has(String(tr.id)) or n.fought):
		lines = p.get("after", lines)
	if not tr.is_empty() and _may_battle(p) and p.has("ready") and not n.fought \
			and not (Save.data.get("beaten", []) as Array).has(String(tr.id)):
		lines = p.ready
	if p.has("once"):
		var ofl: Dictionary = Save.data.get("flags", {})
		ofl[String(p.once)] = true
		Save.data["flags"] = ofl
	var gift_flag := "gift_%s_%d" % [key, int(p.get("gift", 0))]
	if p.has("gift") and (Save.data.get("flags", {}) as Dictionary).has(gift_flag):
		lines = p.get("after", lines)
	var to := Vector2(pos.x, pos.z) - Vector2(n.node.position.x, n.node.position.z)
	n.node.rotation.y = atan2(to.x, to.y)
	heading = atan2(-to.x, -to.y)                 # you turn to them too
	player.rotation.y = heading
	_talk_with = n.node
	_npc_anim(n, "speak")
	if String(p.get("role", "")) == "follower" and follower != null:
		follower.react()
	await _say(lines)
	_npc_anim(n, "idle")
	_talk_with = null
	if p.has("gift") and not (Save.data.get("flags", {}) as Dictionary).has(gift_flag):
		var fl: Dictionary = Save.data.get("flags", {})
		fl[gift_flag] = true
		Save.data["flags"] = fl
		var bag: Dictionary = Save.data.get("bag", {})
		bag[str(int(p.gift))] = int(bag.get(str(int(p.gift)), 0)) + 1
		Save.data["bag"] = bag
		se("lge_item_get")
		await _say(["You got a %s!" % String(Save.item(int(p.gift)).get("name", "Master Ball"))])
		Save.save_game()
	match String(p.get("action", "")):
		"heal":       # the Center's nurse: party restored, Let's Go's healing jingle
			_busy = true
			for m in Save.data.get("party", []):
				m.hp = int(Save.stats(m).hp)
				m.status = ""
				for mv in m.get("moves", []):
					mv.pp = int(Save.moves.get(str(int(mv.id)), {}).get("pp", 10))
			Music.pause(true)
			se("lge_heal")
			await get_tree().create_timer(3.0).timeout
			Music.pause(false)
			_busy = false
			await _say(p.get("after", []))
			Save.save_game()
		"hall":       # the Hall of Fame: Oak records your team, then home to Pallet (OURS: Let's Go rolls its credits)
			_busy = true
			Save.data["hall_of_fame"] = (Save.data.get("hall_of_fame", []) as Array) + [{"date": Time.get_date_string_from_system(),
				"team": (Save.data.get("party", []) as Array).map(func(m): return int(m.get("dex", 0)))}]
			for m in Save.data.get("party", []):
				m.hp = int(Save.stats(m).hp)
				m.status = ""
			Save.save_game()
			se("lge_heal")
			await get_tree().create_timer(2.0).timeout
			_busy = false
			_go("world", _town_arrival("t001r01", "", Vector3.INF, 1.0), 0.0)
		"train":      # the Magnet Train's attendant (tools/kit/magnet_train.py): ride to the other region's station; a
			# Seagallop sailor (tools/kit/frlg_sevii.py) carries a `ferry` list of harbours instead
			var dests: Array = p.get("ferry", [])
			if dests.is_empty():
				dests = [p.get("train", {})]
			var names: Array = dests.map(func(d): "Ride to %s" % String(d.get("city", "")))
			names.append("Not now")
			_busy = true
			var m := ZaMenu.open_list(self, names, String(p.get("title", "Seagallop Ferry" if p.has("ferry") else "Magnet Train")))
			await m.closed
			_busy = false
			if m.picked >= 0 and m.picked < dests.size() and not (dests[m.picked] as Dictionary).is_empty():
				var t: Dictionary = dests[m.picked]
				await _say(t.get("depart", p.get("depart", [])))
				se("lge_door_open")
				var at: Array = t.get("at", [0, 0])
				region = String(t.get("region", region))
				_go(String(t.map), Vector3(float(at[0]), 0, float(at[1])), float(t.get("heading", 0.0)), t.get("arrive", []))
		"shop":       # the Mart's clerk: Wayfarer's Z-A shop
			_busy = true
			var m := ZaMenu.open_shop(self, p.get("shop", [4, 17]))
			await m.closed
			_busy = false
	if not tr.is_empty() and not n.fought and not (Save.data.get("beaten", []) as Array).has(String(tr.id)) and _may_battle(p):
		_trainer_battle(n)
	elif not tr.is_empty() and p.has("rematch") and bool(Save.data.get("champion", false)) \
			and (Save.data.get("beaten", []) as Array).has(String(tr.id)):
		_busy = true
		var rm := ZaMenu.open_list(self, ["Battle again", "Not now"], String(tr.get("name", "")))
		await rm.closed
		_busy = false
		if rm.picked == 0:
			_rematch(n)

## Rematches (tools/lge_story.py): once you're Champion, a beaten Gym Leader or Elite Four member battles again with
## Let's Go's second team (TRID_..._02), as often as you like. No Badge, no story step; the prize as usual.
func _rematch(n: Dictionary) -> void:
	var tr: Dictionary = (n.data.rematch as Dictionary).duplicate(true)
	if riding == "land":
		_unmount()
	_play("idle")
	battle = RtBattle.begin_trainer(self, tr, n.node)
	battle.finished.connect(func(result: String):
		battle = null
		if result == "win":
			var b: Array = Save.data.get("beaten", [])
			if not b.has(String(tr.id)):
				b.append(String(tr.id))
			Save.data["beaten"] = b
			await _say(n.data.get("rematch_lose", []))
			Save.save_game()
		update_music())

## The open sea between regions (tools/kit/sea_voyage.py): index "sea_links" [{rect [x0, z0, x1, z1], region, move
## [dx, dz]}]: Sea Skim into the rect and you carry on in the other region's sea at pos + move, still on the water.
func _check_sea_links() -> void:
	if _fading:
		return
	for l in index.get("sea_links", []):
		var r: Array = l.rect
		if pos.x >= float(r[0]) and pos.x <= float(r[2]) and pos.z >= float(r[1]) and pos.z <= float(r[3]):
			var mv: Array = l.move
			region = String(l.region)
			start_surf = true
			_go("world", Vector3(pos.x + float(mv[0]), 0, pos.z + float(mv[1])), heading)
			return

static var start_surf := false
var _loaded_region := ""          # the region this scene was built for (a sea link changes `region` before _go)    # back on the water after a sea link's region change

## Lines in Z-A's talk window; returns when they've been read.
func _say(lines: Array) -> void:
	if _box == null:
		var cl := CanvasLayer.new()
		cl.layer = 4
		add_child(cl)
		_box = ZaMsgBox.new()
		_box.visible = false
		cl.add_child(_box)
	_pages = []
	for l in lines:
		_pages.append_array(_box.paginate(_fill(String(l))))
	if _pages.is_empty():
		return
	action_help_off("talk")
	_play("idle")
	_busy = true
	_next_page()
	while _box.visible and is_inside_tree():
		await get_tree().process_frame
	_busy = false

func _next_page() -> void:
	if _pages.is_empty():
		_box.visible = false
		return
	_box.show_page(_pages.pop_front())
	se("lge_message")
	_box.visible = true

func _input(e: InputEvent) -> void:
	if e is InputEventMouseButton and e.device == InputEvent.DEVICE_ID_EMULATION:
		return
	if UpdateUI.open or _box == null or not _box.visible:
		return
	var tap: bool = (e is InputEventScreenTouch and e.pressed) or (e is InputEventMouseButton and e.pressed) \
		or e.is_action_pressed("ui_accept")
	if tap:
		get_viewport().set_input_as_handled()
		_next_page()

## Trainers see you from their own sight range (Let's Go's trainer entry, metres) when you're in front of them, walk up,
## speak, battle (Wayfarer's real-time battle with Let's Go's trainer team).
func _watch_trainers(dt: float) -> void:
	if quiet:
		return
	if not _watching.is_empty():
		var n: Dictionary = _watching
		var q: Vector3 = n.node.position
		var to := Vector2(pos.x - q.x, pos.z - q.z)
		if to.length() > 1.2:
			if not n.has("path"):              # round furniture / fences, not straight through (PkPath)
				n["path"] = walk_path(q, pos)
			var pts: PackedVector3Array = n.path
			while pts.size() > 1 and Vector2(pts[0].x - q.x, pts[0].z - q.z).length() < 0.08:
				pts.remove_at(0)
			n.path = pts
			var tgt := Vector2(pts[0].x - q.x, pts[0].z - q.z) if not pts.is_empty() else to
			if tgt.length() < 0.08:
				tgt = to
			var step := tgt.normalized() * minf(2.4 * dt, tgt.length())
			n.node.position = Vector3(q.x + step.x, height_at(q.x + step.x, q.z + step.y), q.z + step.y)
			n.node.rotation.y = atan2(tgt.x, tgt.y)
			_npc_anim(n, "walk")
			return
		n.erase("path")
		_watching = {}
		_npc_anim(n, "idle")
		_talk(n)
		return
	for n in people:
		var p: Dictionary = n.data
		if not p.has("trainer") or n.fought or (Save.data.get("beaten", []) as Array).has(String(p.trainer.id)):
			continue
		var q: Vector3 = n.node.position
		var to := Vector2(pos.x - q.x, pos.z - q.z)
		var face := Vector2(sin(n.node.rotation.y), cos(n.node.rotation.y))
		if to.length() < float(p.trainer.get("sight", 4.0)) + 0.5 and face.dot(to.normalized()) > 0.85:
			out_back()                 # it saw your Pokémon: the trainer comes back to answer
			_watching = n
			_play("idle")
			Music.play("lge_eye_trainer")
			return

func _trainer_battle(n: Dictionary) -> void:
	out_back()
	n.fought = true
	var tr: Dictionary = (n.data.trainer as Dictionary).duplicate(true)
	if riding == "land":
		_unmount()
	_play("idle")
	var mate := _coop_mate()
	var team: Array = tr.get("team", [])
	if mate != "" and team.size() >= 2:
		# part (e): a double battle with your teammate: the trainer's team is split, each of you fights half at once
		var theirs: Array = []
		var mine: Array = []
		for i in team.size():
			(mine if i % 2 == 0 else theirs).append(team[i])
		tr.team = mine
		var sid := "ct%08x" % randi()
		net.co({"t": "co_start", "sid": sid, "kind": "trainer", "at": RtBattle._v3(n.node.position),
			"tr": {"name": String(tr.get("name", "Trainer")), "team": theirs, "prize": int(tr.get("prize", 0)) / 2,
				"id": String(tr.get("id", "")), "music": String(tr.get("music", ""))}})
		var back := func(m: Dictionary):              # they couldn't join: the whole team is yours again
			if String(m.get("sid", "")) == sid and String(m.get("t", "")) in ["co_no", "co_gone"] and battle != null \
					and is_instance_valid(battle):
				(battle.trainer.team as Array).append_array(theirs)
				_show_toast("%s couldn't join the battle." % String(remote.players.get(mate, {}).get("name", "Your partner")))
		net.co_msg.connect(back)
		battle = RtBattle.begin_trainer(self, tr, n.node)
		battle.finished.connect(func(_r: String):
			if net.co_msg.is_connected(back):
				net.co_msg.disconnect(back))
	else:
		battle = RtBattle.begin_trainer(self, tr, n.node)
	battle.finished.connect(func(result: String):
		battle = null
		if result == "win":
			var b: Array = Save.data.get("beaten", [])
			if not b.has(String(tr.id)):
				b.append(String(tr.id))
			Save.data["beaten"] = b
			await _say(n.data.get("lose", []))
			_story_win(n.data)
		update_music())

# Legends Z-A's talk prompt (field_action_help_interact_00), as sv_field.gd shows it.
func action_help(slot: String, label: String, at: Vector3, cb: Callable) -> void:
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
	_ah_cb = cb
	if _ah_slot == slot:
		return
	_ah_slot = slot
	var tl := _ah.pane("T_action_00")
	if tl:
		tl.text = label
		tl.apply()
		_ah_w = tl.text_width()
	for nme in ["T_name_00", "W_bg_01"]:
		var pn := _ah.pane(nme)
		if pn:
			pn.force_hidden = true
			pn.apply()
	_ah.visible = true
	_ah_btn.visible = true
	_ah.play("in")
	_ah.play("keep", true)
	TouchControls.show_chip(slot, label, func(): if _ah_cb.is_valid() and not _busy: _ah_cb.call(), true)

func action_help_off(slot: String) -> void:
	if TouchControls.has_chip(slot):
		TouchControls.hide_chip(slot)
	if _ah_slot != slot:
		return
	_ah_slot = ""
	_ah_cb = Callable()
	_ah_hide()

func _ah_hide() -> void:
	if _ah:
		_ah.visible = false
		_ah_btn.visible = false

func _ah_place() -> void:
	if _ah == null or _ah_slot == "":
		return
	if cam == null or cam.is_position_behind(_ah_point) or TouchControls.covered():
		_ah_hide()
		return
	var vs := get_viewport().get_visible_rect().size
	var sc := clampf(minf(vs.x, vs.y) / 1080.0, 0.6, 3.0)
	var pp := cam.unproject_position(_ah_point)
	var origin := pp + Vector2(39.0, 68.0) * sc
	_ah.scale = Vector2.ONE * sc
	_ah.position = origin - Vector2(960.0, 540.0) * sc
	_ah.visible = true
	_ah_btn.visible = true
	_ah_btn.position = origin + Vector2(-40.0, -44.0) * sc
	_ah_btn.size = Vector2(_ah_w + 120.0, 88.0) * sc

# --- what RtBattle needs from a field ---------------------------------------------------------------------------------

func blocked_at(x: float, z: float) -> bool:
	return not walkable(x, z)

func cam_point() -> Vector3:
	if out_on():
		return out.cam_target()              # your Pokémon is out (pk_out.gd)
	if piloting():
		var b = battle
		var h := float(b.get("me_h"))
		return (b.me_node as Node3D).position - Vector3(0, float(b.me_off), 0) + Vector3(0, clampf(h * 0.55, 0.4, 2.0), 0)
	return pos + Vector3(0, CAM_LOOK_UP, 0)

## Battle Style "Control" (Wayfarer's, shared Settings row): while it's on, the stick moves your Pokémon and the camera
## follows it (RtBattle does the moving; the field just stops walking you).
func piloting() -> bool:
	var b = battle
	return b != null and is_instance_valid(b) and bool(b.get("pilot")) and b.get("me_node") != null \
		and is_instance_valid(b.me_node)

func update_music() -> void:
	_music_here()

## The chunk (Let's Go piece) under the player: the one whose walk grid says walkable here.
func zone_here() -> String:
	if key != "world":
		return key
	for id in chunks:
		var c: Dictionary = chunks[id]
		var k := _cell(c, pos.x, pos.z)
		if k >= 0 and (c.walk as PackedByteArray)[k] >= 1:
			return id
	return ""

func _music_here() -> void:
	if battle != null:
		return
	var z := zone_here()
	var rs: Dictionary = index.get("songs", {})        # a composed region names its chunks' / rooms' songs itself
	if rs.has(z):
		Music.play(String(rs[z]))
		return
	if ZONE_SONGS.has(z):
		Music.play(ZONE_SONGS[z])
		return
	for k in KIND_SONGS:
		if z.ends_with(k) and z != "":
			Music.play(KIND_SONGS[k])
			return
	if z.begins_with("t006r03") and z != "t006r0301":    # the S.S. Anne's decks and cabins: Let's Go's state st_anne
		Music.play("lge_st_anne")
		return
	if z.length() >= 4 and z.begins_with("t0"):          # a house: its town's song (t003r01 -> town003)
		var town := "town" + z.substr(1, 3)
		if ZONE_SONGS.has(town):
			Music.play(ZONE_SONGS[town])

## Platinum / Z-A sound effects the battle asks for by name (Wayfarer's own files under assets/sound/se).
## Let's Go's own sounds (tools/lge_sounds.py, sound/lge_*.ogg in this app's assets) by name; Wayfarer's battle code asks
## for Platinum's names, mapped here where Let's Go has the same moment, else Platinum's own file.
const LGE_SE := {"seq_se_dp_select": "lge_decide"}

func se(name: String) -> void:
	name = String(LGE_SE.get(name, name))
	if name.begins_with("lge_"):
		var f := PkAssets.dir() + "sound/" + name + ".ogg"
		if not FileAccess.file_exists(f):
			return
		var s := AudioStreamPlayer.new()
		s.stream = AudioStreamOggVorbis.load_from_file(f)
		s.volume_db = linear_to_db(float(Save.settings.get("sfx", 80)) / 100.0)
		get_tree().root.add_child(s)
		s.play()
		s.finished.connect(s.queue_free)
		return
	var p := "res://assets/sound/se/%s.wav" % name
	if not ResourceLoader.exists(p):
		p = "res://assets/sound/se/%s.ogg" % name
		if not ResourceLoader.exists(p):
			return
	var a := AudioStreamPlayer.new()
	a.stream = load(p)
	a.volume_db = linear_to_db(float(Save.settings.get("sfx", 80)) / 100.0)
	get_tree().root.add_child(a)
	a.play()
	a.finished.connect(a.queue_free)

## Walking / running through tall grass: Let's Go's rustle loop (Play_SE_boy_walk_007_grass / _run_), stopped when you
## stop or step out, as its Stop_ events do.
var _rustle: AudioStreamPlayer
var _rustle_name := ""
var _grass_t := 0.0
var _in_grass := false

func _grass_steps(dt: float, want: String) -> void:
	_grass_t -= dt
	if _grass_t <= 0.0:
		_grass_t = 0.2
		_in_grass = _grass_here()
	if not _in_grass or _busy or battle != null:
		want = ""
	if want == _rustle_name:
		return
	_rustle_name = want
	if _rustle != null:
		_rustle.queue_free()
		_rustle = null
	var f := PkAssets.dir() + "sound/" + want + ".ogg"
	if want == "" or not FileAccess.file_exists(f):
		return
	var st := AudioStreamOggVorbis.load_from_file(f)
	st.loop = true
	_rustle = AudioStreamPlayer.new()
	_rustle.stream = st
	_rustle.volume_db = linear_to_db(float(Save.settings.get("sfx", 80)) / 100.0)
	add_child(_rustle)
	_rustle.play()

func _grass_here() -> bool:
	if key != "world":
		return false
	for id in chunks:
		var g: Dictionary = (chunks[id].data as Dictionary).get("grass", {})
		for rel in g:
			for q in g[rel]:
				if absf(q[0] - pos.x) < 0.6 and absf(q[2] - pos.z) < 0.6:
					return true
	return false

## Ledges (Let's Go's col_jump walls, marked 2 in the walk grid by tools/lge_field.py): walking into one from above hops you
## down to the first walkable ground beyond it, never up. Let's Go's fi0051 / fi0052 stepjump motions and
## Play_SE_field_001_jump; the arc's height and length of time are OURS.
var _hopping := false

func _cell_val(x: float, z: float) -> int:
	var best := -1
	for id in chunks:
		var c: Dictionary = chunks[id]
		var k := _cell(c, x, z)
		if k >= 0:
			best = maxi(best, int((c.walk as PackedByteArray)[k]))
	return best

func _ledge_ahead(dir: Vector3) -> bool:
	var v := _cell_val(pos.x + dir.x * 0.3, pos.z + dir.z * 0.3)
	return v == 2 or (v >= 5 and v <= 8)

## One-way ledges (tools/kit/compose_region.py, HGSS's JUMP_* tiles, flat on both sides as in HGSS): walk-grid values
## 5 hop south (+z), 6 north, 7 east (+x), 8 west. -> the way that value hops, or ZERO for anything else.
static func ledge_way(v: int) -> Vector3:
	match v:
		5: return Vector3(0, 0, 1)
		6: return Vector3(0, 0, -1)
		7: return Vector3(1, 0, 0)
		8: return Vector3(-1, 0, 0)
	return Vector3.ZERO

func _try_hop(dir: Vector3) -> void:
	if _hopping or _fading or battle != null:
		return
	# along the way you're pushing (snapped to the main axis: ledges in Let's Go run along the grid)
	var d := Vector3(signf(dir.x), 0, 0) if absf(dir.x) > absf(dir.z) else Vector3(0, 0, signf(dir.z))
	var seen := false
	var one_way := false
	var land := Vector3.INF
	var r := 0.25
	while r <= 2.25:
		var x := pos.x + d.x * r
		var z := pos.z + d.z * r
		var v := _cell_val(x, z)
		if v >= 5 and v <= 8:
			if ledge_way(v) != d:
				return                                    # a one-way ledge from its low side (or along it)
			seen = true
			one_way = true
		elif v == 2:
			seen = true
		elif v == 1 and seen:
			land = Vector3(x + d.x * 0.25, 0, z + d.z * 0.25)
			if not walkable(land.x, land.z):
				land = Vector3(x, 0, z)
			break
		elif v == 1 and r > 0.6:
			return                                    # plain ground ahead: not a ledge
		r += 0.25
	if not seen or land == Vector3.INF:
		return
	land.y = height_at(land.x, land.z)
	if not one_way and land.y > pos.y - 0.2:
		return                                        # only down (Let's Go's ledges); one-way ones say their way
	_hop(land, atan2(d.x, d.z), 0.75 if one_way else 0.45)    # over the 0.5 m lip drawn on a one-way ledge

func _hop(land: Vector3, face: float, arc := 0.45) -> void:
	_hopping = true
	heading = face
	_grass_steps(0.0, "")
	se("lge_jump")
	if _ride == null:
		_play("hop_start")         # (nothing while your Pokémon is out: it hops, the trainer follows)
	var from := pos
	var t := 0.0
	var dur := 0.45
	while t < dur and is_inside_tree():
		await get_tree().physics_frame
		t += get_physics_process_delta_time()
		var k := minf(t / dur, 1.0)
		pos = from.lerp(land, k)
		pos.y = lerpf(from.y, land.y, k * k) + sin(k * PI) * arc
		player.position = pos
	pos = land
	if _ride == null:
		_play("hop_end")
	await get_tree().create_timer(0.3).timeout
	_hopping = false

# --- field abilities (tools/pokemon/field_abilities.md; who qualifies: pk_abilities.gd) -------------------------------

## Chop Down: Let's Go's small cut trees (placement decor iaigiri_tree01 / 02) block a 1.5 m gap until cut. They grow back
## when the map reloads (as the old games' trees did; Let's Go's own rule isn't decoded).
const TREE_R := 0.75
var _trees: Array = []           # [{node, pos, cut}]

func _technique_prompt() -> void:
	if not surfing and not _skim_busy and battle == null and not out_on():
		var f := Vector3(sin(heading), 0, cos(heading))
		var ahead := _cell_val(pos.x + f.x * 1.0, pos.z + f.z * 1.0)
		if (ahead == 3 or ahead == 4) and not PkAbilities.who("surf").is_empty():
			action_help("tech", "Sea Skim", pos + f * 1.0 + Vector3(0, 1.2, 0), _skim_on)
			_ah_place()
			return
	var rk := _rock_ahead()
	if not rk.is_empty() and not PkAbilities.who("push").is_empty() and not _push_on.has(key):
		action_help("tech", "Strong Push", rk.pos + Vector3(0, 1.6, 0), func(): _strong_push(rk))
		_ah_place()
		return
	if _dark != null and not PkAbilities.who("light").is_empty():
		action_help("tech", "Light Up", pos + Vector3(0, 2.2, 0), _light_up)
		_ah_place()
		return
	var fwd := Vector2(sin(heading), cos(heading))
	for r in _smash:
		if r.broken or not is_instance_valid(r.node):
			continue
		var to := Vector2(r.pos.x - pos.x, r.pos.z - pos.z)
		if to.length() < 1.6 and fwd.dot(to.normalized()) > 0.5:
			if PkAbilities.who("smash").is_empty():
				break
			var rock: Dictionary = r
			action_help("tech", "Rock Smash", r.pos + Vector3(0, 1.3, 0), func(): _rock_smash(rock))
			_ah_place()
			return
	for t in _trees:
		if t.cut or not is_instance_valid(t.node):
			continue
		var to := Vector2(t.pos.x - pos.x, t.pos.z - pos.z)
		if to.length() < 1.9 and fwd.dot(to.normalized()) > 0.5:
			var mon := PkAbilities.who("chop")
			if mon.is_empty():
				break
			var tree: Dictionary = t
			action_help("tech", "Chop Down", t.pos + Vector3(0, 1.8, 0), func(): _chop(tree))
			_ah_place()
			return
	action_help_off("tech")

func _chop(tree: Dictionary) -> void:
	if _busy or tree.cut:
		return
	var mon := PkAbilities.who("chop")
	if mon.is_empty():
		return
	_busy = true
	action_help_off("tech")
	_play("idle")
	var to := Vector2(tree.pos.x - pos.x, tree.pos.z - pos.z).normalized()
	heading = atan2(to.x, to.y)
	player.rotation.y = heading
	se("lge_hiden_cut_in")
	var spot := Vector3(tree.pos.x - to.x * 1.0, 0, tree.pos.z - to.y * 1.0)
	spot.y = height_at(spot.x, spot.z)
	await _technique_actor(mon, spot, heading, "cut")
	# the tree goes over and away (OURS: Let's Go's ef_poke_iaigiri particle isn't decoded)
	var n: Node3D = tree.node
	var tw := create_tween()
	tw.tween_property(n, "rotation:x", deg_to_rad(80.0), 0.35).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_IN)
	tw.tween_property(n, "scale", Vector3(0.01, 0.01, 0.01), 0.25)
	await tw.finished
	n.visible = false
	tree.cut = true
	_busy = false

# --- Johto part 2: items on the ground and Rock Smash (tools/kit/field_objects.py). Item balls stand where HGSS put
# them (Let's Go's own ball object); hidden items have nothing to see (as in HGSS): walk up to the spot and Investigate.
# Picked items stay picked (Save.data.pk_items). Rock Smash rocks: HGSS's breakable rocks as a smaller Let's Go boulder
# (OURS: Let's Go has none); Fighting / Rock / Ground / Steel Pokémon (or the partner) break them; they're back next
# time the place loads (as in HGSS). HGSS's Rock Smash encounters aren't in yet. ---------------------------------------

const SMASH_R := 0.6
var _items := {}                   # id -> {pos, item, hidden, node}
var _smash: Array = []             # [{node, pos, broken}]

func _add_item(parent: Node3D, it: Dictionary) -> void:
	var id := String(it.get("id", ""))
	if id == "" or (Save.data.get("pk_items", []) as Array).has(id):
		return
	var p := Vector3(it.pos[0], it.pos[1], it.pos[2])
	var e := {"id": id, "pos": p, "item": int(it.get("item", 0)), "count": int(it.get("count", 1)), "hidden": bool(it.get("hidden", false)), "node": null}
	if not e.hidden and it.has("model"):
		var n := _add_own(parent, String(it.model))
		if n != null:
			n.position = p + Vector3(0, float(it.get("lift", 0.02)), 0)
			n.scale = Vector3.ONE * float(it.get("scale", 1.0))
			n.rotation.y = randf() * TAU
			e.node = n
	_items[id] = e

func _item_ahead(fwd: Vector2) -> Dictionary:
	var best := {}
	var bd := 9.0
	for id in _items:
		var e: Dictionary = _items[id]
		var to := Vector2(e.pos.x - pos.x, e.pos.z - pos.z)
		var reach := 1.3 if e.hidden else 1.4
		if to.length() < reach and absf(e.pos.y - pos.y) < 1.2 and (to.length() < 0.35 or fwd.dot(to.normalized()) > 0.4) \
				and to.length() < bd:
			bd = to.length()
			best = e
	return best

func _pick_up(e: Dictionary) -> void:
	if _busy or not _items.has(String(e.id)):
		return
	_items.erase(String(e.id))
	action_help_off("talk")
	var got: Array = Save.data.get("pk_items", [])
	got.append(String(e.id))
	Save.data["pk_items"] = got
	var cnt := int(e.get("count", 1))
	Save.add_item(int(e.item), cnt)
	if e.node != null and is_instance_valid(e.node):
		(e.node as Node).queue_free()
	se("lge_item_get")
	var nm := String(Save.item(int(e.item)).get("name", "item"))
	var what := "%d %s" % [cnt, nm] if cnt > 1 else "%s %s" % ["an" if "AEIOU".contains(nm.left(1)) else "a", nm]
	await _say(["You found %s!" % what, "You put the %s in the Bag." % nm])
	Save.save_game()

func _rock_smash(r: Dictionary) -> void:
	if _busy or r.broken:
		return
	var mon := PkAbilities.who("smash")
	if mon.is_empty():
		return
	_busy = true
	action_help_off("tech")
	_play("idle")
	var to := Vector2(r.pos.x - pos.x, r.pos.z - pos.z).normalized()
	heading = atan2(to.x, to.y)
	player.rotation.y = heading
	var spot := Vector3(r.pos.x - to.x * 1.0, 0, r.pos.z - to.y * 1.0)
	spot.y = height_at(spot.x, spot.z)
	await _technique_actor(mon, spot, heading, "cut")
	se("lge_rock_fall")
	var n: Node3D = r.node
	var tw := create_tween()
	tw.tween_property(n, "scale", n.scale * Vector3(1.25, 0.25, 1.25), 0.18)
	tw.tween_property(n, "scale", Vector3.ONE * 0.01, 0.2)
	await tw.finished
	n.visible = false
	r.broken = true
	_busy = false
	_smash_encounter(r.pos)

## HGSS: a smashed rock sometimes hides a Pokémon (the map's Rock Smash rate in %, its own two-slot table).
static var smash_always := false    # tests only
func _smash_encounter(at: Vector3) -> void:
	var sw: Dictionary = {}
	if key == "world":
		for id in chunks:
			var c: Dictionary = chunks[id]
			if _cell(c, at.x, at.z) >= 0 and (c.data as Dictionary).has("smash_wild"):
				sw = (c.data as Dictionary).smash_wild
				break
	else:
		sw = _floor_at(at).get("smash_wild", {})
	if sw.is_empty() or battle != null:
		return
	if not smash_always and randf() * 100.0 >= float(sw.get("rate", 0)):
		return
	var e := _weighted(sw.get("mons", []))
	if e.is_empty():
		return
	var spot := at
	spot.y = height_at(at.x, at.z) if walkable(at.x, at.z) else pos.y
	var w: Dictionary = await _wild_put(e, spot)
	if w.is_empty() or battle != null:
		return
	smash_hits += 1
	_wild_meet(w)

var smash_hits := 0                 # tests: Pokémon met in smashed rocks

# --- Light Up (Rock Tunnel): Let's Go's dark caves show only a small circle round you until a Pokémon lights them. The
# circle's size and the darkness are OURS (Let's Go's dungeon darkness isn't decoded). Lit stays lit for this session. ---

const DARK_ROOMS := ["r010d01"]
static var _lit_rooms := {}
var _dark: ColorRect = null

func _make_dark() -> void:
	var cl := CanvasLayer.new()
	cl.layer = 1
	add_child(cl)
	_dark = ColorRect.new()
	_dark.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_dark.set_anchors_preset(Control.PRESET_FULL_RECT)
	var sh := Shader.new()
	sh.code = """shader_type canvas_item;
uniform vec2 center = vec2(0.5);
uniform float radius = 0.16;
uniform float aspect = 1.78;
void fragment() {
	vec2 d = (UV - center) * vec2(aspect, 1.0);
	COLOR = vec4(0.0, 0.0, 0.02, smoothstep(radius, radius * 1.8, length(d)) * 0.94);
}"""
	var m := ShaderMaterial.new()
	m.shader = sh
	_dark.material = m
	cl.add_child(_dark)
	_dark_follow()

func _dark_follow() -> void:
	if _dark == null or cam == null:
		return
	var sz := get_viewport().get_visible_rect().size
	var c := cam.unproject_position(pos + Vector3(0, 0.8, 0))
	var m := _dark.material as ShaderMaterial
	m.set_shader_parameter("center", c / sz)
	m.set_shader_parameter("aspect", sz.x / maxf(1.0, sz.y))

func _light_up() -> void:
	if _busy or _dark == null:
		return
	var mon := PkAbilities.who("light")
	if mon.is_empty():
		return
	_busy = true
	action_help_off("tech")
	_play("idle")
	var spot := pos + Vector3(sin(heading), 0, cos(heading)) * 1.2
	spot.y = height_at(spot.x, spot.z)
	await _technique_actor(mon, spot, heading, "cut")
	se("lge_flash")
	var m := _dark.material as ShaderMaterial
	var tw := create_tween()
	tw.tween_method(func(r): m.set_shader_parameter("radius", r), 0.16, 2.0, 0.8)
	await tw.finished
	_dark.get_parent().queue_free()
	_dark = null
	_lit_rooms[key] = true
	_busy = false

# --- Mounts: Sea Skim, riding and Sky Dash share one way of getting on a Pokémon. Let's Go's 18 mounts (Charizard,
# Lapras, Tauros ...) use Let's Go's own pair of motions: the mount's ri<dex>_wait01 / walk01 and the hero's matching
# ri<dex> pose, both from the mount's origin at the model's own size (they line up exactly: checked on renders). Any
# other Pokémon that qualifies (PkAbilities) is drawn at its real size and the hero takes the nearest Let's Go pose
# (Lapras' on water, Charizard's in the air, Tauros' on land), lifted to its back (OURS). --------------------------------

const SKIM_SPEED := 1.35
const RIDE_SPEED := 1.4             # on land, x walking / running speed (OURS)
const RIDES := [6, 53, 59, 68, 78, 85, 93, 95, 111, 112, 115, 121, 128, 130, 131, 142, 143, 149]
const RIDE_FALLBACK := {"surf": 131, "fly": 6, "land": 128}
# From Let's Go's own pairs: the hero's hips in its ri pose (6 Charizard 1.63 m, 131 Lapras 0.79, 128 Tauros 1.18) sit at
# this fraction of the mount's height over its origin (2.65 / 1.74 / 1.56 m). Other mounts get the same fraction.
const RIDE_HIP := {6: Vector3(0.06, 1.63, -0.15), 131: Vector3(-0.07, 0.79, 0.25), 128: Vector3(0.0, 1.18, -0.15)}
const RIDE_SEAT := {"fly": 0.62, "surf": 0.45, "land": 0.76}
var surfing := false
var riding := ""                    # "", "surf", "land", "fly"
var _skim_busy := false
var _ride: Node3D = null
var _ride_m := 0                    # the hero's ri<dex> pose in use
var _ride_native := false
var _ride_lift := 0.0               # added to the hero's height (other Pokémon: up to their back)
var _ride_float := 0.0              # the mount's origin under your feet
var _ride_moving := false
var _airborne := false              # Sky Dash: the height is set by the flight, not the ground
var _seat_sk: Skeleton3D = null     # other mounts in the air / on land: the hips sit on this back bone (Wayfarer's way)
var _seat_bone := -1
var _seat_rel := Transform3D.IDENTITY
var _seat_up := 0.0
var _ride_tilt := 0.0               # degrees: other flyers lean forward into a flying line (their hover stands upright; OURS)

## Get on `mon` ("surf" / "land" / "fly"): loads its model and puts you on it. False when the model can't be had.
var _ride_dex := 0               # the Pokémon you ride (the follower doesn't show twice, pk_follower.gd)
func _mount(mon: Dictionary, kind: String) -> bool:
	var dex := int(mon.get("dex", 0))
	_ride_dex = dex
	var path: String = await ModelCache.fetch(ModelCache.key_for(dex))
	if path == "" or not is_inside_tree():
		return false
	var pm := PokemonModel.new()
	add_child(pm)
	if not pm.load_model(path):
		pm.queue_free()
		return false
	var ms := pm.motions()
	_ride_native = RIDES.has(dex) and ms.has("ride_00") and anim != null and anim.has_animation("ride_%d" % dex)
	_ride_m = dex if _ride_native else int(RIDE_FALLBACK[kind])
	if _ride_native:
		pm.scale = Vector3.ONE
		_ride_float = 0.0
		_ride_lift = 0.0
	else:
		var bb := pm.visible_aabb()
		var sc := BattleRules.world_scale(pm, dex, int(mon.get("size", 128)), bb)
		sc = maxf(sc, (2.4 if kind == "fly" else 1.6) / maxf(0.1, bb.size.y))      # big enough to sit on (OURS)
		pm.scale = Vector3.ONE * sc
		pm.play("battle_00" if kind == "fly" or not ms.has("field_00") else "field_00")   # flyers: their wings-out stance
		_ride_float = -pm.posed_floor() * sc
		if kind == "surf":
			_ride_float -= 0.2 * bb.size.y * sc        # partly under the water, as Let's Go's Lapras
		_ride_lift = (bb.end.y * sc + _ride_float) * float(RIDE_SEAT[kind]) - (RIDE_HIP[_ride_m] as Vector3).y
		_seat_bone = -1
		for c in (pm.find_children("*", "Skeleton3D", true, false) if kind != "surf" else []):
			for bn in ["Spine1", "Spine", "Waist", "Hips", "Spine2"]:
				var i := (c as Skeleton3D).find_bone(bn)
				if i >= 0:
					_seat_sk = c
					_seat_bone = i
					_seat_rel = pm.global_transform.affine_inverse() * (c as Skeleton3D).global_transform
					_seat_up = bb.size.y * sc * 0.15
					break
			break
	for n in ["ride_%d" % _ride_m, "ridew_%d" % _ride_m, "float"]:
		if anim != null and anim.has_animation(n):
			anim.get_animation(n).loop_mode = Animation.LOOP_LINEAR
	_ride = pm
	_ride_tilt = 55.0 if kind == "fly" and not _ride_native else 0.0
	if _ride_native:
		_seat_bone = -1
	riding = kind
	surfing = kind == "surf"
	_partner_hide(true)
	_ride_moving = true
	_ride_anim(false)
	_ride.position = pos + Vector3(0, _ride_float, 0)
	_ride.rotation.y = heading
	return true

func _ride_anim(moving: bool) -> void:
	if _ride == null or moving == _ride_moving:
		return
	_ride_moving = moving
	var pm := _ride as PokemonModel
	var ms := pm.motions()
	if _ride_native:
		pm.play("ride_02" if moving else "ride_00")
	elif riding == "fly":
		pm.play("battle_00")
	else:
		pm.play("field_02" if moving and ms.has("field_02") else ("field_00" if ms.has("field_00") else "battle_00"))
	_play(("ridew_%d" if moving else "ride_%d") % _ride_m)

func _unmount() -> void:
	if _ride != null:
		_ride.queue_free()
		_ride = null
	riding = ""
	surfing = false
	_ride_lift = 0.0
	_partner_hide(false)
	_state = ""
	_play("idle")

# Sea Skim (Let's Go's surf). Who: PkAbilities "surf". Getting on: face water (walk grid 3 / 4) and use the prompt; off:
# walk onto ground. Speed is OURS.
func _skim_on() -> void:
	if surfing or _skim_busy or _busy:
		return
	var mon := PkAbilities.who("surf")
	if mon.is_empty():
		return
	var f := Vector3(sin(heading), 0, cos(heading))
	var spot := Vector3.INF
	var r := 0.5
	while r <= 3.0:
		var v := _cell_val(pos.x + f.x * r, pos.z + f.z * r)
		if v == 3:
			spot = Vector3(pos.x + f.x * (r + 0.5), 0, pos.z + f.z * (r + 0.5))
			break
		r += 0.25
	if spot == Vector3.INF:
		return
	_skim_busy = true
	action_help_off("tech")
	if riding != "":
		_unmount()
	if not await _mount(mon, "surf"):
		_skim_busy = false
		return
	se("lge_wave")
	var from := pos
	var tw := create_tween()
	tw.tween_method(func(t: float): pos = from.lerp(Vector3(spot.x, height_at(spot.x, spot.z), spot.z), t), 0.0, 1.0, 0.35)
	await tw.finished
	_skim_busy = false

func _skim_off(dir: Vector3) -> void:
	_skim_busy = true
	surfing = false
	var land := Vector3(pos.x + dir.x * 0.9, 0, pos.z + dir.z * 0.9)
	land.y = height_at(land.x, land.z)
	var from := pos
	var tw := create_tween()
	tw.tween_method(func(t: float): pos = from.lerp(land, t) + Vector3(0, sin(t * PI) * 0.4, 0), 0.0, 1.0, 0.3)
	await tw.finished
	_unmount()
	_skim_busy = false

# Riding on land (Let's Go: any of its 18 mounts, from the menu). Ours: the "Ride" guide outdoors whenever a party
# Pokémon qualifies (PkAbilities "ride"), "Get off" to stop. Doors, battles and the water take you off.
func _ride_toggle() -> void:
	if _busy or _skim_busy or battle != null or key != "world" or surfing:
		return
	if riding == "land":
		_unmount()
		return
	var mon := PkAbilities.who("ride")
	if mon.is_empty():
		return
	_skim_busy = true
	if await _mount(mon, "land"):
		se("lge_decide")
	_skim_busy = false

# Sky Dash (Let's Go's Fly: a visited town from the list). Ours: the "Sky Dash" guide outdoors when a party Pokémon
# qualifies (PkAbilities "fly"); you get on it, rise into the clouds, the land streams in round the town, you come down
# by its Pokémon Center (your house in Pallet). Heights and timings are OURS; sounds are Let's Go's (hiden_005 / 010).
const TOWN_NAMES := {"town001": "Pallet Town", "town002": "Viridian City", "town003": "Pewter City",
	"town004": "Cerulean City", "town005": "Lavender Town", "town006": "Vermilion City", "town007": "Celadon City",
	"town008": "Fuchsia City", "town009": "Cinnabar Island", "town010": "Indigo Plateau", "town011": "Saffron City"}
const SKY_UP := 30.0

func _visit() -> void:
	var z := zone_here()
	if TOWN_NAMES.has(z):
		var v: Dictionary = Save.data.get("pk_visited", {})
		if not v.has(z):
			v[z] = true
			Save.data["pk_visited"] = v

func sky_towns() -> Array:
	if region != "world":
		return []                 # Sky Dash knows Kanto's towns only (a composed region has no landing places yet)
	var v: Dictionary = Save.data.get("pk_visited", {})
	var here := zone_here()
	var out := []
	for t in TOWN_NAMES:
		if v.has(t) and t != here:
			out.append(t)
	return out

func _sky_dash() -> void:
	if _busy or _skim_busy or battle != null or key != "world" or surfing:
		return
	var towns := sky_towns()
	if towns.is_empty() or PkAbilities.who("fly").is_empty():
		return
	_busy = true
	_play("idle")
	var m := ZaMenu.open_list(self, towns.map(func(t): return TOWN_NAMES[t]), "Sky Dash")
	await m.closed
	_busy = false
	if m.picked >= 0:
		await fly_to(towns[m.picked])

## Where Sky Dash lands in a town: in front of its Pokémon Center, your house in Pallet, else its first building.
func sky_landing(town: String) -> Vector3:
	var n := town.substr(4, 3)
	var want := ["t001r01"] if n == "001" else ["t%spc01" % n]
	for r in rooms():
		if String(r).begins_with("t" + n) and not want.has(r):
			want.append(r)
	for r in want:
		if rooms().has(r):
			var p := _town_arrival(r, "", Vector3.INF, 1.0)
			if p != _spawn():
				return p
	var b: Array = (index.chunks.get(town, {}) as Dictionary).get("bounds", [])
	return Vector3((float(b[0]) + float(b[2])) * 0.5, 0, (float(b[1]) + float(b[3])) * 0.5) if b.size() >= 4 else _spawn()

func fly_to(town: String) -> void:
	var mon := PkAbilities.who("fly")
	if mon.is_empty() or _busy:
		return
	_busy = true
	action_help_off("tech")
	if riding != "":
		_unmount()
	if not await _mount(mon, "fly"):
		_busy = false
		return
	_airborne = true
	_ride_anim(true)
	se("lge_sky_jump")
	var from := pos
	var t := 0.0
	while t < 1.4 and is_inside_tree():
		await get_tree().physics_frame
		t += get_physics_process_delta_time()
		var k := minf(t / 1.4, 1.0)
		pos.y = from.y + SKY_UP * k * k
	se("lge_sky")
	_fade.color = Color(1, 1, 1, 0)
	var tw := create_tween()
	tw.tween_property(_fade, "color:a", 1.0, 0.35)
	await tw.finished
	var land := sky_landing(town)
	pos = Vector3(land.x, 0, land.z)
	await _stream(true)
	land.y = height_at(land.x, land.z)
	pos.y = land.y + SKY_UP
	heading = 0.0
	_place_camera(true)
	tw = create_tween()
	tw.tween_property(_fade, "color:a", 0.0, 0.45)
	t = 0.0
	while t < 1.6 and is_inside_tree():
		await get_tree().physics_frame
		t += get_physics_process_delta_time()
		var k := minf(t / 1.6, 1.0)
		pos.y = land.y + SKY_UP * (1.0 - k) * (1.0 - k)
	pos = land
	_airborne = false
	_unmount()
	_fade.color = Color(0, 0, 0, 0)
	_arrived = pos
	_busy = false
	_visit()
	save()
	_music_here()

## The Ride / Sky Dash guides (bottom right, Z-A's field guide look), kept up to date a few times a second.
var _guides := {}
func _mount_guides() -> void:
	var want := {}
	if key == "world" and battle == null and not _busy and not _fading and not surfing and not out_on():
		if riding == "land":
			want["ride"] = "Get off"
		elif not PkAbilities.who("ride").is_empty():
			want["ride"] = "Ride"
		if not PkAbilities.who("fly").is_empty() and not sky_towns().is_empty():
			want["sky"] = "Sky Dash"
	for id in ["ride", "sky"]:
		if _guides.get(id, "") == want.get(id, ""):
			continue
		_guides[id] = want.get(id, "")
		if want.has(id):
			TouchControls.show_chip(id, want[id], _ride_toggle if id == "ride" else _sky_dash)
		elif TouchControls.has_chip(id):
			TouchControls.hide_chip(id)

## The partner rides in your arms / on your head except while you're on the water (OURS).
func _partner_hide(on: bool) -> void:
	if partner != null and is_instance_valid(partner):
		partner.visible = not on

# --- Strong Push (Let's Go's kairiki: boulders in Victory Road and Seafoam). Who: PkAbilities "push" (Fighting / Rock /
# Ground of 0.5 m or more, or the partner). The first push in a cave uses the prompt (the Pokémon comes out, Let's Go's
# push sounds); after that, walking into a boulder pushes it one square (1 m, Let's Go's grid) while you're in that cave.
# Boulders go back to their places when you leave (as in the games). Let's Go's switches / barriers aren't built yet. -----

const ROCK_HALF := 0.72            # the boulder (1 m) + the walker's radius
var _rocks: Array = []             # [{node, pos, busy}]
static var _push_on := {}          # caves where Strong Push is in use this visit
var _push_cd := 0.0

func _rock_ahead() -> Dictionary:
	var f := Vector2(sin(heading), cos(heading))
	for r in _rocks:
		var to := Vector2(r.pos.x - pos.x, r.pos.z - pos.z)
		if to.length() < 1.45 and to.length() > 0.01 and f.dot(to.normalized()) > 0.7:
			return r
	return {}

func _strong_push(r: Dictionary) -> void:
	if _busy or r.busy:
		return
	var mon := PkAbilities.who("push")
	if mon.is_empty():
		return
	_busy = true
	action_help_off("tech")
	_play("idle")
	var d := _cardinal(Vector3(r.pos.x - pos.x, 0, r.pos.z - pos.z))
	heading = atan2(d.x, d.z)
	player.rotation.y = heading
	var spot := Vector3(r.pos.x - d.x * 1.0, 0, r.pos.z - d.z * 1.0)
	spot.y = height_at(spot.x, spot.z)
	await _technique_actor(mon, spot, heading, "push")
	_push_on[key] = true
	_busy = false
	_push_rock(r)

func _push_rock(r: Dictionary) -> void:
	if r.busy or _push_cd > 0.0:
		return
	var d := _cardinal(Vector3(r.pos.x - pos.x, 0, r.pos.z - pos.z))
	var to: Vector3 = r.pos + d
	# the square ahead must be open floor, with no other boulder in it
	for o in [Vector2.ZERO, Vector2(0.2, 0.2), Vector2(-0.2, 0.2), Vector2(0.2, -0.2), Vector2(-0.2, -0.2)]:
		var q := Vector2(to.x + o.x, to.z + o.y)
		if _cell_val(q.x, q.y) != 1:
			return
	for o in _rocks:
		if o != r and absf(o.pos.x - to.x) < 0.9 and absf(o.pos.z - to.z) < 0.9:
			return
	r.busy = true
	_push_cd = 0.8
	se("lge_rock_push")
	to.y = _ground_h(to.x, to.z)
	var n: Node3D = r.node
	var tw := create_tween()
	tw.tween_property(n, "position", to, 0.45).set_trans(Tween.TRANS_SINE)
	se("lge_rock_move")
	await tw.finished
	r.pos = to
	r.busy = false

static func _cardinal(v: Vector3) -> Vector3:
	return Vector3(signf(v.x), 0, 0) if absf(v.x) > absf(v.z) else Vector3(0, 0, signf(v.z))

## The Pokémon doing a technique: the partner hops off your head and plays Let's Go's technique motion (cut / push), then
## hops back; anyone else comes out of its ball and plays its own attack motion (owner's rule).
func _technique_actor(mon: Dictionary, spot: Vector3, face: float, motion: String) -> void:
	out_back(true)
	var dex := int(mon.get("dex", 0))
	if partner != null and PkAbilities.PARTNERS.has(dex) and is_same(mon, (Save.data.get("party", []) as Array)[0]):
		var holder: Node = partner.get_parent()
		var keep := partner.transform
		partner.reparent(self)
		var ap: AnimationPlayer = partner.find_children("*", "AnimationPlayer", true, false)[0]
		ap.play("hop_off")
		var tw := create_tween()
		tw.tween_property(partner, "global_position", spot, 0.45).set_trans(Tween.TRANS_QUAD)
		tw.parallel().tween_property(partner, "global_rotation", Vector3(0, face, 0), 0.2)
		await tw.finished
		ap.play(motion if ap.has_animation(motion) else "stand")
		await get_tree().create_timer(ap.current_animation_length * 0.8).timeout
		ap.play("stand")
		await get_tree().create_timer(0.35).timeout
		partner.reparent(holder)
		partner.transform = keep
		ap.play("idle")
		return
	var path: String = await ModelCache.fetch(ModelCache.key_for(dex))
	if path == "":
		return
	var pm := PokemonModel.new()
	add_child(pm)
	if not pm.load_model(path):
		pm.queue_free()
		return
	_lit(pm)
	var sc := BattleRules.world_scale(pm, dex, int(mon.get("size", 128)), pm.visible_aabb())
	sc *= display_boost(pm.visible_aabb().size.y * sc)
	pm.scale = Vector3.ONE * 0.01
	pm.rotation.y = face
	se("seq_se_dp_bowa4")
	var ms := pm.motions()
	pm.play("battle_00" if ms.has("battle_00") else "field_00")
	pm.position = spot + Vector3(0, -pm.posed_floor() * sc, 0)
	var tw2 := create_tween()
	tw2.tween_property(pm, "scale", Vector3.ONE * sc, 0.3)
	await tw2.finished
	var atk := "attack_00" if motion != "light" and ms.has("attack_00") else ("attack_01" if ms.has("attack_01") else "")
	if atk != "":
		pm.play(atk)
		await get_tree().create_timer(1.0).timeout
	else:
		var hop := create_tween()
		hop.tween_property(pm, "position:y", pm.position.y + 0.3, 0.15)
		hop.tween_property(pm, "position:y", pm.position.y, 0.15)
		await hop.finished
		await get_tree().create_timer(0.4).timeout
	var tw3 := create_tween()
	tw3.tween_property(pm, "scale", Vector3.ONE * 0.01, 0.25)
	await tw3.finished
	pm.queue_free()

## Out of usable Pokémon (RtBattle has healed the party already): back to the last Pokémon Center you went into (Let's
## Go's way; Save pk_last_pc), on open floor in front of the nurse; your house before any Center. The move waits for
## the battle to close (it frees its nodes), see _physics_process.
var _after_battle := []
const COUNTER_REACH := 2.9

## The field HUD (Z-A's party ribbon) steps aside under menus, talk, story scenes, battles and fades.
func hud_hidden() -> bool:
	return _busy or battle != null or _fading or not _ready_done or TouchControls.covered() \
		or (events != null and events.running) or (_box != null and _box.visible) or _hopping

## A Pokémon Center room: Let's Go's (tNNNpc01, the route Centers) and the region kit's (Johto / Sevii *_pokecenter_1f).
static func is_center(k: String) -> bool:
	return k.contains("pc0") or k.ends_with("pokecenter_1f")

## Every Center has its nurse: the Johto / Sevii / route Centers are built in Let's Go's Center room but came without her
## (the region kit keeps only staff it has words for); she's taken from Let's Go's own Center (t003pc01) at her counter.
func _center_nurse(m: Dictionary) -> Dictionary:
	for p in m.get("people", []):
		if String(p.get("action", "")) == "heal":
			return p
	var t = JSON.parse_string(FileAccess.get_file_as_string(A.path("t003pc01/map.json")))
	if typeof(t) == TYPE_DICTIONARY:
		for p in t.get("people", []):
			if String(p.get("action", "")) == "heal":
				return p
	return {}

func _ensure_nurse() -> void:
	if not is_center(key) or not chunks.has(key):
		return
	for p in map.get("people", []):
		if String(p.get("action", "")) == "heal":
			return
	var n := _center_nurse(map)
	if not n.is_empty():
		_add_person(chunks[key].node, n)

func blackout() -> void:
	if events != null and events.soft_loss():
		return                    # Let's Go's first rival battle: lose it and the story carries on where you stand
	var tw := create_tween()
	tw.tween_property(_fade, "color:a", 1.0, 0.5)
	await tw.finished
	var room := String(Save.data.get("pk_last_pc", ""))
	var spot := Vector3.INF
	if room != "":
		var j = JSON.parse_string(FileAccess.get_file_as_string(A.path(room + "/map.json")))
		if typeof(j) == TYPE_DICTIONARY:
			var near := Vector3.INF
			var nurse := _center_nurse(j)
			if not nurse.is_empty():
				near = Vector3(nurse.pos[0], 0, float(nurse.pos[2]) + 3.0)
			if near != Vector3.INF:
				spot = open_spot(j, near)
	if spot == Vector3.INF:
		# No Center yet: your house, downstairs, just inside the front door (owner, 14 Dec 2026: (5, 5) put you inside
		# Mom's table, whose middle is walkable in Let's Go's grid; open_spot now only takes floor reachable from a door).
		room = "t001r01"
		region = "world"
		var j2 = JSON.parse_string(FileAccess.get_file_as_string(A.path(room + "/map.json")))
		spot = open_spot(j2, Vector3(4.0, 0, 6.5)) if typeof(j2) == TYPE_DICTIONARY else Vector3(4.0, 0, 6.5)
	if room != "t001r01":
		region = String(Save.data.get("pk_last_pc_region", region))   # the Center may be in another region
	_after_battle = [room, spot]

## The walkable point of a room / chunk (its map.json "walk") nearest `near` with 0.5 m of walkable floor all round.
static func open_spot(m: Dictionary, near: Vector3) -> Vector3:
	var w: Dictionary = m.get("walk", {}) if m.get("walk") != null else {}
	if w.is_empty():
		return near
	var cw := int(w.w)
	var ch := int(w.h)
	var cell := float(w.cell)
	var g := Marshalls.base64_to_raw(String(w.walk)).decompress(cw * ch, FileAccess.COMPRESSION_DEFLATE)
	var r := int(ceil(0.5 / cell))
	var reach := _reachable(m, g, cw, ch, cell)
	var best := Vector3.INF
	var bd := INF
	for j in range(r, ch - r):
		for i in range(r, cw - r):
			var x := float(w.origin[0]) + (i + 0.5) * cell
			var z := float(w.origin[1]) + (j + 0.5) * cell
			var d := Vector2(x - near.x, z - near.z).length()
			if d >= bd or d > 8.0:
				continue
			var ok := reach.is_empty() or reach[j * cw + i] == 1
			for dj in range(-r, r + 1):
				for di in range(-r, r + 1):
					if g[(j + dj) * cw + i + di] != 1:
						ok = false
						break
				if not ok:
					break
			if ok:
				bd = d
				best = Vector3(x, 0, z)
	return best if best != Vector3.INF else near

## Walkable cells joined to one of the map's doors (flood fill from the walkable cell nearest each door, within 2 m), so
## a spot is never inside furniture whose outline alone blocks the grid (a table's middle). Empty = no doors (keep all).
static func _reachable(m: Dictionary, g: PackedByteArray, cw: int, ch: int, cell: float) -> PackedByteArray:
	var w: Dictionary = m.walk
	var out := PackedByteArray()
	var stack: Array[int] = []
	out.resize(cw * ch)
	for d in m.get("doors", []):
		var dp: Array = d.get("pos", [])
		if dp.size() < 3:
			continue
		var bi := -1
		var bd := 2.0
		var ci := int((float(dp[0]) - float(w.origin[0])) / cell)
		var cj := int((float(dp[2]) - float(w.origin[1])) / cell)
		var k := int(ceil(2.0 / cell))
		for j in range(maxi(cj - k, 0), mini(cj + k + 1, ch)):
			for i in range(maxi(ci - k, 0), mini(ci + k + 1, cw)):
				if g[j * cw + i] == 1:
					var dd := Vector2(i - ci, j - cj).length() * cell
					if dd < bd:
						bd = dd
						bi = j * cw + i
		if bi >= 0 and out[bi] == 0:
			out[bi] = 1
			stack.append(bi)
	if stack.is_empty():
		return PackedByteArray()
	while not stack.is_empty():
		var c: int = stack.pop_back()
		var ci2 := c % cw
		var cj2 := c / cw
		for o in [[1, 0], [-1, 0], [0, 1], [0, -1]]:
			var ni: int = ci2 + o[0]
			var nj: int = cj2 + o[1]
			if ni < 0 or nj < 0 or ni >= cw or nj >= ch:
				continue
			var n := nj * cw + ni
			if out[n] == 0 and g[n] == 1:
				out[n] = 1
				stack.append(n)
	return out

## Pokémon models keep their own materials (Shield's and Scarlet's): nothing to swap here.
## The field has no ambient light (Let's Go's toon shader carries its own shadow colour), so a Pokémon's side away from
## the sun drew black (owner's shot of 0.1.14: "the colors are too dark"): its surfaces get a fill of their own colour.
const POKE_FILL := 0.45
func _lit(pm: Node3D) -> void:
	for mi in pm.find_children("*", "MeshInstance3D", true, false):
		var m: Mesh = (mi as MeshInstance3D).mesh
		if m == null:
			continue
		for i in m.get_surface_count():
			var mat = (mi as MeshInstance3D).get_active_material(i)
			if mat is ShaderMaterial and (mat as ShaderMaterial).shader != null:
				var sh: Shader = (mat as ShaderMaterial).shader
				if sh.resource_path.ends_with("swsh_base.gdshader") or sh.resource_path.ends_with("swsh_layer.gdshader"):
					(mat as ShaderMaterial).set_shader_parameter("fill", POKE_FILL)

## Pokémon are drawn bigger than life in this app (owner, 0.1.14: "Pikachu is really small"): small ones most (a
## 0.4 m Pikachu x1.64), nothing for 2 m and up. OURS. RtBattle asks for it; rides keep life size (the hero's ride
## motions fit the mount exactly).
func display_boost(h: float) -> float:
	return clampf(1.8 - 0.4 * h, 1.0, 1.7)

# --- wild Pokémon (Let's Go shows them walking about in its tall grass; walking into one starts a battle) -------------

const WILD_MAX := 5
const WILD_NEAR := 6.0
const WILD_FAR := 26.0

func _grass_cells_near(r: float) -> Array:
	var out := []
	for id in chunks:
		var c: Dictionary = chunks[id]
		var d: Dictionary = (c.data as Dictionary)
		if (d.get("wild", []) as Array).is_empty():
			continue
		for rel in d.get("grass", {}):
			for p in d.grass[rel]:
				var q := Vector3(p[0], p[1], p[2])
				var dd := Vector2(q.x - pos.x, q.z - pos.z).length()
				if dd > WILD_NEAR and dd < r:
					out.append([q, id])
	return out

func _wild_tick(dt: float) -> void:
	if quiet:
		return
	for w in _wild.duplicate():
		if not is_instance_valid(w.node):
			_wild.erase(w)
			continue
		var here: Vector3 = w.node.position
		if Vector2(here.x - pos.x, here.z - pos.z).length() > WILD_FAR + 12.0 or (bool(w.get("water", false)) and not surfing and battle == null):
			w.node.queue_free()
			_wild.erase(w)
			continue
		if battle == null:
			_wild_step(w, dt)
	_wild_t -= dt
	if _wild_t > 0.0 or _wild_loading or _wild.size() >= WILD_MAX or battle != null:
		return
	_wild_t = 1.2
	if surfing:
		_swimmer_spawn()
		return
	var cells := _grass_cells_near(WILD_FAR)
	var table: Array = []
	var spot := Vector3.INF
	if not cells.is_empty():
		var pick: Array = cells[randi() % cells.size()]
		table = wild_table(chunks[pick[1]].data as Dictionary)
		spot = pick[0]
	elif key != "world":
		# a cave: Let's Go's Pokémon walk about anywhere on the floor you're on
		for f in map.get("floors", []):
			if (f.get("wild", []) as Array).is_empty():
				continue
			if pos.x < float(f.lo[0]) - 1.0 or pos.x > float(f.hi[0]) + 1.0 or pos.z < float(f.lo[1]) - 1.0 or pos.z > float(f.hi[1]) + 1.0:
				continue
			for _i in 8:
				var a := randf() * TAU
				var r := randf_range(WILD_NEAR, WILD_FAR * 0.7)
				var q := Vector3(pos.x + cos(a) * r, 0, pos.z + sin(a) * r)
				if q.x > float(f.lo[0]) and q.x < float(f.hi[0]) and q.z > float(f.lo[1]) and q.z < float(f.hi[1]) \
						and walkable(q.x, q.z):
					q.y = height_at(q.x, q.z)
					spot = q
					table = wild_table(f)
					break
			break
	if spot == Vector3.INF:
		return
	var e := _weighted(table)
	if not e.is_empty():
		_wild_put(e, spot)

func _weighted(table: Array) -> Dictionary:
	var tot := 0.0
	for e in table:
		tot += float(e.weight)
	var r := randf() * tot
	for e in table:
		r -= float(e.weight)
		if r <= 0.0:
			return e
	return {}

## HGSS's time of day (Johto, tools/kit/hgss_wild.py): morning 4:00-9:59, day 10:00-19:59, night 20:00-3:59 on the
## phone's clock. A chunk / floor with `wild_time` uses that time's table, else its plain `wild` (Kanto: Let's Go's).
static var force_hour := -1        # tests only
static func time_bucket() -> String:
	var h := force_hour if force_hour >= 0 else int(Time.get_datetime_dict_from_system().hour)
	if h >= 4 and h < 10:
		return "morn"
	if h >= 10 and h < 20:
		return "day"
	return "nite"

static func wild_table(d: Dictionary) -> Array:
	var wt: Dictionary = d.get("wild_time", {})
	var t: Array = wt.get(time_bucket(), [])
	if not t.is_empty():
		return t
	return d.get("wild", []) as Array

## Swimmers (Johto's Surf tables): while you Sea Skim, Pokémon from the water's `surf` table (the chunk's, or the cave
## floor's) surface on open water near you; skimming into one starts the battle on the water. How many and where is OURS.
func _swimmer_spawn() -> void:
	for _i in 10:
		var a := randf() * TAU
		var r := randf_range(WILD_NEAR, WILD_FAR * 0.7)
		var q := Vector3(pos.x + cos(a) * r, 0, pos.z + sin(a) * r)
		if _cell_val(q.x, q.z) != 3:
			continue
		var table := _surf_table(q)
		if table.is_empty():
			continue
		q.y = _ground_h(q.x, q.z, true)
		var e := _weighted(table)
		if not e.is_empty():
			_wild_put(e, q, true)
		return

func _surf_table(q: Vector3) -> Array:
	if key == "world":
		for id in chunks:
			var c: Dictionary = chunks[id]
			if _cell(c, q.x, q.z) >= 0:
				var t: Array = (c.data as Dictionary).get("surf", [])
				if not t.is_empty():
					return t
		return []
	var f := _floor_at(q)
	return f.get("surf", []) as Array

func _floor_at(q: Vector3) -> Dictionary:
	for f in map.get("floors", []):
		if q.x >= float(f.lo[0]) - 1.0 and q.x <= float(f.hi[0]) + 1.0 and q.z >= float(f.lo[1]) - 1.0 and q.z <= float(f.hi[1]) + 1.0:
			return f
	return {}

func _wild_put(e: Dictionary, spot: Vector3, water := false) -> Dictionary:
	_wild_loading = true
	var dex := int(e.dex)
	var path: String = await ModelCache.fetch(ModelCache.key_for(dex))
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
	var roll := randi() % 256
	var sc := BattleRules.world_scale(pm, dex, roll, b)
	sc *= display_boost(b.size.y * sc)
	var sp := {"dex": dex, "min": int(e.min), "max": int(e.max), "speed": 1.2}
	var w := {"node": pm, "sp": sp, "target": spot, "wait": randf_range(0.5, 3.0), "walking": false,
		"offset": 0.0, "scale": sc, "grow": 0.0, "roll": roll, "h": b.size.y * sc, "home": Vector2(spot.x, spot.z), "home_r": 4.0,
		"water": water}
	pm.scale = Vector3.ONE * 0.001
	pm.rotation.y = randf() * TAU
	_wild_anim(w, "field_00")
	BattleRules.init()
	var _sp_types: Array = (BattleRules.species.get(str(dex), {}) as Dictionary).get("types", [])
	var _hover := 0.0 if water else BattleRules.hover_height(dex, _sp_types, float(w.h))
	w.offset = -pm.posed_floor() * sc + _hover
	if water:
		w.sink = minf(float(w.h) * 0.2, 0.4)   # swimmers sit low in the water (OURS); back up for the battle
		w.offset -= float(w.sink)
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
	if w.grow < 1.0:
		w.grow = minf(1.0, w.grow + dt / 0.4)
		pm.scale = Vector3.ONE * float(w.scale) * w.grow
	var here := pm.position - Vector3(0, w.offset, 0)
	var to_me := Vector2(pos.x - here.x, pos.z - here.z)
	if to_me.length() < 0.5 + float(w.get("h", 0.5)) * 0.5 and not _busy and not _fading:
		_wild_meet(w)
		return
	if not w.walking:
		w.wait -= dt
		if w.wait > 0.0:
			return
		for _try in 8:
			var a := randf() * TAU
			var r := randf_range(1.0, 3.5)
			var t := here + Vector3(cos(a) * r, 0, sin(a) * r)
			if Vector2(t.x, t.z).distance_to(w.home) > float(w.home_r) or not _wild_line_ok(here, t, bool(w.get("water", false))):
				continue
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
	var wet := bool(w.get("water", false))
	if not _ground_ok(nx, nz, wet) or absf(_ground_h(nx, nz, wet) - here.y) > 0.35:
		w.walking = false                   # never over a wall, ledge or cliff (owner, 12 Dec 2026)
		w.wait = randf_range(0.5, 2.0)
		_wild_anim(w, "field_00")
		return
	pm.position = Vector3(nx, _ground_h(nx, nz, wet) + w.offset, nz)
	pm.rotation.y = lerp_angle(pm.rotation.y, atan2(d.x, d.y), 1.0 - exp(-8.0 * dt))

## Wild Pokémon stay on plain ground (walk grid 1: never walls, ledges, water or trees) and never change height by
## more than a step between two points 0.25 m apart (so no walking up or down terraces).
func _ground_ok(x: float, z: float, water := false) -> bool:
	var want := 3 if water else 1
	for tr in _trees:
		if not tr.cut and Vector2(x - tr.pos.x, z - tr.pos.z).length() < TREE_R:
			return false
	for id in chunks:
		var c: Dictionary = chunks[id]
		var k := _cell(c, x, z)
		if k >= 0 and int((c.walk as PackedByteArray)[k]) == want:
			return true
	return false

func _ground_h(x: float, z: float, water := false) -> float:
	var want := 3 if water else 1
	for id in chunks:
		var c: Dictionary = chunks[id]
		var k := _cell(c, x, z)
		if k >= 0 and int((c.walk as PackedByteArray)[k]) == want:
			return (c.hb as PackedByteArray).decode_half(k * 2)
	return 0.0

func _wild_line_ok(a: Vector3, b: Vector3, water := false) -> bool:
	var n := maxi(1, int(Vector2(b.x - a.x, b.z - a.z).length() / 0.25))
	var last := _ground_h(a.x, a.z, water)
	for i in range(1, n + 1):
		var q := a.lerp(b, float(i) / n)
		if not _ground_ok(q.x, q.z, water):
			return false
		var hq := _ground_h(q.x, q.z, water)
		if absf(hq - last) > 0.35:
			return false
		last = hq
	return true

## Dodge (RtBattle): the trainer rolls `dist` metres the way `dir` points with the "roll" motion (Legends Z-A's player
## roll moved onto Let's Go's hero by tools/lge_chara.py; borrowed.md). Stops at walls / ledges.
func roll_motion(dir: Vector3, dist: float) -> void:
	if _hopping:
		return
	_hopping = true
	heading = atan2(dir.x, dir.z)
	player.rotation.y = heading
	var has_roll := anim != null and anim.has_animation("roll")
	if has_roll:
		anim.speed_scale = 1.0
		anim.play("roll", 0.05, 1.0 / ROLL_TIME)
		_state = "roll"
	var from := pos
	var t := 0.0
	var last := from
	while t < ROLL_TIME:
		await get_tree().process_frame
		t += get_process_delta_time()
		var k := minf(1.0, t / ROLL_TIME)
		var q := from + dir * dist * (1.0 - pow(1.0 - k, 2.0))
		if not walkable(q.x, q.z):
			break
		q.y = height_at(q.x, q.z)
		pos = q
		last = q
	pos = last
	_hopping = false
	_play("idle")

const ROLL_TIME := 0.7

# --- ice (HGSS's Ice Path: TILE_BEHAVIOR_ICE = walk value 9, written by tools/kit/hgss_rooms.py / johto_ice.py): stepping
# onto ice sends you sliding straight on, one HGSS tile (1 m) at a time on the tile line, until the next tile is ground
# (you stop on it) or a wall / rock (you stop before it). The way is the stick's main direction; the speed is OURS. ------

const ICE := 9
const SLIDE_SPEED := 5.0
var _slide_to := Vector3.INF
var _slide_dir := Vector3.ZERO
var slides := 0                     # tests: slides started
var slide_ends: Array = []          # tests: where each slide stopped

func _tile_mid(x: float, z: float) -> Vector2:
	for id in chunks:
		var c: Dictionary = chunks[id]
		if _cell(c, x, z) >= 0:
			var o: Vector2 = c.wo
			return Vector2(o.x + floor(x - o.x) + 0.5, o.y + floor(z - o.y) + 0.5)
	return Vector2(floor(x) + 0.5, floor(z) + 0.5)

## Called when you push `dir` on foot: starts a slide when the tile you're on or the next one is ice. True = sliding.
func _ice_start(dir: Vector3) -> bool:
	var ax := Vector3(signf(dir.x), 0, 0) if absf(dir.x) >= absf(dir.z) else Vector3(0, 0, signf(dir.z))
	var here := _tile_mid(pos.x, pos.z)
	var on_ice := _cell_val(here.x, here.y) == ICE
	var nxt := here + Vector2(ax.x, ax.z)
	if not on_ice and _cell_val(nxt.x, nxt.y) != ICE:
		return false
	if not on_ice:
		# step onto the ice only once you're at the edge of your tile, so you don't jump a tile ahead
		var edge := (Vector2(pos.x, pos.z) - here).dot(Vector2(ax.x, ax.z))
		if edge < 0.3 or not walkable(nxt.x, nxt.y):
			return false
	var t := here
	while true:
		var n2 := t + Vector2(ax.x, ax.z)
		if not walkable(n2.x, n2.y):
			break                                # a wall: stop before it
		t = n2
		if _cell_val(t.x, t.y) != ICE:
			break                                # ground: stop on it
		if t.distance_to(here) > 64.0:
			break
	if t == here:
		return false
	_slide_dir = ax
	_slide_to = Vector3(t.x, 0, t.y)
	pos.x = here.x if ax.x == 0.0 else pos.x     # onto the tile line
	pos.z = here.y if ax.z == 0.0 else pos.z
	heading = atan2(ax.x, ax.z)
	slides += 1
	_play("idle")
	return true

func _slide_step(dt: float) -> void:
	var to := Vector2(_slide_to.x - pos.x, _slide_to.z - pos.z)
	var d := minf(SLIDE_SPEED * dt, to.length())
	if to.length() > 0.001:
		var m := to.normalized() * d
		pos.x += m.x
		pos.z += m.y
	if to.length() - d < 0.001:
		pos.x = _slide_to.x
		pos.z = _slide_to.z
		slide_ends.append(Vector3(pos.x, 0, pos.z))
		_slide_to = Vector3.INF
		_slide_dir = Vector3.ZERO

func _wild_meet(w: Dictionary) -> void:
	if battle != null:
		return
	out_back()
	_wild.erase(w)
	w.node.scale = Vector3.ONE * float(w.scale)
	if w.has("sink"):
		w.offset += float(w.sink)
		w.erase("sink")
	if riding == "land":
		_unmount()
	_play("idle")
	var lv := randi_range(int(w.sp.min), int(w.sp.max))
	var mate := _coop_mate()
	if mate != "":                               # part (e): your teammate is near: fight it together (pk_coop.gd)
		battle = PkCoop.begin_host(self, w, lv, net, mate, String(remote.players[mate].get("name", "Your partner")))
	else:
		battle = RtBattle.begin(self, w, lv)
	battle.finished.connect(func(result: String):
		battle = null
		var pm: Node3D = w.node
		if is_instance_valid(pm) and result != "lose":
			var tw := create_tween()
			tw.tween_property(pm, "scale", Vector3.ONE * 0.001, 0.4)
			tw.tween_callback(pm.queue_free)
		update_music())

func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_CLOSE_REQUEST or what == NOTIFICATION_APPLICATION_PAUSED:
		if _ready_done:
			save()

# --- the story (tools/lge_story.py -> story.json): Gym Leaders, the Elite Four, the Champion and the Hall of Fame, with
# Let's Go's own teams, spots and lines; Badges in Save.data.badges (names, in the order won); locked doors. ----------------

var _story := {}
var events: PkEvents          # Let's Go's Kanto story events (pk_events.gd)
var follower: PkFollower      # the lead Pokémon walking with you (pk_follower.gd)
var out: PkOut                # your lead out on the field, you walking as it (pk_out.gd)
var _out_k := 0.0             # 0..1: the camera easing in while your Pokémon is out

func out_on() -> bool:
	return out != null and out.active

## Bring your Pokémon back if it's out (the trainer is where you act from again).
func out_back(instant := false) -> void:
	if out != null and out.active:
		out.back(instant)

## The party ribbon's ▲: send your lead out / bring it back. False = it can't go out now.
func toggle_out() -> bool:
	return out != null and out.toggle()

## Whether you stand inside an outdoor chunk's bounds (world/index.json).
func _in_chunk(id: String) -> bool:
	if key != "world":
		return false
	var c: Dictionary = (index.get("chunks", {}) as Dictionary).get(id, {})
	var b: Array = c.get("bounds", [])
	return b.size() == 4 and pos.x >= float(b[0]) and pos.x <= float(b[2]) and pos.z >= float(b[1]) and pos.z <= float(b[3])

## Where a story person walks off to: the nearest door of the place, else 6 m on from where they stand.
func _leave_point(from: Vector3) -> Vector3:
	var best := Vector3.INF
	for d in _doors():
		var dp := Vector3(float(d.pos[0]), 0, float(d.pos[2]))
		if best == Vector3.INF or dp.distance_to(from) < best.distance_to(from):
			best = dp
	if best == Vector3.INF or best.distance_to(from) > 30.0:
		best = from + Vector3(0, 0, 6.0)
	return best

## A place's people again after an event: the story moved on, so some come, some go.
func _refresh_people(place: String) -> void:
	if not chunks.has(place):
		return
	var node: Node3D = chunks[place].node
	for n in people.duplicate():
		if is_instance_valid(n.node) and n.node.get_parent() == node:
			people.erase(n)
			n.node.queue_free()
	for p in (chunks[place].data as Dictionary).get("people", []):
		_add_person(node, p)
	for p in (_story.get("world", {}) as Dictionary).get(place, []):
		if _story_ok(p):
			_add_person(node, p)
	if place == key:
		for p in (_story.get("rooms", {}) as Dictionary).get(key, []):
			if _story_ok(p):
				_add_person(node, p)

func _load_story() -> void:
	if _story.is_empty() and FileAccess.file_exists(A.path("story.json")):
		var j = JSON.parse_string(FileAccess.get_file_as_string(A.path("story.json")))
		if typeof(j) == TYPE_DICTIONARY:
			_story = j
			Save.extra_items = j.get("items", {})     # Let's Go's key items the story hands over

## Let's Go's partner (the first Pokémon you had) decides which rival is the Champion.
static func partner_dex() -> int:
	var c: Array = Save.data.get("caught", [])
	return int(c[0]) if not c.is_empty() else 133

func _add_story_people() -> void:
	_load_story()
	if not chunks.has(key):
		return
	for p in (_story.get("rooms", {}) as Dictionary).get(key, []):
		if _story_ok(p):
			_add_person(chunks[key].node, p)

## Whether a story person is here now: the rival who took the other partner, after the trainers they wait for, gone once
## beaten if they move on, post-game ones only once you're Champion.
func _story_ok(p: Dictionary) -> bool:
	if p.has("if_partner") and int(p.if_partner) != partner_dex():
		return false
	var b: Array = Save.data.get("beaten", [])
	if p.has("needs") and not (p.needs as Array).all(func(x): return b.has(String(x))):
		return false                     # appears once the story gets there (Giovanni after Archer, Blue after Giovanni)
	if p.get("leaves", false) and p.has("trainer") and b.has(String(p.trainer.id)):
		return false                     # villains and the rival move on once beaten
	if p.get("champion_only", false) and not Save.data.get("champion", false):
		return false
	if p.has("badges") and (Save.data.get("badges", []) as Array).size() < int(p.badges):
		return false
	if p.has("once") and (Save.data.get("flags", {}) as Dictionary).has(String(p.once)):
		return false                     # a talk-only scene that's been seen: they've moved on
	return true

## Blue at the Viridian Gym talks until you're Champion, then battles (main_event_1230: "I think you've got a bigger
## challenge to face right now").
func _may_battle(p: Dictionary) -> bool:
	return String(p.get("battle_if", "")) != "champion" or bool(Save.data.get("champion", false))

## A door the story keeps shut: says why, steps you back. True when it stopped you.
func _door_locked(dest: String, d: Dictionary, moving: Vector3) -> bool:
	_load_story()
	for l in _story.get("locks", []):
		if String(l.room) != dest:
			continue
		if l.has("door"):
			if key != dest or Vector2(float(d.pos[0]) - float(l.door[0]), float(d.pos[2]) - float(l.door[1])).length() > 1.0:
				continue
		elif key == dest:
			continue
		var shut := false
		if l.has("badges") and (Save.data.get("badges", []) as Array).size() < int(l.badges):
			shut = true
		if l.has("beaten"):
			var need: Array = l.beaten if l.beaten is Array else [l.beaten]
			var b: Array = Save.data.get("beaten", [])
			shut = shut or not need.any(func(x): return b.has(String(x)))
		if not shut:
			continue
		_bounce(l.get("lines", []), moving)
		return true
	return false

func _bounce(lines: Array, moving: Vector3) -> void:
	_busy = true
	_play("idle")
	pos -= Vector3(moving.x, 0, moving.z).normalized() * 0.6
	_arrived = pos
	await _say(lines)
	_busy = false

func _story_win(p: Dictionary) -> void:
	if p.has("badge"):
		var bs: Array = Save.data.get("badges", [])
		if not bs.has(String(p.badge)):
			bs.append(String(p.badge))
			Save.data["badges"] = bs
	if p.get("champion", false):
		Save.data["champion"] = true
	Save.save_game()

# --- online (multiplayer part a: presence) --------------------------------------------------------------------------------

var net: PkNet = null
var remote: PkRemote = null

## What other players see of you (sent through PkNet, which only sends changes).
func _net_state(full := false) -> Dictionary:
	var me: Vector3 = player.position if out != null and out.active else pos      # others see the trainer
	var d := {"area": key, "p": [snappedf(me.x, 0.01), snappedf(me.y, 0.01), snappedf(me.z, 0.01)],
		"h": snappedf(player.rotation.y if out_on() else heading, 0.01), "s": _state if _state != "" else "idle",
		"mount": {"dex": _ride_dex, "kind": riding} if riding != "" and _ride_dex > 0 else null,
		"partner": partner_dex() if partner != null and partner.visible else 0}
	var fd := 0
	var fs := false
	if follower != null and follower.pm != null and follower.pm.visible:
		fd = follower.dex
		fs = bool(follower.mon.get("shiny", false))
	d["follower"] = {"dex": fd, "shiny": fs} if fd > 0 else null
	d["b"] = battle.net_b() if battle != null and is_instance_valid(battle) else null   # parts (d)-(e): your fight
	if full:
		d["name"] = String(Save.data.get("name", "Trainer"))
		d["gender"] = gender
	return d

const COOP_RANGE := 40.0      # part (e): a teammate this near joins your battles

## Your teammate, if they're online, near you and not in a battle of their own ("" otherwise).
func _coop_mate() -> String:
	if remote == null or net == null or not net.connected or remote.team_with == "":
		return ""
	var id: String = remote.team_with
	if not remote.players.has(id):
		return ""
	var pl: Dictionary = remote.players[id]
	if pl.b != null or (pl.node as Node3D).position.distance_to(pos) > COOP_RANGE:
		return ""
	return id

## Part (e): your teammate started a battle near you ("co_start"): join it.
func start_coop(m: Dictionary) -> void:
	var sid := String(m.get("sid", ""))
	var t := 0.0
	while (_busy or _fading) and t < 2.0:
		await get_tree().process_frame
		t += get_process_delta_time()
	if battle != null or _busy or _fading or riding == "fly":
		net.co({"t": "co_no", "sid": sid})
		return
	if riding != "":
		_unmount()
	_play("idle")
	if String(m.get("kind", "")) == "wild":
		_show_toast("Helping %s!" % String(remote.players.get(String(m.get("from", "")), {}).get("name", "your partner")))
		var b := PkCoop.begin_guest(self, net, m)
		battle = b
		b.finished.connect(func(_r: String):
			battle = null
			var fn = b.guest_foe()
			if fn != null and is_instance_valid(fn):
				var tw := create_tween()
				tw.tween_property(fn, "scale", Vector3.ONE * 0.001, 0.4)
				tw.tween_callback(fn.queue_free)
			update_music())
		return
	# a trainer: your half of their team, thrown out by the trainer as you see them here
	var tr: Dictionary = PkPvp._ints(m.get("tr", {}))
	var node: Node3D = null
	for n in people:
		var td = (n.data as Dictionary).get("trainer")
		if td is Dictionary and String(td.get("id", "")) == String(tr.get("id", "-")) and is_instance_valid(n.node):
			node = n.node
			break
	var temp: Node3D = null
	if node == null:
		temp = Node3D.new()
		add_child(temp)
		var a: Array = m.get("at", [0, 0, 0])
		temp.position = Vector3(float(a[0]), float(a[1]), float(a[2]))
		node = temp
	net.co({"t": "co_join", "sid": sid})
	battle = RtBattle.begin_trainer(self, tr, node)
	battle.finished.connect(func(_r: String):
		battle = null
		if temp != null and is_instance_valid(temp):
			temp.queue_free()
		update_music())

## Part (d): a battle request was accepted: fight the other player where you both stand (pk_pvp.gd).
func start_pvp(d: Dictionary) -> void:
	var sid := String(d.get("sid", ""))
	var t := 0.0
	while (_busy or _fading) and t < 2.0:           # the Accept list closing, a talk window
		await get_tree().process_frame
		t += get_process_delta_time()
	if battle != null or _busy or _fading or riding == "fly" or remote == null:
		net.bt({"t": "bt_quit", "sid": sid})
		push_warning("PkPvp: can't start (battle %s, busy %s, fading %s, riding %s)" % [battle != null, _busy, _fading, riding])
		_show_toast("You can't battle right now.")
		return
	if riding != "":
		_unmount()
	_play("idle")
	var id := String(d.get("with", ""))
	var av: Node3D = remote.players[id].node if remote.players.has(id) else null
	battle = PkPvp.begin_pvp(self, net, d, av)
	battle.finished.connect(func(_r: String):
		battle = null
		update_music())

func _net_note(tx: String) -> void:
	push_warning("PkNet: " + tx)
	if _box == null or not _box.visible:
		_show_toast(tx)

var _toast: Label = null
func _show_toast(tx: String) -> void:
	if _toast == null:
		var cl := CanvasLayer.new()
		cl.layer = 6
		add_child(cl)
		_toast = Label.new()
		_toast.add_theme_font_size_override("font_size", 26)
		_toast.add_theme_color_override("font_outline_color", Color(0.05, 0.08, 0.2))
		_toast.add_theme_constant_override("outline_size", 8)
		_toast.position = Vector2(24, 24)
		_toast.mouse_filter = Control.MOUSE_FILTER_IGNORE
		cl.add_child(_toast)
	_toast.text = tx
	_toast.visible = true
	_toast.modulate.a = 1.0
	var tw := create_tween()
	tw.tween_interval(3.0)
	tw.tween_property(_toast, "modulate:a", 0.0, 0.6)

## Online: a Chat button (top right) -> the phone's keyboard -> everyone in your area (pk_remote.gd shows it).
func _chat_button() -> void:
	var cl := CanvasLayer.new()
	cl.layer = 5
	add_child(cl)
	var b := Button.new()
	b.text = "Chat"
	b.add_theme_font_size_override("font_size", 28)
	b.custom_minimum_size = Vector2(130, 64)
	b.anchor_left = 1.0
	b.anchor_right = 1.0
	b.offset_left = -150
	b.offset_right = -20
	b.offset_top = 20
	b.offset_bottom = 84
	cl.add_child(b)
	var le := LineEdit.new()
	le.max_length = 140
	le.placeholder_text = "Say something"
	le.add_theme_font_size_override("font_size", 30)
	le.anchor_left = 0.08
	le.anchor_right = 0.92
	le.offset_top = 100
	le.offset_bottom = 170
	le.visible = false
	cl.add_child(le)
	b.pressed.connect(func():
		if _busy or battle != null:
			return
		le.visible = true
		le.text = ""
		le.grab_focus()
		_busy = true
		if DisplayServer.has_feature(DisplayServer.FEATURE_VIRTUAL_KEYBOARD):
			DisplayServer.virtual_keyboard_show("", Rect2(), DisplayServer.KEYBOARD_TYPE_DEFAULT, 140))
	var close := func(send: bool):
		if send and le.text.strip_edges() != "" and net != null:
			net.say(le.text.strip_edges())
		le.visible = false
		_busy = false
		if DisplayServer.has_feature(DisplayServer.FEATURE_VIRTUAL_KEYBOARD):
			DisplayServer.virtual_keyboard_hide()
	le.text_submitted.connect(func(_x): close.call(true))
	le.focus_exited.connect(func(): if le.visible: close.call(false))
	_chat_ui = b

var _chat_ui: Button = null
