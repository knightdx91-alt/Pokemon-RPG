class_name ChoiceBox
extends Control
## Choices as separate buttons (owner, 30 Nov 2026: "like Brilliant Diamond", one button per choice so a tap can't
## land on the wrong line). Replaces Platinum's single list window (RowanIntro_ChoiceBox / ListMenu) everywhere.
## Each button is drawn in Platinum's own option-window style from the main menu (tools/compose_mainmenu.py):
## standard_system frame on grey GX_RGB(26,26,26) when not chosen; standard_field frame on white with the cycling
## border colour (sFocusedOptionBorderColors) for the chosen / cursor one. Text: FONT_SYSTEM TEXT_COLOR(1, 2, 15),
## centred. Buttons stack on the right side, 4 px apart, above the message box (or down to the bottom when no box is
## showing); more than fit become two columns.
## Tap a button: it lights up for 10 frames, then the choice is made. Keys / pad: up / down move the highlight,
## A picks, B cancels when allowed. Lives inside a 256x192 DsScreen.

signal chosen(index: int)    # -1 = cancelled

const GAP := 4
const GAP_TIGHT := 2       # when 4 buttons would not otherwise fit above the message box
const H := 32                # 8 px frame + 16 px text + 8 px frame (the main menu's 1-line option window)
const FLASH := 10

var bottom := 140            # lowest pixel the buttons may use (set by the caller)
var _items: PackedStringArray = []
var _rects: Array[Rect2i] = []
var _focus := -1
var _allow_cancel := false
var _closing := -1
var _flash := 0
var _cycle := 0
var _img: Image
var _tex: ImageTexture
var _frame_unf: Image
var _frame_foc: Image
var _frame_cyc: Image
var _colors: Dictionary

func _init() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	size = Vector2(256, 192)
	visible = false
	set_process(false)

func _ready() -> void:
	set_process(visible)        # Godot turns _process on when the node enters the tree; only run while open

func _img_of(path: String) -> Image:
	var im := (load(path) as Texture2D).get_image()
	im.decompress()
	im.convert(Image.FORMAT_RGBA8)
	return im

## Show the buttons. (The tile position / size arguments are kept from the list-window version and ignored.)
func open(items: PackedStringArray, _tx := 0, _ty := 0, _tw := 0, _th := 0, allow_cancel := false) -> void:
	if _frame_unf == null:
		_frame_unf = _img_of("res://assets/mainmenu/frame_unfocused.png")
		_frame_foc = _img_of("res://assets/mainmenu/frame_focused.png")
		_frame_cyc = _img_of("res://assets/mainmenu/frame_focused_cycle.png")
		DsFont.width("")
		_colors = DsFont.colors
	_items = items
	_allow_cancel = allow_cancel
	_focus = -1
	_closing = -1
	_layout()
	_img = Image.create(256, 192, false, Image.FORMAT_RGBA8)
	_tex = ImageTexture.create_from_image(_img)
	_redraw()
	visible = true
	set_process(true)

func _layout() -> void:
	_rects.clear()
	var w := 0
	for t in _items:
		w = maxi(w, DsFont.width(t))
	var bw := maxi(88, int(ceil((w + 24) / 8.0)) * 8 + 16)   # frame 8 + interior (multiple of 8) + frame 8
	var n := _items.size()
	var top := 4
	var gap := GAP
	if n * H + (n - 1) * gap > bottom - top:
		top = 2
		gap = GAP_TIGHT
	var per_col := maxi(1, int((bottom - top + gap) / (H + gap)))
	var cols := int(ceil(n / float(per_col)))
	if cols > 1:
		bw = int((248 - 8) / cols / 8) * 8 - 8
	var rows := int(ceil(n / float(cols)))
	for i in n:
		var c := i / rows
		var r := i % rows
		var x := 248 - (cols - c) * (bw + gap) + gap
		_rects.append(Rect2i(x, top + r * (H + gap), bw, H))

func _window(rect: Rect2i, focused: bool) -> void:
	var src := _frame_foc if focused else _frame_unf
	var fill := DsFont.c8(_colors.focused_fill if focused else _colors.unfocused_fill)
	_img.fill_rect(Rect2i(rect.position + Vector2i(8, 8), rect.size - Vector2i(16, 16)), fill)
	var x0 := rect.position.x
	var y0 := rect.position.y
	var x1 := rect.end.x - 8
	var y1 := rect.end.y - 8
	var cyc := DsFont.c8(_colors.cycle[_cycle % _colors.cycle.size()])
	for ty in range(y0, y1 + 1, 8):
		for tx in range(x0, x1 + 1, 8):
			var cx := 0 if tx == x0 else (2 if tx == x1 else 1)
			var cy := 0 if ty == y0 else (2 if ty == y1 else 1)
			if cx == 1 and cy == 1:
				continue
			var tr := Rect2i(cx * 8, cy * 8, 8, 8)
			_img.blend_rect(src, tr, Vector2i(tx, ty))
			if focused:
				for yy in 8:
					for xx in 8:
						if _frame_cyc.get_pixel(tr.position.x + xx, tr.position.y + yy).a > 0.5:
							_img.set_pixel(tx + xx, ty + yy, cyc)

func _redraw() -> void:
	if _img == null:
		return
	_img.fill(Color(0, 0, 0, 0))
	for i in _items.size():
		var r := _rects[i]
		_window(r, i == _focus)
		var tw := DsFont.width(_items[i])
		DsFont.draw(_img, _items[i], r.position.x + (r.size.x - tw) / 2, r.position.y + 8)
	_tex.update(_img)
	queue_redraw()

func _draw() -> void:
	if _tex and visible:
		draw_texture(_tex, Vector2.ZERO)

func _finish(i: int) -> void:
	visible = false
	set_process(false)
	chosen.emit(i)

func _pick(i: int) -> void:
	_focus = i
	_closing = i
	_flash = FLASH
	_redraw()

func _process(_d: float) -> void:
	_cycle += 1
	if _focus >= 0:
		_redraw()
	if _closing >= 0:
		_flash -= 1
		if _flash <= 0:
			_finish(_closing)
		return
	var n := _items.size()
	if Input.is_action_just_pressed("ui_up"):
		_focus = n - 1 if _focus <= 0 else _focus - 1
		_redraw()
	elif Input.is_action_just_pressed("ui_down"):
		_focus = 0 if _focus < 0 or _focus >= n - 1 else _focus + 1
		_redraw()
	elif Input.is_action_just_pressed("ui_accept") or (InputMap.has_action("ds_a") and Input.is_action_just_pressed("ds_a")):
		_pick(maxi(_focus, 0))
	elif _allow_cancel and Input.is_action_just_pressed("ui_cancel"):
		_finish(-1)

## A tap on a button picks it. `local` is in DS pixels. Taps elsewhere are swallowed while the buttons show.
func tap(local: Vector2) -> bool:
	if not visible:
		return false
	if _closing >= 0:
		return true
	for i in _rects.size():
		if Rect2(_rects[i]).grow(1).has_point(local):
			_pick(i)
			return true
	return true

## For tests: where button i is (DS pixels).
func rect_of(i: int) -> Rect2i:
	return _rects[i]
