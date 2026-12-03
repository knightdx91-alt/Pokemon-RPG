extends Node3D
## The New Game intro in Scarlet's style (owner, 1 Dec 2026: "Oak in Pallet"): Professor Oak in his lab (Let's Go
## Eevee's Oak's lab, the researcher model), one screen, Scarlet's speech box and choice buttons. The steps are Rowan's
## intro (rowan_intro.gd: the welcome, ADVENTURE INFO, the world, the partner questionnaire and its three suggestions,
## boy / girl, your name, your rival's name, the send-off) with the words rewritten for Oak; the rival is Oak's grandson or granddaughter (you pick).
## Ends in your house in Pallet Town (sv_pallet.gd start = {"inside": "player"}).

const T := {
	"hello": "Hello there! It's so very nice to meet you!\rWelcome to the world of Pokémon!",
	"oak": "My name is Oak. People affectionately refer to me as the Pokémon Professor.\rBefore we go any further... is this your first adventure? If you'd like some advice, I'm happy to give it.",
	"anything": "Would you like to know about anything else?",
	"world": "This world is inhabited far and wide by creatures called Pokémon.",
	"alongside": "We humans live alongside Pokémon as friends.\rAt times we play together, and at other times we work together.\rSome people use their Pokémon to battle and grow closer to them.\rAnd me? I study Pokémon as a profession, so we may learn more about them.",
	"yourself": "Now, why don't you tell me a little bit about yourself?",
	"quiz1": "My lab matches every new Trainer with a suitable partner.\rI'll ask you a few questions. Answer as honestly as you can. There are no wrong answers.",
	"quiz_done": "Thank you. That will do nicely.",
	"suggest": "Your answers suggest these three. Swipe or tap the arrows to meet each one, then choose, if you please.",
	"confirm": "{S}, then? Is that your choice?",
	"chosen": "It seems your {S} has chosen you as well!\rPokémon keep faith with people. I've never known one to break it.",
	"more": "Now, a little more about you.",
	"gender": "Are you a boy? Or are you a girl?",
	"boy": "All right, so you're a boy?",
	"girl": "All right, so you're a girl?",
	"name_ask": "Tell me, what is your name?",
	"name_confirm": "Your name is {P}?",
	"so_youre": "Right! So your name is {P}!\rA fine name that is!\rNow... my grandchild has been your rival since you were both babies.",
	"rival_kind": "Remind an old man... is your rival my grandson, or my granddaughter?",
	"rival_ask": "...Erm, what was {their} name again?",
	"rival_confirm": "{R}, is it? That's right! I remember now!",
	"end": "{P}! Your very own Pokémon legend is about to unfold!\rOn your journey you will meet countless Pokémon and people.\rI'm sure that along the way you'll discover many things... perhaps even something about yourself.\rGet some rest tonight. A world of dreams and adventures with Pokémon awaits!",
	"offline": "Hm... My lab's records can't be reached just now. Please check your connection.",
}
const INFO := [
	"You are about to enter a world where you will set out on a grand adventure of your very own.",
	"Speak to people and check things wherever you go, be it in towns, on roads or in caves. Gather information and hints from every possible source.",
	"New paths will open to you when you help people in need, overcome challenges and solve mysteries.",
	"At times you will be challenged by others to a battle. At other times, wild creatures may stand in your way. By overcoming such hurdles, you will gain great power.",
	"However, your adventure is not solely about becoming powerful.",
	"On your travels, we hope you will meet countless people and, through them, grow as a person. This is the most important objective of this adventure.",
]
const RIVAL_NAMES := {"boy": ["Blue", "Gary", "Trace"], "girl": ["Daisy", "Green", "Leaf"]}
const OAK := "npc_oak3"
const LAB := "t1_i006_2"            # Legends Z-A's lab room (Let's Go's art is never shown)
## Open floor in the middle of the lab (floor probe: clear from x -6 to 6, z -0.5 to 4.4); Oak, the three Pokémon and the
## boy / girl stand here, the camera up to 4.2 m south of it, in front of the entrance desk (at -5, 1.4 the camera sat
## inside the window blinds of the south wall).
const SPOT := Vector3(0.4, 0.0, 0.3)

var R: SvRoot
var _box: PanelContainer
var _who: Label
var _text: Label
var _arrow: Label
var _choices: VBoxContainer
var _fade: ColorRect
var _status: Label
var cam: Camera3D
var _oak: Node3D
var _tapped := false
var _typing := false
var _chosen := -1
var _gender := "boy"
var _name := ""
var _rival := ""
var _rival_gender := "boy"
var _partner := 0
var _face: PanelContainer
var _face_img: TextureRect
var _face_ask := 0
var _shiny := false
var _shown: Array = []      # 3D models put up for a choice
var _done := false

