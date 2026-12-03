class_name ZaFont
extends RefCounted
## Legends Z-A's UI fonts, picked by the font name a ui2d text pane carries (tools/za_fonts.py, tools/za_bmpfont.py):
##   system<N>[_bold]_*.fcpx -> Univers Next Pro (Bold) Condensed, with Z-A's own symbol font and Rodin behind it
##   bmp_din_<a>_<b>[_bold]*.fcpx, bmp_num.fcpx -> the DIN bitmap fonts (glyph sheets), used for numbers
## Every font is sized by line height, as ui2d does: `h` = the pane's font height in layout pixels.

const DIR := "res://assets/fonts/"
## Z-A sets Univers narrower than the font's own shape: measured on the owner's screenshots (the guide bar, the
## satchel's descriptions) its lines run 0.89 of the width Godot gives at the same height.
const VEC_XS := 0.89
## and its lines sit 1.25 font heights apart (two-line descriptions and quest text on the screenshots)
const VEC_LINE := 1.25

const DIN := ["24_28", "26_30", "26_30_bold", "30_34_bold", "38_42_bold", "42_52_bold", "52_64_bold"]

var vec: Font
var tex: Texture2D
var glyphs := {}
var bheight := 1.0
var bascent := 1.0
var bcell := 1.0
var _k := 1.0

static var _cache := {}
static var _sym: Font

## Z-A's symbol font (₽ = U+E300, button marks ...), behind the bitmap fonts, which carry only letters and numbers.
static func sym() -> Font:
	if _sym == null:
		_sym = _otf("za_or_font_eng.otf")
		if _sym == null:
			_sym = SvUi.font(true)
	return _sym

## A font file from assets/fonts. In the APK only the imported resource is packed (the raw .otf isn't), so load
## it as a resource first; reading the raw file failed on phones and the system font drew ₽ (U+E300) as 締.
static func _otf(name: String) -> FontFile:
	var p := DIR + name
	if ResourceLoader.exists(p):
		var r = load(p)
		if r is FontFile:
			return (r as FontFile).duplicate()
	if FileAccess.file_exists(p):
		var f := FontFile.new()
		if f.load_dynamic_font(p) == OK:
			return f
	return null

func _sym_px(h: float) -> int:
	return int(maxf(4.0, h * 0.8))

static func by_name(fcpx: String) -> ZaFont:
	if _cache.has(fcpx):
		return _cache[fcpx]
	var f := ZaFont.new()
	var n := fcpx.get_basename()
	if n.begins_with("bmp_"):
		f._load_bmp(_din_for(n))
	if f.tex == null:
		f._load_vec(n.contains("bold"))
	_cache[fcpx] = f
	return f

static func _din_for(n: String) -> String:
	if n.begins_with("bmp_num"):
		return "font_din_num"
	var m := RegEx.create_from_string("bmp_din_(\\d+)_(\\d+)").search(n)
	if m == null:
		return "font_din_26_30_bold"
	var key := m.get_string(1) + "_" + m.get_string(2)
	var bold := n.contains("bold")
	if DIN.has(key + "_bold") and (bold or not DIN.has(key)):
		return "font_din_" + key + "_bold"
	if DIN.has(key):
		return "font_din_" + key
	return "font_din_26_30_bold"

func _load_bmp(name: String) -> void:
	var p := DIR + "za_din/" + name
	if not ResourceLoader.exists(p + ".png") or not FileAccess.file_exists(p + ".json"):
		return
	var j = JSON.parse_string(FileAccess.get_file_as_string(p + ".json"))
	if not (j is Dictionary):
		return
	tex = load(p + ".png")
	glyphs = j.glyphs
	bheight = float(j.height)
	bascent = float(j.ascent)
	bcell = float((j.get("cell", [0, j.height]) as Array)[1])

func _load_vec(bold: bool) -> void:
	var ff := _otf("za_univers_boldcond.otf" if bold else "za_univers_cond.otf")
	if ff:
		var fb: Array[Font] = []
		var sym := _otf("za_or_font_eng.otf")
		if sym:
			fb.append(sym)
		fb.append(SvUi.font(bold))
		ff.fallbacks = fb
		vec = ff
	else:
		vec = SvUi.font(bold)
	_k = vec.get_height(100) / 100.0

## Godot font size for a line `h` tall.
func px(h: float) -> int:
	return int(maxf(4.0, h / maxf(0.3, _k)))

func ascent(h: float) -> float:
	if tex:
		return bascent * h / bheight
	return vec.get_ascent(px(h))

func width(s: String, h: float) -> float:
	if tex:
		var w := 0.0
		var sc := h / bheight
		for c in s:
			var g = glyphs.get(str(c.unicode_at(0)))
			if g:
				w += float(g[4]) * sc
			else:
				w += sym().get_string_size(c, HORIZONTAL_ALIGNMENT_LEFT, -1, _sym_px(h)).x
		return w
	return vec.get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, px(h)).x * VEC_XS

## The distance from one line to the next.
func line_h(h: float) -> float:
	return h if tex else h * VEC_LINE

## One line with its top-left at `top_left`.
func draw(ci: CanvasItem, top_left: Vector2, s: String, h: float, col: Color) -> void:
	if tex:
		var sc := h / bheight
		var x := top_left.x
		for c in s:
			var g = glyphs.get(str(c.unicode_at(0)))
			if g == null:
				# not in the bitmap sheet: from the symbol font, sitting on the same baseline
				var sf := sym()
				ci.draw_string(sf, Vector2(x, top_left.y + bascent * sc), c, HORIZONTAL_ALIGNMENT_LEFT, -1, _sym_px(h), col)
				x += sf.get_string_size(c, HORIZONTAL_ALIGNMENT_LEFT, -1, _sym_px(h)).x
				continue
			# half a texel in from the cell edges, so filtering never pulls in the neighbouring glyph
			# only the glyph's own cell: the line can be taller than the cell (38_42: line 60, cell 48)
			var ch := minf(bcell, bheight)
			var src := Rect2(float(g[0]) + 0.5, float(g[1]) + 0.5, float(g[3]) - 1.0, ch - 1.0)
			ci.draw_texture_rect_region(tex, Rect2(x + (float(g[2]) + 0.5) * sc, top_left.y + 0.5 * sc,
				(float(g[3]) - 1.0) * sc, (ch - 1.0) * sc), src, col, false, true)
			x += float(g[4]) * sc
		return
	ci.draw_set_transform(Vector2(top_left.x, top_left.y + vec.get_ascent(px(h))), 0.0, Vector2(VEC_XS, 1.0))
	ci.draw_string(vec, Vector2.ZERO, s, HORIZONTAL_ALIGNMENT_LEFT, -1, px(h), col)
	ci.draw_set_transform(Vector2.ZERO, 0.0, Vector2.ONE)
