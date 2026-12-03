extends "res://scripts/sv_land.gd"
## Pallet Town in Scarlet's style (tools/sv_pallet.py -> assets/sv/pallet/): HeartGold's layout on Scarlet-style land,
## your house, your rival's house and Professor Oak's lab (Legends Z-A's lab room t1_i006_2; Let's Go's art is never shown), Oak inside.

func _init() -> void:
	PDIR = "res://assets/sv/pallet/"
	layout_file = "pallet/pallet.json"
	INTERIORS["lab"] = {"model": "t1_i006_2", "spawn": Vector3(0.4, 0.0, -3.2), "heading": 0.0}   # in front of the X-framed door in the north alcove (the room has no other door), facing in

func extra_models() -> Array:
	return super.extra_models() + ["npc_oak3"]

func people_models() -> Array:
	return super.people_models() + ["npc_oak3"]

## Pokémon roam the land around Pallet (Route 1's Pidgey and Rattata, paldea.json "wild"), as in the open-world Kanto: half
## appear in tall grass, the rest anywhere dry and walkable outside the town (the houses + 22 m), and they wander anywhere
## they can walk outside it. Pallet's land had no grass thick enough to count as tall, so none ever appeared before.
var _town_c := Vector2.INF
var _town_r := 0.0

func _ready() -> void:
	use_spawners = true             # Legends Arceus' spawners, as in the open world
	wild_max = 24
	wild_every = 0.3
	wild_near = 12.0
	wild_far = 55.0
	wild_keep = 85.0
	super._ready()

func _in_town(x: float, z: float) -> bool:
	if _town_c == Vector2.INF:
		var hs: Array = L.get("houses", [])
		if hs.is_empty():
			return false
		var c := Vector2.ZERO
		for h in hs:
			c += Vector2(float(h.pos[0]), float(h.pos[2]))
		c /= hs.size()
		var r := 0.0
		for h in hs:
			r = maxf(r, c.distance_to(Vector2(float(h.pos[0]), float(h.pos[2]))))
		_town_c = c
		_town_r = r + 22.0
	return Vector2(x, z).distance_to(_town_c) < _town_r

func _roam_ok(x: float, z: float) -> bool:
	if _in_town(x, z):
		return false
	var rg: Array = P.get("region", [])
	if rg.size() == 4 and (x < float(rg[0]) + 4.0 or x > float(rg[1]) - 4.0 or z < float(rg[2]) + 4.0 or z > float(rg[3]) - 4.0):
		return false
	var y := height_at(x, z)
	if y < float(P.get("sea", 0.0)) + 0.4:
		return false
	var wy: float = water_at(x, z)
	return is_nan(wy) or wy < y - 0.2

func _spawn_ok(x: float, z: float) -> bool:
	if randf() < 0.5 and _is_tall(x, z) and not _in_town(x, z):
		return true
	return _roam_ok(x, z)

## Pallet's own tune would be HeartGold's; until that is rendered, Platinum's town song.
func update_music() -> void:
	var hour := int(Time.get_datetime_dict_from_system().hour)
	Music.play("seq_town01_" + ("n" if hour >= 20 or hour < 4 else "d"))

## Where to start: {"inside": "player"} after the intro (your house), or a saved location {"inside", "pos", "heading"}.
static var start := {}

func _after_build() -> void:
	set_meta("scene_id", "sv_pallet")
	var loc: Dictionary = start
	start = {}
	if loc.is_empty():
		return
	if String(loc.get("inside", "")) != "" and INTERIORS.has(String(loc.inside)):
		_go_in(String(loc.inside))
	elif loc.has("pos"):
		var p: Array = loc.pos
		pos = Vector3(float(p[0]), height_at(float(p[0]), float(p[2])), float(p[2]))
		heading = float(loc.get("heading", 0.0))
		_update_camera(1.0)
