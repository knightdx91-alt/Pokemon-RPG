class_name PkPath
extends RefCounted
## Paths for scripted walks (event casts, story people, trainers walking up to you, the player in a scene): AStar over
## the walk grids (tools/lge_field.py: 1 ground, 9 ice open; anything else blocked), never a straight line through a wall.
## The grids are the field's loaded chunks / room ({wo, cell, w, h, walk}); `extra` (optional) says a point is blocked by
## something placed (an uncut tree, a boulder). Only floor joined to `anchor` counts (where you stand: the floor joined to
## the room's doors), so a walk never ends inside a table's open middle. A blocked start or end becomes the nearest open
## cell of that floor (someone coming up the stairs steps onto the landing first). Used by pk_field.walk_path() at run time
## and by tools/pk_walk_check_test.gd over every Kanto event.

const MARGIN := 12.0
const MAX_SIDE := 480
const CLEAR := 0.35                       # metres a walker keeps off walls when it can                     # cells; a box larger than this is coarsened

## Open on foot: ground or ice.
static func open_at(grids: Array, x: float, z: float) -> bool:
	for c in grids:
		var i := int(floor((x - c.wo.x) / c.cell))
		var j := int(floor((z - c.wo.y) / c.cell))
		if i < 0 or j < 0 or i >= c.w or j >= c.h:
			continue
		var v := int((c.walk as PackedByteArray)[j * c.w + i])
		if v == 1 or v == 9:
			return true
	return false

## True when the straight line a -> b stays on open floor (sampled every 5 cm).
static func line_open(grids: Array, a: Vector3, b: Vector3, extra := Callable()) -> bool:
	var d := Vector2(b.x - a.x, b.z - a.z)
	var n := maxi(1, int(ceil(d.length() / 0.05)))
	for k in range(n + 1):
		var t := float(k) / n
		var x := a.x + d.x * t
		var z := a.z + d.y * t
		if not open_at(grids, x, z) or (extra.is_valid() and extra.call(x, z)):
			return false
	return true

## The points to walk through from `from` to `to` (the last one is `to`, or the nearest reachable open spot to it).
static func find(grids: Array, from: Vector3, to: Vector3, anchor := Vector3.INF, extra := Callable()) -> PackedVector3Array:
	var r := _find(grids, from, to, anchor, extra, MARGIN)
	if Vector2(r[r.size() - 1].x - to.x, r[r.size() - 1].z - to.z).length() > 1.5:
		var r2 := _find(grids, from, to, anchor, extra, MARGIN * 4.0)   # the way round may leave the small box
		if Vector2(r2[r2.size() - 1].x - to.x, r2[r2.size() - 1].z - to.z).length() < Vector2(r[r.size() - 1].x - to.x, r[r.size() - 1].z - to.z).length() - 0.1:
			return r2
	return r

