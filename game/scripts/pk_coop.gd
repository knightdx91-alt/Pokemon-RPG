class_name PkCoop
extends RtBattle
## Multiplayer part (e): two teammates fight one wild Pokémon together (tools/pokemon/multiplayer.md). The fight is
## rt_battle.gd's own on both sides. The one who met the Pokémon is the HOST: its foe's HP, its moves and whom it attacks
## live there (as in a normal wild battle). The teammate is the GUEST: its client shows the same foe where the host's
## battle stream ("b".f, pk_remote.gd) puts it and sends each hit its own Pokémon lands to the host ("co_hit"); the host
## applies it, and the foe's attacks on the guest's Pokémon go the other way. Each side keeps its own party's HP. Both
## get EXP when the foe faints or is caught; either can catch it (the server takes the first ball that holds). Trainer battles are split instead (pk_field._trainer_battle:
## each teammate fights half of the trainer's team at once, a double battle), so they need nothing here.

var net: PkNet
var sid := ""
var mate := ""                     # the teammate's player id
var mate_name := "Your partner"
var host := true
var ally := {}                     # host: the teammate's Pokémon as a battler (its record from "co_out")
var _aim_ally := false
var _sent_end := false
var _host_end := false
var _incoming_r := {}
var ally_hits := 0                 # (counts for the two-client test, tools/pk_mp_test5.gd)
var sent_hits := 0
var foe_hits_ally := 0

## You met a wild Pokémon with your teammate near: fight it as usual and ask them in.
static func begin_host(field, w: Dictionary, level: int, n: PkNet, mate_id: String, name: String) -> PkCoop:
	var b := PkCoop.new()
	b.host = true
	b.net = n
	b.mate = mate_id
	b.mate_name = name
	b.sid = "co%08x" % randi()                 # 32 random bits: a catch claim is kept for 10 minutes
	field.add_child(b)
	n.co_msg.connect(b._on_co)
	b._begin(field, w, level, "", {})          # returns at its first wait; the foe is made by then
	var rec: Dictionary = (b.foe.mon as Dictionary).duplicate(true)
	rec["max"] = BattleRules.max_hp(b.foe)
	n.co({"t": "co_start", "sid": b.sid, "kind": "wild", "mon": rec,
		"at": RtBattle._v3(w.node.position - Vector3(0, float(w.offset), 0))})
	return b

## Your teammate asked you in ("co_start"): the same wild Pokémon appears where theirs stands.
static func begin_guest(field, n: PkNet, m: Dictionary) -> PkCoop:
	var b := PkCoop.new()
	b.host = false
	b.net = n
	b.mate = String(m.get("from", ""))
	b.sid = String(m.get("sid", ""))
	var r = field.get("remote")
	if r != null and r.players.has(b.mate):
		b.mate_name = String(r.players[b.mate].get("name", "Your partner"))
	field.add_child(b)
	n.co_msg.connect(b._on_co)
	b._guest_start(field, m)
	return b

func _guest_start(field, m: Dictionary) -> void:
	f = field
	var mon: Dictionary = PkPvp._ints(m.get("mon", {}))
	mon.erase("max")
	var at := Vector3.ZERO
	var a: Array = m.get("at", [0, 0, 0])
	if a.size() == 3:
		at = Vector3(float(a[0]), float(a[1]), float(a[2]))
	at.y = f.height_at(at.x, at.z)
	net.co({"t": "co_join", "sid": sid})
	var node := await _evo_model(int(mon.dex), at, int(mon.get("size", 128)))
	if not is_inside_tree():
		return
	var w := {"node": node, "offset": node.position.y - at.y, "h": float(node.get_meta("h")), "sp": {"dex": int(mon.dex)},
		"roll": int(mon.get("size", 128))}
	_begin(f, w, int(mon.level), "You joined %s against the wild %s!" % [mate_name, BattleRules.cap(Save.display_name(mon))], mon)

## The guest's foe model was made here (the host's is the field's own wild Pokémon).
func guest_foe() -> Node3D:
	return foe_node if not host else null

# --- messages ---------------------------------------------------------------------------------------------------------

