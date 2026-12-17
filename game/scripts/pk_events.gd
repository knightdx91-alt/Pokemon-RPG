class_name PkEvents
extends Node
## Let's Go's Kanto story events, run on the field (owner, 14 Dec 2026: "Kanto's story events must run"). The events are
## data (story.json "events", written by tools/lge_events.py from Let's Go's own story text banks main_event_NNNN, in
## the game's order); this node starts each when its place and progress match, and plays its steps.
##
## Progress = "marks" (Save.data.story_marks): each event done adds "ev_<id>", items handed over add "key:<item>", a
## trainer beaten counts by its id, "badges:N" by the badge count, "champion" once Champion. A person or event with
## `need` [marks] waits until all are there; with `gone` [marks] it's gone once any is (not "after": trainers keep their
## lines once beaten under that key). story.json "rules" {place: [{role, need, gone}]} gates the places' own people the same way (one person per role: the lab's own rival
## and Oak stand aside while the story's are on stage).
##
## Event: {id, where (chunk id or room), trigger {"enter": true} | {"at": [x, z, r]} | {"talk": role}, need, gone,
## partner (dex), any [marks] (at least one), repeat (plays every time you step on it), cast [{role, model, pos, heading,
## reuse}], steps [...]}. Steps:
##   ["say", role, [lines]]  ["sayg", role, [boy lines], [girl lines]]  ["choose", [options]]
##   ["ask", question, [answers], [steps for answer 0], [steps for answer 1] ...]  ["if", mark, [steps], [else steps]]  ["walk", role, [x, z]]  ["player", [x, z]]  ["face", role, target]
##   ["battle", role, trainer]  ["give", item id | name, count, line]  ["mark", name]  ["leave", role]  ["remove", role]
##   ["take", item id]  ["go", place, [x, y, z], heading]  ["poke", role, dex, [x, y, z] | "player", heading, {sleep,
##   ghost, up}]  ["hop", role, [dx, dy, dz]]  ["reveal", role]  ["fall", role]  ["vanish", role]  ["partner", on]
##   ["together", [step, step ...]]  ["walk", role, [x, z], speed]  ["wait", seconds]  ["sound", name]  ["hide", role]  ["show", role]
## role "player" = you; target = a role, "player" or [x, z].

var f                       # the field (pk_field.gd)
var running := false
var _cast := {}             # role -> person dict (field.people entry)
var _armed := {}            # repeating events: true once you've been off their trigger since they last played
var _soft := false          # an event battle you may lose and carry on (Let's Go's first rival battle)

## Saves from before the story events (no "story_marks" at all) are past the opening: it doesn't replay for them.
const OPENING := ["ev_0010", "ev_0030", "ev_0050", "ev_0060", "ev_0057", "ev_0100", "ev_0110", "ev_0120"]
static func migrate() -> void:
	if not Save.data.has("story_marks"):
		Save.data["story_marks"] = OPENING.duplicate()

static func marks() -> Array:
	var m: Array = (Save.data.get("story_marks", []) as Array).duplicate()
	m.append_array(Save.data.get("beaten", []))
	m.append("badges:%d" % (Save.data.get("badges", []) as Array).size())
	for i in (Save.data.get("badges", []) as Array).size():
		m.append("badges:%d" % i)
	if Save.data.get("champion", false):
		m.append("champion")
	return m

static func has_mark(s: String) -> bool:
	return marks().has(s)

static func add_mark(s: String) -> void:
	var m: Array = Save.data.get("story_marks", [])
	if not m.has(s):
		m.append(s)
	Save.data["story_marks"] = m

## A person / event whose `need` / `gone` / partner rules say it's here now.
static var auto_pick := -1        # tests only: menus answer this choice without opening (pk_playtest step 196)
static var all_on := false        # tests only: every story person shows whatever the progress (pk_playtest step 160)

static func ok(p: Dictionary) -> bool:
	if all_on and not p.has("partner"):
		return true
	var m := marks()
	for a in p.get("need", []):
		if not m.has(String(a)):
			return false
	for u in p.get("gone", []):
		if m.has(String(u)):
			return false
	var anyl: Array = p.get("any", [])
	if not anyl.is_empty() and not anyl.any(func(x): return m.has(String(x))):
		return false
	if p.has("partner") and int(p.partner) != f_partner():
		return false
	return true

