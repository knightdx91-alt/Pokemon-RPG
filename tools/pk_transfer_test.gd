extends SceneTree
## The offline copy (PkTransfer): export everything here, import it into a fresh asset folder, check every file.
##   xvfb-run -a ~/tools/godot --headless --path game -s ../tools/pk_transfer_test.gd -- export <out dir>
##   xvfb-run -a ~/tools/godot --headless --path game -s ../tools/pk_transfer_test.gd -- import <out dir> <fresh dir> <user dir>
##   ... -- export <out dir> <part MB> [<asset dir>]   (smaller parts, for the find test; the asset dir's files must
##        match its manifest.json, or the import rightly refuses them)
##   ... -- find <report> <fresh dir> <user dir> <root> [<root> ...]
##        (pkg_import: the parts are looked for under the roots, each on its own; then imported. Also checks the messages
##        for a missing part, no part 1 and no copy at all, by renaming files under the roots and putting them back.)
##   unshare -n xvfb-run ... -- screen <empty dir> <report> <root> [<root> ...]
##        (the download screen with no internet: tap "Load game files from a file", the parts are found under the roots,
##        progress shows, then the game starts; pictures next to the report)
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
		if a.size() > 2:
			T.part_max = int(a[2]) << 20
		if a.size() > 3:                       # export from this asset folder instead
			load("res://scripts/pk_assets.gd").use_dir(a[3])
		var t0 := Time.get_ticks_msec()
		var err: String = await T.export_to(a[1].trim_suffix("/") + "/")
		print("export: '%s' in %.0f s" % [err, (Time.get_ticks_msec() - t0) / 1000.0])
		quit(0 if err == "" else 1)
	elif a[0] == "screen":
		rep = FileAccess.open(a[2], FileAccess.WRITE)
		load("res://scripts/pk_assets.gd").use_dir(a[1])
		load("res://scripts/pk_transfer.gd").search_roots = Array(a.slice(3))
		root.size = Vector2i(1280, 720)
		change_scene_to_file("res://scenes/pk_download.tscn")
		var t0 := Time.get_ticks_msec()
		while Time.get_ticks_msec() - t0 < 30000:
			await process_frame
			if current_scene and current_scene.get("_load") != null and current_scene._load.visible:
				break
		var sc = current_scene
		_say(("PASS" if sc and sc._load.visible else "FAIL") + "  offline with no files, the screen offers \"Load game files from a file\"")
		root.get_viewport().get_texture().get_image().save_png(a[2].get_base_dir() + "/screen_0_offline.png")
		sc._load.pressed.emit()                  # the tap
		var shot := false
		var seen_progress := false
		t0 = Time.get_ticks_msec()
		while Time.get_ticks_msec() - t0 < 600000:
			await process_frame
			if current_scene != sc:
				break
			var tx := String(sc._status.text)
			if tx.begins_with("Loading the game files") and sc._bar.value > sc._bar.max_value * 0.3:
				seen_progress = true
				if not shot:
					shot = true
					root.get_viewport().get_texture().get_image().save_png(a[2].get_base_dir() + "/screen_1_loading.png")
			if tx == "The game files are in.":
				root.get_viewport().get_texture().get_image().save_png(a[2].get_base_dir() + "/screen_2_done.png")
		var at_title := current_scene != null and String(current_scene.scene_file_path).ends_with("pk_title.tscn")
		_say(("PASS" if seen_progress else "FAIL") + "  the bar and the status show the import's progress")
		_say(("PASS" if at_title else "FAIL") + "  after the import the game starts (%s)" % (String(sc._status.text) if not at_title else "title"))
		quit()
	elif a[0] == "find":
		rep = FileAccess.open(a[1], FileAccess.WRITE)
		var PT = load("res://scripts/pk_transfer.gd")
		PT.search_roots = Array(a.slice(4))
		var c: Dictionary = await T.find_copy_all()
		var ok: bool = c.has("part1") and (c.missing as Array).is_empty() and (c.parts as Array).size() == int(c.count)
		_say(("PASS" if ok else "FAIL") + "  every part found on its own (%d parts: %s)" % [int(c.get("count", 0)), str(c.get("parts", []))])
		_say(("PASS" if PT.copy_problem(c) == "" else "FAIL") + "  nothing to complain about: '%s'" % PT.copy_problem(c))
		# a part missing
		if int(c.get("count", 0)) >= 2:
			var p2: String = c.parts[1]
			DirAccess.rename_absolute(p2, p2 + ".away")
			var c2: Dictionary = await T.find_copy_all()
			var msg: String = PT.copy_problem(c2)
			_say(("PASS" if msg.contains("pokemon_game_part2.pkg") else "FAIL") + "  a missing part is named: '%s'" % msg)
			DirAccess.rename_absolute(p2 + ".away", p2)
		# no part 1
		var p1: String = c.part1
		DirAccess.rename_absolute(p1, p1 + ".away")
		var c3: Dictionary = await T.find_copy_all()
		var msg3: String = PT.copy_problem(c3)
		_say(("PASS" if msg3.contains("pokemon_game_part1.pkg") and not c3.has("part1") else "FAIL") + "  no part 1: '%s'" % msg3)
		DirAccess.rename_absolute(p1 + ".away", p1)
		# nowhere
		var keep: Array = PT.search_roots
		PT.search_roots = [a[2].trim_suffix("/") + "/"]
		var c4: Dictionary = await T.find_copy_all()
		var msg4: String = PT.copy_problem(c4)
		_say(("PASS" if c4.is_empty() and msg4.begins_with("Couldn't find") else "FAIL") + "  no copy at all: '%s'" % msg4)
		PT.search_roots = keep
		# the picked-file path: any part, the rest found from it
		var c5: Dictionary = await T.copy_at(c.parts[c.parts.size() - 1])
		_say(("PASS" if c5.has("part1") and (c5.missing as Array).is_empty() else "FAIL") + "  picking any part finds the rest (%s)" % str(c5.get("missing", "?")))
		# the import, with progress
		load("res://scripts/pk_assets.gd").use_dir(a[2])
		T.user_root = a[3].trim_suffix("/") + "/"
		var ticks := [0, 0.0]
		var t_last := [Time.get_ticks_msec(), 0]
		T.status.connect(func(_s, d, _tot):
			ticks[0] += 1
			ticks[1] = d
			var now := Time.get_ticks_msec()
			t_last[1] = maxi(t_last[1], now - t_last[0])
			t_last[0] = now)
		var t0 := Time.get_ticks_msec()
		var err: String = await T.import_from(c.part1, c.parts)
		var secs := (Time.get_ticks_msec() - t0) / 1000.0
		_say(("PASS" if err == "" else "FAIL") + "  the import loads every part and checks every file ('%s', %.0f s)" % [err, secs])
		_say(("PASS" if ticks[0] > secs * 4 and t_last[1] < 2000 else "FAIL") + "  progress shows all along (%d updates, longest gap %d ms)" % [ticks[0], t_last[1]])
		quit()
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
