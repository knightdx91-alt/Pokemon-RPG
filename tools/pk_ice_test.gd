extends SceneTree
## Johto part 4 test: Ice Path's ice (walk value 9, tools/kit/johto_ice.py): pushing east from (35.5, 12.5) on 1F slides you
## to the wall at (42.5, 12.5) without stopping and without steering; Dragon's Den's shrine stands on its own island with
## dry ground before its door (tools/kit/johto_den.py).
##   xvfb-run -a -s "-screen 0 1400x900x24" ~/tools/godot --rendering-driver opengl3 --path game --resolution 1280x720
##       -s ../tools/pk_ice_test.gd -- <report> [<shots dir>]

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

func _end(what := "") -> bool:
	if what != "":
		say(false, "timed out waiting for " + what)
	Input.action_release("ui_right")
	Input.action_release("ui_up")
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
		SV.new_game("Ash", "boy", "Trace", 25, false)
		load("res://scripts/pk_assets.gd").offline = true
		scr.region = "johto"
		scr.quiet = true
		scr.start = {"gender": "boy", "map": "johto/rooms/ice_path_1f", "region": "johto", "pos": [35.3, 0.0, 12.5], "heading": PI / 2}
		F = load("res://scenes/pk_field.tscn").instantiate()
		root.add_child(F)
		current_scene = F
		return false
	if step == 3 and F == null and t > 1.0 and is_instance_valid(current_scene) and current_scene.has_method("wild_table"):
		F = current_scene
	if F == null or not F._ready_done:
		return t > 120.0 and _end("the field loaded")
	match step:
		0:
			if t > 2.0:
				F.cam_yaw = 0.0
				say(F._cell_val(36.5, 12.5) == 9, "Ice Path 1F: ice east of the start (walk value %d)" % F._cell_val(36.5, 12.5))
				Input.action_press("ui_right")
				step = 1
				t = 0.0
		1:
			if F._slide_to != Vector3.INF and not note.has("sliding"):
				note.sliding = true
				Input.action_release("ui_right")
				Input.action_press("ui_up")                 # try to steer: must not change the slide
				shot("ice_slide")
			if note.has("sliding") and F.slides == 1:
				note.last = F.pos                          # the first slide's path (steering must not move z)
			if note.has("sliding") and t > 0.0 and F.slides == 1 and F._slide_to == Vector3.INF and not note.has("end"):
				note.end = F.pos
				Input.action_release("ui_up")
			elif note.has("sliding") and F.slides > 1 and not note.has("end"):
				note.end = note.last                       # up was still held: a new slide started at the wall, as it should
			if note.has("end") or t > 6.0:
				Input.action_release("ui_right")
				Input.action_release("ui_up")
				say(note.has("sliding") and F.slides >= 1, "pushing east starts a slide (%d)" % F.slides)
				if not note.has("end"):
					note.end = F.pos
				step = 2
				t = 0.0
		2:
			if t > 1.0:
				var p: Vector3 = F.slide_ends[0] if not F.slide_ends.is_empty() else note.end
				say(absf(p.x - 42.5) < 0.2 and absf(p.z - 12.5) < 0.2,
					"...it carries you on to the wall at (42.5, 12.5), steering ignored (stopped at %.2f, %.2f)" % [p.x, p.z])
				scr.start = {"gender": "boy", "map": "johto/rooms/dragons_den", "region": "johto", "pos": [28.5, 0.0, 51.5], "heading": PI}
				reload_current_scene()
				F = null
				step = 3
				t = 0.0
		3:
			if t > 3.0:
				say(F.walkable(28.5, 51.5) and not F.walkable(28.5, 49.5), "Dragon's Den: dry ground before the shrine, the shrine itself solid")
				var dd = null
				for d in F.map.get("doors", []):
					if String(d.get("dest", "")).ends_with("dragons_den_shrine"):
						dd = d
				say(dd != null, "...and its door leads into the shrine")
				var has_house := false
				for d in F.map.get("decor", []):
					if String(d.get("model", "")) == "town003_bldg_nibi_minka01":
						has_house = true
				say(has_house, "...a building stands on the island")
				shot("den_shrine")
				return _end()
	return false
