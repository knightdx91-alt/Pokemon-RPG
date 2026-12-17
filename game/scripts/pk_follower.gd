class_name PkFollower
extends Node
## The lead Pokémon walks with you, as in Let's Go (owner, 14 Dec 2026). Your partner Pikachu / Eevee keeps riding on your
## head / shoulder (pk_field._partner_ride); when another Pokémon leads, that one follows on foot. It comes along on the
## water and in the air too (owner: "Let it surf and fly with you too"):
## - walking: on your trail (the path you walked, so it keeps to walkable ground), a gap that grows with its size;
##   idle / walk / run = its Let's Go field_00 / field_02 / field_03; when you stop it looks at you and now and then plays
##   its "happy" motion; you can talk to it (a person entry with role "follower");
## - riding on land: runs alongside;
## - Sea Skim: a Water type (or a Pokémon that swims) swims beside you at the surface; anything else small enough rides
##   behind you on your mount, a bigger one floats beside you;
## - Sky Dash / flying: a Flying type or a Pokémon that floats (Levitate) flies beside you on its own walk / run motions
##   (Let's Go's flyers' field motions are their flight); anything else rides behind you;
## - the same Pokémon as your ride doesn't appear twice; it's away during battles and back after; after doors / region
##   changes it starts right behind you.
## Let's Go's own follow code is in its program (exefs), which isn't in our backup: the gaps, speeds and reactions are OURS.

const LEVITATE := [92, 93, 94, 109, 110, 200, 201, 329, 330, 337, 338, 343, 344, 355, 358, 380, 381, 429, 433, 436,
	437, 442, 455, 479, 480, 481, 482, 487, 488, 602, 603, 604, 615, 635, 738, 781]
const SWIMMERS := [147, 148, 149, 131, 144, 249, 382, 484]      # not Water type, at home in water (Dratini line ...)
const PASSENGER_MAX := 1.0        # metres: small enough to ride behind you on your mount (OURS)

var f                             # the field (pk_field.gd)
var pm: PokemonModel
var mon := {}
var dex := 0
var h := 0.5                      # its height on screen (m)
var sc := 1.0
var floor_off := 0.0
var trail: Array[Vector3] = []
var person := {}                  # its entry in f.people (talk)
var _check_t := 0.0
var _loading := false
var _still_t := 0.0
var _react_t := 6.0
var _happy_until := 0.0
var _mode := ""
var _t := 0.0

func _ready() -> void:
	set_physics_process(true)

static func lead() -> Dictionary:
	for m in Save.data.get("party", []):
		if int(m.get("hp", 0)) > 0:
			return m
	return {}

## The partner rides you; any other lead follows.
func _wanted() -> Dictionary:
	var m := lead()
	if m.is_empty():
		return {}
	if int(m.get("dex", 0)) == f.partner_dex() and f.PARTNER_POINT.has(int(m.get("dex", 0))):
		return {}
	return m

func _physics_process(dt: float) -> void:
	if f == null or not f._ready_done:
		return
	_t += dt
	_check_t -= dt
	if _check_t <= 0.0 and not _loading:
		_check_t = 0.5
		var w := _wanted()
		var same: bool = not w.is_empty() and int(w.get("dex", 0)) == dex and bool(w.get("shiny", false)) == bool(mon.get("shiny", false))
		if not same:
			_clear()
			if not w.is_empty():
				_load(w)
	if pm == null:
		return
	if f.out != null and f.out.active and f.out.body == pm:
		return                      # it's out and you're walking as it (pk_out.gd)
	var hide: bool = f.battle != null or (f._ride != null and f.riding != "" and int(f._ride_dex) == dex)
	pm.visible = not hide
	if hide:
		trail.clear()
		return
	_step(dt)

func _clear() -> void:
	if pm != null:
		pm.queue_free()
	pm = null
	dex = 0
	mon = {}
	trail.clear()
	if not person.is_empty():
		f.people.erase(person)
		person = {}

func _load(m: Dictionary) -> void:
	_loading = true
	var d := int(m.get("dex", 0))
	var path: String = await ModelCache.fetch(ModelCache.key_for(d, 0, bool(m.get("shiny", false))))
	if path == "" and bool(m.get("shiny", false)):      # offline and never downloaded: the normal model
		path = await ModelCache.fetch(ModelCache.key_for(d))
	_loading = false
	if path == "" or not is_inside_tree():
		return
	var p := PokemonModel.new()
	f.add_child(p)
	if not p.load_model(path):
		p.queue_free()
		return
	f._lit(p)
	var b := p.visible_aabb()
	sc = BattleRules.world_scale(p, d, int(m.get("size", 128)), b)
	sc *= f.display_boost(b.size.y * sc)
	p.scale = Vector3.ONE * sc
	h = b.size.y * sc
	pm = p
	mon = m
	dex = d
	_anim("field_00")
	floor_off = -p.posed_floor() * sc
	var back := Vector3(sin(f.heading), 0, cos(f.heading)) * -_gap()
	p.position = f.pos + back + Vector3(0, floor_off, 0)
	p.rotation.y = f.heading
	var nm := String(Save.sp(d).get("name", "Pokémon"))
	if String(m.get("nickname", "")) != "":
		nm = String(m.nickname)
	person = {"node": p, "data": {"role": "follower", "lines": ["%s looks happy to be walking with you!" % nm]},
		"anim": null, "home": p.position, "fought": false}
	f.people.append(person)

func _gap() -> float:
	return 0.9 + 0.6 * clampf(h, 0.3, 3.0)

