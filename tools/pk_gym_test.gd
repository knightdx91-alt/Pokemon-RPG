extends SceneTree
## Johto part 5 test (tools/kit/hgss_gyms.py): every Johto Gym has its Leader (HGSS team, a Badge); Falkner speaks his own
## lines, battles to the Gym Leader theme and gives the Zephyr Badge; Pryce stands at the end of Mahogany's ice.
##   xvfb-run -a -s "-screen 0 1400x900x24" ~/tools/godot --rendering-driver opengl3 --path game --resolution 1280x720
##       -s ../tools/pk_gym_test.gd -- <report> [<shots dir>]

var out: FileAccess
var F
var shots := ""
var fails := 0
var step := 0
var t := 0.0
var n := 0
var note := {}
const GYMS := {"violet_gym": "Zephyr Badge", "azalea_gym": "Hive Badge", "goldenrod_gym": "Plain Badge",
	"ecruteak_gym": "Fog Badge", "cianwood_gym": "Storm Badge", "olivine_gym": "Mineral Badge",
	"mahogany_gym_leader_room": "Glacier Badge", "blackthorn_gym": "Rising Badge"}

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
	say(fails == 0, "%d failures" % fails)
	out.close()
	quit(1 if fails else 0)
	return true

func tap_through(limit := 40) -> int:
	var k := 0
	while F._box != null and F._box.visible and k < limit:
		F._next_page()
		k += 1
	return k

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
		# the Leaders' records, straight from the built rooms
		for g in GYMS:
			var p := "user://pk/v1/johto/rooms/%s/map.json" % g
			var m: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(p)) if FileAccess.file_exists(p) else {}
			var ld: Dictionary = {}
			for pp in m.get("people", []):
				if String(pp.get("role", "")) == "leader":
					ld = pp
			say(not ld.is_empty() and String(ld.get("badge", "")) == GYMS[g] and not (ld.get("trainer", {}).get("team", []) as Array).is_empty(),
				"%s: %s with the %s, team %s" % [g, String(ld.get("trainer", {}).get("name", "no Leader")), String(ld.get("badge", "-")),
					str(ld.get("trainer", {}).get("team", []))])
		scr.start = {"gender": "boy", "map": "johto/rooms/violet_gym", "region": "johto"}
		F = load("res://scenes/pk_field.tscn").instantiate()
		root.add_child(F)
		current_scene = F
		return false
	if F == null or not F._ready_done:
		return t > 120.0 and _end("the field loaded")
	var SV = root.get_node("Save")
	var MU = root.get_node("Music")
	match step:
		0:
			if t > 2.0:
				for p in F.people:
					if String(p.data.get("role", "")) == "leader":
						note.ld = p
				if not note.has("ld"):
					return _end("Falkner in his Gym")
				var q: Vector3 = note.ld.node.position
				F.pos = Vector3(q.x, F.height_at(q.x, q.z + 1.2), q.z + 1.2)
				F.heading = PI
				F._arrived = Vector3.INF
				F._place_camera(true)
				shot("falkner")
				F._talk(note.ld)
				step = 1
				t = 0.0
		1:
			if F._box != null and F._box.visible and F.battle == null:
				note.pages = int(note.get("pages", 0)) + tap_through()
			elif F.battle != null and t > 3.0:
				say(int(note.get("pages", 0)) >= 2, "Falkner speaks his HGSS lines first (%d pages)" % int(note.get("pages", 0)))
				say(MU.current == "lge_vs_gymleader", "...the Gym Leader theme plays (%s)" % MU.current)
				shot("falkner_battle")
				F.battle._end("win")
				step = 2
				t = 0.0
			elif t > 30.0:
				return _end("Falkner's battle")
		2:
			if F._box != null and F._box.visible:
				tap_through()
			elif t > 4.0 and F.battle == null:
				say((SV.data.get("badges", []) as Array).has("Zephyr Badge"), "beating Falkner gives the Zephyr Badge (%s)" % str(SV.data.get("badges", [])))
				return _end()
	return false