func _on_co(m: Dictionary) -> void:
	if String(m.get("sid", "")) != sid or over:
		return
	match String(m.get("t", "")):
		"co_out":                                    # host: the teammate's Pokémon now out
			if host:
				var mon: Dictionary = PkPvp._ints(m.get("mon", {}))
				mon.erase("max")
				ally = BattleRules.make(mon)
				ally.name = "%s's %s" % [mate_name, Save.display_name(mon)]
				_say("%s sent out %s!" % [mate_name, Save.display_name(mon)], 2)
		"co_hit":
			if host:
				_ally_hit(PkPvp._ints(m))
			else:
				_remote_hit(PkPvp._ints(m))
		"co_leave", "co_no", "co_gone":
			if _claim == "wait" and String(m.t) == "co_gone":
				_claim = "gone"
				return
			if host:
				if not ally.is_empty() or String(m.t) == "co_leave":
					_say("%s left the battle." % mate_name, 2)
				ally = {}
			else:
				_host_finish("gone")
		"co_end":
			if not host and String(m.get("result", "")) != "caught":
				_host_finish(String(m.get("result", "")))
		"co_catch_ok":
			_claim = "ok"
		"co_catch_no":
			_claim = "no"
		"co_caught":
			_mate_caught(String(m.get("name", mate_name)))

## Host: the teammate's Pokémon hit the foe (worked out on their side, as your own hits are on yours).
func _ally_hit(m: Dictionary) -> void:
	if foe.is_empty() or foe_node == null or not is_instance_valid(foe_node) or paused or BattleRules.fainted(foe):
		return
	ally_hits += 1
	var id := int(m.get("mv", BattleRules.STRUGGLE))
	var mv := BattleRules.mv(id)
	var an = _ally_node()
	if hud and an != null:
		hud.banner(an, float(an.get_meta("h", 0.5)), String(mv.get("name", "?")), true)
	_say("%s used %s!" % [BattleRules.cap(String(ally.get("name", mate_name))), String(mv.get("name", "?"))], 0)
	if bool(m.get("miss", false)):
		_say("%s avoided the attack!" % BattleRules.cap(foe.name))
		return
	var dmg := clampi(int(m.get("dmg", 0)), 0, int(foe.mon.hp))
	foe.mon.hp = int(foe.mon.hp) - dmg
	var st := String(m.get("status", foe.mon.status))
	if st != String(foe.mon.status) and st in ["", "par", "psn", "tox", "brn", "slp", "frz"]:
		foe.mon.status = st
		if st == "slp":
			foe.sleep = randi_range(1, 3) * BattleRules.TURN_S
	var stg: Dictionary = m.get("stages", {}) if m.get("stages") is Dictionary else {}
	for k in stg:
		if foe.stages.has(k):
			foe.stages[k] = int(stg[k])
	if bool(m.get("flinch", false)):
		foe.stun = 1.2
	if dmg > 0:
		var eff := float(m.get("eff", 1.0))
		f.se("seq_se_dp_kouka_h" if eff > 1.0 else ("seq_se_dp_kouka_l" if eff < 1.0 else "seq_se_dp_kouka_m"))
		_shake(foe_node)
		_flash(foe_node.position + Vector3(0, foe_h * 0.5 - foe_off, 0), SvUi.TYPE_COLORS.get(String(mv.get("type", "Normal")), Color.WHITE))
		if bool(m.get("crit", false)):
			_say("A critical hit!")
		if eff > 1.0:
			_say("It's super effective!")
		elif eff < 1.0:
			_say("It's not very effective...")
		if not BattleRules.fainted(foe):
			_once(foe_node, "damage_00")
	_refresh_foe()
	if BattleRules.fainted(foe):
		_foe_fainted()

func _ally_node() -> PokemonModel:
	var r = f.get("remote")
	return r.battler_node(mate) if r != null else null

