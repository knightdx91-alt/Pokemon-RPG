extends CanvasLayer
## The "Update available" pop-up, drawn over whatever screen is showing (layer 100).
## The game draws at real pixels (no stretch), so this panel scales itself to the screen height.

var _shade: ColorRect
var _panel: PanelContainer
var _style: StyleBoxFlat
var _text: Label
var _bar: ProgressBar
var _go: Button
var _later: Button
var _info: Dictionary
## True while the pop-up is showing: screens that read taps in _input (title, menus) leave them to the pop-up.
var open: bool:
	get:
		return _shade != null and _shade.visible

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
	_panel = PanelContainer.new()
	_style = StyleBoxFlat.new()
	_style.bg_color = Color(0.13, 0.11, 0.2)
	_style.border_color = Color(0.49, 0.23, 0.67)
	_panel.add_theme_stylebox_override("panel", _style)
	center.add_child(_panel)
	var v := VBoxContainer.new()
	v.name = "V"
	_panel.add_child(v)
	_text = Label.new()
	_text.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_text.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	v.add_child(_text)
	_bar = ProgressBar.new()
	_bar.visible = false
	v.add_child(_bar)
	var h := HBoxContainer.new()
	h.alignment = BoxContainer.ALIGNMENT_CENTER
	h.name = "H"
	v.add_child(h)
	_later = Button.new()
	_later.text = "Later"
	_later.pressed.connect(func(): Updater.snooze(_info); _shade.visible = false)
	h.add_child(_later)
	_go = Button.new()
	_go.text = "Download and install"
	_go.pressed.connect(func():
		# the pop-up becomes the download screen: no buttons, just what's happening and the bar
		_go.disabled = true
		(_panel.get_node("V/H") as Control).visible = false
		_bar.value = 0
		_bar.visible = true
		_text.text = "Downloading the update…"
		Updater.download_and_install(_info))
	h.add_child(_go)
	Updater.update_available.connect(_on_update)
	Updater.progress.connect(_on_progress)
	Updater.failed.connect(func(m):
		_text.text = m
		(_panel.get_node("V/H") as Control).visible = true
		_go.disabled = false
		_go.text = "Try again")
	get_viewport().size_changed.connect(_fit)
	_fit()

## Real pixels (the game doesn't stretch): size everything from the screen, keep it centred.
func _fit() -> void:
	var vs := get_viewport().get_visible_rect().size
	var f := clampf(minf(vs.x, vs.y) / 400.0, 1.0, 3.5)
	var w := minf(vs.x * 0.88, 460.0 * f)
	_panel.custom_minimum_size = Vector2(w, 0)
	_style.set_border_width_all(int(maxf(2.0, 3.0 * f)))
	_style.set_corner_radius_all(int(14 * f))
	_style.set_content_margin_all(22 * f)
	(_panel.get_node("V") as VBoxContainer).add_theme_constant_override("separation", int(18 * f))
	(_panel.get_node("V/H") as HBoxContainer).add_theme_constant_override("separation", int(14 * f))
	_text.add_theme_font_size_override("font_size", int(20 * f))
	_text.custom_minimum_size = Vector2(w - 44 * f, 0)
	_bar.custom_minimum_size = Vector2(0, 14 * f)
	for b in [_later, _go]:
		b.add_theme_font_size_override("font_size", int(20 * f))
		b.custom_minimum_size = Vector2(0, 52 * f)
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		for st in ["normal", "hover", "pressed", "disabled"]:
			var sb := StyleBoxFlat.new()
			var main: bool = b == _go
			sb.bg_color = (Color(0.49, 0.23, 0.67) if main else Color(0.22, 0.2, 0.3)).lerp(Color.BLACK, 0.25 if st == "pressed" else 0.0)
			if st == "disabled":
				sb.bg_color = Color(0.25, 0.25, 0.3)
			sb.set_corner_radius_all(int(10 * f))
			sb.set_content_margin_all(10 * f)
			b.add_theme_stylebox_override(st, sb)
		b.add_theme_color_override("font_color", Color.WHITE)
		b.add_theme_color_override("font_disabled_color", Color(0.75, 0.75, 0.8))

func _on_update(info: Dictionary) -> void:
	_info = info
	var notes := str(info.get("notes", "")).strip_edges()
	_text.text = "Update available: %s\nYou have %s." % [info.get("versionName", "?"), Version.NAME]
	if notes != "":
		_text.text += "\n\nWhat's in it:\n" + notes
	_go.disabled = false
	_go.text = "Download and install"
	(_panel.get_node("V/H") as Control).visible = true
	_bar.visible = false
	_shade.visible = true

func _on_progress(read: int, total: int) -> void:
	if total <= 0:
		total = int(_info.get("size", 0))
	if total > 0:
		_bar.max_value = total
		_bar.value = read
		_text.text = "Downloading the update…\n%.1f MB of %.1f MB" % [read / 1048576.0, total / 1048576.0]
	else:
		_text.text = "%.1f MB" % (read / 1048576.0)
	if total > 0 and read >= total:
		_text.text = "Opening the installer…\nIf nothing opens, Android may ask you to allow this app to install updates."
