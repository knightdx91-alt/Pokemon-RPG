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
	L.play("ptn_name", false, 0.0 if speaker != "" else 1.0, true)
	if tab and speaker == "":
		pass
	visible = true