static func f_partner() -> int:
	var c: Array = Save.data.get("caught", [])        # as pk_field.partner_dex(): your first Pokémon
	return int(c[0]) if not c.is_empty() else 133

## A place's own person (map.json / chunk people) under story.json "rules".
static func person_ok(story: Dictionary, place: String, p: Dictionary) -> bool:
	if p.get("cast", false):
		return true                        # an event's own cast: on stage for the scene
	if not ok(p):
		return false
	for r in (story.get("rules", {}) as Dictionary).get(place, []):
		if String(r.get("role", "")) == String(p.get("role", "")) and (not r.has("at") or \
				Vector2(float(p.pos[0]) - float(r.at[0]), float(p.pos[2]) - float(r.at[1])).length() < 0.6):
			if not ok(r):
				return false
	return true

func _ready() -> void:
	migrate()

func tick() -> void:
	if running or f._busy or f._fading or f.battle != null:
		return
	for ev in f._story.get("events", []):
		var w := String(ev.get("where", ""))
		if not f.chunks.has(w) or (has_mark("ev_" + String(ev.id)) and not ev.get("repeat", false)) or not ok(ev):
			continue
		var t: Dictionary = ev.get("trigger", {})
		if t.has("at"):
			var a: Array = t.at
			var rid := "%s_%d" % [String(ev.id), int(ev.get("partner", 0))]
			if Vector2(f.pos.x - float(a[0]), f.pos.z - float(a[1])).length() > float(a[2]):
				_armed[rid] = true             # a repeating event plays again once you've stepped off and come back
				continue
			if ev.get("repeat", false) and not _armed.get(rid, true):
				continue
			_armed[rid] = false
		elif t.get("enter", false):
			if w != f.key and not f._in_chunk(w):
				continue
		else:
			continue                       # talk triggers start from _talk (talked())
		run(ev)
		return

## You talked to `n` (a field.people entry): an event waiting on that role here starts instead. True if one did.
func talked(n: Dictionary) -> bool:
	if running:
		return false
	var place := String((n.node as Node3D).get_parent().name)
	for ev in f._story.get("events", []):
		var t: Dictionary = ev.get("trigger", {})
		if String(t.get("talk", "")) == "" or String(t.talk) != String(n.data.get("role", "")):
			continue
		if String(ev.get("where", "")) != place or has_mark("ev_" + String(ev.id)) or not ok(ev):
			continue
		_cast[String(t.talk)] = n
		run(ev)
		return true
	return false

func run(ev: Dictionary) -> void:
	f.out_back(true)                # your Pokémon was out: the scene starts from the trainer (pk_out.gd)
	running = true
	f._busy = true
	f._play("idle")
	var place: Node3D = f.chunks[String(ev.where)].node
	for c in ev.get("cast", []):
		var role := String(c.role)
		if _cast.has(role):
			continue
		var found = null
		if c.get("reuse", false):
			for n in f.people:
				if String(n.data.get("role", "")) == role and n.node.get_parent() == place:
					found = n
					break
		if found == null:
			var before: int = f.people.size()
			var p: Dictionary = (c as Dictionary).duplicate(true)
			p.erase("need")
			p.erase("gone")
			p["cast"] = true
			f._add_person(place, p)
			if f.people.size() > before:
				found = f.people[f.people.size() - 1]
				var hn: Node3D = found.node        # a story spot inside furniture / a counter: the nearest open floor (PkPath)
				var q: Vector3 = f.snap_spot(hn.position)
				if Vector2(q.x - hn.position.x, q.z - hn.position.z).length() > 0.01:
					hn.position = Vector3(q.x, f.height_at(q.x, q.z), q.z)
		if found != null:
			_cast[role] = found
	await _steps(ev.get("steps", []))
	add_mark("ev_" + String(ev.id))
	Save.save_game()
	for n in _cast.values():               # the event's Pokémon (and anyone fallen) go with it
		if (n.get("poke", false) or n.node.rotation.x != 0.0) and is_instance_valid(n.node):
			n.node.queue_free()
	if f.partner != null:
		f.partner.visible = has_mark("ev_0050")     # it's yours from the lab scene on (Let's Go's story)
	_cast = {}
	f._refresh_people(String(ev.where))
	running = false
	f._busy = false

