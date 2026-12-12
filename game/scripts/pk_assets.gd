class_name PkAssets
extends Node
## The "Pokémon" app's converted Let's Go assets (tools/lge_field.py and friends): maps, textures, characters, Pokémon
## models, music, sounds. They live in the public bucket under pokemon/assets/v<N>/ (never in the repo), listed in its
## manifest.json (size + sha1 per file).
##
## Where they're kept (owner, 12 Dec 2026: "an OBB"): on Android the app's own OBB folder, Android/obb/com.pokemon.world/
## (Context.getObbDir(); an app may write its own OBB folder without any permission), reached through Godot's AndroidRuntime
## + JavaClassWrapper. If that can't be had, the app's external files folder (getExternalFilesDir), else user://. Files an
## older version left in user://pk/v<N>/ are moved over on first start, so nobody downloads twice. Elsewhere: user://pk/v<N>/.
## The first-start download screen (scenes/pk_download.tscn) uses plan() / download(); the field only reads.
## Made by the app's scenes (not an autoload, so The Wayfarer's Road never loads it).

const VERSION := 1
const BASE := "https://pub-dfcaaedee0214c4c9d3110a38de815f8.r2.dev/pokemon/assets/v%d/" % VERSION
const OLD_DIR := "user://pk/v%d/" % VERSION
const PARALLEL := 4

## Tests (tools/pk_playtest.gd, pk_tour.gd) set this: use the files already there and the local manifest, never the
## bucket (the published release would replace freshly converted local files).
static var offline := false
static var _dir := ""
static var where := ""            # "obb", "external", "user" (for the notes / the download screen)

signal progress(done: int, total: int)
signal file_done(rel: String, bytes: int)

var manifest: Dictionary = {}
var _tex := {}
var _glb := {}
var paused := false
var wifi_only := false

## Tests: put the assets somewhere else (before anything calls dir()).
static func use_dir(p: String) -> void:
	_dir = p.trim_suffix("/") + "/"
	where = "test"
	DirAccess.make_dir_recursive_absolute(_dir)

## The folder the assets live in (ends with "/").
static func dir() -> String:
	if _dir != "":
		return _dir
	_dir = OLD_DIR
	where = "user"
	if OS.has_feature("android"):
		var p := _android_dir()
		if p != "":
			_dir = p.trim_suffix("/") + "/pk/v%d/" % VERSION
			_migrate()
	DirAccess.make_dir_recursive_absolute(_dir)
	return _dir

static func _android_dir() -> String:
	if not Engine.has_singleton("AndroidRuntime"):
		return ""
	var rt = Engine.get_singleton("AndroidRuntime")
	var act = rt.getActivity() if rt else null
	if act == null:
		return ""
	var f = act.getObbDir()
	if f != null:
		var p := String(f.getAbsolutePath())
		DirAccess.make_dir_recursive_absolute(p)
		if p != "" and DirAccess.dir_exists_absolute(p) and _writable(p):
			where = "obb"
			return p
	f = act.getExternalFilesDir(null)
	if f != null:
		var p2 := String(f.getAbsolutePath())
		if p2 != "" and _writable(p2):
			where = "external"
			return p2
	return ""

static func _writable(p: String) -> bool:
	var t := p.trim_suffix("/") + "/.pk_write_test"
	var f := FileAccess.open(t, FileAccess.WRITE)
	if f == null:
		return false
	f.close()
	DirAccess.remove_absolute(t)
	return true

## Files an older version downloaded into user://pk/v<N>/ move to the new folder (copied then removed: they're on
## different storage, so a rename can fail).
static func _migrate() -> void:
	if _dir == OLD_DIR or not FileAccess.file_exists(OLD_DIR + "manifest.json"):
		return
	var moved := _move_tree(OLD_DIR, _dir)
	print("PkAssets: moved %d files from %s to %s" % [moved, OLD_DIR, _dir])

