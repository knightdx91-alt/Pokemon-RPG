extends CanvasLayer
## "Copy the game to another device" (from the "Pokémon" app's title): sizes, free space, progress, then what to do on
## the other device. The work is PkTransfer's. Plain Godot controls like the download screen (pk_download.gd).

signal closed

var T: PkTransfer
var _info: Label
var _bar: ProgressBar
var _status: Label
var _go: Button
var _close: Button
var _busy := false

func _ready() -> void:
	layer = 20
	TouchControls.cover(true)
	var bg := ColorRect.new()
	bg.color = Color(0.09, 0.13, 0.25, 0.97)
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(bg)
	var vp := get_viewport().get_visible_rect().size
	var box := VBoxContainer.new()
	box.custom_minimum_size = Vector2(minf(vp.x * 0.86, 980), 0)
	box.position = Vector2((vp.x - box.custom_minimum_size.x) * 0.5, vp.y * 0.14)
	box.add_theme_constant_override("separation", 22)
	add_child(box)
	_label(box, "Copy the game to another device", 40)
	_info = _label(box, "Counting the game's files…", 26)
	_bar = ProgressBar.new()
	_bar.custom_minimum_size = Vector2(0, 34)
	_bar.show_percentage = false
	box.add_child(_bar)
	_status = _label(box, "", 24)
	var row := HBoxContainer.new()
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	row.add_theme_constant_override("separation", 24)
	box.add_child(row)
	_go = _button(row, "Copy", _start)
	_close = _button(row, "Close", _on_close)
	T = PkTransfer.new()
	add_child(T)
	T.status.connect(func(t: String, d: float, tot: float):
		_status.text = t + ("   %s of %s" % [_mb(int(d)), _mb(int(tot))] if tot > 0 else "")
		_bar.max_value = maxf(tot, 1.0)
		_bar.value = d)
	await get_tree().process_frame
	_count()

func _count() -> void:
	var list := T.files()
	var n := 0
	for e in list:
		n += int(e[2])
	var parts := int(ceil(n / float(PkTransfer.PART_MAX)))
	var d := DirAccess.open(OS.get_system_dir(OS.SYSTEM_DIR_DOWNLOADS))
	var free := d.get_space_left() if d else -1
	_info.text = ("Writes the app (pokemon.apk) and the game files (%s in %d part%s) into\n%s\n" +
		"Free space there: %s. First it fetches the Pokémon and music the game only downloads when needed, so the copy " +
		"works with no internet.") % [_mb(n), parts, "" if parts == 1 else "s", PkTransfer.out_dir(), _mb(free) if free >= 0 else "?"]

func _start() -> void:
	if _busy:
		return
	_busy = true
	_go.visible = false
	_close.text = "Stop"
	if not await T.ensure_storage(true):
		_status.text = "The copy needs access to files for this app (Android 11+: \"All files access\" on its settings page). Try again."
		_done()
		return
	await T.prefetch()
	_count()
	var err := await T.export_to(PkTransfer.out_dir())
	if err != "" and err != "Stopped." and not err.begins_with("The app itself"):
		_status.text = err
	else:
		_status.text = ("Done. %s\nOn the other device: copy the whole PokemonTransfer folder into its Download folder (USB " +
			"cable or SD card), install pokemon.apk, open it and tap \"Load game files from a file\".") % (err if err != "" else "")
	_done()

func _done() -> void:
	_busy = false
	_close.text = "Close"

func _on_close() -> void:
	if _busy:
		T.cancelled = true
		return
	TouchControls.cover(false)
	closed.emit()
	queue_free()

func _label(parent: Node, t: String, size: int) -> Label:
	var l := Label.new()
	l.text = t
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.add_theme_font_size_override("font_size", size)
	parent.add_child(l)
	return l

func _button(parent: Node, t: String, cb: Callable) -> Button:
	var b := Button.new()
	b.text = t
	b.custom_minimum_size = Vector2(240, 72)
	b.add_theme_font_size_override("font_size", 30)
	b.pressed.connect(cb)
	parent.add_child(b)
	return b

static func _mb(b: int) -> String:
	if b >= 1 << 30:
		return "%.2f GB" % (b / float(1 << 30))
	return "%.0f MB" % (b / float(1 << 20))
