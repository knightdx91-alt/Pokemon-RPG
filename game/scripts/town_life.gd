class_name TownLife
extends Node
## A town's people living their day (WORLD_DRESSING_PLAN.md section 9; data/kanto/routines.json from tools/
## kanto_routines.py). The field (sv_world.gd) still owns every person (its _npcs entries: node, anim, lines...); this
## node moves the ones a routine names, by the phone's clock (DayClock):
##   * a day plan of blocks {from, to, do, at}: at = a named anchor the town's dressing wrote (layout "anchors": bench:c1,
##     bed:lab1, door:<house>, well, board, jetty_end, spot:...), do = stand / stroll / sit / tend / fish / watch / chat /
##     walk (to and fro between two anchors) / home (walk to your door and go in: off the street).
##     A `do` whose motion the person's model doesn't have is played standing (never a broken pose): the converted
##     people carry idle / walk / run only (data/people_motions.json).
##   * walking on the town's walk grid (data/kanto/walk/<town>.json, 0.5 m, AStarGrid2D): they go round you instead of
##     pushing (wait, then re-path with your spot closed), stop while you talk to them, then carry on.
##   * heads turn to you within 4 m (the head bone, at most 60 degrees).
##   * ambient walkers: people with only a greeting who come out of a door or in from a route, cross town and leave.
##   * animation budget: the 14 nearest within 40 m animate every frame, others to 80 m at 5 Hz, beyond that frozen.
## Also the town's small life: yard Pokémon that wander a lot and look at you, a few Pidgey that take off when you come
## close, chimney smoke, and lamp light after 18:00.

const WALK := 1.15
const WALK_ANIM := 1.3
const LOOK_RANGE := 4.0
const LOOK_MAX := deg_to_rad(60.0)
const FULL_RATE := 14
const NEAR := 40.0
const FAR := 80.0

var F: Node                       # the field
var towns := {}                   # town -> {grid: AStarGrid2D, x0, z0, cell, anchors, data}
var _people: Array = []           # [{n (the field's npc), town, plan, state...}]
var _walkers: Array = []
var _pets: Array = []
var _birds: Array = []
var _lights: Array = []           # pooled OmniLight3D for the nearest lamps
var _lamp_pts: Array = []         # Vector3 lamp heads
var _smoke: Array = []
var _lod_t := 0.0
var _slow_t := 0.0
var _hour_block := -1.0

static func load_routines() -> Dictionary:
	var f := FileAccess.open("res://data/kanto/routines.json", FileAccess.READ)
	if f == null:
		return {}
	var j = JSON.parse_string(f.get_as_text())
	return j if j is Dictionary else {}

func setup(field: Node) -> void:
	F = field
	process_priority = 1000           # after the people's AnimationPlayers, so a turned head isn't overwritten
	var R := load_routines()
	for town in R:
		var wf := FileAccess.open("res://data/kanto/walk/%s.json" % town, FileAccess.READ)
		if wf == null:
			continue
		var W: Dictionary = JSON.parse_string(wf.get_as_text())
		var g := AStarGrid2D.new()
		g.region = Rect2i(0, 0, int(W.w), int(W.h))
		g.cell_size = Vector2(float(W.cell), float(W.cell))
		g.diagonal_mode = AStarGrid2D.DIAGONAL_MODE_ONLY_IF_NO_OBSTACLES
		g.update()
		var rows: Array = W.rows
		for j in rows.size():
			var row: String = rows[j]
			for i in row.length():
				if row[i] == "1":
					g.set_point_solid(Vector2i(i, j), true)
		towns[town] = {"grid": g, "x0": float(W.x0), "z0": float(W.z0), "cell": float(W.cell), "w": int(W.w), "h": int(W.h),
			"anchors": F.L.get("anchors", {}).get(town, {}), "data": R[town]}
		_adopt(town)
		_make_walkers(town)
		_make_pets(town)
		_make_smoke(town)
		for k in towns[town].anchors:
			if String(k).begins_with("lamp:"):
				var a: Array = towns[town].anchors[k]
				_lamp_pts.append(Vector3(float(a[0]), float(a[1]) + 2.35, float(a[2])))