func _ready() -> void:
	TouchControls.enabled = false
	_ui()
	_status.text = "Loading..."
	_status.visible = _status.text != ""
	var ok: bool = await SvAssets.fetch_all([OAK, LAB, "player2_boy", "player2_girl"])
	_status.text = ""
	_status.visible = _status.text != ""
	if not ok:
		_status.text = "Couldn't download the models. Check the connection and try again."
		_status.visible = _status.text != ""
		return
	_stage()
	_run()

# --- the 3D lab --------------------------------------------------------------------------------------------

func _stage() -> void:
	var env := WorldEnvironment.new()
	var e := Environment.new()
	e.background_mode = Environment.BG_COLOR
	e.background_color = Color(0.08, 0.1, 0.16)
	e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	e.ambient_light_color = Color(1.0, 0.96, 0.9)
	e.ambient_light_energy = 0.9
	e.tonemap_mode = Environment.TONE_MAPPER_ACES
	e.tonemap_exposure = 1.0
	env.environment = e
	add_child(env)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-50, 30, 0)
	sun.light_energy = 0.9
	add_child(sun)
	var lab := SvAssets.scene(LAB)
	if lab:
		add_child(lab)
	_oak = SvAssets.scene(OAK)
	if _oak:
		_oak.position = SPOT
		add_child(_oak)
		_idle(_oak)
	cam = Camera3D.new()
	cam.fov = 40.0
	add_child(cam)
	_frame_oak()

func _idle(n: Node3D) -> void:
	for ap in n.find_children("*", "AnimationPlayer", true, false):
		var p := ap as AnimationPlayer
		for a in p.get_animation_list():
			# only real loops loop: Oak's one-shot pieces (speak_start / speak_end, yes, no, give...) must finish, or a queued
			# animation never starts and the half-second piece replays forever (0.4.73's "repeating every second")
			var one_shot := String(a).ends_with("_start") or String(a).ends_with("_end") or a in ["yes", "no", "give"]
			p.get_animation(a).loop_mode = Animation.LOOP_NONE if one_shot else Animation.LOOP_LINEAR
		if p.has_animation("idle"):
			p.play("idle")

## The camera frames whoever is on stage (_subj: centre, width, height in metres) inside the part of the screen the
## speech box, the choice buttons and the portrait leave free, on any screen shape: it tries the strip left of the choices
## and the band above them and keeps the one where the group shows bigger, then slides the view (h / v offset) so the group
## sits in it. The lab's south desk and wall limit how far back it can go; past that it widens the lens.
var _subj := [Vector3.ZERO, 1.0, 2.0]

func _frame_oak() -> void:
	_frame_on(SPOT + Vector3(0.0, 0.95, 0.0), 1.1, 2.1)

func _frame_row() -> void:
	_frame_on(SPOT + Vector3(0.0, 0.5, 0.0), 4.0, 1.1)

func _frame_on(center: Vector3, gw: float, gh: float, secs := 0.45) -> void:
	_subj = [center, gw, gh]
	await _reframe(secs)

func _free_rects() -> Array:
	var W := maxf(R.size.x, 1.0)
	var H := maxf(R.size.y, 1.0)
	var bottom := (_box.position.y - 14.0) / H if _box.visible else 0.96
	var rects := []
	var top := 0.04
	if _car_bar != null:
		top = (_car_bar.position.y + _car_bar.size.y + 14.0) / H
	var left := 0.03
	if _face.visible:
		left = (_face.position.x + 190.0) / W
	if _choices.get_child_count() > 0:
		var cx := (_choices.position.x - 16.0) / W
		var ctop := (_choices.position.y - 12.0) / H
		rects.append(Rect2(left, top, cx - left, bottom - top))          # left of the buttons
		if ctop > top + 0.2:
			rects.append(Rect2(left, top, 0.97 - left, ctop - top))      # above them
	else:
		rects.append(Rect2(left, top, 0.97 - left, bottom - top))
	return rects

