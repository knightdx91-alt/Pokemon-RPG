class_name MessageBox
extends Control
## Platinum's message box and text printer (src/render_text.c, render_window.c), drawn from the decomp's own
## tiles and font (tools/compose_msgbox.py -> assets/msgbox/). Coordinates are DS pixels of the box's strip
## (the bottom 48 rows of a 256x192 screen); set `scale` to size it.
##
## Text uses Platinum's control characters as the decomp's text files write them (tools/msgenc/charmap.txt):
## "\n" = new line (CHAR_CR), "\r" = wait with the ▼ arrow, then clear (CHAR_CONTROL_CLEAR, 0x25BC),
## "\f" = wait, then scroll up one line, 4 px a frame (CHAR_CONTROL_SCROLL, 0x25BD).
## Timing as RenderText / Text_AddPrinterWithParams: the delay counter is renderDelay - 1, so one character
## every `speed` frames (TEXT_SPEED_NORMAL = 4 -> 4 frames; FAST = 1 -> every frame). A new tap / A / B while
## printing prints the next character at once and turns on speedUp; while the finger / button is HELD after
## that, one character a frame. A tap while the arrow shows continues.
## Not yet: colour-change codes, the {STRVAR} placeholders (filled by the caller before `say`), sound.

signal finished          # the last character is printed (and, with wait_at_end, the player tapped)

const SPEED_SLOW := 8
const SPEED_NORMAL := 4
const SPEED_FAST := 1
const WIN_X := 16        # window at tile (2, 19) -> strip coordinates (y relative to row 144)
const WIN_Y := 8
const WIN_W := 216
const WIN_H := 32
const ARROW_X := 240
const ARROW_Y := 24
const ARROW_SEQ := [0, 1, 2, 1]

var speed := SPEED_NORMAL
var wait_at_end := true
var instant := false          # TEXT_SPEED_INSTANT (signposts): everything up to the next wait appears at once

# the style: Platinum's message box by default; signposts swap the frame, window and colours (set_style)
var _win_x := WIN_X
var _win_w := WIN_W
var _fill := Color.WHITE
var _picture: Texture2D = null
var _picture_pos := Vector2.ZERO
var _font_base: Image

var _frame_tex: Texture2D
var _arrows: Array[Texture2D] = []
var _font: Image
var _widths: Array = []
var _codes: Dictionary = {}
var _win: Image
var _win_tex: ImageTexture
var _text: PackedStringArray = []
var _pos := 0
var _x := 0
var _y := 0
var _delay := 0
var _sped := false        # substruct->speedUp
var _held := false        # finger / A / B down
var _state := "idle"       # idle | print | wait_scroll | wait_clear | scroll | wait_end | done
var _scroll_left := 0
var _arrow_idx := 0
var _arrow_delay := 0
var _arrow_on := false

func _init() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	custom_minimum_size = Vector2(256, 48)
	size = Vector2(256, 48)
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	visible = false

func _ready() -> void:
	_frame_tex = load("res://assets/msgbox/msgbox_frame.png")
	for i in 3:
		_arrows.append(load("res://assets/msgbox/arrow_%d.png" % i))
	_font_base = (load("res://assets/msgbox/font_message.png") as Texture2D).get_image()
	_font_base.convert(Image.FORMAT_RGBA8)
	_font = _font_base
	var j: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://assets/msgbox/font_message.json"))
	_widths = j.widths
	_codes = j.codes
	_win = Image.create(WIN_W, WIN_H, false, Image.FORMAT_RGBA8)
	_win.fill(Color.WHITE)
	_win_tex = ImageTexture.create_from_image(_win)

## Signpost style (tools/compose_signs.py): frame image (256x192), window x / width in pixels, fill and text colours,
## an optional picture (map signs) drawn at `pic_pos` (DS pixels of the strip). Empty frame = back to the message box.
func set_style(frame: String = "", win_x := WIN_X, win_w := WIN_W, fill := Color.WHITE, fg := Color8(82, 82, 90),
		shadow := Color8(164, 164, 172), picture: Texture2D = null, pic_pos := Vector2.ZERO) -> void:
	if not is_node_ready():
		await ready
	_frame_tex = load(frame if frame != "" else "res://assets/msgbox/msgbox_frame.png")
	_win_x = win_x
	_win_w = win_w
	_fill = fill
	_picture = picture
	_picture_pos = pic_pos
	_win = Image.create(_win_w, WIN_H, false, Image.FORMAT_RGBA8)
	_win.fill(_fill)
	_win_tex = ImageTexture.create_from_image(_win)
	if frame == "":
		_font = _font_base
	else:
		# recolour the glyphs: the font image carries the message box's fg / shadow colours
		_font = _font_base.duplicate()
		var f0 := Color8(82, 82, 90)
		for y in _font.get_height():
			for x in _font.get_width():
				var c := _font.get_pixel(x, y)
				if c.a > 0.5:
					_font.set_pixel(x, y, fg if c.is_equal_approx(f0) else shadow)
	queue_redraw()

