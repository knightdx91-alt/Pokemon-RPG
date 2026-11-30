extends Control
## Pokémon Platinum's title screen, rebuilt from src/applications/title_screen.c.
## ONE screen, like everything else (GAME_PLAN.md, "ONE SCREEN"): only Platinum's top screen (the logo)
## is shown. The bottom screen (Giratina, "Developed by GAME FREAK inc.") is built but never displayed.
##
## Graphics: exact layers from tools/compose_title.py (game/assets/title/).
## Timing (frames at 60 per second), from the decomp:
##   - the end of the intro: bottom screen fades in from black over 48 frames while the title camera
##     moves in for 60 frames; then the top screen fades in from white (16 steps x 3 frames) and 90
##     frames pass before the title is live (INTRO_STATE_FADE_MAIN_FROM_BLACK .. WAIT_FOR_DELAY_AND_FADE);
##   - input is ignored for the first 30 frames (TITLE_SCREEN_INPUT_DISABLE_FRAMES);
##   - PRESS START blinks 16 frames on, 16 off (MAIN_STATE_BLINK_TEXT);
##   - after 900 frames untouched the opening replays (TITLE_SCREEN_REPLAY_OPENING_FRAMES);
##   - Start / A / a tap: the blur effect, then 10 frames later both screens fade to white
##     (6 steps x 1 frame) and the next screen starts.
## NOT YET: the 3D Giratina (bottom screen, between the border and the copyright line), the portal
## intro before this, and the next screen (Prof. Rowan's intro): until then Start fades back in here.

enum Phase { INTRO, LIVE, EXIT }

var top: DsScreen
var bottom: DsScreen
var giratina: GiratinaView
var _fill_top: TextureRect
var _fill_bottom: TextureRect
var _fade: ColorRect
var _edges: Dictionary = {}
var _phase := Phase.INTRO
var _frame := 0
var _live_frames := 0
var _exit_frames := 0

static func _ensure_actions() -> void:
	# DS buttons: A = X key / gamepad bottom-right face (Godot's B position is index 1), Start = Enter / Start.
	var map := {
		"ds_a": [_key(KEY_X), _pad(JOY_BUTTON_A), _pad(JOY_BUTTON_B)],
		"ds_start": [_key(KEY_ENTER), _pad(JOY_BUTTON_START)],
	}
	for a in map:
		if not InputMap.has_action(a):
			InputMap.add_action(a)
			for ev in map[a]:
				InputMap.action_add_event(a, ev)

static func _key(k: Key) -> InputEventKey:
	var e := InputEventKey.new()
	e.physical_keycode = k
	return e

static func _pad(b: JoyButton) -> InputEventJoypadButton:
	var e := InputEventJoypadButton.new()
	e.button_index = b
	return e

func _ready() -> void:
	_ensure_actions()
	var bg := ColorRect.new()
	bg.color = Color.BLACK
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(bg)
	top = DsScreen.new()
	top.add_layer("top", load("res://assets/title/title_top.png"))
	top.add_layer("blur", load("res://assets/title/title_top_blur.png")).visible = false
	top.add_layer("press", load("res://assets/title/title_press_start.png")).visible = false
	add_child(top)
	bottom = DsScreen.new()
	bottom.add_layer("bg3", load("res://assets/title/title_bottom_bg3.png"))
	giratina = GiratinaView.new()
	add_child(giratina)
	bottom.add_layer("giratina", giratina.get_texture())  # 3D, BG0 priority 1: between BG3 and BG1
	bottom.add_layer("bg1", load("res://assets/title/title_bottom_bg1.png"))
	add_child(bottom)
	# Space around the 4:3 screen (owner's pick, 30 Nov 2026): the screen's own edge colour, carried out
	# to the display's edges and darkening a little with distance. Outside the DS picture, never over it.
	_fill_top = TextureRect.new()
	_fill_bottom = TextureRect.new()
	for f in [_fill_top, _fill_bottom]:
		f.stretch_mode = TextureRect.STRETCH_SCALE
		f.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		f.mouse_filter = Control.MOUSE_FILTER_IGNORE
		add_child(f)
	for id in ["top", "blur"]:
		_edges[id] = _edge_colours(top.layer(id).texture)
	_set_fill("top")
	# Brightness fades apply to the whole display (fill included), not just the DS picture.
	_fade = ColorRect.new()
	_fade.set_anchors_preset(Control.PRESET_FULL_RECT)
	_fade.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_fade)
	get_viewport().size_changed.connect(_layout)
	_layout()
	_start_intro()

