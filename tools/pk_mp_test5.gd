extends SceneTree
## Multiplayer part (e), co-op between two clients (tools/pokemon/multiplayer.md): A (Pikachu) asks B (Squirtle + Eevee) to
## team up; B accepts. (1) A meets a wild Pidgey Lv. 12: B joins, both keep using their first move; checks: B's hits reach
## the host, the foe's go both ways, both win, both gain EXP. (2) A meets a trainer with two Pokémon: the team is split, each
## fights one at once (a double battle), each sees the other's foe, both win. (3) A meets a wild Rattata: B catches it;
## it's B's, A's battle ends with "caught_by" and A still gets EXP. Same commands as pk_mp_test.gd with
## pk_mp_test5.gd.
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
			pass
		else:
			SV.new_game("Misty", "girl", "Trace", 133, false)
			(SV.data.party as Array).push_front(SV.make_pokemon(7, 9, false))   # Squirtle leads (follows), Eevee rides
		SV.settings["battle_pilot"] = false        # the Pokémon runs in by itself
		exp0 = int(SV.data.party[0].exp)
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
		for d in [Vector3(2.5, 0, 0), Vector3(-2.5, 0, 0), Vector3(0, 0, 2.5), Vector3(0, 0, -2.5)]:     # beside A
			var q: Vector3 = F.pos + d          # stand a few metres off, facing A
			if F.walkable(q.x, q.z):
				q.y = F.height_at(q.x, q.z)
				F.pos = q
				F.heading = atan2(-d.x, -d.z)
				break
		r._asking = true                       # no Accept list: B answers at once
		F.net.request.connect(func(d): F.net.answer(String(d.rid), true))     # B taps Accept
	var b = F.battle
	var SVd = SV.data
	if b != null and is_instance_valid(b):
		if not had.has(b):
			had[b] = true
			had_t[b] = t
			b.finished.connect(func(res): results.append(res))
			if b.has_method("guest_foe"):
				coop = b
			kinds.append("coop_host" if b.has_method("guest_foe") and b.host else ("coop_guest" if b.has_method("guest_foe") else
				("trainer" if not b.trainer.is_empty() else "wild")))
			if not b.trainer.is_empty():
				say((b.trainer.team as Array).size() == 1, "%s fights half of the trainer's team (%d of 2)" % [role, (b.trainer.team as Array).size()])
		if b.has_method("guest_foe"):
			hits = [maxi(hits[0], int(b.ally_hits)), maxi(hits[1], int(b.sent_hits)), maxi(hits[2], int(b.foe_hits_ally))]
		if role == "a" and b.has_method("guest_foe") and (t - float(had_t.get(b, t)) < 6.0 or kinds.size() >= 3):
			pass                                         # A holds off a moment so B's hits get in first
		elif role == "b" and kinds.size() >= 3:
			pass                                         # B throws a ball instead
		elif not b.me.is_empty() and b.queued < 0 and not b.acting:
			var best := 0                               # the strongest move it has (Tail Whip never ends a fight)
			var bp := -1
			for i in (b.me.mon.moves as Array).size():
				var pw := int(BattleRules_mv(int(b.me.mon.moves[i].id)).get("power", 0)) if int(b.me.mon.moves[i].pp) > 0 else -2
				if pw > bp:
					bp = pw
					best = i
			b.tap_move(best)
		if b._pick == -1 and b._first_able() >= 0:
			b._pick = b._first_able()
		if not b.trainer.is_empty() and not saw_other_foe:
			var pl = r.players.get(r.team_with, {})
			if pl.get("bfoe") != null and is_instance_valid(pl.bfoe) and pl.bfoe.visible:
				saw_other_foe = true
				say(true, "%s sees the teammate's foe (double battle)" % role)
				if role == "a" and shot != "":
					root.get_viewport().get_texture().get_image().save_png(shot.replace(".png", "_trainer.png"))
		if role == "a" and shot != "" and not shot_done and b.has_method("guest_foe") and int(b.ally_hits) > 0:
			shot_done = true
			root.get_viewport().get_texture().get_image().save_png(shot)
	if role == "b" and not r.has_meta("auto"):
		r.set_meta("auto", true)
		r._asking = true
		F.net.request.connect(func(d): F.net.answer(String(d.rid), true))
	# A: team up, then meet a wild Pidgey, then a trainer
	if role == "a" and t_join < 0.0 and r.players.size() > 0:
		t_join = t
	if role == "a" and t_join > 0.0 and not asked and t - t_join > 2.0:
		asked = true
		r._ask(r.players.keys()[0], "team", "Asked to team up")
	if role == "a" and r.team_with != "" and phase == 0 and t - t_join > 5.0:
		phase = 1
		var q: Vector3 = F.pos + Vector3(sin(F.heading), 0, cos(F.heading)) * 4.0
		q.y = F.height_at(q.x, q.z)
		F._wild_put({"dex": 16, "min": 12, "max": 12, "weight": 1}, q)
	if role == "a" and phase == 1 and F.battle == null and F._wild.size() > 0:
		phase = 2
		F._wild_meet(F._wild[F._wild.size() - 1])
	if role == "a" and phase == 2 and results.size() == 1 and F.battle == null:
		phase = 3
		phase_t = t
	if role == "a" and phase == 3 and t - phase_t > 4.0:
		phase = 4
		var nd := Node3D.new()
		F.add_child(nd)
		nd.position = F.pos + Vector3(sin(F.heading), 0, cos(F.heading)) * 7.0
		F._trainer_battle({"node": nd, "data": {"trainer": {"name": "Youngster Tim", "id": "test:tim", "team": [[19, 4], [16, 4]],
			"prize": 100}, "lose": []}, "fought": false})
	# (3) another wild Pokémon: B catches it (a Master Ball holds every time); A only gets the EXP
	if role == "a" and phase == 4 and results.size() == 2 and F.battle == null:
		phase = 5
		phase_t = t
		exp_before_catch = int(SV.data.party[0].exp)
	if role == "a" and phase == 5 and t - phase_t > 4.0:
		phase = 6
		var q: Vector3 = F.pos + Vector3(sin(F.heading), 0, cos(F.heading)) * 4.0
		q.y = F.height_at(q.x, q.z)
		F._wild_put({"dex": 19, "min": 3, "max": 3, "weight": 1}, q)
	if role == "a" and phase == 6 and F.battle == null and F._wild.size() > 0:
		phase = 7
		F._wild_meet(F._wild[F._wild.size() - 1])
	if role == "b" and b != null and is_instance_valid(b) and b.has_method("guest_foe") and kinds.size() >= 3 and not thrown \
			and not b.me.is_empty() and not b.paused and b.foe_node != null and is_instance_valid(b.foe_node):
		thrown = true
		rattata0 = _count(SV, 19)
		SV.add_item(1, 1)
		b.ball = 1
		b.throw_ball()
	if role == "a" and phase == 7 and results.size() >= 3 and F.battle == null and not done:
		done = true
		_report(SV)
		say(results[2] == "caught_by", "a: B caught it, the battle ended for me too (%s)" % results[2])
		say(_count(SV, 19) == 0, "a: the caught Pokémon isn't mine")
		say(int(SV.data.party[0].exp) > exp_before_catch, "a: I still got EXP for it (%d -> %d)" % [exp_before_catch, int(SV.data.party[0].exp)])
		return _end(fails == 0, "")
	if role == "b" and results.size() >= 3 and F.battle == null and not done:
		done = true
		_report(SV)
		say(results[2] == "caught", "b: my ball caught the shared Pokémon (%s)" % results[2])
		say(_count(SV, 19) == rattata0 + 1, "b: Rattata is mine now (%d -> %d)" % [rattata0, _count(SV, 19)])
		return _end(fails == 0, "")
	if false and role == "b" and results.size() >= 2 and F.battle == null and not done:
		done = true
		_report(SV)
		return _end(fails == 0, "")
	return t > 380.0 and _end(false, "finished (results %s, kinds %s)" % [str(results), str(kinds)])

