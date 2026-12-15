class_name PkPvp
extends RtBattle
## Multiplayer part (d): a real-time battle against another player (tools/pokemon/multiplayer.md). The fight is
## rt_battle.gd's own: each player runs it for their own Pokémon (stick / move taps / cooldowns / dodge as always). What
## goes through the server (server/pokemon-mp, "bt_*" messages): both teams (checked like trade offers), who is out, every
## hit your moves land (the server checks the move is yours, its timing and the damage, then keeps both teams' HP), changes
## to your own Pokémon's HP (recoil, poison, Leftovers...), and the result. Your Pokémon's place, facing, motion, status and
## stat stages go out with your field state ("b"), so the other player sees it move. A PvP battle costs nothing: the party
## is put back as it was afterwards (no EXP, no money, no fainting left behind).

var net: PkNet
var sid := ""
var foe_id := ""
var foe_name := ""
var foe_team: Array = []           # the other player's Pokémon (save records, as the server passed them)
var foe_out := -1
var _snap: Array = []              # your party before the battle
var _started := false
var _server_end := false
var _foe_down := false
var _my_down := false
var _base_hp := -1                 # your active Pokémon's HP as the server has it
var _self_t := 0.0
var _pend_hp := -1                 # your HP after a hit whose picture is still playing
var _showing := 0                  # hits of theirs being shown
var _incoming_r := {}
var _target := {}                  # the other player's Pokémon, as streamed ("b")
var _out_ok := -1
var _foe_sending := false

static func begin_pvp(field, n: PkNet, d: Dictionary, avatar: Node3D) -> PkPvp:
	var b := PkPvp.new()
	field.add_child(b)
	b._start_pvp(field, n, d, avatar)
	return b

func _start_pvp(field, n: PkNet, d: Dictionary, avatar: Node3D) -> void:
	f = field
	net = n
	sid = String(d.get("sid", ""))
	foe_id = String(d.get("with", ""))
	foe_name = String(d.get("name", "Trainer"))
	trainer_node = avatar
	pilot = bool(Save.settings.get("battle_pilot", true)) and f.has_method("piloting")
	BattleRules.init()
	trainer = {"name": foe_name, "team": [], "left": 0, "pvp": true}
	_snap = (Save.data.get("party", []) as Array).duplicate(true)
	net.battle_msg.connect(_on_msg)
	net.moved.connect(_on_moved)
	net.left.connect(_on_left)
	TouchControls.clear_chips()
	_build_hud()
	TouchControls.show_chip("forfeit", "Forfeit", forfeit)
	_tag(false)
	Music.play(_song("trainer", "seq_ba_train"))
	_say("You are challenged by %s!" % foe_name, 1)
	net.bt({"t": "bt_team", "sid": sid, "team": _team()})
	await get_tree().create_timer(20.0).timeout
	if not _started and not over:
		_say("The battle couldn't start.", 2)
		await _wait(1.5)
		_end("run")

## Your party as the server checks it: the save's records + each one's full HP.
func _team() -> Array:
	var out: Array = []
	for p in Save.data.get("party", []):
		var q: Dictionary = (p as Dictionary).duplicate(true)
		q["max"] = int(Save.stats(p).hp)
		q["hp"] = clampi(int(q.get("hp", 0)), 0, int(q.max))
		out.append(q)
	return out

## JSON numbers arrive as floats: whole ones back to ints (move ids, dex numbers... are used as dictionary keys).
static func _ints(v):
	if v is float and v == floorf(v):
		return int(v)
	if v is Dictionary:
		var o := {}
		for k in v:
			o[k] = _ints(v[k])
		return o
	if v is Array:
		var a: Array = []
		for x in v:
			a.append(_ints(x))
		return a
	return v

func forfeit() -> void:
	if over or _server_end:
		return
	_say("You gave up the battle.", 2)
	net.bt({"t": "bt_quit", "sid": sid})

# --- messages ---------------------------------------------------------------------------------------------------------

func _on_moved(m: Dictionary) -> void:
	if String(m.get("id", "")) != foe_id or not m.has("b"):
		return
	_target = m.b if m.b is Dictionary else {}

func _on_left(id: String) -> void:
	if id == foe_id and not over and not _server_end:
		_say("%s left." % foe_name, 2)