# --- helpers ----------------------------------------------------------------------------------------------------
func anchor(town: String, name: String) -> Array:
	var a = towns[town].anchors.get(name)
	if a == null:
		return []
	return [Vector3(float(a[0]), float(a[1]), float(a[2])), float(a[3])]

func _cell(T: Dictionary, p: Vector3) -> Vector2i:
	return Vector2i(clampi(int((p.x - T.x0) / T.cell), 0, T.w - 1), clampi(int((p.z - T.z0) / T.cell), 0, T.h - 1))

func _free_cell(T: Dictionary, c: Vector2i) -> Vector2i:
	var g: AStarGrid2D = T.grid
	if not g.is_point_solid(c):
		return c
	for r in range(1, 9):
		for dz in range(-r, r + 1):
			for dx in range(-r, r + 1):
				var q := c + Vector2i(dx, dz)
				if q.x >= 0 and q.y >= 0 and q.x < T.w and q.y < T.h and not g.is_point_solid(q):
					return q
	return c

## Way points (world) from a to b on the town's walk grid; the last point is b itself (a jetty's end is off the grid).
func path(town: String, a: Vector3, b: Vector3, avoid := Vector3.INF) -> Array:
	var T: Dictionary = towns[town]
	var g: AStarGrid2D = T.grid
	var ca := _free_cell(T, _cell(T, a)); var cb := _free_cell(T, _cell(T, b))
	var closed: Array = []
	if avoid != Vector3.INF:                      # go round the player: their cells are shut for this search
		var cc := _cell(T, avoid)
		for dz in range(-2, 3):
			for dx in range(-2, 3):
				var q := cc + Vector2i(dx, dz)
				if q != ca and q != cb and q.x >= 0 and q.y >= 0 and q.x < T.w and q.y < T.h and not g.is_point_solid(q):
					g.set_point_solid(q, true)
					closed.append(q)
	var ids := g.get_id_path(ca, cb)
	for q in closed:
		g.set_point_solid(q, false)
	var out: Array = []
	for k in range(1, ids.size()):
		if k % 2 == 0 or k == ids.size() - 1:      # every other cell is enough to steer by
			var c: Vector2i = ids[k]
			out.append(Vector3(T.x0 + (c.x + 0.5) * T.cell, 0.0, T.z0 + (c.y + 0.5) * T.cell))
	out.append(b)
	return out

# --- the townspeople -------------------------------------------------------------------------------------------------
func _adopt(town: String) -> void:
	var D: Dictionary = towns[town].data
	for spec in D.get("people", []):
		var who := String(spec.who)
		for n in F._npcs:
			if String(n.get("who", "")) == who and String(n.get("zone", "")) == town and not n.has("life"):
				n["life"] = true
				n["radius"] = 0.0                   # the field's own strolling is off: the routine decides
				var st := {"n": n, "town": town, "spec": spec, "block": {}, "path": [], "do": "", "arrived": false,
					"away": false, "yield": 0.0, "swing": 0, "pause": 0.0, "stroll_t": randf_range(2.0, 6.0)}
				_people.append(st)
				_head(st)
				_enter_block(st, true)
				break
	# people of this town no routine names (none in Pallet) keep the field's stroll

func _head(st: Dictionary) -> void:
	var node: Node3D = st.n.node
	st["skel"] = null
	st["look"] = 0.0
	for sk in node.find_children("*", "Skeleton3D", true, false):
		var s := sk as Skeleton3D
		var i := s.find_bone("head")
		if i < 0:
			i = s.find_bone("Head")
		if i >= 0:
			st["skel"] = s
			st["bone"] = i
			return

func _block_now(spec: Dictionary) -> Dictionary:
	var h := DayClock.hour()
	for b in spec.plan:
		if DayClock.within(h, float(b.from), float(b.to)):
			return b
	return spec.plan[0]

