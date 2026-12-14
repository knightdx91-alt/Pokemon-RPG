extends SceneTree
## Multiplayer part (c), a trade between two clients (tools/pokemon/multiplayer.md): A (Pikachu partner + Bulbasaur) asks B
## (Squirtle + Eevee partner) to trade; B accepts; A puts up Bulbasaur + 2 Potions, B Squirtle; both tap Ready; each side
## checks its own party and bag. Same commands as pk_mp_test.gd with pk_mp_test3.gd.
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
			(SV.data.party as Array).append(SV.make_pokemon(1, 7, false))      # Bulbasaur to trade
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
	var r = F.remote
	if r == null:
		return t > 60.0 and _end(false, "online started")
	var SV = root.get_node("Save")
	if role == "b" and not r.has_meta("auto"):
		r.set_meta("auto", true)
		F.net.request.connect(func(d): F.net.answer(String(d.rid), true))     # B taps Accept
	var tr = r.trade
	if tr != null and is_instance_valid(tr):
		had_trade = true
		if not tr.has_meta("put"):
			tr.set_meta("put", true)
			bag0 = int((SV.data.bag as Dictionary).get("17", 0))
			if role == "a":
				tr.my_mons.append(1)
				tr.my_items["17"] = 2
			else:
				tr.my_mons.append(0)
			tr._send()
		elif not tr.my_ok and int(tr.get_meta("okrev", -1)) != tr.rev and (tr.theirs.get("mons", []) as Array).size() > 0:
			if role == "a" and shot != "" and not tr.has_meta("shot"):
				tr.set_meta("shot", true)
				root.get_viewport().get_texture().get_image().save_png(shot)
				say(tr.theirs.mons[0].dex == 7, "A's trade table shows B's offer (Squirtle)")
			tr.set_meta("okrev", tr.rev)        # tap Ready (again after an offer changed)
			tr._toggle_ready()
	if had_trade and not is_instance_valid(tr) and not done:      # (a freed screen compares equal to null)
		done = true
		var party: Array = SV.data.party
		var dexes := party.map(func(m): return int(m.dex))
		if role == "a":
			say(dexes.has(7) and not dexes.has(1), "after the trade A has Squirtle, not Bulbasaur (%s)" % str(dexes))
			say(int((SV.data.bag as Dictionary).get("17", 0)) == bag0 - 2, "A gave 2 Potions (%d -> %d)" % [bag0, int(SV.data.bag.get("17", 0))])
			var sq: Dictionary = party[dexes.find(7)]
			say(bool(sq.get("traded", false)) and String(sq.get("ot", "")) == "Misty", "the Squirtle keeps its trainer (OT Misty), marked traded")
		else:
			say(dexes.has(1) and not dexes.has(7), "after the trade B has Bulbasaur, not Squirtle (%s)" % str(dexes))
			say(int((SV.data.bag as Dictionary).get("17", 0)) == bag0 + 2, "B got 2 Potions (%d -> %d)" % [bag0, int(SV.data.bag.get("17", 0))])
		return _end(fails == 0, "")
	if role == "a" and t_join < 0.0 and r.players.size() > 0:
		t_join = t
	if role == "a" and t_join > 0.0 and not asked and t - t_join > 2.0:
		asked = true
		r._ask(r.players.keys()[0], "trade", "Asked to trade")
	return t > 160.0 and _end(false, "finished")

var asked := false
var had_trade := false
var bag0 := 0

func _end(ok: bool, what: String) -> bool:
	if what != "":
		say(ok, what)
	out.store_line("%d failed" % fails)
	out.flush()
	return true
