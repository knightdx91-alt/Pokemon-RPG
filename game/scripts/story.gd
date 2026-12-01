class_name Story
extends RefCounted
## The story's state: Platinum's script variables and flags (VAR_*, FLAG_*), plus where the player is, saved in
## user://story.json after every change so a closed app resumes in the same place.

static var vars := {}
static var flags := {}
static var location := {}        # {map, tile: [x, z], facing}
static var _loaded := false

static func _load() -> void:
	if _loaded:
		return
	_loaded = true
	if FileAccess.file_exists("user://story.json"):
		var j = JSON.parse_string(FileAccess.get_file_as_string("user://story.json"))
		if j is Dictionary:
			vars = j.get("vars", {})
			flags = j.get("flags", {})
			location = j.get("location", {})

static func save() -> void:
	var f := FileAccess.open("user://story.json", FileAccess.WRITE)
	f.store_string(JSON.stringify({"vars": vars, "flags": flags, "location": location}))
	f.close()

static func get_var(name: String) -> int:
	_load()
	return int(vars.get(name, 0))

static func set_var(name: String, value: int) -> void:
	_load()
	vars[name] = value
	save()

static func flag(name: String) -> bool:
	_load()
	return bool(flags.get(name, false))

static func set_flag(name: String, on := true) -> void:
	_load()
	flags[name] = on
	save()

static func set_location(map: String, tile: Vector2i, facing: int) -> void:
	_load()
	location = {"map": map, "tile": [tile.x, tile.y], "facing": facing}
	save()

static func get_location() -> Dictionary:
	_load()
	return location

## A new game: everything cleared, then Platinum's InitNewGame flags and variables (data/new_game.json, from
## res/field/scripts/init_new_game.s: people hidden until the story brings them, etc.).
static func reset() -> void:
	vars = {}
	flags = {}
	location = {}
	_loaded = true
	var j = JSON.parse_string(FileAccess.get_file_as_string("res://data/new_game.json"))
	if j is Dictionary:
		for f in j.get("flags", []):
			flags[String(f)] = true
		for k in j.get("vars", {}):
			vars[String(k)] = int(j.vars[k])
	save()
