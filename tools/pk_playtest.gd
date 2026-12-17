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

var only := -1               # second argument: run from that step, stop when the test goes back to an earlier one

func next_to(n: int) -> void:
	step = n if only < 0 or n >= only else 99999
	t = 0.0

func next() -> void:
	step += 1
	t = 0.0

func put(x: float, z: float, face: float) -> void:
	F.pos = Vector3(x, F.height_at(x, z), z)
	F.heading = face
	F._arrived = Vector3.INF
	F.cam_reset()                  # a battle may have turned the camera; the test's stick directions assume Let's Go's view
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
		var sj = JSON.parse_string(FileAccess.get_file_as_string(load("res://scripts/pk_assets.gd").dir() + "story.json"))
		var done := []                     # the story events are tested in 194; the other steps start past them
		for e in (sj.get("events", []) if typeof(sj) == TYPE_DICTIONARY else []):
			done.append("ev_" + String(e.id))
		SV.data["story_marks"] = done
		note.all_marks = done
		load("res://scripts/pk_assets.gd").offline = true      # the local conversion, not the published files
		var scr = load("res://scripts/pk_field.gd")
		scr.start = {"gender": "boy"}
		F = load("res://scenes/pk_field.tscn").instantiate()
		root.add_child(F)
		current_scene = F
		var a := OS.get_cmdline_user_args()
		if a.size() > 1:
			only = int(a[1])
			step = only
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
	if step == 99999:
		return finish()
	match step:
		0:   # Pallet: the town's song
			if t > 2.0:
				say(MU.current == "lge_masara", "Pallet Town plays Let's Go's Pallet theme (%s)" % MU.current)
				# just south of Pallet's townsperson (where Let's Go's own placement puts him), facing him
				var who = null
				for n in F.people:
					if not n.data.has("trainer") and (n.node as Node3D).position.distance_to(Vector3(20, 0, 15)) < 12.0:
						who = n
				var q: Vector3 = (who.node as Node3D).position if who != null else Vector3(22.53, 0, 17.97)
				put(q.x, q.z + 1.0, PI)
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
			if F._wild.size() > 0 and t > 3.0 and not note.has("roamed"):
				var w: Dictionary = F._wild[0]
				say(true, "wild Pokémon appear in Route 1's grass (%d out, first dex %d)" % [F._wild.size(), int(w.sp.dex)])
				note.roamed = true
				note.roam_bad = 0
				note.roam_n = 0
				note.roam_last = {}
				put(20.5, -4.0, PI)           # stand back so they roam without meeting you
				next_to(120)
			elif note.has("roamed") and F._wild.size() > 0:
				var w: Dictionary = F._wild[0]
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
				var b = F.battle
				say(b.pilot and F.piloting(), "Battle Style Control is on: the stick moves your Pokémon (the Move trainer chip swaps)")
				var bottom: float = b.hud.bottom_edge()
				say(bottom <= root.size.y, "the battle card and party row fit on screen (lowest %.0f of %d)" % [bottom, root.size.y])
				var dm: Vector3 = b.foe_node.position - b.me_node.position
				var am: float = rad_to_deg(absf(wrapf(b.me_node.rotation.y - atan2(dm.x, dm.z), -PI, PI)))
				say(am < 30.0, "your Pokémon faces the one it's fighting (%.0f deg off)" % am)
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
				if F.battle != null:           # a wild Pokémon on Route 1 may have walked into you during the ledge test
					F.battle._end("ran")
				put(9.03, -56.9, 0.0)          # south of Viridian's first cut tree (9.03, -55.53), facing it
				next_to(60)
		60:  # Chop Down with the partner Eevee
			if F._box != null and F._box.visible:
				tap_through()
			if F.battle != null and t > 1.0:
				F.battle._end("ran")
			var ready60: bool = F.walkable(9.03, -56.9) and not F._busy and F.battle == null
			if F.pos.distance_to(Vector3(9.03, F.pos.y, -56.9)) > 0.05 and not F._busy and F.battle == null:
				put(9.03, -56.9, 0.0)              # a battle / roll may have moved you: back in front of the tree
				t = minf(t, 2.0)
			if t > 3.0 and (ready60 or t > 20.0):
				note.tree = F._trees.filter(func(x): return Vector2(x.pos.x - 9.03, x.pos.z + 55.53).length() < 0.2)
				say(not F.walkable(9.03, -55.53), "Viridian's cut tree blocks the way")
				say(F._ah_slot == "tech", "a \"Chop Down\" prompt shows in front of it (slot %s busy %s battle %s pos %s)" % [F._ah_slot, F._busy, F.battle, F.pos])
				if F._ah_slot == "tech":
					F._ah_cb.call()
				next_to(61)
		61:
			if t > 5.0:
				var cut: bool = note.tree.size() > 0 and note.tree[0].cut
				say(cut and F.walkable(9.03, -55.53) and F.partner.get_parent() is BoneAttachment3D,
					"Eevee hops off, cuts it with Let's Go's tail swing, the way opens, Eevee is back on your head")
				# someone else: a party of one Bellsprout (Grass) at Viridian's second tree (15.03, -76.53)
				note.party = SV.data.party
				SV.data.party = [SV.make_pokemon(69, 5)]
				put(16.45, -76.53, -PI / 2)
				next_to(62)
		62:
			if t > 3.0:
				say(F._ah_slot == "tech", "Bellsprout (Grass) qualifies for Chop Down")
				if F._ah_slot == "tech":
					F._ah_cb.call()
				next_to(63)
		63:
			if t > 6.0:
				say(F.walkable(15.03, -76.53), "Bellsprout comes out, attacks, and the second tree is cut")
				SV.data.party = [SV.make_pokemon(19, 5)]
				var any_tree := false
				for x in F._trees:
					if not x.cut:
						any_tree = true
				F._technique_prompt()
				say(F._ah_slot != "tech", "Rattata (Normal) doesn't qualify: no prompt")
				SV.data.party = note.party
				put(15.03, -109.6, PI)        # Route 2, south of the gate into Viridian Forest
				next_to(70)
		70:  # Route 2's gate, walked straight through into Viridian Forest
			if t > 2.0 and not note.has("up"):
				note.up = true
				Input.action_press("ui_up")
			if F.key == "r002g01" and not note.has("gate"):
				note.gate = true
				say(true, "walking north into Route 2's gate puts you inside it")
			if note.has("gate") and F.key == "world" and F.pos.z < -140.0:
				Input.action_release("ui_up")
				say(F._area_at(F.pos) == "forest", "walking on through the gate's far side comes out in Viridian Forest (z %.1f)" % F.pos.z)
				next_to(71)
			elif t > 25.0:
				Input.action_release("ui_up")
				say(false, "through Route 2's gate into Viridian Forest (key %s, pos %s)" % [F.key, F.pos])
				next_to(71)
		71:
			if t > 2.5:
				say(MU.current == "lge_road2", "Viridian Forest plays a route theme for now (%s)" % MU.current)
				put(10.0, -290.0, PI)
				next_to(72)
		72:
			if t > 3.0:
				say(MU.current == "lge_nibi", "Pewter City plays Let's Go's Pewter theme (%s)" % MU.current)
				put(3.96, -283.9, PI)
				Input.action_press("ui_up")
				next_to(73)
		73:
			if F.key == "t003pc01":
				Input.action_release("ui_up")
				if t > 3.0:
					say(MU.current == "lge_pokecen", "Pewter's Pokémon Center: Let's Go's Center theme (%s)" % MU.current)
					for m in SV.data.party:
						m.hp = 1
					var nurse = null
					for n in F.people:
						if String(n.data.get("role", "")) == "nurse":
							nurse = n
					say(nurse != null, "the nurse is behind the counter")
					if nurse != null:
						F._talk(nurse)
					next_to(74)
			elif t > 15.0:
				Input.action_release("ui_up")
				say(false, "into Pewter's Pokémon Center (key %s)" % F.key)
				next_to(11)
		74:
			if F._box != null and F._box.visible:
				F._next_page()
			if t > 8.0:
				var m: Dictionary = SV.data.party[0]
				say(int(m.hp) == int(SV.stats(m).hp), "talking to her heals the party (%d / %d)" % [int(m.hp), int(SV.stats(m).hp)])
				next_to(75)
		75:  # Mt. Moon from Route 3: walk north into the cave mouth
			if t > 1.0:
				F._go("world", Vector3(115.46, 0, -318.3), PI)
				next()
		76:
			if F.key == "world" and F._ready_done and t > 2.0:
				F._arrived = Vector3.INF
				Input.action_press("ui_up")
				next()
		77:
			if F.key == "r004d01":
				Input.action_release("ui_up")
				say(Vector2(F.pos.x - 18.9, F.pos.z - 38.5).length() < 1.5, "Route 3's cave mouth leads to Let's Go's spot inside Mt. Moon (%s)" % str(F.pos))
				next()
			elif t > 15.0:
				Input.action_release("ui_up")
				say(false, "into Mt. Moon (key %s, pos %s)" % [F.key, str(F.pos)])
				next_to(11)
		78:
			if t > 12.0:
				say(MU.current == "lge_otsukimi", "Mt. Moon plays Let's Go's Mt. Moon theme (%s)" % MU.current)
				say(F._wild.size() > 0, "wild Pokémon walk about the cave floor (%d)" % F._wild.size())
				for w in F._wild:
					w.node.queue_free()
				F._wild.clear()
				F._wild_t = 999.0
				var b: Array = SV.data.get("beaten", [])
				for n in F.people:                  # the cave's trainers would stop the walk to the ladder / exit
					if n.data.has("trainer"):
						b.append(String(n.data.trainer.id))
				SV.data["beaten"] = b
				put(31.45, 17.4, PI)
				F._arrived = Vector3.INF
				Input.action_press("ui_up")
				next()
		79:
			if F.pos.x > 60.0 and not F._fading:
				Input.action_release("ui_up")
				say(Vector2(F.pos.x - 104.65, F.pos.z - 22.5).length() < 1.5, "a ladder leads to its own spot on the next floor (%s)" % str(F.pos))
				put(106.5, 5.6, PI)
				F._arrived = Vector3.INF
				Input.action_press("ui_up")
				next()
			elif t > 10.0:
				Input.action_release("ui_up")
				say(false, "the ladder takes you down (pos %s)" % str(F.pos))
				next_to(11)
		80:
			if F._fading or F.key == "world":
				Input.action_release("ui_up")     # held on, it walks you straight back in through Route 4's mouth
			if F.key == "world" and F._ready_done and t > 1.0:
				Input.action_release("ui_up")
				say(F._area_at(F.pos) == "area04", "Mt. Moon's far exit comes out on Route 4 (%s, %s)" % [F._area_at(F.pos), str(F.pos)])
				F._go("world", Vector3(254.61, 0, -273.6), PI)
				next()
			elif t > 15.0:
				Input.action_release("ui_up")
				say(false, "out of Mt. Moon (key %s, pos %s)" % [F.key, str(F.pos)])
				next_to(11)
		81:
			if F.key == "world" and F._ready_done and t > 3.0:
				say(MU.current == "lge_hanada", "Cerulean City plays Let's Go's Cerulean theme (%s)" % MU.current)
				F._arrived = Vector3.INF
				Input.action_press("ui_up")
				next()
		82:
			if F.key == "t004pc01":
				Input.action_release("ui_up")
			if F.key == "t004pc01" and t > 3.0:
				var roles := []
				for n in F.people:
					roles.append(String(n.data.get("role", "")))
				say(roles.has("nurse"), "Cerulean's Pokémon Center has its nurse (%s)" % ", ".join(roles))
				F._go("world", Vector3(254.6, 0, -271.0), 0.0)
				next_to(130)
		130:  # a recorded drag + pinch, one event a frame: the camera moves smoothly (no snaps when a finger lands / lifts)
			if F.key != "world" or not F._ready_done or t < 2.0:
				return false
			if not note.has("rec"):
				note.rec = 0
				note.dmax = 0.0
				note.amax = 0.0
				note.prev_p = F.cam.global_position
				note.prev_f = -F.cam.global_transform.basis.z
				var sz0: Vector2 = root.get_visible_rect().size
				note.a = Vector2(sz0.x * 0.75, sz0.y * 0.5)
				note.b = note.a + Vector2(160, 0)
				_touch(0, note.a, true)
			var i: int = note.rec
			if i < 40:
				note.a += Vector2(10, 3)
				_drag(0, note.a, Vector2(10, 3))
			elif i == 40:
				_touch(1, note.b, true)               # a second finger lands
			elif i < 60:
				note.b -= Vector2(6, 0)
				_drag(1, note.b, Vector2(-6, 0))
			elif i == 60:
				_touch(1, note.b, false)              # ...and lifts
			elif i < 75:
				note.a += Vector2(-8, 0)
				_drag(0, note.a, Vector2(-8, 0))
			elif i == 75:
				_touch(0, note.a, false)
			var pnow: Vector3 = F.cam.global_position
			var fnow: Vector3 = -F.cam.global_transform.basis.z
			var k60 := (1.0 / 60.0) / maxf(dt, 1.0 / 240.0)      # this machine draws a few frames a second: per 60th of a second
			var dd: float = pnow.distance_to(note.prev_p) * k60
			var da: float = rad_to_deg(fnow.angle_to(note.prev_f)) * k60
			note.dmax = maxf(note.dmax, dd)
			note.amax = maxf(note.amax, da)
			if not note.has("steps"):
				note.steps = []
			if dd > 0.0005:
				note.steps.append(dd)
			note.prev_p = pnow
			note.prev_f = fnow
			note.rec += 1
			if note.rec > 110:
				var st: Array = note.steps.duplicate()
				st.sort()
				var med: float = st[st.size() / 2] if st.size() > 0 else 0.0
				say(note.dmax < 0.3 and note.amax < 4.0 and note.dmax < med * 8.0 + 0.02,
					"the camera follows a drag and a pinch smoothly (per 60th of a second at most %.2f m, %.1f deg; median %.3f m)" % [note.dmax, note.amax, med])
				F.cam_reset()
				next_to(83)
		83:  # the player's camera: drag the right half to turn, pinch to zoom, double tap to reset
			if F.key == "world" and F._ready_done and t > 2.0:
				var sz: Vector2 = root.get_visible_rect().size
				var a := Vector2(sz.x * 0.75, sz.y * 0.5)
				_touch(0, a, true)
				for i in 10:
					_drag(0, a + Vector2(20.0 * (i + 1), 6.0 * (i + 1)), Vector2(20, 6))
				_touch(0, a + Vector2(200, 60), false)
				say(absf(F.cam_yaw) > 0.5 and F.cam_tilt > 0.0, "dragging the right half turns and tilts the camera (yaw %.2f, tilt %.1f)" % [F.cam_yaw, F.cam_tilt])
				var z0: float = F.cam_zoom
				_touch(0, a, true)
				_touch(1, a + Vector2(200, 0), true)
				for i in 5:
					_drag(1, a + Vector2(200 - 25.0 * (i + 1), 0), Vector2(-25, 0))
				_touch(1, a + Vector2(75, 0), false)
				_touch(0, a, false)
				say(F.cam_zoom > z0 * 1.2, "pinching in zooms the camera out / in (%.2f -> %.2f)" % [z0, F.cam_zoom])
				note.p0 = F.pos
				Input.action_press("ui_up")
				next()
		84:
			if t > 1.0:
				Input.action_release("ui_up")
				var mv: Vector3 = F.pos - note.p0
				var fwd := -Vector3(sin(F.cam_yaw), 0, cos(F.cam_yaw))
				say(mv.length() > 0.5 and mv.normalized().dot(fwd) > 0.7, "the stick's up walks away from the turned camera (dot %.2f)" % (mv.normalized().dot(fwd) if mv.length() > 0.01 else 0.0))
				say(F.cam.global_position.y > F.height_at(F.cam.global_position.x, F.cam.global_position.z) + 0.3, "the camera stays above the ground")
				var sz: Vector2 = root.get_visible_rect().size
				var a := Vector2(sz.x * 0.75, sz.y * 0.4)
				_touch(0, a, true)
				_touch(0, a, false)
				_touch(0, a, true)
				_touch(0, a, false)
				say(F.cam_yaw == 0.0 and F.cam_tilt == 0.0 and F.cam_zoom == 1.0, "a double tap puts Let's Go's view back")
				F._go("world", Vector3(265.51, 0, -220.9), PI)
				next_to(85)
		85:  # Route 5 -> the Underground Path -> Route 6 -> Vermilion
			if F.key == "world" and F._ready_done and t > 2.0:
				F._arrived = Vector3.INF
				Input.action_press("ui_up")
				next()
		86:
			if F.key == "r005u01" and t > 3.0:
				Input.action_release("ui_up")
				put(9.25, 5.8, PI)
				Input.action_press("ui_up")
				next()
			elif F.key == "r005u01":
				Input.action_release("ui_up")
			elif t > 15.0:
				Input.action_release("ui_up")
				say(false, "into Route 5's Underground Path house (key %s)" % F.key)
				next_to(11)
		87:
			if F.key == "com_chika" and t > 3.0:
				Input.action_release("ui_up")
				say(true, "its stairs lead down into the tunnel")
				put(3.5, 69.0, 0.0)
				Input.action_press("ui_down")
				next()
			elif F.key == "com_chika":
				Input.action_release("ui_up")
			elif t > 15.0:
				Input.action_release("ui_up")
				say(false, "down into the Underground Path (key %s, pos %s)" % [F.key, str(F.pos)])
				next_to(11)
		88:
			if F.key == "r006u01" and t > 3.0:
				Input.action_release("ui_down")
				put(6.0, 7.6, 0.0)
				Input.action_press("ui_down")
				next()
			elif F.key == "r006u01":
				Input.action_release("ui_down")
			elif t > 15.0:
				Input.action_release("ui_down")
				say(false, "the tunnel's far end leads up into Route 6's house (key %s, pos %s)" % [F.key, str(F.pos)])
				next_to(11)
		89:
			if F._fading or F.key == "world":
				Input.action_release("ui_down")
			if F.key == "world" and F._ready_done and t > 2.0:
				say(F._area_at(F.pos) == "area09", "out on Route 6 (%s, %s)" % [F._area_at(F.pos), str(F.pos)])
				F._go("world", Vector3(243.0, 0, -42.0), PI)
				next()
			elif t > 15.0:
				Input.action_release("ui_down")
				say(false, "out of Route 6's house (key %s)" % F.key)
				next_to(11)
		90:
			if F.key == "world" and F._ready_done and t > 3.0:
				say(MU.current == "lge_kuchiba", "Vermilion City plays Let's Go's Vermilion theme (%s)" % MU.current)
				F._go("world", Vector3(360.06, 0, -269.9), 0.0)
				next_to(91)
		91:  # Rock Tunnel: dark until a Pokémon uses Light Up; then Lavender
			if F.key == "world" and F._ready_done and t > 2.0:
				F._arrived = Vector3.INF
				Input.action_press("ui_down")
				next()
		92:
			if F.key == "r010d01":
				Input.action_release("ui_down")
			if F.key == "r010d01" and t > 4.0:
				say(F._dark != null, "Rock Tunnel is dark when you walk in")
				say(MU.current == "lge_otsukimi", "Rock Tunnel plays the cave theme (%s)" % MU.current)
				var b: Array = SV.data.get("beaten", [])
				for n in F.people:
					if n.data.has("trainer"):
						b.append(String(n.data.trainer.id))
				SV.data["beaten"] = b
				F._light_up()
				next()
			elif t > 15.0:
				Input.action_release("ui_down")
				say(false, "into Rock Tunnel (key %s, pos %s)" % [F.key, str(F.pos)])
				next_to(11)
		93:
			if t > 8.0:
				say(F._dark == null and not F._busy, "the lead Pokémon's Light Up lights the tunnel")
				F._go("world", Vector3(385.0, 0, -137.5), PI)
				next()
		94:
			if F.key == "world" and F._ready_done and t > 3.0:
				say(MU.current == "lge_shion", "Lavender Town plays Let's Go's Lavender theme (%s)" % MU.current)
				F._go("world", Vector3(149.25, 0, -155.0), PI)
				next_to(95)
		95:  # Celadon, Saffron, the Route 7 <-> 8 tunnel
			if F.key == "world" and F._ready_done and t > 3.0:
				say(MU.current == "lge_tamamushi", "Celadon City plays Let's Go's Celadon theme (%s)" % MU.current)
				F._go("world", Vector3(240.08, 0, -133.5), PI)
				next()
		96:
			if F.key == "world" and F._ready_done and t > 3.0:
				say(MU.current == "lge_nibi", "Saffron City plays the Pewter / Saffron theme (%s)" % MU.current)
				F._go("r007u01", Vector3(10.5, 0, 6.2), PI)
				next()
		97:
			if F.key == "r007u01" and F._ready_done and t > 2.0:
				put(10.5, 5.3, PI)
				Input.action_press("ui_up")
				next()
		98:
			if F.key == "com_chika2" and t > 3.0:
				Input.action_release("ui_up")
				say(absf(F.pos.x - 85.0) < 1.5, "Route 7's stairs lead into the east-west tunnel (%s)" % str(F.pos))
				put(158.8, 3.0, PI * 0.5)
				Input.action_press("ui_right")
				next()
			elif F.key == "com_chika2":
				Input.action_release("ui_up")
			elif t > 15.0:
				Input.action_release("ui_up")
				say(false, "down into the Route 7 tunnel (key %s, pos %s)" % [F.key, str(F.pos)])
				next_to(11)
		99:
			if F.key == "r008u01" and t > 2.0:
				Input.action_release("ui_right")
				say(true, "the tunnel's east end comes up in Route 8's house")
				F._go("world", Vector3(14.655, 0, 14.1), 0.0)
				next_to(100)
		100:  # Sea Skim: a Lapras in the party carries you over Pallet's water, walking onto land gets you off
			if F.key == "world" and F._ready_done and t > 3.0:
				note.party = SV.data.party
				SV.data.party = [SV.make_pokemon(131, 30)] + note.party
				put(14.655, 14.1, 0.0)
				F._technique_prompt()
				say(F._ah_slot == "tech", "facing water with a Lapras in the party shows the Sea Skim prompt")
				if F._ah_slot == "tech":
					F._ah_cb.call()
				next()
		101:
			if t > 6.0:
				var v: int = F._cell_val(F.pos.x, F.pos.z)
				say(F.surfing and (v == 3 or v == 4), "Sea Skim puts you on the water (cell %d, %s)" % [v, str(F.pos)])
				Input.action_press("ui_up")
				next()
		102:
			if t > 3.0:
				Input.action_release("ui_up")
				say(not F.surfing and F._cell_val(F.pos.x, F.pos.z) == 1, "walking back onto land gets you off (%s)" % str(F.pos))
				SV.data.party = note.party
				F._go("r023d01", Vector3(20.5, 0, 18.9), PI)
				next_to(140)
		140:  # Strong Push in Victory Road: the prompt's push, then walking into the boulder pushes it again
			if F.key == "r023d01" and F._ready_done and t > 3.0:
				var b: Array = SV.data.get("beaten", [])
				for n in F.people:
					if n.data.has("trainer"):
						b.append(String(n.data.trainer.id))
				SV.data["beaten"] = b
				put(20.5, 18.9, PI)
				note.rock = null
				for r in F._rocks:
					if Vector2(r.pos.x - 20.5, r.pos.z - 17.5).length() < 0.2:
						note.rock = r
				F._technique_prompt()
				say(note.rock != null and F._ah_slot == "tech", "facing a Victory Road boulder shows the Strong Push prompt (%d boulders)" % F._rocks.size())
				if F._ah_slot == "tech":
					F._ah_cb.call()
				next()
			elif t > 20.0:
				say(false, "into Victory Road (key %s)" % F.key)
				next_to(11)
		141:
			if t > 7.0 and note.rock != null:
				say(absf(note.rock.pos.z - 16.5) < 0.05, "Strong Push moves it one square north (z %.2f)" % note.rock.pos.z)
				put(20.5, 17.9, PI)
				Input.action_press("ui_up")
				next()
		142:
			if t > 2.5:
				Input.action_release("ui_up")
				say(note.rock != null and absf(note.rock.pos.z - 15.5) < 0.05, "walking into it pushes it again (z %.2f)" % (note.rock.pos.z if note.rock != null else 0.0))
				F._go("world", F._spawn(), 0.0)
				next_to(150)
		150:  # riding on land: a Tauros in the party, Let's Go's own pair of ride motions
			if F.key == "world" and F._ready_done and t > 3.0:
				note.party = SV.data.party
				SV.data.party = [SV.make_pokemon(128, 30)] + note.party
				var sp: Vector3 = F._spawn()
				put(sp.x, sp.z, 0.0)
				F._mount_guides()
				say(root.get_node("TouchControls").has_chip("ride"), "a Tauros in the party shows the Ride guide outdoors")
				F._ride_toggle()
				next()
		151:
			if t > 4.0:
				say(F.riding == "land" and F._ride_native and F._state == "ride_128",
					"Ride puts you on Tauros with Let's Go's ride pose (%s, %s)" % [F.riding, F._state])
				note.from = F.pos
				Input.action_press("ui_down")      # south, away from your front door
				next()
		152:
			if t > 0.8 and not note.has("ridew"):
				note.ridew = F._state
			if t > 1.5:
				Input.action_release("ui_down")
				say(String(note.get("ridew", "")) == "ridew_128" and F.pos.distance_to(note.from) > 1.0,
					"riding moves you with the ride-walk pose (%s, %.1f m)" % [note.get("ridew", ""), F.pos.distance_to(note.from)])
				F._ride_toggle()
				say(F.riding == "" and F._ride == null, "Get off puts you back on your feet")
				SV.data.party = [SV.make_pokemon(6, 36)] + note.party
				SV.data["pk_visited"] = {"town001": true, "town004": true}
				F._guides = {}
				F._mount_guides()
				say(root.get_node("TouchControls").has_chip("sky"), "a Charizard + a visited town shows the Sky Dash guide")
				F.fly_to("town004")
				next()
		153:
			if t > 1.0:
				say(F.riding == "fly" and F._ride_native and F._state == "ridew_6" and F.pos.y > 3.0,
					"Sky Dash takes off on Charizard with its ride pose (%s, y %.1f)" % [F._state, F.pos.y])
				next()
		154:
			if not F._busy and t > 2.0:
				var door: Vector3 = F._town_arrival("t004pc01", "", Vector3.INF, 1.0)
				say(F.zone_here() == "town004" and F.riding == "" and F.walkable(F.pos.x, F.pos.z) and F.pos.distance_to(Vector3(door.x, F.pos.y, door.z)) < 0.5,
					"Sky Dash lands by Cerulean's Pokémon Center (%s, zone %s)" % [str(F.pos), F.zone_here()])
				SV.data.party = [SV.make_pokemon(18, 40)] + note.party
				F.fly_to("town001")
				next()
			elif t > 20.0:
				say(false, "Sky Dash to Cerulean finished (busy %s)" % F._busy)
				next_to(11)
		155:
			if t > 1.0 and not note.has("pidgeot"):
				note.pidgeot = true
				say(F.riding == "fly" and not F._ride_native and F._ride_m == 6 and absf(F._ride_lift) < 2.5,
					"a Pidgeot carries you with the nearest Let's Go pose (pose %d, lift %.2f)" % [F._ride_m, F._ride_lift])
			if note.has("pidgeot") and not F._busy and t > 2.0:
				say(F.zone_here() == "town001", "Sky Dash back to Pallet (zone %s)" % F.zone_here())
				SV.data.party = note.party
				next_to(160)
			elif t > 20.0:
				say(false, "Sky Dash to Pallet finished")
				next_to(11)
		160:  # the story: every Gym Leader / Elite Four / Champion stands on walkable floor in their room
			if not note.has("rooms"):
				SV.data["beaten"] = []       # earlier steps beat everyone in Mt. Moon / Victory Road; story people leave once beaten
				load("res://scripts/pk_events.gd").all_on = true     # every story person, whatever the story's progress
				# (Mt. Moon r004d01 left out: its Rocket scene is a story event now, story.json "events" 0182 / 0190 / 0200)
				note.rooms = ["t003gym", "t004gym", "t006gym", "t007gym", "t008gym", "t011gym", "t009gym", "t002gym",
					"t007r08", "t005r03", "t011r04", "r023d01", "t010champ"]
				note.ri = 0
			if note.ri >= note.rooms.size():
				load("res://scripts/pk_events.gd").all_on = false
				next_to(163)
			elif t > 0.5:
				var r: String = note.rooms[note.ri]
				var d: Array = (JSON.parse_string(FileAccess.get_file_as_string(F.A.path(r + "/map.json"))) as Dictionary).get("doors", [])
				var dd: Dictionary = d[0]
				F._go(r, Vector3(dd.pos[0], 0, float(dd.pos[2]) - 1.3), PI)
				next()
		161:
			if F.key == note.rooms[note.ri] and F._ready_done and t > 2.0:
				var found := []
				for n in F.people:
					var role := String(n.data.get("role", ""))
					if role in ["leader", "elite", "champion", "story"]:
						var q: Vector3 = n.node.position
						found.append("%s%s" % [n.data.trainer.name, "" if F.walkable(q.x, q.z) else " (NOT WALKABLE)"])
				var bad := found.filter(func(x): return String(x).ends_with("WALKABLE)"))
				say(not found.is_empty() and bad.is_empty(), "%s: %s" % [F.key, ", ".join(found)])
				if F.key == "t003gym":
					next()
				else:
					note.ri += 1
					next_to(160)
			elif t > 30.0:
				say(false, "into %s (key %s)" % [note.rooms[note.ri], F.key])
				note.ri += 1
				next_to(160)
		162:  # Brock: his lines, Let's Go's Gym Leader theme, the Boulder Badge
			if not note.has("brock"):
				for n in F.people:
					if String(n.data.get("role", "")) == "leader":
						note.brock = n
				var b: Dictionary = note.brock
				var q: Vector3 = b.node.position
				put(q.x, q.z + 1.2, PI)
				F._talk(b)
			elif F._box != null and F._box.visible and F.battle == null:
				note.bpages = int(note.get("bpages", 0)) + tap_through()
			elif F.battle != null and not note.has("bwon"):
				if t > 3.0:
					say(MU.current == "lge_vs_gymleader", "Brock's battle plays Let's Go's Gym Leader theme (%s)" % MU.current)
					say(int(note.get("bpages", 0)) >= 4, "Brock speaks his Let's Go lines first (%d pages)" % int(note.get("bpages", 0)))
					note.bwon = true
					F.battle._end("win")
			elif note.has("bwon") and F.battle == null:
				if F._box != null and F._box.visible:
					tap_through()
				elif t > 6.0:
					say((SV.data.get("badges", []) as Array).has("Boulder Badge"), "beating Brock gives the Boulder Badge (%s)" % str(SV.data.get("badges", [])))
					note.ri += 1
					next_to(160)
			if t > 40.0:
				say(false, "Brock's battle finished")
				note.ri += 1
				next_to(160)
		163:  # the locks: Viridian's Gym wants 7 Badges, the League 8, each Elite Four door its Trainer beaten
			if F.key == "t010champ" and t > 1.0:
				var ld := {"pos": [7.5, 0, 78.2], "dest": "t010champ"}
				say(F._door_locked("t010champ", ld, Vector3(0, 0, -1)), "Lorelei's far door stays shut until she's beaten")
				F._box.visible = false
				F._busy = false
				SV.data["beaten"] = (SV.data.get("beaten", []) as Array) + ["TRID_BIGFOUR01_01"]
				say(not F._door_locked("t010champ", ld, Vector3(0, 0, -1)), "...and opens once she is")
				var champ := ""
				for n in F.people:
					if String(n.data.get("role", "")) == "champion":
						champ = String(n.data.trainer.id)
				say(champ == ("TRID_ERIVAL_08" if F.partner_dex() == 133 else "TRID_PRIVAL_08"), "the Champion is the rival with the other partner (%s)" % champ)
				F._go("world", F._spawn(), 0.0)
				next()
		164:
			if F.key == "world" and F._ready_done and t > 2.0:
				SV.data["badges"] = ["Boulder Badge"]
				var gd := {"pos": [0, 0, 0], "dest": "t002gym"}
				say(F._door_locked("t002gym", gd, Vector3(0, 0, -1)), "Viridian's Gym is locked with one Badge")
				F._box.visible = false
				F._busy = false
				SV.data["badges"] = ["a", "b", "c", "d", "e", "f", "g"]
				say(not F._door_locked("t002gym", gd, Vector3(0, 0, -1)), "...and opens with seven")
				say(F._door_locked("t010champ", {"pos": [0, 0, 0], "dest": "t010champ"}, Vector3(0, 0, -1)), "the League wants eight")
				F._box.visible = false
				F._busy = false
				SV.data["badges"] = []
				SV.data["beaten"] = []
				F._go("s001r01", Vector3(0, 0, 2.0), PI)
				next_to(170)
		180:  # the rival's other scenes and Blue (story.json): each in its place, on walkable floor
			if not note.has("scenes"):
				SV.data["beaten"] = []
				SV.data["champion"] = false
				note.scenes = [["t001r03", Vector3(6, 0, 9)], ["world", Vector3(-39, 0, -61)], ["world", Vector3(8, 0, -273)],
					["t006r0303", Vector3(6, 0, 8)], ["t011r04", Vector3(2, 0, 5)]]
				note.si = 0
				load("res://scripts/pk_events.gd").all_on = true
			if note.si >= note.scenes.size():
				load("res://scripts/pk_events.gd").all_on = false
				next_to(183)
			elif t > 0.5 and not note.has("going"):
				note.going = true
				var sc: Array = note.scenes[note.si]
				F._go(sc[0], sc[1], PI)
				next()
		181:
			var sc2: Array = note.scenes[note.si]
			if F._ready_done and t > 2.0 and (F.key == sc2[0] or (sc2[0] == "world" and F.key == "world")):
				if sc2[0] == "world":
					F._stream(true)
				var found := ""
				for n in F.people:
					if n.data.has("trainer") and (String(n.data.trainer.id).contains("RIVAL") or String(n.data.trainer.id).contains("GREEN")):
						var q: Vector3 = n.node.position
						found += "%s%s " % [n.data.trainer.id, "" if F.walkable(q.x, q.z) else " (NOT WALKABLE)"]
				var place: String = sc2[0] if sc2[0] != "world" else F.zone_here()
				if found == "":                   # the lab, Route 22 and Pewter's rival scenes are story events now
					for ev in F._story.get("events", []):
						if String(ev.where) == place:
							for c in ev.get("cast", []):
								if String(c.role) == "rival":
									found += "event %s%s " % [ev.id, "" if F.walkable(float(c.pos[0]), float(c.pos[2])) else " (NOT WALKABLE)"]
				say(found != "" and not found.contains("NOT"), "%s: %s" % [place, found])
				note.si += 1
				note.erase("going")
				next_to(180)
			elif t > 30.0:
				say(false, "scene %d loaded (key %s)" % [note.si, F.key])
				note.si += 1
				note.erase("going")
				next_to(180)
		183:  # the S.S. Anne: walking west onto the gangway from Vermilion's dock boards the ship
			if not note.has("anne"):
				note.anne = true
				F._go("world", Vector3(245.5, 0, -1.8), -PI / 2)
			elif F.key == "world" and F._ready_done and t > 3.0 and not note.has("west"):
				note.west = true
				put(244.7, -2.0, -PI / 2)
				Input.action_press("ui_left")
			elif F.key == "t006r0302" and F._ready_done and F.chunks.has("t006r0302"):
				Input.action_release("ui_left")
				say(F.walkable(F.pos.x, F.pos.z), "the gangway on Vermilion's dock boards the S.S. Anne (%s)" % str(F.pos))
				next_to(185)
			elif t > 25.0:
				Input.action_release("ui_left")
				say(false, "the gangway boards the S.S. Anne (key %s, pos %s)" % [F.key, str(F.pos)])
				next_to(185)
		185:  # Blue at the Viridian Gym: there after Giovanni, talks until you're Champion, then battles
			if not note.has("vg"):
				note.vg = true
				SV.data["beaten"] = ["TRID_GYM08_01"]
				SV.data["champion"] = false
				F._go("t002gym", Vector3(7.5, 0, -10), PI)
			elif F.key == "t002gym" and F._ready_done and t > 2.0 and not note.has("blue"):
				for n in F.people:
					if n.data.has("trainer") and String(n.data.trainer.id) == "TRID_GREEN_02":
						note.blue = n
				var gone := true
				for n in F.people:
					if n.data.has("trainer") and String(n.data.trainer.id) == "TRID_GYM08_01":
						gone = false
				say(note.has("blue") and gone, "after Giovanni, Blue stands in the Viridian Gym and Giovanni is gone")
				if note.has("blue"):
					say(not F._may_battle(note.blue.data), "...Blue only talks before you're Champion")
					SV.data["champion"] = true
					say(F._may_battle(note.blue.data), "...and battles once you are")
				SV.data["champion"] = false
				SV.data["beaten"] = []
				next_to(186)
		186:  # a blackout lands you in the last Pokémon Center you went into, on open floor in front of the nurse
			if not note.has("bo"):
				note.bo = true
				SV.data["pk_last_pc"] = "t003pc01"
				F.blackout()
			elif F.key == "t003pc01" and F._ready_done and t > 2.0:
				var p: Vector3 = F.pos
				var open := true
				for dx in [-0.4, 0.0, 0.4]:
					for dz in [-0.4, 0.0, 0.4]:
						if not F.walkable(p.x + dx, p.z + dz):
							open = false
				say(open and p.distance_to(Vector3(8, p.y, 3.5)) < 4.5, "a blackout brings you to the last Pokémon Center, on open floor by the counter (%s)" % str(p))
				next_to(187)
			elif t > 20.0:
				say(false, "a blackout brings you to the last Pokémon Center (key %s)" % F.key)
				next_to(11)
		188:  # people from the game's own data: no trainer battles you in a Center / Mart / house unless Let's Go's own
			# trainer table puts one there; Master Trainers only once you're Champion and never by sight
			var bad := []
			var masters := 0
			var dir: String = load("res://scripts/pk_assets.gd").dir()
			for r in F.rooms():
				var m = JSON.parse_string(FileAccess.get_file_as_string(dir + String(r) + "/map.json"))
				if typeof(m) != TYPE_DICTIONARY:
					continue
				for p in m.get("people", []):
					if not p.has("trainer"):
						continue
					if bool(p.get("champion_only", false)):
						masters += 1
						if float(p.trainer.get("sight", 0.0)) > 0.0:
							bad.append(String(r) + ":" + String(p.trainer.id) + " (master with sight)")
						continue
					if String(r).contains("pc0") or String(r).contains("fs0") or not (String(p.trainer.get("source", "")).begins_with("placement") or String(p.trainer.get("source", "")).begins_with("poke")):
						bad.append(String(r) + ":" + String(p.trainer.id))
			say(bad.is_empty(), "no trainer in a Center / Mart, every indoor trainer from Let's Go's own placement, %d Master Trainers champion-only (%s)" % [masters, ", ".join(bad.slice(0, 6))])
			next_to(189)
		189:  # Johto on foot: New Bark -> Route 29 -> Cherrygrove -> Route 30 with the real walking and streaming (the owner
			# couldn't leave New Bark: HGSS's roof-overhang tiles blocked its road, 0.1.17)
			var scr = load("res://scripts/pk_field.gd")
			if not note.has("jw"):
				note.jw = JSON.parse_string(FileAccess.get_file_as_string(ProjectSettings.globalize_path("res://").path_join("../tools/pokemon/johto_walk.json")))
				note.jwi = 0
				note.jwseen = []
				note.jwlast = 0.0
				scr.quiet = true
				scr.start = {"gender": "boy", "map": "world", "region": "johto"}
				reload_current_scene()
			elif F.key == "world" and F._ready_done and F.region_name() == "johto" and note.jw != null:
				var pts: Array = note.jw
				if note.jwi == 0 and not note.has("jwput"):
					note.jwput = true
					put(float(pts[0][0]), float(pts[0][1]), 0.0)
					note.jwlast = t
				for tr in F._trees:                   # this walk is about the land: Cut trees / Rock Smash rocks are
					tr.cut = true                     # cleared (they have their own test, tools/pk_objects_test.gd)
				for rk in F._smash:
					rk.broken = true
				var wp := Vector2(float(pts[note.jwi][0]), float(pts[note.jwi][1]))
				var d := wp - Vector2(F.pos.x, F.pos.z)
				for c in F.chunks:
					var b: Array = F.index.chunks[c].bounds
					if F.pos.x >= b[0] and F.pos.x < b[2] and F.pos.z >= b[1] and F.pos.z < b[3]:
						if note.jwseen.is_empty() or note.jwseen[-1] != c:
							note.jwseen.append(c)
				if d.length() < 0.6:
					note.jwi += 1
					note.jwlast = t
				if note.jwi >= pts.size() or (t - note.jwlast) > 8.0 or t > 400.0:
					for a in ["ui_left", "ui_right", "ui_up", "ui_down"]:
						Input.action_release(a)
					var done: bool = note.jwi >= pts.size()
					say(done and String(note.jwseen[-1]).begins_with("route_30"), "Johto on foot: New Bark -> Route 29 -> Cherrygrove -> Route 30 (%d of %d waypoints, through %s; stopped at %s)" % [note.jwi, pts.size(), " > ".join(note.jwseen), str(F.pos)])
					F.update_music()
					var mus: String = String(root.get_node("Music").current)
					say(mus == "gs_r_1_30", "...and Route 30 plays HeartGold's own Route 30 song (%s)" % mus)
					scr.quiet = false
					scr.start = {"gender": "boy", "map": "world", "region": "world"}
					reload_current_scene()
					next_to(190)
				else:
					var v := d.normalized()
					Input.action_press("ui_right", maxf(0.0, v.x))
					Input.action_press("ui_left", maxf(0.0, -v.x))
					Input.action_press("ui_down", maxf(0.0, v.y))
					Input.action_press("ui_up", maxf(0.0, -v.y))
			elif note.jw == null:
				say(false, "Johto walk: tools/pokemon/johto_walk.json missing")
				next_to(11)
		190:  # the Magnet Train (tools/kit/magnet_train.py): Saffron's station door, the ride to Goldenrod and back, out
			# onto Saffron's street again
			var TR := "johto/rooms/goldenrod_magnet_train_station_1f"
			if not note.has("mt"):
				note.mt = true
				var scr = load("res://scripts/pk_field.gd")
				scr.start = {"gender": "boy", "map": "world", "region": "world"}
				reload_current_scene()
				t = 0.0
			elif not note.has("mtdoor") and F.key == "world" and F.region_name() == "world" and t > 1.0:
				note.mtdoor = true
				put(242.6, -167.9, PI)
				F._stream()
				Input.action_press("ui_up")
				t = 0.0
			elif note.has("mtdoor") and not note.has("mtin") and F.key == "saffron_station" and F._ready_done and F.chunks.has(F.key):
				Input.action_release("ui_up")
				note.mtin = true
				say(F.walkable(F.pos.x, F.pos.z), "Magnet Train: Saffron's station door goes into the station (%s)" % str(F.pos))
				var att = null
				for p in F.map.get("people", []):
					if String(p.get("action", "")) == "train":
						att = p
				say(att != null and String(att.train.region) == "johto", "...where an attendant offers the ride to %s (%d people)" % [String(att.train.city) if att else "?", (F.map.get("people", []) as Array).size()])
				if att == null:
					next_to(11)
				else:
					F.region = String(att.train.region)
					F._go(String(att.train.map), Vector3(att.train.at[0], 0, att.train.at[1]), float(att.train.heading), att.train.arrive)
					t = 0.0
			elif note.has("mtin") and not note.has("mtgold") and F.key == TR and F._ready_done and F.chunks.has(F.key) and t > 1.0:
				note.mtgold = true
				var att = null
				for p in F.map.get("people", []):
					if String(p.get("action", "")) == "train":
						att = p
				say(F.region_name() == "johto" and F.walkable(F.pos.x, F.pos.z) and att != null,
					"...the train arrives in Goldenrod's station (%s, region %s) with its own attendant" % [str(F.pos), F.region_name()])
				tap_through()
				if att == null:
					next_to(11)
				else:
					F.region = String(att.train.region)
					F._go(String(att.train.map), Vector3(att.train.at[0], 0, att.train.at[1]), float(att.train.heading), att.train.arrive)
					t = 0.0
			elif note.has("mtgold") and not note.has("mtback") and F.key == "saffron_station" and F._ready_done and t > 1.0:
				note.mtback = true
				say(F.region_name() == "world", "...and back to Saffron (region %s)" % F.region_name())
				tap_through()
				put(6.0, 10.2, 0.0)
				Input.action_press("ui_down")
				t = 0.0
			elif note.has("mtback") and F.key == "world" and F._ready_done:
				Input.action_release("ui_down")
				say(F.pos.distance_to(Vector3(242.6, F.pos.y, -168.2)) < 3.0, "...and out onto Saffron's street by the station (%s)" % str(F.pos))
				next_to(191)
			elif t > 40.0:
				Input.action_release("ui_up")
				Input.action_release("ui_down")
				say(false, "Magnet Train: stuck (key %s, region %s, pos %s)" % [F.key, F.region_name(), str(F.pos)])
				next_to(11)
		191:  # the land link (tools/kit/land_link.py): Route 26's League gate front -> Kanto's League gate hall -> its west
			# door out onto Route 28 (Johto)
			if not note.has("ll"):
				note.ll = true
				var scr = load("res://scripts/pk_field.gd")
				scr.start = {"gender": "boy", "map": "world", "region": "johto", "pos": [238.0, 8.0, -85.5], "heading": PI}
				reload_current_scene()
				t = 0.0
			elif not note.has("lldoor") and F.key == "world" and F.region_name() == "johto" and F._ready_done and t > 1.5:
				note.lldoor = true
				put(238.0, -86.0, PI)
				F._stream()
				Input.action_press("ui_up")
				t = 0.0
			elif note.has("lldoor") and not note.has("llin") and F.key == "r022g01" and F._ready_done and t > 1.5:
				Input.action_release("ui_up")
				note.llin = true
				say(F.region_name() == "world" and F.walkable(F.pos.x, F.pos.z),
					"Land link: Route 26's gate front leads into Kanto's League gate hall (%s, region %s)" % [str(F.pos), F.region_name()])
				put(1.9, 4.75, -PI / 2)
				Input.action_press("ui_left")
				t = 0.0
			elif note.has("llin") and F.key == "world" and F._ready_done and t > 0.5:
				Input.action_release("ui_left")
				say(F.region_name() == "johto" and F.pos.distance_to(Vector3(214.2, F.pos.y, -117.0)) < 3.0 and F.walkable(F.pos.x, F.pos.z),
					"...and its west door out onto Route 28 in Johto (%s, region %s)" % [str(F.pos), F.region_name()])
				next_to(192)
			elif t > 40.0:
				Input.action_release("ui_up")
				Input.action_release("ui_left")
				say(false, "Land link: stuck (key %s, region %s, pos %s)" % [F.key, F.region_name(), str(F.pos)])
				next_to(11)
		192:  # the sea voyage (tools/kit/sea_voyage.py): Olivine's port offers the S.S. Aqua + the Seagallop; Sea Skim south
			# off Johto's Route 41 sea comes out in Kanto's lane to Six Island, still on the water, and back
			var SV2 = root.get_node("Save")
			if not note.has("sv"):
				note.sv = true
				note.party = SV2.data.party
				SV2.data.party = [SV2.make_pokemon(131, 30)] + note.party
				var scr = load("res://scripts/pk_field.gd")
				scr.start = {"gender": "boy", "map": "johto/rooms/ss_aqua_olivine_port_interior", "region": "johto"}
				reload_current_scene()
				t = 0.0
			elif not note.has("svport") and F.key.ends_with("olivine_port_interior") and F._ready_done and t > 1.0:
				note.svport = true
				var rec = null
				for p in F.map.get("people", []):
					if String(p.get("action", "")) == "train":
						rec = p
				var cities: Array = (rec.ferry as Array).map(func(d): return String(d.city)) if rec else []
				say(rec != null and cities.has("Vermilion City") and cities.has("Seven Island"),
					"Sea voyage: Olivine's port offers the S.S. Aqua to Vermilion and the Seagallop (%s)" % ", ".join(cities))
				var scr = load("res://scripts/pk_field.gd")
				scr.start_surf = true
				scr.start = {"gender": "boy", "map": "world", "region": "johto", "pos": [-336.0, 0.0, 118.0], "heading": 0.0}
				reload_current_scene()
				t = 0.0
			elif note.has("svport") and not note.has("svgo") and F.key == "world" and F.region_name() == "johto" and F._ready_done and t > 3.0:
				note.svgo = true
				say(F.surfing, "...Sea Skim on Johto's Route 41 sea by its south edge (%s)" % str(F.pos))
				Input.action_press("ui_down")
				t = 0.0
			elif note.has("svgo") and not note.has("svk") and F.region_name() == "world" and F._ready_done and t > 3.0 and F.pos.z > 175.0:
				Input.action_release("ui_down")
				note.svk = true
				say(F.surfing and F.pos.distance_to(Vector3(-655, F.pos.y, 180)) < 20.0,
					"...skims on into Kanto's sea lane to Six Island, still on the water (%s, region %s)" % [str(F.pos), F.region_name()])
				Input.action_press("ui_up")
				t = 0.0
			elif note.has("svk") and F.region_name() == "johto" and F._ready_done and t > 3.0 and F.pos.z < 130.0:
				Input.action_release("ui_up")
				say(F.surfing and F.pos.z < 125.0, "...and back north into Johto's sea (%s)" % str(F.pos))
				SV2.data.party = note.party
				var scr = load("res://scripts/pk_field.gd")
				scr.start = {"gender": "boy", "map": "world", "region": "world"}
				reload_current_scene()
				next_to(193)
			elif t > 60.0:
				Input.action_release("ui_up")
				Input.action_release("ui_down")
				if note.has("party"):
					SV2.data.party = note.party
				say(false, "Sea voyage: stuck (key %s, region %s, pos %s, surfing %s, busy %s, fading %s, hop %s, stick %s, ahead %s)" % [F.key, F.region_name(), str(F.pos), str(F.surfing),
					str(F._busy), str(F._fading), str(F._hopping), str(root.get_node("TouchControls").vector()), str(F.walkable(F.pos.x, F.pos.z - 0.5))] + " chunks %d idx %s loading %s" % [F.chunks.size(), str((F.index.get("chunks", {}) as Dictionary).has("sevii_sea_-21_5")), str(F._loading.keys())])
				next_to(11)
		193:  # a blackout before you've ever been in a Pokémon Center: your house, on open floor you can walk from (owner,
			# 14 Dec 2026: it put you inside Mom's table, whose middle is walkable in Let's Go's grid)
			if not note.has("b0"):
				if F._ready_done and t > 1.0:
					note.b0 = true
					SV.data["pk_last_pc"] = ""
					F.blackout()
			elif F.key == "t001r01" and F._ready_done and t > 2.0:
				var p: Vector3 = F.pos
				var open := true
				for dx in [-0.4, 0.0, 0.4]:
					for dz in [-0.4, 0.0, 0.4]:
						if not F.walkable(p.x + dx, p.z + dz):
							open = false
				var reach: PackedByteArray = load("res://scripts/pk_field.gd")._reachable(F.map, _grid(F.map), int(F.map.walk.w), int(F.map.walk.h), float(F.map.walk.cell))
				var ci := int((p.x - float(F.map.walk.origin[0])) / float(F.map.walk.cell))
				var cj := int((p.z - float(F.map.walk.origin[1])) / float(F.map.walk.cell))
				var joined := reach.size() > 0 and reach[cj * int(F.map.walk.w) + ci] == 1
				say(open and joined, "a blackout with no Center visited: your house, on open floor joined to the door (%s)" % str(p))
				var before: Vector3 = F.pos
				Input.action_press("ui_down")
				note.walk_t = 0.0
				note.before = before
				next_to(1931)
			elif t > 20.0:
				say(false, "a blackout with no Center visited lands in your house (key %s)" % F.key)
				next_to(194)
		1931:  # ...and you can walk from there
			if t > 0.8:
				Input.action_release("ui_down")
				say(F.pos.distance_to(note.before) > 0.5, "...and you can walk away from there (moved %.1f m)" % F.pos.distance_to(note.before))
				next_to(194)
		194:  # Let's Go's opening events: Oak on Route 1's edge, the lab (your partner, the rival's, the Pokédex), the rival's
			# first battle on the way out; one rival and one Oak in the lab at every point
			_cam_watch(dt)
			if not note.has("ev0"):
				note.ev0 = true
				SV.data["story_marks"] = []
				SV.data["beaten"] = []
				var scr = load("res://scripts/pk_field.gd")
				scr.start = {"gender": "boy", "map": "t001r01", "arrive": [65.5, 0.0, 6.0], "heading": 0.0}
				reload_current_scene()
				t = 0.0
			elif not note.has("ev10") and F.key == "t001r01" and F._ready_done and t > 1.0:
				# the morning (0010): the rival calls, comes up the stairs to you, talks, goes back down
				if F.events.running:
					var riv = F.events._cast.get("rival")
					if riv != null and (riv.node as Node3D).visible:
						note.saw_rival = true
						var d: float = Vector2(riv.node.position.x - F.pos.x, riv.node.position.z - F.pos.z).length()
						note.nearest = minf(float(note.get("nearest", 99.0)), d)
						if d < 2.0 and not note.has("ev10shot"):
							note.ev10shot = true
							_shot("/tmp/lge/bedroom_0010.png")
					if F._box != null and F._box.visible and t > 1.5:
						tap_through(1)
						t = 1.0
				elif note.has("saw_rival") or t > 25.0:
					note.ev10 = true
					var rivals := 0
					for n in F.people:
						rivals += 1 if String(n.data.get("model", "")).ends_with("rival.glb") else 0
					say(note.has("saw_rival") and float(note.get("nearest", 99.0)) < 2.0,
						"the morning: the rival comes up the stairs to you (closest %.1f m)" % float(note.get("nearest", 99.0)))
					say(SV.data.story_marks.has("ev_0010") and rivals == 0, "...talks, and goes back down (rivals left %d)" % rivals)
					var scr = load("res://scripts/pk_field.gd")
					scr.start = {"gender": "boy", "map": "t001r03", "arrive": [6.0, 0.0, 10.0], "heading": PI}
					reload_current_scene()
					t = 0.0
			elif note.has("ev10") and not note.has("ev_lab0") and F.key == "t001r03" and F._ready_done and t > 1.5:
				note.ev_lab0 = true
				var rivals := 0
				var oaks := 0
				for n in F.people:
					var m := String(n.data.get("model", ""))
					rivals += 1 if m.ends_with("rival.glb") else 0
					oaks += 1 if m.ends_with("doctor.glb") else 0
				say(rivals == 1 and oaks == 0, "before the story starts: the lab has one rival waiting and no Oak (rivals %d, Oaks %d)" % [rivals, oaks])
				var scr = load("res://scripts/pk_field.gd")
				scr.start = {"gender": "boy", "map": "world", "pos": [20.5, 0.0, 6.0], "heading": PI}
				reload_current_scene()
				t = 0.0
			elif note.has("ev_lab0") and not note.has("ev30") and F.key == "world" and F._ready_done and t > 2.0:
				Input.action_press("ui_up")
				if F.events.running:
					Input.action_release("ui_up")
					note.ev30 = true
					t = 0.0
				elif t > 12.0:
					Input.action_release("ui_up")
					say(false, "walking out of Pallet to the north starts Oak's scene (pos %s)" % str(F.pos))
					next_to(11)
			elif note.has("ev30") and not note.has("ev50"):
				tap_through()
				if F.key == "t001r03" and F._ready_done and F.events.running:
					note.ev50 = true
					var m30: bool = SV.data.story_marks.has("ev_0030")
					say(m30, "Oak's Route 1 scene plays and takes you to the lab")
					t = 0.0
				elif t > 30.0:
					say(false, "Oak's Route 1 scene takes you to the lab (key %s, running %s)" % [F.key, str(F.events.running)])
					next_to(11)
			elif note.has("ev50") and not note.has("ev50d"):
				if F.events.running:
					var rivals := 0
					var oaks := 0
					for n in F.people:
						var m := String(n.data.get("model", ""))
						rivals += 1 if m.ends_with("rival.glb") else 0
						oaks += 1 if m.ends_with("doctor.glb") else 0
					note.most_r = maxi(int(note.get("most_r", 0)), rivals)
					note.most_o = maxi(int(note.get("most_o", 0)), oaks)
					tap_through()
				else:
					note.ev50d = true
					say(SV.data.story_marks.has("ev_0050") and SV.data.story_marks.has("key:Pokédex"),
						"in the lab: the rival takes the other Pokémon and Oak hands over the Pokédex")
					say(int(note.most_r) == 1 and int(note.most_o) == 1, "...with one rival and one Oak on stage (rivals %d, Oaks %d)" % [int(note.most_r), int(note.most_o)])
					put(6.0, 9.0, PI)
					Input.action_press("ui_down")
					t = 0.0
			elif note.has("ev50d") and not note.has("ev60"):
				if F.events.running:
					Input.action_release("ui_down")
					tap_through()
					if F.battle != null and not note.has("ev60b"):
						note.ev60b = true
						t = 0.0
					if F.battle != null and t > 6.0:     # the camera is watched for 6 s of the battle (_cam_watch)
						note.ev60 = true
						say(true, "on the way out the rival challenges you (Let's Go's first rival battle)")
						_shot("/tmp/lge/cam_battle_lab.png")
						F.battle._end("lose")
				elif t > 8.0 and not note.has("ev60b"):
					Input.action_release("ui_down")
					say(false, "the rival's first battle starts on the way out (pos %s, marks %s, busy %s, fading %s, partner %d)" % [str(F.pos), str(SV.data.story_marks), str(F._busy), str(F._fading), 0])
					next_to(11)
			elif note.has("ev60") and not note.has("ev60d"):
				tap_through()
				if not F.events.running and F.battle == null:
					note.ev60d = true
					say(F.key == "t001r03" and SV.data.story_marks.has("ev_0060"),
						"losing it, the story carries on in the lab, as in Let's Go (key %s)" % F.key)
					var rivals := 0
					for n in F.people:
						rivals += 1 if String(n.data.get("model", "")).ends_with("rival.glb") else 0
					say(rivals == 0, "...and the rival has left (%d in the lab)" % rivals)
					say(int(note.get("cam_bad", 0)) == 0 and int(note.get("cam_seen", 0)) > 30,
						"the talk / event / battle cameras never sit inside a wall, furniture or a Pokémon (%d of %d frames bad%s)" %
						[int(note.get("cam_bad", 0)), int(note.get("cam_seen", 0)), str(note.get("cam_where", ""))])
					SV.data["story_marks"] = note.all_marks
					SV.data["beaten"] = []
					var scr = load("res://scripts/pk_field.gd")
					scr.start = {"gender": "boy", "map": "world", "region": "world"}
					reload_current_scene()
					next_to(195)
				elif t > 30.0:
					say(false, "the rival's first battle ends and the story carries on")
					next_to(195)
		197:  # every Pokémon Center heals: walk in from the door to the counter, Talk shows for the nurse, she heals the party
			# (owner, 14 Dec 2026: no Talk prompt for the nurse; the Johto / Sevii / route Centers had no nurse at all)
			if not note.has("cs"):
				note.cs = [["t002pc01", "world"], ["r003pc01", "world"], ["johto/rooms/goldenrod_pokecenter_1f", "johto"],
					["sevii/rooms/one_island_pokecenter_1f", "world"]]
				note.ci = 0
				note.cparty = SV.data.party
			if note.ci >= note.cs.size():
				SV.data.party = note.cparty
				var scr0 = load("res://scripts/pk_field.gd")
				scr0.region = "world"
				scr0.start = {"gender": "boy", "map": "world", "region": "world"}
				reload_current_scene()
				next_to(198)
				return false
			var c: Array = note.cs[note.ci]
			if not note.has("cgo"):
				note.cgo = true
				for m in SV.data.party:
					m.hp = 1
				var scr = load("res://scripts/pk_field.gd")
				scr.region = String(c[1])
				scr.start = {"gender": "boy", "map": String(c[0]), "region": String(c[1]), "arrive": [8.0, 0.0, 8.6], "heading": PI}
				scr.cam_yaw = 0.0                      # "up" = toward the counter: earlier battles may have turned the camera
				scr.cam_tilt = 0.0
				scr.cam_zoom = 1.0
				reload_current_scene()
				t = 0.0
			elif F._ready_done and F.key == String(c[0]) and t > 1.0 and not note.has("cwalk"):
				Input.action_press("ui_up")
				if F._ah_slot == "talk":
					Input.action_release("ui_up")
					note.cwalk = true
					note.cprompt = true
					F._ah_cb.call()
					t = 0.0
				elif t > 6.0:
					Input.action_release("ui_up")
					note.cwalk = true
					note.cprompt = false
					t = 0.0
			elif note.has("cwalk") and t > 0.5:
				tap_through(1)
				var healed := true
				for m in SV.data.party:
					if int(m.hp) < int(SV.stats(m).hp):
						healed = false
				if healed or t > 12.0:
					say(note.cprompt and healed, "%s: walking up to the counter shows Talk for the nurse, and she heals the party (prompt %s, healed %s, at %s)" % [c[0], str(note.cprompt), str(healed), str(F.pos)])
					note.ci += 1
					note.erase("cgo")
					note.erase("cwalk")
		198:  # Z-A's party ribbon is on the field HUD all the time: its marks / slots change the lead (and the follower); it
			# steps aside while you talk
			if not note.has("rb"):
				note.rb = true
				note.rparty = SV.data.party
				SV.data.party = [SV.make_pokemon(1, 12), SV.make_pokemon(7, 12), SV.make_pokemon(16, 12)]
				var scr = load("res://scripts/pk_field.gd")
				scr.start = {"gender": "boy", "map": "world", "region": "world", "pos": [20.5, 0.0, 20.0], "heading": PI}
				reload_current_scene()
				t = 0.0
			elif not note.has("rb1") and F.key == "world" and F._ready_done and t > 4.0:
				note.rb1 = true
				var rib = null
				for c2 in F.get_children():
					if c2.get_script() != null and String(c2.get_script().resource_path).ends_with("field_party_hud.gd"):
						rib = c2
				note.rib = rib
				say(rib != null and rib._shown and rib.L.visible, "the party ribbon is on the field HUD")
				_shot("/tmp/lge/field_hud.png")
				rib.step(1)
				t = 0.0
			elif note.has("rb1") and not note.has("rb2") and t > 2.0:
				note.rb2 = true
				var lead_dex := int(SV.data.party[0].dex)
				say(lead_dex == 7 and F.follower.dex == 7, "its ▶ mark makes the next Pokémon the lead, and it follows you (lead %d, follower %d)" % [lead_dex, F.follower.dex])
				note.rib.lead(1)
				t = 0.0
			elif note.has("rb2") and not note.has("rb3") and t > 2.0:
				note.rb3 = true
				say(int(SV.data.party[0].dex) == 16 and F.follower.dex == 16, "tapping a slot makes that Pokémon the lead (lead %d, follower %d)" % [int(SV.data.party[0].dex), F.follower.dex])
				F._say(["Test line."])
				t = 0.0
			elif note.has("rb3") and t > 1.0:
				say(not note.rib._shown, "it steps aside while you talk")
				tap_through()
				SV.data.party = note.rparty
				var scr = load("res://scripts/pk_field.gd")
				scr.start = {"gender": "boy", "map": "world", "region": "world"}
				reload_current_scene()
				next_to(199)
		199:  # every scripted walk in Kanto's events goes round walls and furniture (PkPath on the walk grid): no step
			# crosses a blocked cell (tools/pk_walk_check.gd)
			var wc = load(ProjectSettings.globalize_path("res://").path_join("../tools/pk_walk_check.gd")).new()
			var r: Dictionary = wc.run(load("res://scripts/pk_assets.gd").dir())
			say(int(r.fails) == 0 and int(r.walks) > 0, "every story walk stays on open floor (%d walks, %d failed; %d went through something before)" % [r.walks, r.fails, r.straight])
			if int(r.fails) > 0:
				for line in r.report:
					if String(line).begins_with("FAIL"):
						print(line)
			next_to(200)
		200:  # a sample of trainer battles (rooms, a Gym, the lab's Centre neighbours, routes): both Pokémon start and stay
			# on open floor
			if not note.has("tsample"):
				note.tsample = [["t003gym", ""], ["t002pc01", ""], ["t006gym", ""], ["t003pc01", ""], ["t007gym", ""],
					["world", "road001"], ["world", "road002_1"], ["world", "road024"], ["world", "road003"]]
				var tonly := OS.get_environment("TR_ONLY")      # e.g. TR_ONLY=t003pc01: just those places
				if tonly != "":
					note.tsample = (note.tsample as Array).filter(func(x): return tonly.split(",").has(String(x[0])) or tonly.split(",").has(String(x[1])))
				note.ti = 0
				note.bw_list = []
				note.rparty2 = SV.data.party
				SV.data["badges"] = []
				SV.data["champion"] = true                  # Centers' Master Trainers battle only then
			if note.ti >= note.tsample.size():
				_battle_report("a sample of trainer battles")
				note.bw_list = []
				SV.data.party = note.rparty2
				SV.data.erase("champion")
				var scr0 = load("res://scripts/pk_field.gd")
				scr0.start = {"gender": "boy", "map": "world", "region": "world"}
				reload_current_scene()
				next_to(201)
				return false
			var smp: Array = note.tsample[note.ti]
			if not note.has("tgo"):
				note.tgo = true
				SV.data["beaten"] = []
				SV.data["story_marks"] = ["champion"]
				SV.data.party = [SV.make_pokemon(149, 90)]   # strong enough to last the 4 s watched
				var scr = load("res://scripts/pk_field.gd")
				scr.start = {"gender": "boy", "map": String(smp[0]), "region": "world"}
				if String(smp[0]) == "world":
					var ci = JSON.parse_string(FileAccess.get_file_as_string(load("res://scripts/pk_assets.gd").dir() + "world/" + String(smp[1]) + "/chunk.json"))
					for p0 in ci.get("people", []):
						if p0.has("trainer"):
							scr.start["arrive"] = [float(p0.pos[0]), 0.0, float(p0.pos[2]) + 2.0]
							break
				reload_current_scene()
				t = 0.0
			elif F._ready_done and t > 1.5 and not note.has("tfight"):
				var pick = null
				for n in F.people:
					if n.data.has("trainer") and F.pos.distance_to(n.node.position) < 60.0:
						pick = n
						break
				if pick == null:
					say(false, "a trainer to battle in %s %s" % smp)
					note.ti += 1
					note.erase("tgo")
					return false
				note.tfight = true
				var q: Vector3 = (pick.node as Node3D).position
				var fwd := Vector3(sin(pick.node.rotation.y), 0, cos(pick.node.rotation.y))
				var st: Vector3 = F.snap_spot(q + fwd * 2.5)
				F.pos = Vector3(st.x, F.height_at(st.x, st.z), st.z)
				F._trainer_battle(pick)
				t = 0.0
			elif note.has("tfight"):
				if F.battle != null and _battle_watch("trainer %s %s" % smp):
					F.battle._end("win")
				if (F.battle == null and t > 3.0) or t > 40.0:
					if note.get("bw_obj") == null:
						say(false, "a trainer battle starts in %s %s" % smp)
					_battle_flush()
					note.erase("bw_obj")
					note.erase("bw")
					note.ti += 1
					note.erase("tgo")
					note.erase("tfight")
					note.erase("bw_obj")
		201:  # the party ribbon's ▲ sends the partner out: you walk as it and the trainer follows; ▲ again brings it back
			# (pk_out.gd; the whole of it is tools/pk_out_test.gd)
			if not note.has("o0"):
				note.o0 = true                    # the story done (earlier steps leave it part way), so the partner rides
				SV.data["story_marks"] = note.all_marks
				var scr1 = load("res://scripts/pk_field.gd")
				scr1.start = {"gender": "boy", "map": "world", "region": "world", "pos": [20.0, 0.0, 8.0], "heading": PI / 2}
				reload_current_scene()
				t = 0.0
			elif not note.has("o1") and t > 4.0 and F._ready_done:
				note.o1 = true
				put(20.0, 8.0, PI / 2)            # open street in front of the lab
				var rib = null
				for c2 in F.get_children():
					if c2.get_script() != null and String(c2.get_script().resource_path).ends_with("field_party_hud.gd"):
						rib = c2
				note.rib = rib
				t = 0.0
			elif note.has("o1") and not note.has("o2") and t > 1.0:
				note.o2 = true
				note.rib.send_out()
				say(F.out.active and F.out.partner, "▲ on the party ribbon sends the partner out (%s)" % F.out.why_not())
				Input.action_press("ui_right")
				t = 0.0
			elif note.has("o2") and not note.has("o3") and t > 1.5:
				note.o3 = true
				Input.action_release("ui_right")
				var gap := Vector2(F.player.position.x - F.pos.x, F.player.position.z - F.pos.z).length()
				say(F.out.active and gap > 0.5 and gap < 2.5 and F.walkable(F.pos.x, F.pos.z),
					"you walk as it and the trainer follows (%.2f m behind)" % gap)
				note.rib.send_out()
				t = 0.0
			elif note.has("o3") and t > 1.0:
				say(not F.out.active and F.partner.get_parent() is BoneAttachment3D, "▲ again: it hops back on")
				next_to(196)
		196:  # every Kanto story event plays to its end: its marks given, you go there, it starts, its battles are won,
			# its menus answer the first choice; checked by its done mark (pictures of some on the way)
			var EV = load("res://scripts/pk_events.gd")
			if not note.has("evs"):
				var sj = F._story if not F._story.is_empty() else JSON.parse_string(FileAccess.get_file_as_string(load("res://scripts/pk_assets.gd").dir() + "story.json"))
				note.evs = (sj.events as Array).filter(func(e): return int(e.get("partner", 133)) == 133)
				var only := OS.get_environment("EV_ONLY")       # e.g. EV_ONLY=0150,0720: just those events
				if only != "":
					note.evs = (note.evs as Array).filter(func(e): return only.split(",").has(String(e.id)))
				note.ei = 0
				note.evok = 0
				EV.auto_pick = 0
				note.bw_list = []
			if note.ei >= note.evs.size():
				EV.auto_pick = -1
				say(note.evok == note.evs.size(), "every Kanto story event plays to its end (%d of %d)" % [note.evok, note.evs.size()])
				_battle_report("every story battle")
				SV.data["story_marks"] = note.all_marks
				SV.data["beaten"] = []
				var scr = load("res://scripts/pk_field.gd")
				scr.start = {"gender": "boy", "map": "world", "region": "world"}
				reload_current_scene()
				next_to(11)
				return false
			var e: Dictionary = note.evs[note.ei]
			if not note.has("ego"):
				note.ego = true
				note.eshot = false
				var mk: Array = (e.get("need", []) as Array).duplicate()
				if not (e.get("any", []) as Array).is_empty():
					mk.append(e.any[0])
				if OS.get_environment("SHOT_EVERY") != "":       # pictures: the story as played up to here (earlier events done)
					for e0 in note.evs:
						if String(e0.id) < String(e.id) and not mk.has("ev_" + String(e0.id)):
							mk.append("ev_" + String(e0.id))
				SV.data["story_marks"] = mk
				SV.data["beaten"] = []
				var tg: Dictionary = e.trigger
				var w := String(e.where)
				var is_room := FileAccess.file_exists(load("res://scripts/pk_assets.gd").dir() + w + "/map.json")
				var at := Vector3.INF
				if tg.has("at"):
					at = Vector3(float(tg.at[0]), 0, float(tg.at[1]))
				var scr = load("res://scripts/pk_field.gd")
				scr.start = {"gender": "boy", "map": w if is_room else "world", "region": "world"}
				if String(e.id) == "0010":
					at = Vector3(65.5, 0, 6.0)          # the morning: you wake beside your bed upstairs (pk_intro BED)
				if at != Vector3.INF:
					scr.start["arrive"] = [at.x, 0.0, at.z]
					scr.start["heading"] = 0.0
				reload_current_scene()
				t = 0.0
			elif F._ready_done and t > 1.5:
				var tg2: Dictionary = e.trigger
				if tg2.has("talk") and not F.events.running and not note.has("etalk"):
					for n in F.people:
						if String(n.data.get("role", "")) == String(tg2.talk):
							note.etalk = true
							F._talk(n)
							break
				if F.battle != null:
					if _battle_watch(String(e.id) + " " + String(e.where)):
						F.battle._end("win")
				if note.has("pshot_wait"):        # a picture of the Pokémon on stage, from the test's own camera
					note.pshot_wait = int(note.pshot_wait) - 1
					if int(note.pshot_wait) <= 0:
						_shot("/tmp/lge/act_%s_%s.png" % [String(e.id), String(note.pshot_role)])
						note.erase("pshot_wait")
						if is_instance_valid(note.get("pcam")):
							note.pcam.queue_free()
						F.cam.make_current()
					return false
				for role in F.events._cast:
					var cn: Dictionary = F.events._cast[role]
					var key2 := "%s_%s" % [String(e.id), String(role)]
					if cn.get("poke", false) and is_instance_valid(cn.node) and not (note.get("pshots", []) as Array).has(key2):
						var ps: Array = note.get("pshots", [])
						ps.append(key2)
						note.pshots = ps
						var cam := Camera3D.new()
						cam.fov = 45
						F.add_child(cam)
						var q: Vector3 = (cn.node as Node3D).global_position
						cam.global_position = q + Vector3(0.0, 2.0, 3.6)
						cam.look_at(q + Vector3(0, 0.4, 0), Vector3.UP)
						cam.make_current()
						note.pcam = cam
						note.pshot_role = role
						note.pshot_wait = 3
						return false
				if F._box != null and F._box.visible:
					note.epage = int(note.get("epage", 0)) + 1
					var want := ["0182", "0340", "0520", "0690", "0715", "0800", "0805", "0890", "0010", "0110"]
					if want.has(String(e.id)) and F.events.running and note.epage in [2, 5, 9, 14]:
						_shot("/tmp/lge/ev_%s_%d.png" % [String(e.id), int(note.epage)])
					if OS.get_environment("SHOT_EVERY") != "" and F.events.running:   # a picture of every page
						_shot("/tmp/lge/beat_%s_%02d.png" % [String(e.id), int(note.epage)])
					tap_through(1)
				var done: bool = (SV.data.get("story_marks", []) as Array).has("ev_" + String(e.id))
				if done and not F.events.running:
					note.evok += 1
					note.ei += 1
					note.erase("ego")
					note.erase("etalk")
					note.erase("epage")
				elif t > 60.0:
					say(false, "event %s in %s plays to its end (running %s, pos %s, key %s)" % [e.id, e.where, str(F.events.running), str(F.pos), F.key])
					note.ei += 1
					note.erase("ego")
					note.erase("etalk")
		195:  # the lead Pokémon follows you (Let's Go), the partner keeps riding; it surfs and flies with you too
			if not note.has("fw"):
				note.fw = true
				note.fparty = SV.data.party
				var partner_m = null
				for m in SV.data.party:
					if int(m.dex) == 133:
						partner_m = m
				note.fpartner = partner_m
				SV.data.party = [SV.make_pokemon(1, 12)] + ([partner_m] if partner_m != null else [])
				var scr = load("res://scripts/pk_field.gd")
				scr.start = {"gender": "boy", "map": "world", "region": "world", "pos": [20.5, 0.0, 20.0], "heading": PI}
				reload_current_scene()
				t = 0.0
			elif not note.has("fw1") and F.key == "world" and F._ready_done and t > 3.0:
				var fo = F.follower
				if fo.pm == null:
					if t > 30.0:
						say(false, "a lead that isn't your partner follows you (no model)")
						next_to(11)
					return false
				note.fw1 = true
				say(fo.dex == 1 and fo.pm.visible, "the lead (Bulbasaur) walks with you")
				say(F.partner != null, "...and your partner still rides on you")
				Input.action_press("ui_up")
				t = 0.0
			elif note.has("fw1") and not note.has("fw2") and t > 1.6:
				Input.action_release("ui_up")
				var fo = F.follower
				var d: float = Vector2(fo.pm.position.x - F.pos.x, fo.pm.position.z - F.pos.z).length()
				var behind: bool = (fo.pm.position - F.pos).dot(Vector3(sin(F.heading), 0, cos(F.heading))) < 0.0
				say(d > 0.5 and d < 3.5 and behind, "...on your trail behind you (%.1f m)" % d)
				_shot("/tmp/lge/flw_walk.png")
				note.fw2 = true
				t = 0.0
			elif note.has("fw2") and not note.has("fw3") and t > 1.0:
				note.fw3 = true
				F._talk(F.follower.person)
				say(F._box != null and F._box.visible, "you can talk to it")
				tap_through()
				SV.data.party = [SV.make_pokemon(7, 12), SV.make_pokemon(131, 30)] + ([note.fpartner] if note.fpartner != null else [])
				var scr = load("res://scripts/pk_field.gd")
				scr.start_surf = true
				scr.start = {"gender": "boy", "map": "world", "region": "world", "pos": [-655.0, 0.0, 181.0], "heading": 0.0}
				reload_current_scene()
				t = 0.0
			elif note.has("fw3") and not note.has("fw4") and F.key == "world" and F._ready_done and t > 4.0:
				var fo = F.follower
				if fo.pm == null and t < 30.0:
					return false
				note.fw4 = true
				say(F.surfing and fo.pm != null and fo.mode() == "swim" and fo.pm.visible, "Sea Skim: a Water-type lead (Squirtle) swims beside you (%s)" % (fo.mode() if fo.pm else "none"))
				_shot("/tmp/lge/flw_surf.png")
				SV.data.party = [SV.make_pokemon(1, 12), SV.make_pokemon(131, 30)] + ([note.fpartner] if note.fpartner != null else [])
				t = 0.0
			elif note.has("fw4") and not note.has("fw5") and t > 2.5:
				var fo = F.follower
				if fo.dex != 1 and t < 20.0:
					return false
				note.fw5 = true
				say(fo.mode() == "ride" and fo.pm.visible, "...a small land Pokémon (Bulbasaur) rides behind you instead (%s)" % fo.mode())
				_shot("/tmp/lge/flw_surf_ride.png")
				SV.data.party = [SV.make_pokemon(16, 20), SV.make_pokemon(6, 40)] + ([note.fpartner] if note.fpartner != null else [])
				var scr = load("res://scripts/pk_field.gd")
				scr.start = {"gender": "boy", "map": "world", "region": "world", "pos": [20.5, 0.0, 20.0], "heading": PI}
				reload_current_scene()
				t = 0.0
			elif note.has("fw5") and not note.has("fw6") and F.key == "world" and F._ready_done and t > 3.0 and F.follower.pm != null:
				note.fw6 = true
				F._mount(SV.data.party[1], "fly")
				t = 0.0
			elif note.has("fw6") and not note.has("fw7") and t > 3.0:
				note.fw7 = true
				var fo = F.follower
				say(F.riding == "fly" and fo.mode() == "fly" and fo.pm.visible and fo.pm.position.y > F.height_at(fo.pm.position.x, fo.pm.position.z) + 0.2,
					"flying: a Flying-type lead (Pidgey) flies beside you (%s)" % fo.mode())
				_shot("/tmp/lge/flw_fly.png")
				F._unmount()
				SV.data.party = [SV.make_pokemon(6, 40)] + ([note.fpartner] if note.fpartner != null else [])
				t = 0.0
			elif note.has("fw7") and not note.has("fw8") and t > 1.5 and F.follower.dex == 6:
				note.fw8 = true
				F._mount(SV.data.party[0], "fly")
				t = 0.0
			elif note.has("fw8") and t > 3.0:
				var fo = F.follower
				say(not fo.pm.visible, "the follower doesn't show twice when it's your ride (Charizard)")
				F._unmount()
				SV.data.party = note.fparty
				var scr = load("res://scripts/pk_field.gd")
				scr.start = {"gender": "boy", "map": "world", "region": "world"}
				reload_current_scene()
				next_to(197)
			elif t > 40.0:
				Input.action_release("ui_up")
				say(false, "follower step stuck (%s)" % str(note.keys()))
				SV.data.party = note.fparty
				next_to(11)
		187:  # Johto (the region kit's first stretch): the world loads, a New Bark door leads into its room and back out
			if not note.has("jo"):
				note.jo = true
				if not FileAccess.file_exists(load("res://scripts/pk_assets.gd").dir() + "johto/index.json"):
					say(false, "Johto's files are there")
					next_to(11)
				else:
					var scr = load("res://scripts/pk_field.gd")
					scr.start = {"gender": "boy", "map": "world", "region": "johto"}
					reload_current_scene()
			elif F.key == "world" and F._ready_done and F.region_name() == "johto" and t > 2.0 and not note.has("jdoor"):
				var door = null
				for id in F.chunks:
					for d in (F.chunks[id].data as Dictionary).get("doors", []):
						if String(d.dest).ends_with("player_house_1f"):
							door = d
				say(door != null and F.chunks.size() > 0, "Johto loads (%d chunks around New Bark) with its doors" % F.chunks.size())
				say(root.get_node("Music").current == "gs_t_wakaba", "New Bark plays HeartGold's own New Bark song (%s)" % root.get_node("Music").current)
				if door == null:
					next_to(11)
				else:
					note.jdoor = door
					put(float(door.pos[0]), float(door.pos[2]) + 1.0, PI)
					Input.action_press("ui_up")
			elif note.has("jdoor") and not note.has("jin") and F.key.begins_with("johto/rooms/") and F._ready_done and F.chunks.has(F.key):
				Input.action_release("ui_up")
				note.jin = F.key
				say(F.walkable(F.pos.x, F.pos.z), "...walking into the player's house door goes into its room (%s), onto floor (%s)" % [F.key, str(F.pos)])
				t = 0.0
			elif note.has("jin") and not note.has("jout") and F.key == note.jin and t > 1.5:
				note.jout = true
				put(F.pos.x, F.pos.z, 0.0)
				Input.action_press("ui_down")
			elif note.has("jout") and F.key == "world" and F._ready_done and not note.has("jback"):
				Input.action_release("ui_down")
				note.jback = true
				var d: Dictionary = note.jdoor
				say(F.pos.distance_to(Vector3(d.pos[0], F.pos.y, d.pos[2])) < 3.0, "...and out again in front of the same door (%s)" % str(F.pos))
				var scr = load("res://scripts/pk_field.gd")
				scr.start = {"gender": "boy", "map": "world", "region": "world"}
				reload_current_scene()
			elif note.has("jback") and F.key == "world" and F._ready_done and F.region_name() == "world" and t > 1.0:
				say(true, "...and back to Kanto")
				next_to(188)
			elif t > 40.0:
				Input.action_release("ui_up")
				Input.action_release("ui_down")
				say(false, "Johto: stuck (key %s, region %s, pos %s)" % [F.key, F.region_name(), str(F.pos)])
				next_to(11)
		170:  # GO Park: the lobby's north door into the park, wild Pokémon there, the gate back out
			if F.key == "world" and not note.has("golobby") and t > 1.0:
				note.golobby = true
				F._go("s001r01", Vector3(0, 0, 2.0), PI)
			elif F.key == "s001r01" and F._ready_done and t > 2.0:
				put(0.0, -13.6, PI)
				Input.action_press("ui_up")
				next()
			elif t > 30.0:
				say(false, "into the GO Park lobby (key %s)" % F.key)
				next_to(11)
		171:
			if F.key == "gogo_park":
				Input.action_release("ui_up")
				if F._ready_done and t > 1.0:
					say(true, "the lobby's north door leads into GO Park")
					next()
			elif t > 12.0:
				Input.action_release("ui_up")
				say(false, "the lobby's north door leads into GO Park (key %s, pos %s)" % [F.key, str(F.pos)])
				next_to(11)
		172:
			if t > 10.0:
				say(F._wild.size() > 0, "GO Park has Pokémon walking about (%d)" % F._wild.size())
				say(MU.current == "lge_go_park", "GO Park plays Let's Go's GO Park theme (%s)" % MU.current)
				put(33.0, 62.4, 0.0)
				Input.action_press("ui_down")
				next()
		173:
			if F.key == "s001r01":
				Input.action_release("ui_down")
				say(true, "GO Park's gate leads back to the lobby")
				next_to(180)
			elif t > 12.0:
				Input.action_release("ui_down")
				say(false, "GO Park's gate leads back to the lobby (key %s, pos %s)" % [F.key, str(F.pos)])
				next_to(11)
			elif F.key == "r008u01":
				Input.action_release("ui_right")
			elif t > 15.0:
				Input.action_release("ui_right")
				say(false, "through the tunnel to Route 8 (key %s, pos %s)" % [F.key, str(F.pos)])
				next_to(11)
			elif t > 15.0:
				Input.action_release("ui_up")
				say(false, "into Cerulean's Pokémon Center (key %s)" % F.key)
				next_to(11)
		120:  # wild Pokémon roam only on walkable ground, never jumping a ledge / terrace
			for w in F._wild:
				if not is_instance_valid(w.node):
					continue
				var q: Vector3 = w.node.position - Vector3(0, float(w.offset), 0)
				var id: int = w.node.get_instance_id()
				note.roam_n += 1
				if not F._ground_ok(q.x, q.z):
					note.roam_bad += 1
				if note.roam_last.has(id) and absf(q.y - float(note.roam_last[id])) > 0.4:
					note.roam_bad += 1
				note.roam_last[id] = q.y
			if t > 12.0:
				say(note.roam_bad == 0 and note.roam_n > 50, "wild Pokémon roam only on walkable ground, no ledge / terrace crossings (%d samples, %d bad)" % [note.roam_n, note.roam_bad])
				next_to(8)
		11:  # into Oak's lab through its door (first: every door in the built world leads somewhere real)
			if not note.has("doors_checked"):
				note.doors_checked = true
				_check_all_doors()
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
				note.title._offline()             # the title asks Play offline / Play online first (multiplayer)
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