func _enter_block(st: Dictionary, snap := false) -> void:
	var b := _block_now(st.spec)
	st.block = b
	st.do = String(b.do)
	st.arrived = false
	st.swing = 0
	var n: Dictionary = st.n
	var node: Node3D = n.node
	var at := String(b.get("at", ""))
	if st.do == "home":
		at = String(st.spec.get("home", at))
	var a := anchor(st.town, at)
	if a.is_empty():
		st.do = "stand"
		st.arrived = true
		return
	st["goal"] = a[0]
	st["goal_h"] = a[1]
	if snap:                                    # the game just opened: be where the hour says, no walking in
		node.position = a[0]
		node.rotation.y = a[1]
		st.arrived = true
		_arrive(st)
		return
	if st.away:                                 # coming out of the house
		st.away = false
		var door := anchor(st.town, String(st.spec.get("home", "")))
		if not door.is_empty():
			node.position = door[0]
		node.visible = F.inside == ""
	st.path = path(st.town, node.position, a[0])

func _arrive(st: Dictionary) -> void:
	var n: Dictionary = st.n
	var node: Node3D = n.node
	st.arrived = true
	st.path = []
	n["home"] = node.position
	if st.do == "home":
		st.away = true
		node.visible = false
		return
	st["face"] = float(st.get("goal_h", node.rotation.y))
	# sit / tend / fish / watch / chat need their own motions; the models have idle / walk / run, so they stand there
	F._npc_anim(n, "idle", 1.0)

func _walk_anim(n: Dictionary, speed: float) -> void:
	var ap: AnimationPlayer = n.anim
	if ap == null:
		return
	if ap.has_animation("walk"):
		F._npc_anim(n, "walk", speed / WALK_ANIM)
	elif ap.has_animation("run"):               # the small children have no walk: their run, slowed
		F._npc_anim(n, "run", 0.45)

func _step_person(st: Dictionary, dt: float) -> void:
	var n: Dictionary = st.n
	var node: Node3D = n.node
	if _block_now(st.spec) != st.block:
		_enter_block(st)
	if st.away or F._talking.get("npc") == n:
		if not st.away:
			F._npc_anim(n, "idle", 1.0)
		return
	if not st.arrived:
		if _follow(st, dt, WALK):
			_arrive(st)
		return
	# at the place: face the right way; strollers and to-and-fro walkers move on after a while
	node.rotation.y = lerp_angle(node.rotation.y, float(st.get("face", node.rotation.y)), 1.0 - exp(-4.0 * dt))
	if st.do == "stroll" or st.do == "walk":
		st.stroll_t -= dt
		if st.stroll_t <= 0.0:
			st.stroll_t = randf_range(7.0, 16.0)
			var to := String(st.block.get("at", ""))
			if st.do == "walk":                 # between `at` and `to`
				st.swing = 1 - int(st.swing)
				to = String(st.block.get("to_at", to)) if int(st.swing) == 1 else to
				var a := anchor(st.town, to)
				if not a.is_empty():
					st.goal = a[0]; st.goal_h = a[1]
					st.path = path(st.town, node.position, a[0])
					st.arrived = false
			else:
				var a := anchor(st.town, to)
				var r := float(st.block.get("r", 3.0))
				var t: Vector3 = a[0] + Vector3(randf_range(-r, r), 0, randf_range(-r, r))
				var T: Dictionary = towns[st.town]
				if not (T.grid as AStarGrid2D).is_point_solid(_cell(T, t)):
					st.goal = t; st.goal_h = randf() * TAU
					st.path = path(st.town, node.position, t)
					st.arrived = false

