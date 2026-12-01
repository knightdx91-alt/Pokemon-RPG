extends "res://scripts/sv_paldea.gd"
## Hisui (Legends Arceus) land in the Scarlet-land scene: one area's heightmap, its 8 ground layers by the splat map and
## its water level, from tools/la_terrain.py --game (assets/sv/hisui_<area>/). No trees, rocks or people yet.

static var area := "area01"

func _init() -> void:
	PDIR = "res://assets/sv/hisui_%s/" % area
	layout_file = "hisui_%s/layout.json" % area

## The area's own water surfaces (rivers and lakes at several heights), not one flat sea.
func _water() -> void:
	var ps = load(PDIR + "water.glb")
	if ps == null:
		super._water()
		return
	var w: Node3D = (ps as PackedScene).instantiate()
	add_child(w)
	var mat := SvAssets.water_material(Color(0.12, 0.42, 0.62, 0.82))
	for m in w.find_children("*", "MeshInstance3D", true, false):
		(m as MeshInstance3D).material_override = mat
