extends SceneTree
## Renders the "Pokémon" app's Pallet Town from fixed views (day and evening) for checking the look:
##   xvfb-run -a ~/tools/godot --rendering-driver vulkan --rendering-method mobile --path game -s ../tools/pk_tour.gd -- <out dir> [w h [room]]
## Needs the converted assets in user://pk/v1 (tools/lge_field.py + tools/lge_chara.py output, copied there). Each view is
## [name, camera position, look-at point] (Pallet's coordinates: metres, +x east, -z north) or "play" = the game camera.

var out := "/tmp/pk_tour"
var F: Node
var frames := 0
var views := [
	["play_spawn", "play", Vector3.ZERO],
	["play_lab", "play", Vector3(25.5, 0, 15.5)],
	["play_route1", "play", Vector3(20.5, 0, -8.0)],
	["play_route1_grass", "play", Vector3(20.5, 0, -16.0)],
	["overview_s", Vector3(20, 26, 52), Vector3(20, 0, 14)],
	["houses", Vector3(19, 6, 16), Vector3(19, 1.5, 5)],
	["lab", Vector3(22, 5, 22), Vector3(27, 2, 11)],
	["north_route1", Vector3(20, 9, 8), Vector3(20, 1, -12)],
	["south_shore", Vector3(20, 10, 20), Vector3(18, 0, 40)],
	["low_street", Vector3(15, 1.6, 12), Vector3(24, 1.5, 3)],
	["route1_people", Vector3(22, 6, -26), Vector3(22, 1.5, -36)],
	["play_viridian", "play", Vector3(20.0, 0, -60.0)],
	["play_route2", "play", Vector3(20.0, 0, -100.0)],
	["play_forest", "play", Vector3(15.0, 0, -160.0)],
	["play_pewter", "play", Vector3(10.0, 0, -290.0)],
	["pewter_wide", Vector3(10, 30, -255), Vector3(10, 0, -292)],
	["play_route4", "play", Vector3(160.0, 0, -281.0)],
	["play_cerulean", "play", Vector3(254.6, 0, -272.0)],
	["cerulean_wide", Vector3(250, 35, -235), Vector3(250, 0, -280)],
]
var vi := 0
var phase := 0
var evening := false
var cam: Camera3D
var room := ""

func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() > 0:
		out = args[0]
	if args.size() > 2:
		DisplayServer.window_set_size(Vector2i(int(args[1]), int(args[2])))
		root.size = Vector2i(int(args[1]), int(args[2]))
	else:
		root.size = Vector2i(1280, 720)
	if args.size() > 3:
		room = args[3]
	DirAccess.make_dir_recursive_absolute(out)

func _process(_dt: float) -> bool:
	frames += 1
	if F == null and frames == 2:
		var sv := root.get_node("Save")
		if (sv.data.get("party", []) as Array).is_empty():
			sv.new_game("Red", "boy", "Trace", 133, false)
		load("res://scripts/pk_assets.gd").offline = true      # the local conversion, not the published files
		if OS.get_environment("TOUR_MARKS") != "":           # story progress to show ("ev_0030,ev_0050"; pk_events.gd)
			sv.data["story_marks"] = Array(OS.get_environment("TOUR_MARKS").split(","))
		var scr = load("res://scripts/pk_field.gd")
		scr.start = {"gender": "girl" if room != "" else "boy"}
		if OS.get_environment("TOUR_REGION") != "":        # a composed region (johto ...) instead of Kanto
			scr.region = OS.get_environment("TOUR_REGION")
			scr.start["region"] = scr.region
		if room != "":
			scr.start["map"] = room
			views = [["room_" + room.replace("/", "_"), "play", Vector3.ZERO]]
			var tp := OS.get_environment("TOUR_POS")         # "x,z": where to stand (else where the room starts you)
			if tp != "":
				var q := tp.split(",")
				views[0][2] = Vector3(float(q[0]), 0, float(q[1]))
			var tc := OS.get_environment("TOUR_CAM")         # "x,y,z,lx,ly,lz": a fixed camera looking at a point
			if tc != "":
				var c := tc.split(",")
				views = [["room_" + room.replace("/", "_") + "_wide", Vector3(float(c[0]), float(c[1]), float(c[2])),
					Vector3(float(c[3]), float(c[4]), float(c[5]))]]
			if room == "r004d01":          # Mt. Moon: each floor
				views = [["cave_f1", "play", Vector3(18.9, 0, 30.0)], ["cave_f2", "play", Vector3(104.65, 0, 22.3)], ["cave_f2b", "play", Vector3(75.0, 0, 10.0)],
					["cave_f3", "play", Vector3(140.0, 0, 20.0)]]
		F = load("res://scenes/pk_field.tscn").instantiate()
		root.add_child(F)
		return false
	if F == null or not F._ready_done:
		if frames > 3000:
			print("TIMEOUT: field never ready: ", F._label.text if F else "")
			return true
		return false
	if cam == null:
		cam = Camera3D.new()
		cam.fov = 40
		cam.far = 500
		F.add_child(cam)
	phase += 1
	if phase == 1:
		var v: Array = views[vi]
		if typeof(v[1]) == TYPE_STRING:
			if v[2] != Vector3.ZERO:
				F.pos = v[2]
				F.pos.y = F.height_at(v[2].x, v[2].z)
				if F.key == "world":
					F._stream()
			F._place_camera(true)
			F.cam.make_current()
		else:
			if F.key == "world":                    # outdoors: stand at the point looked at, so its chunks stream in
				F.pos = Vector3(v[2].x, F.height_at(v[2].x, v[2].z), v[2].z)
				F._stream()
			cam.position = v[1]
			cam.look_at(v[2], Vector3.UP)
			cam.make_current()
		F.set_evening(evening)
	if phase == 25:
		var img := root.get_viewport().get_texture().get_image()
		var nm := "%s/%s%s.png" % [out, views[vi][0], "_evening" if evening else ""]
		img.save_png(nm)
		print("saved ", nm)
		phase = 0
		vi += 1
		if vi >= views.size():
			if evening:
				return true
			evening = true
			vi = 0
	return false