func _on_msg(m: Dictionary) -> void:
	if String(m.get("sid", "")) != sid or over:
		return
	var mine := String(m.get("id", "")) == net.me
	match String(m.get("t", "")):
		"bt_start":
			foe_team = _ints(m.get("team", []))
			var t: Array = []
			for p in foe_team:
				t.append([int(p.dex), int(p.level)])
			trainer.team = t
			_started = true
			if hud:
				hud.show_trainer_balls(_foe_left(), foe_team.size())
			var i := _first_able()
			if i >= 0:
				_send_out(i)
		"bt_out":
			var i := int(m.get("i", 0))
			if mine:
				_out_ok = i
			else:
				_foe_send(i, int(m.get("hp", 0)))
		"bt_hit":
			if not mine:
				_remote_hit(_ints(m))
		"bt_hp":
			var i := int(m.get("i", 0))
			var hp := int(m.get("hp", 0))
			if mine:
				if me.is_empty() or i != int(me.get("index", -1)):
					return
				_base_hp = hp
				if _showing > 0:
					_pend_hp = hp
				else:
					me.mon.hp = hp
					_refresh_me()
					if bool(m.get("down", false)):
						_my_fainted()
			else:
				if i < foe_team.size():
					foe_team[i].hp = hp
				if i == foe_out and not foe.is_empty():
					foe.mon.hp = hp
					_refresh_foe()
					if bool(m.get("down", false)):
						_foe_down = true
						_foe_fainted()
		"bt_end":
			_finish(String(m.get("winner", "")) == net.me, String(m.get("why", "")))
		"bt_bad":
			_say(String(m.get("text", "The battle couldn't start.")), 2)
			_server_end = true
			await _wait(1.5)
			_end("run")

## No catching another player's Pokémon: the ball picker stays away.
func _refresh_ball() -> void:
	if hud:
		hud.ballui.visible = false

func _refresh_foe() -> void:
	if not foe.is_empty():
		super._refresh_foe()

func _foe_left() -> int:
	var n := 0
	for p in foe_team:
		if int(p.hp) > 0:
			n += 1
	return n

# --- the other player's Pokémon ---------------------------------------------------------------------------------------

## Both trainers throw toward the middle (a third of the way over), so neither Pokémon stands on top of its trainer.
func _follow_dist() -> float:
	if trainer_node != null and is_instance_valid(trainer_node):
		return clampf(_flat(trainer_node.position - f.pos).length() * 0.33, FOLLOW, 6.0)
	return FOLLOW

## The other trainer's name tag stays off during the battle (it hid the fight).
func _tag(on: bool) -> void:
	var r = f.get("remote")
	if r != null and r.players.has(foe_id):
		var t = r.players[foe_id].get("tag")
		if t != null and is_instance_valid(t):
			t.visible = on

func _foe_spot() -> Vector3:
	if foe_node != null and is_instance_valid(foe_node):
		return foe_node.position
	if trainer_node != null and is_instance_valid(trainer_node):
		return trainer_node.position
	return f.pos + Vector3(0, 0, 6)

## They threw out a Pokémon: it appears where their side says it is (else in front of them).
func _foe_send(i: int, hp: int) -> void:
	if i < 0 or i >= foe_team.size():
		return
	while _foe_sending:
		await get_tree().process_frame
	_foe_sending = true
	foe_out = i
	var mon: Dictionary = foe_team[i]
	mon.hp = hp
	foe = BattleRules.make(mon, false)
	foe.name = "the opposing " + Save.display_name(mon)
	_seen(int(mon.dex))
	_foe_down = false
	if hud:
		hud.show_trainer_balls(_foe_left(), foe_team.size())
	var from: Vector3 = trainer_node.position if trainer_node != null and is_instance_valid(trainer_node) else f.pos + Vector3(0, 0, 6)
	var spot: Vector3 = from + _flat(f.pos - from).normalized() * clampf(_flat(f.pos - from).length() * 0.33, 2.4, 6.0)
	if _target.has("p") and int(_target.get("dex", 0)) == int(mon.dex):
		var p: Array = _target.p
		spot = Vector3(float(p[0]), float(p[1]), float(p[2]))
	spot.y = f.height_at(spot.x, spot.z)
	_say("%s sent out %s!" % [foe_name, Save.display_name(mon)], 1)
	f.se("seq_se_dp_nageru")
	await _ball_arc(from + Vector3(0, 1.4, 0), spot + Vector3(0, 0.3, 0), 0.5)
	if over:
		_foe_sending = false
		return
	f.se("seq_se_dp_bowa4")
	_flash(spot + Vector3(0, 0.4, 0), Color(1, 1, 1))
	if foe_node != null and is_instance_valid(foe_node):
		foe_node.queue_free()
	foe_node = await _evo_model(int(mon.dex), spot, int(mon.get("size", 128)))
	if over:
		foe_node.queue_free()
		_foe_sending = false
		return
	_lock_left = 1.5
	foe_h = float(foe_node.get_meta("h"))
	foe_off = foe_node.position.y - spot.y
	var sc: Vector3 = foe_node.get_meta("s")
	foe_node.scale = sc * 0.02
	_face(foe_node, f.pos)
	_anim(foe_node, "battle_00")
	var tw := create_tween()
	tw.tween_property(foe_node, "scale", sc, 0.3).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
	await tw.finished
	_refresh_foe()
	_foe_sending = false

