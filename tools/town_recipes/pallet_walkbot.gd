extends SceneTree
## Walk-bot: 2 simulated minutes along Pallet's streets and into its yards with the player's own collision test, plus
## random shoves; reports where it got stuck (couldn't make progress for 2 s) and whether every stop was reached.
var w: Node
var started := false
var done := false
var t := 0
func _physics_process(_d):
	if done: return true
	if not started:
		started = true
		w = load("res://scenes/sv_world.tscn").instantiate()
		root.add_child(w)
		return false
	t += 1
	if not w._built or t < 400 or w.life == null:
		return false
	done = true
	var out := FileAccess.open(OS.get_cmdline_user_args()[0], FileAccess.WRITE)
	var L: TownLife = w.life
	var A: Dictionary = L.towns["town001"].anchors
	var stops: Array = []
	for k in A:
		var n := String(k)
		if n.begins_with("door:") or n.begins_with("gate:") or n.begins_with("bench:") or n.begins_with("bed:") or n.begins_with("spot:") \
				or n == "well" or n == "board" or n == "jetty_foot" or n == "cart" or n.begins_with("table:") or n == "exit:north" or n == "exit:west" or n == "jetty_end":
			stops.append(n)
	stops.sort()
	var rng := RandomNumberGenerator.new()
	rng.seed = 7
	var free := func(p: Vector3) -> bool:
		for o in [Vector2(0.35, 0), Vector2(-0.35, 0), Vector2(0, 0.35), Vector2(0, -0.35)]:
			if w.blocked_at(p.x + o.x, p.z + o.y):
				return false
		return true
	# 1) everywhere a player (0.35 m feet, the game's own test) can get to from the player's gate, on a 0.25 m grid
	var X0 := -474.0; var Z0 := 282.0; var C := 0.25; var NW := 416; var NH := 496
	var seen := PackedByteArray(); seen.resize(NW * NH)
	var start: Vector3 = L.anchor("town001", "gate:town001_t001r01")[0]
	var q: Array = [Vector2i(int((start.x - X0) / C), int((start.z - Z0) / C))]
	seen[q[0].y * NW + q[0].x] = 1
	var head := 0
	while head < q.size():
		var c: Vector2i = q[head]; head += 1
		for d in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]:
			var n: Vector2i = c + d
			if n.x < 0 or n.y < 0 or n.x >= NW or n.y >= NH or seen[n.y * NW + n.x] == 1:
				continue
			if free.call(Vector3(X0 + (n.x + 0.5) * C, 0, Z0 + (n.y + 0.5) * C)):
				seen[n.y * NW + n.x] = 1
				q.append(n)
	var inside := func(p: Vector3) -> bool:
		for dz in range(-2, 3):
			for dx in range(-2, 3):
				var i := int((p.x - X0) / C) + dx; var j := int((p.z - Z0) / C) + dz
				if i >= 0 and j >= 0 and i < NW and j < NH and seen[j * NW + i] == 1:
					return true
		return false
	var reached := 0
	var failed: Array = []
	for name in stops:
		if inside.call(L.anchor("town001", name)[0]):
			reached += 1
		else:
			failed.append("can't be reached on foot: " + name)
	for sgn in w.L.signs:
		if String(sgn.get("town", "")) == "town001" and not sgn.has("room"):
			var ok := false
			for k in 12:
				if inside.call(Vector3(float(sgn.pos[0]) + cos(k * TAU / 12.0) * 1.4, 0, float(sgn.pos[2]) + sin(k * TAU / 12.0) * 1.4)):
					ok = true
			if not ok:
				failed.append("sign can't be reached: %s" % str(sgn.pos))
	# 2) two minutes of running about: straight runs in random directions from random stops, sliding along whatever is hit
	#    (the player's own per-axis movement). After every run the bot must still be somewhere it can walk back from.
	var dt := 1.0 / 60.0
	var speed := 6.0
	var sim := 0.0
	var stuck := 0
	var legs := 0
	var pos: Vector3 = start
	while sim < 120.0:
		legs += 1
		if legs % 6 == 0:
			pos = L.anchor("town001", stops[rng.randi() % stops.size()])[0]
			if not inside.call(pos):
				continue
		var a := rng.randf() * TAU
		for i in int(rng.randf_range(0.5, 3.0) * 60.0):
			var st := Vector3(cos(a), 0, sin(a)) * speed * dt
			if free.call(pos + Vector3(st.x, 0, 0)): pos += Vector3(st.x, 0, 0)
			if free.call(pos + Vector3(0, 0, st.z)): pos += Vector3(0, 0, st.z)
			sim += dt
		if not inside.call(pos):
			stuck += 1
			failed.append("ended somewhere with no way back: (%.1f, %.1f)" % [pos.x, pos.z])
			pos = start
	out.store_line("flood fill: %d of %d stops reachable on foot, %d cells walkable; ran about for %.0f s in %d runs, stuck %d times" % [reached, stops.size(), q.size(), sim, legs, stuck])
	for f in failed:
		out.store_line("  " + f)
	out.close()
	quit()
	return true
