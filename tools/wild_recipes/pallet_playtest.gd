extends SceneTree
## Scripted play test of Pallet Town + Pallet Coast (not a render): each check drives the real game code and writes
## PASS / FAIL lines.   godot --headless --path game -s tools/wild_recipes/pallet_playtest.gd -- <report file>
## Needs the models and tiles in the game's cache (no downloads in a headless test container).
var w: Node
var out: FileAccess
var started := false
var fails := 0
var SV: Node            # the Save autoload (autoload names don't resolve in a SceneTree script)

func _physics_process(_d):
	if not started:
		started = true
		_run()
	return false

func say(ok: bool, what: String) -> void:
	if not ok:
		fails += 1
	out.store_line(("PASS  " if ok else "FAIL  ") + what)
	out.flush()

func frames(n: int) -> void:
	for i in n:
		await physics_frame

func close_box() -> void:           # read whatever the speech box shows to its end
	for i in 400:
		await physics_frame
		if w._box and w._box.visible:
			w._next_page()
		elif not w._busy:
			return

func stand(x: float, z: float) -> void:
	w.pos = Vector3(x, w.height_at(x, z), z)

func _run() -> void:
	out = FileAccess.open(OS.get_cmdline_user_args()[0], FileAccess.WRITE)
	SV = root.get_node("Save")
	DayClock.force_hour = 14.0
	w = load("res://scenes/sv_world.tscn").instantiate()
	root.add_child(w)
	for i in 3000:
		await physics_frame
		if w._built and w.life != null:
			break
	await frames(300)
	say(w._built, "the world scene builds")
	if (SV.data.get("party", []) as Array).is_empty():
		SV.data["party"] = [BattleRules.wild_mon(25, 30)]
	for k in SV.data.get("flags", {}).keys():          # a clean day: an earlier run's berries and items don't count
		if String(k).begins_with("zone_pallet_coast_") or String(k).begins_with("item_zone_pallet_coast_") or String(k).begins_with("strong_"):
			SV.data.flags.erase(k)
	var L: TownLife = w.life
	var Z: Dictionary = w.L.wild_zones["pallet_coast"]

	# --- the jetty: walk it with the player's own movement test
	var foot: Vector3 = L.anchor("town001", "jetty_foot")[0]
	var end_: Vector3 = L.anchor("town001", "jetty_end")[0]
	var p := foot
	var ok := true
	for i in 200:
		var nz := p + Vector3(0, 0, 0.1)
		if nz.z > end_.z - 1.0:       # the fisherman stands on the last metre
			break
		if not w._free(Vector3(end_.x, 0, nz.z)):
			ok = false
			break
		p = Vector3(end_.x, 0, nz.z)
	say(ok and p.z > end_.z - 1.2, "the jetty can be walked to the fisherman at its end (reached z %.1f of %.1f)" % [p.z, end_.z])
	say(absf(w.height_at(end_.x, end_.z) - 0.62) < 0.05, "standing on the jetty you are on its deck (y %.2f)" % w.height_at(end_.x, end_.z))

	# --- people: head turn and yielding
	var st = null
	for s in L._people:
		if not s.away and s.arrived and s.get("skel") != null and s.n.node.visible:
			st = s
			break
	if st == null:
		say(false, "no townsperson at a place to test head turning")
	else:
		var np: Vector3 = st.n.node.position
		var side := Vector3(cos(st.n.node.rotation.y), 0, -sin(st.n.node.rotation.y))       # to their side
		var front := Vector3(sin(st.n.node.rotation.y), 0, cos(st.n.node.rotation.y))
		var q := np + front * 1.6 + side * 1.2
		stand(q.x, q.z)
		await frames(90)
		say(absf(float(st.look)) > 0.15, "a townsperson turns their head to you (%.0f degrees)" % rad_to_deg(float(st.look)))
	var mover = null
	for s in L._people:
		if not s.away and s.n.node.visible:
			mover = s
			break
	if mover != null:
		var from: Vector3 = mover.n.node.position
		var goal: Vector3 = L.anchor("town001", "well")[0]
		if from.distance_to(goal) < 6.0:
			goal = L.anchor("town001", "board")[0]
		mover.goal = goal
		mover.path = L.path("town001", from, goal)
		mover.arrived = false
		var block: Vector3 = mover.path[mini(3, mover.path.size() - 1)]
		stand(block.x, block.z)
		var closest := 99.0
		for i in 900:
			await physics_frame
			closest = minf(closest, Vector2(mover.n.node.position.x - w.pos.x, mover.n.node.position.z - w.pos.z).length())
			if mover.arrived:
				break
		say(mover.arrived and closest > 0.55, "a townsperson walks round you instead of pushing (arrived %s, closest %.2f m)" % [mover.arrived, closest])

	# --- the zone: banner
	stand(-470.0, 350.0)
	await frames(60)
	stand(-580.0, 400.0)
	await frames(80)
	say(w._zone_now == "pallet_coast" and w._banner != null and w._banner.text == "Pallet Coast", "the Pallet Coast banner shows on the way in")

	# --- berry tree
	var b: Dictionary = Z.berries[0]
	stand(float(b.pos[0]) + 1.3, float(b.pos[2]))
	await frames(60)
	say(w._ah_slot == "find", "a berry tree offers the Pick prompt")
	var before := int(SV.data.get("bag", {}).get(str(int(b.item)), 0))
	w._pick_berry(b)
	await close_box()
	var after := int(SV.data.get("bag", {}).get(str(int(b.item)), 0))
	say(after == before + int(b.n), "picking gives %d %s (bag %d -> %d)" % [int(b.n), b.name, before, after])
	await frames(60)
	say(w._ah_slot != "find", "the same tree doesn't offer again today")

	# --- camp
	var party: Array = SV.data.party
	party[0]["hp"] = 1
	stand(float(Z.camp.pos[0]) + 1.5, float(Z.camp.pos[2]) + 1.0)
	await frames(60)
	say(w._ah_slot == "find", "the camp offers the Rest prompt")
	w._camp_rest()
	await close_box()
	say(int(party[0].hp) == int(SV.stats(party[0]).hp), "resting heals the party (HP %d)" % int(party[0].hp))

	# --- item balls
	var got := 0
	var zone_items := 0
	for it in w._items:
		if not String(it.e.id).begins_with("zone_pallet_coast_"):
			continue
		zone_items += 1
		SV.data.get("flags", {}).erase("item_" + String(it.e.id))
		stand(float(it.e.pos[0]) + 0.9, float(it.e.pos[2]))
		await frames(50)
		if w._item_near != null and w._item_near.e.id == it.e.id:
			w._pick_up()
			await close_box()
			if SV.data.get("flags", {}).has("item_" + String(it.e.id)):
				got += 1
	say(zone_items == 6 and got == zone_items, "item balls picked up: %d of %d" % [got, zone_items])

	# --- wild Pokémon: zone spawners, skittish, aggressive
	var seen := {}
	var skittish_ok := false
	var aggressive_ok := false
	var battle_ok := false
	for sp in Z.spawners:
		if skittish_ok and aggressive_ok:
			break
		stand(float(sp.x) + 16.0, float(sp.z))
		for i in 420:
			await physics_frame
			for ww in w._wild:
				seen[String(ww.sp.get("name", ""))] = String(ww.sp.get("behave", ""))
			var tgt = null
			for ww in w._wild:
				var bh := String(ww.sp.get("behave", ""))
				if float(ww.grow) >= 1.0 and ((bh == "skittish" and not skittish_ok) or (bh == "aggressive" and not aggressive_ok)):
					tgt = ww
					break
			if tgt == null or w.battle != null:
				continue
			var bh := String(tgt.sp.behave)
			var tp: Vector3 = tgt.node.position
			if bh == "skittish":
				stand(tp.x + 5.0, tp.z)
				var d0 := 5.0
				await frames(70)
				if not is_instance_valid(tgt.node):
					break
				var d1 := Vector2(tgt.node.position.x - w.pos.x, tgt.node.position.z - w.pos.z).length()
				skittish_ok = d1 > d0 + 1.0
				out.store_line("      skittish %s: 5.0 m -> %.1f m" % [tgt.sp.name, d1])
			else:
				stand(tp.x + 8.0, tp.z)
				for k in 360:
					await physics_frame
					if w.battle != null:
						break
				aggressive_ok = w.battle != null
				out.store_line("      aggressive %s: battle started %s" % [tgt.sp.name, aggressive_ok])
				if w.battle != null:
					await frames(240)
					battle_ok = w.battle != null and is_instance_valid(w.battle)
					w.battle._end("ran")
					await frames(120)
					await close_box()
			break
	say(not seen.is_empty(), "zone spawners put Pokémon out: %s" % str(seen))
	say(skittish_ok, "a skittish Pokémon bolts when you come near")
	say(aggressive_ok, "an aggressive Pokémon comes for you and a battle starts")
	say(battle_ok, "that battle runs for 4 seconds without stopping")

	# --- the strong one
	var S: Dictionary = Z.strong
	stand(float(S.path[0][0]) + 30.0, float(S.path[0][1]))
	var e = null
	for i in 900:
		await physics_frame
		if w._strong.has("pallet_coast") and not w._strong["pallet_coast"].w.is_empty():
			e = w._strong["pallet_coast"]
			break
	say(e != null, "the strong Pokémon appears on its patrol")
	if e != null:
		var a: Vector3 = e.w.node.position
		await frames(240)
		var moved: float = a.distance_to(e.w.node.position)
		say(moved > 3.0, "it walks its patrol (%.1f m in 4 s)" % moved)
		var kp: Vector3 = e.w.node.position
		stand(kp.x + 0.5, kp.z)
		for k in 120:
			await physics_frame
			if w.battle != null:
				break
		var lv := -1
		if w.battle != null:
			for k in 600:
				await physics_frame
				if w.battle != null and not (w.battle.foe as Dictionary).is_empty():
					break
			lv = int((w.battle.foe.get("mon", {}) as Dictionary).get("level", -1)) if w.battle != null else -1
			out.store_line("      foe: %s" % str((w.battle.foe as Dictionary).keys().slice(0, 8)) if w.battle != null else "      no battle")
		say(w.battle != null, "walking into it starts a battle (foe level %d, expected %d)" % [lv, int(S.lv)])
		if w.battle != null:
			w.battle._end("ran")
			await frames(120)
	out.store_line("%d failed" % fails)
	out.close()
	quit()
