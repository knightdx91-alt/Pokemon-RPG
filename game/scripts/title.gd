extends Control
## Pokémon Platinum's title screen, rebuilt from src/applications/title_screen.c.
## ONE screen, like everything else (GAME_PLAN.md, "ONE SCREEN"). Owner's pick (30 Nov 2026): the opening
## plays Platinum's BOTTOM screen full screen (the Distortion World portal, Giratina's face, then Giratina
## flying in), and at the moment the DS fades the top screen in from white, the one screen switches to the
## logo screen. A, Start or a tap skips the opening, as A / Start / Select do in TitleScreen_ShouldSkipIntro.
##
## Opening timeline (TitleScreen_ShowIntro), frames at 60 a second:
##   0-45    fade in from black (15 steps x 3), portal + face, intro camera
##   45-312  wait 267 frames (the portal animation)
##   312-352 two white flashes, 10 frames up + 10 down each
##   352-362 fade to white (5 steps x 2)
##   362-410 white fades away (16 x 3) over an empty screen; Giratina's animation starts
##   410-420 black, 10 frames
##   420-468 Giratina fades in from black (48 x 1) over the bottom border; title camera moves in 420-480
##   480     the logo screen appears, fading in from white (16 x 3); 90 frames later the title is live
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

var intro: IntroView
var _showing_logo := false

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
	mouse_filter = Control.MOUSE_FILTER_IGNORE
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
	intro = IntroView.new()
	add_child(intro)
	bottom.add_layer("intro", intro.get_texture()).visible = false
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
	# ONE screen, as large as fits, keeping the DS's 4:3 shape: the bottom screen during the opening,
	# the logo screen from the white flash on.
	var vs := get_viewport_rect().size
	var sc := minf(vs.x / 256.0, vs.y / 192.0)
	var origin := ((vs - Vector2(256.0, 192.0) * sc) / 2.0).floor()
	for scr in [top, bottom]:
		scr.scale = Vector2(sc, sc)
		scr.position = origin
	top.visible = _showing_logo
	bottom.visible = not _showing_logo
	var h := 192.0 * sc
	_fill_top.position = Vector2(0, 0)
	_fill_top.size = Vector2(vs.x, origin.y + 1)
	_fill_bottom.position = Vector2(0, origin.y + h - 1)
	_fill_bottom.size = Vector2(vs.x, vs.y - (origin.y + h) + 1)
	# the edge-colour fill belongs to the logo screen; the opening is black around
	_fill_top.visible = _showing_logo and origin.y > 0
	_fill_bottom.visible = _showing_logo and origin.y > 0

func _show_logo(on: bool) -> void:
	_showing_logo = on
	_layout()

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
	_show_logo(false)
	intro.restart()
	bottom.layer("intro").visible = true
	bottom.layer("giratina").visible = false
	bottom.layer("bg3").visible = false
	bottom.layer("bg1").visible = false
	giratina.playing = false
	giratina.anim_frame = 0
	_brightness(Color.BLACK, 16)

func _physics_process(_d: float) -> void:
	match _phase:
		Phase.INTRO: _intro_step()
		Phase.LIVE: _live_step()
		Phase.EXIT: _exit_step()

func _intro_step() -> void:
	var f := _frame
	if f < 362:
		intro.step()
	if f <= 45:
		_brightness(Color.BLACK, 16.0 - 16.0 * f / 45.0)
	elif f >= 312 and f < 352:
		var k := (f - 312) % 20
		_brightness(Color.WHITE, (k if k < 10 else 20 - k) * 1.6)
	elif f >= 352 and f < 362:
		_brightness(Color.WHITE, (f - 352 + 1) * 1.6)
	elif f == 362:
		bottom.layer("intro").visible = false   # introShown = FALSE: nothing is drawn
		giratina.playing = true                 # GIRATINA_ANIM_STATE_PLAY
	if f >= 362 and f < 410:
		_brightness(Color.WHITE, 16.0 - 16.0 * (f - 362) / 48.0)
	elif f >= 410 and f < 420:
		_brightness(Color.BLACK, 16)
	elif f == 420:
		bottom.layer("giratina").visible = true
		bottom.layer("bg3").visible = true
		giratina.start_move_in()
	if f >= 420 and f < 468:
		_brightness(Color.BLACK, 16.0 - 16.0 * (f - 420) / 48.0)
	if f == 480:
		bottom.layer("bg1").visible = true
		top.layer("top").visible = true
		_show_logo(true)
	if f >= 480:
		_brightness(Color.WHITE, 16.0 - 16.0 * minf(f - 480, 48) / 48.0)
	if f >= 480 + 90:
		_go_live(30)
	_frame += 1

## The title is live: inputs ignored for `delay` frames (30 after the opening, 0 after a skip).
func _go_live(delay: int) -> void:
	_phase = Phase.LIVE
	_live_frames = 30 - delay
	_brightness(Color.WHITE, 0)
	bottom.layer("intro").visible = false
	for id in ["giratina", "bg3", "bg1"]:
		bottom.layer(id).visible = true
	giratina.playing = true
	giratina.finish_move_in()
	top.layer("top").visible = true
	_show_logo(true)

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
		# Next: Prof. Rowan's new-game intro (not built yet). Until then, the touch-controls test area.
		get_tree().change_scene_to_file("res://scenes/controls_test.tscn")

func _press() -> void:
	if _phase == Phase.INTRO:
		_go_live(0)  # skip the opening (TitleScreen_ShouldSkipIntro)
		return
	if _phase != Phase.LIVE or _live_frames <= 30:
		return
	_phase = Phase.EXIT
	_exit_frames = 0
	top.layer("press").visible = false
	top.layer("top").visible = false
	top.layer("blur").visible = true
	_set_fill("blur")

## _input, not _unhandled_input: catch the tap before any on-screen picture can swallow it (0.4.0 lost
## taps that way). The update pop-up keeps its own taps.
func _input(e: InputEvent) -> void:
	var upd := get_node_or_null("/root/UpdateUI")
	if upd and upd.get("_shade") and upd._shade.visible:
		return
	if e.is_action_pressed("ds_a") or e.is_action_pressed("ds_start") or e.is_action_pressed("ui_accept"):
		_press()
	elif e is InputEventScreenTouch and e.pressed:
		_press()
	elif e is InputEventMouseButton and e.pressed and not DisplayServer.is_touchscreen_available():
		_press()   # a mouse click on a computer (on a phone the tap's echo click would press twice)
