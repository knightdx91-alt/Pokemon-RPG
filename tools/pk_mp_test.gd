extends SceneTree
## Multiplayer part (a), presence, with two clients on one server (tools/pokemon/multiplayer.md).
##   server:  cd server/pokemon-mp && npx wrangler dev --port 8787 --ip 127.0.0.1
##   B (headless, walks in front of A):  PK_NET_PID=test-b xvfb-run -a ~/tools/godot --headless --path game -s ../tools/pk_mp_test.gd -- b <report> [url]
##   A (renders, checks, takes the picture):  PK_NET_PID=test-a xvfb-run -a -s "-screen 0 1400x900x24" ~/tools/godot
##       --rendering-driver vulkan --rendering-method mobile --path game --resolution 1280x720 -s ../tools/pk_mp_test.gd -- a <report> [url] [shot.png]
## A is a boy with Pikachu on his shoulder; B a girl with Eevee on her head and Squirtle following.

var role := "a"
var out: FileAccess
var F
var n := 0
var t := 0.0
var fails := 0
var t_join := -1.0
var done := false
var shot := ""
var base := Vector3.ZERO
var fwd := Vector3.ZERO

func say(ok: bool, what: String) -> void:
	if not ok:
		fails += 1
	var s := ("PASS  " if ok else "FAIL  ") + what
	print(s)
	out.store_line(s)
	out.flush()

func _initialize() -> void:
	var a := OS.get_cmdline_user_args()
	role = a[0]
	out = FileAccess.open(a[1], FileAccess.WRITE)
	if a.size() > 2:
		load("res://scripts/pk_net.gd").url_override = a[2]
	shot = a[3] if a.size() > 3 else ""

func _process(dt: float) -> bool:
	n += 1
	t += dt
	if n == 2:
		var SV = root.get_node("Save")
		Input.emulate_mouse_from_touch = false
		if role == "a":
			SV.new_game("Ash", "boy", "Trace", 25, false)
		else:
			SV.new_game("Misty", "girl", "Trace", 133, false)
			(SV.data.party as Array).push_front(SV.make_pokemon(7, 8, false))   # Squirtle leads (follows), Eevee rides
		var sj = JSON.parse_string(FileAccess.get_file_as_string(load("res://scripts/pk_assets.gd").dir() + "story.json"))
		var marks := []
		for e in (sj.get("events", []) if typeof(sj) == TYPE_DICTIONARY else []):
			marks.append("ev_" + String(e.id))
		SV.data["story_marks"] = marks
		load("res://scripts/pk_assets.gd").offline = true
		load("res://scripts/pk_net.gd").mode = "open"
		var scr = load("res://scripts/pk_field.gd")
		scr.region = "world"
		scr.start = {"gender": "boy" if role == "a" else "girl"}      # both at the world's spawn (Pallet)
		F = load("res://scenes/pk_field.tscn").instantiate()
		root.add_child(F)
		current_scene = F
		return false
	if F == null or not F._ready_done:
		return t > 120.0 and _end(false, "the field loaded")
	if base == Vector3.ZERO:
		base = F.pos
		fwd = Vector3(sin(F.heading), 0, cos(F.heading))
	if role == "b":
		# stand 2.4 m beside A (both in A's camera), stroll a little, face the way A faces
		var side := Vector3(fwd.z, 0, -fwd.x)
		var k := sin(t * 0.6) * 0.6 if t > 12.0 else 0.0
		F.pos = base + side * 2.4 + fwd * k
		F.pos.y = F.height_at(F.pos.x, F.pos.z) if F.has_method("height_at") else F.pos.y
		F.heading = atan2(fwd.x, fwd.z)
		F.player.position = F.pos
		F.player.rotation.y = F.heading
		if F.net != null and F.net.connected and not done:
			done = true
			say(true, "B is online (session %s)" % F.net.me)
		return t > 150.0 and _end(true, "")
	# A: wait for B, check what's drawn, take the picture
	var r = F.remote
	if r == null:
		return t > 60.0 and _end(false, "online started")
	if t_join < 0.0 and r.players.size() > 0:
		t_join = t
	if t_join > 0.0 and not done:
		var pl: Dictionary = r.players.values()[0]
		# stand 2.2 m to B's side, facing the same way, so the camera shows both
		var bp: Vector3 = (pl.node as Node3D).position
		var bh: float = (pl.node as Node3D).rotation.y
		var side := Vector3(cos(bh), 0, -sin(bh))
		F.pos = bp - side * 2.2
		F.pos.y = F.height_at(F.pos.x, F.pos.z)
		F.heading = bh
		F.player.position = F.pos
		F.player.rotation.y = bh
		var ready: bool = pl.follower != null
		if (ready and t - t_join > 6.0) or t - t_join > 25.0:
			done = true
			say(true, "A sees B (%d player in the area)" % r.players.size())
			var tg := String((pl.tag as Label3D).text)
			say(tg == "Misty", "the tag shows B's name (owner: names on both servers): '%s'" % tg)
			say(pl.hero != null, "B's trainer model is drawn")
			var has_partner := false
			if pl.hero != null:
				for c in (pl.hero as Node).find_children("*", "BoneAttachment3D", true, false):
					has_partner = has_partner or (c as Node).get_child_count() > 0
			say(has_partner, "B's partner (Eevee) rides on B")
			say(pl.follower != null and int(pl.fdex) == 7, "B's follower (Squirtle) walks with B")
			var fd: float = (pl.follower as Node3D).position.distance_to(bp) if pl.follower != null else 99.0
			say(fd < 4.0, "...close behind B (%.1f m)" % fd)
			say((pl.buf as Array).size() > 3, "B's moves keep arriving (%d updates buffered)" % (pl.buf as Array).size())
			if shot != "":
				root.get_viewport().get_texture().get_image().save_png(shot)
			return _end(fails == 0, "")
	return t > 140.0 and _end(false, "A saw B")

func _end(ok: bool, what: String) -> bool:
	if what != "":
		say(ok, what)
	out.store_line("%d failed" % fails)
	out.flush()
	return true
