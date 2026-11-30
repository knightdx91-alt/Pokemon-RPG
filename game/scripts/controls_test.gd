extends Node2D
## A stand-in place to feel the touch controls until the real overworld exists (Start on the title leads
## here for now). Free movement in any direction (owner, 30 Nov 2026), speed by how far the stick is
## pushed: full push walks at Platinum's walking speed (one 16-pixel tile per 16 frames) and past RUN_AT
## runs at double. Walls and people still block by tile. Face the person and "Talk" appears; tapping
## them works too.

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
		if tile == npc and (Vector2(npc * TILE) - pos).length() < TILE * 2.0:
			face = (Vector2(npc * TILE) - pos).normalized()
			_talk()

func _talk() -> void:
	_say("Hi! This is a test of the touch controls. Put a finger anywhere and drag to walk, push far to run.")

var pos := Vector2(7 * TILE, 7 * TILE)   # top-left of the player's 16x16 body, in DS pixels
var face := Vector2(0, -1)

func _physics_process(_d: float) -> void:
	if _talking:
		return
	var v := TouchControls.vector()
	if v.length() > 1.0:
		v = v.normalized()
	if v.length() > 0.15:
		face = v.normalized()
		var speed := (2.0 if TouchControls.running() else 1.0) * clampf((v.length() - 0.15) / 0.7, 0.0, 1.0)
		var step := face * speed
		# slide along walls: try each axis on its own
		for axis in [Vector2(step.x, 0), Vector2(0, step.y)]:
			if not _blocked(pos + axis):
				pos += axis
	player = Vector2i(((pos + Vector2(8, 8)) / TILE).floor())
	facing = Vector2i(int(signf(face.x)), 0) if absf(face.x) > absf(face.y) else Vector2i(0, int(signf(face.y)))
	# context chip: the person within a tile and a half, roughly in front
	var to_npc := Vector2(npc * TILE) - pos
	if to_npc.length() < TILE * 1.5 and to_npc.normalized().dot(face) > 0.5:
		if not TouchControls.has_chip("talk"):
			TouchControls.show_chip("talk", "Talk", _talk)
	else:
		TouchControls.hide_chip("talk")
	queue_redraw()

## The 12x12 body (2 px inset) against the edges and the person's tile.
func _blocked(p: Vector2) -> bool:
	var body := Rect2(p + Vector2(2, 2), Vector2(12, 12))
	if body.position.x < 0 or body.position.y < 0 or body.end.x > W * TILE or body.end.y > H * TILE:
		return true
	return body.intersects(Rect2(Vector2(npc * TILE), Vector2(TILE, TILE)))

func _draw() -> void:
	for y in H:
		for x in W:
			var c := Color(0.47, 0.72, 0.42) if (x + y) % 2 == 0 else Color(0.43, 0.68, 0.39)
			draw_rect(Rect2(x * TILE, y * TILE, TILE, TILE), c)
	draw_rect(Rect2(npc * TILE + Vector2i(2, 2), Vector2(12, 12)), Color(0.85, 0.3, 0.3))
	draw_rect(Rect2(pos + Vector2(2, 2), Vector2(12, 12)), Color(0.2, 0.35, 0.85))
	var eye := pos + Vector2(8, 8) + face * 4.0
	draw_circle(eye, 1.5, Color.WHITE)
