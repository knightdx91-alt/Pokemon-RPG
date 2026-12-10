extends SceneTree
## Tour of any town: cameras -> PNGs (see _cams).
var CAMS := []
## Cameras laid out round a town's middle: -- <out dir> <hour> <camera first characters or ""> <cx> <cz> <radius>
func _cams(cx: float, cz: float, r: float, y0: float) -> Array:
	return [
		["1_south_approach", Vector3(cx, y0 + 8, cz + r), Vector3(cx, y0, cz + r * 0.3)],
		["2_north_approach", Vector3(cx, y0 + 9, cz - r), Vector3(cx, y0, cz - r * 0.3)],
		["3_east_side", Vector3(cx + r * 0.9, y0 + 30, cz), Vector3(cx, y0, cz)],
		["4_west_side", Vector3(cx - r * 0.9, y0 + 30, cz), Vector3(cx, y0, cz)],
		["5_street_a", Vector3(cx - 6, y0 + 2.3, cz + r * 0.35), Vector3(cx + 8, y0 + 2, cz + r * 0.1)],
		["6_street_b", Vector3(cx + 10, y0 + 2.3, cz - r * 0.2), Vector3(cx - 4, y0 + 2, cz - r * 0.45)],
		["7_overhead", Vector3(cx, y0 + r * 1.6, cz + 0.5), Vector3(cx, y0, cz)],
		["8_three_quarter", Vector3(cx - r * 0.6, y0 + r * 0.6, cz + r * 0.8), Vector3(cx, y0, cz)],
		["a_low_side", Vector3(cx - r * 0.7, y0 + 3, cz + r * 0.1), Vector3(cx, y0 + 2, cz)],
		["b_wide_overhead", Vector3(cx, y0 + r * 3.4, cz + 0.5), Vector3(cx, y0, cz)],
	]
var CX := 0.0
var CZ := 0.0
var w: Node
var t := 0
var shot := -1
var settle := 0
var out := ""
var log: FileAccess
var cam_from: Vector3
var cam_to: Vector3
var started := false
var only := ""
var fps_acc := []

func _say(s):
	log.store_line(str(s)); log.flush()

func _physics_process(_d):
	if not started:
		started = true
		var a := OS.get_cmdline_user_args()
		out = a[0]
		DirAccess.make_dir_recursive_absolute(out)
		log = FileAccess.open(out + "/log.txt", FileAccess.WRITE)
		if a.size() > 1 and ResourceLoader.exists("res://scripts/day_clock.gd"):
			load("res://scripts/day_clock.gd").force_hour = float(a[1])
		if a.size() > 2:
			only = a[2]
		CX = float(a[3]); CZ = float(a[4])
		Input.emulate_mouse_from_touch = false
		w = load("res://scenes/sv_world.tscn").instantiate()
		root.add_child(w)
		RenderingServer.frame_pre_draw.connect(_pre)
		return false
	t += 1
	if not w._built:
		if t % 120 == 0: _say("building %d" % t)
		return false
	if shot < 0:
		w.pos = Vector3(CX, w.height_at(CX, CZ), CZ)
		settle += 1
		if settle < 420 or not w._piece_queue.is_empty():
			if settle % 60 == 0: _say("settling %d q %d" % [settle, w._piece_queue.size()])
			if settle < 1500: return false
		if w.player: w.player.visible = false
		root.get_node("TouchControls").visible = false
		if w.get("_buddy") != null and w._buddy: w._buddy.visible = false
		_say("people %d late %d decor %d" % [w.get("_npcs").size() if w.get("_npcs") != null else -1, w._late.size(), w.L.get("decor", []).size()])
		CAMS = _cams(CX, CZ, float(OS.get_cmdline_user_args()[5]), w.height_at(CX, CZ))
		shot = 0; settle = 0
		while only != "" and not only.contains(CAMS[shot][0].left(1)):
			shot += 1
		cam_from = CAMS[shot][1]; cam_to = CAMS[shot][2]
		return false
	return false

func _process(_d):
	if shot < 0 or shot >= CAMS.size():
		return false
	settle += 1
	if settle == 9:
		fps_acc.append(Performance.get_monitor(Performance.TIME_PROCESS))
	if settle == 10:
		var img := root.get_viewport().get_texture().get_image()
		img.save_png("%s/%s%s.png" % [out, CAMS[shot][0], ("_%s" % OS.get_cmdline_user_args()[1].replace(".", "h")) if only != "" else ""])
		_say("%s draws %d objects %d prims %d fps %.2f frame_ms %.1f" % [CAMS[shot][0],
			Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME),
			Performance.get_monitor(Performance.RENDER_TOTAL_OBJECTS_IN_FRAME),
			Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME),
			Performance.get_monitor(Performance.TIME_FPS), 1000.0 * Performance.get_monitor(Performance.TIME_PROCESS)])
		shot += 1; settle = 0
		while only != "" and shot < CAMS.size() and not only.contains(CAMS[shot][0].left(1)):
			shot += 1
		if shot >= CAMS.size():
			_say("done")
			quit()
			return true
		cam_from = CAMS[shot][1]; cam_to = CAMS[shot][2]
	return false

var mycam: Camera3D
func _pre():
	if shot >= 0 and w and w.cam:
		if mycam == null:
			mycam = Camera3D.new()
			root.add_child(mycam)
		var up := Vector3.UP if absf((cam_to - cam_from).normalized().y) < 0.98 else Vector3(0, 0, -1)
		w.pos = Vector3(CX, w.height_at(CX, CZ), CZ)     # draw distances follow the player
		var cf := cam_from
		cf.y = maxf(cf.y, w.height_at(cf.x, cf.z) + 2.2)
		mycam.global_transform = Transform3D(Basis(), cf).looking_at(cam_to, up)
		mycam.set_perspective(50.0, 0.1, 600.0)
		if not mycam.current:
			mycam.make_current()
