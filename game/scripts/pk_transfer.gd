class_name PkTransfer
extends Node
## Moving the "Pokémon" app to a device with no internet (owner, 14 Dec 2026: a tablet with no connection).
##
## Copy out (on a device that has the game): "Copy the game to another device" writes into Download/PokemonTransfer/:
##   pokemon.apk                      the app (the release in the bucket, fetched now; else the installed package)
##   pokemon_game_part1.pkg, part2...  every game file, uncompressed (the files are PNG / glb / ogg, already packed),
##                                    split under PART_MAX so a FAT32 SD card (4 GB a file) takes them
## Before writing it fetches what the game only downloads when first needed, so the copy is complete: Pokémon models
## Let's Go doesn't have (Johto's own species: user://models), the portraits, and the few Platinum jingles the app
## plays (evolution, wins). Shiny models stay on demand: offline, a shiny follower whose model never downloaded is drawn
## with the normal one (pk_follower falls back).
##
## Copy in (on the tablet): the download screen's "Load game files from a file" asks for All files access (Android 11+
## won't let an app read a file another device or app put in Download without it; Android 10 and older ask for "Files and
## media" instead), then looks for the parts by itself on every storage volume (internal storage, SD cards, USB sticks:
## `find_copy_all`), each part on its own wherever it is, and only opens the system file picker when it finds none. It
## unpacks every part into the asset folder (PkAssets.dir(), the OBB folder) and user://, checking each asset against
## the manifest's sha1 as it's written. A save in the copy is restored only when the tablet has none.
## pkg_import (21 Dec 2026, owner: "doesn't load anything"): Godot 4.5's picker (FilePicker.kt) turns the picked document
## into a path only for MediaStore ids and primary-storage ids, so an SD card pick or a "raw:" Downloads id came back as
## nothing; the "*.pkg" filter became one MIME type the files may not carry; Android 10 and older never grant
## MANAGE_EXTERNAL_STORAGE, so the old wait ran out; and progress was emitted only when a byte count happened to land
## on a 32 MB boundary, so an import of thousands of small files could run without yielding a frame (Android's
## "not responding"). Now: the scan, no filter, the right permission per Android version, a frame at least every 60 ms.
##
## Format (OURS): each part = "PKGAME1\n", then records [u16 path length][path utf-8][u64 size][bytes]. Paths start
## with "A/" (the asset folder) or "U/" (user://). Part 1's first record is "index.json" {parts, files, bytes}.

const MAGIC := "PKGAME1\n"
const PART_MAX := 1536 * 1024 * 1024        # 1.5 GB a part
const CHUNK := 4 << 20
const NAME := "pokemon_game_part%d.pkg"
const APK_URL := "https://pub-dfcaaedee0214c4c9d3110a38de815f8.r2.dev/pokemon/pokemon.apk"
const USER_DIRS := ["models/v3/", "music/v1/", "portraits/v1/"]
const USER_FILES := ["wayfarer_save.json"]
const SONGS := ["seq_shinka", "seq_fanfa5", "seq_winpoke", "seq_wintrainer", "seq_ba_poke", "seq_ba_train", "seq_ba_gym"]
const PERM := "android.permission.MANAGE_EXTERNAL_STORAGE"
const PERM_OLD := "android.permission.READ_EXTERNAL_STORAGE"      # Android 10 and older
const PERM_OLD_W := "android.permission.WRITE_EXTERNAL_STORAGE"   # Android 10 and older, writing the copy
const SCAN_DEPTH := 4
const SCAN_MAX := 6000                      # folders looked at, at most
static var PART_RE := RegEx.create_from_string("^pokemon_game_part(\\d+)(?: ?\\(\\d+\\))?\\.pkg$")
static var search_roots: Array = []         # tests: where find_copy_all looks

signal status(text: String, done: float, total: float)

var cancelled := false
var user_root := "user://"          # tests: unpack the user:// part somewhere else
var skip_apk := false               # tests
var part_max := PART_MAX            # tests: smaller parts