func _reframe(secs := 0.45) -> void:
	if cam == null or R == null:
		return
	var center: Vector3 = _subj[0]
	var gw: float = _subj[1] * 1.15
	var gh: float = _subj[2] * 1.12
	var a := maxf(R.size.x, 1.0) / maxf(R.size.y, 1.0)
	const DMAX := 3.3                       # the desk chairs stand ~3.9 m south of SPOT (the camera sat inside one at 4)
	var best := {}
	for r in _free_rects():
		var fr: Rect2 = r
		if fr.size.x <= 0.05 or fr.size.y <= 0.05:
			continue
		var f := deg_to_rad(40.0)
		var d := maxf(gw / (2.0 * tan(f / 2.0) * a * fr.size.x), gh / (2.0 * tan(f / 2.0) * fr.size.y))
		if d > DMAX:
			d = DMAX
			f = minf(2.0 * atan(maxf(gw / (2.0 * d * a * fr.size.x), gh / (2.0 * d * fr.size.y))), deg_to_rad(80.0))
		var score := f * 10.0 + d          # smaller = the group shows bigger
		if best.is_empty() or score < float(best.score):
			best = {"score": score, "d": d, "f": f, "r": fr}
	if best.is_empty():
		return
	var d: float = best.d
	var f: float = best.f
	var fr: Rect2 = best.r
	var pos := center + Vector3(0.0, d * 0.1, d)
	pos.y = maxf(pos.y, SPOT.y + 1.35)          # eye height: above the chairs and desks
	var xf := Transform3D(Basis.looking_at(center - pos, Vector3.UP), pos)
	# an off-centre lens (frustum projection): the view stays aimed at the group and the picture is shifted so the group
	# lands in the free part of the screen (Camera3D's h / v offset would move the camera itself, into walls / the floor)
	var c := fr.get_center()
	var want := Vector3(rad_to_deg(f), 0.5 - c.x, c.y - 0.5)     # fov, x shift, y shift as fractions of the screen
	var from := _lens
	var t := create_tween().set_parallel(true).set_trans(Tween.TRANS_SINE)
	t.tween_property(cam, "transform", xf, secs)
	t.tween_method(_set_lens, from, want, secs)
	await t.finished

var _lens := Vector3(40.0, 0.0, 0.0)

func _set_lens(v: Vector3) -> void:
	_lens = v
	var a := maxf(R.size.x, 1.0) / maxf(R.size.y, 1.0)
	var near := 0.05
	var size := 2.0 * near * tan(deg_to_rad(v.x) / 2.0)       # the frustum's height at the near plane
	cam.set_frustum(size, Vector2(v.y * size * a, v.z * size), near, 400.0)

# --- the screen: speech box, choices, fades -----------------------------------------------------------------

func _ui() -> void:
	var cl := CanvasLayer.new()
	cl.layer = 10
	add_child(cl)
	R = SvUi.root(cl)
	_fade = ColorRect.new()
	_fade.color = Color.BLACK
	_fade.set_anchors_preset(Control.PRESET_FULL_RECT)
	_fade.mouse_filter = Control.MOUSE_FILTER_IGNORE
	R.add_child(_fade)
	_status = SvUi.label("", 28, Color.WHITE, true, HORIZONTAL_ALIGNMENT_CENTER)
	_status.set_anchors_preset(Control.PRESET_CENTER)
	var pill := StyleBoxFlat.new()
	pill.bg_color = Color(0.08, 0.1, 0.18, 0.8)
	pill.set_corner_radius_all(28)
	_status.add_theme_stylebox_override("normal", pill)
	_status.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	R.add_child(_status)
	_box = PanelContainer.new()
	var s := SvUi.style(Color(0.07, 0.1, 0.17, 0.95), 22, 3, Color(0.95, 0.75, 0.2), 26)
	_box.add_theme_stylebox_override("panel", s)
	_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var v := VBoxContainer.new()
	v.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_who = SvUi.label("", 24, SvUi.ORANGE, true)
	v.add_child(_who)
	_text = SvUi.wrap_label("", 30, Color.WHITE)
	_text.custom_minimum_size = Vector2(0, 96)
	v.add_child(_text)
	_arrow = SvUi.label("▼", 24, SvUi.CURSOR, true, HORIZONTAL_ALIGNMENT_RIGHT)
	v.add_child(_arrow)
	_box.add_child(v)
	_box.visible = false
	R.add_child(_box)
	# a Pokémon's face beside the speech box (Mystery Dungeon DX's portraits, Portraits autoload)
	_face = PanelContainer.new()
	_face.add_theme_stylebox_override("panel", SvUi.style(Color(0.07, 0.1, 0.17, 0.95), 18, 3, Color(0.95, 0.75, 0.2), 6))
	_face.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_face_img = TextureRect.new()
	_face_img.custom_minimum_size = Vector2(150, 150)
	_face_img.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_face_img.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	_face_img.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_face.add_child(_face_img)
	_face.visible = false
	R.add_child(_face)
	_choices = VBoxContainer.new()
	_choices.add_theme_constant_override("separation", 12)
	R.add_child(_choices)
	R.resized.connect(_layout)
	_layout()

