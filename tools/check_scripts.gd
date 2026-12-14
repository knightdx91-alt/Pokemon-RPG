extends SceneTree
## tools/check_scenes.sh: load and compile EVERY script in game/scripts (a scene that makes a class only after its
## assets arrive, like pk_field.gd's PkEvents, never compiles it in a 10-frame scene run). Autoloads resolve on frame 2.
var n := 0
func _process(_d: float) -> bool:
	n += 1
	if n < 2:
		return false
	var bad := 0
	for f in DirAccess.get_files_at("res://scripts"):
		if f.ends_with(".gd"):
			var s = load("res://scripts/" + f)
			if s == null or not (s as GDScript).can_instantiate():
				print("SCRIPT ERROR: can't compile res://scripts/" + f)
				bad += 1
	print("scripts checked, %d bad" % bad)
	return true
