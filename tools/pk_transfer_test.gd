extends SceneTree
## The offline copy (PkTransfer): export everything here, import it into a fresh asset folder, check every file.
##   xvfb-run -a ~/tools/godot --headless --path game -s ../tools/pk_transfer_test.gd -- export <out dir>
##   xvfb-run -a ~/tools/godot --headless --path game -s ../tools/pk_transfer_test.gd -- import <out dir> <fresh dir> <user dir>
##   unshare -n xvfb-run -a ~/tools/godot --path game -s ../tools/pk_transfer_test.gd -- offline <fresh dir> <report>
## (offline: no network at all; the download screen must go straight to the title, then a field must load)
var a: PackedStringArray
var n := 0
var t := 0.0
var rep: FileAccess

func _initialize() -> void:
	a = OS.get_cmdline_user_args()

func _process(dt: float) -> bool:
	n += 1
	t += dt
	if n == 2:
		_run()
	return false

func _say(s: String) -> void:
	print(s)
	if rep:
		rep.store_line(s)
		rep.flush()

func _run() -> void:
	var T = load("res://scripts/pk_transfer.gd").new()
	root.add_child(T)
	T.status.connect(func(s, d, tot): if Engine.get_process_frames() % 30 == 0: print(s, " ", int(d) >> 20, "/", int(tot) >> 20, " MB"))
	if a[0] == "export":
		T.skip_apk = true
		var t0 := Time.get_ticks_msec()
		var err: String = await T.export_to(a[1].trim_suffix("/") + "/")
		print("export: '%s' in %.0f s" % [err, (Time.get_ticks_msec() - t0) / 1000.0])
		quit(0 if err == "" else 1)
	elif a[0] == "import":
		load("res://scripts/pk_assets.gd").use_dir(a[2])
		T.user_root = a[3].trim_suffix("/") + "/"
		var t0 := Time.get_ticks_msec()
		var err: String = await T.import_from(a[1].trim_suffix("/") + "/pokemon_game_part1.pkg")
		print("import: '%s' in %.0f s" % [err, (Time.get_ticks_msec() - t0) / 1000.0])
		quit(0 if err == "" else 1)
	elif a[0] == "offline":
		rep = FileAccess.open(a[2], FileAccess.WRITE)
		load("res://scripts/pk_assets.gd").use_dir(a[1])
		change_scene_to_file("res://scenes/pk_download.tscn")
		var t0 := Time.get_ticks_msec()
		while Time.get_ticks_msec() - t0 < 60000:
			await process_frame
			if current_scene and String(current_scene.scene_file_path).ends_with("pk_title.tscn"):
				break
		var at_title := current_scene != null and String(current_scene.scene_file_path).ends_with("pk_title.tscn")
		_say(("PASS" if at_title else "FAIL") + "  offline, the download screen goes straight to the title (%.1f s)" % ((Time.get_ticks_msec() - t0) / 1000.0))
		if not at_title and current_scene and current_scene.get("_status"):
			_say("      download screen says: " + String(current_scene._info.text) + " / " + String(current_scene._status.text))
		root.get_viewport().get_texture().get_image().save_png(a[2].get_base_dir() + "/offline_title.png")
		var F = load("res://scripts/pk_field.gd")
		F.region = "johto"
		F.start = {"gender": "boy", "map": "world", "region": "johto"}
		change_scene_to_file("res://scenes/pk_field.tscn")
		t0 = Time.get_ticks_msec()
		while Time.get_ticks_msec() - t0 < 90000:
			await process_frame
			if current_scene and current_scene.get("_ready_done") == true:
				break
		var ok: bool = current_scene != null and current_scene.get("_ready_done") == true
		for i in 30:
			await process_frame
		_say(("PASS" if ok else "FAIL") + "  offline, a Johto field loads (%d chunks)" % (current_scene.chunks.size() if ok else 0))
		root.get_viewport().get_texture().get_image().save_png(a[2].get_base_dir() + "/offline_johto.png")
		quit()