## Walk along st.path; true once there. Yields to the player and to other people.
func _follow(st: Dictionary, dt: float, speed: float) -> bool:
	var n: Dictionary = st.n
	var node: Node3D = n.node
	if st.path.is_empty():
		return true
	var tgt: Vector3 = st.path[0]
	var to := Vector3(tgt.x - node.position.x, 0, tgt.z - node.position.z)
	var d := to.length()
	if d < 0.12:
		st.path.pop_front()
		return st.path.is_empty()
	var dir := to / d
	var nxt := node.position + dir * minf(speed * dt, d)
	var me := Vector2(nxt.x, nxt.z)
	var pl := Vector2(F.pos.x, F.pos.z)
	if F.inside == "" and me.distance_to(pl) < 0.95 and (pl - Vector2(node.position.x, node.position.z)).dot(Vector2(dir.x, dir.z)) > 0.0:
		F._npc_anim(n, "idle", 1.0)              # you're in the way: wait a moment, then go round
		st.yield += dt
		if st.yield > 0.8:
			st.yield = 0.0
			st.path = path(st.town, node.position, st.goal, F.pos)
		return false
	for o in F._npcs:
		if o != n and o.node.visible and String(o.get("room", "")) == "" \
				and me.distance_to(Vector2(o.node.position.x, o.node.position.z)) < 0.7 \
				and (Vector2(o.node.position.x, o.node.position.z) - Vector2(node.position.x, node.position.z)).dot(Vector2(dir.x, dir.z)) > 0.0:
			st.pause += dt
			F._npc_anim(n, "idle", 1.0)
			if st.pause > 2.5:                   # two people face to face: one steps round
				st.pause = 0.0
				st.path = path(st.town, node.position, st.goal, o.node.position)
			return false
	st.yield = 0.0
	st.pause = 0.0
	var y: float = F.height_at(nxt.x, nxt.z)
	if st.path.size() == 1 and absf(tgt.y - y) > 0.05 and (st.goal as Vector3).y > y:
		y = maxf(y, (st.goal as Vector3).y)     # the last stretch onto a jetty: its deck, not the sea bed
	elif F.blocked_at(nxt.x, nxt.z) and (st.goal as Vector3).y > y:
		y = (st.goal as Vector3).y
	node.position = Vector3(nxt.x, y, nxt.z)
	node.rotation.y = lerp_angle(node.rotation.y, atan2(dir.x, dir.z), 1.0 - exp(-9.0 * dt))
	_walk_anim(n, speed)
	return false

# --- heads -----------------------------------------------------------------------------------------------------------
func _look(st: Dictionary, dt: float) -> void:
	var sk: Skeleton3D = st.get("skel")
	if sk == null:
		return
	var node: Node3D = st.n.node
	var want := 0.0
	if node.visible and F.inside == "":
		var to: Vector3 = F.pos - node.position
		if Vector2(to.x, to.z).length() < LOOK_RANGE:
			var a := wrapf(atan2(to.x, to.z) - node.rotation.y, -PI, PI)
			if absf(a) <= LOOK_MAX + 0.35:
				want = clampf(a, -LOOK_MAX, LOOK_MAX)
	st.look = lerpf(float(st.look), want, 1.0 - exp(-6.0 * dt))
	if absf(float(st.look)) < 0.01:
		return
	var i: int = st.bone
	var g := sk.get_bone_global_pose(i)
	g.basis = Basis(Vector3.UP, float(st.look)) * g.basis
	sk.set_bone_global_pose(i, g)

# --- ambient walkers ---------------------------------------------------------------------------------------------
func _make_walkers(town: String) -> void:
	var D: Dictionary = towns[town].data.get("walkers", {})
	var models: Array = D.get("models", [])
	for k in int(D.get("count", 0)):
		_walkers.append({"town": town, "model": String(models[k % models.size()]), "n": {}, "st": {}, "wait": randf_range(1.0, 12.0) + k * 9.0,
			"out": false, "k": k})

func _walker_lines(D: Dictionary) -> Array:
	var g: Dictionary = D.get("greet", {})
	var l: Array = g.get(DayClock.bucket(), g.get("day", ["Hello!"]))
	return [l[randi() % l.size()]]