func _layout() -> void:
	var w := minf(R.size.x - 60.0, 1100.0)
	_box.size = Vector2(w, 0)
	_box.position = Vector2((R.size.x - w) * 0.5, R.size.y - 230.0)
	_box.custom_minimum_size = Vector2(w, 200)
	_choices.size = Vector2(minf(380.0, R.size.x * 0.45), 0)
	_choices.position = Vector2(R.size.x - _choices.size.x - 30.0, maxf(30.0, R.size.y - 260.0 - _choices.get_combined_minimum_size().y))
	_face.position = Vector2(_box.position.x + 10.0, _box.position.y - 176.0)
	# a dark pill just above the speech box, clear of whoever stands in the middle of the screen
	_status.size = Vector2(minf(600.0, R.size.x - 60.0), 56)
	_status.position = Vector2((R.size.x - _status.size.x) * 0.5, _box.position.y - 76.0)

func _input(e: InputEvent) -> void:
	if UpdateUI.open:
		return                         # the update pop-up keeps its own taps
	if e is InputEventMouseButton and e.device == InputEvent.DEVICE_ID_EMULATION:
		return                         # Android's mouse copy of a touch: the touch already counted
	var tap := (e is InputEventScreenTouch and (e as InputEventScreenTouch).pressed) \
		or (e is InputEventMouseButton and (e as InputEventMouseButton).pressed and (e as InputEventMouseButton).button_index == MOUSE_BUTTON_LEFT) \
		or e.is_action_pressed("ui_accept")
	if tap and _box.visible and _choices.get_child_count() == 0:
		_tapped = true
	if _car_n > 0:
		_car_input(e)
	# keys / a pad: the first press of up / down / accept lights the first choice; touch never lights one early
	if _choices.get_child_count() > 0 and get_viewport().gui_get_focus_owner() == null \
			and (e.is_action_pressed("ui_up") or e.is_action_pressed("ui_down") or e.is_action_pressed("ui_accept")):
		(_choices.get_child(0) as Control).grab_focus()
		get_viewport().set_input_as_handled()

## The Pokémon picker: a sideways swipe of 80 px or more, or left / right on keys and pads, goes to the next one.
func _car_input(e: InputEvent) -> void:
	if e.is_action_pressed("ui_left"):
		_car_go(-1)
	elif e.is_action_pressed("ui_right"):
		_car_go(1)
	var down := false
	var up := false
	var at := Vector2.ZERO
	if e is InputEventScreenTouch:
		var st := e as InputEventScreenTouch
		down = st.pressed
		up = not st.pressed
		at = st.position
	elif e is InputEventMouseButton and (e as InputEventMouseButton).button_index == MOUSE_BUTTON_LEFT:
		var mb := e as InputEventMouseButton
		down = mb.pressed
		up = not mb.pressed
		at = mb.position
	if down:
		_swipe_from = at
	elif up and _swipe_from.x >= 0.0:
		var dx := at.x - _swipe_from.x
		if absf(dx) >= 80.0 and absf(dx) > absf(at.y - _swipe_from.y):
			_car_go(-1 if dx > 0.0 else 1)
		_swipe_from = Vector2(-1, -1)

func _fade_to(a: float, secs := 0.5, color := Color.BLACK) -> void:
	_fade.color = Color(color.r, color.g, color.b, _fade.color.a)
	var t := create_tween()
	t.tween_property(_fade, "color:a", a, secs)
	await t.finished

func _sub(t: String) -> String:
	return t.replace("{P}", _name).replace("{R}", _rival).replace("{their}", "his" if _rival_gender == "boy" else "her")

## Oak speaks: pages split by \r, typed out at the text speed (Settings), a tap shows the rest / goes on.
func _say(t: String, who := "Professor Oak", hold_last := false) -> void:
	_box.visible = true
	_who.text = who
	var pages := _sub(t).split("\r")
	for i in pages.size():
		var page: String = pages[i]
		_text.text = page
		_text.visible_characters = 0
		_arrow.visible = false
		_tapped = false
		var per: float = [0.05, 0.025, 0.008][clampi(int(Save.settings.get("text_speed", 1)), 0, 2)]
		var n := 0
		var acc := 0.0
		var talking := who == "Professor Oak" and _oak != null and _oak.visible
		if talking:
			_quiet_ask += 1          # still talking: a pending "back to standing" is called off
			_oak_anim("speak")
		var mt := 0.0
		while n < page.length():
			await get_tree().process_frame
			if _tapped:
				_tapped = false
				break
			var dt := get_process_delta_time()
			acc += dt
			while acc >= per and n < page.length():
				acc -= per
				n += 1
			_text.visible_characters = n
			if talking:
				# lip sync: the mouth follows the letters being typed, at most ~12 shapes a second so it reads as speech
				mt += dt
				if mt >= 0.08:
					mt = 0.0
					_mouth_target(page.substr(maxi(n - 1, 0), 1))
				_mouth_step(dt)
		_text.visible_characters = -1
		if talking:
			_mouth_target(" ")
			_close_mouth()
		if hold_last and i == pages.size() - 1:
			_oak_quiet()
			return
		_arrow.visible = true
		_tapped = false
		while not _tapped:
			await get_tree().process_frame
		_tapped = false
	_oak_quiet()

