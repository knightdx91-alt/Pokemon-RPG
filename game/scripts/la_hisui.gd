extends "res://scripts/sv_land.gd"
## Hisui (Legends Arceus) land: one area from tools/la_terrain.py --game (assets/sv/hisui_<area>/).

static var area := "area01"

func _init() -> void:
	PDIR = "res://assets/sv/hisui_%s/" % area
	layout_file = "hisui_%s/layout.json" % area