## The shared Download folder's transfer folder.
static func out_dir() -> String:
	var d := OS.get_system_dir(OS.SYSTEM_DIR_DOWNLOADS)
	if d == "":
		d = OS.get_user_data_dir()
	return d.trim_suffix("/") + "/PokemonTransfer/"

## The device's Android API level (0 off Android). Godot's version alias reads "14 (SDK 34 build ...)".
static func sdk() -> int:
	if not OS.has_feature("android"):
		return 0
	var m := RegEx.create_from_string("SDK (\\d+)").search(OS.get_version_alias())
	return int(m.get_string(1)) if m else 30

## The permission that lets the app read files other apps / devices put in shared storage.
static func storage_perm(write := false) -> String:
	return PERM if sdk() >= 30 else (PERM_OLD_W if write else PERM_OLD)

static func has_storage(write := false) -> bool:
	if not OS.has_feature("android"):
		return true
	return OS.get_granted_permissions().has(storage_perm(write))

var _resumed := false
func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_RESUMED or what == NOTIFICATION_APPLICATION_FOCUS_IN:
		_resumed = true

## Asks for the permission (Android 11+ opens its "All files access" settings page, older ones a dialog); true once
## granted. Stops waiting soon after the user comes back without allowing it (or after 3 minutes).
func ensure_storage(write := false) -> bool:
	if has_storage(write):
		return true
	_resumed = false
	OS.request_permission(storage_perm(write))
	var t0 := Time.get_ticks_msec()
	var back_at := -1
	while Time.get_ticks_msec() - t0 < 180000:
		await get_tree().create_timer(0.25).timeout
		if has_storage(write):
			return true
		if _resumed and back_at < 0:
			back_at = Time.get_ticks_msec()
		if back_at >= 0 and Time.get_ticks_msec() - back_at > 2000:
			break
	return has_storage(write)

## What the screen should say when the permission isn't there.
static func storage_help() -> String:
	if sdk() >= 30:
		return "The app needs \"All files access\" to read the copy. Tap \"Load game files from a file\" again and switch it on for Pokémon (or: Settings › Apps › Pokémon › Permissions › Files › Allow management of all files)."
	return "The app needs access to files to read the copy. Tap \"Load game files from a file\" again and allow it (or: Settings › Apps › Pokémon › Permissions › Files and media)."

var _tick := 0
## A frame for the screen (and Android's watchdog) at least every 60 ms, with the progress.
func _breathe(text: String, done: float, total: float) -> void:
	if Time.get_ticks_msec() - _tick < 60:
		return
	status.emit(text, done, total)
	await get_tree().process_frame
	_tick = Time.get_ticks_msec()

# --- copy out ------------------------------------------------------------------------------------------------------------

## Fetch what the game downloads only when first needed (needs the internet; quietly skips what it can't get).
func prefetch() -> void:
	var dexes: Array = range(1, 252)
	var i := 0
	for dex in dexes:
		i += 1
		if cancelled:
			return
		status.emit("Getting Pokémon models… (%d / %d)" % [i, dexes.size()], i, dexes.size())
		ModelCache.prefer = "lge"
		var key := ModelCache.key_for(dex)
		if not ModelCache.has(key):
			await ModelCache.fetch(key)
		await Portraits.sheet(dex)
	for s in SONGS:
		status.emit("Getting music…", 0, 0)
		await Music._fetch(s)

## Every file to copy: [archive path, real path, size].
func files() -> Array:
	var out: Array = []
	_walk(PkAssets.dir(), "A/", out)
	for d in USER_DIRS:
		_walk("user://" + d, "U/" + d, out)
	for f in USER_FILES:
		if FileAccess.file_exists("user://" + f):
			out.append(["U/" + f, "user://" + f, _size("user://" + f)])
	return out

func _walk(dir: String, tag: String, out: Array) -> void:
	var d := DirAccess.open(dir)
	if d == null:
		return
	for f in d.get_files():
		if f.ends_with(".part") or f.ends_with(".new") or f.begins_with(".pk_write_test") or f == ".verified":
			continue
		out.append([tag + f, dir + f, _size(dir + f)])
	for s in d.get_directories():
		_walk(dir + s + "/", tag + s + "/", out)