## Every door, gate, ladder and cave mouth in the converted world: its destination must be built (a room in the index's
## room list, or an outdoor area with chunks) and it must name Let's Go's arrival spot there.
## Owner's recording (16 Dec 2026): in the opening the talk / event camera sat behind the bedroom wardrobe, inside the lab's
## walls and a pillar, and the battle camera inside the player's Eevee. Every frame of step 194: once a conversation's
## camera has settled (0.8 s), and all through a battle, the camera must not be inside anything (pk_field._cam_solid).
## While a battle runs: both Pokémon must start on open floor joined to you with room round them (the field's
## battle_spot leaves them where they are) and stay on open floor every frame. True once 4 s of the fight are watched.
func _battle_watch(tag: String) -> bool:
	var b = F.battle
	if note.get("bw_obj") != b:
		_battle_flush()
		note.bw_obj = b
		note.bw = {"tag": tag, "t0": -1.0, "bad": 0, "frames": 0, "start": "", "pl": F.pos}
	var w: Dictionary = note.bw
	var ok_me: bool = b.me_node != null and is_instance_valid(b.me_node) and not b.paused
	var ok_foe: bool = b.foe_node != null and is_instance_valid(b.foe_node)
	if not (ok_me and ok_foe):
		if t > 25.0 and float(w.t0) < 0.0:
			w.start = "no Pokémon out"
			w.done = true
			(note.bw_list as Array).append(w)
			return true
		return false
	var me: Vector3 = b.me_node.position - Vector3(0, float(b.me_off), 0)
	var fo: Vector3 = b.foe_node.position - Vector3(0, float(b.foe_off), 0)
	if float(w.t0) < 0.0:
		w.t0 = t
		var why := []
		for pair in [["yours", me, float(b.me_h)], ["foe", fo, float(b.foe_h)]]:
			var p: Vector3 = pair[1]
			var q: Vector3 = F.battle_spot(p, b._body_r(float(pair[2])))
			if Vector2(q.x - p.x, q.z - p.z).length() > 0.05:
				why.append("%s at (%.1f, %.1f) not on open floor (nearest (%.1f, %.1f))" % [pair[0], p.x, p.z, q.x, q.z])
		if Vector2(me.x - fo.x, me.z - fo.z).length() < 0.8:
			why.append("both Pokémon on one spot (%.1f, %.1f)" % [me.x, me.z])
		w.start = "; ".join(why)
		w.me = [me.x, me.z]
		w.foe = [fo.x, fo.z]
		w.pl = [F.pos.x, F.pos.z]
		w.key = String(F.key)
		var tn = b.get("trainer_node")
		if tn != null and is_instance_valid(tn):
			w.tr = [(tn as Node3D).position.x, (tn as Node3D).position.z]
		if F.key == "t001r03" and not note.has("lab_shot"):
			note.lab_shot = true
			_shot("/tmp/lge/battle_lab_after.png")
	w.frames = int(w.frames) + 1
	if OS.get_environment("BW_DEBUG") != "" and int(w.frames) % 10 == 1:
		print("bw %s t %.1f me %s foe %s pl %s" % [tag, t, str(me), str(fo), str(F.pos)])
	if not F.walkable(me.x, me.z) or not F.walkable(fo.x, fo.z):
		w.bad = int(w.bad) + 1
	if t - float(w.t0) > 4.0:
		w.done = true
		(note.bw_list as Array).append(w)
		return true
	return false

