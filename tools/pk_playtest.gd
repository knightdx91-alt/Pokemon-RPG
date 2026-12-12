extends SceneTree
## Scripted play test of the "Pokémon" app's Pallet Town + Route 1 (talk, a trainer battle, a wild battle, the music by
## place, the menu's save and the title's Continue):
##   xvfb-run -a ~/tools/godot --rendering-driver opengl3 --path game -s ../tools/pk_playtest.gd -- <report file>
## Needs the converted assets in user://pk/v1 and the Pokémon models it meets in user://models/v3 (Godot can't download
## through this environment's proxy). Autoloads are reached through root (their names don't resolve in a SceneTree script).

var out: FileAccess
var F: Node
var SV: Node
var MU: Node
var frames := 0
var step := 0
var t := 0.0              # seconds in the current step
var fails := 0
var note := {}

func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	out = FileAccess.open(args[0] if args.size() > 0 else "/tmp/pk_playtest.txt", FileAccess.WRITE)
	root.size = Vector2i(960, 540)

func log_line(s: String) -> void:
	print(s)
	out.store_line(s)
	out.flush()

func say(ok: bool, what: String) -> void:
	if not ok:
		fails += 1
	log_line(("PASS  " if ok else "FAIL  ") + what)

func next_to(n: int) -> void:
	step = n
	t = 0.0

func next() -> void:
	step += 1
	t = 0.0

func put(x: float, z: float, face: float) -> void:
	F.pos = Vector3(x, F.height_at(x, z), z)
	F.heading = face
	F._arrived = Vector3.INF
	F._place_camera(true)

func tap_through(limit := 40) -> int:
	var n := 0
	while F._box != null and F._box.visible and n < limit:
		F._next_page()
		n += 1
	return n