func _layout() -> void:
	# ONE screen, always (owner, 30 Nov 2026): the title shows only Platinum's top screen (the logo),
	# scaled as large as fits, keeping the DS's 4:3 shape. The bottom screen is never shown.
	var vs := get_viewport_rect().size
	var sc := minf(vs.x / 256.0, vs.y / 192.0)
	top.scale = Vector2(sc, sc)
	top.position = ((vs - Vector2(256.0, 192.0) * sc) / 2.0).floor()
	bottom.visible = false
	var h := 192.0 * sc
	_fill_top.position = Vector2(0, 0)
	_fill_top.size = Vector2(vs.x, top.position.y + 1)
	_fill_bottom.position = Vector2(0, top.position.y + h - 1)
	_fill_bottom.size = Vector2(vs.x, vs.y - (top.position.y + h) + 1)
	# sideways the screen fills the height; any thin side gaps take the same colour
	_fill_top.visible = top.position.y > 0
	_fill_bottom.visible = top.position.y > 0

## Average colour of the screen's first and last pixel rows.
func _edge_colours(tex: Texture2D) -> Array:
	var img := tex.get_image()
	var out := []
	for y in [0, img.get_height() - 1]:
		var c := Color(0, 0, 0)
		for x in img.get_width():
			c += img.get_pixel(x, y)
		out.append(c / float(img.get_width()))
	return out

func _set_fill(id: String) -> void:
	var e: Array = _edges[id]
	_fill_top.texture = _gradient(e[0].darkened(0.45), e[0])
	_fill_bottom.texture = _gradient(e[1], e[1].darkened(0.45))

func _gradient(from: Color, to: Color) -> GradientTexture2D:
	var g := Gradient.new()
	g.set_color(0, from)
	g.set_color(1, to)
	var t := GradientTexture2D.new()
	t.gradient = g
	t.fill_from = Vector2(0, 0)
	t.fill_to = Vector2(0, 1)
	t.width = 4
	t.height = 64
	return t

func _brightness(color: Color, level: float) -> void:
	var steps := clampf(roundf(level), 0.0, 16.0)
	_fade.color = Color(color.r, color.g, color.b, steps / 16.0)

func _start_intro() -> void:
	_phase = Phase.INTRO
	_frame = 0
	top.layer("press").visible = false
	top.layer("blur").visible = false
	top.layer("top").visible = false
	_set_fill("top")
	_brightness(Color.BLACK, 16)

func _physics_process(_d: float) -> void:
	match _phase:
		Phase.INTRO: _intro_step()
		Phase.LIVE: _live_step()
		Phase.EXIT: _exit_step()

func _intro_step() -> void:
	_frame += 1
	# (Giratina's screen fades in from black over frames 0-48 and is not shown on the one screen.)
	if _frame == 60:  # title camera has moved in: logo + top border appear, top fades in from white
		top.layer("top").visible = true
	if _frame >= 60:
		var t := minf(_frame - 60, 48) / 48.0  # 16 steps x 3 frames
		_brightness(Color.WHITE, 16.0 - 16.0 * t)
	if _frame >= 60 + 90 and _frame >= 60 + 48:
		_phase = Phase.LIVE
		_live_frames = 0

func _live_step() -> void:
	_live_frames += 1
	if _live_frames > 30:  # inputs enabled: blink 16 on / 16 off
		var c := (_live_frames - 31) % 32
		top.layer("press").visible = c < 16
	if _live_frames > 900:
		_start_intro()

func _exit_step() -> void:
	_exit_frames += 1
	if _exit_frames >= 10:
		var lv := minf(_exit_frames - 10 + 1, 6) / 6.0 * 16.0
		_brightness(Color.WHITE, lv)
	if _exit_frames >= 10 + 6 + 30:
		# Next: Prof. Rowan's new-game intro (not built yet). Back to the title for now.
		_start_intro()

func _press() -> void:
	if _phase != Phase.LIVE or _live_frames <= 30:
		return
	_phase = Phase.EXIT
	_exit_frames = 0
	top.layer("press").visible = false
	top.layer("top").visible = false
	top.layer("blur").visible = true
	_set_fill("blur")

func _unhandled_input(e: InputEvent) -> void:
	if e.is_action_pressed("ds_a") or e.is_action_pressed("ds_start") or e.is_action_pressed("ui_accept"):
		_press()
	elif (e is InputEventScreenTouch and e.pressed) or (e is InputEventMouseButton and e.pressed):
		_press()