static func _move_tree(src: String, dst: String) -> int:
	var n := 0
	DirAccess.make_dir_recursive_absolute(dst)
	var d := DirAccess.open(src)
	if d == null:
		return 0
	for f in d.get_files():
		if not FileAccess.file_exists(dst + f) and DirAccess.rename_absolute(src + f, dst + f) != OK:
			if DirAccess.copy_absolute(src + f, dst + f) != OK:
				continue
		DirAccess.remove_absolute(src + f)
		n += 1
	for sub in d.get_directories():
		n += _move_tree(src + sub + "/", dst + sub + "/")
	DirAccess.remove_absolute(src)
	return n

func _ready() -> void:
	dir()

func path(rel: String) -> String:
	return dir() + rel

## Free space where the files go (bytes).
static func free_space() -> int:
	var d := DirAccess.open(dir())
	return d.get_space_left() if d else -1

## On Wi-Fi now? (Android: ConnectivityManager through JavaClassWrapper; true elsewhere or when it can't tell.)
static func on_wifi() -> bool:
	if not OS.has_feature("android") or not Engine.has_singleton("AndroidRuntime"):
		return true
	var act = Engine.get_singleton("AndroidRuntime").getActivity()
	if act == null:
		return true
	var cm = act.getSystemService("connectivity")
	if cm == null:
		return true
	var net = cm.getActiveNetwork()
	if net == null:
		return false
	var caps = cm.getNetworkCapabilities(net)
	if caps == null:
		return false
	return bool(caps.hasTransport(1)) or bool(caps.hasTransport(3))      # TRANSPORT_WIFI, TRANSPORT_ETHERNET

func _have(rel: String) -> bool:
	if not FileAccess.file_exists(dir() + rel):
		return false
	var want: Dictionary = manifest.get("files", {}).get(rel, {})
	if want.is_empty():
		return true
	var f := FileAccess.open(dir() + rel, FileAccess.READ)
	return f != null and f.get_length() == int(want.get("size", -1))

## The manifest (fresh from the bucket when online, else the cached one). False if neither exists.
func load_manifest() -> bool:
	var ok := false if offline else await _download("manifest.json.new", true, "manifest.json")
	if ok:
		var fresh := FileAccess.get_file_as_string(dir() + "manifest.json.new")
		if fresh != FileAccess.get_file_as_string(dir() + "manifest.json"):
			DirAccess.remove_absolute(dir() + ".verified")      # a new release: every file is checked again
		DirAccess.remove_absolute(dir() + "manifest.json")
		DirAccess.rename_absolute(dir() + "manifest.json.new", dir() + "manifest.json")
	if not FileAccess.file_exists(dir() + "manifest.json"):
		return false
	var j = JSON.parse_string(FileAccess.get_file_as_string(dir() + "manifest.json"))
	manifest = j if typeof(j) == TYPE_DICTIONARY else {}
	return not manifest.is_empty()

## Which files need fetching: missing, the wrong size, or (`check`, once per release) the wrong sha1. Calls `on_check`
## (done, total) while hashing. Returns [rel, ...].
func plan(check := false, on_check := Callable()) -> Array:
	var want: Array = []
	var files: Dictionary = manifest.get("files", {})
	var verify := check and not FileAccess.file_exists(dir() + ".verified")
	var i := 0
	for rel in files:
		i += 1
		if on_demand(rel):
			continue
		if not _have(rel):
			want.append(rel)
		elif verify and _sha1(dir() + rel) != String(files[rel].get("sha1", "")):
			want.append(rel)
		if verify and i % 20 == 0:
			if on_check.is_valid():
				on_check.call(i, files.size())
			await get_tree().process_frame
	if verify and want.is_empty():
		var f := FileAccess.open(dir() + ".verified", FileAccess.WRITE)
		if f:
			f.store_string("ok")
	return want

## Files fetched only when needed, not on the download screen: shiny Pokémon models (models/<dex>_0s.*; ModelCache
## downloads one the first time a shiny is met).
static func on_demand(rel: String) -> bool:
	return rel.begins_with("models/") and rel.get_basename().ends_with("s")

func bytes_of(rels: Array) -> int:
	var n := 0
	var files: Dictionary = manifest.get("files", {})
	for r in rels:
		n += int(files.get(r, {}).get("size", 0))
	return n