func _step_walker(w: Dictionary, dt: float) -> void:
	var D: Dictionary = towns[w.town].data.get("walkers", {})
	if not w.out:
		w.wait -= dt
		if w.wait > 0.0:
			return
		if DayClock.home_time() and int(w.k) >= int(D.get("night_count", 1)):
			w.wait = 30.0
			return
		if not SvAssets.has(String(w.model)):
			w.wait = 5.0
			return
		var nodes: Array = D.get("nodes", [])
		if nodes.size() < 2:
			return
		var a := String(nodes[randi() % nodes.size()])
		var b := String(nodes[randi() % nodes.size()])
		if a == b:
			return
		var pa := anchor(w.town, a); var pb := anchor(w.town, b)
		if pa.is_empty() or pb.is_empty():
			return
		if w.n.is_empty():
			var before: int = F._npcs.size()
			F._add_person({"model": w.model, "pos": [pa[0].x, pa[0].y, pa[0].z], "heading": pa[1], "lines": _walker_lines(D),
				"wander": false, "zone": w.town})
			if F._npcs.size() == before:
				w.wait = 10.0
				return
			w.n = F._npcs[-1]
			w.n["radius"] = 0.0
			w.n["walker"] = true
			w.st = {"n": w.n, "town": w.town, "path": [], "yield": 0.0, "pause": 0.0, "goal": pb[0]}
			_head(w.st)
		var node: Node3D = w.n.node
		node.position = pa[0]
		node.visible = F.inside == ""
		w.n["lines"] = _walker_lines(D)
		w.st.goal = pb[0]
		var via: Array = D.get("via", [])
		w.st.path = []
		var from: Vector3 = pa[0]
		if not via.is_empty() and randf() < 0.7:
			var pv := anchor(w.town, String(via[randi() % via.size()]))
			if not pv.is_empty():
				w.st.path = path(w.town, from, pv[0])
				from = pv[0]
		w.st.path.append_array(path(w.town, from, pb[0]))
		w.out = true
		return
	if F._talking.get("npc") == w.n:
		F._npc_anim(w.n, "idle", 1.0)
		return
	if _follow(w.st, dt, WALK * 1.1):
		(w.n.node as Node3D).visible = false
		w.out = false
		w.wait = randf_range(float(D.get("gap", [15, 45])[0]), float(D.get("gap", [15, 45])[1]))

# --- yard Pokémon, birds, smoke, lamp light ----------------------------------------------------------------------------
func _make_pets(town: String) -> void:
	for p in towns[town].data.get("yard_pokemon", []):
		_load_pet(town, p, false)
	for p in towns[town].data.get("birds", []):
		for k in int(p.get("n", 3)):
			_load_pet(town, p, true)

func _load_pet(town: String, p: Dictionary, bird: bool) -> void:
	var a := anchor(town, String(p.at))
	if a.is_empty():
		return
	var path_: String = await ModelCache.fetch(ModelCache.key_for(int(p.dex)))
	if path_ == "" or not is_inside_tree():
		return
	var pm := PokemonModel.new()
	if not pm.load_model(path_):
		pm.free()
		return
	F.add_child(pm)
	F._outdoor.append(pm)
	pm.visible = F.inside == ""
	var roll := randi() % 256
	var bb := pm.visible_aabb()
	pm.scale = Vector3.ONE * BattleRules.world_scale(pm, int(p.dex), roll, bb)
	pm.play("field_00")
	await get_tree().process_frame
	if not is_instance_valid(pm):
		return
	var off := -pm.posed_floor() * pm.scale.y
	var r := float(p.get("r", 3.0))
	var home: Vector3 = a[0] + Vector3(randf_range(-r, r), 0, randf_range(-r, r)) * (0.5 if bird else 0.3)
	pm.position = Vector3(home.x, F.height_at(home.x, home.z) + off, home.z)
	pm.rotation.y = randf() * TAU
	var e := {"pm": pm, "home": a[0], "r": r, "off": off, "target": pm.position, "wait": randf_range(1.0, 5.0), "moving": false,
		"gone": 0.0, "fly": 0.0, "size": pm.scale.x}
	if bird:
		_birds.append(e)
	else:
		_pets.append(e)

