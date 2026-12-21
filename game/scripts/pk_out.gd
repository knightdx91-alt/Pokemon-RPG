class_name PkOut
extends RefCounted
## Your lead Pokémon out on the field (owner, 17 Dec 2026): the party ribbon's ▲ sends it out, you walk around AS it and
## your trainer follows behind on its trail (PkFollower's trail, the other way round); ▲ again brings it back.
## While it's out the field's own position (pk_field.pos / heading) IS the Pokémon: talk prompts, doors, wild Pokémon,
## trainers' sight, the walk grid and the camera all go by it unchanged. The trainer model is drawn on its trail.
## - Your partner (Pikachu / Eevee) hops off your head / shoulder (Let's Go's fi0250_bdoff01) and, where it lands, its
##   standing Let's Go model takes over (the same model as a follower's, field_00 / 02 / 03; the rider model's own ground
##   motions put Pikachu's body under the ground); coming back the rider hops up from there again.
## - Another lead is the follower already walking with you: it takes the lead, the follower code waits.
## - It comes back by itself for anything that needs you: a menu, a talk, a door, a battle (a trainer spotting it too),
##   a story scene, a technique, a mount; Sea Skim / Ride / Sky Dash aren't offered while it's out.
## Let's Go has no such mode (the partner only hops off for techniques): the gap, speeds and hops are OURS.

const GAP := 1.5                  # the trainer walks this far behind on the trail (m)
const ASIDE := 0.9                # once it stops, the trainer comes up beside it on the camera's side: this far aside
const ASIDE_BACK := 0.7           # ... and this far toward the camera (both in view; partner_walk2)
const ZOOM_OUT := 0.82            # the camera comes in this much while it's out (small Pokémon; indoors ZOOM_IN)
const ZOOM_IN := 0.9
const TOWARD_TRAINER := 0.3       # the camera looks this far from the Pokémon toward the trainer
const HOP := 0.4                  # the partner's hop off / on (s)

var f                             # the field (pk_field.gd)
var active := false
var body: Node3D = null           # what you control: the partner's rider model or the follower's PokemonModel
var partner := false              # body is the partner (rider model), else the follower's model
var floor_off := 0.0
var hero := Vector3.ZERO          # the trainer's position while you're out
var hero_heading := 0.0
var trail: Array[Vector3] = []
var _holder: Node = null          # the partner's seat (BoneAttachment3D) and its transform there
var _seat := Transform3D.IDENTITY
var _anim := ""
var _last := Vector3.INF
var _hero_state := ""
var _busy := false                # hopping off / on
var _still := 0.0
var _shaded: Node3D = null          # the body whose shadows are set (_shadows), and whether they're on
var _shaded_dark := true
var _ground: PokemonModel = null   # the partner's standing model (prepare())
var _ground_dex := 0
var _ground_off := 0.0
var _ground_h := 0.5                # the standing model's height (m)
var body_h := 0.5                   # what you control's height (m), for the camera
var _loading := false

## Load the partner's standing model ahead of time (hidden), so ▲ doesn't wait for it.
func prepare() -> void:
	var dex: int = f.partner_dex()
	if _loading or (_ground != null and _ground_dex == dex) or not f.PARTNER_POINT.has(dex):
		return
	_loading = true
	var shiny := false
	for m in Save.data.get("party", []):
		if int(m.get("dex", 0)) == dex:
			shiny = bool(m.get("shiny", false))
			break
	var path: String = await ModelCache.fetch(ModelCache.key_for(dex, 0, shiny))
	if path == "" and shiny:
		path = await ModelCache.fetch(ModelCache.key_for(dex))
	_loading = false
	if path == "" or not is_instance_valid(f) or not f.is_inside_tree():
		return
	var p := PokemonModel.new()
	f.add_child(p)
	if not p.load_model(path):
		p.queue_free()
		return
	f._lit(p)
	var b := p.visible_aabb()
	var sc := BattleRules.world_scale(p, dex, 128, b)
	sc *= f.display_boost(b.size.y * sc)
	p.scale = Vector3.ONE * sc
	if p.motions().has("field_00"):
		p.play("field_00")
	_ground_off = -p.posed_floor() * sc
	_ground_h = b.size.y * sc
	p.visible = false
	_ground = p
	_ground_dex = dex