## No AI: their Pokémon goes where their side streams it.
func _move_foe(dt: float) -> void:
	if foe_acting or _target.is_empty() or foe.is_empty() or int(_target.get("dex", 0)) != int(foe.mon.dex):
		return
	var p: Array = _target.get("p", [])
	if p.size() == 3:
		var to := Vector3(float(p[0]), float(p[1]), float(p[2])) + Vector3(0, foe_off, 0)
		foe_node.position = foe_node.position.lerp(to, 1.0 - exp(-12.0 * dt))
	foe_node.rotation.y = lerp_angle(foe_node.rotation.y, float(_target.get("h", 0.0)), 1.0 - exp(-12.0 * dt))
	var a := String(_target.get("a", "battle_00"))
	if a in ["battle_00", "field_00", "field_02", "field_03"]:
		_anim(foe_node, a)
	# their own status / stat stages
	foe.mon.status = String(_target.get("status", ""))
	var stg: Dictionary = _target.get("stg", {}) if _target.get("stg") is Dictionary else {}
	for k in foe.stages:
		foe.stages[k] = int(stg.get(k, 0))

## Only your own Pokémon ticks here (poison, Leftovers...); theirs ticks on their side.
func _ticks(dt: float) -> void:
	var r := BattleRules.step(me, foe, dt)
	for l in r.lines:
		_say(l)
	if int(r.hurt) != 0:
		_refresh_me()

func _process(dt: float) -> void:
	super._process(dt)
	_self_t -= dt
	if over or not _started or me.is_empty() or _base_hp < 0 or _showing > 0 or _self_t > 0.0:
		return
	var hp := int(me.mon.hp)
	if hp != _base_hp:
		net.bt({"t": "bt_self", "sid": sid, "d": hp - _base_hp})
		_base_hp = hp
		_self_t = 0.25

## What goes out with your field state: your Pokémon in this battle.
func net_b():
	if over or me.is_empty() or me_node == null or not is_instance_valid(me_node):
		return null
	var at := me_node.position - Vector3(0, me_off, 0)
	var stg := {}
	for k in me.stages:
		if int(me.stages[k]) != 0:
			stg[k] = int(me.stages[k])
	return {"dex": int(me.mon.dex), "shiny": bool(me.mon.get("shiny", false)), "size": int(me.mon.get("size", 128)),
		"p": [snappedf(at.x, 0.01), snappedf(at.y, 0.01), snappedf(at.z, 0.01)], "h": snappedf(me_node.rotation.y, 0.01),
		"a": String(me_node.motion) if String(me_node.motion) != "" else "battle_00", "sid": sid,
		"status": String(me.mon.status), "stg": stg}

# --- hits -------------------------------------------------------------------------------------------------------------

func _apply_hit(a: Dictionary, d: Dictionary, id: int) -> Dictionary:
	if a == me:
		# your move: worked out here, the server checks and applies it (the foe's HP comes back from it)
		var before := int(foe.mon.hp)
		var stun := float(foe.stun)
		var r := BattleRules.use_move(me, foe, id)
		var dmg := mini(int(r.dmg), before)
		foe.mon.hp = before
		var stg := {}
		for k in foe.stages:
			stg[k] = int(foe.stages[k])
		net.bt({"t": "bt_hit", "sid": sid, "mv": id, "dmg": dmg, "crit": bool(r.crit), "eff": float(r.eff),
			"miss": not bool(r.hit), "status": String(foe.mon.status), "stages": stg, "flinch": float(foe.stun) > stun})
		return r
	# their move, as the server passed it
	var m := _incoming_r
	var name := String(BattleRules.mv(id).get("name", "?"))
	var r := {"hit": not bool(m.get("miss", false)), "dmg": int(m.get("dmg", 0)), "eff": float(m.get("eff", 1.0)),
		"crit": bool(m.get("crit", false)), "lines": ["%s used %s!" % [BattleRules.cap(foe.name), name]], "heal": 0, "self": false}
	if not r.hit:
		r.lines.append("%s avoided the attack!" % BattleRules.cap(me.name))
	else:
		if r.crit:
			r.lines.append("A critical hit!")
		if float(r.eff) == 0.0:
			r.lines.append("It doesn't affect %s..." % me.name)
		elif float(r.eff) > 1.0:
			r.lines.append("It's super effective!")
		elif float(r.eff) < 1.0:
			r.lines.append("It's not very effective...")
		var st := String(m.get("status", me.mon.status))
		if st != String(me.mon.status):
			me.mon.status = st
			if st == "slp":
				me.sleep = randi_range(1, 3) * BattleRules.TURN_S
			elif st == "tox":
				me.tox = 0
		var stg: Dictionary = m.get("stages", {}) if m.get("stages") is Dictionary else {}
		for k in stg:
			if me.stages.has(k):
				me.stages[k] = int(stg[k])
		if bool(m.get("flinch", false)):
			me.stun = 1.2
	if _pend_hp >= 0:
		me.mon.hp = _pend_hp
		_pend_hp = -1
	return r

