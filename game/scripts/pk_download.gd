extends Control
## The "Pokémon" app's first screen (main scene for the "pokemon" feature): makes sure Kanto's files are all there before
## the title. Owner's list (12 Dec 2026), after the Z-A app's download screen:
##  - the total size of what's needed and the free space where it goes (the OBB folder on Android: PkAssets.dir());
##  - "Wi-Fi only" (remembered; waits for Wi-Fi when it's on);
##  - Pause / Continue;
##  - every file is checked (size, and its sha1 once per release) and a dropped or bad file is fetched again;
##  - later starts fetch only the files that changed, on this same screen; with nothing to fetch it goes straight on.
## Not done (needs an Android service, i.e. a plugin built with the Android SDK): downloading on with the app in the
## background and a progress notification. While this screen is up the phone's screen is kept on instead.

const CFG := "user://pk_download.cfg"
const NEXT := "res://scenes/pk_title.tscn"

var A: PkAssets
var _title: Label
var _info: Label
var _bar: ProgressBar
var _status: Label
var _pause: Button
var _wifi: CheckButton
var _go: Button
var _need: Array = []
var _need_bytes := 0
var _got_bytes := 0
var _t0 := 0.0
var _running := false
var _load: Button
var _T: PkTransfer

func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	var bg := ColorRect.new()
	bg.color = Color(0.09, 0.13, 0.25)
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(bg)
	var box := VBoxContainer.new()
	box.set_anchors_preset(Control.PRESET_CENTER)
	box.custom_minimum_size = Vector2(minf(get_viewport_rect().size.x * 0.86, 900), 0)
	box.position = Vector2(-box.custom_minimum_size.x * 0.5, -260)
	box.add_theme_constant_override("separation", 22)
	add_child(box)
	_title = _label(box, "Pokémon", 46)
	_info = _label(box, "Checking for updates…", 28)
	_bar = ProgressBar.new()
	_bar.custom_minimum_size = Vector2(0, 34)
	_bar.show_percentage = false
	box.add_child(_bar)
	_status = _label(box, "", 24)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 24)
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	box.add_child(row)
	_go = _button(row, "Download", _start)
	_pause = _button(row, "Pause", _toggle_pause)
	# a device with no internet: the copy another device made ("Copy the game to another device", PkTransfer)
	_load = _button(box, "Load game files from a file", _load_copy)
	_load.visible = false
	_wifi = CheckButton.new()
	_wifi.text = "Wi-Fi only"
	_wifi.add_theme_font_size_override("font_size", 28)
	_wifi.button_pressed = _cfg("wifi_only", false)
	_wifi.toggled.connect(func(on: bool):
		_cfg_set("wifi_only", on)
		if A:
			A.wifi_only = on)
	box.add_child(_wifi)
	_go.visible = false
	_pause.visible = false
	A = PkAssets.new()
	add_child(A)
	A.wifi_only = _wifi.button_pressed
	A.file_done.connect(func(_rel, b): _got_bytes += b)
	A.progress.connect(_on_progress)
	_check()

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

func _cfg(k: String, d):
	var c := ConfigFile.new()
	if c.load(CFG) != OK:
		return d
	return c.get_value("dl", k, d)

func _cfg_set(k: String, v) -> void:
	var c := ConfigFile.new()
	c.load(CFG)
	c.set_value("dl", k, v)
	c.save(CFG)

static func _mb(b: int) -> String:
	if b >= 1 << 30:
		return "%.1f GB" % (b / float(1 << 30))
	return "%.0f MB" % (b / float(1 << 20))

func _check() -> void:
	_info.text = "Checking for updates…"
	var online := await A.load_manifest()
	if not online:
		_info.text = "Couldn't reach the game's files. Connect to the internet and try again, or load them from a copy " + \
			"another device made (Copy the game to another device)."
		_go.text = "Try again"
		_go.visible = true
		_load.visible = true
		return
	_need = await A.plan(true, func(d, t):
		_info.text = "Checking the game's files…"
		_bar.max_value = t
		_bar.value = d)
	if _need.is_empty():
		_leave()
		return
	_need_bytes = A.bytes_of(_need)
	var free := PkAssets.free_space()
	var first := _need.size() == (A.manifest.get("files", {}) as Dictionary).size()
	_title.text = "Kanto" if first else "Update"
	_info.text = "%s needed (%d files).  Free space: %s" % [_mb(_need_bytes), _need.size(), _mb(free) if free >= 0 else "?"]
	if free >= 0 and free < _need_bytes + (64 << 20):
		_status.text = "Not enough free space: make %s more room, then try again." % _mb(_need_bytes + (64 << 20) - free)
		_go.text = "Try again"
		_go.visible = true
		return
	_bar.max_value = _need_bytes
	_bar.value = 0
	_load.visible = true
	if not PkAssets.offline and not await _reachable():
		# no internet but a manifest from before: don't sit on a download that can't run
		_status.text = "No internet. Load the game files from a copy, or connect and tap Download."
		_go.text = "Download"
		_go.visible = true
		return
	_start()