func _step_pet(e: Dictionary, dt: float) -> void:
	var pm: PokemonModel = e.pm
	if not is_instance_valid(pm):
		return
	var to_me: Vector3 = F.pos - pm.position
	if Vector2(to_me.x, to_me.z).length() < 4.0:               # tame: it stops and looks at you
		pm.rotation.y = lerp_angle(pm.rotation.y, atan2(to_me.x, to_me.z), 1.0 - exp(-5.0 * dt))
		if e.moving:
			e.moving = false
			pm.play("field_00")
		return
	if not e.moving:
		e.wait -= dt
		if e.wait > 0.0:
			return
		var t: Vector3 = e.home + Vector3(randf_range(-e.r, e.r), 0, randf_range(-e.r, e.r))
		if F.blocked_at(t.x, t.z) or F.blocked_at((t.x + pm.position.x) * 0.5, (t.z + pm.position.z) * 0.5):
			e.wait = 1.0
			return
		e.target = t
		e.moving = true
		pm.play("field_02")
		return
	var to := Vector3(e.target.x - pm.position.x, 0, e.target.z - pm.position.z)
	var d := to.length()
	if d < 0.15:
		e.moving = false
		e.wait = randf_range(2.0, 8.0)
		pm.play("field_00")
		return
	var nxt := pm.position + to / d * minf(0.9 * dt, d)
	if F.blocked_at(nxt.x, nxt.z):
		e.moving = false
		e.wait = 1.0
		pm.play("field_00")
		return
	pm.position = Vector3(nxt.x, F.height_at(nxt.x, nxt.z) + float(e.off), nxt.z)
	pm.rotation.y = lerp_angle(pm.rotation.y, atan2(to.x, to.z), 1.0 - exp(-8.0 * dt))

## The Pidgey: pecking about until you come within 6 m, then up and away; back when you've gone.
func _step_bird(e: Dictionary, dt: float) -> void:
	var pm: PokemonModel = e.pm
	if not is_instance_valid(pm):
		return
	var me := Vector2(F.pos.x, F.pos.z)
	if float(e.gone) > 0.0:
		e.gone -= dt
		if float(e.gone) <= 0.0:
			if me.distance_to(Vector2(e.home.x, e.home.z)) < 14.0:
				e.gone = 4.0
				return
			var t: Vector3 = e.home + Vector3(randf_range(-e.r, e.r), 0, randf_range(-e.r, e.r)) * 0.5
			pm.position = Vector3(t.x, F.height_at(t.x, t.z) + float(e.off), t.z)
			pm.scale = Vector3.ONE * float(e.size)
			pm.visible = F.inside == ""
			pm.play("field_00")
		return
	if float(e.fly) > 0.0:
		e.fly -= dt
		var away := Vector2(pm.position.x, pm.position.z) - me
		away = away.normalized() if away.length() > 0.01 else Vector2(1, 0)
		pm.position += Vector3(away.x * 6.5, 5.5, away.y * 6.5) * dt
		pm.rotation.y = atan2(away.x, away.y)
		if float(e.fly) <= 0.0:
			pm.visible = false
			e.gone = randf_range(25.0, 50.0)
		return
	if me.distance_to(Vector2(pm.position.x, pm.position.z)) < 6.0 and F.inside == "":
		e.fly = 2.2 + randf() * 0.5
		var m := pm.motions()
		pm.play("fly_00" if m.has("fly_00") else ("field_03" if m.has("field_03") else "field_02"))
		return
	_step_pet(e, dt)

func _make_smoke(town: String) -> void:
	for s in towns[town].data.get("smoke", []):
		var p := CPUParticles3D.new()
		p.position = Vector3(float(s[0]), float(s[1]), float(s[2]))
		p.amount = 14
		p.lifetime = 5.0
		p.direction = Vector3(0.25, 1, 0.1)
		p.spread = 12.0
		p.gravity = Vector3(0.12, 0.25, 0)
		p.initial_velocity_min = 0.5
		p.initial_velocity_max = 0.8
		p.scale_amount_min = 0.5
		p.scale_amount_max = 0.9
		var curve := Curve.new()
		curve.add_point(Vector2(0, 0.35)); curve.add_point(Vector2(1, 1.6))
		p.scale_amount_curve = curve
		var grad := Gradient.new()
		grad.set_color(0, Color(0.92, 0.92, 0.92, 0.0))
		grad.add_point(0.15, Color(0.92, 0.92, 0.92, 0.38))
		grad.set_color(grad.get_point_count() - 1, Color(0.95, 0.95, 0.95, 0.0))
		p.color_ramp = grad
		var q := QuadMesh.new()
		q.size = Vector2(1.0, 1.0)
		var m := ShaderMaterial.new()
		var sh := Shader.new()
		sh.code = "shader_type spatial;\nrender_mode unshaded, blend_mix, depth_draw_never, cull_disabled;\nvoid vertex() { MODELVIEW_MATRIX = VIEW_MATRIX * mat4(INV_VIEW_MATRIX[0] * length(MODEL_MATRIX[0].xyz), INV_VIEW_MATRIX[1] * length(MODEL_MATRIX[1].xyz), INV_VIEW_MATRIX[2] * length(MODEL_MATRIX[2].xyz), MODEL_MATRIX[3]); }\nvoid fragment() { float d = length(UV - vec2(0.5)) * 2.0; ALBEDO = COLOR.rgb; ALPHA = COLOR.a * smoothstep(1.0, 0.25, d); }"
		m.shader = sh
		q.material = m
		p.mesh = q
		p.visibility_range_end = 120.0
		F.add_child(p)
		F._outdoor.append(p)
		p.visible = F.inside == ""
		_smoke.append(p)