## Oak keeps his talking motion for the whole conversation, as Let's Go does, and goes back to standing only when no
## new line follows within 1.5 s (owner, 2 Dec 2026: starting and stopping on every page made the same quick gesture
## repeat over and over).
var _quiet_ask := 0

func _oak_quiet() -> void:
	_quiet_ask += 1
	var ask := _quiet_ask
	await get_tree().create_timer(1.5).timeout
	if ask == _quiet_ask:
		_oak_anim("idle")

# --- Oak talking: Scarlet's speaking motion and his face's mouth shapes (a, i, u, o) -----------------------------------
var _mouth_want := {}
var _mouth_now := {}

## Let's Go's own Oak motions (tr0004_00_doctor, moved onto the Scarlet model by tools/lge_ride.py): "speak" plays his
## speak start into the speak loop, "idle" plays speak end back into his standing wait, as Let's Go does on every line.
func _oak_anim(name: String) -> void:
	if _oak == null:
		return
	for ap in _oak.find_children("*", "AnimationPlayer", true, false):
		var p := ap as AnimationPlayer
		for k in ["idle", "speak", "surprise"]:
			if p.has_animation(k):
				p.get_animation(k).loop_mode = Animation.LOOP_LINEAR
		var cur := p.current_animation
		if name == "speak":
			if cur == "speak" or cur == "speak_start":
				continue
			if p.has_animation("speak_start"):
				p.play("speak_start", 0.25)
				p.queue("speak")
			elif p.has_animation("speak"):
				p.play("speak", 0.3)
			p.speed_scale = 0.85     # a touch slower than Let's Go's own, so the 2.8 s gesture reads calm
		elif name == "idle":
			if cur == "idle" or cur == "speak_end":
				continue
			p.speed_scale = 1.0
			if (cur == "speak" or cur == "speak_start") and p.has_animation("speak_end"):
				p.play("speak_end", 0.15)
				p.queue("idle")
			elif p.has_animation("idle"):
				p.play("idle", 0.3)
		elif p.has_animation(name) and cur != name:
			p.play(name, 0.3)
			if not name.ends_with("_loop") and name != "walk" and p.has_animation("idle"):
				p.queue("idle")

## Which mouth shape a letter wants: open vowels a / e, i / y, o, u / w; lips-closed consonants shut it; others half open.
func _mouth_target(ch: String) -> void:
	var c := ch.to_lower()
	_mouth_want = {}
	if c in ["a", "e"]:
		_mouth_want = {"mouth_a": 0.75 if c == "a" else 0.5, "mouth_i": 0.0 if c == "a" else 0.35}
	elif c in ["i", "y"]:
		_mouth_want = {"mouth_i": 0.8}
	elif c == "o":
		_mouth_want = {"mouth_o": 0.8}
	elif c in ["u", "w"]:
		_mouth_want = {"mouth_u": 0.8}
	elif c in ["m", "b", "p", " ", ".", ",", "!", "?", "\n"]:
		_mouth_want = {}
	else:
		_mouth_want = {"mouth_a": 0.3}

func _mouth_step(dt: float) -> void:
	var k := 1.0 - exp(-22.0 * dt)
	for nm in ["mouth_a", "mouth_i", "mouth_u", "mouth_o"]:
		var v: float = lerpf(float(_mouth_now.get(nm, 0.0)), float(_mouth_want.get(nm, 0.0)), k)
		_mouth_now[nm] = v
		_set_shape(nm, v)

func _close_mouth() -> void:
	_mouth_now = {}
	for nm in ["mouth_a", "mouth_i", "mouth_u", "mouth_o"]:
		_set_shape(nm, 0.0)

func _set_shape(nm: String, v: float) -> void:
	for m in _oak.find_children("*", "MeshInstance3D", true, false):
		var mi := m as MeshInstance3D
		var i := mi.find_blend_shape_by_name(nm)
		if i >= 0:
			mi.set_blend_shape_value(i, v)