func _anim(n: String) -> void:
	if pm == null:
		return
	var ms := pm.motions()
	if not ms.has(n):
		n = "field_00" if ms.has("field_00") else "battle_00"
	if pm.motion != n and ms.has(n):
		pm.play(n)

func types() -> Array:
	return Save.sp(dex).get("types", [])

func swims() -> bool:
	return types().has("Water") or SWIMMERS.has(dex)

func flies() -> bool:
	return types().has("Flying") or LEVITATE.has(dex)

## You talked to it: it plays its happy motion (pk_field._talk).
func react() -> void:
	if pm != null and pm.motions().has("happy"):
		pm.play("happy")
		_happy_until = _t + 1.2

func mode() -> String:
	if f.surfing:
		return "swim" if swims() else ("ride" if PkAbilities.height(dex) <= PASSENGER_MAX else "float")
	if f.riding == "fly" or f._airborne:
		return "fly" if flies() else "ride"
	if f.riding == "land":
		return "run"
	return "walk"

func _step(dt: float) -> void:
	var md := mode()
	var fwd := Vector3(sin(f.heading), 0, cos(f.heading))
	var right := Vector3(fwd.z, 0, -fwd.x)
	if md != _mode:
		_mode = md
		trail.clear()
	var hero: Vector3 = f.player.global_position if f.player != null else f.pos
	match md:
		"ride":                  # behind you on your mount
			# on the mount's back behind you, above its shell / spines (it sat inside Lapras' shell at 0.45 m back, 0.15 up)
			var back := 0.75 if f.surfing else 0.55
			pm.position = hero - fwd * back + Vector3(0, 0.38 if f.surfing else 0.2, 0)
			pm.rotation.y = f.heading
			_anim("field_00")
			return
		"swim", "float":
			var target: Vector3 = f.pos + right * (0.9 + 0.5 * h) - fwd * 0.4
			var sink := -0.35 * h if md == "swim" else -0.15 * h
			_glide(target + Vector3(0, floor_off + sink, 0), dt, 8.0)
			_anim("field_02" if f._ride_moving else "field_00")
			return
		"fly":
			var target2: Vector3 = hero + right * (0.9 + 0.4 * h) - fwd * 0.3 + Vector3(0, 0.5, 0)
			_glide(target2, dt, 14.0)
			_anim("field_03" if TouchControls.running() else "field_02")
			return
		"run":
			var target3: Vector3 = f.pos + right * (1.0 + 0.5 * h)
			target3.y = f.height_at(target3.x, target3.z) + floor_off
			_glide(target3, dt, 12.0)
			_anim("field_03" if f._ride_moving else "field_00")
			return
	# walking: follow your trail
	if trail.is_empty() or trail[trail.size() - 1].distance_to(f.pos) > 0.15:
		trail.append(f.pos)
		if trail.size() > 400:
			trail.pop_front()
	var gap := _gap()
	var target4 := pm.position
	var acc := 0.0
	var found := false
	for i in range(trail.size() - 1, 0, -1):
		acc += trail[i].distance_to(trail[i - 1])
		if acc >= gap:
			target4 = trail[i - 1]
			found = true
			break
	var flat := Vector2(pm.position.x - f.pos.x, pm.position.z - f.pos.z).length()
	if flat > 12.0:           # a door, a region change, a long jump: start right behind you
		trail.clear()
		pm.position = f.pos - fwd * gap + Vector3(0, floor_off, 0)
		pm.rotation.y = f.heading
		return
	var to := Vector2(target4.x - pm.position.x, target4.z - pm.position.z)
	var moving := found and to.length() > 0.05
	if moving:
		var sp: float = clampf(to.length() * 4.0, 0.0, 7.5)
		var v := to.normalized() * minf(sp * dt, to.length())
		var nx := pm.position.x + v.x
		var nz := pm.position.z + v.y
		pm.position = Vector3(nx, f.height_at(nx, nz) + floor_off, nz)
		pm.rotation.y = lerp_angle(pm.rotation.y, atan2(v.x, v.y), minf(1.0, dt * 10.0))
		_still_t = 0.0
		if _t > _happy_until:
			_anim("field_03" if sp > 4.0 else "field_02")
	else:
		_still_t += dt
		pm.position.y = f.height_at(pm.position.x, pm.position.z) + floor_off
		var tp := Vector2(f.pos.x - pm.position.x, f.pos.z - pm.position.z)
		if _still_t > 0.4 and tp.length() > 0.1:      # it turns to look at you when you stop
			pm.rotation.y = lerp_angle(pm.rotation.y, atan2(tp.x, tp.y), minf(1.0, dt * 4.0))
		if _t > _happy_until:
			_anim("field_00")
		_react_t -= dt
		if _still_t > 1.5 and _react_t <= 0.0:          # now and then a little reaction (OURS: every 8-14 s)
			_react_t = randf_range(8.0, 14.0)
			react()
	person.home = pm.position

func _glide(target: Vector3, dt: float, speed: float) -> void:
	var d := target - pm.position
	if d.length() > 15.0:
		pm.position = target
	else:
		pm.position += d * minf(1.0, dt * speed * 0.6)
	var flat := Vector2(d.x, d.z)
	if flat.length() > 0.05:
		pm.rotation.y = lerp_angle(pm.rotation.y, atan2(flat.x, flat.y), minf(1.0, dt * 6.0))
	else:
		pm.rotation.y = lerp_angle(pm.rotation.y, f.heading, minf(1.0, dt * 4.0))
