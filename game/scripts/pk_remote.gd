class_name PkRemote
extends Node3D
## Other players in your area (multiplayer part a, tools/pokemon/multiplayer.md): their trainer model (hero / heroine) with
## their partner on the head / shoulder, their follower walking their trail, their mount when they ride, and a name tag.
## Part (b): walk up to one and Talk = Battle / Trade / Team up / Block; their requests arrive as a question you answer with a
## tap (never automatically); team-mates get a star on their tags; chat shows as a bubble over the speaker and a line on screen. Positions and headings are drawn 100 ms behind the newest update and
## interpolated between updates, so movement looks smooth at 10 updates a second. Made and removed with no loading screen.

const DELAY := 0.1                 # seconds behind the newest update
const FOLLOW_GAP := 1.2

var f                               # pk_field
var net: PkNet
var players := {}                   # id -> {d, node, hero, anim, buf, follower, fdex, mount, mdex, tag, state}
var _clock := 0.0
var team_with := ""                 # the id of your team-mate
var _asks: Array = []               # requests waiting for your answer
var _asking := false
var _my_rid := ""                   # your own request waiting for an answer
signal paired(d: Dictionary)        # an accepted battle / trade / team (parts c-e take it from here)

func setup(field, n: PkNet) -> void:
	f = field
	net = n
	net.joined.connect(_on_join)
	net.moved.connect(_on_move)
	net.left.connect(_on_leave)
	net.welcome.connect(func(_d): _clear_all())
	net.request.connect(func(d): _asks.append([d, _clock]))
	net.sent.connect(func(d): _my_rid = String(d.get("rid", "")))
	net.declined.connect(_on_declined)
	net.cancelled.connect(func(rid):
		for q in _asks.duplicate():
			if String((q[0] as Dictionary).get("rid", "")) == rid:
				_asks.erase(q))
	net.paired.connect(_on_paired)
	net.team.connect(_on_team)
	net.unteam.connect(_on_unteam)
	net.chat.connect(_on_chat)
	net.co_msg.connect(func(m):                  # part (e): your teammate's battle near you
		if String(m.get("t", "")) == "co_start" and String(m.get("from", "")) == team_with and team_with != "":
			f.start_coop(m))

func _clear_all() -> void:
	for id in players.keys():
		_on_leave(id)

func _on_join(d: Dictionary) -> void:
	var id := String(d.get("id", ""))
	if id == "" or id == net.me:
		return
	if players.has(id):
		_on_leave(id)
	if PkNet.blocks().has(String(d.get("bid", ""))):
		return
	var root := Node3D.new()
	root.name = "remote_" + id
	add_child(root)
	var gender := String(d.get("gender", "boy"))
	var hero: Node3D = f.A.glb("chara/%s.glb" % ("lge_heroine" if gender == "girl" else "lge_hero"))
	var ap: AnimationPlayer = null
	if hero:
		root.add_child(hero)
		for mi in hero.find_children("*", "MeshInstance3D", true, false):
			var mesh: Mesh = (mi as MeshInstance3D).mesh
			for i in mesh.get_surface_count():
				mesh.surface_set_material(i, PkMaterial.chara(mesh.surface_get_material(i) as BaseMaterial3D, f.A))
		var aps := hero.find_children("*", "AnimationPlayer", true, false)
		if aps.size() > 0:
			ap = aps[0]
			for a in ap.get_animation_list():
				if a in ["idle", "walk", "run"] or String(a).begins_with("ride"):
					ap.get_animation(a).loop_mode = Animation.LOOP_LINEAR
			if ap.has_animation("idle"):
				ap.play("idle")
		var pd := int(d.get("partner", 0))
		if pd > 0:
			f.attach_partner(hero, pd)
	var tag := Label3D.new()
	tag.text = String(d.get("name", "")) if String(d.get("name", "")) != "" else "Trainer %s" % String(d.get("tag", ""))
	tag.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	tag.no_depth_test = true
	tag.fixed_size = true
	tag.pixel_size = 0.0012
	tag.font_size = 30
	tag.outline_size = 8
	tag.modulate = Color(1, 1, 1)
	tag.outline_modulate = Color(0.1, 0.15, 0.35)
	tag.position = Vector3(0, 2.35, 0)
	root.add_child(tag)
	var p := _v(d.get("p", [0, 0, 0]))
	root.position = p
	root.rotation.y = float(d.get("h", 0.0))
	var person := {"node": root, "data": {"role": "online", "online_id": id, "lines": []}, "anim": null, "home": p,
		"fought": false}
	f.people.append(person)                 # walk up to them: the field's Talk prompt opens the menu (interact)
	players[id] = {"d": d, "node": root, "hero": hero, "anim": ap, "buf": [[_clock, p, float(d.get("h", 0.0))]],
		"follower": null, "fdex": 0, "mount": null, "mdex": 0, "tag": tag, "state": "", "trail": [], "person": person,
		"name": tag.text, "bubble": null, "b": null, "bmon": null, "bmdex": 0, "bfoe": null, "bfdex": 0}
	if String(d.get("team", "")) != "":
		_set_star(id, true)
	_apply_state(id, String(d.get("s", "idle")))
	_want_follower(id, d.get("follower"))
	_want_mount(id, d.get("mount"))