static func _find(grids: Array, from: Vector3, to: Vector3, anchor: Vector3, extra: Callable, margin: float) -> PackedVector3Array:
	var out := PackedVector3Array()
	if grids.is_empty():
		out.append(to)
		return out
	var s := INF
	for c in grids:
		s = minf(s, float(c.cell))
	var lo := Vector2(minf(from.x, to.x), minf(from.z, to.z)) - Vector2.ONE * margin
	var hi := Vector2(maxf(from.x, to.x), maxf(from.z, to.z)) + Vector2.ONE * margin
	if anchor != Vector3.INF and Vector2(anchor.x, anchor.z).distance_to((lo + hi) * 0.5) < 40.0:
		lo = Vector2(minf(lo.x, anchor.x - 2.0), minf(lo.y, anchor.z - 2.0))
		hi = Vector2(maxf(hi.x, anchor.x + 2.0), maxf(hi.y, anchor.z + 2.0))
	else:
		anchor = Vector3.INF
	var near: Array = []                  # only the grids under the box (outdoors many chunks are loaded)
	for c in grids:
		if c.wo.x < hi.x and c.wo.y < hi.y and c.wo.x + c.w * c.cell > lo.x and c.wo.y + c.h * c.cell > lo.y:
			near.append(c)
	grids = near
	if grids.is_empty():
		out.append(to)
		return out
	s = maxf(s, maxf(hi.x - lo.x, hi.y - lo.y) / MAX_SIDE)
	var g0: Dictionary = grids[0]         # box cells on the finest grid's own lines: a box cell is wholly open or not
	for c in grids:
		if float(c.cell) < float(g0.cell):
			g0 = c
	s = float(g0.cell) * ceil(s / float(g0.cell) - 0.001)
	lo = g0.wo + ((lo - g0.wo) / s).floor() * s
	var w := int(ceil((hi.x - lo.x) / s))
	var h := int(ceil((hi.y - lo.y) / s))
	var solid := PackedByteArray()
	solid.resize(w * h)
	for j in h:
		for i in w:
			var x := lo.x + (i + 0.5) * s
			var z := lo.y + (j + 0.5) * s
			solid[j * w + i] = 0 if open_at(grids, x, z) and not (extra.is_valid() and extra.call(x, z)) else 1
	var cell_of := func(p: Vector3) -> Vector2i:
		return Vector2i(clampi(int((p.x - lo.x) / s), 0, w - 1), clampi(int((p.z - lo.y) / s), 0, h - 1))
	# the floor joined to the anchor (you), else to the walker
	var seed := _nearest(solid, w, h, cell_of.call(anchor if anchor != Vector3.INF else from), PackedByteArray(), 2.5 / s)
	if seed.x < 0:
		seed = _nearest(solid, w, h, cell_of.call(from), PackedByteArray(), 4.0 / s)
	if seed.x < 0:
		out.append(to)
		return out
	var comp := _flood(solid, w, h, seed)
	var a: Vector2i = _nearest(solid, w, h, cell_of.call(from), comp, 1e9)
	var b: Vector2i = _nearest(solid, w, h, cell_of.call(to), comp, 1e9)
	if a.x < 0 or b.x < 0:
		out.append(to)
		return out
	var ast := AStarGrid2D.new()
	ast.region = Rect2i(0, 0, w, h)
	ast.cell_size = Vector2.ONE
	ast.diagonal_mode = AStarGrid2D.DIAGONAL_MODE_ONLY_IF_NO_OBSTACLES
	ast.update()
	var dist := _clearance(comp, w, h)
	var need := int(ceil(CLEAR / s))
	for j in h:
		for i in w:
			var kk := j * w + i
			if comp[kk] == 0:
				ast.set_point_solid(Vector2i(i, j), true)
			elif dist[kk] < need:                  # keep a body's width off walls and furniture where there's room
				ast.set_point_weight_scale(Vector2i(i, j), 1.0 + 4.0 * float(need - dist[kk]))
	var ids := ast.get_id_path(a, b)
	var pts: Array[Vector3] = []
	var start := from
	if not _in(comp, w, h, lo, s, from):
		start = _centre(a, lo, s)                      # step off a blocked start (stairs, a doorway) first
		pts.append(start)
	for id in ids:
		pts.append(_centre(id, lo, s))
	var end := to if _in(comp, w, h, lo, s, to) else _centre(b, lo, s)
	if not pts.is_empty():
		pts[pts.size() - 1] = end
	else:
		pts.append(end)
	# string-pull: from each point go to the farthest later point in a clear straight line
	var cur := start
	var k := 0
	if start != from:
		out.append(start)
		k = 1
	while k < pts.size():
		var far := k
		for m in range(pts.size() - 1, k, -1):
			if line_open(grids, cur, pts[m], extra) and _line_clear(dist, w, h, lo, s, cur, pts[m], need):
				far = m
				break
		cur = pts[far]
		out.append(cur)
		k = far + 1
	if out.is_empty():
		out.append(end)
	return out

## `p`, or the nearest open floor joined to `anchor` when p is blocked or cut off (a story spot inside a counter).
static func snap(grids: Array, p: Vector3, anchor := Vector3.INF, room := 0.0, extra := Callable()) -> Vector3:
	if room <= 0.0:
		var r := find(grids, p, p, anchor, extra)
		var q: Vector3 = r[r.size() - 1]
		return Vector3(q.x, p.y, q.z)
	return snap_room(grids, p, anchor, room, extra)

