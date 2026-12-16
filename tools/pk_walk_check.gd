extends RefCounted
## Every scripted walk in Kanto's story events (story.json "events": walk / player / leave steps, in every branch) path-
## found the way the game does it (PkPath over the place's walk grids) and checked: no step crosses a blocked cell, no
## walk starts more than 2 m inside a wall, no walk ends more than 2.5 m from where the event sends it (3.5 m for
## someone leaving through a door: a stairwell's mouth). Also counts the walks whose old straight line went through
## something. Used by tools/pk_walk_check_test.gd and the play test (step 199).
##   var r = load("res://../tools/pk_walk_check.gd").new().run("user://pk/v1/") -> {fails, walks, straight, report, paths}

var root_dir := ""
var world_grids: Array = []
var report: Array[String] = []
var fails := 0

func run(dir: String) -> Dictionary:
	root_dir = dir
	var story: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(root_dir + "story.json"))
	var walks := 0
	var straight_bad := 0
	var paths := []
	for ev in story.get("events", []):
		var place := String(ev.where)
		var data := _place(place)
		var grids := _grids(place, data)
		if grids.is_empty():
			report.append("FAIL %s %s: no walk grid" % [ev.id, place])
			fails += 1
			continue
		var at := {}
		for c in ev.get("cast", []):
			if c.has("pos"):
				at[String(c.role)] = Vector3(float(c.pos[0]), 0, float(c.pos[2]))
			else:
				var q = _person(data, String(c.role))
				if q != null:
					at[String(c.role)] = q
		var t: Dictionary = ev.get("trigger", {})
		var player := Vector3.INF
		if t.has("at"):
			player = Vector3(float(t.at[0]), 0, float(t.at[1]))
		elif String(t.get("talk", "")) != "":
			var q2 = _person(data, String(t.talk))
			if q2 != null:
				at[String(t.talk)] = q2
				player = q2 + Vector3(0, 0, 1.0)
		if player == Vector3.INF:
			var first = _first_walk(ev.steps)
			player = first if first != null else Vector3.ZERO
		for r in at:                          # as PkEvents.run: cast spots off furniture
			at[r] = PkPath.snap(grids, at[r], player)
		var st := {"at": at, "player": player, "ev": ev, "grids": grids, "data": data}
		var res := _steps(ev.steps, st)
		walks += res[0]
		straight_bad += res[1]
		paths.append_array(res[2])
	report.push_front("%d walk steps in %d events; %d of them went straight through something before; %d failed" % \
		[walks, story.get("events", []).size(), straight_bad, fails])
	return {"fails": fails, "walks": walks, "straight": straight_bad, "report": report, "paths": paths}

