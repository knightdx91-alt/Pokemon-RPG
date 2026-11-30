extends Node2D
## A stand-in place to feel the touch controls until the real overworld exists (Start on the title leads
## here for now). Tile movement like Platinum's: 4 directions, one 16-pixel tile per 16 frames walking and
## per 8 running; a quick nudge only turns. Face the person and "Talk" appears; tapping them works too.

const TILE := 16
const W := 15
const H := 11
const WALK_FRAMES := 16
const RUN_FRAMES := 8

var player := Vector2i(7, 7)
var facing := Vector2i(0, -1)
var npc := Vector2i(7, 3)
var _from := Vector2.ZERO
var _to := Vector2.ZERO
var _t := 0
var _len := 0
var _hold := 0
var _talking := false
var _box: PanelContainer
var _label: Label
var _scale := 4.0

func _ready() -> void:
	TouchControls.enabled = true
	TouchControls.back_pressed.connect(_on_back)
	TouchControls.menu_pressed.connect(func(): _say("The menu comes later. Tap to close."))
	var ui := CanvasLayer.new()
	ui.layer = 40
	add_child(ui)
	_box = PanelContainer.new()
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.97, 0.97, 0.97)
	sb.border_color = Color(0.25, 0.3, 0.4)
	sb.set_border_width_all(4)
	sb.set_corner_radius_all(10)
	sb.set_content_margin_all(18)
	_box.add_theme_stylebox_override("panel", sb)
	_box.visible = false
	_box.mouse_filter = Control.MOUSE_FILTER_IGNORE   # a tap anywhere, the box included, closes it
	ui.add_child(_box)
	_label = Label.new()
	_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_label.add_theme_color_override("font_color", Color(0.2, 0.2, 0.25))
	_box.add_child(_label)
	get_viewport().size_changed.connect(_layout)
	_layout()
	_from = Vector2(player * TILE)
	_to = _from

func _exit_tree() -> void:
	TouchControls.enabled = false

func _layout() -> void:
	var vs := get_viewport_rect().size
	_scale = maxf(1.0, floorf(minf(vs.x / (W * TILE), vs.y / (H * TILE))))
	scale = Vector2(_scale, _scale)
	position = ((vs - Vector2(W * TILE, H * TILE) * _scale) / 2.0).floor()
	_box.size = Vector2(vs.x * 0.9, 0)
	_box.position = Vector2(vs.x * 0.05, vs.y * 0.68)
	_label.add_theme_font_size_override("font_size", int(clampf(vs.y / 32.0, 18, 48)))
	queue_redraw()

func _on_back() -> void:
	if _talking:
		_close()
	else:
		get_tree().change_scene_to_file("res://scenes/title.tscn")

func _say(t: String) -> void:
	_talking = true
	_label.text = t
	_box.visible = true
	TouchControls.clear_chips()

func _close() -> void:
	_talking = false
	_box.visible = false

func _unhandled_input(e: InputEvent) -> void:
	var tap: bool = (e is InputEventScreenTouch and e.pressed) or (e is InputEventMouseButton and e.pressed)
	if _talking and (tap or e.is_action_pressed("ui_accept")):
		_close()
		get_viewport().set_input_as_handled()
		return
	if tap and _len == 0:
		var p: Vector2 = (e.position - position) / _scale
		var tile := Vector2i(floori(p.x / TILE), floori(p.y / TILE))
		if tile == npc and (player - npc).length() <= 1.5:
			facing = npc - player
			_talk()

func _talk() -> void:
	_say("Hi! This is a test of the touch controls. Drag on the left to walk, push far to run.")

func _physics_process(_d: float) -> void:
	if _talking:
		return
	if _len > 0:
		_t += 1
		if _t >= _len:
			_len = 0
			_from = _to
	if _len == 0:
		var v := TouchControls.vector()
		var dir := Vector2i.ZERO
		if v.length() > 0.25:
			dir = Vector2i(int(signf(v.x)), 0) if absf(v.x) > absf(v.y) else Vector2i(0, int(signf(v.y)))
		if dir == Vector2i.ZERO:
			_hold = 0
		elif dir != facing:
			facing = dir      # a quick nudge only turns, as in Platinum
			_hold = 1
		else:
			if _hold == 0 or _hold >= 4:   # already facing that way, or held past the turn
				var nxt := player + dir
				if nxt.x >= 0 and nxt.y >= 0 and nxt.x < W and nxt.y < H and nxt != npc:
					player = nxt
					_from = _to
					_to = Vector2(player * TILE)
					_t = 0
					_len = RUN_FRAMES if TouchControls.running() else WALK_FRAMES
			if _hold > 0:
				_hold += 1
	# context chip
	if _len == 0 and player + facing == npc:
		if not TouchControls.has_chip("talk"):
			TouchControls.show_chip("talk", "Talk", _talk)
	else:
		TouchControls.hide_chip("talk")
	queue_redraw()

func _draw() -> void:
	for y in H:
		for x in W:
			var c := Color(0.47, 0.72, 0.42) if (x + y) % 2 == 0 else Color(0.43, 0.68, 0.39)
			draw_rect(Rect2(x * TILE, y * TILE, TILE, TILE), c)
	draw_rect(Rect2(npc * TILE + Vector2i(2, 2), Vector2(12, 12)), Color(0.85, 0.3, 0.3))
	var pos := _from.lerp(_to, float(_t) / _len) if _len > 0 else _to
	draw_rect(Rect2(pos + Vector2(2, 2), Vector2(12, 12)), Color(0.2, 0.35, 0.85))
	var eye := pos + Vector2(8, 8) + Vector2(facing) * 4.0
	draw_circle(eye, 1.5, Color.WHITE)