## Guest: the foe's move on your Pokémon, as the host worked it out.
func _remote_hit(m: Dictionary) -> void:
	if me.is_empty() or me_node == null or not is_instance_valid(me_node) or foe_node == null or not is_instance_valid(foe_node):
		return
	_incoming_r = m
	_me_iframes = 0.0
	foe_acting = true
	await _act(foe, foe_node, foe_off, me, me_node, me_off, me_h, int(m.get("mv", BattleRules.STRUGGLE)))
	foe_acting = false

# --- the foe ----------------------------------------------------------------------------------------------------------

func _move_foe(dt: float) -> void:
	if not host:
		_follow_host(dt)
		return
	var an := _ally_node()
	var ally_ok := not ally.is_empty() and an != null and not BattleRules.fainted(ally)
	if not ally_ok or foe_acting:
		_aim_ally = false
		super._move_foe(dt)
		return
	if foe_next < 0:
		foe_next = _foe_pick()
		_aim_ally = randf() < 0.45                 # it goes for either Pokémon
		_aim_trainer = false
	if not _aim_ally:
		super._move_foe(dt)
		return
	foe_cd -= dt
	var here := foe_node.position - Vector3(0, foe_off, 0)
	var target: Vector3 = an.position - Vector3(0, float(an.get_meta("floor", 0.0)), 0)
	var mid := _foe_move_id()
	var reach := _reach(mid, foe_h, float(an.get_meta("h", 0.5)))
	var gap := _flat(target - here)
	if gap.length() > reach * 0.85:
		var nx := here + gap.normalized() * minf(gap.length() - reach * 0.7, FOE_SPEED * dt)
		if not f.blocked_at(nx.x, nx.z):
			nx.y = f.height_at(nx.x, nx.z)
			foe_node.position = nx + Vector3(0, foe_off, 0)
		_anim(foe_node, "field_02")
	else:
		_anim(foe_node, "battle_00")
	_face(foe_node, target, dt, 6.0)
	if foe_cd <= 0.0 and gap.length() <= reach:
		_foe_at_ally(an)

func _foe_at_ally(an: PokemonModel) -> void:
	var id := _foe_move_id()
	var why := BattleRules.can_act(foe)
	foe_cd = 1.0
	if why != "":
		if why != "*":
			_say(why)
		return
	if foe_next >= 0:
		foe.mon.moves[foe_next].pp = maxi(0, int(foe.mon.moves[foe_next].pp) - 1)
	foe_cd = BattleRules.cooldown(foe, id) * randf_range(1.2, 1.6)
	foe_next = -1
	foe_acting = true
	var r = f.get("remote")
	if r != null and r.players.has(mate) and r.players[mate].b is Dictionary:
		ally.mon.hp = int(r.players[mate].b.get("hp", ally.mon.hp))      # their own side keeps it
	await _act(foe, foe_node, foe_off, ally, an, float(an.get_meta("floor", 0.0)), float(an.get_meta("h", 0.5)), id)
	foe_acting = false

## Guest: the foe goes where the host's battle stream says.
func _follow_host(dt: float) -> void:
	if foe_acting or foe.is_empty():
		return
	var r = f.get("remote")
	if r == null or not r.players.has(mate) or not (r.players[mate].b is Dictionary):
		return
	var fo = r.players[mate].b.get("f")
	if not (fo is Dictionary) or int(fo.get("dex", 0)) != int(foe.mon.dex):
		return
	var p: Array = fo.get("p", [])
	if p.size() == 3:
		var to := Vector3(float(p[0]), float(p[1]), float(p[2])) + Vector3(0, foe_off, 0)
		foe_node.position = foe_node.position.lerp(to, 1.0 - exp(-12.0 * dt))
	foe_node.rotation.y = lerp_angle(foe_node.rotation.y, float(fo.get("h", 0.0)), 1.0 - exp(-12.0 * dt))
	var a := String(fo.get("a", "battle_00"))
	if a in ["battle_00", "field_00", "field_02", "field_03"]:
		_anim(foe_node, a)
	foe.mon.hp = int(fo.get("hp", foe.mon.hp))
	foe.mon.status = String(fo.get("status", ""))

