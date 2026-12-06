extends CanvasLayer
## The "Update available" pop-up, drawn over whatever screen is showing (layer 100), on Legends Z-A's caution card
## (caution/caution_00: dotted backdrop, white card, a text block of up to ~12 lines) with Z-A's choice pop-up
## (ZaContextMenu) for "Download and install" / "Later", and Z-A's spinning timer (transition/cmn_timer_00) while the
## update downloads. B / a tap outside the choices = Later.

const W := 1920.0
const H := 1080.0
var _shade: ColorRect          # blocks taps to the screen below while the pop-up is up (drawn clear)
var _holder: Node2D
var _card: Ui2d
var _timer: Ui2d
var _menu: ZaContextMenu
var _info: Dictionary
var _busy := false
## True while the pop-up is showing: screens that read taps in _input (title, menus) leave them to the pop-up.
var open: bool:
	get:
		return _shade != null and _shade.visible

func _ready() -> void:
	layer = 100
	_shade = ColorRect.new()
	_shade.color = Color(0, 0, 0, 0)
	_shade.set_anchors_preset(Control.PRESET_FULL_RECT)
	_shade.mouse_filter = Control.MOUSE_FILTER_STOP
	_shade.visible = false
	add_child(_shade)
	_holder = Node2D.new()
	_holder.visible = false
	add_child(_holder)
	Updater.update_available.connect(_on_update)
	Updater.progress.connect(_on_progress)
	Updater.failed.connect(func(m):
		_busy = false
		_spinner(false)
		_set_text(String(m))
		_ask(["Try again", "Later"]))
	get_viewport().size_changed.connect(_fit)

func _fit() -> void:
	var vp := get_viewport().get_visible_rect().size
	var s := minf(vp.x / W, vp.y / H)
	_holder.scale = Vector2(s, s)
	_holder.position = (vp - Vector2(W, H) * s) * 0.5

func _build() -> void:
	if _card:
		return
	_card = Ui2d.make("caution", "caution_00")
	_holder.add_child(_card)
	for n in ["P_icon_00", "N_cursor_00"]:       # Z-A's network-error picture and its "press A" cursor
		var ic := _card.pane(n)
		if ic:
			ic.hide_pane()
	_timer = Ui2d.make("transition", "cmn_timer_00")
	_timer.position = Vector2(0, 300)            # under the text, inside the card
	_holder.add_child(_timer)
	_timer.visible = false
	_fit()

func _set_text(t: String) -> void:
	var p := _card.pane("T_text_00")
	if p:
		p.text = t

func _spinner(on: bool) -> void:
	_timer.visible = on
	if on:
		_timer.play("in")
		_timer.play("keep", true)

func _show() -> void:
	_build()
	_shade.visible = true
	_holder.visible = true
	if _card.play("in"):
		_card.play_keep()

func _hide() -> void:
	if _menu and is_instance_valid(_menu):
		_menu.queue_free()
	_menu = null
	_shade.visible = false
	_holder.visible = false

## Z-A's choice pop-up under the card's text: 0 = go (download / try again), 1 = later.
func _ask(opts: Array) -> void:
	if _menu and is_instance_valid(_menu):
		_menu.queue_free()
	# centred under the card (the card spans y 276..803 of the layout)
	_menu = ZaContextMenu.open(_holder, Vector2(615, 1165 - (opts.size() * ZaContextMenu.ROW + 74.0)), opts, 0)
	var k: int = await _menu.chosen
	_menu = null
	if k == 0:
		_download()
	else:
		Updater.snooze(_info)
		_hide()

func _download() -> void:
	_busy = true
	_set_text("Downloading the update…")
	_spinner(true)
	Updater.download_and_install(_info)

func _on_update(info: Dictionary) -> void:
	_info = info
	_show()
	var notes := str(info.get("notes", "")).strip_edges()
	var t := "Update available: %s\nYou have %s." % [info.get("versionName", "?"), Version.NAME]
	if notes != "":
		t += "\n\nWhat's in it:\n" + notes
	_set_text(t)
	_spinner(false)
	ZaMenu.sfx("PLAY_UI_COMMON_OPEN")
	_ask(["Download and install", "Later"])

func _on_progress(read: int, total: int) -> void:
	if _menu and is_instance_valid(_menu):
		_menu.queue_free()
		_menu = null
	if total <= 0:
		total = int(_info.get("size", 0))
	if total > 0:
		_set_text("Downloading the update…\n%.1f MB of %.1f MB" % [read / 1048576.0, total / 1048576.0])
	else:
		_set_text("Downloading the update…\n%.1f MB" % (read / 1048576.0))
	if total > 0 and read >= total:
		_spinner(false)
		_set_text("Opening the installer…\nIf nothing opens, Android may ask you to allow this app to install updates.")
