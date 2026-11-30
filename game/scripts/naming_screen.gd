class_name NamingScreen
extends Control
## Platinum's naming screen (src/applications/naming_screen.c) on ONE screen. On the DS the keyboard was the lower
## (touch) screen and the prompt ("Your name?") a message box on the upper one; here the keyboard is the screen and
## the prompt sits in the name bar above the name. Graphics: tools/compose_naming.py -> assets/naming/.
##
## Layout from the decomp: the letter sheet at BG offset (-11, -80) = screen (11, 80); keys 16 px apart from x 27,
## rows 19 px apart from y 88; page tabs UPPER / lower / Others, BACK and OK as sprites at x 22 + (4, 36, 68, 136,
## 176), y 68 on the SELECT bar (22, 56); the name in 12 px cells from (80, 24) in palette 0 colours 14 / 15; one
## underscore per letter at (80 + 12 i, 39), the next one animated (sequence 44). Tap a key, a tab, BACK (delete) or
## OK. Owner, 30 Nov 2026: the phone's own keyboard (whichever one is enabled) does the typing, and the game's letter
## keyboard is NOT shown (redundant): only the name bar and an OK button. Enter = OK; tapping the name bar brings the
## keyboard back. With a controller (no phone keyboard to type on) Platinum's letter keyboard appears instead. Characters Platinum's font has no
## glyph for are left out. Keys / pad: arrows move the red cursor (sequence 39, at (26 + 16 x, 91 + 19 (y - 1))), A types, B deletes.

signal finished(text: String)

const SHEET_POS := Vector2i(11, 80)
const KEY_ORIGIN := Vector2i(27, 88)
const NAME_POS := Vector2i(80, 24)

var max_chars := 7
var prompt := "Your name?"
var icon_seq := 48
var text := ""

var _layout: Dictionary
var _sprites: Dictionary
var _tex := {}
var _page := 0
var _cursor := Vector2i(0, 1)   # x 0..12, y 1..5 = keyboard rows (0 = tab / button row)
var _cursor_shown := false
var _frame := 0
var _name_img: Image
var _name_tex: ImageTexture
var _pressed := {}               # seq -> frames left showing the pressed look
var _active := false
var _page_slide := 0.0
var _edit: LineEdit           # invisible: only there to receive the system keyboard

func _init() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	size = Vector2(256, 192)
	visible = false

func _ready() -> void:
	_layout = JSON.parse_string(FileAccess.get_file_as_string("res://assets/naming/layout.json"))
	_sprites = JSON.parse_string(FileAccess.get_file_as_string("res://assets/naming/sprites.json"))
	_tex.bg = load("res://assets/naming/bg.png")
	for i in 3:
		_tex["page_%d" % i] = load("res://assets/naming/page_%d.png" % i)
	_edit = LineEdit.new()
	_edit.modulate.a = 0.0
	_edit.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_edit.size = Vector2(4, 4)
	_edit.position = Vector2(80, 24)
	_edit.virtual_keyboard_enabled = true
	_edit.context_menu_enabled = false
	_edit.text_changed.connect(_on_edit_changed)
	_edit.text_submitted.connect(func(_t): _ok())
	add_child(_edit)
	_name_img = Image.create(256, 32, false, Image.FORMAT_RGBA8)
	_name_tex = ImageTexture.create_from_image(_name_img)

func _sprite(seq: int, frame := 0) -> Array:
	var f: Array = _sprites[str(seq)][frame % _sprites[str(seq)].size()]
	var key := "s_" + String(f[0])
	if not _tex.has(key):
		_tex[key] = load("res://assets/naming/sprites/" + String(f[0]))
	return [_tex[key], Vector2(f[1], f[2])]

func _draw_sprite(seq: int, x: float, y: float, frame := 0) -> void:
	var s := _sprite(seq, frame)
	draw_texture(s[0], Vector2(x, y) - s[1])

## Show the screen; the name arrives through `finished` (then call close()).
func start(prompt_text: String, icon: int, max_len := 7, initial := "") -> void:
	prompt = prompt_text
	icon_seq = icon
	max_chars = max_len
	text = initial.left(max_len)
	_page = 0
	_cursor = Vector2i(0, 1)
	_cursor_shown = false
	_redraw_name()
	_active = true
	visible = true
	queue_redraw()
	_show_keyboard()

func close() -> void:
	_active = false
	visible = false
	_edit.release_focus()
	DisplayServer.virtual_keyboard_hide()

func _show_keyboard() -> void:
	_edit.max_length = max_chars
	_edit.text = text
	_edit.caret_column = text.length()
	_edit.grab_focus()
	if DisplayServer.has_feature(DisplayServer.FEATURE_VIRTUAL_KEYBOARD):
		DisplayServer.virtual_keyboard_show(text, Rect2(), DisplayServer.KEYBOARD_TYPE_DEFAULT, max_chars)

## The system keyboard typed: keep the characters Platinum's font can draw, up to max_chars.
func _on_edit_changed(t: String) -> void:
	var clean := ""
	t = t.replace("'", "’").replace("`", "‘")
	for ch in t:
		if ch == " " or DsFont.has_glyph(ch):
			clean += ch
	clean = clean.left(max_chars)
	if clean != _edit.text:
		_edit.text = clean
		_edit.caret_column = clean.length()
	if clean != text:
		text = clean
		_redraw_name()

func _sync_edit() -> void:
	if _edit and _edit.text != text:
		_edit.text = text
		_edit.caret_column = text.length()

func _redraw_name() -> void:
	_name_img.fill(Color(0, 0, 0, 0))
	var fg := DsFont.c8(_layout.name_fg)
	var sh := DsFont.c8(_layout.name_shadow)
	DsFont.draw(_name_img, prompt, NAME_POS.x - 24, 0)
	for i in text.length():
		var ch := text[i]
		var w := DsFont.width(ch)
		DsFont.draw(_name_img, ch, NAME_POS.x + i * 12 + (12 - w) / 2, 16, fg, sh)
	_name_tex.update(_name_img)