func _init(field) -> void:
	f = field

## Whether ▲ can send your lead out now.
func can_send() -> bool:
	return why_not() == ""

## Why your lead can't go out now ("" = it can).
func why_not() -> String:
	if active or _busy:
		return "out" if active else "hopping"
	if not f._ready_done or f.battle != null or f._busy or f._fading or f._hopping:
		return "field busy (battle %s, busy %s, fading %s, hopping %s)" % [f.battle != null, f._busy, f._fading, f._hopping]
	if f.riding != "" or f.surfing or f._airborne or f._slide_to != Vector3.INF or f.scripted_walk:
		return "mounted / sliding"
	if f.events != null and f.events.running:
		return "scene"
	var lead := PkFollower.lead()
	if lead.is_empty():
		return "no able Pokémon"
	if int(lead.get("dex", 0)) == f.partner_dex() and f.PARTNER_POINT.has(int(lead.get("dex", 0))):
		return "" if f.partner != null and is_instance_valid(f.partner) and f.partner.visible else "partner not riding"
	if f.follower != null and f.follower.pm != null and f.follower.pm.visible and int(f.follower.dex) == int(lead.get("dex", 0)):
		return ""
	return "follower not here"

func toggle() -> bool:
	if active:
		back()
		return true
	return send()

func send() -> bool:
	if not can_send():
		return false
	var fwd := Vector3(sin(f.heading), 0, cos(f.heading))
	hero = f.pos
	hero_heading = f.heading
	var lead := PkFollower.lead()
	partner = int(lead.get("dex", 0)) == f.partner_dex() and f.PARTNER_POINT.has(int(lead.get("dex", 0)))
	var spot: Vector3
	if partner:
		if _ground == null or _ground_dex != int(lead.get("dex", 0)):
			prepare()                          # (not ready yet: the rider model stands in this time)
		spot = f.battle_spot(f.pos + fwd * 1.1, 0.2)
		spot.y = f.height_at(spot.x, spot.z)
		body = f.partner
		_holder = body.get_parent()
		_seat = body.transform
		body.reparent(f)                       # keeps where it is on your head
		_play("hop_off")
		_busy = true
		var tw: Tween = f.create_tween()
		tw.tween_property(body, "global_position", spot, HOP).set_trans(Tween.TRANS_QUAD)
		tw.parallel().tween_property(body, "global_rotation", Vector3(0, f.heading, 0), HOP * 0.5)
		tw.finished.connect(func():
			_busy = false
			_anim = ""
			_last = Vector3.INF
			if active and _ground != null and is_instance_valid(_ground) and is_instance_valid(body) and body == f.partner:
				# landed: its standing model takes over from the rider (which goes back to its seat, hidden)
				_ground.global_position = f.pos + Vector3(0, _ground_off, 0)
				_ground.global_rotation = Vector3(0, f.heading, 0)
				_ground.visible = true
				body.reparent(_holder)
				body.transform = _seat
				body.visible = false
				_play_rider("idle")
				body = _ground
				floor_off = _ground_off
				body_h = _ground_h)
		floor_off = 0.0
		f.se("lge_jump")
	else:
		var fl = f.follower
		body = fl.pm
		floor_off = fl.floor_off
		body_h = float(fl.h)
		spot = body.position - Vector3(0, floor_off, 0)
		if Vector2(spot.x - f.pos.x, spot.z - f.pos.z).length() > 3.0 or not f.walkable(spot.x, spot.z):
			spot = f.battle_spot(f.pos + fwd * 1.1, 0.2)       # it hadn't caught up (a door, a hop): in front of you
		spot.y = f.height_at(spot.x, spot.z)
		if not fl.person.is_empty():
			f.people.erase(fl.person)            # you don't talk to yourself
		body.visible = true                      # (the field hides people between the camera and you: it was one)
	active = true
	trail.clear()
	trail.append(hero)
	f.pos = spot
	f.heading = f.heading if partner else body.rotation.y
	f._play_hero("idle")
	_hero_state = "idle"
	return true