static func _size(p: String) -> int:
	var f := FileAccess.open(p, FileAccess.READ)
	return f.get_length() if f else 0

## Writes the APK and the parts into `dst` (ends with "/"). Returns "" or what went wrong.
func export_to(dst: String) -> String:
	DirAccess.make_dir_recursive_absolute(dst)
	var d := DirAccess.open(dst)
	if d:
		for f in d.get_files():
			if f.begins_with("pokemon_game_part") or f == "pokemon.apk.part":
				d.remove(f)
	var apk_err := "" if skip_apk else await _copy_apk(dst + "pokemon.apk")
	var list := files()
	var total := 0
	for e in list:
		total += int(e[2])
	# parts: files in order, a new part when the next file would pass PART_MAX
	var parts: Array = [[]]
	var cur := 0
	for e in list:
		if cur > 0 and cur + int(e[2]) > part_max:
			parts.append([])
			cur = 0
		parts[-1].append(e)
		cur += int(e[2])
	var index := {"parts": parts.size(), "bytes": total, "files": list.size(), "version": Version.CODE}
	var done := 0
	for pi in parts.size():
		var f := FileAccess.open(dst + NAME % (pi + 1), FileAccess.WRITE)
		if f == null:
			return "Couldn't write to %s (error %d)." % [dst, FileAccess.get_open_error()]
		f.store_buffer(MAGIC.to_utf8_buffer())
		if pi == 0:
			_record_bytes(f, "index.json", JSON.stringify(index).to_utf8_buffer())
		for e in parts[pi]:
			if cancelled:
				return "Stopped."
			var src := FileAccess.open(e[1], FileAccess.READ)
			if src == null:
				continue
			var name: PackedByteArray = String(e[0]).to_utf8_buffer()
			f.store_16(name.size())
			f.store_buffer(name)
			f.store_64(src.get_length())
			while src.get_position() < src.get_length():
				var b := src.get_buffer(CHUNK)
				f.store_buffer(b)
				done += b.size()
				await _breathe("Copying the game files… part %d of %d" % [pi + 1, parts.size()], done, total)
		f.close()
	status.emit("Done.", total, total)
	return apk_err

func _record_bytes(f: FileAccess, name: String, bytes: PackedByteArray) -> void:
	var n := name.to_utf8_buffer()
	f.store_16(n.size())
	f.store_buffer(n)
	f.store_64(bytes.size())
	f.store_buffer(bytes)

## The app itself: the release in the bucket (this device is online), else the installed package file.
func _copy_apk(to: String) -> String:
	status.emit("Copying the app…", 0, 0)
	var http := HTTPRequest.new()
	http.download_file = to + ".part"
	http.timeout = 120
	add_child(http)
	var ok := http.request(APK_URL) == OK
	if ok:
		var r: Array = await http.request_completed
		ok = r[0] == HTTPRequest.RESULT_SUCCESS and int(r[1]) == 200
	http.queue_free()
	if ok:
		DirAccess.remove_absolute(to)
		DirAccess.rename_absolute(to + ".part", to)
		return ""
	DirAccess.remove_absolute(to + ".part")
	if OS.has_feature("android") and Engine.has_singleton("AndroidRuntime"):
		var act = Engine.get_singleton("AndroidRuntime").getActivity()
		var src := String(act.getPackageCodePath()) if act else ""
		if src != "" and DirAccess.copy_absolute(src, to) == OK:
			return ""
	return "The app itself couldn't be copied (no internet): copy its installer (pokemon.apk) over separately."

# --- copy in -------------------------------------------------------------------------------------------------------------

## A part's number from its file name (1 for "pokemon_game_part1.pkg", also "pokemon_game_part1 (1).pkg" as a phone
## renames a second download); 0 when it isn't one.
static func part_no(file: String) -> int:
	var m := PART_RE.search(file)
	return int(m.get_string(1)) if m else 0

