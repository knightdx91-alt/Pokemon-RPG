class_name DsFont
extends RefCounted
## FONT_SYSTEM (tools/compose_mainmenu.py -> assets/mainmenu/font_system.*): draws Platinum's system font into an
## Image. Glyph atlas pixels: red = letter (fg colour), green = shadow. Index = charcode - 1; 16 px line height.

static var _font: Image
static var _widths: Array = []
static var _codes: Dictionary = {}
static var colors: Dictionary = {}

static func _ensure() -> void:
	if _font != null:
		return
	var j: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://assets/mainmenu/font_system.json"))
	_widths = j.widths
	_codes = j.codes
	colors = j.colors
	_font = (load("res://assets/mainmenu/font_system.png") as Texture2D).get_image()
	_font.decompress()
	_font.convert(Image.FORMAT_RGBA8)

## True when Platinum's font has a glyph for `ch`.
static func has_glyph(ch: String) -> bool:
	_ensure()
	var code := int(_codes.get(ch, 0))
	return code > 0 and code - 1 < _widths.size()

static func c8(a: Array) -> Color:
	return Color8(int(a[0]), int(a[1]), int(a[2]))

static func width(s: String) -> int:
	_ensure()
	var w := 0
	for ch in s:
		var code := int(_codes.get(ch, 0))
		if code > 0 and code - 1 < _widths.size():
			w += int(_widths[code - 1])
	return w

## Draw `s` at (x, y); "\n" starts a new line 16 px lower. fg / shadow default to TEXT_COLOR(1, 2, _).
static func draw(img: Image, s: String, x: int, y: int, fg: Color = Color(), sh: Color = Color()) -> void:
	_ensure()
	if fg == Color():
		fg = c8(colors.text[0])
		sh = c8(colors.text[1])
	var per := int(_font.get_width() / 16)
	var x0 := x
	for ch in s:
		if ch == "\n":
			x = x0
			y += 16
			continue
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
				if px >= 0 and py >= 0 and px < img.get_width() and py < img.get_height():
					img.set_pixel(px, py, fg if p.r > 0.5 else sh)
		x += gw
