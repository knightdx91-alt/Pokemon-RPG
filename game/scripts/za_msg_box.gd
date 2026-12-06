class_name ZaMsgBox
extends Control
## Legends Z-A's talk window (assets/ui2d/msg: msg_00) for the field: white box at the bottom of the screen, the
## speaker's name on the tab, two lines of text, the bobbing cursor. `paginate(text)` cuts a line of dialogue into
## two-line pages that fit; `show_page(page, name)` shows one (first `visible = true` slides the window in).

const W := 1920.0
const H := 1080.0

var L: Ui2d
var _t0: Ui2dPane
var _t1: Ui2dPane
var _name: Ui2dPane
var _was := false

func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	L = Ui2d.make("msg", "msg_00")
	add_child(L)
	_t0 = L.pane("T_00")
	_t1 = L.pane("T_01")
	_name = L.pane("T_name_00")
	visibility_changed.connect(_shown)
	get_viewport().size_changed.connect(_fit)
	_fit()

func _fit() -> void:
	var vp := get_viewport().get_visible_rect().size
	var s := minf(vp.x / W, vp.y / H)
	if vp.x < vp.y:
		s = vp.x / 1300.0          # a tall phone: the window takes the width
	L.scale = Vector2(s, s)
	L.position = Vector2((vp.x - W * s) * 0.5, vp.y - H * s + 380.0 * s)   # the window sits mid-layout; Z-A shows it low

func _shown() -> void:
	if visible and not _was and L:
		if L.play("in"):
			L.settle("in")
		L.play("keep", true)
	_was = visible

## Split dialogue into pages of two lines that fit the window.
func paginate(text: String) -> Array:
	var out: Array = []
	for para in text.split("\n"):
		var lines: Array = []
		var cur := ""
		for w in para.split(" ", false):
			var t := w if cur == "" else cur + " " + w
			if cur != "" and _width(t) > _t0.p_size.x * 0.97:
				lines.append(cur)
				cur = w
			else:
				cur = t
		if cur != "":
			lines.append(cur)
		for i in range(0, lines.size(), 2):
			out.append("\n".join(lines.slice(i, i + 2)))
	if out.is_empty():
		out.append("")
	return out

func _width(t: String) -> float:
	_t0.text = t
	return _t0.text_width()

func show_page(page: String, speaker := "") -> void:
	var ls := page.split("\n")
	_t0.text = ls[0] if ls.size() > 0 else ""
	_t1.text = ls[1] if ls.size() > 1 else ""
	if _name:
		_name.text = speaker
	var tab := L.pane("P_deco_00")
	L.play("ptn_name", false, 1.0 if speaker != "" else 0.0, true)     # frame 1 shows the name tab
	if tab and speaker == "":
		pass
	visible = true

## The window's ▼ cursor (shown while a page waits for a tap).
func cursor(on: bool) -> void:
	var cp := L.pane("L_cursor_00")
	if cp:
		cp.force_hidden = not on
		cp.force_shown = on
		cp.apply()
	var c := L.part("L_cursor_00")
	# msg_00 replaces the cursor's picture with an untextured procedural shape (ui2dsys data we don't export): Z-A's ▼
	var pc: Ui2dPane = c.pane("P_cursor_00") if c else null
	if pc and pc.tex == null:
		pc.shape = "tri_down"
		var w := 30.0
		pc.p_size = Vector2(w, w * 0.8)
		pc.apply()
	if c and on:
		c.play("in")
		c.play("keep", true)

## A page typed out up to `n` letters (its line break kept).
func show_partial(page: String, n: int, speaker := "") -> void:
	show_page(page.substr(0, n) if n < page.length() else page, speaker)

## Where the window is on screen (its base window's rectangle).
func window_rect() -> Rect2:
	var w := L.pane("W_base_00")
	return w.global_rect() if w else Rect2()

## Where Z-A opens a choice menu beside the window (N_context), in the layout's own coordinates.
func context_point() -> Vector2:
	var c := L.pane("N_context")
	return (c.global_position - L.global_position) / L.scale.x if c else Vector2(1726, 430)
