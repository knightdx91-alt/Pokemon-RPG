class_name SvUi
extends RefCounted
## The Scarlet look for every screen (title, intro, X menu, bag, Pokédex ...): Scarlet's own font (FOT-Rodin NTLG Pro,
## tools/sv_fonts.py), its colours (orange header / footer bars, deep navy panels, white cards, a yellow-green cursor),
## rounded panels and a virtual screen whose SHORT side is 720 units, scaled to the device (landscape, the Fold's
## near-square open screen and portrait all lay out from the same numbers).

const ORANGE := Color(0.91, 0.45, 0.06)
const ORANGE_DARK := Color(0.76, 0.32, 0.05)
const NAVY := Color(0.12, 0.17, 0.28)
const NAVY_2 := Color(0.17, 0.24, 0.37)
const NAVY_3 := Color(0.24, 0.32, 0.47)
const CARD := Color(0.95, 0.96, 0.97)
const INK := Color(0.12, 0.13, 0.17)
const MUTED := Color(0.62, 0.68, 0.78)
const CURSOR := Color(0.83, 0.93, 0.2)
const TYPE_COLORS := {"Normal": Color("9fa19f"), "Fighting": Color("ff8000"), "Flying": Color("81b9ef"),
	"Poison": Color("9141cb"), "Ground": Color("915121"), "Rock": Color("afa981"), "Bug": Color("91a119"),
	"Ghost": Color("704170"), "Steel": Color("60a1b8"), "Fire": Color("e62829"), "Water": Color("2980ef"),
	"Grass": Color("3fa129"), "Electric": Color("fac000"), "Psychic": Color("ef4179"), "Ice": Color("3dcef3"),
	"Dragon": Color("5060e1"), "Dark": Color("624d4e"), "Fairy": Color("ef70ef")}

static var _fonts := {}

static func font(bold := false) -> Font:
	var k := "b" if bold else "db"
	if _fonts.has(k):
		return _fonts[k]
	var f: Font = null
	var p := "res://assets/fonts/rodin_%s.otf" % k
	if ResourceLoader.exists(p):
		f = load(p)
	elif FileAccess.file_exists(p):
		var ff := FontFile.new()
		ff.load_dynamic_font(p)
		f = ff
	if f == null:
		f = ThemeDB.fallback_font
	_fonts[k] = f
	return f

## A full-screen root on `layer` (see sv_root.gd).
static func root(layer: CanvasLayer) -> SvRoot:
	var r := SvRoot.new()
	layer.add_child(r)
	return r

static func style(bg: Color, radius := 18, border := 0, border_color := Color.TRANSPARENT, pad := 14) -> StyleBoxFlat:
	var s := StyleBoxFlat.new()
	s.bg_color = bg
	s.set_corner_radius_all(radius)
	s.set_border_width_all(border)
	s.border_color = border_color
	s.set_content_margin_all(pad)
	s.anti_aliasing = true
	return s

static func panel(bg := NAVY, radius := 18, pad := 14) -> PanelContainer:
	var p := PanelContainer.new()
	p.add_theme_stylebox_override("panel", style(bg, radius, 0, Color.TRANSPARENT, pad))
	return p

static func label(text: String, size := 26, color := Color.WHITE, bold := false, align := HORIZONTAL_ALIGNMENT_LEFT) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_override("font", font(bold))
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", color)
	l.horizontal_alignment = align
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return l

static func wrap_label(text: String, size := 24, color := Color.WHITE) -> Label:
	var l := label(text, size, color)
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	return l

## A Scarlet list button: white card with dark text; focused / hovered = orange with white text and the cursor bar.
static func button(text: String, cb: Callable, size := 28, min_h := 64.0) -> Button:
	var b := Button.new()
	b.text = text
	b.alignment = HORIZONTAL_ALIGNMENT_LEFT
	b.custom_minimum_size = Vector2(0, min_h)
	b.add_theme_font_override("font", font(true))
	b.add_theme_font_size_override("font_size", size)
	var n := style(CARD, 14, 0, Color.TRANSPARENT, 18)
	var f := style(ORANGE, 14, 4, CURSOR, 18)
	var p := style(ORANGE_DARK, 14, 4, CURSOR, 18)
	b.add_theme_stylebox_override("normal", n)
	# a touch screen has no hover: the last tap's spot would light a new button that appears under it (owner, 2 Dec 2026)
	var touch := DisplayServer.is_touchscreen_available()
	b.add_theme_stylebox_override("hover", n if touch else f)
	b.add_theme_stylebox_override("focus", f)
	b.add_theme_stylebox_override("pressed", p)
	b.add_theme_stylebox_override("disabled", style(Color(0.55, 0.6, 0.68), 14, 0, Color.TRANSPARENT, 18))
	b.add_theme_color_override("font_color", INK)
	b.add_theme_color_override("font_hover_color", INK if touch else Color.WHITE)
	b.add_theme_color_override("font_focus_color", Color.WHITE)
	b.add_theme_color_override("font_pressed_color", Color.WHITE)
	b.pressed.connect(cb)
	return b