## The index part 1 starts with ({parts, bytes, files, version}); {} when it isn't the game's part 1.
static func read_index(p: String) -> Dictionary:
	var f := FileAccess.open(p, FileAccess.READ)
	if f == null or f.get_length() < MAGIC.length() + 10:
		return {}
	if f.get_buffer(MAGIC.length()).get_string_from_utf8() != MAGIC:
		return {}
	var n := f.get_16()
	if f.get_buffer(n).get_string_from_utf8() != "index.json":
		return {}
	var size := f.get_64()
	if size <= 0 or size > 65536:
		return {}
	var j = JSON.parse_string(f.get_buffer(size).get_string_from_utf8())
	return j if j is Dictionary else {}

static func _is_part(p: String) -> bool:
	var f := FileAccess.open(p, FileAccess.READ)
	return f != null and f.get_length() >= MAGIC.length() and f.get_buffer(MAGIC.length()).get_string_from_utf8() == MAGIC

## Where find_copy_all looks: Download first, then every storage volume (internal storage, SD cards, USB sticks).
static func roots() -> Array:
	if not search_roots.is_empty():
		return search_roots
	var out: Array = []
	var dl := OS.get_system_dir(OS.SYSTEM_DIR_DOWNLOADS)
	if dl != "":
		out.append(dl.trim_suffix("/") + "/")
	if OS.has_feature("android"):
		out.append("/storage/emulated/0/")
		var d := DirAccess.open("/storage/")
		if d:
			for v in d.get_directories():
				if v != "emulated" and v != "self":
					out.append("/storage/%s/" % v)
		if Engine.has_singleton("AndroidRuntime"):             # the volumes Android names for this app
			var act = Engine.get_singleton("AndroidRuntime").getActivity()
			var dirs = act.getExternalFilesDirs(null) if act else null
			if dirs is Array:
				for f in dirs:
					if f != null:
						var p := String(f.getAbsolutePath())
						if p.contains("/Android/"):
							out.append(p.substr(0, p.find("/Android/")) + "/")
	else:
		out.append(OS.get_user_data_dir().trim_suffix("/") + "/")
	var seen := {}
	var uniq: Array = []
	for r in out:
		if not seen.has(r):
			seen[r] = true
			uniq.append(r)
	return uniq

## Looks for the copy everywhere it can read. Returns {} when there's no part 1 anywhere (with "stray": parts found
## without it), else {part1, dir, count, parts: [path or "" per part], missing: [part numbers], bytes}. Each part is
## looked for on its own: the folder part 1 is in first, then anywhere else (newest file of that number).
func find_copy_all() -> Dictionary:
	var found: Array = []                   # [n, path, modified]
	var seen := {}
	var visited := [0]
	for r in roots():
		await _scan(String(r), 0, found, seen, visited)
	var ones: Array = []
	for e in found:
		if int(e[0]) == 1 and not read_index(e[1]).is_empty():
			ones.append(e)
	if ones.is_empty():
		var stray: Array = []
		for e in found:
			stray.append(e[1])
		return {"stray": stray} if not stray.is_empty() else {}
	# the copy to use: the one whose parts are all in its own folder, else the newest part 1
	var best: Array = []
	var best_score := -1.0
	for o in ones:
		var idx := read_index(o[1])
		var count := int(idx.get("parts", 1))
		var here := 0
		for e in found:
			if e[1].get_base_dir() == o[1].get_base_dir() and int(e[0]) <= count:
				here += 1
		var score := (1e12 if here >= count else 0.0) + float(o[2])
		if score > best_score:
			best_score = score
			best = o
	var dir: String = best[1].get_base_dir() + "/"
	var idx2 := read_index(best[1])
	var count2 := int(idx2.get("parts", 1))
	var parts: Array = []
	var missing: Array = []
	for i in range(1, count2 + 1):
		var pick := ""
		var pick_t := -1
		for e in found:
			if int(e[0]) != i or not _is_part(e[1]):
				continue
			var same: bool = e[1].get_base_dir() + "/" == dir
			var t: int = int(e[2]) + (1 << 40 if same else 0)
			if t > pick_t:
				pick_t = t
				pick = e[1]
		parts.append(pick)
		if pick == "":
			missing.append(i)
	return {"part1": best[1], "dir": dir, "count": count2, "parts": parts, "missing": missing,
		"bytes": int(idx2.get("bytes", 0))}

