extends SceneTree
## Johto part 3 test (tools/kit/hgss_wild.py + johto_wild.py): Route 29's tall grass by time of day (Hoothoot only at
## night), a Pokémon in a smashed Cianwood rock (Rock Smash table), swimmers on Route 32's water while you Sea Skim
## and a battle with one on the water. Pictures of the night grass and the swimmer.
##   xvfb-run -a -s "-screen 0 1400x900x24" ~/tools/godot --rendering-driver vulkan --rendering-method mobile --path game
##       --resolution 1280x720 -s ../tools/pk_wild_test.gd -- <report> [<shots dir>]
## Needs Johto with the wild tables patched into user://pk/v1/johto (johto_wild.py).

var out: FileAccess
var F
var shots := ""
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
	var a := OS.get_cmdline_user_args()
	out = FileAccess.open(a[0], FileAccess.WRITE)
	shots = a[1] if a.size() > 1 else ""

func shot(name: String) -> void:
	if shots != "":
		root.get_viewport().get_texture().get_image().save_png(shots.path_join(name + ".png"))

func dexes(tab: Array) -> Array:
	return tab.map(func(e): return int(e.dex))

func _end(what := "") -> bool:
	if what != "":
		say(false, "timed out waiting for " + what)
	say(fails == 0, "%d failures" % fails)
	out.close()
	quit(1 if fails else 0)
	return true

func _process(dt: float) -> bool:
	n += 1
	t += dt
	var scr = load("res://scripts/pk_field.gd")
	if n == 2:
		var SV = root.get_node("Save")
		Input.emulate_mouse_from_touch = false
		SV.new_game("Ash", "boy", "Trace", 25, false)        # Pikachu partner: Rock Smash
		load("res://scripts/pk_assets.gd").offline = true
		scr.region = "johto"
		scr.force_hour = 22
		scr.start = {"gender": "boy", "map": "world", "region": "johto", "pos": [-36.5, 1.0, 6.5], "heading": 0.0}
		F = load("res://scenes/pk_field.tscn").instantiate()
		root.add_child(F)
		current_scene = F
		return false
	if step == 4 and F == null and t > 1.0 and is_instance_valid(current_scene) and current_scene.has_method("wild_table"):
		F = current_scene
	if F == null or not F._ready_done:
		return t > 120.0 and _end("the field loaded")
	if F._box != null and F._box.visible and t > 1.2:
		F._box.visible = false
	match step:
		0:
			if t > 2.0:
				var ch: Dictionary = {}
				for id in F.chunks:
					if String(id).begins_with("route_29_19"):
						ch = F.chunks[id].data
				scr.force_hour = 7
				var morn := dexes(F.wild_table(ch))
				scr.force_hour = 12
				var day := dexes(F.wild_table(ch))
				scr.force_hour = 22
				var nite := dexes(F.wild_table(ch))
				note.nite = nite
				say(not ch.is_empty() and day.has(16) and not day.has(163) and nite.has(163) and not nite.has(16),
					"Route 29: Pidgey by day, Hoothoot at night (morning %s, day %s, night %s)" % [str(morn), str(day), str(nite)])
				step = 1
				t = 0.0
		1:
			var got: Array = F._wild.map(func(w): return int(w.sp.dex))
			if got.size() >= 2 or t > 25.0:
				shot("night_grass")
				var ok := not got.is_empty()
				for w in F._wild:                  # each against the night table of the chunk it came up in
					var tab: Array = []
					for id in F.chunks:
						if F._cell(F.chunks[id], w.home.x, w.home.y) >= 0:
							tab = dexes(F.wild_table(F.chunks[id].data))
					ok = ok and tab.has(int(w.sp.dex))
				say(ok, "...and at 22:00 the grass holds night Pokémon only (%s)" % str(got))
				if F.battle != null:
					F.battle._end("ran")
				scr.smash_always = true
				F._go("world", Vector3(-501.5, 0, -49.1), PI)    # Cianwood's Rock Smash rock at (-501.5, -50.5)
				step = 2
				t = 0.0
		2:
			if t > 4.0 and not F._fading:
				var rk = null
				for x in F._smash:
					if Vector2(x.pos.x + 501.5, x.pos.z + 50.5).length() < 0.6:
						rk = x
				say(rk != null, "Cianwood City: a Rock Smash rock to break")
				if rk == null:
					return _end()
				F._rock_smash(rk)
				step = 3
				t = 0.0
		3:
			if F.battle != null and F.battle.foe is Dictionary and not (F.battle.foe as Dictionary).is_empty():
				var m: Dictionary = F.battle.foe.mon
				var d := int(m.get("dex", m.get("species", 0)))
				say(d == 98 or d == 213, "...a wild Pokémon was in the rock (%s Lv. %d; Krabby / Shuckle)" % [str(d), int(m.get("level", 0))])
				F.battle._end("ran")
				scr.smash_always = false
				scr.start_surf = true
				root.get_node("Save").data.party.append(root.get_node("Save").make_pokemon(131, 30))   # Lapras: Sea Skim
				scr.start = {"gender": "boy", "map": "world", "region": "johto", "pos": [-210.4, 0.0, -15.4], "heading": 0.0}
				reload_current_scene()
				F = null
				step = 4
				t = 0.0
			elif t > 20.0:
				return _end("a Pokémon from the rock")
		4:
			if t > 3.0:
				say(F.surfing, "Route 32: on the water with Sea Skim (%s)" % str(F.pos))
				step = 5
				t = 0.0
		5:
			var sw: Array = F._wild.filter(func(w): return bool(w.get("water", false)))
			if sw.size() >= 1 and t > 3.0 or t > 30.0:
				shot("swimmer")
				var surf := [72, 195, 73]
				var ok := not sw.is_empty()
				for w in sw:
					ok = ok and surf.has(int(w.sp.dex)) and F._cell_val(w.node.position.x, w.node.position.z) == 3
				say(ok, "...swimmers from Route 32's Surf table come up on open water (%s)" % str(sw.map(func(w): return int(w.sp.dex))))
				if sw.is_empty():
					return _end()
				note.sw = sw[0]
				F._wild_meet(sw[0])
				step = 6
				t = 0.0
		6:
			if t > 4.0:
				var ok: bool = F.battle != null and F.surfing
				var fp := Vector3.ZERO
				if ok:
					fp = (F.battle.foe_node as Node3D).position
				say(ok and F._cell_val(fp.x, fp.z) >= 3, "...skimming into one starts the battle on the water (foe at %s)" % str(fp))
				shot("water_battle")
				if F.battle != null:
					F.battle._end("ran")
				step = 7
				t = 0.0
		7:
			if t > 3.0:
				scr.force_hour = -1
				return _end()
	return false
