class_name ChoiceBox
extends Control
## Platinum's choice window (RowanIntro_ChoiceBox / ListMenu, src/list_menu.c): a standard window frame
## (standard_system tiles on their own palette) around a window filled white (font palette colour 15), entries in
## FONT_SYSTEM TEXT_COLOR(1, 2, 15) at x 12, one per 16 px line, the ‣ cursor (CHAR_ARROW_MENU, same colours) at x 0.
## Lives inside a 256x192 DsScreen; coordinates are DS tiles. Tap an entry to pick it (one-screen port of the
## touch-less DS list); up / down + A on keys or a controller; B / back = cancel when allowed.

signal chosen(index: int)    # -1 = cancelled

var _img: Image
var _tex: ImageTexture
var _items: PackedStringArray = []
var _cursor := 0
var _rect := Rect2i()        # window interior in pixels
var _allow_cancel := false
var _frame: Image

func _init() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	size = Vector2(256, 192)
	visible = false
	set_process(false)

func open(items: PackedStringArray, tx: int, ty: int, tw: int, th: int, allow_cancel := false) -> void:
	if _frame == null:
		_frame = (load("res://assets/intro/frame_choice.png") as Texture2D).get_image()
		_frame.decompress()
		_frame.convert(Image.FORMAT_RGBA8)
	_items = items
	_cursor = 0
	_allow_cancel = allow_cancel
	_rect = Rect2i(tx * 8, ty * 8, tw * 8, th * 8)
	_img = Image.create(256, 192, false, Image.FORMAT_RGBA8)
	var parts := [[0, tx - 1, ty - 1, 1, 1], [1, tx, ty - 1, tw, 1], [2, tx + tw, ty - 1, 1, 1],
		[3, tx - 1, ty, 1, th], [5, tx + tw, ty, 1, th],
		[6, tx - 1, ty + th, 1, 1], [7, tx, ty + th, tw, 1], [8, tx + tw, ty + th, 1, 1]]
	for p in parts:
		var tr := Rect2i((p[0] % 3) * 8, (p[0] / 3) * 8, 8, 8)
		for yy in p[4]:
			for xx in p[3]:
				_img.blend_rect(_frame, tr, Vector2i((p[1] + xx) * 8, (p[2] + yy) * 8))
	_redraw()
	_tex = ImageTexture.create_from_image(_img)
	visible = true
	set_process(true)
	queue_redraw()

func _redraw() -> void:
	_img.fill_rect(_rect, Color8(255, 255, 255))
	for i in _items.size():
		DsFont.draw(_img, _items[i], _rect.position.x + 12, _rect.position.y + i * 16)
	DsFont.draw(_img, "‣", _rect.position.x, _rect.position.y + _cursor * 16)
	if _tex:
		_tex.update(_img)
	queue_redraw()

func _draw() -> void:
	if _tex:
		draw_texture(_tex, Vector2.ZERO)

func _finish(i: int) -> void:
	visible = false
	set_process(false)
	chosen.emit(i)

func _process(_d: float) -> void:
	if Input.is_action_just_pressed("ui_up") and _cursor > 0:
		_cursor -= 1
		_redraw()
	elif Input.is_action_just_pressed("ui_down") and _cursor < _items.size() - 1:
		_cursor += 1
		_redraw()
	elif Input.is_action_just_pressed("ui_accept") or (InputMap.has_action("ds_a") and Input.is_action_just_pressed("ds_a")):
		_finish(_cursor)
	elif _allow_cancel and Input.is_action_just_pressed("ui_cancel"):
		_finish(-1)

## A tap on an entry picks it. `local` is in DS pixels.
func tap(local: Vector2) -> bool:
	if not visible:
		return false
	var r := Rect2(_rect.position.x - 8, _rect.position.y, _rect.size.x + 16, _items.size() * 16)
	if not r.has_point(local):
		return false
	var i := int((local.y - _rect.position.y) / 16)
	_cursor = clampi(i, 0, _items.size() - 1)
	_redraw()
	_finish(_cursor)
	return true
