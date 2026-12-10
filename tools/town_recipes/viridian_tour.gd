extends SceneTree
## Pallet tour: 8 fixed cameras -> PNGs. args: -- <out dir> [hour]
const CAMS := [
	["1_south_approach", Vector3(-425, 19, 182), Vector3(-420, 11, 140)],
	["2_north_approach", Vector3(-432, 20, 30), Vector3(-425, 11, 75)],
	["3_east_side", Vector3(-350, 40, 110), Vector3(-405, 11, 110)],
	["4_west_side", Vector3(-478, 30, 115), Vector3(-415, 11, 110)],
	["5_street_center", Vector3(-425, 13.5, 152), Vector3(-410, 13, 135)],
	["6_street_gym", Vector3(-396, 14.5, 86), Vector3(-383, 14, 68)],
	["7_overhead", Vector3(-420, 120, 110.5), Vector3(-420, 0, 110)],
	["8_three_quarter", Vector3(-462, 45, 172), Vector3(-410, 11, 105)],
	["a_low_side", Vector3(-466, 14, 122), Vector3(-400, 13, 110)],
	["b_wide_overhead", Vector3(-420, 260, 105.5), Vector3(-420, 0, 105)],
	["c_horizon", Vector3(-420, 14.5, 58), Vector3(-420, 12, 160)],
]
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
		w.pos = Vector3(-418, w.height_at(-418, 326), 326)
		settle += 1
		if settle < 420 or not w._piece_queue.is_empty():
			if settle % 60 == 0: _say("settling %d q %d" % [settle, w._piece_queue.size()])
			if settle < 1500: return false
		if w.player: w.player.visible = false
		root.get_node("TouchControls").visible = false
		if w.get("_buddy") != null and w._buddy: w._buddy.visible = false
		_say("people %d late %d decor %d" % [w.get("_npcs").size() if w.get("_npcs") != null else -1, w._late.size(), w.L.get("decor", []).size()])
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
		w.pos = Vector3(-420, w.height_at(-420, 112), 112)     # draw distances follow the player
		var cf := cam_from
		cf.y = maxf(cf.y, w.height_at(cf.x, cf.z) + 2.2)
		mycam.global_transform = Transform3D(Basis(), cf).looking_at(cam_to, up)
		mycam.set_perspective(50.0, 0.1, 600.0)
		if not mycam.current:
			mycam.make_current()