## Scarlet's choice buttons on the right; returns the index tapped.
func _choose(opts: Array) -> int:
	for c in _choices.get_children():
		c.queue_free()
	await get_tree().process_frame
	_chosen = -1
	for i in opts.size():
		var b := SvUi.button(String(opts[i]), func(): _chosen = i, 26, 62)
		_choices.add_child(b)
	_layout()
	await get_tree().process_frame
	_layout()
	_reframe(0.3)                 # keep whoever is on stage clear of the buttons
	# nothing is lit until you touch it (owner, 2 Dec 2026); a key or pad press lights the first one (see _input)
	while _chosen < 0:
		await get_tree().process_frame
	for c in _choices.get_children():
		c.queue_free()
	await get_tree().process_frame
	_reframe(0.3)
	return _chosen

# --- the story -----------------------------------------------------------------------------------------------

func _run() -> void:
	_fade.color = Color.BLACK
	await get_tree().create_timer(0.6).timeout
	await _say(T.hello)
	_box.visible = false
	await _fade_to(0.0, 1.0)
	await _say(T.oak, "Professor Oak", true)
	while true:
		var c := await _choose(["Adventure info", "No info needed"])
		if c != 0:
			break
		for page in INFO:
			await _info_card(page)
		await _say(T.anything, "Professor Oak", true)
	await _say(T.world)
	await _say(T.alongside)
	await _say(T.yourself)
	await _partner_quiz()
	await _say(T.more)
	await _gender_choice()
	await _names()
	await _say(T.end)
	_box.visible = false
	await _fade_to(1.0, 1.2, Color.WHITE)
	Save.new_game(_name, _gender, _rival, _partner, _shiny, _rival_gender)
	var scr = load("res://scripts/sv_pallet.gd")
	scr.start = {"inside": "player"}
	get_tree().change_scene_to_file("res://scenes/sv_pallet.tscn")

func _info_card(text: String) -> void:
	var card := SvUi.panel(SvUi.CARD, 22, 30)
	var l := SvUi.wrap_label(text, 30, SvUi.INK)
	card.add_child(l)
	var w := minf(R.size.x - 120.0, 900.0)
	card.custom_minimum_size = Vector2(w, 0)
	card.position = Vector2((R.size.x - w) * 0.5, R.size.y * 0.22)
	card.size = Vector2(w, 0)
	R.add_child(card)
	_box.visible = false
	_tapped = false
	var b := SvUi.button("Next  ▶", func(): _tapped = true, 24, 56)
	b.alignment = HORIZONTAL_ALIGNMENT_CENTER
	_choices.add_child(b)
	_layout()
	while not _tapped:
		await get_tree().process_frame
	b.queue_free()
	card.queue_free()
	await get_tree().process_frame

func _partner_quiz() -> void:
	var quiz := PartnerQuiz.new()
	await _say(T.quiz1)
	for q in quiz.questions:
		await _say(String(q.text).replace("\n", " "), "Professor Oak", true)
		var opts := []
		for a in q.answers:
			opts.append(String(a.text).replace("\n", " "))
		quiz.answer(q, await _choose(opts))
	await _say(T.quiz_done)
	var rerolled := false
	while true:
		var picks := quiz.suggest()
		var paths := []
		_status.text = "Getting them ready…"     # downloads can take a moment; Oak stays on screen meanwhile
		_status.visible = _status.text != ""
		for id in picks:
			paths.append(await ModelCache.fetch(ModelCache.key_for(id)))
		_status.text = ""
		_status.visible = _status.text != ""
		if "" in paths:
			await _say(T.offline)
			continue
		_oak.visible = false
		for i in 3:
			var pm := PokemonModel.new()
			add_child(pm)
			pm.load_model(paths[i])
			_light(pm)
			var b := pm.visible_aabb()
			var s := 1.0 / maxf(maxf(b.size.y, b.size.x), 0.001)
			pm.scale = Vector3.ONE * s
			pm.set_meta("s", s)
			pm.position = SPOT + Vector3(0.0, -b.position.y * s, 0.0)
			pm.rotation.y = 0.0
			pm.visible = false
			pm.play("field_00" if pm.motions().has("field_00") else "battle_00")
			_shown.append(pm)
		var names := []
		for id in picks:
			names.append(quiz.species_name(id))
		_frame_on(SPOT + Vector3(0.0, 0.55, 0.0), 1.4, 1.2, 0.01)
		var c := await _carousel(names, T.suggest, not rerolled)
		if c == 3:
			rerolled = true
			_clear_shown()
			_oak.visible = true
			_frame_oak()
			continue
		for i in _shown.size():
			(_shown[i] as Node3D).visible = i == c
		_show_face(picks[c], "normal")
		await _say(T.confirm.replace("{S}", quiz.species_name(picks[c])), "Professor Oak", true)
		if await _choose(["Yes", "No"]) == 0:
			_partner = picks[c]
			_shiny = randi() % 4096 == 0
			# only the chosen one stays
			for i in _shown.size():
				if i != c:
					(_shown[i] as Node3D).visible = false
			_show_face(_partner, "joyous")
			await _say(T.chosen.replace("{S}", quiz.species_name(_partner)))
			_hide_face()
			_clear_shown()
			break
		_hide_face()
		_clear_shown()
	_oak.visible = true
	_frame_oak()