func _steps(steps: Array) -> void:
	for s in steps:
		if not f.is_inside_tree():
			return
		var op := String(s[0])
		match op:
			"say":
				var n = _cast.get(String(s[1]))
				if n != null:
					_face(n, "player")
					_face_player_to(n)
					f._npc_anim(n, "speak")
					f._talk_with = n.node
				f._busy = false
				await f._say(s[2])
				f._busy = true
				f._talk_with = null
				if n != null:
					f._npc_anim(n, "idle")
			"sayg":                       # boy / girl versions of the lines (Let's Go has both: "pal" / "lady")
				var g := String(Save.data.get("gender", "boy"))
				await _steps([["say", s[1], s[2] if g != "girl" else s[3]]])
			"choose":
				if auto_pick < 0:
					var m := ZaMenu.open_list(f, s[1], "")
					await m.closed
			"ask":                        # a question with answers, each with its own steps
				f._busy = false
				await f._say([s[1]])
				f._busy = true
				var pick := auto_pick
				if auto_pick < 0:
					var m2 := ZaMenu.open_list(f, s[2], "")
					await m2.closed
					pick = maxi(0, m2.picked)
				if pick + 3 < s.size():
					await _steps(s[pick + 3])
			"if":                         # ["if", mark, steps when it's there, steps when not]
				await _steps(s[2] if has_mark(String(s[1])) else s[3])
			"walk":
				await _walk(_cast.get(String(s[1])), Vector3(float(s[2][0]), 0, float(s[2][1])), float(s[3]) if s.size() > 3 else 2.4)
			"player":
				await _walk_player(Vector3(float(s[1][0]), 0, float(s[1][1])))
			"face":
				var n2 = _cast.get(String(s[1]))
				if n2 != null:
					_face(n2, s[2])
				elif String(s[1]) == "player" and _cast.has(String(s[2])):
					_face_player_to(_cast[String(s[2])])
			"battle":
				var n3 = _cast.get(String(s[1]))
				if n3 != null:
					await _battle(n3, s[2], s.size() > 3 and bool(s[3]))
			"give":
				await _give(s[1], int(s[2]), String(s[3]) if s.size() > 3 else "")
				if s.size() > 4:
					add_mark("key:" + String(s[4]))       # a story item in the bag also marks the story (key:Tea ...)
			"mark":
				add_mark(String(s[1]))
			"take":                       # an item handed over leaves the bag (the Parcel to Oak, the Gold Teeth back)
				var bag: Dictionary = Save.data.get("bag", {})
				bag.erase(str(int(s[1])))
				Save.data["bag"] = bag
			"leave":
				var n4 = _cast.get(String(s[1]))
				if n4 != null:
					var away: Vector3 = f._leave_point(n4.node.position)
					await _walk(n4, away)
					_drop(String(s[1]))
			"remove":
				_drop(String(s[1]))
			"go":
				var at: Array = s[2]
				add_mark("ev_going")
				f._go(String(s[1]), Vector3(float(at[0]), float(at[1]), float(at[2])), deg_to_rad(float(s[3])) if s.size() > 3 else 0.0)
				return
			"wait":
				await f.get_tree().create_timer(float(s[1])).timeout
			"poke":                       # a Pokémon on stage: ["poke", role, dex, [x, y, z] | "player", heading, {opts}]
				await _poke(String(s[1]), int(s[2]), s[3], float(s[4]) if s.size() > 4 else 0.0,
					s[5] if s.size() > 5 else {})
			"hop":                        # ["hop", role, [dx, dy, dz]]: a jump by that much from where it is
				await _hop(_cast.get(String(s[1])), Vector3(float(s[2][0]), float(s[2][1]), float(s[2][2])))
			"reveal":                     # a ghost shows its true form: a white flash, its own colours back
				await _reveal(String(s[1]))
			"fall":                       # someone collapses: tips over onto their back
				await _fall(_cast.get(String(s[1])))
			"vanish":                     # fades / shrinks away
				await _vanish(String(s[1]))
			"partner":                    # your partner on / off your head or shoulder (it climbs down for a job)
				if f.partner != null:
					f.partner.visible = bool(s[1])
			"together":                   # several steps at once (people leaving side by side)
				var left := [0]
				for sub in s[1]:
					left[0] += 1
					_one(sub, left)
				while left[0] > 0 and f.is_inside_tree():
					await f.get_tree().process_frame
			"sound":
				f.se(String(s[1]))
			"hide", "show":                # off stage / on stage (someone calling from downstairs, then coming up)
				var n5 = _cast.get(String(s[1]))
				if n5 != null and is_instance_valid(n5.node):
					(n5.node as Node3D).visible = op == "show"

