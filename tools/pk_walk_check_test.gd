extends SceneTree
## Runs tools/pk_walk_check.gd (every Kanto event walk path-found and checked against the walk grids) and writes a report.
##   xvfb-run -a ~/tools/godot --headless --path game -s ../tools/pk_walk_check_test.gd -- <report> [<paths.json>]
## The assets come from user://pk/v1 (the Pokémon app's folder on a desktop).

func _init() -> void:
	var args := OS.get_cmdline_user_args()
	var out := args[0] if args.size() > 0 else "/tmp/walk_check.txt"
	var dump := args[1] if args.size() > 1 else ""
	var r: Dictionary = load(ProjectSettings.globalize_path("res://").path_join("../tools/pk_walk_check.gd")).new().run("user://pk/v1/")
	var lines: Array = r.report
	lines.push_front("RESULT: %s" % ("ok" if int(r.fails) == 0 else "FAILED"))
	var fo := FileAccess.open(out, FileAccess.WRITE)
	fo.store_string("\n".join(lines) + "\n")
	fo.close()
	if dump != "":
		var fd := FileAccess.open(dump, FileAccess.WRITE)
		fd.store_string(JSON.stringify(r.paths))
		fd.close()
	print(lines[0], "  ", lines[1])
	quit(0 if int(r.fails) == 0 else 1)