## Bring it back: the field's position is the trainer's again at once (so whatever called this works from where you
## stand); the partner hops back on while you carry on.
func back(instant := false) -> void:
	if not active:
		return
	active = false
	_shadows(true)
	_shaded = null
	var at: Vector3 = body.global_position if is_instance_valid(body) else f.pos
	f.pos = Vector3(hero.x, f.height_at(hero.x, hero.z), hero.z)
	var to := Vector2(at.x - hero.x, at.z - hero.z)
	f.heading = atan2(to.x, to.y) if to.length() > 0.2 else hero_heading
	f.player.position = f.pos
	f.player.rotation.y = f.heading
	f._state = ""
	f._play("idle")
	if partner:
		var rider: Node3D = f.partner
		if body == _ground and is_instance_valid(rider):
			# the rider takes over again where the standing model is, then hops up
			_ground.visible = false
			rider.visible = true
			if not instant and f.is_inside_tree():
				rider.reparent(f)
				rider.global_position = at
				rider.global_rotation = Vector3(0, _ground.global_rotation.y, 0)
			body = rider
		if is_instance_valid(body) and is_instance_valid(_holder):
			body.reparent(_holder)
			if instant or not f.is_inside_tree():
				body.transform = _seat
				_play("idle")
			else:
				_busy = true
				_play("hop_off")
				var tw: Tween = f.create_tween()
				tw.tween_property(body, "transform", _seat, HOP).set_trans(Tween.TRANS_QUAD)
				tw.finished.connect(func():
					_busy = false
					if is_instance_valid(body) and not active:
						_play("idle"))
				f.se("lge_jump")
	else:
		var fl = f.follower
		if fl != null and is_instance_valid(fl) and fl.pm == body:
			fl.trail.clear()
			if not fl.person.is_empty() and not f.people.has(fl.person):
				f.people.append(fl.person)
	trail.clear()

## Where the camera looks while it's out: at the Pokémon's own height (it's small), a little toward the trainer so the
## two of you stay in the picture (OURS).
func cam_target() -> Vector3:
	var p: Vector3 = f.pos.lerp(Vector3(hero.x, f.pos.y, hero.z), TOWARD_TRAINER)
	return p + Vector3(0, clampf(body_h * 0.6 + 0.35, 0.55, 1.3), 0)

func cam_zoom() -> float:
	return ZOOM_IN if f.key != "world" else ZOOM_OUT

## Indoors, the room light's shadow of the floor landed on a small Pokémon's low body as stripes (the floor seams
## showed through Eevee in Mom's kitchen; partner_walk3): what you walk as takes no shadows there (swsh_base no_shadow).
func _shadows(on: bool) -> void:
	if not (body is PokemonModel) or not is_instance_valid(body):
		return
	for mi in body.find_children("*", "MeshInstance3D", true, false):
		var m3 := mi as MeshInstance3D
		if m3.mesh == null:
			continue
		for si in m3.mesh.get_surface_count():
			var sm = m3.get_active_material(si)
			if sm is ShaderMaterial:
				(sm as ShaderMaterial).set_shader_parameter("no_shadow", not on)