## A watched battle that ended early (a faint, a blackout) still counts for what was seen of it.
func _battle_flush() -> void:
	var w0 = note.get("bw")
	if w0 is Dictionary and float(w0.get("t0", -1.0)) >= 0.0 and not w0.get("done", false):
		w0.done = true
		(note.bw_list as Array).append(w0)

func _battle_report(what: String) -> void:
	_battle_flush()
	note.erase("bw")
	note.erase("bw_obj")
	var bad := []
	for w in note.get("bw_list", []):
		if String(w.start) != "" or int(w.bad) > 0:
			bad.append("%s: %s%s" % [w.tag, w.start, (" %d frames off floor" % int(w.bad)) if int(w.bad) > 0 else ""])
	for line in bad:
		print("  battle spot: ", line)
	var fo := FileAccess.open("/tmp/lge/battle_spots_%s.json" % what.replace(" ", "_"), FileAccess.WRITE)
	fo.store_string(JSON.stringify(note.get("bw_list", []), " "))
	fo.close()
	say(bad.is_empty() and not (note.get("bw_list", []) as Array).is_empty(), "%s: both Pokémon start and stay on open floor (%d battles, %d bad)" % [what, (note.get("bw_list", []) as Array).size(), bad.size()])

func _cam_watch(dt: float) -> void:
	if F == null or not is_instance_valid(F) or not F._ready_done or F.cam == null:
		return
	var c: Vector3 = F.cam.global_position
	if F._talk_with != null and is_instance_valid(F._talk_with) and F.battle == null:
		note.talk_t = float(note.get("talk_t", 0.0)) + dt
		if float(note.talk_t) > 0.8:
			var mid: Vector3 = F._talk_spot_mid
			note.cam_seen = int(note.get("cam_seen", 0)) + 1
			if F._cam_solid(c, Vector2(c.x - mid.x, c.z - mid.z).length()):
				note.cam_bad = int(note.get("cam_bad", 0)) + 1
				note.cam_where = " (last: talk in %s at %s)" % [F.key, str(c)]
				if not note.has("cam_shot"):
					note.cam_shot = true
					_shot("/tmp/lge/cam_bad_talk.png")
			if int(note.cam_seen) % 40 == 1:
				_shot("/tmp/lge/cam_talk_%s_%03d.png" % [F.key, int(note.cam_seen)])
	else:
		note.talk_t = 0.0
	if F.battle != null and is_instance_valid(F.battle):
		note.cam_seen = int(note.get("cam_seen", 0)) + 1
		var b = F.battle
		for side in [["me_node", "me_h", "me_off"], ["foe_node", "foe_h", "foe_off"]]:
			var nd = b.get(side[0])
			if nd != null and is_instance_valid(nd):
				var h := float(b.get(side[1]))
				var ctr: Vector3 = (nd as Node3D).global_position - Vector3(0, float(b.get(side[2])), 0) + Vector3(0, h * 0.5, 0)
				if c.distance_to(ctr) < maxf(0.6, h * 0.75):
					note.cam_bad = int(note.get("cam_bad", 0)) + 1
					note.cam_where = " (last: inside the battle's %s)" % side[0]