func _scan(dir: String, depth: int, found: Array, seen: Dictionary, visited: Array) -> void:
	if visited[0] >= SCAN_MAX:
		return
	visited[0] += 1
	if visited[0] % 40 == 0:
		await _breathe("Looking for the game copy on this device… (%d folders)" % visited[0], 0, 0)
	var d := DirAccess.open(dir)
	if d == null:
		return
	d.include_hidden = false
	for f in d.get_files():
		var n := part_no(f)
		if n > 0 and not seen.has(dir + f):
			seen[dir + f] = true
			found.append([n, dir + f, FileAccess.get_modified_time(dir + f)])
	if depth >= SCAN_DEPTH:
		return
	for s in d.get_directories():
		if s.begins_with(".") or s == "Android" or s == "LOST.DIR":
			continue
		await _scan(dir + s + "/", depth + 1, found, seen, visited)

## The copy a picked file belongs to (any part): its folder first, then the scan for parts not there.
func copy_at(picked: String) -> Dictionary:
	var dir := picked.get_base_dir() + "/"
	var keep := search_roots
	search_roots = [dir]
	var c := await find_copy_all()
	search_roots = keep
	if not c.has("part1") or not (c.missing as Array).is_empty():
		var wide := await find_copy_all()           # part 1 / the rest may be elsewhere (another card)
		if wide.has("part1") and (not c.has("part1") or wide.part1 == c.part1):
			c = wide
	return c

## The parts next to `any_part` (tests, old callers): [] when part 1 isn't there.
static func parts_from(any_part: String) -> Array:
	var dir := any_part.get_base_dir() + "/"
	var idx := read_index(dir + NAME % 1)
	if idx.is_empty():
		return []
	var out: Array = []
	for i in int(idx.get("parts", 1)):
		out.append(dir + NAME % (i + 1))
	return out

## A plain sentence for a copy that can't be loaded as it is ("" when it can).
static func copy_problem(c: Dictionary) -> String:
	if c.is_empty():
		return "Couldn't find the game copy on this device. Copy the whole PokemonTransfer folder (pokemon_game_part1.pkg and the other parts) into Download, then tap \"Load game files from a file\" again."
	if not c.has("part1"):
		return "Found %s but not pokemon_game_part1.pkg, which the copy starts with. Copy it over too, next to the others." % _names(c.get("stray", []))
	if not (c.missing as Array).is_empty():
		var names: Array = []
		for n in c.missing:
			names.append(NAME % int(n))
		return "The copy has %d parts, but %s %s not on this device. Copy %s into %s, then try again." % [int(c.count),
			", ".join(names), "is" if names.size() == 1 else "are", "it" if names.size() == 1 else "them", _short(String(c.dir))]
	return ""

static func _names(paths: Array) -> String:
	var n: Array = []
	for p in paths.slice(0, 3):
		n.append(String(p).get_file())
	return ", ".join(n) + (" and others" if paths.size() > 3 else "")

## "Download/PokemonTransfer" for a path in shared storage.
static func _short(dir: String) -> String:
	var d := dir.trim_suffix("/")
	for pre in ["/storage/emulated/0/", "/sdcard/"]:
		if d.begins_with(pre):
			return d.substr(pre.length())
	return d