func _on_move(d: Dictionary) -> void:
	var id := String(d.get("id", ""))
	if not players.has(id):
		return
	var pl: Dictionary = players[id]
	if d.has("p"):
		var buf: Array = pl.buf
		buf.append([_clock, _v(d.p), float(d.get("h", (buf[-1] as Array)[2]))])
		while buf.size() > 12:
			buf.pop_front()
	if d.has("s"):
		_apply_state(id, String(d.s))
	if d.has("follower"):
		_want_follower(id, d.follower)
	if d.has("mount"):
		_want_mount(id, d.mount)
	for k in ["follower", "mount", "partner", "s"]:
		if d.has(k):
			(pl.d as Dictionary)[k] = d[k]
	if d.has("b"):
		pl.b = d.b if d.b is Dictionary else null
		_want_battle(id)

func _on_leave(id: String) -> void:
	if not players.has(id):
		return
	var pl: Dictionary = players[id]
	f.people.erase(pl.person)
	if id == team_with:
		team_with = ""
	for k in ["node", "follower", "mount", "bmon", "bfoe"]:
		if pl[k] != null and is_instance_valid(pl[k]):
			(pl[k] as Node).queue_free()
	players.erase(id)

# --- part (b): interactions -----------------------------------------------------------------------------------------------

## The menu for a player you walk up to (pk_field._talk sends "online" people here).
func interact(id: String) -> void:
	if not players.has(id) or f._busy:
		return
	var nm := String(players[id].name)
	var team_label := "Leave team" if team_with == id else "Team up"
	f._busy = true
	var m := ZaMenu.open_list(f, ["Battle", "Trade", team_label, "Block", "Cancel"], nm)
	await m.closed
	f._busy = false
	if not players.has(id):
		return
	match m.picked:
		0:
			_ask(id, "battle", "Asked %s to battle…" % nm)
		1:
			_ask(id, "trade", "Asked %s to trade…" % nm)
		2:
			if team_with == id:
				net.leave_team()
			else:
				_ask(id, "team", "Asked %s to team up…" % nm)
		3:
			block(id)

func _ask(id: String, kind: String, note: String) -> void:
	net.ask(id, kind)
	f._show_toast(note)

## Hide a player from yourself (and you from them); kept on this device. Restricts nobody else.
func block(id: String) -> void:
	if not players.has(id):
		return
	var bid := String((players[id].d as Dictionary).get("bid", ""))
	var nm := String(players[id].name)
	net.block(bid, true)
	_on_leave(id)
	f._show_toast("%s is blocked. (Settings can unblock.)" % nm)

const KIND_WORDS := {"battle": "battle", "trade": "trade", "team": "team up"}

func _on_declined(d: Dictionary) -> void:
	_my_rid = ""
	var who := String(players[String(d.get("to", ""))].name) if players.has(String(d.get("to", ""))) else "They"
	match String(d.get("why", "")):
		"no":
			f._show_toast("%s said no." % who)
		"late":
			f._show_toast("%s didn't answer in time." % who)
		"busy":
			f._show_toast("Wait for your last request to be answered.")
		_:
			f._show_toast("%s isn't here any more." % who)