func _steps(steps: Array, st: Dictionary) -> Array:
	var n := 0
	var bad := 0
	var dumps := []
	for s in steps:
		if typeof(s) != TYPE_ARRAY or s.is_empty():
			continue
		var op := String(s[0])
		if op == "walk" or op == "player" or op == "leave":
			var role := "player" if op == "player" else String(s[1])
			var from: Vector3 = st.player if role == "player" else st.at.get(role, Vector3.INF)
			if from == Vector3.INF:
				continue
			var to: Vector3
			if op == "leave":
				to = _leave(st.data, from)
			else:
				var xz: Array = s[1] if op == "player" else s[2]
				to = Vector3(float(xz[0]), 0, float(xz[1]))
			var anchor: Vector3 = st.player if role != "player" else from
			var pts := PkPath.find(st.grids, from, to, anchor)
			n += 1
			var was_bad := not PkPath.line_open(st.grids, from, to)
			if was_bad:
				bad += 1
			var cur := from
			var why := ""
			if not PkPath.open_at(st.grids, from.x, from.z):
				if Vector2(pts[0].x - from.x, pts[0].z - from.z).length() > 2.0:
					why = "starts %.1f m inside a wall" % Vector2(pts[0].x - from.x, pts[0].z - from.z).length()
				cur = pts[0]
			for p in pts:
				if not PkPath.line_open(st.grids, cur, p):
					why = "crosses a blocked cell (%.1f, %.1f) -> (%.1f, %.1f)" % [cur.x, cur.z, p.x, p.z]
					break
				cur = p
			var end: Vector3 = pts[pts.size() - 1]
			var tol := 3.5 if op == "leave" else 2.5   # someone leaving vanishes at the mouth of a stairwell / doorway
			if why == "" and Vector2(end.x - to.x, end.z - to.z).length() > tol:
				why = "ends %.1f m from its target" % Vector2(end.x - to.x, end.z - to.z).length()
			if why != "":
				fails += 1
				report.append("FAIL ev %s (%s) %s %s: %s" % [st.ev.id, st.ev.where, op, role, why])
			else:
				report.append("ok   ev %s (%s) %s %s: %d points%s" % [st.ev.id, st.ev.where, op, role, pts.size(),
					" (was straight through)" if was_bad else ""])
			var arr := []
			for p in pts:
				arr.append([p.x, p.z])
			dumps.append({"ev": st.ev.id, "where": st.ev.where, "role": role, "from": [from.x, from.z], "to": [to.x, to.z], "path": arr})
			if role == "player":
				st.player = end
			else:
				st.at[role] = end
		elif op == "poke":
			var a = s[3]
			st.at[String(s[1])] = st.player if typeof(a) == TYPE_STRING else Vector3(float(a[0]), 0, float(a[2]))
		elif op == "hop":
			if st.at.has(String(s[1])):
				st.at[String(s[1])] += Vector3(float(s[2][0]), 0, float(s[2][2]))
		for k in range(1, s.size()):           # nested step lists (ask / if / together)
			var sub = s[k]
			if typeof(sub) == TYPE_ARRAY and not sub.is_empty() and typeof(sub[0]) == TYPE_ARRAY:
				var r := _steps(sub, st)
				n += r[0]
				bad += r[1]
				dumps.append_array(r[2])
	return [n, bad, dumps]

func _first_walk(steps: Array):
	for s in steps:
		if typeof(s) == TYPE_ARRAY and s.size() > 2 and String(s[0]) == "walk":
			return Vector3(float(s[2][0]), 0, float(s[2][1]))
	return null

func _leave(data: Dictionary, from: Vector3) -> Vector3:
	var best := Vector3.INF
	for d in data.get("doors", []):
		var dp := Vector3(float(d.pos[0]), 0, float(d.pos[2]))
		if best == Vector3.INF or dp.distance_to(from) < best.distance_to(from):
			best = dp
	if best == Vector3.INF or best.distance_to(from) > 30.0:
		best = from + Vector3(0, 0, 6.0)
	return best

func _person(data: Dictionary, role: String):
	for p in data.get("people", []):
		if String(p.get("role", "")) == role:
			return Vector3(float(p.pos[0]), 0, float(p.pos[2]))
	return null

func _place(place: String) -> Dictionary:
	for path in [root_dir + place + "/map.json", root_dir + "world/" + place + "/chunk.json"]:
		if FileAccess.file_exists(path):
			return JSON.parse_string(FileAccess.get_file_as_string(path))
	return {}

static func _grid(data: Dictionary) -> Dictionary:
	var w: Dictionary = data.get("walk", {}) if data.get("walk") != null else {}
	if w.is_empty():
		return {}
	var c := {"wo": Vector2(w.origin[0], w.origin[1]), "cell": float(w.cell), "w": int(w.w), "h": int(w.h)}
	c.walk = Marshalls.base64_to_raw(String(w.walk)).decompress(c.w * c.h, FileAccess.COMPRESSION_DEFLATE)
	return c

## A room's own grid; an outdoor chunk with every Kanto chunk round it (walks cross chunk edges).
func _grids(place: String, data: Dictionary) -> Array:
	if FileAccess.file_exists(root_dir + place + "/map.json"):
		var g := _grid(data)
		return [] if g.is_empty() else [g]
	if world_grids.is_empty():
		var d := DirAccess.open(root_dir + "world")
		for sub in d.get_directories():
			var p := root_dir + "world/" + sub + "/chunk.json"
			if FileAccess.file_exists(p):
				var g2 := _grid(JSON.parse_string(FileAccess.get_file_as_string(p)))
				if not g2.is_empty():
					world_grids.append(g2)
	return world_grids
