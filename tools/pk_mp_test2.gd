extends SceneTree
## Multiplayer part (b), interactions, with two clients on one server (tools/pokemon/multiplayer.md): A walks up to B and
## Talk opens the player menu; A asks B to trade, then to team up; B accepts both (a tap); B chats once they're a team.
## Same commands as pk_mp_test.gd with pk_mp_test2.gd.
##   server:  cd server/pokemon-mp && npx wrangler dev --port 8787 --ip 127.0.0.1
##   B (headless, walks in front of A):  PK_NET_PID=test-b xvfb-run -a ~/tools/godot --headless --path game -s ../tools/pk_mp_test.gd -- b <report> [url]
##   A (renders, checks, takes the picture):  PK_NET_PID=test-a xvfb-run -a -s "-screen 0 1400x900x24" ~/tools/godot
##       --rendering-driver vulkan --rendering-method mobile --path game --resolution 1280x720 -s ../tools/pk_mp_test.gd -- a <report> [url] [shot.png]
## A is a boy with Pikachu on his shoulder; B a girl with Eevee on her head and Squirtle following.

var role := "a"
var out: FileAccess
var F
var n := 0
var t := 0.0
var fails := 0
var t_join := -1.0
var done := false
var shot := ""
var base := Vector3.ZERO
var fwd := Vector3.ZERO

func say(ok: bool, what: String) -> void:
	if not ok:
		fails += 1
	var s := ("PASS  " if ok else "FAIL  ") + what
	print(s)
	out.store_line(s)
	out.flush()

func _initialize() -> void:
	var a := OS.get_cmdline_user_args()
	role = a[0]
	out = FileAccess.open(a[1], FileAccess.WRITE)
	if a.size() > 2:
		load("res://scripts/pk_net.gd").url_override = a[2]
	shot = a[3] if a.size() > 3 else ""

func _process(dt: float) -> bool:
	n += 1
	t += dt
	if n == 2:
		var SV = root.get_node("Save")
		Input.emulate_mouse_from_touch = false
		if role == "a":
			SV.new_game("Ash", "boy", "Trace", 25, false)
		else:
			SV.new_game("Misty", "girl", "Trace", 133, false)
			(SV.data.party as Array).push_front(SV.make_pokemon(7, 8, false))   # Squirtle leads (follows), Eevee rides
		var sj = JSON.parse_string(FileAccess.get_file_as_string(load("res://scripts/pk_assets.gd").dir() + "story.json"))
		var marks := []
		for e in (sj.get("events", []) if typeof(sj) == TYPE_DICTIONARY else []):
			marks.append("ev_" + String(e.id))
		SV.data["story_marks"] = marks
		load("res://scripts/pk_assets.gd").offline = true
		load("res://scripts/pk_net.gd").mode = "open"
		var scr = load("res://scripts/pk_field.gd")
		scr.region = "world"
		scr.start = {"gender": "boy" if role == "a" else "girl"}      # both at the world's spawn (Pallet)
		F = load("res://scenes/pk_field.tscn").instantiate()
		root.add_child(F)
		current_scene = F
		return false
	if F == null or not F._ready_done:
		return t > 120.0 and _end(false, "the field loaded")
	if base == Vector3.ZERO:
		base = F.pos
	var r = F.remote
	if r == null:
		return t > 60.0 and _end(false, "online started")
	if role == "b":
		if not r.has_meta("auto"):
			r.set_meta("auto", true)
			F.net.request.connect(func(d): F.net.answer(String(d.rid), true))     # B taps Accept
		if r.team_with != "" and not done:
			done = true
			F.net.say("Hi! Want to explore Viridian Forest?")
			say(true, "B joined the team and chatted")
		return t > 150.0 and _end(true, "")
	if t_join < 0.0 and r.players.size() > 0:
		t_join = t
		var id0: String = r.players.keys()[0]
		r.paired.connect(func(d): got.append(String(d.kind)))
		F.net.chat.connect(func(d): if String(d.id) == id0: chat_text = String(d.text))
	if t_join < 0.0:
		return t > 140.0 and _end(false, "A saw B")
	var id: String = r.players.keys()[0] if r.players.size() > 0 else ""
	if id == "":
		return _end(false, "B is still here")
	var pl: Dictionary = r.players[id]
	var bp: Vector3 = (pl.node as Node3D).position
	var bh: float = (pl.node as Node3D).rotation.y
	F.pos = bp - Vector3(cos(bh), 0, -sin(bh)) * 1.2
	F.pos.y = F.height_at(F.pos.x, F.pos.z)
	F.heading = atan2(bp.x - F.pos.x, bp.z - F.pos.z)
	F.player.position = F.pos
	F.player.rotation.y = F.heading
	var dt_j := t - t_join
	if stage == 0 and dt_j > 3.0:
		stage = 1
		F._people_tick(0.0)
		say(F._ah_slot == "talk", "walking up to B shows the Talk prompt")
		F._talk(pl.person)
		stage = 2
	elif stage == 2 and dt_j > 5.0:
		var menu_up: bool = root.find_children("*", "ZaMenu", true, false).size() > 0
		say(menu_up, "Talk opens the player menu (Battle / Trade / Team up / Block)")
		for mm in root.find_children("*", "ZaMenu", true, false):
			mm.picked = 1
			mm.queue_free()
			mm.closed.emit()
		stage = 3
	elif stage == 3 and got.has("trade"):
		say(true, "B accepted the trade request: both are paired for a trade")
		r._ask(id, "team", "Asked to team up")
		stage = 4
	elif stage == 4 and r.team_with == id:
		say(String((pl.tag as Label3D).text).begins_with("★"), "the team-mate's tag gets a star (%s)" % (pl.tag as Label3D).text)
		stage = 5
	elif stage == 5 and chat_text != "":
		say(chat_text.begins_with("Hi!"), "B's chat arrives ('%s')" % chat_text)
		var bubble = (pl.node as Node3D).get_meta("bubble", null)
		say(bubble != null and is_instance_valid(bubble), "...as a bubble over B")
		stage = 6
		t_shot = t
	elif stage == 6 and t - t_shot > 0.5:
		if shot != "":
			root.get_viewport().get_texture().get_image().save_png(shot)
		return _end(fails == 0, "")
	return t > 160.0 and _end(false, "finished (stage %d)" % stage)

var stage := 0
var got: Array = []
var chat_text := ""
var t_shot := 0.0

func _end(ok: bool, what: String) -> bool:
	if what != "":
		say(ok, what)
	out.store_line("%d failed" % fails)
	out.flush()
	return true
