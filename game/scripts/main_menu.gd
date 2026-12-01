extends Control
## Pokémon Platinum's main menu (src/main_menu/main_menu.c), on ONE screen like everything else.
##
## Layout, from RenderOptions / RenderContinueOption:
##   - option windows at tile x 3, 26 tiles wide, the first at tile y 1, each next one 2 tiles below the
##     last one's bottom (its frame); CONTINUE is 10 tiles tall (5 lines), NEW GAME 2 (1 line);
##   - frames: standard_system tiles in palette 2 when unfocused, standard_field tiles in palette 3 when
##     focused; colour 6 of palette 3 cycles through sFocusedOptionBorderColors one step a frame;
##   - interiors: colour 15 of text palette 1 (grey 26,26,26) unfocused, of palette 0 (white) focused;
##   - FONT_SYSTEM, TEXT_COLOR(1, 2, 15); CONTINUE's details at x 32, values right-aligned 32 px from the
##     window's right edge, in red (3, 4) for a girl and blue (7, 8) for a boy; POKéDEX only once obtained;
##   - backdrop GX_RGB(12, 12, 31); the screen fades in from black and out to black (6 steps, 1 frame each).
## Platinum's other options (Mystery Gift, Pokémon Ranger, GBA migration, Wii, Nintendo WFC) have no place
## in this game and are left out. Online settings, when the online part exists, will go here as an option.
##
## One-screen port: Platinum goes straight to the intro when there is no save; here the menu shows with
## NEW GAME alone, so the screen is the same with or without a save. NEW GAME over a save shows Platinum's
## warning window (rewritten: this game keeps one save, and there is no erase-save button combo).
##
## Controls: tap an option to pick it; up / down + A on a controller or keyboard; Back (Android back, B,
## Esc) returns to the title, as B does in Platinum.

const SAVE_PATH := "user://save.json"
const WIN_X := 3
const WIN_W := 26
const MARGIN := 32
const FADE_FRAMES := 6

const WARNING := [
	["", false],
	["WARNING!", true],
	["There is already a saved game.", false],
	["This game keeps one save, so if", false],
	["you start a new adventure, saving", false],
	["it will replace the one you have.", false],
	["", false],
	["", false],
	["", false],
	["Tap: Begin adventure", false],
	["Back: Return to the menu", false],
]

var screen: DsScreen
var _img: Image
var _tex: ImageTexture
var _cycle_img: Image
var _cycle_tex: ImageTexture
var _cycle_rect: TextureRect
var _fill: ColorRect
var _fade: ColorRect

var _font: Image
var _widths: Array = []
var _codes: Dictionary = {}
var _colors: Dictionary = {}
var _frame_unf: Image
var _frame_foc: Image
var _frame_cyc: Image

var _save: Dictionary = {}
var _options: Array = []      # [{id, y, h}]
var _focus := 0
var _cycle_i := 0
var _state := "fade_in"        # fade_in | select | warning | fade_out
var _fade_t := 0
var _next := ""

func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_load_assets()
	_load_save()
	_fill = ColorRect.new()
	_fill.set_anchors_preset(Control.PRESET_FULL_RECT)
	_fill.color = _c(_colors.background)
	_fill.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_fill)
	screen = DsScreen.new()
	_img = Image.create(256, 192, false, Image.FORMAT_RGBA8)
	_tex = ImageTexture.create_from_image(_img)
	screen.add_layer("menu", _tex)
	_cycle_img = Image.create(256, 192, false, Image.FORMAT_RGBA8)
	_cycle_tex = ImageTexture.create_from_image(_cycle_img)
	_cycle_rect = screen.add_layer("cycle", _cycle_tex)
	add_child(screen)
	_fade = ColorRect.new()
	_fade.set_anchors_preset(Control.PRESET_FULL_RECT)
	_fade.color = Color.BLACK
	_fade.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_fade)
	_build_options()
	_render()
	get_viewport().size_changed.connect(_layout)
	_layout()

func _layout() -> void:
	var vs := get_viewport_rect().size
	var sc := minf(vs.x / 256.0, vs.y / 192.0)
	screen.scale = Vector2(sc, sc)
	screen.position = ((vs - Vector2(256.0, 192.0) * sc) / 2.0).floor()

# --- assets ---------------------------------------------------------------------------------------------

func _load_assets() -> void:
	var j: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://assets/mainmenu/font_system.json"))
	_widths = j.widths
	_codes = j.codes
	_colors = j.colors
	_font = _img_of("res://assets/mainmenu/font_system.png")
	_frame_unf = _img_of("res://assets/mainmenu/frame_unfocused.png")
	_frame_foc = _img_of("res://assets/mainmenu/frame_focused.png")
	_frame_cyc = _img_of("res://assets/mainmenu/frame_focused_cycle.png")