## `p` when it stands on floor joined to `anchor` with `room` metres clear all round (a battle Pokémon's body), else the
## nearest such cell; asks for less room only when no cell within 10 m has it.
static func snap_room(grids: Array, p: Vector3, anchor: Vector3, room: float, extra := Callable()) -> Vector3:
	var b := _box(grids, p, p, anchor, extra, 10.0)
	if b.is_empty():
		return p
	var w: int = b.w
	var h: int = b.h
	var s: float = b.s
	var lo: Vector2 = b.lo
	var comp: PackedByteArray = b.comp
	var dist := _clearance(comp, w, h)
	var ci := clampi(int((p.x - lo.x) / s), 0, w - 1)
	var cj := clampi(int((p.z - lo.y) / s), 0, h - 1)
	var need := int(ceil(room / s))
	while need >= 0:
		if comp[cj * w + ci] == 1 and dist[cj * w + ci] >= need:
			return p
		var best := Vector2i(-1, -1)
		var bd := INF
		for j in h:
			for i in w:
				var k := j * w + i
				if comp[k] == 1 and dist[k] >= need:
					var d := float((i - ci) * (i - ci) + (j - cj) * (j - cj))
					if d < bd:
						bd = d
						best = Vector2i(i, j)
		if best.x >= 0:
			var q := _centre(best, lo, s)
			return Vector3(q.x, p.y, q.z)
		need -= 1
	return p

## The open floor joined to `anchor` (else to `from`) in a box round from / to: {w, h, s, lo, comp}; {} when nothing.
static func _box(grids: Array, from: Vector3, to: Vector3, anchor: Vector3, extra: Callable, margin: float) -> Dictionary:
	var s := INF
	for c in grids:
		s = minf(s, float(c.cell))
	var lo := Vector2(minf(from.x, to.x), minf(from.z, to.z)) - Vector2.ONE * margin
	var hi := Vector2(maxf(from.x, to.x), maxf(from.z, to.z)) + Vector2.ONE * margin
	if anchor != Vector3.INF and Vector2(anchor.x, anchor.z).distance_to((lo + hi) * 0.5) < 40.0:
		lo = Vector2(minf(lo.x, anchor.x - 2.0), minf(lo.y, anchor.z - 2.0))
		hi = Vector2(maxf(hi.x, anchor.x + 2.0), maxf(hi.y, anchor.z + 2.0))
	else:
		anchor = Vector3.INF
	var near: Array = []
	for c in grids:
		if c.wo.x < hi.x and c.wo.y < hi.y and c.wo.x + c.w * c.cell > lo.x and c.wo.y + c.h * c.cell > lo.y:
			near.append(c)
	if near.is_empty():
		return {}
	s = maxf(s, maxf(hi.x - lo.x, hi.y - lo.y) / MAX_SIDE)
	var g0: Dictionary = near[0]
	for c in near:
		if float(c.cell) < float(g0.cell):
			g0 = c
	s = float(g0.cell) * ceil(s / float(g0.cell) - 0.001)
	lo = g0.wo + ((lo - g0.wo) / s).floor() * s
	var w := int(ceil((hi.x - lo.x) / s))
	var h := int(ceil((hi.y - lo.y) / s))
	var solid := PackedByteArray()
	solid.resize(w * h)
	for j in h:
		for i in w:
			var x := lo.x + (i + 0.5) * s
			var z := lo.y + (j + 0.5) * s
			solid[j * w + i] = 0 if open_at(near, x, z) and not (extra.is_valid() and extra.call(x, z)) else 1
	var cof := func(q: Vector3) -> Vector2i:
		return Vector2i(clampi(int((q.x - lo.x) / s), 0, w - 1), clampi(int((q.z - lo.y) / s), 0, h - 1))
	var seed := _nearest(solid, w, h, cof.call(anchor if anchor != Vector3.INF else from), PackedByteArray(), 2.5 / s)
	if seed.x < 0:
		seed = _nearest(solid, w, h, cof.call(from), PackedByteArray(), 4.0 / s)
	if seed.x < 0:
		return {}
	return {"w": w, "h": h, "s": s, "lo": lo, "comp": _flood(solid, w, h, seed)}

