class_name PkRemote
extends Node3D
## Other players in your area (multiplayer part a, tools/pokemon/multiplayer.md): their trainer model (hero / heroine) with
## their partner on the head / shoulder, their follower walking their trail, their mount when they ride, and a name tag
## (Family: their name; Open: "Trainer" + tag). Positions and headings are drawn 100 ms behind the newest update and
## interpolated between updates, so movement looks smooth at 10 updates a second. Made and removed with no loading screen.

const DELAY := 0.1                 # seconds behind the newest update
const FOLLOW_GAP := 1.2

var f                               # pk_field
var net: PkNet
var players := {}                   # id -> {d, node, hero, anim, buf, follower, fdex, mount, mdex, tag, state}
var _clock := 0.0

func setup(field, n: PkNet) -> void:
	f = field
	net = n
	net.joined.connect(_on_join)
	net.moved.connect(_on_move)
	net.left.connect(_on_leave)
	net.welcome.connect(func(_d): _clear_all())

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
	tag.text = String(d.get("name", "")) if d.has("name") else "Trainer %s" % String(d.get("tag", ""))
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
	players[id] = {"d": d, "node": root, "hero": hero, "anim": ap, "buf": [[_clock, p, float(d.get("h", 0.0))]],
		"follower": null, "fdex": 0, "mount": null, "mdex": 0, "tag": tag, "state": "", "trail": []}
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

func _on_leave(id: String) -> void:
	if not players.has(id):
		return
	var pl: Dictionary = players[id]
	for k in ["node", "follower", "mount"]:
		if pl[k] != null and is_instance_valid(pl[k]):
			(pl[k] as Node).queue_free()
	players.erase(id)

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
		node.rotation.y = h
		var mount: PokemonModel = pl.mount
		if mount != null and is_instance_valid(mount):
			var want := "ride_02" if moved > 0.5 else "ride_00"
			if mount.motions().has(want):
				mount.play(want)
		_step_follower(pl, dt, moved)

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
