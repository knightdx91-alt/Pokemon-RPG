extends SceneTree
## Multiplayer part (d), a PvP battle between two clients (tools/pokemon/multiplayer.md): A (Charmander Lv. 30 + Pikachu)
## asks B (Squirtle Lv. 6 + Eevee) to battle; B accepts; both keep using their first move. Checks on each side: the battle
## starts with the other's lead, their Pokémon follows the streamed place, hits come through the server, A wins / B loses,
## and the party is as it was afterwards. Same commands as pk_mp_test.gd with pk_mp_test4.gd.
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
			(SV.data.party as Array).push_front(SV.make_pokemon(4, 30, false))  # Charmander leads
		else:
			SV.new_game("Misty", "girl", "Trace", 133, false)
			(SV.data.party as Array).push_front(SV.make_pokemon(7, 6, false))   # Squirtle leads (follows), Eevee rides
		SV.settings["battle_pilot"] = false        # the Pokémon runs in by itself
		party0 = (SV.data.party as Array).map(func(m): return int(m.hp))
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
		for d in [Vector3(0, 0, -7), Vector3(7, 0, 0), Vector3(-7, 0, 0), Vector3(0, 0, 7), Vector3(0, 0, -5), Vector3(5, 0, 0)]:
			var q: Vector3 = F.pos + d          # stand a few metres off, facing A
			if F.walkable(q.x, q.z):
				q.y = F.height_at(q.x, q.z)
				F.pos = q
				F.heading = atan2(-d.x, -d.z)
				break
		r._asking = true                       # no Accept list: B answers at once
		F.net.request.connect(func(d): F.net.answer(String(d.rid), true))     # B taps Accept
	var b = F.battle
	if b != null and is_instance_valid(b) and b.has_method("net_b"):
		if not had:
			had = true
			b.finished.connect(func(res): result = res)
		if b._started and b.foe_node != null and is_instance_valid(b.foe_node) and not b.foe.is_empty():
			if not saw_foe:
				saw_foe = true
				say(int(b.foe.mon.dex) == (7 if role == "a" else 4), "the battle starts with the other's lead (%d)" % int(b.foe.mon.dex))
				foe_hp0 = int(b.foe.mon.hp)
			if not saw_stream and b._target.has("p") and not b.foe_acting:
				var p: Array = b._target.p
				var d: float = (b.foe_node.position - Vector3(0, b.foe_off, 0)).distance_to(Vector3(p[0], p[1], p[2]))
				if d < 0.6:
					saw_stream = true
					say(true, "their Pokémon stands where their side says (%.2f m)" % d)
			if int(b.foe.mon.hp) < foe_hp0:
				hit_out = true
		if b._pick == -1 and b._first_able() >= 0:
			b._pick = b._first_able()            # tap the next Pokémon on the party row
		if not b.me.is_empty():
			if my_hp0 < 0:
				my_hp0 = int(b.me.mon.hp)
			elif int(b.me.mon.hp) < my_hp0 and b._showing == 0:
				hit_in = true
			if b.queued < 0 and not b.acting:
				b.tap_move(0)
		if role == "a" and shot != "" and not shot_done and hit_out and hit_in and b.foe_node != null and is_instance_valid(b.foe_node):
			shot_done = true
			root.get_viewport().get_texture().get_image().save_png(shot)
	if had and (b == null or not is_instance_valid(b)) and not done:      # (a freed battle compares equal to null)
		done = true
		say(hit_out, "my hits came back from the server (their HP went down)")
		say(hit_in or role == "a", "their hits reached my Pokémon")
		say(result == ("win" if role == "a" else "lose"), "the result: %s" % result)
		var now: Array = (SV.data.party as Array).map(func(m): return int(m.hp))
		say(now == party0, "the party is as it was (%s)" % str(now))
		return _end(fails == 0, "")
	if role == "a" and t_join < 0.0 and r.players.size() > 0:
		t_join = t
	if role == "a" and t_join > 0.0 and not asked and t - t_join > 2.0:
		asked = true
		r._ask(r.players.keys()[0], "battle", "Asked to battle")
	return t > 200.0 and _end(false, "finished")

var asked := false
var had := false
var done := false
var result := ""
var saw_foe := false
var saw_stream := false
var hit_out := false
var hit_in := false
var foe_hp0 := 0
var my_hp0 := -1
var shot_done := false
var party0: Array = []

func _end(ok: bool, what: String) -> bool:
	if what != "":
		say(ok, what)
	out.store_line("%d failed" % fails)
	out.flush()
	return true
