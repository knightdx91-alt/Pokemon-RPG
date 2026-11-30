extends Control
## Placeholder start screen for the first builds, which exist to prove the install + update loop.
## The exact Platinum boot and New Game intro replace this next (GAME_PLAN.md, step 0).

var _status: Label
var _dialog: PanelContainer
var _dlg_text: Label
var _bar: ProgressBar
var _btn_go: Button
var _btn_later: Button
var _info: Dictionary

func _ready() -> void:
	var bg := ColorRect.new()
	bg.color = Color.BLACK
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(bg)
	var box := VBoxContainer.new()
	box.set_anchors_preset(Control.PRESET_CENTER)
	box.alignment = BoxContainer.ALIGNMENT_CENTER
	box.grow_horizontal = Control.GROW_DIRECTION_BOTH
	box.grow_vertical = Control.GROW_DIRECTION_BOTH
	add_child(box)
	var icon := TextureRect.new()
	icon.texture = load("res://icons/icon_192.png")
	icon.stretch_mode = TextureRect.STRETCH_KEEP_CENTERED
	box.add_child(icon)
	box.add_child(_label("The Wayfarer's Road", 32))
	box.add_child(_label("Version %s (build %d)" % [Version.NAME, Version.CODE], 18))
	box.add_child(_label("Coming next: the Platinum boot and intro.\nUpdates install in the game.", 16))
	_status = _label("", 16)
	box.add_child(_status)
	var check := Button.new()
	check.text = "Check for updates"
	check.pressed.connect(func():
		_status.text = "Checking…"
		Updater.check(true)
		get_tree().create_timer(6).timeout.connect(func():
			if _status.text == "Checking…": _status.text = "You have the newest version."))
	box.add_child(check)
	_build_dialog()
	Updater.update_available.connect(_on_update)
	Updater.progress.connect(_on_progress)
	Updater.failed.connect(func(m): _dlg_text.text = m; _btn_go.disabled = false; _btn_go.text = "Try again")

func _label(t: String, size: int) -> Label:
	var l := Label.new()
	l.text = t
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.custom_minimum_size.x = 300
	l.add_theme_font_size_override("font_size", size)
	return l

var _shade: ColorRect

func _build_dialog() -> void:
	# A dimmed backdrop that also blocks taps on the screen behind the pop-up.
	_shade = ColorRect.new()
	_shade.color = Color(0, 0, 0, 0.8)
	_shade.set_anchors_preset(Control.PRESET_FULL_RECT)
	_shade.mouse_filter = Control.MOUSE_FILTER_STOP
	_shade.visible = false
	add_child(_shade)
	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	_shade.add_child(center)
	_dialog = PanelContainer.new()
	var style := StyleBoxFlat.new()
	style.bg_color = Color(0.13, 0.11, 0.2)
	style.border_color = Color(0.49, 0.23, 0.67)
	style.set_border_width_all(3)
	style.set_corner_radius_all(12)
	style.set_content_margin_all(20)
	_dialog.add_theme_stylebox_override("panel", style)
	_dialog.custom_minimum_size = Vector2(340, 0)
	center.add_child(_dialog)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 16)
	_dialog.add_child(v)
	_dlg_text = _label("", 18)
	v.add_child(_dlg_text)
	_bar = ProgressBar.new()
	_bar.visible = false
	v.add_child(_bar)
	var h := HBoxContainer.new()
	h.alignment = BoxContainer.ALIGNMENT_CENTER
	h.add_theme_constant_override("separation", 12)
	v.add_child(h)
	_btn_later = Button.new()
	_btn_later.text = "Later"
	_btn_later.pressed.connect(func(): Updater.snooze(_info); _shade.visible = false)
	h.add_child(_btn_later)
	_btn_go = Button.new()
	_btn_go.text = "Download and install"
	_btn_go.pressed.connect(func():
		_btn_go.disabled = true
		_bar.visible = true
		_dlg_text.text = "Downloading…"
		Updater.download_and_install(_info))
	h.add_child(_btn_go)

func _on_update(info: Dictionary) -> void:
	_info = info
	_status.text = ""
	var notes := str(info.get("notes", "")).strip_edges()
	_dlg_text.text = "Update available: %s\nYou have %s." % [info.get("versionName", "?"), Version.NAME]
	if notes != "":
		_dlg_text.text += "\n\nWhat's in it:\n" + notes
	_btn_go.disabled = false
	_btn_go.text = "Download and install"
	_bar.visible = false
	_shade.visible = true

func _on_progress(read: int, total: int) -> void:
	if total <= 0:
		total = int(_info.get("size", 0))
	if total > 0:
		_bar.max_value = total
		_bar.value = read
		_dlg_text.text = "%.1f MB of %.1f MB" % [read / 1048576.0, total / 1048576.0]
	else:
		_dlg_text.text = "%.1f MB" % (read / 1048576.0)
	if total > 0 and read >= total:
		_dlg_text.text = "Opening the installer…\nIf nothing opens, Android may ask you to allow this app to install updates."