## Called by the field each physics frame after it has moved f.pos (= the Pokémon).
func step(dt: float) -> void:
	if not active:
		return
	if not is_instance_valid(body):
		back(true)                  # the follower changed under it (a lead change, a faint)
		return
	# the Pokémon
	var want_dark: bool = f.key == "world"
	if body != _shaded or want_dark != _shaded_dark:
		_shaded = body
		_shaded_dark = want_dark
		_shadows(want_dark)
	if not _busy:
		body.global_position = f.pos + Vector3(0, floor_off, 0)
		body.global_rotation = Vector3(0, f.heading, 0)
		var sp := 0.0
		if _last != Vector3.INF and dt > 0.0:
			sp = Vector2(f.pos.x - _last.x, f.pos.z - _last.z).length() / dt
		_last = f.pos
		_move_anim(sp)
		_still = _still + dt if sp < 0.3 else 0.0
	# the trainer: on the trail, GAP behind
	if trail.is_empty() or trail[trail.size() - 1].distance_to(f.pos) > 0.15:
		trail.append(f.pos)
		if trail.size() > 400:
			trail.pop_front()
	var target := hero
	var acc := 0.0
	var found := false
	for i in range(trail.size() - 1, 0, -1):
		acc += trail[i].distance_to(trail[i - 1])
		if acc >= GAP:
			target = trail[i - 1]
			found = true
			break
	var flat := Vector2(hero.x - f.pos.x, hero.z - f.pos.z).length()
	if flat > 10.0:                 # an ice slide, a long hop: catch up at once
		var fwd := Vector3(sin(f.heading), 0, cos(f.heading))
		hero = f.pos - fwd * GAP
		trail.clear()
		trail.append(hero)
		found = false
	if _still > 0.6:
		# it stopped: the trainer comes up beside it on the camera's side rather than standing between the camera and it
		var right := Vector3(1, 0, 0).rotated(Vector3.UP, f.cam_yaw)
		var back := Vector3(0, 0, 1).rotated(Vector3.UP, f.cam_yaw)
		for side in [1.0, -1.0]:
			var c: Vector3 = f.pos + right * ASIDE * side + back * ASIDE_BACK
			var mid: Vector3 = (c + hero) * 0.5
			if f.walkable(c.x, c.z) and f.walkable(mid.x, mid.z):
				target = c
				found = true
				break
	var to := Vector2(target.x - hero.x, target.z - hero.z)
	var hs := 0.0
	if found and to.length() > 0.05:
		hs = clampf(to.length() * 6.0, 0.0, 8.0)
		var v := to.normalized() * minf(hs * dt, to.length())
		hero.x += v.x
		hero.z += v.y
		hero_heading = lerp_angle(hero_heading, atan2(v.x, v.y), minf(1.0, dt * 10.0))
	else:
		var tp := Vector2(f.pos.x - hero.x, f.pos.z - hero.z)
		if tp.length() > 0.1:
			hero_heading = lerp_angle(hero_heading, atan2(tp.x, tp.y), minf(1.0, dt * 4.0))
	hero.y = lerpf(hero.y, f.height_at(hero.x, hero.z), minf(1.0, dt * 12.0))
	f.player.position = hero
	f.player.rotation.y = hero_heading
	var want := "idle" if hs < 0.3 else ("run" if hs > 4.2 else "walk")
	f._play_hero(want, 1.0 if want == "idle" else clampf(hs / (f.RUN_SPEED if want == "run" else f.WALK_SPEED), 0.5, 1.4))

func _move_anim(sp: float) -> void:
	var n := "idle"
	if sp > 4.2:
		n = "run"
	elif sp > 0.3:
		n = "walk"
	if partner and not body is PokemonModel:
		_play("stand" if n == "idle" else n)
	elif body is PokemonModel:
		var pm := body as PokemonModel
		var ms := pm.motions()
		var m := {"idle": "field_00", "walk": "field_02", "run": "field_03"}[n] as String
		if not ms.has(m):
			m = "field_02" if n == "run" and ms.has("field_02") else ("field_00" if ms.has("field_00") else "battle_00")
		if pm.motion != m and ms.has(m):
			pm.play(m)

## The partner model's own motions (idle = riding, stand / walk / run / hop_off on the ground).
func _play(n: String) -> void:
	if not partner or not is_instance_valid(body) or _anim == n or body is PokemonModel:
		return
	_play_rider(n)

func _play_rider(n: String) -> void:
	var rider: Node3D = f.partner
	if not is_instance_valid(rider):
		return
	var aps := rider.find_children("*", "AnimationPlayer", true, false)
	if aps.is_empty():
		return
	var ap: AnimationPlayer = aps[0]
	if not ap.has_animation(n):
		return
	if n != "hop_off":
		ap.get_animation(n).loop_mode = Animation.LOOP_LINEAR
	ap.play(n, 0.15)
	_anim = n
