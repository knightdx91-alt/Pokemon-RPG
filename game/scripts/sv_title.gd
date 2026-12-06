extends Control
## The title screen in Legends Z-A's layout (owner, 1 Dec 2026: menus exactly like Z-A): Z-A's title_menu_00 (colour
## glows, dot pattern, fades) over our Pallet Town picture, with "The Wayfarer's Road" where Z-A's own logo sits (its
## logo and the logo effects shaped around it are not used). Tap / any key -> Z-A's list window (the Help & Settings
## layout) with Continue (your save), New Game (Oak's intro) and the old test areas. Any orientation: the 1920 x 1080
## layout is scaled to fit and the picture fills the screen behind it.

const W := 1920.0
const H := 1080.0

var _bg: TextureRect
var _stage: Node2D
var _clip: Control
var L: Ui2d
var _logo: Node2D
var _press: Label
var _list: Ui2d
var _rows: Array = []       # [{ui, hit, cb}]
var _sel := 0
var _t := 0.0
var _started := false
var _confirm := false

func _ready() -> void:
	TouchControls.enabled = false
	var cl := CanvasLayer.new()
	add_child(cl)
	_bg = TextureRect.new()
	if ResourceLoader.exists("res://assets/sv_ui/title_bg.jpg"):
		_bg.texture = load("res://assets/sv_ui/title_bg.jpg")
	_bg.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_bg.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_COVERED
	_bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
	cl.add_child(_bg)
	_clip = Control.new()
	_clip.clip_contents = true
	_clip.mouse_filter = Control.MOUSE_FILTER_IGNORE
	cl.add_child(_clip)
	_stage = Node2D.new()
	_clip.add_child(_stage)
	L = Ui2d.make("title_menu", "title_menu_00")
	_stage.add_child(L)
	# Z-A's own logo and the effects drawn around it stay out; its "Press A" picture shows only with a controller
	# (a phone gets the same words as "Tap to start", in Z-A's font)
	if not ZaMenu.pad_marks():
		var kt := L.pane("N_text_00")
		if kt:
			kt.hide_pane()
	for n in ["N_logo_00", "P_black_00", "P_ofsc_00", "N_banner_00", "N_banner_01", "N_banner_02"]:
		var p := L.pane(n)
		if p:
			p.hide_pane()
	L.play("in")
	L.play("keep", true)
	_logo = TitleLogo.new()
	_logo.position = Vector2(W * 0.5, H * 0.42)
	_stage.add_child(_logo)
	_press = Label.new()
	_press.text = "Tap to start"
	_press.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_press.add_theme_font_override("font", ZaFont.by_name("system32_bold_jpn.fcpx").vec)
	_press.add_theme_font_size_override("font_size", 44)
	_press.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.55))
	_press.add_theme_constant_override("outline_size", 10)
	_press.size = Vector2(W, 60)
	_press.visible = not ZaMenu.pad_marks()
	_press.position = Vector2(0, H * 0.78)
	_stage.add_child(_press)
	var ver := Label.new()
	ver.text = "v" + Version.NAME
	ver.add_theme_font_override("font", ZaFont.by_name("system32_jpn.fcpx").vec)
	ver.add_theme_font_size_override("font_size", 24)
	ver.modulate = Color(1, 1, 1, 0.7)
	ver.position = Vector2(W - 220, H - 54)
	_stage.add_child(ver)
	get_viewport().size_changed.connect(_fit)
	_fit()
	Music.play("seq_town01_d")

func _fit() -> void:
	var vp := get_viewport().get_visible_rect().size
	_bg.size = vp * 1.12
	var s := minf(vp.x / W, vp.y / H)
	_stage.scale = Vector2(s, s)
	_clip.position = (vp - Vector2(W, H) * s) * 0.5
	_clip.size = Vector2(W, H) * s

func _process(dt: float) -> void:
	_t += dt
	var vp := get_viewport().get_visible_rect().size
	_bg.position = Vector2(-vp.x * 0.06 * (1.0 + sin(_t * 0.05)), -vp.y * 0.04 * (1.0 + cos(_t * 0.04)))
	_press.modulate.a = 0.55 + 0.45 * sin(_t * 3.0)

var _last_act := -1000

func _input(e: InputEvent) -> void:
	if UpdateUI.open:
		return
	var pos := Vector2(-1, -1)
	if e is InputEventScreenTouch and (e as InputEventScreenTouch).pressed:
		pos = (e as InputEventScreenTouch).position
	elif e is InputEventMouseButton and (e as InputEventMouseButton).pressed:
		if e.device == InputEvent.DEVICE_ID_EMULATION:
			return               # the mouse copy Android makes of a touch: the touch itself already counted
		pos = (e as InputEventMouseButton).position
	var key := (e is InputEventKey and (e as InputEventKey).pressed and not (e as InputEventKey).echo) \
		or (e is InputEventJoypadButton and (e as InputEventJoypadButton).pressed)
	if (pos.x >= 0.0 or key) and Time.get_ticks_msec() - _last_act < 350:
		return                   # one tap = one choice (a new list opens under the finger)
	if pos.x >= 0.0 or key:
		_last_act = Time.get_ticks_msec()
	if not _started:
		if pos.x >= 0.0 or key:
			get_viewport().set_input_as_handled()
			_start()
		return
	if pos.x >= 0.0:
		get_viewport().set_input_as_handled()
		for i in _rows.size():
			var h: Ui2dPane = _rows[i].hit
			if h and h.global_rect().has_point(pos):
				_focus(i)
				ZaMenu.sfx("PLAY_UI_COMMON_DECIDE")
				(_rows[i].ui as Ui2d).play("key_select")
				(_rows[i].cb as Callable).call()
				return
		return
	if e.is_action_pressed("ui_down") or e.is_action_pressed("ui_up"):
		get_viewport().set_input_as_handled()
		_focus(posmod(_sel + (1 if e.is_action_pressed("ui_down") else -1), _rows.size()))
	elif e.is_action_pressed("ui_accept"):
		get_viewport().set_input_as_handled()
		ZaMenu.sfx("PLAY_UI_COMMON_DECIDE")
		(_rows[_sel].cb as Callable).call()
	elif e.is_action_pressed("ui_cancel") and _confirm:
		get_viewport().set_input_as_handled()
		_start()

