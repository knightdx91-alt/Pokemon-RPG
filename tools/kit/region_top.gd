extends SceneTree
## Our region from straight above (beside tools/kit/hgss_top.gd's HGSS pictures), with the field's own streaming:
## godot --path game -s ../tools/kit/region_top.gd -- <region> <out.png> <cx> <cz> <size m> [<out2.png> <cx> <cz> <size> ...]
## (assets must be in user://pk/v1; nothing is downloaded: PkAssets.offline)
var F
var fr := 0
var t := 0.0
var cam: Camera3D
var shots := []
var region := "johto"
var placed := false

func _initialize() -> void:
	var a := OS.get_cmdline_user_args()
	region = a[0]
	var i := 1
	while i + 3 < a.size():
		shots.append([a[i], float(a[i + 1]), float(a[i + 2]), float(a[i + 3])])
		i += 4

func _process(dt) -> bool:
	fr += 1
	t += dt
	if fr == 2:
		root.size = Vector2i(1024, 1024)
		root.get_node("Save").new_game("Red", "boy", "Trace", 25, false)
		load("res://scripts/pk_assets.gd").offline = true
		load("res://scripts/pk_field.gd").quiet = true
		load("res://scripts/pk_field.gd").start = {"gender": "boy", "map": "world", "region": region}
		F = load("res://scenes/pk_field.tscn").instantiate()
		root.add_child(F)
		return false
	if F == null or not F._ready_done:
		return false
	if shots.is_empty():
		quit()
		return false
	var s = shots[0]
	if cam == null:
		cam = Camera3D.new()
		cam.projection = Camera3D.PROJECTION_ORTHOGONAL
		cam.far = 400.0
		root.add_child(cam)
	if not placed:
		F.pos = Vector3(s[1], F.height_at(s[1], s[2]), s[2])
		F._stream(true)
		placed = true
		t = 0.0
	cam.current = true
	cam.size = s[3]
	cam.global_position = Vector3(s[1], 150.0, s[2] + 0.001)
	cam.look_at(Vector3(s[1], 0, s[2]), Vector3(0, 0, -1))
	if t > 4.0:
		root.get_viewport().get_texture().get_image().save_png(s[0])
		shots.pop_front()
		placed = false
	return false