## Guest: only your own Pokémon ticks here.
func _ticks(dt: float) -> void:
	if host:
		super._ticks(dt)
		return
	var r := BattleRules.step(me, foe, dt)
	for l in r.lines:
		_say(l)
	if int(r.hurt) != 0:
		_refresh_me()
		if BattleRules.fainted(me):
			_my_fainted()

# --- hits -------------------------------------------------------------------------------------------------------------

func _apply_hit(a: Dictionary, d: Dictionary, id: int) -> Dictionary:
	if host and a == foe and d == ally:
		# the foe's move on the teammate's Pokémon: worked out here, applied on their side
		var stun := float(ally.stun)
		foe_hits_ally += 1
		var r := BattleRules.use_move(foe, ally, id)
		var stg := {}
		for k in ally.stages:
			stg[k] = int(ally.stages[k])
		net.co({"t": "co_hit", "sid": sid, "mv": id, "dmg": mini(int(r.dmg), 999), "crit": bool(r.crit), "eff": float(r.eff),
			"miss": not bool(r.hit), "status": String(ally.mon.status), "stages": stg, "flinch": float(ally.stun) > stun})
		return r
	if not host and a == me:
		# your move on the shared foe: worked out here, the host applies it (its HP comes back in its stream)
		var before := int(foe.mon.hp)
		var stun := float(foe.stun)
		var r := BattleRules.use_move(me, foe, id)
		var dmg := mini(int(r.dmg), before)
		foe.mon.hp = before
		sent_hits += 1
		var stg := {}
		for k in foe.stages:
			stg[k] = int(foe.stages[k])
		net.co({"t": "co_hit", "sid": sid, "mv": id, "dmg": dmg, "crit": bool(r.crit), "eff": float(r.eff),
			"miss": not bool(r.hit), "status": String(foe.mon.status), "stages": stg, "flinch": float(foe.stun) > stun})
		return r
	if not host and a == foe:
		var m := _incoming_r
		var name := String(BattleRules.mv(id).get("name", "?"))
		var r := {"hit": not bool(m.get("miss", false)), "dmg": int(m.get("dmg", 0)), "eff": float(m.get("eff", 1.0)),
			"crit": bool(m.get("crit", false)), "lines": ["%s used %s!" % [BattleRules.cap(foe.name), name]], "heal": 0, "self": false}
		if not r.hit:
			r.lines.append("%s avoided the attack!" % BattleRules.cap(me.name))
			return r
		me.mon.hp = maxi(0, int(me.mon.hp) - int(r.dmg))
		if r.crit:
			r.lines.append("A critical hit!")
		if float(r.eff) > 1.0:
			r.lines.append("It's super effective!")
		elif float(r.eff) < 1.0 and float(r.eff) > 0.0:
			r.lines.append("It's not very effective...")
		var st := String(m.get("status", me.mon.status))
		if st != String(me.mon.status):
			me.mon.status = st
			if st == "slp":
				me.sleep = randi_range(1, 3) * BattleRules.TURN_S
		var stg: Dictionary = m.get("stages", {}) if m.get("stages") is Dictionary else {}
		for k in stg:
			if me.stages.has(k):
				me.stages[k] = int(stg[k])
		if bool(m.get("flinch", false)):
			me.stun = 1.2
		return r
	return super._apply_hit(a, d, id)

## The foe is drawn by this battle on both sides: the teammate's own copy stays hidden.
func hides_remote(id: String, what: String) -> bool:
	return id == mate and what == "foe"

# --- send-outs and endings --------------------------------------------------------------------------------------------

func _send_out(i: int) -> void:
	await super._send_out(i)
	if not host and not over and not me.is_empty():
		var rec: Dictionary = (me.mon as Dictionary).duplicate(true)
		rec["max"] = BattleRules.max_hp(me)
		net.co({"t": "co_out", "sid": sid, "mon": rec})

## Host: the foe fainted; tell the teammate at once (their EXP), then the usual ending.
func _foe_fainted() -> void:
	if host and not paused and not over and not _sent_end:
		_sent_end = true
		net.co({"t": "co_end", "sid": sid, "result": "win"})
	if not host:
		return                                 # the host says when (co_end)
	await super._foe_fainted()