func _img_of(path: String) -> Image:
	var im := (load(path) as Texture2D).get_image()
	im.decompress()
	im.convert(Image.FORMAT_RGBA8)
	return im

func _c(a: Array) -> Color:
	return Color8(int(a[0]), int(a[1]), int(a[2]))

func _load_save() -> void:
	if not FileAccess.file_exists(SAVE_PATH):
		# no save yet, but the intro has been played (user://intro.json): offer CONTINUE with its name and gender
		if FileAccess.file_exists("user://intro.json"):
			var i = JSON.parse_string(FileAccess.get_file_as_string("user://intro.json"))
			if i is Dictionary:
				_save = {"name": i.get("name", ""), "gender": i.get("gender", "boy"), "play_seconds": 0, "badges": 0}
		return
	var d = JSON.parse_string(FileAccess.get_file_as_string(SAVE_PATH))
	if d is Dictionary:
		_save = d

# --- options --------------------------------------------------------------------------------------------

func _build_options() -> void:
	_options.clear()
	var y := 1
	if not _save.is_empty():
		_options.append({"id": "continue", "y": y, "h": 10})
		y += 12
	_options.append({"id": "new_game", "y": y, "h": 2})
	_focus = 0

func _render() -> void:
	_img.fill(_c(_colors.background))
	_cycle_img.fill(Color(0, 0, 0, 0))
	if _state == "warning":
		_window(2, 1, 28, 22, false, Color8(255, 255, 255))
		var tc: Array = _colors.text
		for i in WARNING.size():
			var line: Array = WARNING[i]
			var col: Array = _colors.text_female if line[1] else tc
			_text(String(line[0]), 2 * 8, 1 * 8 + i * 16, col)
	else:
		for i in _options.size():
			var o: Dictionary = _options[i]
			var foc := i == _focus
			var fill := _c(_colors.focused_fill if foc else _colors.unfocused_fill)
			_window(WIN_X, o.y, WIN_W, o.h, foc, fill)
			var x0: int = WIN_X * 8
			var y0: int = int(o.y) * 8
			var tc: Array = _colors.text
			if o.id == "continue":
				_text("CONTINUE", x0, y0, tc)
				_continue_details(x0, y0)
			else:
				_text("NEW GAME", x0, y0, tc)
	_tex.update(_img)
	_cycle_tex.update(_cycle_img)

func _continue_details(x0: int, y0: int) -> void:
	var col: Array = _colors.text_female if String(_save.get("gender", "boy")) == "girl" else _colors.text_male
	var secs := int(_save.get("play_seconds", 0))
	var hours := mini(secs / 3600, 999)
	var mins := (secs / 60) % 60
	var rows := [
		["PLAYER", String(_save.get("name", ""))],
		["TIME", _pad_num(hours) + ":" + ("%02d" % mins)],
		["BADGES", str(int(_save.get("badges", 0)))],
	]
	if bool(_save.get("pokedex_obtained", false)):
		rows.append(["POKéDEX", _pad_num(int(_save.get("pokedex_seen", 0)))])
	var right := x0 + WIN_W * 8 - MARGIN
	for i in rows.size():
		var y := y0 + (i + 1) * 16
		_text(rows[i][0], x0 + MARGIN, y, col)
		var v: String = rows[i][1]
		_text(v, right - _width(v), y, col)

## SetTemplateNumberCustomFormatting: 3 digits padded with spaces from 10, 2 below 10, none from 100.
func _pad_num(n: int) -> String:
	if n >= 100:
		return str(n)
	if n >= 10:
		return " " + str(n)
	return " " + str(n)

## DrawStandardWindowFrame around a window at tile (x, y), w x h tiles, interior filled with `fill`.
func _window(x: int, y: int, w: int, h: int, focused: bool, fill: Color) -> void:
	_img.fill_rect(Rect2i(x * 8, y * 8, w * 8, h * 8), fill)
	var src := _frame_foc if focused else _frame_unf
	var parts := [[0, x - 1, y - 1, 1, 1], [1, x, y - 1, w, 1], [2, x + w, y - 1, 1, 1],
		[3, x - 1, y, 1, h], [5, x + w, y, 1, h],
		[6, x - 1, y + h, 1, 1], [7, x, y + h, w, 1], [8, x + w, y + h, 1, 1]]
	for p in parts:
		var tr := Rect2i((p[0] % 3) * 8, (p[0] / 3) * 8, 8, 8)
		for ty in p[4]:
			for tx in p[3]:
				var at := Vector2i((p[1] + tx) * 8, (p[2] + ty) * 8)
				_img.blend_rect(src, tr, at)
				if focused:
					_cycle_img.blend_rect(_frame_cyc, tr, at)

