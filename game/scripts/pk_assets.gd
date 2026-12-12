class_name PkAssets
extends Node
## The "Pokémon" app's converted Let's Go assets (tools/lge_field.py): maps, textures, characters. They live in the public
## bucket under pokemon/assets/v<N>/ (never in the repo), listed in its manifest.json (size + sha1 per file), and are
## downloaded the first time into user://pk/v<N>/. A file whose size differs from the manifest is fetched again.
## Made by the app's scenes (not an autoload, so The Wayfarer's Road never loads it).

const VERSION := 1
const BASE := "https://pub-dfcaaedee0214c4c9d3110a38de815f8.r2.dev/pokemon/assets/v%d/" % VERSION
const DIR := "user://pk/v%d/" % VERSION

signal progress(done: int, total: int)

var manifest: Dictionary = {}
## Tests (tools/pk_playtest.gd, pk_tour.gd) set this: use the files already in user://pk/v<N>/ and its manifest, never the
## bucket (the published release would replace freshly converted local files).
static var offline := false
var _tex := {}
var _glb := {}

func _ready() -> void:
	DirAccess.make_dir_recursive_absolute(DIR)

func path(rel: String) -> String:
	return DIR + rel

func _have(rel: String) -> bool:
	if not FileAccess.file_exists(DIR + rel):
		return false
	var want: Dictionary = manifest.get("files", {}).get(rel, {})
	if want.is_empty():
		return true
	var f := FileAccess.open(DIR + rel, FileAccess.READ)
	return f != null and f.get_length() == int(want.get("size", -1))

## The manifest (fresh from the bucket when online, else the cached one). False if neither exists.
func load_manifest() -> bool:
	var ok := false if offline else await _download("manifest.json", true)
	if not ok and not FileAccess.file_exists(DIR + "manifest.json"):
		return false
	var j = JSON.parse_string(FileAccess.get_file_as_string(DIR + "manifest.json"))
	manifest = j if typeof(j) == TYPE_DICTIONARY else {}
	return not manifest.is_empty()

## Every file whose path starts with one of the prefixes (e.g. "town001/", "tex/", "chara/").
func fetch(prefixes: Array) -> bool:
	var want: Array = []
	for rel in manifest.get("files", {}):
		for p in prefixes:
			if String(rel).begins_with(p) and not _have(rel):
				want.append(rel)
				break
	var ok := true
	if offline:
		want.clear()
	for i in want.size():
		progress.emit(i, want.size())
		if not await _download(want[i]):
			ok = false
	progress.emit(want.size(), want.size())
	return ok

func _download(rel: String, quiet := false) -> bool:
	var dst := DIR + rel
	DirAccess.make_dir_recursive_absolute(dst.get_base_dir())
	var http := HTTPRequest.new()
	http.timeout = 60
	add_child(http)
	http.download_file = dst + ".part"
	http.request(BASE + rel + ("?t=%d" % Time.get_unix_time_from_system() if rel == "manifest.json" else ""))
	var r: Array = await http.request_completed
	http.queue_free()
	if r[0] != HTTPRequest.RESULT_SUCCESS or int(r[1]) != 200:
		DirAccess.remove_absolute(dst + ".part")
		if not quiet:
			push_warning("PkAssets: couldn't download " + rel)
		return false
	DirAccess.rename_absolute(dst + ".part", dst)
	return true

## A texture from tex/<name>.png (mipmapped), cached.
func tex(name: String) -> Texture2D:
	if _tex.has(name):
		return _tex[name]
	var img := Image.load_from_file(DIR + "tex/" + name + ".png") if FileAccess.file_exists(DIR + "tex/" + name + ".png") else null
	var t: Texture2D = null
	if img:
		img.generate_mipmaps()
		t = ImageTexture.create_from_image(img)
	_tex[name] = t
	return t

## A glb as a fresh scene (GLTFDocument at run time).
func glb(rel: String) -> Node3D:
	if not FileAccess.file_exists(DIR + rel):
		return null
	var doc := GLTFDocument.new()
	var st := GLTFState.new()
	if doc.append_from_file(DIR + rel, st) != OK:
		return null
	var n := doc.generate_scene(st)
	return n as Node3D