func _process(dt: float) -> bool:
	frames += 1
	t += dt
	if frames == 2:
		SV = root.get_node("Save")
		MU = root.get_node("Music")
		SV.new_game("Red", "boy", "Trace", 133, false)
		SV.data["location"] = {"scene": "pk_field", "inside": "", "name": "Pallet Town"}
		load("res://scripts/pk_assets.gd").offline = true      # the local conversion, not the published files
		var scr = load("res://scripts/pk_field.gd")
		scr.start = {"gender": "boy"}
		F = load("res://scenes/pk_field.tscn").instantiate()
		root.add_child(F)
		current_scene = F
		return false
	if frames < 3:
		return false
	if current_scene != F and current_scene != null and current_scene.get_meta("scene_id", "") == "pk_field":
		F = current_scene                # a door reloaded the scene
	if step >= 15 and step < 18:
		pass
	elif F == null or not F._ready_done:
		if t > 120.0:
			say(false, "the field never finished loading")
			return true
		return false
	match step:
		0:   # Pallet: the town's song
			if t > 2.0:
				say(MU.current == "lge_masara", "Pallet Town plays Let's Go's Pallet theme (%s)" % MU.current)
				put(15.03, 14.6, PI)     # just south of the man by the houses, facing him
				next()
		1:   # talk
			if t > 0.5:
				say(F._ah_slot == "talk", "the Z-A talk prompt shows in front of a townsperson")
				F._ah_cb.call()
				note.pages = 0
				next()
		2:
			if t > 0.4:
				note.pages = tap_through()
				say(note.pages >= 2, "talking shows his Let's Go lines (%d pages)" % note.pages)
				next()
		3:   # Route 1: the route's song, then the trainer sees you
			if t > 0.5:
				put(23.5, -32.8, PI)
				next()
		4:
			if t > 1.6:
				say(MU.current in ["lge_road1", "lge_eye_trainer"], "Route 1 plays the route theme or the trainer's eye music (%s)" % MU.current)
				say(not F._watching.is_empty() or (F._box != null and F._box.visible), "Youngster Ronny sees you and walks up")
				next()
		5:
			if F._box != null and F._box.visible:
				tap_through()
			if F.battle != null:
				say(true, "his lines end in a trainer battle")
				next()
			elif t > 15.0:
				say(false, "his lines end in a trainer battle")
				step = 8
		6:
			if t > 3.0:
				say(MU.current == "lge_vs_trainer", "the trainer battle plays Let's Go's trainer battle theme (%s)" % MU.current)
				say(F.battle.foe != null and not (F.battle.foe as Dictionary).is_empty(), "his Pokémon is out (%s)" % str((F.battle.foe as Dictionary).get("mon", {}).get("species", "?")))
				F.battle._end("win")
				next()
		7:
			if F._box != null and F._box.visible:
				tap_through()
			if t > 3.0 and F.battle == null:
				say((SV.data.get("beaten", []) as Array).size() > 0, "winning marks him beaten (%s)" % str(SV.data.get("beaten", [])))
				next()
		8:   # wild Pokémon in Route 1's grass
			if t < 0.1:
				put(20.5, -14.0, PI)
			if F._wild.size() > 0 and t > 3.0:
				var w: Dictionary = F._wild[0]
				say(true, "wild Pokémon appear in Route 1's grass (%d out, first dex %d)" % [F._wild.size(), int(w.sp.dex)])
				var q: Vector3 = w.node.position
				put(q.x, q.z + 0.2, PI)
				next()
			elif t > 40.0:
				say(false, "wild Pokémon appear in Route 1's grass")
				step = 11
		9:
			if F.battle != null:
				say(true, "walking into one starts a battle")
				next()
			elif t > 4.0:
				say(false, "walking into one starts a battle")
				step = 11
		10:
			if t > 3.0:
				say(MU.current == "lge_vs_wild", "the wild battle plays Let's Go's wild battle theme (%s)" % MU.current)
				F.battle._end("ran")
				step = 50
				t = 0.0
		50:  # a Route 1 ledge: walking south off it hops you down (z -32.4 .. -31.4 at x 23.5, 3.0 m -> 2.5 m)
			if t > 3.0 and F.battle == null:
				put(23.5, -33.4, 0.0)
				Input.action_press("ui_down")
				note.y0 = F.pos.y
				next_to(51)
		51:
			if t > 2.0:
				Input.action_release("ui_down")
				say(F.pos.z > -31.3 and F.pos.y < float(note.y0) - 0.3, "walking south off a Route 1 ledge hops you down (z %.2f, y %.2f -> %.2f)" % [F.pos.z, float(note.y0), F.pos.y])
				put(23.5, -30.6, PI)
				Input.action_press("ui_up")
				next_to(52)
		52:
			if t > 2.0:
				Input.action_release("ui_up")
				say(F.pos.z > -32.3 and F.pos.y < 2.8, "the same ledge can't be climbed from below (z %.2f, y %.2f)" % [F.pos.z, F.pos.y])
				next_to(11)
		11:  # into Oak's lab through its door
			if t > 3.0 and F.battle == null:
				F._go("t001r03", F._room_arrival("t001r03"), PI)
				next()
		12:
			if F.key == "t001r03" and t > 3.0:
				say(MU.current == "lge_labo", "Oak's lab plays Let's Go's lab theme (%s)" % MU.current)
				var roles := []
				for n in F.people:
					roles.append(String(n.data.get("role", "")))
				say(roles.has("doctor"), "Professor Oak is in his lab (%s)" % ", ".join(roles))
				next()
			elif t > 60.0:
				say(false, "the lab door loads the lab")
				return finish()
		13:  # menu save
			F._open_menu()
			next()
		14:
			if t > 1.5:
				say(F._menu != null and is_instance_valid(F._menu), "the Z-A main menu opens")
				F._menu._quick_save()
				var loc: Dictionary = SV.data.get("location", {})
				say(SV.has_save() and String(loc.get("scene", "")) == "pk_field" and String(loc.get("inside", "")) == "t001r03",
					"Save Progress writes where you are (%s)" % str(loc))
				F._menu.close()
				next()
		15:  # the title's Continue
			if t > 1.0:
				SV.data = {}
				var title = load("res://scenes/pk_title.tscn").instantiate()
				root.add_child(title)
				F.queue_free()
				F = null
				current_scene = title
				note.title = title
				next()
		16:
			if t > 2.0:
				note.title._start()
				next()
		17:
			if t > 1.0:
				var loc: Dictionary = SV.data.get("location", {})
				say(String(loc.get("inside", "")) == "t001r03", "the title loads the save and offers Continue")
				note.title._continue()
				next()
		18:
			if F != null and F._ready_done and t > 2.0:
				say(F.key == "t001r03", "Continue resumes in Oak's lab (%s)" % F.key)
				return finish()
			if t > 60.0:
				say(false, "Continue resumes the field")
				return finish()
	return false

func finish() -> bool:
	log_line("%d failed" % fails)
	return true