func _width(s: String) -> int:
	var w := 0
	for ch in s:
		var code := int(_codes.get(ch, 0))
		if code > 0 and code - 1 < _widths.size():
			w += int(_widths[code - 1])
	return w

## FONT_SYSTEM glyphs: red = letter (fg), green = shadow.
func _text(s: String, x: int, y: int, col: Array) -> void:
	var fg := _c(col[0])
	var sh := _c(col[1])
	var per := int(_font.get_width() / 16)
	for ch in s:
		var code := int(_codes.get(ch, 0))
		if code <= 0 or code - 1 >= _widths.size():
			continue
		var idx := code - 1
		var gx := (idx % per) * 16
		var gy := (idx / per) * 16
		var gw := int(_widths[idx])
		for yy in 16:
			for xx in gw:
				var p := _font.get_pixel(gx + xx, gy + yy)
				if p.a < 0.5:
					continue
				var px := x + xx
				var py := y + yy
				if px < 0 or py < 0 or px >= 256 or py >= 192:
					continue
				_img.set_pixel(px, py, fg if p.r > 0.5 else sh)
		x += gw

# --- frames ---------------------------------------------------------------------------------------------

func _physics_process(_d: float) -> void:
	var cyc: Array = _colors.cycle
	_cycle_rect.modulate = _c(cyc[_cycle_i])   # DoColorCycleStep, every frame
	_cycle_i = (_cycle_i + 1) % cyc.size()
	match _state:
		"fade_in":
			_fade_t += 1
			_fade.color.a = 1.0 - minf(_fade_t, FADE_FRAMES) / FADE_FRAMES
			if _fade_t >= FADE_FRAMES:
				_state = "select"
		"fade_out":
			_fade_t += 1
			_fade.color.a = minf(_fade_t, FADE_FRAMES) / FADE_FRAMES
			if _fade_t >= FADE_FRAMES + 2:
				get_tree().change_scene_to_file(_next)
		"select":
			if Input.is_action_just_pressed("ui_up"):
				_move(-1)
			elif Input.is_action_just_pressed("ui_down"):
				_move(1)
			elif _pressed_a():
				_choose()
			elif Input.is_action_just_pressed("ui_cancel"):
				_back()
		"warning":
			if _pressed_a():
				_start("new_game")
			elif Input.is_action_just_pressed("ui_cancel"):
				_state = "select"
				_render()

func _pressed_a() -> bool:
	if InputMap.has_action("ds_a") and Input.is_action_just_pressed("ds_a"):
		return true
	return Input.is_action_just_pressed("ui_accept")

func _move(dir: int) -> void:
	var n := clampi(_focus + dir, 0, _options.size() - 1)
	if n != _focus:
		_focus = n
		_render()

func _choose() -> void:
	var id: String = _options[_focus].id
	if id == "new_game" and not _save.is_empty():
		_state = "warning"
		_render()
		return
	_start(id)

func _start(id: String) -> void:
	_state = "fade_out"
	_fade_t = 0
	# NEW GAME -> Prof. Rowan's intro, CONTINUE -> the overworld: neither is built yet, so both lead to the
	# touch-controls test area for now.
	_next = "res://scenes/rowan_intro.tscn" if id == "new_game" else "res://scenes/field.tscn"
	if id != "new_game":
		load("res://scripts/field.gd").resume = true      # back to where the story last saved you

func _back() -> void:
	match _state:
		"warning":
			_state = "select"
			_render()
		"select":
			_state = "fade_out"
			_fade_t = 0
			_next = "res://scenes/title.tscn"

func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_GO_BACK_REQUEST:   # Android's back gesture = B
		_back()

## Taps: on an option, pick it (focus moves to it first so the frame shows which one was picked).
func _input(e: InputEvent) -> void:
	var tap: bool = (e is InputEventScreenTouch and e.pressed) or (e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT)
	if not tap:
		return
	if has_node("/root/UpdateUI"):
		var ui := get_node("/root/UpdateUI")
		if ui.get("_shade") and ui._shade.visible:
			return
	if _state == "warning":
		_start("new_game")
		return
	if _state != "select":
		return
	var p: Vector2 = (e.position - screen.position) / screen.scale.x
	for i in _options.size():
		var o: Dictionary = _options[i]
		var r := Rect2((WIN_X - 1) * 8, (int(o.y) - 1) * 8, (WIN_W + 2) * 8, (int(o.h) + 2) * 8)
		if r.has_point(p):
			if i != _focus:
				_focus = i
				_render()
			_choose()
			return