## Unpacks every part into the asset folder and user://. `parts` = every part's path in order (find_copy_all's), else the
## parts next to `any_part`. Returns "" or what went wrong (missing parts, a bad file, no room).
func import_from(any_part: String, parts: Array = []) -> String:
	if parts.is_empty():
		parts = parts_from(any_part)
	if parts.is_empty():
		return "That isn't the game's copy (pick pokemon_game_part1.pkg)."
	for p in parts:
		if String(p) == "" or not FileAccess.file_exists(p):
			return "%s is missing: copy every part over." % (String(p).get_file() if String(p) != "" else "A part")
		if FileAccess.open(p, FileAccess.READ) == null:
			return "Couldn't open %s (error %d): the app may not have access to files." % [String(p).get_file(), FileAccess.get_open_error()]
	var total := 0
	for p in parts:
		total += _size(p)
	var free := PkAssets.free_space()
	if free >= 0 and free < total + (64 << 20):
		return "Not enough free space: the game needs %d MB, this device has %d MB free." % [(total >> 20) + 64, free >> 20]
	_tick = 0
	status.emit("Loading the game files… part 1 of %d" % parts.size(), 0, total)
	var done := 0
	var bad: Array = []
	var assets := PkAssets.dir()
	var manifest := {}
	var hashes := {}
	DirAccess.remove_absolute(assets + ".verified")
	for pi in parts.size():
		var f := FileAccess.open(parts[pi], FileAccess.READ)
		if f == null:
			return "Couldn't read %s." % parts[pi].get_file()
		if f.get_buffer(MAGIC.length()).get_string_from_utf8() != MAGIC:
			return "%s isn't part of the game's copy." % parts[pi].get_file()
		while f.get_position() < f.get_length():
			if cancelled:
				return "Stopped."
			var n := f.get_16()
			var name := f.get_buffer(n).get_string_from_utf8()
			var size := f.get_64()
			var dst := ""
			if name.begins_with("A/"):
				dst = assets + name.substr(2)
			elif name.begins_with("U/"):
				dst = user_root + name.substr(2)
				if USER_FILES.has(name.substr(2)) and FileAccess.file_exists(dst):
					dst = ""                   # a save already here stays
			if name.contains("..") or dst == "":
				f.seek(f.get_position() + size)
				done += size
				await _breathe("Loading the game files… part %d of %d" % [pi + 1, parts.size()], done, total)
				continue
			DirAccess.make_dir_recursive_absolute(dst.get_base_dir())
			var o := FileAccess.open(dst + ".part", FileAccess.WRITE)
			if o == null:
				return "Couldn't write %s (error %d). Is there enough free space?" % [dst, FileAccess.get_open_error()]
			var h := HashingContext.new()
			h.start(HashingContext.HASH_SHA1)
			var left := size
			while left > 0:
				var b := f.get_buffer(mini(CHUNK, left))
				if b.is_empty():
					o.close()
					return "%s ends early: copy it again." % parts[pi].get_file()
				o.store_buffer(b)
				h.update(b)
				left -= b.size()
				done += b.size()
				await _breathe("Loading the game files… part %d of %d" % [pi + 1, parts.size()], done, total)
			o.close()
			DirAccess.remove_absolute(dst)
			DirAccess.rename_absolute(dst + ".part", dst)
			if name.begins_with("A/"):
				hashes[name.substr(2)] = h.finish().hex_encode()
				if name == "A/manifest.json":
					var j = JSON.parse_string(FileAccess.get_file_as_string(dst))
					manifest = j if j is Dictionary else {}
	# every asset against the manifest's sha1
	status.emit("Checking the files…", total, total)
	await get_tree().process_frame
	var want: Dictionary = manifest.get("files", {})
	for rel in want:
		if PkAssets.on_demand(rel):
			continue
		if String(hashes.get(rel, "")) != String(want[rel].get("sha1", "")):
			bad.append(rel)
	if want.is_empty():
		return "The copy has no manifest: make a new copy on the other device."
	if not bad.is_empty():
		return "%d files are missing or damaged (first: %s). Make a new copy on the other device." % [bad.size(), bad[0]]
	var v := FileAccess.open(assets + ".verified", FileAccess.WRITE)
	if v:
		v.store_string("ok")
	status.emit("Done.", total, total)
	return ""