func _start() -> void:
	if A.manifest.is_empty() or _need.is_empty():
		_go.visible = false
		_check()
		return
	if _running:
		return
	_running = true
	_go.visible = false
	_pause.visible = true
	DisplayServer.screen_set_keep_on(true)
	_t0 = Time.get_ticks_msec() / 1000.0
	var ok := await A.download(_need)
	_running = false
	DisplayServer.screen_set_keep_on(false)
	if ok:
		_need = []
		_leave()
		return
	_pause.visible = false
	_status.text = "Some files didn't arrive. Check the connection and try again."
	_need = await A.plan(false)
	_go.text = "Try again"
	_go.visible = true

## Is the bucket reachable now? (load_manifest falls back to the cached manifest without saying.)
func _reachable() -> bool:
	var http := HTTPRequest.new()
	http.timeout = 8
	add_child(http)
	if http.request(PkAssets.BASE + "manifest.json", [], HTTPClient.METHOD_HEAD) != OK:
		http.queue_free()
		return false
	var r: Array = await http.request_completed
	http.queue_free()
	return r[0] == HTTPRequest.RESULT_SUCCESS and int(r[1]) == 200

func _load_copy() -> void:
	if _running or (_T != null and is_instance_valid(_T)):
		return
	_T = PkTransfer.new()
	add_child(_T)
	_T.status.connect(func(tx: String, d: float, tot: float):
		_status.text = tx + ("   %s of %s" % [_mb(int(d)), _mb(int(tot))] if tot > 0 else "")
		_bar.max_value = maxf(tot, 1.0)
		_bar.value = d)
	_load.disabled = true
	if not PkTransfer.has_storage():
		_status.text = "Allow access to files for this app, so it can read the copy."
	if not await _T.ensure_storage():
		_status.text = PkTransfer.storage_help()
		_done_loading()
		return
	_status.text = "Looking for the game copy on this device…"
	var c: Dictionary = await _T.find_copy_all()
	if not c.has("part1"):
		# not found by itself (or only stray parts): the system file picker
		_status.text = "Couldn't find it by itself: pick pokemon_game_part1.pkg."
		var picked := await _pick()
		if picked != "":
			_status.text = "Looking for the other parts…"
			var c2: Dictionary = await _T.copy_at(picked)
			if c2.has("part1") or c.is_empty():
				c = c2
	var problem := PkTransfer.copy_problem(c)
	if problem != "":
		_status.text = problem
		_done_loading()
		return
	_info.text = "Found the copy in %s (%d part%s, %s)." % [PkTransfer._short(String(c.dir)), int(c.count),
		"" if int(c.count) == 1 else "s", _mb(int(c.bytes))]
	_go.visible = false
	DisplayServer.screen_set_keep_on(true)
	var err := await _T.import_from(String(c.part1), c.parts)
	DisplayServer.screen_set_keep_on(false)
	if err != "":
		_status.text = err
		_done_loading()
		return
	_T.queue_free()
	_load.disabled = false
	_status.text = "The game files are in."
	_check()

func _done_loading() -> void:
	if _T != null and is_instance_valid(_T):
		_T.queue_free()
	_load.disabled = false
	_load.visible = true

## The system file picker (Android's own, through Godot); "" when cancelled or not available. No type filter: Godot turns
## "*.pkg" into one MIME type, and the copied parts may carry another (or none), which greys them out in the picker.
func _pick() -> String:
	if not DisplayServer.has_feature(DisplayServer.FEATURE_NATIVE_DIALOG_FILE):
		return ""
	var res := {"done": false, "path": ""}
	var cb := func(ok: bool, paths: PackedStringArray, _f: int):
		if ok and paths.size() > 0:
			res.path = paths[0]
		res.done = true
	if DisplayServer.file_dialog_show("Pick pokemon_game_part1.pkg", OS.get_system_dir(OS.SYSTEM_DIR_DOWNLOADS), "", false,
			DisplayServer.FILE_DIALOG_MODE_OPEN_FILE, PackedStringArray(), cb) != OK:
		return ""
	while not res.done and is_inside_tree():
		await get_tree().process_frame
	var p := String(res.path)
	if p != "" and not FileAccess.file_exists(p):
		return ""            # a place Godot couldn't turn into a readable path
	return p

func _toggle_pause() -> void:
	A.paused = not A.paused
	_pause.text = "Continue" if A.paused else "Pause"

var _done := 0
var _total := 0

func _on_progress(done: int, total: int) -> void:
	_done = done
	_total = total
	_bar.value = _got_bytes
	var secs := maxf(0.5, Time.get_ticks_msec() / 1000.0 - _t0)
	var rate := _got_bytes / secs
	var left := (_need_bytes - _got_bytes) / maxf(rate, 1.0)
	var state := ""
	if A.paused:
		state = "Paused.  "
	elif A.wifi_only and not PkAssets.on_wifi():
		state = "Waiting for Wi-Fi.  "
	var eta := ("  ·  about %d min left" % int(ceil(left / 60.0))) if _got_bytes > 0 and not A.paused else ""
	_status.text = "%s%s of %s  ·  %d / %d files%s" % [state, _mb(_got_bytes), _mb(_need_bytes), done, total, eta]

func _process(_dt: float) -> void:
	if _running and (A.paused or (A.wifi_only and Engine.get_process_frames() % 30 == 0 and not PkAssets.on_wifi())):
		_on_progress(_done, _total)

func _leave() -> void:
	DisplayServer.screen_set_keep_on(false)
	get_tree().change_scene_to_file(NEXT)