func _one(sub: Array, left: Array) -> void:
	await _steps([sub])
	left[0] -= 1

func _poke(role: String, dex: int, at, heading: float, opts: Dictionary) -> void:
	var path: String = await ModelCache.fetch(ModelCache.key_for(dex))
	if path == "" or not f.is_inside_tree():
		return
	var pm := PokemonModel.new()
	f.add_child(pm)
	if not pm.load_model(path):
		pm.queue_free()
		return
	f._lit(pm)
	var b := pm.visible_aabb()
	var sc := BattleRules.world_scale(pm, dex, 128, b)
	sc *= f.display_boost(b.size.y * sc)
	pm.scale = Vector3.ONE * sc
	pm.play("field_00")
	var floor_off := -pm.posed_floor() * sc
	var p: Vector3 = f.pos if typeof(at) == TYPE_STRING else Vector3(float(at[0]), 0, float(at[2]))
	p.y = f.height_at(p.x, p.z) + floor_off + float(opts.get("up", 0.0))
	pm.position = p
	pm.rotation.y = deg_to_rad(heading)
	var n := {"node": pm, "data": {"role": role}, "anim": null, "poke": true, "off": floor_off}
	if opts.get("sleep", false):           # Let's Go's models have no sleep motion: its idle, slowed, curled down (OURS)
		for ap in pm.find_children("*", "AnimationPlayer", true, false):
			(ap as AnimationPlayer).speed_scale = 0.15
		pm.scale.y *= 0.85
	if opts.get("ghost", false):           # unrevealed: a dark see-through shape (the gas shader), as Let's Go's ghosts
		var gm := ShaderMaterial.new()
		gm.shader = PokemonModel.GAS_SHADER
		for mi in pm.find_children("*", "MeshInstance3D", true, false):
			(mi as MeshInstance3D).material_override = gm
		n["ghost"] = true
	_cast[role] = n

func _hop(n, by: Vector3) -> void:
	if n == null:
		return
	var node: Node3D = n.node
	var a := node.position
	var b := a + by
	var tw: Tween = f.create_tween()
	tw.tween_method(func(k: float):
		if is_instance_valid(node):
			node.position = a.lerp(b, k) + Vector3(0, sin(k * PI) * (0.5 + maxf(0.0, by.y) * 0.3), 0), 0.0, 1.0, 0.35)
	if Vector2(by.x, by.z).length() > 0.05:
		node.rotation.y = atan2(by.x, by.z)
	f.se("lge_jump")
	await tw.finished

func _reveal(role: String) -> void:
	var n = _cast.get(role)
	if n == null:
		return
	var fl := ColorRect.new()
	fl.color = Color(1, 1, 1, 0)
	fl.set_anchors_preset(Control.PRESET_FULL_RECT)
	fl.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var cl := CanvasLayer.new()
	cl.layer = 3
	f.add_child(cl)
	cl.add_child(fl)
	var tw: Tween = f.create_tween()
	tw.tween_property(fl, "color:a", 1.0, 0.25)
	await tw.finished
	for mi in (n.node as Node).find_children("*", "MeshInstance3D", true, false):
		(mi as MeshInstance3D).material_override = null
	var tw2: Tween = f.create_tween()
	tw2.tween_property(fl, "color:a", 0.0, 0.6)
	await tw2.finished
	cl.queue_free()

func _fall(n) -> void:
	if n == null:
		return
	var node: Node3D = n.node
	var tw: Tween = f.create_tween()
	tw.tween_property(node, "rotation:x", -PI / 2.0, 0.45).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_IN)
	tw.parallel().tween_property(node, "position:y", node.position.y + 0.15, 0.45)
	await tw.finished