func _on_paired(d: Dictionary) -> void:
	_my_rid = ""
	var kind := String(d.get("kind", ""))
	var nm := String(d.get("name", "They"))
	if kind == "team":
		team_with = String(d.get("with", ""))
		f._show_toast("You and %s are a team!" % nm)
	elif kind == "battle":
		f._show_toast("Battle with %s!" % nm)
		f.start_pvp(d)                           # part (d): pk_pvp.gd
	else:
		var tr := PkTrade.new()                  # part (c): the trade table (pk_trade.gd)
		tr.setup(f, net, String(d.get("sid", "")), nm)
		f.add_child(tr)
		trade = tr
	paired.emit(d)

var trade: PkTrade = null

func _on_team(ids: Array) -> void:
	for i in ids:
		_set_star(String(i), true)
	if ids.has(net.me):
		for i in ids:
			if String(i) != net.me:
				team_with = String(i)

func _on_unteam(ids: Array) -> void:
	for i in ids:
		_set_star(String(i), false)
	if ids.has(net.me) or ids.has(team_with):
		if team_with != "":
			f._show_toast("The team split up.")
		team_with = ""

func _set_star(id: String, on: bool) -> void:
	if not players.has(id):
		return
	var pl: Dictionary = players[id]
	(pl.tag as Label3D).text = ("★ " if on else "") + String(pl.name)
	(pl.tag as Label3D).modulate = Color(1.0, 0.86, 0.3) if on else Color(1, 1, 1)

## Chat (owner, 14 Dec 2026: free text on both servers): a bubble over the speaker for 6 s and a line on screen.
func _on_chat(d: Dictionary) -> void:
	var id := String(d.get("id", ""))
	var text := String(d.get("text", ""))
	var who: Node3D = f.player if id == net.me else (players[id].node if players.has(id) else null)
	if who == null:
		return
	var old = who.get_meta("bubble", null)
	if old != null and is_instance_valid(old):
		(old as Node).queue_free()
	var b := Label3D.new()
	b.text = text
	b.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	b.no_depth_test = true
	b.fixed_size = true
	b.pixel_size = 0.0011
	b.font_size = 28
	b.outline_size = 10
	b.width = 520.0
	b.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	b.outline_modulate = Color(0.05, 0.08, 0.2)
	b.position = Vector3(0, 2.75, 0)
	who.add_child(b)
	who.set_meta("bubble", b)
	var tw := b.create_tween()
	tw.tween_interval(6.0)
	tw.tween_property(b, "modulate:a", 0.0, 0.6)
	tw.tween_callback(b.queue_free)
	f._show_toast("%s: %s" % [String(d.get("name", "")), text])

func _ask_next() -> void:
	if _asking or _asks.is_empty() or f._busy or f.battle != null or f._fading:
		return
	var q: Array = _asks.pop_front()
	var d: Dictionary = q[0]
	if _clock - float(q[1]) > 28.0:
		return                                  # too late to answer (the server waits 30 s)
	_asking = true
	var rid := String(d.get("rid", ""))
	var nm := String(d.get("name", "Someone"))
	await f._say(["%s wants to %s." % [nm, KIND_WORDS.get(String(d.get("kind", "")), "play")]])
	f._busy = true
	var m := ZaMenu.open_list(f, ["Accept", "Decline"], "")
	await m.closed
	f._busy = false
	net.answer(rid, m.picked == 0)
	_asking = false

func _v(a) -> Vector3:
	if a is Array and (a as Array).size() == 3:
		return Vector3(float(a[0]), float(a[1]), float(a[2]))
	return Vector3.ZERO

func _apply_state(id: String, s: String) -> void:
	var pl: Dictionary = players[id]
	pl.state = s
	var ap: AnimationPlayer = pl.anim
	if ap == null:
		return
	var want := s if ap.has_animation(s) else ("walk" if s.begins_with("walk") else "idle")
	if ap.has_animation(want) and ap.current_animation != want:
		ap.play(want, 0.15)

