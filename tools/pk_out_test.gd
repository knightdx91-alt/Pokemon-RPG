extends SceneTree
## Sending your lead out and walking as it (game/scripts/pk_out.gd), in the Pokémon app:
##   xvfb-run -a -s "-screen 0 1400x900x24" ~/tools/godot --rendering-driver opengl3 --path game \
##     -s ../tools/pk_out_test.gd -- <report> [partner dex 133|25] [<shots dir>]
## Needs the assets in user://pk/v1 and the Let's Go models in user://models/v3/lge.
## Checks: ▲ sends the partner out (it hops off) and you walk as it with the trainer following; the camera follows it;
## Sea Skim / Ride / Sky Dash aren't offered; a talk prompt shows from its spot and talking brings it back; a ledge hop;
## a trainer that sees it comes for you and it comes back; a wild Pokémon it touches starts a battle and it comes back; a
## door from its spot takes you in; indoors it works too; a lead change while it's out brings it back first; another lead
## (the follower) goes out the same way and is the follower again after.

var out: FileAccess
var F: Node
var SV: Node
var frames := 0
var step := 0
var t := 0.0
var fails := 0
var note := {}
var shots := ""
var pdex := 133

func _initialize() -> void:
	var a := OS.get_cmdline_user_args()
	out = FileAccess.open(a[0] if a.size() > 0 else "/tmp/pk_out_test.txt", FileAccess.WRITE)
	if a.size() > 1:
		pdex = int(a[1])
	if a.size() > 2:
		shots = a[2]
		DirAccess.make_dir_recursive_absolute(shots)
	root.size = Vector2i(1280, 720)

func log_line(s: String) -> void:
	print(s)
	out.store_line(s)
	out.flush()

func say(ok: bool, what: String) -> void:
	if not ok:
		fails += 1
	log_line(("PASS  " if ok else "FAIL  ") + what)

func next() -> void:
	step += 1
	t = 0.0

func put(x: float, z: float, face: float) -> void:
	F.pos = Vector3(x, F.height_at(x, z), z)
	F.heading = face
	F._arrived = Vector3.INF
	F.cam_reset()
	F._place_camera(true)

func shot(name: String) -> void:
	if shots == "":
		return
	var img: Image = root.get_viewport().get_texture().get_image()
	if img != null:
		img.save_png("%s/%s_%d.png" % [shots, name, pdex])

func ribbon():
	for c in F.get_children():
		if c.get_script() != null and String(c.get_script().resource_path).ends_with("field_party_hud.gd"):
			return c
	return null

func load_field(st: Dictionary) -> void:
	var scr = load("res://scripts/pk_field.gd")
	scr.start = st
	if F != null:
		F.queue_free()
	F = load("res://scenes/pk_field.tscn").instantiate()
	root.add_child(F)
	current_scene = F
	t = 0.0

func hero() -> Vector3:
	return F.player.position