## Z-A's list window (option_top_top_00) with our choices.
func _show_list(items: Array) -> void:
	if _list:
		_list.queue_free()
	_list = Ui2d.make("option_top", "option_top_top_00")
	_list.position = Vector2(0, 150)
	_stage.add_child(_list)
	for n in ["L_cursor_00", "A_alignment_00", "P_title_00", "P_icon_option_00", "P_bg_00", "P_eff_00", "P_eff_01",
			"P_dot_01", "P_dot_02"]:
		var p := _list.pane(n)
		if p:
			p.hide_pane()
	_rows = []
	for i in 3:
		var b := _list.part("L_button_%02d" % i)
		if b == null:
			continue
		b.visible = i < items.size()
		if i >= items.size():
			continue
		b.pane("T_option_top_00").text = String(items[i][0])
		b.play("ptn_icon", false, float(items[i][2]), true)
		b.play("active", false, -1.0, true)
		b.play("unselect", false, -1.0, true)
		_rows.append({"ui": b, "hit": _list.pane("L_button_%02d" % i), "cb": items[i][1]})
	_list.play("in")
	_sel = 0
	_focus(0, true)

func _focus(i: int, first := false) -> void:
	if not first and _sel != i and _sel < _rows.size():
		(_rows[_sel].ui as Ui2d).play("unselect")
		ZaMenu.sfx("PLAY_UI_COMMON_SELECT")
	_sel = i
	(_rows[i].ui as Ui2d).play("select")

func _start() -> void:
	ZaMenu.sfx("PLAY_UI_TITLE_OPEN" if not _started else "PLAY_UI_COMMON_CANCEL")
	_started = true
	_confirm = false
	_press.visible = false
	var tw := create_tween()
	tw.tween_property(_logo, "position:y", H * 0.17, 0.35).set_trans(Tween.TRANS_CUBIC)
	tw.parallel().tween_property(_logo, "scale", Vector2(0.62, 0.62), 0.35)
	var items: Array = []
	if Save.has_save() and Save.load_game():
		var d := Save.data
		items.append(["Continue  ·  %s  ·  %s" % [String(d.get("name", "")), Save.play_time()], _continue, 1])
	items.append(["New Game", _new_game, 0])
	items.append(["Kanto (open world)", func(): get_tree().change_scene_to_file("res://scenes/sv_world.tscn"), 2])
	items.append(["Test areas", func(): get_tree().change_scene_to_file("res://scenes/field.tscn"), 2])
	_show_list(items)

func _continue() -> void:
	var scr = load("res://scripts/sv_world.gd")
	scr.start = Save.data.get("location", {})
	get_tree().change_scene_to_file("res://scenes/sv_world.tscn")

func _new_game() -> void:
	if Save.has_save() and not _confirm:
		_confirm = true
		_show_list([["Start over (your save is replaced when you save)", func(): get_tree().change_scene_to_file("res://scenes/sv_intro.tscn"), 0],
			["Go back", _start, 1]])
		return
	get_tree().change_scene_to_file("res://scenes/sv_intro.tscn")

## "The Wayfarer's Road" in Z-A's title style: white heavy letters with a green glow and a thin rule.
class TitleLogo extends Node2D:
	func _draw() -> void:
		var f: Font = ZaFont.by_name("system32_bold_jpn.fcpx").vec
		var small := "THE"
		var big := "WAYFARER'S ROAD"
		var bs := 150
		var w := f.get_string_size(big, HORIZONTAL_ALIGNMENT_LEFT, -1, bs).x
		var sw := f.get_string_size(small, HORIZONTAL_ALIGNMENT_LEFT, -1, 64).x
		for k in range(6, 0, -1):
			var a := 0.05 * (7 - k)
			draw_string_outline(f, Vector2(-w * 0.5, 40), big, HORIZONTAL_ALIGNMENT_LEFT, -1, bs, k * 6, Color(0.71, 0.84, 0.3, a))
		draw_string(f, Vector2(-w * 0.5 + 6, 46), big, HORIZONTAL_ALIGNMENT_LEFT, -1, bs, Color(0, 0, 0, 0.35))
		draw_string(f, Vector2(-w * 0.5, 40), big, HORIZONTAL_ALIGNMENT_LEFT, -1, bs, Color.WHITE)
		draw_string(f, Vector2(-sw * 0.5, -100), small, HORIZONTAL_ALIGNMENT_LEFT, -1, 64, Color(0.82, 0.95, 0.4))
		draw_rect(Rect2(-w * 0.5, 80, w, 8), Color(0.71, 0.84, 0.3))
