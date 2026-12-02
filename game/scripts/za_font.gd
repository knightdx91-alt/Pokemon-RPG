class_name ZaFont
extends RefCounted
## Legends Z-A's UI fonts, picked by the font name a ui2d text pane carries (tools/za_fonts.py, tools/za_bmpfont.py):
##   system<N>[_bold]_*.fcpx -> Univers Next Pro (Bold) Condensed, with Z-A's own symbol font and Rodin behind it
##   bmp_din_<a>_<b>[_bold]*.fcpx, bmp_num.fcpx -> the DIN bitmap fonts (glyph sheets), used for numbers
## Every font is sized by line height, as ui2d does: `h` = the pane's font height in layout pixels.

const DIR := "res://assets/fonts/"
const DIN := ["24_28", "26_30", "26_30_bold", "30_34_bold", "38_42_bold", "42_52_bold", "52_64_bold"]

var vec: Font
var tex: Texture2D
var glyphs := {}
var bheight := 1.0
var bascent := 1.0
var _k := 1.0

static var _cache := {}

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

func _load_vec(bold: bool) -> void:
	var main := DIR + ("za_univers_boldcond.otf" if bold else "za_univers_cond.otf")
	var ff := FontFile.new()
	if FileAccess.file_exists(main) and ff.load_dynamic_font(main) == OK:
		var fb: Array[Font] = []
		var sym := FontFile.new()
		if sym.load_dynamic_font(DIR + "za_or_font_eng.otf") == OK:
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
			w += (float(g[4]) if g else bheight * 0.3) * sc
		return w
	return vec.get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, px(h)).x

## One line with its top-left at `top_left`.
func draw(ci: CanvasItem, top_left: Vector2, s: String, h: float, col: Color) -> void:
	if tex:
		var sc := h / bheight
		var x := top_left.x
		for c in s:
			var g = glyphs.get(str(c.unicode_at(0)))
			if g == null:
				x += bheight * 0.3 * sc
				continue
			# half a texel in from the cell edges, so filtering never pulls in the neighbouring glyph
			var src := Rect2(float(g[0]) + 0.5, float(g[1]) + 0.5, float(g[3]) - 1.0, bheight - 1.0)
			ci.draw_texture_rect_region(tex, Rect2(x + (float(g[2]) + 0.5) * sc, top_left.y + 0.5 * sc,
				(float(g[3]) - 1.0) * sc, h - sc), src, col, false, true)
			x += float(g[4]) * sc
		return
	ci.draw_string(vec, Vector2(top_left.x, top_left.y + vec.get_ascent(px(h))), s, HORIZONTAL_ALIGNMENT_LEFT, -1, px(h), col)