func _physics_process(_d: float) -> void:
	if not _active:
		return
	_frame += 1
	for k in _pressed.keys():
		_pressed[k] -= 1
		if _pressed[k] <= 0:
			_pressed.erase(k)
	if _page_slide > 0.0:
		_page_slide = maxf(0.0, _page_slide - 0.125)
	_keys()
	queue_redraw()

## Platinum's letter keyboard only when playing with a controller.
func game_keys() -> bool:
	return InputMode.scheme == InputMode.PAD

func _draw() -> void:
	if not _active:
		return
	draw_texture(_tex.bg, Vector2.ZERO)
	if not game_keys():
		_draw_sprite(26 if _pressed.has(25) else 25, 198, 68)
		_draw_name_bar()
		return
	var sx := SHEET_POS.x + int(_page_slide * 240.0)
	draw_texture(_tex["page_%d" % _page], Vector2(sx, SHEET_POS.y))
	_draw_sprite(37, 22, 56)
	var bright := [0, 5, 10]
	var dull := [3, 8, 13]
	var tab_x := [26, 58, 90]
	for i in 3:
		_draw_sprite(bright[i] if i == _page else dull[i], tab_x[i], 68)
	_draw_sprite(24 if _pressed.has(23) else 23, 158, 68)
	_draw_sprite(26 if _pressed.has(25) else 25, 198, 68)
	_draw_name_bar()
	if _cursor_shown:
		if _cursor.y == 0:
			var hx := [25, 57, 89, 89, 122, 158, 198]
			var b := _home_button(_cursor.x)
			_draw_sprite(40 if b < 3 else 41, hx[b] if b < 3 else (158 if b == 5 else 198), 68, (_frame / 8) % 2)
		else:
			_draw_sprite(39, 26 + _cursor.x * 16, 91 + (_cursor.y - 1) * 19, (_frame / 8) % 4)

func _draw_name_bar() -> void:
	_draw_sprite(icon_seq, 24, 8)
	for i in max_chars:
		if i == text.length():
			_draw_sprite(44, 80 + i * 12, 39, (_frame / 4) % 4)
		else:
			_draw_sprite(43, 80 + i * 12, 39)
	draw_texture(_name_tex, Vector2(0, 8))

## sHomeRowAll: columns 0-1 UPPER, 2-3 lower, 4-5 Others, 6-7 nothing, 8-10 BACK, 11-12 OK.
func _home_button(x: int) -> int:
	if x <= 1: return 0
	if x <= 3: return 1
	if x <= 5: return 2
	if x <= 10: return 5
	return 6

func _row_chars(r: int) -> String:
	return String(_layout.pages[str(_page)][r])

func _type(ch: String) -> void:
	if ch == "" or ch == " " and text.length() == 0:
		return
	if text.length() >= max_chars:
		return
	text += ch
	_redraw_name()
	_sync_edit()

func _back() -> void:
	_pressed[23] = 8
	if text.length() > 0:
		text = text.left(text.length() - 1)
		_redraw_name()
		_sync_edit()

func _ok() -> void:
	_pressed[25] = 8
	var t := text.strip_edges()
	if t == "":
		return
	finished.emit(t)

func _set_page(p: int) -> void:
	if p != _page:
		_page = p
		_page_slide = 1.0

func _press_home(b: int) -> void:
	match b:
		0, 1, 2: _set_page(b)
		5: _back()
		6: _ok()

func _keys() -> void:
	if not game_keys():
		return
	var moved := Vector2i.ZERO
	if Input.is_action_just_pressed("ui_left"): moved.x = -1
	elif Input.is_action_just_pressed("ui_right"): moved.x = 1
	elif Input.is_action_just_pressed("ui_up"): moved.y = -1
	elif Input.is_action_just_pressed("ui_down"): moved.y = 1
	if moved != Vector2i.ZERO:
		if _cursor_shown:
			_cursor = Vector2i(wrapi(_cursor.x + moved.x, 0, 13), wrapi(_cursor.y + moved.y, 0, 6))
		_cursor_shown = true
	if Input.is_action_just_pressed("ui_accept") or (InputMap.has_action("ds_a") and Input.is_action_just_pressed("ds_a")):
		_cursor_shown = true
		if _cursor.y == 0:
			_press_home(_home_button(_cursor.x))
		else:
			_type(_row_chars(_cursor.y - 1)[_cursor.x])
	elif Input.is_action_just_pressed("ui_cancel"):
		_back()

## A tap (DS pixels): a key, a tab, BACK or OK. The cursor stays hidden while playing by touch.
func tap(p: Vector2) -> bool:
	if not _active:
		return false
	_cursor_shown = false
	if p.y < 56:                  # the name bar: bring the phone's keyboard back
		_show_keyboard()
		return true
	if not game_keys():
		if p.y >= 60 and p.y < 78 and p.x >= 180 and p.x < 220:
			_ok()
		return true
	if p.y >= 60 and p.y < 78:
		if p.x >= 10 and p.x < 106:
			_set_page(clampi(int((p.x - 10) / 32), 0, 2))
			return true
		if p.x >= 138 and p.x < 178:
			_back()
			return true
		if p.x >= 180 and p.x < 220:
			_ok()
			return true
		return true
	var kx := int(floor((p.x - KEY_ORIGIN.x) / 16.0))
	var ky := int(floor((p.y - KEY_ORIGIN.y) / 19.0))
	if kx >= 0 and kx < 13 and ky >= 0 and ky < 5:
		_type(_row_chars(ky)[kx])
	return true