func _process(dt: float) -> bool:
	frames += 1
	t += dt
	if frames == 2:
		SV = root.get_node("Save")
		SV.new_game("Red", "boy", "Trace", pdex, false)
		var sj = JSON.parse_string(FileAccess.get_file_as_string(load("res://scripts/pk_assets.gd").dir() + "story.json"))
		var done := []
		for e in (sj.get("events", []) if typeof(sj) == TYPE_DICTIONARY else []):
			done.append("ev_" + String(e.id))
		SV.data["story_marks"] = done
		SV.data.party = [SV.make_pokemon(pdex, 12), SV.make_pokemon(1, 12), SV.make_pokemon(16, 12)]
		load("res://scripts/pk_assets.gd").offline = true
		load_field({"gender": "boy", "map": "world", "region": "world", "pos": [20.5, 0.0, 20.0], "heading": PI})
		return false
	if frames < 3:
		return false
	if current_scene != F and current_scene != null and current_scene.get_meta("scene_id", "") == "pk_field":
		F = current_scene
		t = 0.0
	if F == null or not is_instance_valid(F) or not F._ready_done:
		if t > 120.0:
			say(false, "the field never finished loading")
			return finish()
		return false
	if F._box != null and F._box.visible:
		F._next_page()
	match step:
		0:
			if t > 2.0:
				var rb = ribbon()
				var hp0: Vector3 = F.pos
				rb.send_out()
				note.hp0 = hp0
				next()
		1:
			if t > 0.8:
				var o = F.out
				say(o.active and o.partner and o.body != F.partner and o.body.visible and not F.partner.visible,
					"▲ sends the partner out: it hops off the trainer and its standing model takes over (active %s, partner %s)" % [o.active, o.partner])
				var d := Vector2(F.pos.x - note.hp0.x, F.pos.z - note.hp0.z).length()
				say(d > 0.5 and d < 2.0 and F.walkable(F.pos.x, F.pos.z), "it lands on open ground in front of you (%.2f m)" % d)
				var bd: float = Vector2(o.body.global_position.x - F.pos.x, o.body.global_position.z - F.pos.z).length()
				say(bd < 0.05, "the field's position is the Pokémon (%.2f m off)" % bd)
				var bh: float = o.body.call("visible_aabb").size.y * o.body.scale.x
				say(bh > 0.45 and o.body.global_position.y > F.pos.y - 0.3, "it stands on the ground at a good size (%.2f m tall)" % bh)
				Input.action_press("ui_right")
				next()
		2:
			if OS.get_environment("NOSEE") != "":
				for m in F._tree_mats:
					m.set_shader_parameter("see_r", 0.0)
			if OS.get_environment("DUMP") != "" and t > 1.0 and not note.has("dump"):
				note.dump = true
				var c0: Vector3 = F.pos
				for mi in F.find_children("*", "MeshInstance3D", true, false):
					var m3 := mi as MeshInstance3D
					if m3.mesh == null or not m3.is_visible_in_tree():
						continue
					var bb: AABB = m3.global_transform * m3.get_aabb()
					if bb.grow(0.2).has_point(Vector3(c0.x, bb.get_center().y, c0.z + 1.0)) and bb.size.length() < 30.0:
						var names := []
						for si in m3.mesh.get_surface_count():
							var sm = m3.get_active_material(si)
							names.append("%s mode %s" % [m3.mesh.surface_get_name(si), str(sm.get_shader_parameter("mode")) if sm is ShaderMaterial else "-"])
						log_line("  MESH %s %s %s" % [m3.get_path(), str(bb), str(names)])
			if t > 1.1 and not note.has("s2"):
				note.s2 = true
				shot("out_walk_side")
			if t > 1.5 and not note.has("dc2") and OS.get_environment("DBG") != "":
				var dc := Camera3D.new()
				root.add_child(dc)
				var bq: Vector3 = F.pos
				dc.global_position = bq + Vector3(0, 0.8, 2.2)
				dc.look_at(bq + Vector3(0, 0.3, 0))
				dc.current = true
				note.dc2 = dc
			if t > 1.8:
				if note.has("dc2"):
					shot("dbg_partner")

					note.dc2.queue_free()
					F.cam.current = true
				Input.action_release("ui_right")
				var gap := Vector2(hero().x - F.pos.x, hero().z - F.pos.z).length()
				say(gap > 0.6 and gap < 2.2, "the trainer follows behind on its trail (%.2f m behind)" % gap)
				say(F._state in ["walk", "run"], "the trainer walks after it (%s)" % F._state)
				say(String(F.out.body.get("motion")) in ["field_02", "field_03"], "it walks on its Let's Go field motions (%s)" % str(F.out.body.get("motion")))
				var cp: Vector3 = F.cam_point()
				say(Vector2(cp.x - F.pos.x, cp.z - F.pos.z).length() < 0.8 and cp.y - F.pos.y < 1.4, "the camera follows the Pokémon, at its height (%.2f m off, %.2f up)" % [Vector2(cp.x - F.pos.x, cp.z - F.pos.z).length(), cp.y - F.pos.y])
				Input.action_press("ui_up")
				next()
		3:
			if t > 0.9 and not note.has("s3"):
				note.s3 = true
				shot("out_walk_away")
			if t > 1.4:
				Input.action_release("ui_up")
				F._mount_guides()
				var tc = root.get_node("TouchControls")
				say(not tc.has_chip("ride") and not tc.has_chip("sky"), "Ride / Sky Dash aren't offered while it's out")
				next()
		4:
			if t > 1.2:
				shot("out_standing")
				both_in_view("outdoors, standing")
				# a person: stand the Pokémon in front of them and look for the Talk prompt
				var who = null
				for n in F.people:
					if not n.data.has("trainer") and String(n.data.get("role", "")) != "follower" and n.node.visible:
						var q0: Vector3 = n.node.position
						if F.walkable(q0.x, q0.z + 2.4) and F.walkable(q0.x, q0.z + 1.0) and Vector2(q0.x - F.pos.x, q0.z - F.pos.z).length() < 60.0:
							who = n
							break
				if who == null:
					say(false, "a person to talk to near Pallet")
					step = 10
					return false
				note.who = who
				F.out.back(true)
				var q: Vector3 = who.node.position
				put(q.x, q.z + 2.6, PI)
				next()
		5:
			if t > 0.5 and not note.has("sent5"):
				note.sent5 = true
				ribbon().send_out()
			if t > 1.2:
				var q: Vector3 = note.who.node.position
				F.pos = Vector3(q.x, F.height_at(q.x, q.z + 1.0), q.z + 1.0)
				F.heading = PI
				next()
		6:
			if t > 0.6:
				say(F.out.active and F._ah_slot == "talk", "the Talk prompt shows from the Pokémon's spot (slot %s)" % F._ah_slot)
				var pk: Vector3 = F.pos
				F._talk(note.who)
				say(not F.out.active, "talking brings it back")
				say(Vector2(F.pos.x - hero().x, F.pos.z - hero().z).length() < 0.05 and F.pos.distance_to(pk) > 0.4,
					"you talk from where the trainer stands")
				next()
		7:
			if t > 1.0 and not F._busy:
				say(F.partner.get_parent() is BoneAttachment3D and F.partner.visible, "the partner is back on the trainer")
				# a ledge: Route 1, x 23.5, hop south from z -32.4
				put(23.5, -34.9, 0.0)
				next()
		8:
			if F.battle != null and not note.has("sent8"):
				F.battle._end("ran")        # a Route 1 Pokémon walked into you
				t = 0.0
				return false
			if t > 2.0 and not note.has("sent8") and not F._busy:
				note.sent8 = true
				log_line("  (send-out now: '%s')" % F.out.why_not())
				ribbon().send_out()
				note.y0 = F.pos.y
				Input.action_press("ui_down")
			if note.has("sent8") and t > 4.1:
				Input.action_release("ui_down")
				say(F.out.active and F.pos.z > -31.3 and F.pos.y < float(note.y0) - 0.3, "it hops down a ledge (z %.2f, y %.2f -> %.2f)" % [F.pos.z, note.y0, F.pos.y])
				say(Vector2(hero().x - F.pos.x, hero().z - F.pos.z).length() < 2.5, "the trainer comes along (%.2f m)" % Vector2(hero().x - F.pos.x, hero().z - F.pos.z).length())
				if F.battle != null:
					F.battle._end("ran")
				next()
		9:
			if t > 1.0:
				# a trainer: walk the Pokémon into a Route 1 trainer's sight
				F.out_back(true)
				var tr = null
				for n in F.people:
					var p: Dictionary = n.data
					if p.has("trainer") and not n.fought and float(p.trainer.get("sight", 0.0)) > 0.0 and n.node.visible:
						tr = n
						break
				if tr == null:
					say(false, "a trainer with sight near Route 1")
					step = 10
					return false
				note.tr = tr
				var q: Vector3 = tr.node.position
				var fv := Vector3(sin(tr.node.rotation.y), 0, cos(tr.node.rotation.y))
				var s := float(tr.data.trainer.get("sight", 3.0))
				var at := q + fv * (s + 2.6)
				put(at.x, at.z, atan2(-fv.x, -fv.z))
				note.trq = q
				next()
		10:
			if note.has("tr") and not note.has("sent10"):
				if t > 0.5:
					note.sent10 = true
					ribbon().send_out()
				return false
			if note.has("tr") and t < 4.0 and F.out.active:
				var q: Vector3 = note.trq
				var to := Vector3(q.x - F.pos.x, 0, q.z - F.pos.z)
				if to.length() > 1.5:
					F.pos += to.normalized() * dt * 1.5
					F.heading = atan2(to.x, to.z)
				return false
			if note.has("tr"):
				say(not F.out.active and not F._watching.is_empty() or F.battle != null or F._busy,
					"a trainer that sees your Pokémon comes for you, and it comes back (watching %s)" % str(not F._watching.is_empty()))
			next()
		11:
			if F.battle != null:
				F.battle._end("ran")
			if F._box != null and F._box.visible:
				return false
			if t > 3.0 and not F._busy and F.battle == null:
				note.tr_done = true
				put(20.5, -16.0, PI)          # Route 1's grass
				next()
		12:
			if t > 0.5 and not note.has("sent12"):
				note.sent12 = true
				ribbon().send_out()
			if F._wild.size() > 0 and F.out.active and t > 1.2:
				var w: Dictionary = F._wild[0]
				var q: Vector3 = w.node.position
				F.pos = Vector3(q.x, F.height_at(q.x, q.z + 0.2), q.z + 0.2)
				F.heading = PI
				F._wild_meet(w)
				say(F.battle != null and not F.out.active, "a wild Pokémon it walks into starts a battle, and it comes back")
				next()
			elif t > 40.0:
				say(false, "wild Pokémon appear in Route 1's grass")
				next()
		13:
			if t > 2.0:
				if F.battle != null:
					F.battle._end("ran")
				next()
		14:
			if t > 2.0 and F.battle == null:
				# a lead change while it's out: it comes back, then the next one leads
				ribbon().send_out()
				note.l14 = true
				next()
		15:
			if t > 0.8:
				var was: bool = F.out.active
				ribbon().step(1)
				say(was and not F.out.active and int(SV.data.party[0].dex) == 1, "◀ / ▶ change the lead; it comes back first (lead %d)" % int(SV.data.party[0].dex))
				var spot := Vector3(20.5, 0, 20.0)
				for z in range(8, 22):
					for x in range(14, 28):
						var ok := true
						for k in 9:
							for dz in [-1.0, 0.0, 1.0]:
								if not F.walkable(x + k * 0.5, z + dz):
									ok = false
						if ok:
							spot = Vector3(x, 0, z)
							break
					if spot.x != 20.5:
						break
				log_line("  (open street for the follower: %s)" % str(spot))
				put(spot.x, spot.z, PI / 2)
				next()
		16:
			# another lead (the follower) goes out the same way
			if t > 3.0 and F.follower.pm != null and not note.has("sent16"):
				note.sent16 = true
				note.fpm = F.follower.pm
				ribbon().send_out()
				say(F.out.active and not F.out.partner and F.out.body == F.follower.pm, "another lead goes out: you walk as the follower (Bulbasaur)")
				Input.action_press("ui_right")
			if note.has("sent16") and t > 3.7 and not note.has("dc") and OS.get_environment("DBG") != "":
				var dc := Camera3D.new()
				root.add_child(dc)
				var bq: Vector3 = F.follower.pm.global_position
				dc.global_position = bq + Vector3(0, 1.5, 3.0)
				dc.look_at(bq + Vector3(0, 0.3, 0))
				dc.current = true
				note.dc = dc
			if note.has("sent16") and t > 4.0:
				if note.has("dc"):
					shot("dbg_follower")
					note.dc.queue_free()
					F.cam.current = true
				shot("out_follower")
				var bp: Node3D = F.follower.pm
				log_line("  (body visible %s in tree %s scale %s at %s pos %s screen %s)" % [bp.visible, bp.is_visible_in_tree(), str(bp.scale), str(bp.global_position), str(F.pos), str(F.cam.unproject_position(bp.global_position + Vector3(0, 0.3, 0)))])
				Input.action_release("ui_right")
				var gap := Vector2(hero().x - F.pos.x, hero().z - F.pos.z).length()
				say(gap > 0.6 and gap < 2.2 and F.follower.pm.global_position.distance_to(F.pos) < 0.6, "the trainer follows it (%.2f m)" % gap)
				ribbon().send_out()
				say(not F.out.active and F.follower.pm == note.fpm, "▲ again: it's the follower again")
				next()
			elif t > 30.0:
				say(false, "the follower loaded")
				next()
		17:
			if t > 1.5:
				var pm: Node3D = F.follower.pm
				say(pm != null and Vector2(pm.position.x - F.pos.x, pm.position.z - F.pos.z).length() < 4.0, "it walks behind you again")
				for i in SV.data.party.size():
					if int(SV.data.party[i].dex) == pdex:
						ribbon().lead(i)              # the partner leads again
						break
				# a door from the Pokémon's spot: the nearest town door
				var best = null
				var bd := 1e9
				for d in F._doors():
					if String(d.get("dest", "")) == "" or not F.rooms().has(String(d.dest)) or bool(d.get("side", false)):
						continue
					var dp := Vector3(d.pos[0], 0, d.pos[2])
					if not F.walkable(dp.x, dp.z + 1.0) or not F.walkable(dp.x, dp.z + 1.6) or not F.walkable(dp.x, dp.z + 2.2):
						continue
					var dd := Vector2(dp.x - F.pos.x, dp.z - F.pos.z).length()
					if dd < bd:
						bd = dd
						best = d
				if best == null:
					say(false, "a town door")
					return finish()
				note.door = best
				put(float(best.pos[0]), float(best.pos[2]) + 1.0, 0.0)     # by the door, facing away: it goes out south
				next()
		18:
			if t > 2.0 and not note.has("sent18"):
				note.sent18 = true
				log_line("  (send-out now: '%s', at %s)" % [F.out.why_not(), str(F.pos)])
				ribbon().send_out()
				Input.action_press("ui_up")
			if note.has("sent18") and (F.key != "world" or t > 6.0):
				Input.action_release("ui_up")
				if F.key == "world":
					log_line("  (at %s, door %s, trainer %s)" % [str(F.pos), str(note.door.pos), str(hero())])
					shot("door_fail")
				say(F.key == String(note.door.dest), "walking it into a door takes you in (%s)" % F.key)
				next()
		19:
			if t > 2.5:
				say(not F.out.active, "it's back with you inside")
				log_line("  (send-out now: '%s')" % F.out.why_not())
				ribbon().send_out()
				Input.action_press("ui_up")         # into the room (south is the way out)
				next()
		20:
			if t > 1.0:
				Input.action_release("ui_up")
				if not F.out.active:
					log_line("  (busy %s fading %s covered %s events %s battle %s riding '%s' why '%s')" % [F._busy, F._fading, root.get_node("TouchControls").covered(), F.events.running, F.battle != null, F.riding, F.out.why_not()])
				say(F.out.active, "it goes out indoors too")
				Input.action_press("ui_left")
				note.bad = 0
				next()
		21:
			if F.out.active and not F.walkable(F.pos.x, F.pos.z):
				note.bad = int(note.bad) + 1
			if t > 0.7 and not note.has("s21"):
				note.s21 = true
				shot("out_indoors")
			if t > 1.15 and not note.has("s21b"):
				note.s21b = true
				Input.action_release("ui_left")
			if t > 2.6 and not note.has("s21c"):
				note.s21c = true
				shot("out_indoors_standing")
				both_in_view("indoors, standing")
				var ns := true
				for mi in F.out.body.find_children("*", "MeshInstance3D", true, false):
					for si in (mi as MeshInstance3D).mesh.get_surface_count():
						var sm = (mi as MeshInstance3D).get_active_material(si)
						if sm is ShaderMaterial and not bool(sm.get_shader_parameter("no_shadow")):
							ns = false
				say(ns, "indoors, no shadow lands on the Pokémon you walk as (it stays solid)")
			if t > 2.8:
				say(int(note.bad) == 0, "indoors it stays on the floor")
				var gap := Vector2(hero().x - F.pos.x, hero().z - F.pos.z).length()
				say(gap < 2.5, "the trainer follows indoors (%.2f m)" % gap)
				F._open_menu()
				say(not F.out.active, "opening the menu brings it back")
				next()
		22:
			if t > 1.0:
				return finish()
	return false

## The Pokémon and the trainer both inside the picture (feet to head, 3 % margin) and the Pokémon a fair size.
func both_in_view(where: String) -> void:
	var vs: Vector2 = root.get_visible_rect().size
	var box := Rect2(vs * 0.03, vs * 0.94)
	var pts := [F.pos + Vector3(0, 0.05, 0), F.pos + Vector3(0, F.out.body_h, 0), hero() + Vector3(0, 0.05, 0), hero() + Vector3(0, 1.6, 0)]
	var ok := true
	for q in pts:
		if F.cam.is_position_behind(q) or not box.has_point(F.cam.unproject_position(q)):
			ok = false
	var tall: float = absf(F.cam.unproject_position(pts[1]).y - F.cam.unproject_position(pts[0]).y) / vs.y
	say(ok and tall > 0.06, "%s: the Pokémon and the trainer are both in the picture (Pokémon %.0f %% of the screen's height)" % [where, tall * 100.0])

func finish() -> bool:
	for a in ["ui_left", "ui_right", "ui_up", "ui_down"]:
		Input.action_release(a)
	log_line("%d failed" % fails)
	quit()
	return true
