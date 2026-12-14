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
## won't let an app read a file another device or app put in Download without it), opens the system file picker, and
## unpacks every part into the asset folder (PkAssets.dir(), the OBB folder) and user://, checking each asset against
## the manifest's sha1 as it's written. A save in the copy is restored only when the tablet has none.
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

signal status(text: String, done: float, total: float)

var cancelled := false
var user_root := "user://"          # tests: unpack the user:// part somewhere else
var skip_apk := false               # tests

## The shared Download folder's transfer folder.
static func out_dir() -> String:
	var d := OS.get_system_dir(OS.SYSTEM_DIR_DOWNLOADS)
	if d == "":
		d = OS.get_user_data_dir()
	return d.trim_suffix("/") + "/PokemonTransfer/"

static func has_storage() -> bool:
	if not OS.has_feature("android"):
		return true
	return OS.get_granted_permissions().has(PERM)

## Asks for All files access (Android opens its settings page for it); true once granted.
func ensure_storage() -> bool:
	if has_storage():
		return true
	OS.request_permission(PERM)
	for i in 600:                       # the user is on the settings page: up to 2 minutes
		await get_tree().create_timer(0.2).timeout
		if has_storage():
			return true
	return has_storage()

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
		if cur > 0 and cur + int(e[2]) > PART_MAX:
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
				if done % (32 << 20) < CHUNK:
					status.emit("Copying the game files… part %d of %d" % [pi + 1, parts.size()], done, total)
					await get_tree().process_frame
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

## The parts next to `first` (any part's path); [] when part 1 isn't there.
static func parts_from(any_part: String) -> Array:
	var dir := any_part.get_base_dir() + "/"
	if not FileAccess.file_exists(dir + NAME % 1):
		return []
	var f := FileAccess.open(dir + NAME % 1, FileAccess.READ)
	if f == null or f.get_buffer(MAGIC.length()).get_string_from_utf8() != MAGIC:
		return []
	var n := f.get_16()
	f.get_buffer(n)
	var size := f.get_64()
	var j = JSON.parse_string(f.get_buffer(size).get_string_from_utf8())
	var count := int(j.get("parts", 1)) if j is Dictionary else 1
	var out: Array = []
	for i in count:
		out.append(dir + NAME % (i + 1))
	return out

## Somewhere a copy could be without the picker: Download/PokemonTransfer, Download.
static func find_copy() -> String:
	for d in [out_dir(), OS.get_system_dir(OS.SYSTEM_DIR_DOWNLOADS).trim_suffix("/") + "/"]:
		if FileAccess.file_exists(d + NAME % 1):
			return d + NAME % 1
	return ""

## Unpacks every part into the asset folder and user://. Returns "" or what went wrong (missing parts, a bad file).
func import_from(any_part: String) -> String:
	var parts := parts_from(any_part)
	if parts.is_empty():
		return "That isn't the game's copy (pick pokemon_game_part1.pkg)."
	for p in parts:
		if not FileAccess.file_exists(p):
			return "%s is missing: put every part in the same folder." % p.get_file()
	var total := 0
	for p in parts:
		total += _size(p)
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
				if done % (32 << 20) < CHUNK:
					status.emit("Loading the game files… part %d of %d" % [pi + 1, parts.size()], done, total)
					await get_tree().process_frame
			o.close()
			DirAccess.remove_absolute(dst)
			DirAccess.rename_absolute(dst + ".part", dst)
			if name.begins_with("A/"):
				hashes[name.substr(2)] = h.finish().hex_encode()
				if name == "A/manifest.json":
					var j = JSON.parse_string(FileAccess.get_file_as_string(dst))
					manifest = j if j is Dictionary else {}
	# every asset against the manifest's sha1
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