static func _sha1(p: String) -> String:
	var f := FileAccess.open(p, FileAccess.READ)
	if f == null:
		return ""
	var h := HashingContext.new()
	h.start(HashingContext.HASH_SHA1)
	while f.get_position() < f.get_length():
		h.update(f.get_buffer(1 << 20))
	return h.finish().hex_encode()

## Every file whose path starts with one of the prefixes (e.g. "town001/", "tex/", "chara/").
func fetch(prefixes: Array) -> bool:
	var want: Array = []
	for rel in manifest.get("files", {}):
		for p in prefixes:
			if String(rel).begins_with(p) and not _have(rel):
				want.append(rel)
				break
	if offline:
		want.clear()
	return await download(want)

## Fetch these files, PARALLEL at a time, each checked against its sha1 before it's kept (a bad or dropped one is
## fetched again, up to 3 times). Honours `paused` and `wifi_only` (waits). Returns true when all arrived.
func download(want: Array) -> bool:
	var queue := want.duplicate()
	var total := queue.size()
	var st := {"done": 0, "failed": 0, "running": 0}
	var tries := {}
	progress.emit(0, total)
	while (not queue.is_empty() or int(st.running) > 0) and is_inside_tree():
		if paused or (wifi_only and not on_wifi()) or queue.is_empty() or int(st.running) >= PARALLEL:
			await get_tree().create_timer(0.2).timeout
			continue
		var rel: String = queue.pop_front()
		st.running += 1
		_fetch_one(rel, func(ok: bool):
			st.running -= 1
			if ok:
				st.done += 1
				file_done.emit(rel, int(manifest.get("files", {}).get(rel, {}).get("size", 0)))
				progress.emit(int(st.done), total)
			else:
				tries[rel] = int(tries.get(rel, 0)) + 1
				if tries[rel] < 3:
					queue.append(rel)
				else:
					st.failed += 1)
	return int(st.failed) == 0 and int(st.done) == total

func _fetch_one(rel: String, cb: Callable) -> void:
	var ok := await _download(rel)
	if ok:
		var want := String(manifest.get("files", {}).get(rel, {}).get("sha1", ""))
		if want != "" and _sha1(dir() + rel) != want:
			DirAccess.remove_absolute(dir() + rel)
			ok = false
	cb.call(ok)

func _download(rel: String, quiet := false, remote := "") -> bool:
	var dst := dir() + rel
	DirAccess.make_dir_recursive_absolute(dst.get_base_dir())
	var http := HTTPRequest.new()
	http.timeout = 60
	add_child(http)
	http.download_file = dst + ".part"
	var r_rel := remote if remote != "" else rel
	http.request(BASE + r_rel + ("?t=%d" % Time.get_unix_time_from_system() if r_rel == "manifest.json" else ""))
	var r: Array = await http.request_completed
	http.queue_free()
	if r[0] != HTTPRequest.RESULT_SUCCESS or int(r[1]) != 200:
		DirAccess.remove_absolute(dst + ".part")
		if not quiet:
			push_warning("PkAssets: couldn't download " + rel)
		return false
	DirAccess.remove_absolute(dst)
	DirAccess.rename_absolute(dst + ".part", dst)
	return true

## A texture from tex/<name>.png (mipmapped), cached.
func tex(name: String) -> Texture2D:
	if _tex.has(name):
		return _tex[name]
	var p := dir() + "tex/" + name + ".png"
	var img := Image.load_from_file(p) if FileAccess.file_exists(p) else null
	var t: Texture2D = null
	if img:
		img.generate_mipmaps()
		t = ImageTexture.create_from_image(img)
	_tex[name] = t
	return t

## A glb as a fresh scene (GLTFDocument at run time).
func glb(rel: String) -> Node3D:
	if not FileAccess.file_exists(dir() + rel):
		return null
	var doc := GLTFDocument.new()
	var st := GLTFState.new()
	if doc.append_from_file(dir() + rel, st) != OK:
		return null
	var n := doc.generate_scene(st)
	return n as Node3D