# --- one suggested Pokémon at a time: ‹ name 1 / 3 › at the top, swipe or tap the arrows (owner, 2 Dec 2026: "maybe have
# a thing where you can scroll between them"); a row of three never fit a tall phone's screen with the buttons up
var _car_n := 0
var _car_i := 0
var _car_names: Array = []
var _car_bar: PanelContainer
var _car_label: Label
var _car_pick: Button
var _swipe_from := Vector2(-1, -1)

func _carousel(names: Array, line: String, others: bool) -> int:
	_car_names = names
	_car_n = names.size()
	_car_i = 0
	_car_bar = SvUi.panel(Color(0.07, 0.1, 0.17, 0.95), 22, 8)
	_car_bar.add_theme_stylebox_override("panel", SvUi.style(Color(0.07, 0.1, 0.17, 0.95), 22, 3, Color(0.95, 0.75, 0.2), 8))
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 10)
	var prev := SvUi.button("‹", func(): _car_go(-1), 44, 76)
	var next := SvUi.button("›", func(): _car_go(1), 44, 76)
	for b in [prev, next]:
		(b as Button).alignment = HORIZONTAL_ALIGNMENT_CENTER
		(b as Button).custom_minimum_size = Vector2(96, 76)
	_car_label = SvUi.label("", 30, Color.WHITE, true, HORIZONTAL_ALIGNMENT_CENTER)
	_car_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_car_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	h.add_child(prev)
	h.add_child(_car_label)
	h.add_child(next)
	_car_bar.add_child(h)
	R.add_child(_car_bar)
	_car_place()
	R.resized.connect(_car_place)
	_car_pick = null
	_car_show(0, 0)
	await get_tree().process_frame
	_reframe(0.3)
	await _say(line, "Professor Oak", true)
	for ch in _choices.get_children():
		ch.queue_free()
	await get_tree().process_frame
	_chosen = -1
	_car_pick = SvUi.button("Choose " + String(names[_car_i]), func(): _chosen = _car_i, 26, 62)
	_choices.add_child(_car_pick)
	if others:
		_choices.add_child(SvUi.button("Show me others", func(): _chosen = 3, 26, 62))
	_layout()
	await get_tree().process_frame
	_layout()
	_reframe(0.3)
	while _chosen < 0:
		await get_tree().process_frame
	for ch in _choices.get_children():
		ch.queue_free()
	R.resized.disconnect(_car_place)
	_car_bar.queue_free()
	_car_bar = null
	_car_n = 0
	await get_tree().process_frame
	_reframe(0.3)
	return _chosen

func _car_place() -> void:
	if _car_bar == null:
		return
	var w := minf(R.size.x - 40.0, 680.0)
	_car_bar.custom_minimum_size = Vector2(w, 0)
	_car_bar.size = Vector2(w, 0)
	_car_bar.position = Vector2((R.size.x - w) * 0.5, 22.0)

func _car_go(d: int) -> void:
	if _car_n == 0:
		return
	_car_show((_car_i + d + _car_n) % _car_n, d)

func _car_show(i: int, d: int) -> void:
	_car_i = i
	for j in _shown.size():
		var pm := _shown[j] as Node3D
		pm.visible = j == i
	var pm := _shown[i] as Node3D
	var s := float(pm.get_meta("s", 1.0))
	if d != 0:                   # slides in from the side it came from
		pm.position.x = SPOT.x + 0.6 * d
		pm.scale = Vector3.ONE * s * 0.85
		var t := create_tween().set_parallel(true).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
		t.tween_property(pm, "position:x", SPOT.x, 0.3)
		t.tween_property(pm, "scale", Vector3.ONE * s, 0.3)
	_car_label.text = "%s   %d / %d" % [_car_names[i], i + 1, _car_n]
	if _car_pick:
		_car_pick.text = "Choose " + String(_car_names[i])