## A dark (navy) variant for lists drawn on navy panels.
static func dark_button(text: String, cb: Callable, size := 26, min_h := 58.0) -> Button:
	var b := button(text, cb, size, min_h)
	b.add_theme_stylebox_override("normal", style(NAVY_2, 12, 0, Color.TRANSPARENT, 16))
	b.add_theme_color_override("font_color", Color.WHITE)
	return b

## The orange bar across the top with the screen's title (and an optional right-side text).
static func header(title: String, right := "") -> PanelContainer:
	var p := PanelContainer.new()
	var s := style(ORANGE, 0, 0, Color.TRANSPARENT, 0)
	s.content_margin_left = 28; s.content_margin_right = 28; s.content_margin_top = 10; s.content_margin_bottom = 10
	s.border_width_bottom = 4
	s.border_color = Color(1.0, 0.8, 0.2)
	p.add_theme_stylebox_override("panel", s)
	var h := HBoxContainer.new()
	var dot := ColorRect.new()
	dot.color = Color.WHITE
	dot.custom_minimum_size = Vector2(26, 26)
	dot.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	h.add_child(dot)
	h.add_theme_constant_override("separation", 16)
	var t := label(title, 32, Color.WHITE, true)
	t.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	h.add_child(t)
	if right != "":
		h.add_child(label(right, 26, Color.WHITE, true))
	p.add_child(h)
	return p

## The orange bar along the bottom with button hints.
static func footer(hints: String) -> PanelContainer:
	var p := PanelContainer.new()
	var s := style(ORANGE_DARK, 0, 0, Color.TRANSPARENT, 8)
	s.content_margin_left = 28; s.content_margin_right = 28
	p.add_theme_stylebox_override("panel", s)
	var l := label(hints, 22, Color.WHITE, true, HORIZONTAL_ALIGNMENT_RIGHT)
	p.add_child(l)
	return p

## Scarlet's menu backdrop: deep navy with faint diagonal stripes, over the (dimmed) game.
static func backdrop(alpha := 0.92) -> ColorRect:
	var c := ColorRect.new()
	var sh := Shader.new()
	sh.code = """
shader_type canvas_item;
uniform float alpha = 0.92;
void fragment() {
	vec2 p = FRAGCOORD.xy;
	float stripe = step(0.5, fract((p.x + p.y) / 46.0));
	vec3 a = vec3(0.10, 0.15, 0.26);
	vec3 b = vec3(0.12, 0.18, 0.30);
	float v = 1.0 - UV.y * 0.25;
	COLOR = vec4(mix(a, b, stripe) * v, alpha);
}
"""
	var m := ShaderMaterial.new()
	m.shader = sh
	m.set_shader_parameter("alpha", alpha)
	c.material = m
	c.set_anchors_preset(Control.PRESET_FULL_RECT)
	c.mouse_filter = Control.MOUSE_FILTER_STOP
	return c

static func type_chip(t: String, size := 20) -> PanelContainer:
	var p := PanelContainer.new()
	p.add_theme_stylebox_override("panel", style(TYPE_COLORS.get(t, Color.GRAY), 20, 0, Color.TRANSPARENT, 6))
	var l := label(t.to_upper(), size, Color.WHITE, true, HORIZONTAL_ALIGNMENT_CENTER)
	l.custom_minimum_size = Vector2(100, 0)
	p.add_child(l)
	return p

static var _atlas := {}

## A Scarlet icon from an atlas (assets/sv_ui/<name>.png, 64 px cells, 32 a row).
static func icon(atlas: String, index: int, px := 64.0) -> TextureRect:
	var t := TextureRect.new()
	t.custom_minimum_size = Vector2(px, px)
	t.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	t.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	t.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	t.mouse_filter = Control.MOUSE_FILTER_IGNORE
	if index < 0:
		return t
	if not _atlas.has(atlas):
		_atlas[atlas] = load("res://assets/sv_ui/%s.png" % atlas)
	var a := AtlasTexture.new()
	a.atlas = _atlas[atlas]
	a.region = Rect2((index % 32) * 64, (index / 32) * 64, 64, 64)
	t.texture = a
	return t

static func hp_bar(hp: int, max_hp: int, w := 180.0) -> Control:
	var back := ColorRect.new()
	back.color = Color(0.05, 0.07, 0.12)
	back.custom_minimum_size = Vector2(w, 10)
	var f := ColorRect.new()
	var r := clampf(float(hp) / maxf(1.0, max_hp), 0.0, 1.0)
	f.color = Color(0.35, 0.9, 0.35) if r > 0.5 else (Color(0.98, 0.8, 0.15) if r > 0.2 else Color(0.95, 0.25, 0.2))
	f.size = Vector2(w * r, 10)
	back.add_child(f)
	return back
