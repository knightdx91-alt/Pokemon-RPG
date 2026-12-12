extends Node
## Pokémon 3D models (Ultra Moon, tools/usum_models.py) are too big to ship inside the app (about 1 MB each, 807
## species, shiny too), so they live in the game's public storage (R2 bucket wayfarers-road, models/) and are
## downloaded the first time they're needed, then kept in user://models/.
## File names: models/v<N>/<dex 3 digits>_<form>[s].glb + .json (the sidecar: texture animation tracks and the
## 3DS shading state). A converter change that alters the files raises VERSION, so phones fetch the new set; the
## older caches are deleted at start.

signal fetched(key: String, path: String)   # path = "" when the download failed

const VERSION := 3
const BASE := "https://pub-dfcaaedee0214c4c9d3110a38de815f8.r2.dev/models/v%d/" % VERSION
const DIR := "user://models/v%d/" % VERSION

var _pending: Dictionary = {}   # key -> true

func _ready() -> void:
	# Drop caches from earlier versions (v1 kept its files straight in user://models/).
	var d := DirAccess.open("user://models/")
	if d == null:
		return
	for f in d.get_files():
		d.remove(f)
	for sub in d.get_directories():
		if sub != "v%d" % VERSION:
			var dd := DirAccess.open("user://models/" + sub)
			if dd:
				for f in dd.get_files():
					dd.remove(f)
			d.remove(sub)
	# folders of retired sources (0.4.84: sva / zaa ... replaced by svb / zab, re-converted with their own colours)
	var keep := ["sw3", "lge"]
	for s in SOURCES:
		keep.append(String(s[0]))
	var v := DirAccess.open(DIR)
	if v:
		for sub in v.get_directories():
			if not keep.has(sub):
				var dd := DirAccess.open(DIR + sub)
				if dd:
					for f in dd.get_files():
						dd.remove(f)
				v.remove(sub)

## Species Scarlet has use Scarlet's own model and motions (tools/sv_pokemon.py -> models/v<N>/svb/), then Legends
## Z-A's (same converter, models/v<N>/zab/), then Sword / Shield's (tools/swsh_models.py -> sw3/); the rest keep Ultra
## Moon's. Only base forms for now.
static var _lists: Dictionary = {}
## The "Pokémon" app (pk_field.gd sets this to "lge"): Let's Go's own Pokémon models first (tools/swsh_models.py run on Let's
## Go's romfs: same format as Sword / Shield), served from that app's assets (pokemon/assets/v1/models/, list in
## res://data/lge_models.json), cached under user://models/v<N>/lge/. Wayfarer never sets it.
static var prefer := ""
const LGE_BASE := "https://pub-dfcaaedee0214c4c9d3110a38de815f8.r2.dev/pokemon/assets/v1/models/"
const SOURCES := [["svb", "res://data/svb_models.json"], ["zab", "res://data/zab_models.json"],
	["sw3", "res://data/swsh_models.json"]]   # raise a folder name when its converted files change

static func key_for(dex: int, form := 0, shiny := false) -> String:
	if _lists.is_empty():
		for s in SOURCES:
			var set := {}
			var d = JSON.parse_string(FileAccess.get_file_as_string(s[1])) if FileAccess.file_exists(s[1]) else null
			if d is Array:
				for x in d:
					set[int(x)] = true
			_lists[s[0]] = set
	if form == 0 and prefer == "lge":
		if not _lists.has("lge"):
			var set := {}
			var d = JSON.parse_string(FileAccess.get_file_as_string("res://data/lge_models.json"))
			if d is Array:
				for x in d:
					set[int(x)] = true
			_lists["lge"] = set
		if _lists["lge"].has(dex):
			return "lge/%03d_0%s" % [dex, "s" if shiny else ""]
	if form == 0:
		for s in SOURCES:
			if _lists[s[0]].has(dex):
				return "%s/%03d_0%s" % [s[0], dex, "s" if shiny else ""]
	return "%03d_%d%s" % [dex, form, "s" if shiny else ""]

## Where a key's files live: Let's Go's ("lge/...") in the Pokémon app's asset folder (PkAssets.dir() + "models/", the
## OBB folder on Android, filled by the download screen), everything else in user://models/v<N>/.
func _local(key: String) -> String:
	return PkAssets.dir() + "models/" + key.substr(4) if key.begins_with("lge/") else DIR + key

func path_for(key: String) -> String:
	return _local(key) + ".glb"

func has(key: String) -> bool:
	return FileAccess.file_exists(path_for(key)) and FileAccess.file_exists(_local(key) + ".json")

## Start fetching (no-op when cached or already downloading). Listen to `fetched`.
func request(key: String) -> void:
	if has(key):
		fetched.emit.call_deferred(key, path_for(key))
		return
	if _pending.has(key):
		return
	_pending[key] = true
	DirAccess.make_dir_recursive_absolute(_local(key).get_base_dir())
	_fetch(key)

## Wait for a model (await ModelCache.fetch(key)); returns the local .glb path or "".
func fetch(key: String) -> String:
	if has(key):
		return path_for(key)
	request(key)
	while true:
		var r: Array = await fetched
		if r[0] == key:
			return r[1]
	return ""

func _fetch(key: String) -> void:
	var ok := true
	for ext in [".json", ".glb"]:
		var http := HTTPRequest.new()
		http.download_file = _local(key) + ext + ".part"
		http.timeout = 60.0
		add_child(http)
		var url: String = (LGE_BASE + key.substr(4) if key.begins_with("lge/") else BASE + key) + ext
		if http.request(url) != OK:
			ok = false
		else:
			var res: Array = await http.request_completed
			ok = ok and res[0] == HTTPRequest.RESULT_SUCCESS and res[1] == 200
		http.queue_free()
		if not ok:
			break
		DirAccess.rename_absolute(_local(key) + ext + ".part", _local(key) + ext)
	_pending.erase(key)
	if not ok:
		for ext in [".json", ".glb"]:
			DirAccess.remove_absolute(_local(key) + ext + ".part")
			DirAccess.remove_absolute(_local(key) + ext)
	fetched.emit(key, path_for(key) if ok else "")