func _vanish(role: String) -> void:
	var n = _cast.get(role)
	if n == null:
		return
	var node: Node3D = n.node
	var tw: Tween = f.create_tween()
	tw.tween_property(node, "scale", node.scale * 0.01, 0.8)
	await tw.finished
	_drop(role)

func _drop(role: String) -> void:
	var n = _cast.get(role)
	if n == null:
		return
	_cast.erase(role)
	f.people.erase(n)
	if is_instance_valid(n.node):
		n.node.queue_free()

func _face(n: Dictionary, target) -> void:
	var to := Vector2.ZERO
	var q: Vector3 = n.node.position
	if typeof(target) == TYPE_STRING and String(target) == "player":
		to = Vector2(f.pos.x - q.x, f.pos.z - q.z)
	elif typeof(target) == TYPE_STRING and _cast.has(String(target)):
		var o: Vector3 = _cast[String(target)].node.position
		to = Vector2(o.x - q.x, o.z - q.z)
	elif typeof(target) == TYPE_ARRAY:
		to = Vector2(float(target[0]) - q.x, float(target[1]) - q.z)
	if to.length() > 0.01:
		n.node.rotation.y = atan2(to.x, to.y)

func _face_player_to(n: Dictionary) -> void:
	var q: Vector3 = n.node.position
	var to := Vector2(q.x - f.pos.x, q.z - f.pos.z)
	if to.length() > 0.01:
		f.heading = atan2(to.x, to.y)
		f.player.rotation.y = f.heading

## Someone walks there: turns to face the way first, then walks with the walk (or run) motion played at the pace it
## moves (Let's Go's people never glide), round walls and furniture on the walk grid (PkPath).
const STRIDE := 2.4                    # m/s the walk motion is made for (pk_field WALK_SPEED); faster = the run
const TURN_RATE := 9.0                 # rad/s turning on the spot before a step off

func _walk(n, to: Vector3, speed := 2.4) -> void:
	if n == null:
		return
	var node: Node3D = n.node
	var poke: bool = n.get("poke", false)
	var pts: PackedVector3Array = f.walk_path(node.position, to)
	pts = _short_of_you(pts, node.position)      # someone walking up to you stops in front of you, not on you
	for p in pts:
		var d0 := Vector2(p.x - node.position.x, p.z - node.position.z)
		if d0.length() < 0.08:
			continue
		await _turn_to(func(): return node.rotation.y, func(a: float): node.rotation.y = a, atan2(d0.x, d0.y), node)
		_moving_anim(n, speed)
		while is_instance_valid(node) and Vector2(node.position.x - p.x, node.position.z - p.z).length() > 0.08:
			var dt: float = node.get_physics_process_delta_time()
			var d := Vector2(p.x - node.position.x, p.z - node.position.z)
			var v := d.normalized() * minf(d.length(), speed * dt)
			node.rotation.y = lerp_angle(node.rotation.y, atan2(d.x, d.y), minf(1.0, dt * 12.0))
			node.position = Vector3(node.position.x + v.x, f.height_at(node.position.x + v.x, node.position.z + v.y) + float(n.get("off", 0.0)), node.position.z + v.y)
			await f.get_tree().physics_frame
	if is_instance_valid(node):
		f._npc_anim(n, "idle")
		if n.anim:
			(n.anim as AnimationPlayer).speed_scale = 1.0
		if poke:
			(node as PokemonModel).play("field_00")

## A walk ends 1.1 m short of you when its last stretch would reach you.
const SHORT := 1.1
func _short_of_you(pts: PackedVector3Array, start: Vector3) -> PackedVector3Array:
	if pts.is_empty():
		return pts
	var me := Vector2(f.pos.x, f.pos.z)
	var end := pts[pts.size() - 1]
	if Vector2(end.x, end.z).distance_to(me) >= SHORT:
		return pts
	var prev: Vector3 = pts[pts.size() - 2] if pts.size() > 1 else start
	var a := Vector2(prev.x, prev.z)
	var d := Vector2(end.x, end.z) - a
	var keep := a
	var n := maxi(1, int(ceil(d.length() / 0.05)))
	for k in range(n + 1):                       # the last point of that stretch still SHORT from you
		var q := a + d * float(k) / n
		if q.distance_to(me) < SHORT:
			break
		keep = q
	var out := pts.slice(0, pts.size() - 1)
	if keep.distance_to(a) > 0.05:
		out.append(Vector3(keep.x, end.y, keep.y))
	return out