func _want_follower(id: String, fo) -> void:
	var pl: Dictionary = players[id]
	var dex := int(fo.get("dex", 0)) if fo is Dictionary else 0
	if dex == int(pl.fdex):
		return
	if pl.follower != null and is_instance_valid(pl.follower):
		(pl.follower as Node).queue_free()
	pl.follower = null
	pl.fdex = dex
	if dex <= 0:
		return
	var path: String = await ModelCache.fetch(ModelCache.key_for(dex, 0, bool(fo.get("shiny", false))))
	if path == "":
		path = await ModelCache.fetch(ModelCache.key_for(dex))
	if path == "" or not players.has(id) or int(players[id].fdex) != dex:
		return
	var pm := PokemonModel.new()
	add_child(pm)
	if not pm.load_model(path):
		pm.queue_free()
		return
	f._lit(pm)
	var b := pm.visible_aabb()
	var sc := BattleRules.world_scale(pm, dex, 128, b)
	sc *= f.display_boost(b.size.y * sc)
	pm.scale = Vector3.ONE * sc
	pm.set_meta("floor", -pm.posed_floor() * sc)
	pm.set_meta("h", b.size.y * sc)
	_mon_anim(pm, "field_00")
	pm.position = (pl.node as Node3D).position
	pl.follower = pm

# --- parts (d)-(e): the Pokémon a player is battling with and its foe (their "b" state), seen by everyone nearby ---------

func _want_battle(id: String) -> void:
	var pl: Dictionary = players[id]
	var b = pl.b
	var md := int(b.get("dex", 0)) if b is Dictionary else 0
	var fo = b.get("f") if b is Dictionary else null
	var fd := int(fo.get("dex", 0)) if fo is Dictionary else 0
	if md != int(pl.bmdex):
		_battle_model(id, "bmon", "bmdex", md, b)
	if fd != int(pl.bfdex):
		_battle_model(id, "bfoe", "bfdex", fd, fo)

func _battle_model(id: String, slot: String, key: String, dex: int, d) -> void:
	var pl: Dictionary = players[id]
	if pl[slot] != null and is_instance_valid(pl[slot]):
		(pl[slot] as Node).queue_free()
	pl[slot] = null
	pl[key] = dex
	if dex <= 0:
		return
	var shiny := bool(d.get("shiny", false)) if d is Dictionary else false
	var path: String = await ModelCache.fetch(ModelCache.key_for(dex, 0, shiny))
	if path == "":
		path = await ModelCache.fetch(ModelCache.key_for(dex))
	if path == "" or not players.has(id) or int(players[id][key]) != dex:
		return
	var pm := PokemonModel.new()
	add_child(pm)
	if not pm.load_model(path):
		pm.queue_free()
		return
	f._lit(pm)
	var bb := pm.visible_aabb()
	var sc := BattleRules.world_scale(pm, dex, int(d.get("size", 128)) if d is Dictionary else 128, bb)
	sc *= f.display_boost(bb.size.y * sc)
	pm.scale = Vector3.ONE * sc
	if pm.motions().has("battle_00"):
		pm.play("battle_00")
	pm.set_meta("floor", -pm.posed_floor() * sc)
	pm.set_meta("h", bb.size.y * sc)
	if d is Dictionary and d.get("p") is Array:
		pm.position = _v(d.p) + Vector3(0, float(pm.get_meta("floor")), 0)
	pm.visible = false
	pl[slot] = pm

## Each frame: their battling Pokémon and its foe go where their side says, unless this player's own battle already
## draws that one (PvP: their Pokémon is your foe; co-op: their foe is yours).
func _step_battle(id: String, pl: Dictionary, dt: float) -> void:
	var b = pl.b
	for x in [["bmon", "mon", b], ["bfoe", "foe", b.get("f") if b is Dictionary else null]]:
		var pm: PokemonModel = pl[x[0]]
		if pm == null or not is_instance_valid(pm):
			continue
		var d = x[2]
		var mine = f.get("battle")
		var hidden: bool = mine != null and is_instance_valid(mine) and mine.hides_remote(id, x[1])
		pm.visible = d is Dictionary and not hidden
		if not pm.visible:
			continue
		var to := _v(d.get("p", [0, 0, 0])) + Vector3(0, float(pm.get_meta("floor", 0.0)), 0)
		pm.position = pm.position.lerp(to, 1.0 - exp(-12.0 * dt)) if pm.position.distance_to(to) < 8.0 else to
		pm.rotation.y = lerp_angle(pm.rotation.y, float(d.get("h", 0.0)), 1.0 - exp(-12.0 * dt))
		var a := String(d.get("a", "battle_00"))
		if pm.motions().has(a) and pm.motion != a:
			pm.play(a)

