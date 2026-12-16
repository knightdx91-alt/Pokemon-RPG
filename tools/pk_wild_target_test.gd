extends SceneTree
## Settings "Wild Pokémon target you" (Save.settings.wild_target, off by default): with it off a wild battle never aims at
## the trainer (no red eye, trainer HP stays full, Dodge hidden in Command style); with it on the foe aims at you sometimes.
##   xvfb-run -a -s "-screen 0 1400x900x24" ~/tools/godot --rendering-driver opengl3 --path game
##       -s ../tools/pk_wild_target_test.gd -- <report>
## Needs the Kanto assets in user://pk/v1 (Route 1).

var out: FileAccess
var F
var fails := 0
var step := 0
var t := 0.0
var n := 0
var note := {}

func say(ok: bool, what: String) -> void:
	if not ok:
		fails += 1
	var s := ("PASS  " if ok else "FAIL  ") + what
	print(s)
	out.store_line(s)
	out.flush()

func _initialize() -> void:
	out = FileAccess.open(OS.get_cmdline_user_args()[0], FileAccess.WRITE)

func _done() -> bool:
	Engine.time_scale = 1.0
	out.store_line("%d failed" % fails)
	out.flush()
	print("%d failed" % fails)
	return true

func put(x: float, z: float) -> void:
	F.pos = Vector3(x, F.height_at(x, z), z)
	F.player.position = F.pos

func _process(dt: float) -> bool:
	n += 1
	t += dt
	if n == 2:
		var SV = root.get_node("Save")
		Input.emulate_mouse_from_touch = false
		SV.new_game("Ash", "boy", "Trace", 25, false)
		load("res://scripts/pk_assets.gd").offline = true
		var scr = load("res://scripts/pk_field.gd")
		scr.start = {"gender": "boy", "map": "world", "pos": [20.5, 2.5, -14.0], "heading": PI}
		F = load("res://scenes/pk_field.tscn").instantiate()
		root.add_child(F)
		current_scene = F
		return false
	if F == null or not F._ready_done:
		return t > 120.0 and _done()
	var SV = root.get_node("Save")
	match step:
		0:
			say(not bool(SV.settings.get("wild_target", true)), "the setting is off by default")
			var za = load("res://scripts/za_menu.gd")
			var found := false
			for row in za.SETTINGS_TABS[0]:
				if String(row[1]) == "wild_target":
					found = true
			say(found, "Settings' Gameplay tab has the Wild Pokémon target you row")
			step = 1
			t = 0.0
		1, 3:
			if F.battle == null and F._wild.size() > 0 and t > 2.0:
				var w: Dictionary = F._wild[0]
				var q: Vector3 = w.node.position
				put(q.x, q.z + 0.2)
			if F.battle != null:
				Engine.time_scale = 3.0
				note.aimed = false
				note.hurt = false
				step += 1
				t = 0.0
				if step == 2:
					F.battle.pilot = false            # Command style: Dodge would only roll the trainer
			elif t > 60.0:
				say(false, "a wild battle starts (step %d)" % step)
				return _done()
		2, 4:
			var b = F.battle
			if b != null and is_instance_valid(b):
				if b._aim_trainer or b._incoming:
					note.aimed = true
				if b.trainer_hp < 100.0:
					note.hurt = true
				if b.foe != null and not (b.foe as Dictionary).is_empty():
					b.foe.mon.hp = maxi(int(b.foe.mon.hp), 50)        # keep the fight going
				for m in SV.data.get("party", []):
					m.hp = maxi(int(m.hp), 20)
			if step == 2 and t > 3.0 and not note.has("dodge"):
				note.dodge = true
				say(not b.hud.dodge_btn.visible, "Off + Command style: the Dodge guide is hidden")
				var at: Vector3 = F.pos
				b.dodge()
				say(F.pos.distance_to(at) < 0.01 and b._iframes == 0.0, "Off + Command style: Dodge doesn't roll the trainer")
			if t > 45.0 or (step == 4 and note.aimed):
				if step == 2:
					say(not note.aimed and not note.hurt, "Off: the wild Pokémon never aims at you, trainer HP stays full (45 s)")
					SV.settings["wild_target"] = true
				else:
					say(note.aimed, "On: the wild Pokémon aims at you (red eye) within 45 s")
				if b != null and is_instance_valid(b):
					b._end("ran")
				Engine.time_scale = 1.0
				step += 1
				t = 0.0
				if step == 5:
					return _done()
	return false
