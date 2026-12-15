extends SceneTree
## Johto part 2 test (tools/kit/field_objects.py + johto_objects.py): an item ball on Route 29 (Pick Up -> the Bag, never
## there again), a Cut tree on Route 29 (Chop Down opens the way), a Rock Smash rock in Cianwood City (broken, the way
## opens), a hidden item on Route 30 (Investigate). Pictures of each before.
##   xvfb-run -a -s "-screen 0 1400x900x24" ~/tools/godot --rendering-driver vulkan --rendering-method mobile --path game
##       --resolution 1280x720 -s ../tools/pk_objects_test.gd -- <report> [<shots dir>]
## Needs Johto with the objects patched into user://pk/v1/johto (johto_objects.py).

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

func go(x: float, z: float, face: float) -> void:
	F._go("world", Vector3(x, 0, z), face)

func _process(dt: float) -> bool:
	n += 1
	t += dt
	if n == 2:
		var SV = root.get_node("Save")
		Input.emulate_mouse_from_touch = false
		SV.new_game("Ash", "boy", "Trace", 25, false)        # Pikachu partner: Chop Down / Rock Smash
		load("res://scripts/pk_assets.gd").offline = true
		var scr = load("res://scripts/pk_field.gd")
		scr.region = "johto"
		# Route 29's item ball at (-17.5, 2.5): stand 1.2 m east of it, facing west
		scr.start = {"gender": "boy", "map": "world", "region": "johto", "pos": [-16.3, 1.0, 2.5], "heading": -PI / 2}
		F = load("res://scenes/pk_field.tscn").instantiate()
		root.add_child(F)
		current_scene = F
		return false
	if F == null or not F._ready_done:
		return t > 120.0 and _end("the field loaded")
	var SV = root.get_node("Save")
	var fwd := Vector2(sin(F.heading), cos(F.heading)) if step > 0 or t > 1.5 else Vector2(-1, 0)
	if F._box != null and F._box.visible and t > 1.2:
		F._box.visible = false                     # tap through the found-item lines
	match step:
		0:
			if t > 1.0 and not note.has("faced"):
				note.faced = true
				F.heading = -PI / 2                  # face the ball (west)
				F.player.rotation.y = -PI / 2
			if t > 4.0:
				shot("item_ball")
				var near := ""
				for id in F._items:
					var e: Dictionary = F._items[id]
					if e.pos.distance_to(F.pos) < 6.0:
						near += "%s at %s (node %s, scale %s) " % [id, str(e.pos), str(e.node != null), str(e.node.scale) if e.node != null else "-"]
				print("DBG pos ", F.pos, " heading ", F.heading, " near: ", near, " items loaded ", F._items.size())
				var it: Dictionary = F._item_ahead(fwd)
				say(not it.is_empty() and not it.hidden and it.node != null, "Route 29: the item ball is there, Pick Up offered (%s)" % str(it.get("id", "")))
				note.potion = int((SV.data.get("bag", {}) as Dictionary).get("17", 0))
				if not it.is_empty():
					F._pick_up(it)
				step = 1
				t = 0.0
		1:
			if t > 2.5 and not F._busy:
				say(int(SV.data.bag.get("17", 0)) == note.potion + 1, "it went into the Bag (Potions %d -> %d)" % [note.potion, int(SV.data.bag.get("17", 0))])
				say((SV.data.get("pk_items", []) as Array).has("johto:FLAG_HIDE_ITEMBALL_R29_POTION"), "and stays picked (saved)")
				say(F._item_ahead(fwd).is_empty(), "the ball is gone")
				go(-42.5, 18.9, PI)                         # Route 29's Cut tree at (-42.5, 17.5)
				step = 2
				t = 0.0
		2:
			if t > 4.0 and not F._fading:
				shot("cut_tree")
				var tr = null
				for x in F._trees:
					if Vector2(x.pos.x + 42.5, x.pos.z - 17.5).length() < 0.6:
						tr = x
				say(tr != null and not F.walkable(-42.5, 17.5), "Route 29: the Cut tree stands there and blocks the way")
				if tr != null:
					note.tree = tr
					F._chop(tr)
				step = 3
				t = 0.0
		3:
			if t > 6.0 and not F._busy:
				say(note.has("tree") and note.tree.cut and F.walkable(-42.5, 17.5), "Chop Down: the tree is gone, the way is open")
				go(-501.5, -49.1, PI)                       # Cianwood's Rock Smash rock at (-501.5, -50.5)
				step = 4
				t = 0.0
		4:
			if t > 4.0 and not F._fading:
				shot("smash_rock")
				var rk = null
				for x in F._smash:
					if Vector2(x.pos.x + 501.5, x.pos.z + 50.5).length() < 0.6:
						rk = x
				say(rk != null and not F.walkable(-501.5, -50.5), "Cianwood City: the Rock Smash rock is there and blocks the way")
				if rk != null:
					note.rock = rk
					F._rock_smash(rk)
				step = 5
				t = 0.0
		5:
			if t > 6.0 and not F._busy:
				say(note.has("rock") and note.rock.broken and F.walkable(-501.5, -50.5), "Rock Smash: the rock is broken, the way is open")
				# a hidden item: the nearest one in Johto's loaded chunks; go stand in front of it
				var best = null
				var bd := 1e9
				for id in F._items:
					var e: Dictionary = F._items[id]
					if e.hidden and Vector2(e.pos.x - F.pos.x, e.pos.z - F.pos.z).length() < bd:
						bd = Vector2(e.pos.x - F.pos.x, e.pos.z - F.pos.z).length()
						best = e
				if best == null:
					go(-112.0, -60.0, PI)                    # Route 30: load more chunks and look again
					step = 6
				else:
					note.hidden = best
					step = 7
				t = 0.0
		6:
			if t > 4.0 and not F._fading:
				for id in F._items:
					var e: Dictionary = F._items[id]
					if e.hidden:
						note.hidden = e
						break
				step = 7
				t = 0.0
		7:
			if not note.has("hidden"):
				return _end("a hidden item to look for")
			var e: Dictionary = note.hidden
			# stand on the nearest walkable spot beside it, facing it
			var spot := Vector3.INF
			for d in [Vector2(0, 1), Vector2(0, -1), Vector2(1, 0), Vector2(-1, 0)]:
				var q: Vector2 = Vector2(e.pos.x, e.pos.z) + d
				if F.walkable(q.x, q.y):
					spot = Vector3(q.x, 0, q.y)
					break
			if spot == Vector3.INF:
				say(false, "a walkable spot next to the hidden item %s" % String(e.id))
				return _end("")
			go(spot.x, spot.z, atan2(e.pos.x - spot.x, e.pos.z - spot.z))
			step = 8
			t = 0.0
		8:
			if t > 4.0 and not F._fading:
				shot("hidden_item")
				var e: Dictionary = note.hidden
				var it: Dictionary = F._item_ahead(fwd)
				say(not it.is_empty() and String(it.id) == String(e.id) and it.node == null,
					"a hidden item (%s): nothing to see, Investigate finds it" % String(e.id))
				note.bag0 = int(SV.data.bag.get(str(int(e.item)), 0))
				if not it.is_empty():
					F._pick_up(it)
				step = 9
				t = 0.0
		9:
			if t > 2.5 and not F._busy:
				var e: Dictionary = note.hidden
				say(int(SV.data.bag.get(str(int(e.item)), 0)) == note.bag0 + 1, "the hidden %s went into the Bag" % String(SV.item(int(e.item)).get("name", "?")))
				return _end("")
	return t > 90.0 and _end("step %d finished in time" % step)

func _end(what: String) -> bool:
	if what != "":
		say(false, what)
	out.store_line("%d failed" % fails)
	out.flush()
	return true
