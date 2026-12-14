extends SceneTree
## Scripted test of the "Pokémon" app's new game (scenes/pk_intro.tscn): taps through Oak's opening, picks girl / Yes /
## Pikachu, leaves both names empty (Let's Go's defaults), then checks you wake in your room with the rival's lines.
##   xvfb-run -a ~/tools/godot --rendering-driver opengl3 --path game -s ../tools/pk_intro_test.gd -- <report> [<shots dir>]
## (assets in user://pk/v1, PkAssets.offline as in pk_playtest.gd)

var I
var F
var frames := 0
var t := 0.0
var out: FileAccess
var fails := 0
var picks := [1, 0, 0, 0, 0, 0]      # girl, yes (name), yes (rival), Pikachu
var shots := ""
var shot_n := 0
var shot_t := 0.0

func say(ok: bool, what: String) -> void:
	if not ok:
		fails += 1
	out.store_line(("PASS  " if ok else "FAIL  ") + what)
	out.flush()
	print(("PASS  " if ok else "FAIL  ") + what)

func _initialize() -> void:
	var a := OS.get_cmdline_user_args()
	out = FileAccess.open(a[0] if a.size() > 0 else "/tmp/pk_intro_test.txt", FileAccess.WRITE)
	shots = a[1] if a.size() > 1 else ""
	root.size = Vector2i(1280, 720)

func _process(dt: float) -> bool:
	frames += 1
	t += dt
	if frames == 2:
		Input.emulate_mouse_from_touch = false
		load("res://scripts/pk_assets.gd").offline = true
		root.get_node("Save").new_game("x", "boy", "y", 133, false)
		I = load("res://scenes/pk_intro.tscn").instantiate()
		root.add_child(I)
		current_scene = I
		return false
	if F == null and current_scene != I and current_scene != null and current_scene.get_meta("scene_id", "") == "pk_field":
		F = current_scene
		t = 0.0
	if F != null:
		if F._ready_done and t > 1.0 and not has_meta("checked"):
			set_meta("checked", true)
			var SV = root.get_node("Save")
			say(F.key == "t001r01", "the new game starts in your house (%s)" % F.key)
			say(F.pos.x > 59.0 and F.walkable(F.pos.x, F.pos.z), "...upstairs, in your room, on the floor (%s)" % str(F.pos))
			say(String(SV.data.name) == "Elaine" and String(SV.data.rival) == "Trace" and String(SV.data.gender) == "girl",
				"an empty name takes Let's Go's default (%s, rival %s, %s)" % [SV.data.name, SV.data.rival, SV.data.gender])
			say(int((SV.data.party as Array)[0].dex) == 25, "the partner you picked is in your party (%d)" % int((SV.data.party as Array)[0].dex))
			say(F._box != null and F._box.visible, "the rival's morning lines play")
			var txt := ""
			for p in F._pages:
				txt += String(p) + " "
			say(not txt.contains("{") and not txt.contains("boygirl"), "...with the names filled in")
			if shots != "":
				root.get_viewport().get_texture().get_image().save_png(shots + "/intro_room.png")
			out.store_line("%d failed" % fails)
			return true
		if t > 60.0:
			say(false, "the field loaded after the intro")
			out.store_line("%d failed" % fails)
			return true
		return false
	if I == null or not is_instance_valid(I):
		return false
	if shots != "" and t > 3.0 and shot_n < 1 and I._msg != null and I._msg.visible:
		shot_t = t
		root.get_viewport().get_texture().get_image().save_png(shots + "/intro_%d.png" % shot_n)
		shot_n += 1
	if shots != "" and picks.size() <= 2 and not has_meta("pshot"):
		if not has_meta("pwait"):
			set_meta("pwait", t)
		elif t - float(get_meta("pwait")) > 0.5:
			set_meta("pshot", true)
			root.get_viewport().get_texture().get_image().save_png(shots + "/intro_partner_chosen.png")
	if shots != "" and I._menu != null:          # a picture of each choice before it's made
		if not has_meta("mwait"):
			set_meta("mwait", t)
			return false
		if t - float(get_meta("mwait")) < 0.8:
			return false
		remove_meta("mwait")
		root.get_viewport().get_texture().get_image().save_png(shots + "/intro_choice_%d.png" % (6 - picks.size()))
		var c0: int = picks.pop_front() if not picks.is_empty() else 0
		I._menu._pick(c0)
		return false
	if I._menu != null and frames % 10 == 0:
		var c: int = picks.pop_front() if not picks.is_empty() else 0
		I._menu._pick(c)
	elif I._msg != null and not I._msg.visible and I.get("_done") == false and I._ui.get_child_count() > 2 and frames % 20 == 0:
		I._done = true                       # the name card: OK with nothing typed
	elif frames % 6 == 0:
		I._tapped = true
	if t > 240.0:
		say(false, "the intro finished (stuck)")
		out.store_line("%d failed" % fails)
		return true
	return false