## Where a remote player's battling Pokémon stands now (co-op: the host's foe aims at it), or null.
func battler_node(id: String) -> PokemonModel:
	if not players.has(id):
		return null
	var pm = players[id].bmon
	return pm if pm != null and is_instance_valid(pm) else null

func _want_mount(id: String, mo) -> void:
	var pl: Dictionary = players[id]
	var dex := int(mo.get("dex", 0)) if mo is Dictionary else 0
	if dex == int(pl.mdex):
		return
	if pl.mount != null and is_instance_valid(pl.mount):
		(pl.mount as Node).queue_free()
	pl.mount = null
	pl.mdex = dex
	if dex <= 0:
		return
	var path: String = await ModelCache.fetch(ModelCache.key_for(dex))
	if path == "" or not players.has(id) or int(players[id].mdex) != dex:
		return
	var pm := PokemonModel.new()
	(pl.node as Node3D).add_child(pm)
	if not pm.load_model(path):
		pm.queue_free()
		return
	f._lit(pm)
	pm.rotation.y = 0.0
	_mon_anim(pm, "ride_00" if pm.motions().has("ride_00") else "field_00")
	pl.mount = pm

func _mon_anim(pm: PokemonModel, n: String) -> void:
	var mo := pm.motions()
	if mo.has(n):
		pm.play(n)
	elif mo.has("field_00"):
		pm.play("field_00")

func _process(dt: float) -> void:
	_clock += dt
	_ask_next()
	var t := _clock - DELAY
	for id in players:
		var pl: Dictionary = players[id]
		var buf: Array = pl.buf
		var node: Node3D = pl.node
		var p: Vector3 = (buf[-1] as Array)[1]
		var h: float = (buf[-1] as Array)[2]
		for i in range(buf.size() - 1, 0, -1):
			var a: Array = buf[i - 1]
			var b: Array = buf[i]
			if float(a[0]) <= t and t <= float(b[0]):
				var k := (t - float(a[0])) / maxf(float(b[0]) - float(a[0]), 0.001)
				p = (a[1] as Vector3).lerp(b[1], k)
				h = lerp_angle(float(a[2]), float(b[2]), k)
				break
		var moved := node.position.distance_to(p) / maxf(dt, 0.001)
		node.position = p
		(pl.person as Dictionary)["home"] = p
		node.rotation.y = h
		var mount: PokemonModel = pl.mount
		if mount != null and is_instance_valid(mount):
			var want := "ride_02" if moved > 0.5 else "ride_00"
			if mount.motions().has(want):
				mount.play(want)
		_step_follower(pl, dt, moved)
		_step_battle(id, pl, dt)

func _step_follower(pl: Dictionary, dt: float, speed: float) -> void:
	var pm: PokemonModel = pl.follower
	if pm == null or not is_instance_valid(pm):
		return
	pm.visible = int(pl.mdex) != int(pl.fdex)
	var node: Node3D = pl.node
	var trail: Array = pl.trail
	if trail.is_empty() or (trail[-1] as Vector3).distance_to(node.position) > 0.25:
		trail.append(node.position)
		while trail.size() > 60:
			trail.pop_front()
	var gap := 0.9 + 0.6 * clampf(float(pm.get_meta("h", 0.5)), 0.3, 3.0)
	var target: Vector3 = node.position - Vector3(sin(node.rotation.y), 0, cos(node.rotation.y)) * gap
	var acc := 0.0
	for i in range(trail.size() - 1, 0, -1):
		acc += (trail[i] as Vector3).distance_to(trail[i - 1])
		if acc >= gap:
			target = trail[i - 1]
			break
	var d := pm.position.distance_to(target)
	if d > 12.0:
		pm.position = target
	var step := minf(d, maxf(speed, 2.0) * dt * 1.2)
	if d > 0.05:
		var dir := (target - pm.position).normalized()
		pm.position += dir * step
		pm.rotation.y = atan2(dir.x, dir.z)
	pm.position.y = target.y + float(pm.get_meta("floor", 0.0))
	_mon_anim(pm, "field_03" if speed > 4.0 else ("field_02" if d > 0.1 else "field_00"))
