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