## Either of you can catch it (owner, 15 Dec 2026): a ball that works is claimed with the server first, and the first
## claim wins; the other player is told who caught it and still gets EXP. A ball that fails carries the battle on.
var _claim := ""                   # "", "wait", "ok", "no"

func throw_ball() -> void:
	if paused or over:
		return
	var n := int(Save.data.get("bag", {}).get(str(ball), 0))
	if n <= 0:
		_next_ball()
		if int(Save.data.get("bag", {}).get(str(ball), 0)) <= 0:
			_say("You don't have any Poké Balls!")
			return
	if _flat(foe_node.position - f.pos).length() > 18.0:
		_say("It's too far away to throw a ball!")
		return
	paused = true
	queued = -1
	paused_catch = true
	var sc0 := foe_node.scale
	var got := await throw_at(f, foe_node, foe_off, foe_h, foe, ball, 1.0, self)
	if over or _host_end:
		return
	if got:
		_claim = "wait"
		net.co({"t": "co_catch", "sid": sid})
		var t := 0.0
		while _claim == "wait" and t < 5.0 and not over:
			await get_tree().process_frame
			t += get_process_delta_time()
		if _claim == "ok" or (_claim == "gone" and host):
			_caught()
			return
		if _claim == "no" or over or _host_end:
			return                         # they caught it first: their co_caught ends this battle
		got = false                        # no answer: the ball didn't hold
		if foe_node != null and is_instance_valid(foe_node):
			foe_node.visible = true
			foe_node.scale = sc0
	paused_catch = false
	paused = false
	foe_cd = 1.0

## The teammate's ball held: they have it; the battle ends for you too, with EXP.
func _mate_caught(name: String) -> void:
	if over or _host_end:
		return
	_host_end = true
	paused = true
	queued = -1
	if foe_node != null and is_instance_valid(foe_node):
		var tw := create_tween()
		tw.tween_property(foe_node, "scale", foe_node.scale * 0.02, 0.3)
	f.se("seq_se_dp_getting")
	_say("%s caught %s!" % [name, BattleRules.cap(Save.display_name(foe.mon))], 2)
	await _wait(1.4)
	await _give_exp()
	await _wait(0.6)
	await _recall()
	await _evolutions()
	_end("caught_by")

## Guest: the host's battle ended.
func _host_finish(result: String) -> void:
	if over or _host_end:
		return
	_host_end = true
	paused = true
	queued = -1
	match result:
		"win":
			Music.play(_song("win_wild", "seq_winpoke"))
			_say("%s fainted!" % BattleRules.cap(foe.name))
			if foe_node != null and is_instance_valid(foe_node):
				_once(foe_node, "down_00")
				var tw := create_tween()
				tw.tween_property(foe_node, "scale", foe_node.scale * 0.02, 0.6).set_delay(0.6)
			if me_node != null and is_instance_valid(me_node):
				_once(me_node, "glad_00")
			await _wait(1.2)
			await _give_exp()
			await _wait(0.6)
			await _recall()
			await _evolutions()
			_end("win")
			return
		"caught":
			_say("%s caught %s!" % [mate_name, BattleRules.cap(Save.display_name(foe.mon))], 2)
		"run":
			_say("%s got away." % mate_name, 2)
		"gone":
			_say("%s left the battle." % mate_name, 2)
		_:
			_say("The wild %s ran away!" % BattleRules.cap(Save.display_name(foe.mon)), 1)
	await _wait(1.6)
	await _recall()
	_end("run")

## Guest with no Pokémon left: out of the fight (and home, as always).
func _blackout() -> void:
	if not host and not _sent_end:
		_sent_end = true
		net.co({"t": "co_leave", "sid": sid})
	await super._blackout()

func _end(result: String) -> void:
	if over:
		return
	if not _sent_end:
		_sent_end = true
		if host:
			net.co({"t": "co_end", "sid": sid, "result": result})
		elif not _host_end and result != "caught":
			net.co({"t": "co_leave", "sid": sid})
	if net.co_msg.is_connected(_on_co):
		net.co_msg.disconnect(_on_co)
	super._end(result)