## Cells (Chebyshev) from each cell to the nearest cell off the floor.
static func _clearance(comp: PackedByteArray, w: int, h: int) -> PackedInt32Array:
	var d := PackedInt32Array()
	d.resize(w * h)
	var q: Array[int] = []
	for k in w * h:
		if comp[k] == 0:
			d[k] = 0
			q.append(k)
		else:
			d[k] = 1 << 20
	var head := 0
	while head < q.size():
		var c: int = q[head]
		head += 1
		var ci := c % w
		var cj := c / w
		for oj in range(-1, 2):
			for oi in range(-1, 2):
				var ni := ci + oi
				var nj := cj + oj
				if ni < 0 or nj < 0 or ni >= w or nj >= h:
					continue
				var n := nj * w + ni
				if d[n] > d[c] + 1:
					d[n] = d[c] + 1
					q.append(n)
	return d

## A shortcut keeps the clearance: no sample nearer a wall than `need` cells, or than its own ends already are.
static func _line_clear(dist: PackedInt32Array, w: int, h: int, lo: Vector2, s: float, a: Vector3, b: Vector3, need: int) -> bool:
	var at := func(p: Vector3) -> int:
		var i := clampi(int((p.x - lo.x) / s), 0, w - 1)
		var j := clampi(int((p.z - lo.y) / s), 0, h - 1)
		return dist[j * w + i]
	var lim := mini(need, mini(at.call(a), at.call(b)))
	var n := maxi(1, int(ceil(Vector2(b.x - a.x, b.z - a.z).length() / (s * 0.5))))
	for k in range(1, n):
		if at.call(a.lerp(b, float(k) / n)) < lim:
			return false
	return true

static func _centre(c: Vector2i, lo: Vector2, s: float) -> Vector3:
	return Vector3(lo.x + (c.x + 0.5) * s, 0, lo.y + (c.y + 0.5) * s)

static func _in(comp: PackedByteArray, w: int, h: int, lo: Vector2, s: float, p: Vector3) -> bool:
	var i := int(floor((p.x - lo.x) / s))
	var j := int(floor((p.z - lo.y) / s))
	return i >= 0 and j >= 0 and i < w and j < h and comp[j * w + i] == 1

## The nearest open cell to c (within r cells), inside `comp` when given.
static func _nearest(solid: PackedByteArray, w: int, h: int, c: Vector2i, comp: PackedByteArray, r: float) -> Vector2i:
	var best := Vector2i(-1, -1)
	var bd := INF
	var rr := int(ceil(minf(r, float(maxi(w, h)))))
	for ring in range(rr + 1):
		if float(ring) > bd:
			break
		var cells: Array[Vector2i] = []
		if ring == 0:
			cells.append(c)
		else:
			for i in range(c.x - ring, c.x + ring + 1):
				cells.append(Vector2i(i, c.y - ring))
				cells.append(Vector2i(i, c.y + ring))
			for j in range(c.y - ring + 1, c.y + ring):
				cells.append(Vector2i(c.x - ring, j))
				cells.append(Vector2i(c.x + ring, j))
		for q in cells:
			if q.x < 0 or q.y < 0 or q.x >= w or q.y >= h:
				continue
			var k := q.y * w + q.x
			if solid[k] == 1 or (not comp.is_empty() and comp[k] == 0):
				continue
			var d := Vector2(q.x - c.x, q.y - c.y).length()
			if d < bd and d <= r:
				bd = d
				best = q
	return best

static func _flood(solid: PackedByteArray, w: int, h: int, seed: Vector2i) -> PackedByteArray:
	var comp := PackedByteArray()
	comp.resize(w * h)
	var stack: Array[int] = [seed.y * w + seed.x]
	comp[stack[0]] = 1
	while not stack.is_empty():
		var c: int = stack.pop_back()
		var ci := c % w
		var cj := c / w
		for o in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]:
			var ni: int = ci + o.x
			var nj: int = cj + o.y
			if ni < 0 or nj < 0 or ni >= w or nj >= h:
				continue
			var n := nj * w + ni
			if comp[n] == 0 and solid[n] == 0:
				comp[n] = 1
				stack.append(n)
	return comp
