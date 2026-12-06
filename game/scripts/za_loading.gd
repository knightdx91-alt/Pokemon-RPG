class_name ZaLoading
extends Control
## Legends Z-A's loading display (transition/loading_timer_00): the spinning timer at the top right (cmn_timer_00) and the
## tips band across the middle, whose title and text carry what's happening ("Downloading the Scarlet models" / "12 / 40").
## Add it under a CanvasLayer (it scales itself to the screen), then `show_text(title, text)`; `show_text("")` hides it.

const W := 1920.0
const H := 1080.0
var L: Ui2d

func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	L = Ui2d.make("transition", "loading_timer_00")
	add_child(L)
	L.play("ptn_tips", false, 0.0, true)          # frame 0: the tips band shown
	L.play("loading_ptn", false, 0.0, true)       # frame 0: the timer shown
	var tm := L.part("P_timer_00")
	if tm:
		tm.play("in")
		tm.play("keep", true)
	get_viewport().size_changed.connect(_fit)
	_fit()
	visible = false

func _fit() -> void:
	var vp := get_viewport().get_visible_rect().size
	var s := minf(vp.x / W, vp.y / H)
	L.scale = Vector2(s, s)
	L.position = (vp - Vector2(W, H) * s) * 0.5

func show_text(title: String, text := "") -> void:
	if L == null:
		return
	var was := visible
	visible = title != "" or text != ""
	if not visible:
		return
	var t := L.pane("T_title_00")
	if t:
		t.text = title
	var b := L.pane("T_tips_00")
	if b:
		b.text = text
	if not was and L.play("in"):
		L.play_keep()
