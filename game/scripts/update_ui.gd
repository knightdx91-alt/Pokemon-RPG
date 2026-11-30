extends CanvasLayer
## The "Update available" pop-up, drawn over whatever screen is showing (layer 100).
## The game draws at real pixels (no stretch), so this panel scales itself to the screen height.

var _shade: ColorRect
var _box: Control
var _text: Label
var _bar: ProgressBar
var _go: Button
var _later: Button
var _info: Dictionary

func _ready() -> void:
	layer = 100
	_shade = ColorRect.new()
	_shade.color = Color(0, 0, 0, 0.8)
	_shade.set_anchors_preset(Control.PRESET_FULL_RECT)
	_shade.mouse_filter = Control.MOUSE_FILTER_STOP
	_shade.visible = false
	add_child(_shade)
	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	_shade.add_child(center)
	_box = Control.new()
	center.add_child(_box)
	var panel := PanelContainer.new()
	var st := StyleBoxFlat.new()
	st.bg_color = Color(0.13, 0.11, 0.2)
	st.border_color = Color(0.49, 0.23, 0.67)
	st.set_border_width_all(3)
	st.set_corner_radius_all(12)
	st.set_content_margin_all(20)
	panel.add_theme_stylebox_override("panel", st)
	panel.custom_minimum_size = Vector2(340, 0)
	_box.add_child(panel)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 16)
	panel.add_child(v)
	_text = Label.new()
	_text.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_text.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_text.custom_minimum_size.x = 300
	_text.add_theme_font_size_override("font_size", 18)
	v.add_child(_text)
	_bar = ProgressBar.new()
	_bar.visible = false
	v.add_child(_bar)
	var h := HBoxContainer.new()
	h.alignment = BoxContainer.ALIGNMENT_CENTER
	h.add_theme_constant_override("separation", 12)
	v.add_child(h)
	_later = Button.new()
	_later.text = "Later"
	_later.pressed.connect(func(): Updater.snooze(_info); _shade.visible = false)
	h.add_child(_later)
	_go = Button.new()
	_go.text = "Download and install"
	_go.pressed.connect(func():
		_go.disabled = true
		_bar.visible = true
		_text.text = "Downloading…"
		Updater.download_and_install(_info))
	h.add_child(_go)
	Updater.update_available.connect(_on_update)
	Updater.progress.connect(_on_progress)
	Updater.failed.connect(func(m): _text.text = m; _go.disabled = false; _go.text = "Try again")
	get_viewport().size_changed.connect(_fit)
	_fit()

func _fit() -> void:
	var f := maxf(1.0, get_viewport().get_visible_rect().size.y / 768.0)
	_box.scale = Vector2(f, f)
	_box.custom_minimum_size = Vector2(380, 220) * f
	# the panel draws from the box's corner; centre it within the scaled box
	_box.get_child(0).position = Vector2.ZERO

func _on_update(info: Dictionary) -> void:
	_info = info
	var notes := str(info.get("notes", "")).strip_edges()
	_text.text = "Update available: %s\nYou have %s." % [info.get("versionName", "?"), Version.NAME]
	if notes != "":
		_text.text += "\n\nWhat's in it:\n" + notes
	_go.disabled = false
	_go.text = "Download and install"
	_bar.visible = false
	_shade.visible = true

func _on_progress(read: int, total: int) -> void:
	if total <= 0:
		total = int(_info.get("size", 0))
	if total > 0:
		_bar.max_value = total
		_bar.value = read
		_text.text = "%.1f MB of %.1f MB" % [read / 1048576.0, total / 1048576.0]
	else:
		_text.text = "%.1f MB" % (read / 1048576.0)
	if total > 0 and read >= total:
		_text.text = "Opening the installer…\nIf nothing opens, Android may ask you to allow this app to install updates."