## The walk / run motion at the pace `speed` (m/s): the run past 3.2, each sped so its feet keep to the ground.
func _moving_anim(n: Dictionary, speed: float) -> void:
	if n.get("poke", false):
		(n.node as PokemonModel).play("field_03" if speed > 3.2 else "field_02")
		return
	var ap: AnimationPlayer = n.anim
	var run := speed > 3.2 and ap != null and ap.has_animation("run")
	f._npc_anim(n, "run" if run else "walk")
	if ap:
		ap.speed_scale = clampf(speed / (5.2 if run else STRIDE), 0.6, 1.6)

## Turn on the spot to `want` before setting off (a quick turn, no sliding round a corner).
func _turn_to(get_a: Callable, set_a: Callable, want: float, alive: Node) -> void:
	var t := 0.0
	while is_instance_valid(alive) and absf(angle_difference(float(get_a.call()), want)) > 0.05 and t < 0.6:
		var dt: float = f.get_physics_process_delta_time()
		var a: float = get_a.call()
		var step := clampf(angle_difference(a, want), -TURN_RATE * dt, TURN_RATE * dt)
		set_a.call(a + step)
		t += dt
		await f.get_tree().physics_frame
	if is_instance_valid(alive):
		set_a.call(want)

func _walk_player(to: Vector3) -> void:
	f.scripted_walk = true                       # the field's own idle doesn't override the walk motion meanwhile
	var speed := 2.4
	for p in f.walk_path(f.pos, to):
		var d0 := Vector2(p.x - f.pos.x, p.z - f.pos.z)
		if d0.length() < 0.08:
			continue
		f._play("idle")
		await _turn_to(func(): return float(f.heading), func(a: float): f.heading = a, atan2(d0.x, d0.y), f)
		f._play("walk", speed / STRIDE)
		while Vector2(f.pos.x - p.x, f.pos.z - p.z).length() > 0.08:
			var dt: float = f.get_physics_process_delta_time()
			var d := Vector2(p.x - f.pos.x, p.z - f.pos.z)
			var v := d.normalized() * minf(d.length(), speed * dt)
			f.heading = lerp_angle(float(f.heading), atan2(d.x, d.y), minf(1.0, dt * 12.0))
			f.pos = Vector3(f.pos.x + v.x, f.height_at(f.pos.x + v.x, f.pos.z + v.y), f.pos.z + v.y)
			f._arrived = f.pos
			await f.get_tree().physics_frame
	f._play("idle")
	f.scripted_walk = false

func _battle(n: Dictionary, tr: Dictionary, soft: bool) -> void:
	_soft = soft
	f._play("idle")
	var b = RtBattle.begin_trainer(f, (tr as Dictionary).duplicate(true), n.node)
	f.battle = b
	var res: Array = [""]
	b.finished.connect(func(r: String): res[0] = r)
	while res[0] == "" and f.is_inside_tree():
		await f.get_tree().process_frame
	f.battle = null
	_soft = false
	if res[0] == "win":
		var bt: Array = Save.data.get("beaten", [])
		if not bt.has(String(tr.id)):
			bt.append(String(tr.id))
		Save.data["beaten"] = bt
	add_mark(("won_" if res[0] == "win" else "lost_") + String(tr.id))
	f.update_music()

## A battle you may lose here (Let's Go lets you lose the first rival battle and carries on): no trip home.
func soft_loss() -> bool:
	return running and _soft

func _give(item, count: int, line: String) -> void:
	var id := -1
	if typeof(item) == TYPE_FLOAT or typeof(item) == TYPE_INT:
		id = int(item)
	if id > 0:
		var bag: Dictionary = Save.data.get("bag", {})
		bag[str(id)] = int(bag.get(str(id), 0)) + count
		Save.data["bag"] = bag
	else:
		add_mark("key:" + String(item))          # key items (Parcel, Pokédex, Town Map, S.S. Ticket ...) live as marks
		var ki: Array = Save.data.get("key_items", [])
		if not ki.has(String(item)):
			ki.append(String(item))
		Save.data["key_items"] = ki
	f.se("lge_item_get")                      # Let's Go's item fanfare
	if line != "":
		f._busy = false
		await f._say([line])
		f._busy = true