func BattleRules_mv(id: int) -> Dictionary:
	return load("res://scripts/battle_rules.gd").mv(id)

func _count(SV, dex: int) -> int:
	var c := 0
	for p in SV.data.get("party", []):
		if int(p.dex) == dex:
			c += 1
	for bx in SV.data.get("boxes", []):
		for p in bx:
			if p is Dictionary and int(p.get("dex", 0)) == dex:
				c += 1
	return c

func _report(SV) -> void:
	say(kinds.size() >= 2 and kinds[0] == ("coop_host" if role == "a" else "coop_guest"), "%s: the wild battle was co-op (%s)" % [role, str(kinds)])
	if role == "a":
		say(hits[0] > 0, "the teammate's hits reached the host (%d)" % hits[0])
		if hits[2] > 0:
			say(true, "the foe went for the teammate's Pokémon too (%d)" % hits[2])
		else:                                            # it picks either Pokémon at 45 %: a short fight may not show it
			out.store_line("NOTE  the foe didn't go for the teammate's Pokémon this time (it picks either at 45 %)")
	else:
		say(hits[1] > 0, "my hits went to the host (%d)" % hits[1])
	say(results.size() >= 1 and results[0] == "win", "%s: the wild Pokémon was beaten together (%s)" % [role, str(results)])
	say(results.size() >= 2 and results[1] == "win", "%s: my half of the trainer's team was beaten" % role)
	say(int(SV.data.party[0].exp) > exp0, "%s gained EXP (%d -> %d)" % [role, exp0, int(SV.data.party[0].exp)])

var asked := false
var had := {}
var done := false
var results: Array = []
var kinds: Array = []
var coop = null
var phase := 0
var phase_t := 0.0
var saw_other_foe := false
var shot_done := false
var exp0 := 0
var hits := [0, 0, 0]
var had_t := {}
var thrown := false
var rattata0 := 0
var exp_before_catch := 0

func _end(ok: bool, what: String) -> bool:
	if what != "":
		say(ok, what)
	out.store_line("%d failed" % fails)
	out.flush()
	return true
