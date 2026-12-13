extends SceneTree
## HGSS's own land, top-down (the reference beside our region's top-downs): reads tools/kit/hgss_render.py's cells.json.
## godot --path game -s ../tools/kit/hgss_top.gd -- <cells.json> <out.png> <cx> <cz> <size m> [<out2.png> <cx> <cz> <size> ...]
var fr := 0
var cam: Camera3D
var shots := []

func _initialize() -> void:
	var a := OS.get_cmdline_user_args()
	var cells: Array = JSON.parse_string(FileAccess.get_file_as_string(a[0]))
	var i := 1
	while i + 3 < a.size():
		shots.append([a[i], float(a[i + 1]), float(a[i + 2]), float(a[i + 3])])
		i += 4
	root.size = Vector2i(1024, 1024)
	var env := WorldEnvironment.new()
	env.environment = Environment.new()
	env.environment.background_mode = Environment.BG_COLOR
	env.environment.background_color = Color(0, 0, 0)
	env.environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.environment.ambient_light_color = Color(1, 1, 1)
	root.add_child(env)
	for c in cells:
		var doc := GLTFDocument.new()
		var st := GLTFState.new()
		if doc.append_from_file(c.glb, st) != OK:
			continue
		var n: Node3D = doc.generate_scene(st)
		n.scale = Vector3.ONE / 16.0
		n.position = Vector3(c.x, c.y, c.z)
		root.add_child(n)
	cam = Camera3D.new()
	cam.projection = Camera3D.PROJECTION_ORTHOGONAL
	cam.far = 500.0
	root.add_child(cam)
	cam.current = true

func _process(_dt) -> bool:
	fr += 1
	if shots.is_empty():
		quit()
		return false
	if fr < 3:
		root.size = Vector2i(1024, 1024)
		return false
	var s = shots[0]
	cam.keep_aspect = Camera3D.KEEP_WIDTH
	cam.size = s[3]
	cam.global_position = Vector3(s[1], 200.0, s[2] + 0.001)
	cam.look_at(Vector3(s[1], 0, s[2]), Vector3(0, 0, -1))
	if fr % 4 == 0:
		root.get_viewport().get_texture().get_image().save_png(s[0])
		shots.pop_front()
	return false