func _lamps() -> void:
	var on: bool = DayClock.lamps_on() and F.inside == ""
	SvAssets.night_glow(1.0 if DayClock.lamps_on() else 0.0)
	while _lights.size() < 4:
		var l := OmniLight3D.new()
		l.light_color = Color(1.0, 0.80, 0.50)
		l.omni_range = 9.0
		l.light_energy = 1.6
		l.shadow_enabled = false
		l.visible = false
		F.add_child(l)
		_lights.append(l)
	var pts := _lamp_pts.duplicate()
	var me: Vector3 = F.pos
	pts.sort_custom(func(a, b): return a.distance_squared_to(me) < b.distance_squared_to(me))
	for i in _lights.size():
		var l: OmniLight3D = _lights[i]
		l.visible = on and i < pts.size() and (pts[i] as Vector3).distance_to(me) < 60.0
		if l.visible:
			l.position = pts[i]

# --- every frame ------------------------------------------------------------------------------------------------------
func _process(dt: float) -> void:
	if F == null or not F._built:
		return
	_slow_t -= dt
	if _slow_t <= 0.0:
		_slow_t = 1.0
		_lamps()
		for town in towns:                      # people whose model arrived after the world opened
			_adopt(town)
		# people no routine moves stand on the land as it is now (a town's ground may have been reshaped since their
		# spot was written)
		for n in F._npcs:
			if String(n.get("room", "")) == "" and not n.has("life") and not n.has("walker") and not bool(n.get("walking", false)):
				var q: Vector3 = n.node.position
				if Vector2(q.x - F.pos.x, q.z - F.pos.z).length() < 200.0 and not F._tile_at(q.x, q.z).is_empty():
					n.node.position.y = F.height_at(q.x, q.z)
	if F.inside != "":
		return
	var me := Vector2(F.pos.x, F.pos.z)
	for st in _people:
		_step_person(st, dt)
	for w in _walkers:
		_step_walker(w, dt)
	for e in _pets:
		_step_pet(e, dt)
	for e in _birds:
		_step_bird(e, dt)
	_lod(dt, me)
	for st in _people:
		if not st.away:
			_look(st, dt)
	for w in _walkers:
		if w.out and not w.st.is_empty():
			_look(w.st, dt)

## Animation budget for everyone outdoors (WORLD_DRESSING_PLAN.md 9.4).
func _lod(dt: float, me: Vector2) -> void:
	_lod_t += dt
	if _lod_t < 0.2:
		return
	var list: Array = []
	for n in F._npcs:
		if String(n.get("room", "")) != "" or n.anim == null:
			continue
		list.append([me.distance_to(Vector2(n.node.position.x, n.node.position.z)), n])
	list.sort_custom(func(a, b): return a[0] < b[0])
	for i in list.size():
		var d: float = list[i][0]
		var ap: AnimationPlayer = list[i][1].anim
		if d < NEAR and i < FULL_RATE:
			if ap.callback_mode_process != AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_IDLE:
				ap.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_IDLE
		else:
			if ap.callback_mode_process != AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL:
				ap.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
			if d < FAR:
				ap.advance(_lod_t)
	_lod_t = 0.0