func _shot(path: String) -> void:
	var img: Image = root.get_viewport().get_texture().get_image()
	if img != null:
		img.save_png(path)

func _grid(m: Dictionary) -> PackedByteArray:
	var w: Dictionary = m.walk
	return Marshalls.base64_to_raw(String(w.walk)).decompress(int(w.w) * int(w.h), FileAccess.COMPRESSION_DEFLATE)

func _check_all_doors() -> void:
	var idx: Dictionary = F.index
	var areas := {}
	for id in idx.chunks:
		areas[String(idx.chunks[id].get("area", ""))] = true
	var files := []
	for id in idx.chunks:
		files.append(["world/%s/chunk.json" % id, id])
	for r in F.rooms():
		files.append(["%s/map.json" % r, r])
	var total := 0
	var bad := []
	for f in files:
		var j = JSON.parse_string(FileAccess.get_file_as_string(F.A.path(f[0])))
		if typeof(j) != TYPE_DICTIONARY:
			bad.append("%s: file missing" % f[1])
			continue
		for d in j.get("doors", []):
			total += 1
			var dest := String(d.get("dest", ""))
			var ok: bool = dest != "" and (F.rooms().has(dest) or areas.has(dest))
			var dreg := String(d.get("region", "world"))
			if dreg != "world":            # into another region (land_link): its index must exist and the door carry a target
				ok = FileAccess.file_exists(F.A.path(dreg + "/index.json")) and (d.get("to", []) as Array).size() >= 3
			elif ok and F._door_to(d) == Vector3.INF:
				ok = false
			if not ok:
				bad.append("%s -> %s" % [f[1], dest])
	for b in bad:
		log_line("      door leads nowhere: " + b)
	say(bad.is_empty(), "every door in the built world leads somewhere real (%d doors, %d lead nowhere)" % [total, bad.size()])

func _touch(i: int, p: Vector2, down: bool) -> void:
	var e := InputEventScreenTouch.new()
	e.index = i
	e.position = p
	e.pressed = down
	Input.parse_input_event(e)
	Input.flush_buffered_events()

func _drag(i: int, p: Vector2, rel: Vector2) -> void:
	var e := InputEventScreenDrag.new()
	e.index = i
	e.position = p
	e.relative = rel
	Input.parse_input_event(e)
	Input.flush_buffered_events()

func finish() -> bool:
	log_line("%d failed" % fails)
	return true
