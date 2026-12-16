extends Node
## The game's save (autoload "Save"): the trainer, the party, the bag, money, the Pokédex, play time, badges and where
## you are, in user://wayfarer_save.json; the settings in user://settings.json. Species / move / item facts come from
## Scarlet's own data (tools/sv_ui_data.py -> data/sv/).

const PATH := "user://wayfarer_save.json"
const SETTINGS := "user://settings.json"
const NATURE_MOD := {   # nature -> [raised stat, lowered stat] (Hardy, Docile, Serious, Bashful, Quirky change nothing)
	1: ["atk", "def"], 2: ["atk", "spe"], 3: ["atk", "spa"], 4: ["atk", "spd"], 5: ["def", "atk"], 7: ["def", "spe"],
	8: ["def", "spa"], 9: ["def", "spd"], 10: ["spe", "atk"], 11: ["spe", "def"], 13: ["spe", "spa"], 14: ["spe", "spd"],
	15: ["spa", "atk"], 16: ["spa", "def"], 17: ["spa", "spe"], 19: ["spa", "spd"], 20: ["spd", "atk"],
	21: ["spd", "def"], 22: ["spd", "spe"], 23: ["spd", "spa"]}

var data: Dictionary = {}
var settings: Dictionary = {"text_speed": 1, "music": 80, "sfx": 80, "camera": 50, "invert_camera": false,
	"auto_run": false, "hints": true, "battle_pilot": true, "wild_target": false}
var species: Dictionary = {}
var moves: Dictionary = {}
var items: Dictionary = {}
var names: Dictionary = {}
var _t := 0.0

func _ready() -> void:
	species = _json("res://data/sv/species.json")
	moves = _json("res://data/sv/moves.json")
	items = _json("res://data/sv/items.json")
	names = _json("res://data/sv/names.json")
	var s = _json(SETTINGS)
	for k in s:
		settings[k] = s[k]
	load_game()

func _json(p: String) -> Dictionary:
	if not FileAccess.file_exists(p):
		return {}
	var v = JSON.parse_string(FileAccess.get_file_as_string(p))
	return v if v is Dictionary else {}

func has_save() -> bool:
	return FileAccess.file_exists(PATH)

func load_game() -> bool:
	data = _json(PATH)
	return not data.is_empty()

func save_game() -> void:
	data["saved_at"] = Time.get_datetime_string_from_system()
	var f := FileAccess.open(PATH, FileAccess.WRITE)
	f.store_string(JSON.stringify(data))
	f.close()

func save_settings() -> void:
	var f := FileAccess.open(SETTINGS, FileAccess.WRITE)
	f.store_string(JSON.stringify(settings))
	f.close()

func _process(dt: float) -> void:
	if not data.is_empty():
		_t += dt
		if _t >= 1.0:
			data["play_seconds"] = int(data.get("play_seconds", 0)) + int(_t)
			_t -= int(_t)

## A new adventure: you, your rival, your partner (Lv. 5) and a starting bag.
func new_game(trainer: String, gender: String, rival: String, partner_dex: int, shiny: bool, rival_gender := "boy") -> void:
	data = {"name": trainer, "gender": gender, "rival": rival, "rival_gender": rival_gender, "trainer_id": randi() % 1000000, "money": 3000,
		"play_seconds": 0, "badges": [], "started": Time.get_date_string_from_system(),
		"party": [make_pokemon(partner_dex, 5, shiny)], "box": [],
		"bag": {"17": 5, "4": 5, "26": 1}, "seen": [partner_dex], "caught": [partner_dex],
		"location": {"scene": "sv_world", "inside": "player"}, "flags": {}}
	# the older parts of the game read the names from intro.json
	var f := FileAccess.open("user://intro.json", FileAccess.WRITE)
	f.store_string(JSON.stringify({"name": trainer, "gender": gender, "rival": rival, "rival_gender": rival_gender, "partner": partner_dex, "shiny": shiny}))
	f.close()
	save_game()