## Their hit on your Pokémon: shown with their Pokémon's own motion, then your HP from the server.
func _remote_hit(m: Dictionary) -> void:
	if me.is_empty() or me_node == null or not is_instance_valid(me_node) or foe_node == null or not is_instance_valid(foe_node) \
			or foe.is_empty():
		return
	_showing += 1
	_incoming_r = m
	_me_iframes = 0.0                      # the server already counted it
	foe_acting = true
	await _act(foe, foe_node, foe_off, me, me_node, me_off, me_h, int(m.get("mv", BattleRules.STRUGGLE)))
	foe_acting = false
	_showing -= 1
	if _pend_hp >= 0 and not me.is_empty():
		me.mon.hp = _pend_hp
		_pend_hp = -1
		_refresh_me()
	if not over and not me.is_empty() and BattleRules.fainted(me):
		_my_fainted()

# --- send-outs, faints, the end ---------------------------------------------------------------------------------------

## The server has to agree first (it keeps who is out); then the usual throw.
func _send_out(i: int) -> void:
	_out_ok = -1
	for attempt in 2:
		net.bt({"t": "bt_out", "sid": sid, "i": i})
		var t := 0.0
		while _out_ok != i and t < 1.6 and not over:
			await get_tree().process_frame
			t += get_process_delta_time()
		if _out_ok == i or over:
			break
	if over:
		return
	_my_down = false
	await super._send_out(i)
	_base_hp = int(me.mon.hp)

func _party_tap(i: int) -> void:
	if not _started:
		return
	super._party_tap(i)

func _foe_fainted() -> void:
	if not _foe_down or over or foe_node == null or not is_instance_valid(foe_node):
		return
	_foe_down = false
	var node := foe_node
	f.se("seq_se_dp_poke_dead3")
	_say("%s fainted!" % BattleRules.cap(foe.name))
	if hud:
		hud.show_trainer_balls(_foe_left(), foe_team.size())
	var down := _once(node, "down_00")
	if down > 0.0:
		await _wait(minf(down, 1.6))
	if not is_instance_valid(node):
		return
	var tw := create_tween()
	tw.tween_property(node, "scale", node.scale * 0.02, 0.6).set_delay(0.3)
	await tw.finished
	if is_instance_valid(node):
		node.queue_free()
	if foe_node == node:
		foe_node = null

func _my_fainted() -> void:
	if _my_down or over or me_node == null or not is_instance_valid(me_node):
		return
	_my_down = true
	paused = false
	await super._my_fainted()

## Nobody left: the server ends it (bt_end).
func _blackout() -> void:
	_say("You have no more Pokémon that can fight!")

func _finish(won: bool, why: String) -> void:
	if over or _server_end:
		return
	_server_end = true
	queued = -1
	var t := 0.0
	while _showing > 0 and t < 3.0:          # let the last hit play first
		await get_tree().process_frame
		t += get_process_delta_time()
	paused = true
	if won:
		Music.play(_song("win_trainer", "seq_wintrainer"))
		if why == "forfeit":
			_say("%s gave up the battle!" % foe_name, 1)
		elif why == "gone":
			_say("%s left the battle." % foe_name, 1)
		else:
			_say("You defeated %s!" % foe_name, 1)
		if me_node != null and is_instance_valid(me_node):
			_once(me_node, "glad_00")
	else:
		_say("You lost to %s." % foe_name if why != "forfeit" else "You gave up the battle.", 2)
	await _wait(2.4)
	await _recall()
	_end("win" if won else "lose")

func _end(result: String) -> void:
	if over:
		return
	if not _server_end and _started:
		net.bt({"t": "bt_quit", "sid": sid})
	_server_end = true
	Save.data["party"] = _snap                 # a PvP battle leaves your party as it was
	TouchControls.hide_chip("forfeit")
	_tag(true)
	for c in [[net.battle_msg, _on_msg], [net.moved, _on_moved], [net.left, _on_left]]:
		if (c[0] as Signal).is_connected(c[1]):
			(c[0] as Signal).disconnect(c[1])
	if foe_node != null and is_instance_valid(foe_node):
		var n := foe_node
		var tw := create_tween()
		tw.tween_property(n, "scale", n.scale * 0.02, 0.4)
		tw.tween_callback(n.queue_free)
	super._end(result)
