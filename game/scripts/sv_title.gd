extends Control
## The title screen in Scarlet's style (owner, 1 Dec 2026): "The Wayfarer's Road" over a slow pan across Pallet Town,
## "Tap to start", then Scarlet's save-select panel: Continue (your save's card), New Game (Oak's intro), Settings,
## and the old test areas. One screen, any orientation (SvRoot), keys / pad work too.

var R: SvRoot
var _bg: TextureRect
var _logo: VBoxContainer
var _press: Label
var _panel: VBoxContainer
var _t := 0.0
var _started := false

func _ready() -> void:
	TouchControls.enabled = false
	var cl := CanvasLayer.new()
	add_child(cl)
	R = SvUi.root(cl)
	_bg = TextureRect.new()
	if ResourceLoader.exists("res://assets/sv_ui/title_bg.jpg"):
		_bg.texture = load("res://assets/sv_ui/title_bg.jpg")
	_bg.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_bg.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_COVERED
	_bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
	R.add_child(_bg)
	var shade := ColorRect.new()
	var sh := Shader.new()
	sh.code = "shader_type canvas_item;\nvoid fragment() { float v = smoothstep(0.35, 1.0, UV.y); COLOR = vec4(0.03, 0.05, 0.1, 0.15 + v * 0.55); }"
	var sm := ShaderMaterial.new(); sm.shader = sh
	shade.material = sm
	shade.mouse_filter = Control.MOUSE_FILTER_IGNORE
	shade.set_anchors_preset(Control.PRESET_FULL_RECT)
	R.add_child(shade)
	_logo = VBoxContainer.new()
	_logo.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var small := SvUi.label("THE", 40, Color(1, 0.86, 0.45), true, HORIZONTAL_ALIGNMENT_CENTER)
	var big := SvUi.label("WAYFARER'S ROAD", 96, Color.WHITE, true, HORIZONTAL_ALIGNMENT_CENTER)
	for l in [small, big]:
		l.add_theme_color_override("font_outline_color", SvUi.ORANGE_DARK)
		l.add_theme_constant_override("outline_size", 18)
		l.add_theme_color_override("font_shadow_color", Color(0, 0, 0, 0.5))
		l.add_theme_constant_override("shadow_offset_y", 6)
	_logo.add_child(small)
	_logo.add_child(big)
	var bar := ColorRect.new()
	bar.color = SvUi.ORANGE
	bar.custom_minimum_size = Vector2(0, 6)
	_logo.add_child(bar)
	R.add_child(_logo)
	_press = SvUi.label("Tap to start", 34, Color.WHITE, true, HORIZONTAL_ALIGNMENT_CENTER)
	_press.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.6))
	_press.add_theme_constant_override("outline_size", 8)
	R.add_child(_press)
	var ver := SvUi.label("v" + Version.NAME, 20, Color(1, 1, 1, 0.7), false, HORIZONTAL_ALIGNMENT_RIGHT)
	ver.name = "Ver"
	R.add_child(ver)
	_panel = VBoxContainer.new()
	_panel.add_theme_constant_override("separation", 14)
	_panel.visible = false
	R.add_child(_panel)
	R.resized.connect(_layout)
	_layout()
	Music.play("seq_town01_d")

func _layout() -> void:
	_bg.size = R.size * 1.12
	var w := minf(R.size.x - 60.0, 1000.0)
	_logo.size = Vector2(w, 0)
	_logo.position = Vector2((R.size.x - w) * 0.5, R.size.y * (0.18 if not _started else 0.08))
	var big: Label = _logo.get_child(1)
	big.add_theme_font_size_override("font_size", int(clampf(R.size.x / 12.0, 54.0, 104.0)))
	_press.size = Vector2(R.size.x, 50)
	_press.position = Vector2(0, R.size.y * 0.78)
	var ver: Label = R.get_node("Ver")
	ver.size = Vector2(300, 30)
	ver.position = Vector2(R.size.x - 320, R.size.y - 40)
	var pw := minf(R.size.x - 60.0, 620.0)
	_panel.size = Vector2(pw, 0)
	_panel.position = Vector2((R.size.x - pw) * 0.5, R.size.y * 0.4)

func _process(dt: float) -> void:
	_t += dt
	# a slow drift across the town, like Scarlet's title pan
	_bg.position = Vector2(-R.size.x * 0.06 * (1.0 + sin(_t * 0.05)), -R.size.y * 0.04 * (1.0 + cos(_t * 0.04)))
	_press.modulate.a = 0.55 + 0.45 * sin(_t * 3.0)

func _input(e: InputEvent) -> void:
	if _started:
		return
	var tap := (e is InputEventScreenTouch and (e as InputEventScreenTouch).pressed) \
		or (e is InputEventMouseButton and (e as InputEventMouseButton).pressed) \
		or (e is InputEventKey and (e as InputEventKey).pressed and not (e as InputEventKey).echo) \
		or (e is InputEventJoypadButton and (e as InputEventJoypadButton).pressed)
	if tap and not UpdateUI.get("open"):
		get_viewport().set_input_as_handled()
		_start()

func _start() -> void:
	_started = true
	_press.visible = false
	_layout()
	for c in _panel.get_children():
		c.queue_free()
	if Save.has_save() and Save.load_game():
		var d := Save.data
		var card := SvUi.button("", _continue, 26, 150)
		var v := VBoxContainer.new()
		v.set_anchors_preset(Control.PRESET_FULL_RECT)
		v.offset_left = 22; v.offset_top = 14; v.offset_right = -22
		v.mouse_filter = Control.MOUSE_FILTER_IGNORE
		v.add_child(SvUi.label("Continue", 32, SvUi.INK, true))
		v.add_child(SvUi.label("%s    Play time %s" % [String(d.get("name", "")), Save.play_time()], 24, SvUi.INK))
		v.add_child(SvUi.label("Pokédex %d    Badges %d    %s" % [(d.get("caught", []) as Array).size(), (d.get("badges", []) as Array).size(), "Pallet Town"], 22, Color(0.35, 0.37, 0.45)))
		for l in v.get_children():
			(l as Label).add_theme_color_override("font_color", SvUi.INK)
		card.add_child(v)
		_panel.add_child(card)
	_panel.add_child(SvUi.button("New Game", _new_game, 30, 72))
	_panel.add_child(SvUi.button("Test areas", func(): get_tree().change_scene_to_file("res://scenes/field.tscn"), 26, 60))
	_panel.visible = true
	await get_tree().process_frame
	(_panel.get_child(0) as Button).grab_focus()

func _continue() -> void:
	var scr = load("res://scripts/sv_pallet.gd")
	scr.start = Save.data.get("location", {})
	get_tree().change_scene_to_file("res://scenes/sv_pallet.tscn")

func _new_game() -> void:
	if Save.has_save():
		for c in _panel.get_children():
			c.queue_free()
		var card := SvUi.panel(SvUi.CARD, 20, 22)
		card.add_child(SvUi.wrap_label("Starting a new game will erase your saved adventure the next time you save. Start over?", 26, SvUi.INK))
		_panel.add_child(card)
		_panel.add_child(SvUi.button("Start a new game", func(): get_tree().change_scene_to_file("res://scenes/sv_intro.tscn"), 28, 66))
		_panel.add_child(SvUi.button("Go back", _start, 28, 66))
		await get_tree().process_frame
		(_panel.get_child(2) as Button).grab_focus()
		return
	get_tree().change_scene_to_file("res://scenes/sv_intro.tscn")
