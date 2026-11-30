extends Control
## Pokémon Platinum's title screen, rebuilt from src/applications/title_screen.c.
## The title (like cutscenes) shows BOTH DS screens stacked, the logo above and Giratina below, because
## they were drawn as one picture; gameplay uses one screen (GAME_PLAN.md, "ONE SCREEN").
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
	# (the 3D Giratina goes here, between BG3 and BG1)
	bottom.add_layer("bg1", load("res://assets/title/title_bottom_bg1.png"))
	add_child(bottom)
	get_viewport().size_changed.connect(_layout)
	_layout()
	_start_intro()

func _layout() -> void:
	# Fill the screen (owner, 30 Nov 2026: no black bars). Two arrangements, whichever covers more of the
	# display: both screens stacked (tall screens: the folded Fold, the unfolded Fold held upright), or the
	# top screen alone (wide screens: the unfolded Fold held sideways, landscape phones), like Brilliant
	# Diamond's single screen. The DS aspect ratio is kept, so a sliver of black can remain on one axis.
	var vs := get_viewport_rect().size
	var s_stack := minf(vs.x / 256.0, vs.y / 384.0)
	var s_single := minf(vs.x / 256.0, vs.y / 192.0)
	var stacked := (256.0 * s_stack) * (384.0 * s_stack) >= (256.0 * s_single) * (192.0 * s_single)
	var sc := s_stack if stacked else s_single
	var size := Vector2(256.0, 384.0 if stacked else 192.0) * sc
	var origin := ((vs - size) / 2.0).floor()
	top.scale = Vector2(sc, sc)
	bottom.scale = Vector2(sc, sc)
	top.position = origin
	bottom.position = origin + Vector2(0, 192.0 * sc)
	bottom.visible = stacked

func _start_intro() -> void:
	_phase = Phase.INTRO
	_frame = 0
	top.layer("press").visible = false
	top.layer("blur").visible = false
	top.layer("top").visible = false
	top.set_brightness(Color.WHITE, 16)
	bottom.set_brightness(Color.BLACK, 16)

func _physics_process(_d: float) -> void:
	match _phase:
		Phase.INTRO: _intro_step()
		Phase.LIVE: _live_step()
		Phase.EXIT: _exit_step()

func _intro_step() -> void:
	_frame += 1
	# bottom: StartScreenFade(MAIN, in, black, 48 steps, 1 frame)
	bottom.set_brightness(Color.BLACK, 16.0 - 16.0 * minf(_frame, 48) / 48.0)
	if _frame == 60:  # title camera has moved in: logo + top border appear, top fades in from white
		top.layer("top").visible = true
	if _frame >= 60:
		var t := minf(_frame - 60, 48) / 48.0  # 16 steps x 3 frames
		top.set_brightness(Color.WHITE, 16.0 - 16.0 * t)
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
		top.set_brightness(Color.WHITE, lv)
		bottom.set_brightness(Color.WHITE, lv)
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

func _unhandled_input(e: InputEvent) -> void:
	if e.is_action_pressed("ds_a") or e.is_action_pressed("ds_start") or e.is_action_pressed("ui_accept"):
		_press()
	elif (e is InputEventScreenTouch and e.pressed) or (e is InputEventMouseButton and e.pressed):
		_press()