## Shows a species' face (when Mystery Dungeon DX has one) above the speech box.
func _show_face(dex: int, expression: String) -> void:
	_face_ask += 1
	var ask := _face_ask
	var t: Texture2D = await Portraits.face(dex, expression)
	if ask != _face_ask:
		return            # hidden or replaced while it downloaded
	_face_img.texture = t
	_face.visible = t != null
	_reframe(0.3)

func _hide_face() -> void:
	_face_ask += 1
	_face.visible = false
	_reframe(0.3)

func _clear_shown() -> void:
	for n in _shown:
		(n as Node).queue_free()
	_shown.clear()

## Ultra Moon models are drawn unlit with raw 3DS colours; in a lit room they want the lit copy (sv_paldea.gd _lit).
func _light(pm: Node3D) -> void:
	for mi in pm.find_children("*", "MeshInstance3D", true, false):
		var m := mi as MeshInstance3D
		for i in m.mesh.get_surface_count():
			var sm := m.get_surface_override_material(i) as ShaderMaterial
			if sm == null or sm.shader == null or not sm.shader.code.contains("unshaded"):
				continue
			var sh := Shader.new()
			sh.code = sm.shader.code.replace("unshaded, ", "").replace("ALBEDO = prev.rgb;",
				"ALBEDO = pow(clamp(prev.rgb, 0.0, 1.0), vec3(2.2));\n\tROUGHNESS = 0.75;")
			sm.shader = sh

func _gender_choice() -> void:
	_oak.visible = false
	_frame_row()
	var boy := SvAssets.scene("player2_boy")
	var girl := SvAssets.scene("player2_girl")
	for pair in [[boy, -0.7], [girl, 0.7]]:
		var n: Node3D = pair[0]
		if n:
			n.position = SPOT + Vector3(float(pair[1]), 0, 0)
			add_child(n)
			_idle(n)
			_shown.append(n)
	_frame_on(SPOT + Vector3(0.0, 0.8, 0.0), 2.3, 1.7)
	while true:
		await _say(T.gender, "Professor Oak", true)
		_gender = ["boy", "girl"][await _choose(["Boy", "Girl"])]
		await _say(T[_gender], "Professor Oak", true)
		if await _choose(["Yes", "No"]) == 0:
			break
	_clear_shown()
	_oak.visible = true
	_frame_oak()

## Your name: typed with the phone's keyboard (owner's rule for the naming screen), 10 letters at most.
func _type_name(prompt: String, fallback: String) -> String:
	_box.visible = false
	var card := SvUi.panel(SvUi.CARD, 22, 26)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 16)
	v.add_child(SvUi.label(prompt, 28, SvUi.INK, true))
	var le := LineEdit.new()
	le.max_length = 10
	le.placeholder_text = fallback
	le.add_theme_font_override("font", SvUi.font(true))
	le.add_theme_font_size_override("font_size", 34)
	le.custom_minimum_size = Vector2(0, 70)
	v.add_child(le)
	_done = false
	var ok := SvUi.button("OK", func(): _done = true, 28, 62)
	ok.alignment = HORIZONTAL_ALIGNMENT_CENTER
	v.add_child(ok)
	le.text_submitted.connect(func(_t): _done = true)
	card.add_child(v)
	var w := minf(R.size.x - 80.0, 700.0)
	card.custom_minimum_size = Vector2(w, 0)
	card.position = Vector2((R.size.x - w) * 0.5, R.size.y * 0.12)
	R.add_child(card)
	await get_tree().process_frame
	le.grab_focus()
	while not _done:
		await get_tree().process_frame
	var out := le.text.strip_edges()
	card.queue_free()
	return out if out != "" else fallback

func _names() -> void:
	while true:
		await _say(T.name_ask)
		_name = await _type_name("Your name", "Red" if _gender == "boy" else "Leaf")
		await _say(T.name_confirm, "Professor Oak", true)
		if await _choose(["Yes", "No"]) == 0:
			break
	await _say(T.so_youre)
	await _say(T.rival_kind, "Professor Oak", true)
	_rival_gender = ["boy", "girl"][await _choose(["Grandson", "Granddaughter"])]
	var names: Array = RIVAL_NAMES[_rival_gender]
	while true:
		await _say(T.rival_ask, "Professor Oak", true)
		var c := await _choose(["New name"] + names)
		_rival = await _type_name("Your rival's name", String(names[0])) if c == 0 else String(names[c - 1])
		await _say(T.rival_confirm, "Professor Oak", true)
		if await _choose(["Yes", "No"]) == 0:
			break