func sp(dex: int) -> Dictionary:
	return species.get(str(dex), {})

func make_pokemon(dex: int, level: int, shiny := false) -> Dictionary:
	var s := sp(dex)
	var ivs := {}
	for k in ["hp", "atk", "def", "spa", "spd", "spe"]:
		ivs[k] = randi() % 32
	var learn: Array = []
	for m in s.get("moves", []):
		if int(m[0]) <= level and not learn.has(int(m[1])):
			learn.append(int(m[1]))
	learn = learn.slice(maxi(0, learn.size() - 4))
	var mv := []
	for id in learn:
		mv.append({"id": id, "pp": int(moves.get(str(id), {}).get("pp", 10))})
	var ratio := int(s.get("gender", 127))
	var g := "none" if ratio == 255 else ("male" if ratio == 0 else ("female" if ratio == 254 else ("female" if randi() % 254 < ratio else "male")))
	var p := {"dex": dex, "nick": "", "level": level, "exp": exp_for(dex, level), "nature": randi() % 25,
		"ability": randi() % 2, "ivs": ivs, "evs": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
		"moves": mv, "shiny": shiny, "gender": g, "status": "", "met": "Pallet Town", "met_level": level,
		"ball": 4, "friendship": 70}
	p["hp"] = stats(p).hp
	return p

## Stats from base stats, IVs, EVs, level and nature (the main-series formula).
func stats(p: Dictionary) -> Dictionary:
	var b: Dictionary = sp(int(p.dex)).get("stats", {})
	var lv := int(p.level)
	var out := {}
	for k in ["hp", "atk", "def", "spa", "spd", "spe"]:
		var base := int(b.get(k, 50))
		var v := int((2 * base + int(p.ivs[k]) + int(p.evs[k]) / 4) * lv / 100)
		if k == "hp":
			out[k] = 1 if int(p.dex) == 292 else v + lv + 10
		else:
			var m := 1.0
			var nm = NATURE_MOD.get(int(p.nature))
			if nm != null:
				m = 1.1 if nm[0] == k else (0.9 if nm[1] == k else 1.0)
			out[k] = int((v + 5) * m)
	return out

func exp_for(dex: int, level: int) -> int:
	var n := level
	match String(sp(dex).get("growth", "medium_fast")):
		"fast":
			return int(4 * n * n * n / 5)
		"slow":
			return int(5 * n * n * n / 4)
		"medium_slow":
			return maxi(0, int(1.2 * n * n * n - 15 * n * n + 100 * n - 140))
		"erratic":
			if n <= 50: return int(n * n * n * (100 - n) / 50)
			if n <= 68: return int(n * n * n * (150 - n) / 100)
			if n <= 98: return int(n * n * n * floor((1911 - 10 * n) / 3.0) / 500)
			return int(n * n * n * (160 - n) / 100)
		"fluctuating":
			if n <= 15: return int(n * n * n * (floor((n + 1) / 3.0) + 24) / 50)
			if n <= 36: return int(n * n * n * (n + 14) / 50)
			return int(n * n * n * (floor(n / 2.0) + 32) / 50)
		_:
			return n * n * n

func display_name(p: Dictionary) -> String:
	var nick := String(p.get("nick", ""))
	return nick if nick != "" else String(sp(int(p.dex)).get("name", "?"))

var extra_items := {}      # the Pokémon app's story items (story.json "items", Let's Go's key items: pk_field loads them)

func item(id) -> Dictionary:
	return items.get(str(id), extra_items.get(str(id), {}))

func add_item(id: int, n := 1) -> void:
	var bag: Dictionary = data.get("bag", {})
	bag[str(id)] = int(bag.get(str(id), 0)) + n
	if int(bag[str(id)]) <= 0:
		bag.erase(str(id))
	data["bag"] = bag

func play_time() -> String:
	var s := int(data.get("play_seconds", 0))
	return "%d:%02d" % [s / 3600, (s / 60) % 60]