## Show the box and print `text` (Platinum control characters allowed).
func say(text: String) -> void:
	_text = []
	for c in text:
		_text.append(c)
	_pos = 0
	_clear_window()
	_delay = 0
	_sped = false
	_arrow_on = false
	_state = "print"
	visible = true
	queue_redraw()

func close() -> void:
	visible = false
	_state = "idle"

func is_busy() -> bool:
	return visible and _state != "idle"

## The width in pixels Platinum's font gives `text` (one line).
func text_width(text: String) -> int:
	var w := 0
	for c in text:
		var code := int(_codes.get(c, 0))
		if code > 0 and code - 1 < _widths.size():
			w += int(_widths[code - 1])
	return w

func _clear_window() -> void:
	_win.fill(_fill)
	_x = 0
	_y = 0
	_win_tex.update(_win)

func _physics_process(_d: float) -> void:
	match _state:
		"print":
			_print_step()
			while instant and _state == "print":
				_print_step()
		"wait_scroll", "wait_clear", "wait_end":
			_arrow_step()
		"scroll":
			var n := mini(4, _scroll_left)
			var shifted := Image.create(_win_w, WIN_H, false, Image.FORMAT_RGBA8)
			shifted.fill(_fill)
			shifted.blit_rect(_win, Rect2i(0, n, _win_w, WIN_H - n), Vector2i.ZERO)
			_win = shifted
			_win_tex.update(_win)
			_scroll_left -= n
			if _scroll_left <= 0:
				_state = "print"
			queue_redraw()

func _print_step() -> void:
	if _sped and (_held or Input.is_action_pressed("ui_accept")):
		_delay = 0
	if instant:
		_delay = 0
	if _delay > 0 and speed > 1:
		_delay -= 1
		return
	if _pos >= _text.size():
		if wait_at_end:
			_start_arrow("wait_end")
		else:
			_state = "done"
			finished.emit()
		return
	_delay = speed - 1
	var c := _text[_pos]
	_pos += 1
	match c:
		"\n":
			_x = 0
			_y += 16
		"\r":
			_start_arrow("wait_clear")
		"\f":
			_start_arrow("wait_scroll")
		_:
			_glyph(c)

func _glyph(c: String) -> void:
	var code := int(_codes.get(c, 0))
	if code <= 0 or code - 1 >= _widths.size():
		return
	var g := code - 1
	var w := int(_widths[g])
	var src := Rect2i((g % 16) * 16, (g / 16) * 16, w, 16)
	_win.blend_rect(_font, src, Vector2i(_x, _y))
	_x += w
	_win_tex.update(_win)
	queue_redraw()

func _start_arrow(state: String) -> void:
	_state = state
	_arrow_idx = 0
	_arrow_delay = 0
	_arrow_on = true

func _arrow_step() -> void:
	if _arrow_delay > 0:
		_arrow_delay -= 1
		return
	_arrow_delay = 8
	_arrow_idx = (_arrow_idx + 1) % ARROW_SEQ.size()
	queue_redraw()

## A tap / A / B: speed up while printing, continue at the arrow.
func advance() -> void:
	match _state:
		"print":
			_sped = true
			_delay = 0
		"wait_scroll":
			_arrow_on = false
			_scroll_left = 16
			_x = 0
			_state = "scroll"
		"wait_clear":
			_arrow_on = false
			_clear_window()
			_state = "print"
		"wait_end":
			_arrow_on = false
			_state = "done"
			finished.emit()
	queue_redraw()

func _input(e: InputEvent) -> void:
	if UpdateUI.open:
		return                         # the update pop-up keeps its own taps
	if e is InputEventScreenTouch:
		_held = e.pressed     # track release even after the box finished
	if not visible or _state in ["idle", "done"]:
		return
	var tap: bool = e is InputEventScreenTouch and e.pressed
	var click: bool = e is InputEventMouseButton and e.pressed and not DisplayServer.is_touchscreen_available()
	var btn: bool = e.is_action_pressed("ui_accept") or e.is_action_pressed("ui_cancel") \
		or (e is InputEventJoypadButton and e.pressed and e.button_index in [JOY_BUTTON_A, JOY_BUTTON_B])
	if tap or click or btn:
		advance()
		get_viewport().set_input_as_handled()

func _draw() -> void:
	draw_texture_rect_region(_frame_tex, Rect2(0, 0, 256, 48), Rect2(0, 144, 256, 48))
	draw_texture(_win_tex, Vector2(_win_x, WIN_Y))
	if _picture:
		draw_texture(_picture, _picture_pos)
	if _arrow_on:
		draw_texture(_arrows[ARROW_SEQ[_arrow_idx]], Vector2(ARROW_X, ARROW_Y))
