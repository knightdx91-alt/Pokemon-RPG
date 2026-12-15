extends SceneTree
## The final Kanto check (tools/lge_items.py, lge_story.py rematches, lge_roofs.py): an item ball on Route 2 (Pick Up ->
## the Bag, gone after), Brock's rematch once you're Champion (Let's Go's TRID_GYM01_02 team), and the camera clearing
## a Pallet roof instead of sitting in it.
##   xvfb-run -a -s "-screen 0 1400x900x24" ~/tools/godot --rendering-driver opengl3 --path game
##       -s ../tools/pk_kanto_check_test.gd -- <report>
## Needs the Kanto assets (with items / roof grids / rematches) in user://pk/v1.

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

func start(at: Dictionary) -> void:
	if F != null:
		F.queue_free()
	var scr = load("res://scripts/pk_field.gd")
	scr.start = at
	F = load("res://scenes/pk_field.tscn").instantiate()
	root.add_child(F)
	current_scene = F
	t = 0.0

func _end(what: String) -> bool:
	say(false, what + " (timed out)")
	return _done()

func _done() -> bool:
	out.store_line("%d failed" % fails)
	out.flush()
	print("%d failed" % fails)
	return true

func _process(dt: float) -> bool:
	n += 1
	t += dt
	if n == 2:
		var SV = root.get_node("Save")
		Input.emulate_mouse_from_touch = false
		SV.new_game("Ash", "boy", "Trace", 25, false)
		load("res://scripts/pk_assets.gd").offline = true
		# Route 2's first ball at (26.73, -106.83): stand 1 m south of it, facing north
		start({"gender": "boy", "map": "world", "pos": [26.73, 4.6, -105.8], "heading": PI})
		return false
	if F == null or not F._ready_done:
		return t > 120.0 and _end("the field loaded")
	var SV = root.get_node("Save")
	if F._box != null and F._box.visible and t > 1.0:
		F._box.visible = false
	match step:
		0:
			if t > 3.0:
				F.heading = PI
				var it: Dictionary = F._item_ahead(Vector2(sin(PI), cos(PI)))
				say(not it.is_empty() and it.node != null and String(it.id) == "kanto:road002_1:0",
					"Route 2: Let's Go's item ball is there, Pick Up offered (%s)" % str(it.get("id", "")))
				note.before = int((SV.data.get("bag", {}) as Dictionary).get(str(int(it.get("item", 0))), 0))
				note.item = int(it.get("item", 0))
				if not it.is_empty():
					F._pick_up(it)
				step = 1
				t = 0.0
		1:
			if t > 2.0:
				var now := int((SV.data.get("bag", {}) as Dictionary).get(str(note.item), 0))
				say(now == note.before + 1 and not F._items.has("kanto:road002_1:0") \
					and (SV.data.get("pk_items", []) as Array).has("kanto:road002_1:0"), "the item went into the Bag and stays picked")
				SV.data["champion"] = true
				SV.data["beaten"] = ["TRID_GYM01_01"]
				start({"gender": "boy", "map": "t003gym", "pos": [5.48, 1.3, -7.6], "heading": PI})
				step = 2
		2:
			if t > 4.0:
				var leader = null
				for p in F.people:
					if String(p.data.get("trainer", {}).get("id", "")) == "TRID_GYM01_01":
						leader = p
				say(leader != null and leader.data.has("rematch") and String(leader.data.rematch.id) == "TRID_GYM01_02",
					"Brock carries his rematch team (TRID_GYM01_02)")
				if leader != null and leader.data.has("rematch"):
					F._rematch(leader)
				step = 3
				t = 0.0
		3:
			if t > 3.0:
				var b = F.battle
				var team: Array = (b.trainer.get("team", []) as Array) if b != null else []
				say(b != null and team.size() == (F.people.filter(func(p): return p.data.has("rematch"))[0].data.rematch.team as Array).size(),
					"the rematch battle starts with the second team (%d Pokémon)" % team.size())
				if b != null:
					b.queue_free()
					F.battle = null
				start({"gender": "boy", "map": "world", "pos": [17.0, 0.5, 1.6], "heading": PI})
				step = 4
		4:
			if t > 3.0 and not note.has("cam"):
				note.cam = true
				F.cam_yaw = 0.0
				F.cam_tilt = -20.0
				t = 0.0
			if note.has("cam") and t > 3.0:
				var c: Vector3 = F.cam.global_position
				var top: float = F.roof_at(c.x, c.z)
				say(c.y > top + 0.3 and F._c_dist > 4.0,
					"Pallet: the camera clears the house roof (camera y %.1f, roof %.1f, %.1f m back)" % [c.y, top, F._c_dist])
				return _done()
	return t > 60.0 and _end("step %d" % step)
