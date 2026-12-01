extends Control
## Prof. Rowan's new-game intro (src/applications/rowan_intro/rowan_intro_app.c), on ONE screen, with the text
## changes in the Books repo text-plan.md §2 (owner, 30 Nov 2026: Control Info removed; Platinum's lines reordered
## so "We humans live alongside Pokémon" plays with Rowan alone; the personality quiz and the Poké Ball come after
## "tell me about yourself").
##
## BUILT SO FAR (part 1): the black opening and "Hello there!", Rowan and the room fading in, "My name is Rowan",
## Rowan stepping aside for the ADVENTURE INFO / NO INFO NEEDED menu, the six ADVENTURE INFO pages, the world /
## humans and Pokémon lines, "tell me about yourself", and the boy / girl choice with its confirmation.
## NEXT: the quiz + the three partners + the Poké Ball (between "about yourself" and the boy / girl choice), the
## naming screen, the friend's name, the send-off, the shrink into the room and the TV comment screen.
##
## Timing from the decomp: StartScreenFade(steps, frames-per-step) runs steps x frames frames (6x1 = 6, 16x4 = 64);
## RowanIntro_FadeBgLayer moves the blend one step of 16 a frame (16 frames); RowanIntro_MoveBgLayer moves a layer
## 4 px a frame to 48 px right (MBL_CASE_MOVE_RIGHT) and back; the avatar run animation changes frame every 5
## frames; the unchosen avatar is blended 6/16 over the room. Graphics: tools/compose_intro.py -> assets/intro/.

const T := {
	"hello": "Hello there!\nIt’s so very nice to meet you!\rWelcome to the world of Pokémon!",
	"rowan": "My name is Rowan.\rHowever, everyone just calls me\nthe Pokémon Professor.\rBefore I go any further, is this\nyour first adventure?\rIf you need advice, I’m certainly\ncapable of giving it.",
	"anything": "Would you like to know more about\nanything else?",
	"world": "This world is widely inhabited by\ncreatures known as Pokémon.",
	"alongside": "We humans live alongside Pokémon\nas friends.\rAt times we play together,\nand at other times we\fwork together.\rSome people use their Pokémon\nto battle and develop\fcloser bonds with them.\rWhat do I do?\rI conduct research so that we may\nlearn more about Pokémon.",
	"yourself": "Now, why don’t you tell me\na little bit about yourself?",
	"quiz1": "My laboratory matches each new\nTrainer with a suitable partner.\rI shall ask you a few questions.\nAnswer as honestly as you can.\rThere are no wrong answers.",
	"quiz_done": "Thank you. That will do.",
	"suggest": "Your answers suggest these three.\nChoose one, if you’d please.",
	"confirm": "{S}, then?\nIs that your choice?",
	"ball": "Here, I have a Poké Ball.",
	"ball_tap": "Tap the button on the middle of\nthe Poké Ball, if you’d please.",
	"ball_miss": "No, no! Not there!\nThe button on the Poké Ball.",
	"chosen": "It seems your {S} has\nchosen you as well.\rPokémon keep faith with people.\nI have never known one to break it.\rI shall keep it safe until\nwe meet in person.",
	"more": "Now, a little more about you.",
	"offline": "Hm... The laboratory’s records\ncannot be reached just now.\rPlease check your connection.",
	"gender": "Are you a boy?\nOr are you a girl?",
	"name_ask": "Tell me, what is your name?",
	"name_confirm": "Your name is {P}?",
	"so_youre": "OK...\nSo, you’re {P}?\rA fine name that is!\rNow, this boy here...\nI believe he’s your friend.",
	"rival_ask": "What might his name be?",
	"rival_confirm": "{R}, is it?\nThat’s your friend’s name?",
	"end": "All right, {P}, the time\nhas come.\rYour very own tale of grand\nadventure is about to unfold.\rOn your journey, you will meet\ncountless Pokémon and people.\rI’m sure that along the way you will\ndiscover many things, perhaps even\fsomething about yourself.\rNow, go on, leap into the world of\nPokémon!",
	"boy": "All right, so you’re a boy?",
	"girl": "All right, so you’re a girl?",
}
const INFO := [
	"You are about to enter a world\nwhere you will embark on a grand\nadventure of your very own.",
	"Speak to people and check things\nwherever you go, be it in towns,\nroads, or caves.\nGather information and hints from\nevery possible source.",
	"New paths will open to you when\nyou help people in need, overcome\nchallenges, and solve mysteries.",
	"At times, you will be challenged\nby others to a battle.\nAt other times, wild creatures\nmay stand in your way.\n\nBy overcoming such hurdles,\nyou will gain great power.",
	"However, your adventure is not\nsolely about becoming powerful.",
	"On your travels, we hope that\nyou will meet countless people\nand, through them, achieve\npersonal growth.\n\nThis is the most important\nobjective of this adventure.",
]

var screen: DsScreen
var _bg: TextureRect
var _rowan: TextureRect
var _boy: TextureRect
var _girl: TextureRect
var _text_layer: TextureRect
var _msg: MessageBox
var _choice: ChoiceBox
var _tex := {}
var _gender := "boy"
var _stage: PokemonStage
var _barry: TextureRect
var _naming: NamingScreen
var _player_name := ""
var _rival_name := ""
var _ball: TextureRect
var _button: TextureRect
var _quiz: PartnerQuiz
var _partner := 0
var _shiny := false
var _tap_pos := Vector2(-1, -1)   # last tap in DS pixels while waiting for a pick
var _picking := false
var _picked := false

func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	var back := ColorRect.new()
	back.color = Color.BLACK
	back.set_anchors_preset(Control.PRESET_FULL_RECT)
	back.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(back)
	for n in ["room", "info", "rowan"]:
		_tex[n] = load("res://assets/intro/%s.png" % n)
	for n in ["ball", "button_0", "button_1", "button_2"]:
		_tex[n] = load("res://assets/intro/%s.png" % n)
	for g in ["boy", "girl"]:
		for i in 4:
			_tex["%s_%d" % [g, i]] = load("res://assets/intro/%s_%d.png" % [g, i])
			_tex["%s_dim_%d" % [g, i]] = load("res://assets/intro/%s_dim_%d.png" % [g, i])
			_tex["%s_shrink_%d" % [g, i + 1]] = load("res://assets/intro/%s_shrink_%d.png" % [g, i + 1])
	for n in ["tv_bg", "tv_text", "tv_crt", "tv_frame"]:
		_tex[n] = load("res://assets/intro/%s.png" % n)
	screen = DsScreen.new()
	_bg = screen.add_layer("bg3", _tex.room)
	_girl = screen.add_layer("bg2", null)
	_rowan = screen.add_layer("bg1", _tex.rowan)
	_barry = screen.add_layer("barry", load("res://assets/intro/barry.png"))
	_barry.visible = false
	_boy = screen.add_layer("bg1b", null)
	_ball = screen.add_layer("ball", _tex.ball)
	_button = screen.add_layer("button", _tex.button_0)
	_ball.visible = false
	_button.visible = false
	_stage = PokemonStage.new()
	screen.add_child(_stage)
	_text_layer = screen.add_layer("bg0", null)
	for l in [_bg, _rowan, _boy, _girl]:
		l.visible = false
	add_child(screen)
	screen.set_brightness(Color.BLACK, 16)
	_msg = MessageBox.new()
	_msg.position = Vector2(0, 144)
	screen.add_child(_msg)
	_naming = NamingScreen.new()
	screen.add_child(_naming)
	_choice = ChoiceBox.new()
	screen.add_child(_choice)
	screen.move_child(screen.get_child(screen.get_child_count() - 3), -1)  # brightness over everything
	get_viewport().size_changed.connect(_layout)
	_layout()
	_run()

var _kb_height := 0

func _layout() -> void:
	var vs := get_viewport_rect().size
	var sc := minf(vs.x / 256.0, vs.y / 192.0)
	screen.scale = Vector2(sc, sc)
	screen.position = ((vs - Vector2(256.0, 192.0) * sc) / 2.0).floor()
	if _kb_height > 0 and _naming and _naming.visible:
		# the phone's keyboard is up: keep the name bar in the space above it
		screen.position.y = maxf(0.0, minf(screen.position.y, vs.y - _kb_height - 96.0 * sc))

func _process(_d: float) -> void:
	var h := DisplayServer.virtual_keyboard_get_height() if DisplayServer.has_feature(DisplayServer.FEATURE_VIRTUAL_KEYBOARD) else 0
	if h != _kb_height:
		_kb_height = h
		_layout()

# --- helpers --------------------------------------------------------------------------------------------

func _frames(n: int) -> void:
	for i in n:
		await get_tree().physics_frame

func _say(text: String) -> void:
	_msg.say(text)
	await _msg.finished
	_msg.close()

## Screen brightness toward black: from level a to b (0 = normal, 16 = black) over `frames` frames.
func _fade(a: float, b: float, frames: int, color := Color.BLACK) -> void:
	for i in frames + 1:
		screen.set_brightness(color, lerpf(a, b, float(i) / maxi(frames, 1)))
		if i < frames:
			await get_tree().physics_frame

## RowanIntro_FadeBgLayer: one alpha step of 16 a frame.
func _fade_layer(l: CanvasItem, fade_in: bool, from := -1) -> void:
	var a := (0 if fade_in else 16) if from < 0 else from
	l.visible = true
	while true:
		l.modulate.a = a / 16.0
		if (fade_in and a >= 16) or (not fade_in and a <= 0):
			break
		await get_tree().physics_frame
		a += 1 if fade_in else -1
	if not fade_in:
		l.visible = false
	l.modulate.a = 1.0 if fade_in else 0.0

## RowanIntro_MoveBgLayer: 4 px a frame to x.
func _move(l: Control, x: float) -> void:
	while l.position.x != x:
		l.position.x = move_toward(l.position.x, x, 4.0)
		await get_tree().physics_frame

func _choose(items: PackedStringArray, tx: int, ty: int, tw: int, th: int, cancel := false) -> int:
	_choice.bottom = 138 if _msg.visible else 186
	_choice.open(items, tx, ty, tw, th, cancel)
	return await _choice.chosen

# --- the intro ------------------------------------------------------------------------------------------

func _run() -> void:
	await _fade(16, 0, 6)                     # RI_STATE_FIRST_FADE_BLACK
	await _frames(40)
	await _say(T.hello)
	screen.set_brightness(Color.BLACK, 16)     # FADE_IN_ROWAN: room + Rowan in from black, 16 x 4
	_bg.visible = true
	_rowan.visible = true
	await _fade(16, 0, 64)
	await _say(T.rowan)
	while true:                               # the info menu, as often as asked
		await _move(_rowan, -48)   # Platinum steps right for a list on the left; the buttons are on the right here
		var c := await _choose(PackedStringArray(["ADVENTURE INFO", "NO INFO NEEDED"]), 1, 3, 16, 4, true)
		if c != 0:
			break
		await _fade(0, 16, 6)                  # INFO_FADE_BLACK
		_rowan.visible = false
		_bg.texture = _tex.info
		await _fade(16, 0, 6)
		for page in INFO:
			await _info_page(page)
		await _fade(0, 16, 6)
		_bg.texture = _tex.room
		_rowan.visible = true
		await _fade(16, 0, 6)                  # FADE_IN_ROWAN_2
		await _say(T.anything)
	await _move(_rowan, 0)                     # RI_STATE_LEFT_ROWAN_AFTER_INFO
	await _say(T.world)
	await _say(T.alongside)
	await _frames(30)
	await _say(T.yourself)
	await _partner_quiz()
	await _say(T.more)
	await _fade_layer(_rowan, false)           # GENDR_FADE_OUT_ROWAN
	while true:
		await _gender_choice()
		await _say(T[_gender])
		var yes := await _choose(PackedStringArray(["YES", "NO"]), 2, 3, 6, 4)
		if yes == 0:
			break
		await _fade_layer(_boy if _gender == "boy" else _girl, false)
	await _names()
	await _shrink()
	await _tv()
	_finish_part_one()

# --- names (RI_STATE_NAME_* / RIVAL_*), the send-off --------------------------------------------------------

func _p(t: String) -> String:
	return t.replace("{P}", _player_name).replace("{R}", _rival_name)

func _name_entry(prompt: String, icon: int, initial: String) -> String:
	await _fade(0, 16, 6)
	_naming.start(prompt, icon, 7, initial)
	await _fade(16, 0, 6)
	var name: String = await _naming.finished
	await _fade(0, 16, 6)
	_naming.close()
	await _fade(16, 0, 6)
	return name

func _names() -> void:
	var avatar: TextureRect = _boy if _gender == "boy" else _girl
	await _say(T.name_ask)
	while true:
		_player_name = await _name_entry("Your name?", 48 if _gender == "boy" else 49, _player_name)
		await _say(_p(T.name_confirm))
		if await _choose(PackedStringArray(["YES", "NO"]), 2, 3, 6, 4) == 0:
			break
	await _fade_layer(avatar, false)
	_rowan.position.x = 0
	await _fade_layer(_rowan, true)
	await _say(_p(T.so_youre))
	await _fade_layer(_rowan, false)
	_barry.position.x = 0
	await _fade_layer(_barry, true)
	while true:
		await _say(T.rival_ask)
		await _move(_barry, -48)
		var c := await _choose(PackedStringArray(["New name!", "Barry", "Nolan", "Roy", "Gavin"]), 2, 3, 14, 10)
		await _move(_barry, 0)
		if c == 0:
			_rival_name = await _name_entry("Your friend’s name?", 51, "")
		else:
			_rival_name = ["", "Barry", "Nolan", "Roy", "Gavin"][c]
		await _say(_p(T.rival_confirm))
		if await _choose(PackedStringArray(["YES", "NO"]), 2, 3, 6, 4) == 0:
			break
	await _fade_layer(_barry, false)
	await _fade_layer(_rowan, true)
	await _frames(30)
	await _say(_p(T.end))
	await _fade_layer(_rowan, false)

## One ADVENTURE INFO page: FONT_SYSTEM TEXT_COLOR(1, 2, 0) in a window at tile x 4, top 12 - lines,
## faded in (16 frames), wait for a tap / A / B, faded out.
func _info_page(text: String) -> void:
	var img := Image.create(256, 192, false, Image.FORMAT_RGBA8)
	var lines := text.count("\n") + 1
	DsFont.draw(img, text, 4 * 8, (12 - lines) * 8)
	_text_layer.texture = ImageTexture.create_from_image(img)
	await _fade_layer(_text_layer, true)
	_picked = false
	_picking = true
	while not _picked:
		await get_tree().physics_frame
		if Input.is_action_just_pressed("ui_accept") or Input.is_action_just_pressed("ui_cancel") \
				or (InputMap.has_action("ds_a") and Input.is_action_just_pressed("ds_a")):
			_picked = true
	_picking = false
	await _fade_layer(_text_layer, false)

## RI_STATE_GENDR_*: the boy on the right, the girl on the left; the chosen one runs, the other is dimmed.
func _gender_choice() -> void:
	_boy.position.x = 48
	_girl.position.x = -48
	_boy.texture = _tex.boy_0
	_girl.texture = _tex.girl_0
	await _fade_layer(_boy, true)
	await _fade_layer(_girl, true)
	await _say(T.gender)
	_gender = "boy"
	var frame := {"boy": 0, "girl": 0}
	var counter := {"boy": 0, "girl": 0}
	_picked = false
	_picking = true
	while not _picked:
		if counter[_gender] > 0:
			counter[_gender] -= 1
		else:
			frame[_gender] = (frame[_gender] + 1) & 3
			counter[_gender] = 4
		_boy.texture = _tex["boy_%d" % frame.boy] if _gender == "boy" else _tex["boy_dim_%d" % frame.boy]
		_girl.texture = _tex["girl_%d" % frame.girl] if _gender == "girl" else _tex["girl_dim_%d" % frame.girl]
		await get_tree().physics_frame
		if Input.is_action_just_pressed("ui_left") or Input.is_action_just_pressed("ui_right"):
			_gender = "girl" if _gender == "boy" else "boy"
		elif Input.is_action_just_pressed("ui_accept") or (InputMap.has_action("ds_a") and Input.is_action_just_pressed("ds_a")):
			_picked = true
	_picking = false
	var other: TextureRect = _girl if _gender == "boy" else _boy
	var chosen: TextureRect = _boy if _gender == "boy" else _girl
	chosen.texture = _tex["%s_%d" % [_gender, frame[_gender]]]
	var og := "girl" if _gender == "boy" else "boy"
	other.texture = _tex["%s_%d" % [og, frame[og]]]   # the raw frame at alpha 6/16 = the dimmed look
	await _fade_layer(other, false, 6)         # from the 6/16 blend
	await _move(chosen, 0)                     # MBL_CASE_CENTRE_AVATAR

# --- the personality quiz, the three partners and the Poké Ball (text-plan §2.3-2.4) ------------------------

func _partner_quiz() -> void:
	_quiz = PartnerQuiz.new()
	await _say(T.quiz1)
	await _move(_rowan, -48)                  # make room for the answer buttons on the right
	for q in _quiz.questions:
		var items := PackedStringArray()
		var w := 0
		for a in q.answers:
			items.append(a.text)
			w = maxi(w, DsFont.width(a.text))
		var tw := int(ceil((w + 12) / 8.0)) + 1
		_msg.wait_at_end = false
		_msg.say(q.text)
		await _msg.finished
		var c := await _choose(items, 30 - tw, 3, tw, items.size() * 2)
		_msg.wait_at_end = true
		_msg.close()
		_quiz.answer(q, c)
	await _say(T.quiz_done)
	var rerolled := false
	while true:
		var picks := _quiz.suggest()
		var paths := []
		for id in picks:
			paths.append(ModelCache.key_for(id))
		for k in paths:
			ModelCache.request(k)
		var got := []
		for k in paths:
			got.append(await ModelCache.fetch(k))
		if "" in got:
			await _say(T.offline)
			continue
		await _fade_layer(_rowan, false)
		var xs := [44.0, 128.0, 212.0]     # centres of the three name slots below
		for i in 3:
			_stage.show_model(got[i], xs[i], 100, 60)
		_draw_names(picks, xs, not rerolled)
		_stage.visible = true
		var chosen := -1
		while chosen < 0:
			_msg.wait_at_end = false
			_msg.say(T.suggest)
			await _msg.finished
			var pick := await _wait_pick(not rerolled)
			_msg.wait_at_end = true
			_msg.close()
			if pick == 3:
				chosen = -2
				break
			_draw_names(picks, xs, false)       # the OTHERS button steps aside for YES / NO
			await _say(T.confirm.replace("{S}", _quiz.species_name(picks[pick])))
			if await _choose(PackedStringArray(["YES", "NO"]), 2, 3, 6, 4) == 0:
				chosen = picks[pick]
			else:
				_draw_names(picks, xs, not rerolled)
		_stage.clear()
		_text_layer.texture = null
		if chosen == -2:
			rerolled = true
			continue
		_partner = chosen
		_shiny = randi() % 4096 == 0
		break
	await _poke_ball()

## Name windows under the three Pokémon (standard window frame, FONT_SYSTEM) and, once, an OTHERS window.
func _draw_names(picks: Array, xs: Array, others: bool) -> void:
	var img := Image.create(256, 192, false, Image.FORMAT_RGBA8)
	var frame := (load("res://assets/intro/frame_choice.png") as Texture2D).get_image()
	frame.decompress()
	frame.convert(Image.FORMAT_RGBA8)
	# Three equal name slots, 80 px wide (the longest eligible name is 60 px), 4 px apart, under the Pokémon
	# (owner, 30 Nov 2026: names were running into each other when each box was sized to its own name).
	for i in 3:
		var name := _quiz.species_name(picks[i])
		var x := 4 + i * 84
		_frame_px(img, frame, x, 104, 10, 4)
		DsFont.draw(img, name, x + (80 - DsFont.width(name)) / 2, 112)
	if others:
		var tw := int(ceil(DsFont.width("OTHERS") / 8.0)) + 1
		_frame_window(img, frame, 30 - tw, 1, tw, 2)
		DsFont.draw(img, "OTHERS", (30 - tw) * 8 + (tw * 8 - DsFont.width("OTHERS")) / 2, 8)
	_text_layer.texture = ImageTexture.create_from_image(img)
	_text_layer.modulate.a = 1.0
	_text_layer.visible = true

## A standard window frame at pixel (x, y), tw x th tiles including the frame.
func _frame_px(img: Image, frame: Image, x: int, y: int, tw: int, th: int) -> void:
	img.fill_rect(Rect2i(x + 8, y + 8, (tw - 2) * 8, (th - 2) * 8), Color8(255, 255, 255))
	for j in th:
		for i in tw:
			var cx := 0 if i == 0 else (2 if i == tw - 1 else 1)
			var cy := 0 if j == 0 else (2 if j == th - 1 else 1)
			if cx == 1 and cy == 1:
				continue
			img.blend_rect(frame, Rect2i(cx * 8, cy * 8, 8, 8), Vector2i(x + i * 8, y + j * 8))

func _frame_window(img: Image, frame: Image, tx: int, ty: int, tw: int, th: int) -> void:
	img.fill_rect(Rect2i(tx * 8, ty * 8, tw * 8, th * 8), Color8(255, 255, 255))
	var parts := [[0, tx - 1, ty - 1, 1, 1], [1, tx, ty - 1, tw, 1], [2, tx + tw, ty - 1, 1, 1],
		[3, tx - 1, ty, 1, th], [5, tx + tw, ty, 1, th],
		[6, tx - 1, ty + th, 1, 1], [7, tx, ty + th, tw, 1], [8, tx + tw, ty + th, 1, 1]]
	for p in parts:
		var tr := Rect2i((p[0] % 3) * 8, (p[0] / 3) * 8, 8, 8)
		for yy in p[4]:
			for xx in p[3]:
				img.blend_rect(frame, tr, Vector2i((p[1] + xx) * 8, (p[2] + yy) * 8))

## Wait for a tap on one of the three Pokémon (0-2) or OTHERS (3). Keys: left / right + A.
func _wait_pick(others: bool) -> int:
	_tap_pos = Vector2(-1, -1)
	_picking = true
	var cursor := 1
	while true:
		await get_tree().physics_frame
		if _tap_pos.x >= 0:
			var p := _tap_pos
			_tap_pos = Vector2(-1, -1)
			if others and p.y < 32 and p.x > 176:
				_picking = false
				return 3
			if p.y > 24 and p.y < 140:
				_picking = false
				return clampi(int(p.x / (256.0 / 3.0)), 0, 2)
		if Input.is_action_just_pressed("ui_left"):
			cursor = maxi(0, cursor - 1)
		elif Input.is_action_just_pressed("ui_right"):
			cursor = mini(2, cursor + 1)
		elif Input.is_action_just_pressed("ui_accept") or (InputMap.has_action("ds_a") and Input.is_action_just_pressed("ds_a")):
			_picking = false
			return cursor
	return 1

## RI_STATE_PKBL_*: the Poké Ball fills the screen (it was the DS's lower screen); tap its button; it is pushed in
## (button frames 33, 34, 5 frames each), two white flashes, then the partner is out as the white fades (16).
func _poke_ball() -> void:
	await _fade(0, 16, 6)
	_ball.visible = true
	_button.texture = _tex.button_0
	_button.visible = true
	await _fade(16, 0, 6)
	await _say(T.ball)
	var center := Vector2(128, 96)
	while true:
		_msg.wait_at_end = false
		_msg.say(T.ball_tap)
		await _msg.finished
		_tap_pos = Vector2(-1, -1)
		_picking = true
		var hit := false
		while true:
			await get_tree().physics_frame
			if Input.is_action_just_pressed("ui_accept") or (InputMap.has_action("ds_a") and Input.is_action_just_pressed("ds_a")):
				hit = true
				break
			if _tap_pos.x >= 0:
				hit = _tap_pos.distance_to(center) < 28
				break
		_picking = false
		_msg.wait_at_end = true
		_msg.close()
		if hit:
			break
		await _say(T.ball_miss)
	_button.texture = _tex.button_1
	await _frames(5)
	_button.texture = _tex.button_2
	await _frames(5)
	await _fade(0, 16, 1, Color.WHITE)          # BrightnessController: up in 1, down in 1, up in 4
	await _fade(16, 0, 1, Color.WHITE)
	await _fade(0, 16, 4, Color.WHITE)
	_ball.visible = false
	_button.visible = false
	_rowan.visible = true
	_rowan.modulate.a = 1.0
	_rowan.position.x = -40
	var path := await ModelCache.fetch(ModelCache.key_for(_partner, 0, _shiny))
	if path == "":
		path = await ModelCache.fetch(ModelCache.key_for(_partner))
	var pm: PokemonModel = _stage.show_model(path, 184, 140, 56) if path != "" else null
	_stage.visible = true
	var base_y := pm.position.y if pm else 0.0
	for i in 17:                                # the white fades over 16 steps while the partner hops out
		screen.set_brightness(Color.WHITE, 16 - i)
		if pm:
			pm.position.y = base_y + sin(i / 16.0 * PI) * 24.0
		await get_tree().physics_frame
	if pm:
		pm.position.y = base_y
	await _frames(40)
	await _say(T.chosen.replace("{S}", _quiz.species_name(_partner)))
	await _fade_layer(_stage, false)
	_stage.clear()
	_stage.modulate.a = 1.0
	await _move(_rowan, 0)

## RI_STATE_DELAY_BEFORE_END_1 .. AVATAR_SHRINK_ANIMATION: 30 frames, the standing avatar fades in on BG1 (offset
## 0), 30 frames, then RowanIntro_AnimateAvatarShrink: the next smaller frame at once and every 9 frames after (the
## counter waits 8 then steps), and the app ends 9 frames after the last one.
func _shrink() -> void:
	await _frames(30)
	var avatar: TextureRect = _boy if _gender == "boy" else _girl
	avatar.texture = _tex["%s_0" % _gender]
	avatar.position.x = 0
	await _fade_layer(avatar, true)
	await _frames(30)
	for i in range(1, 5):
		avatar.texture = _tex["%s_shrink_%d" % [_gender, i]]
		await _frames(9)

var _tv_tap := false
var _crt: TextureRect
var _crt_pos := 0

## RowanIntroTv_ShiftCrtOverlay: +4 a frame, BG1 Y offset = that >> 4.
func _crt_step() -> void:
	_crt_pos += 4
	_crt.position.y = -float((_crt_pos >> 4) % 256)

## RowanIntroTv (tv_app.c): black at once; 60 frames, (the TV music), 90 frames, fade in from black (6 frames) with the
## scanlines scrolling down 1 px every 4 frames; the comment shows, 240 frames before a tap / A / B counts; fade out.
func _tv() -> void:
	screen.set_brightness(Color.BLACK, 16)
	for l in [_bg, _rowan, _boy, _girl, _barry, _ball, _button]:
		l.visible = false
	_stage.clear()
	var bg := screen.add_layer("tv_bg", _tex.tv_bg)
	var text := screen.add_layer("tv_text", _tex.tv_text)
	text.visible = false                  # BG2: the comment is printed once the fade-in is done
	var crt := screen.add_layer("tv_crt", _tex.tv_crt)
	crt.stretch_mode = TextureRect.STRETCH_TILE
	crt.size = Vector2(256, 448)
	crt.modulate.a = 4.0 / 16.0           # G2_SetBlendAlpha(BG1, BG2 | BG3, 4, 12)
	var frame := screen.add_layer("tv_frame", _tex.tv_frame)
	screen.set_brightness(Color.BLACK, 16)
	_crt = crt
	_crt_pos = 0
	await _frames(60)
	Music.play("SEQ_TV_HOUSOU")            # tv_app.c RIT_APP_STATE_WAIT_AND_START_BGM: the TV program's music
	await _frames(90)
	for i in 7:                            # fade in, shifting the scanlines each frame
		screen.set_brightness(Color.BLACK, 16.0 * (1.0 - i / 6.0))
		_crt_step()
		await get_tree().physics_frame
	text.visible = true
	var wait := 240
	_tv_tap = false
	while true:
		_crt_step()
		await get_tree().physics_frame
		if wait > 0:
			wait -= 1
			_tv_tap = false
		elif _tv_tap or Input.is_action_just_pressed("ui_accept") or Input.is_action_just_pressed("ui_cancel"):
			break
	for i in 7:
		screen.set_brightness(Color.BLACK, 16.0 * i / 6.0)
		_crt_step()
		await get_tree().physics_frame
	for l in [bg, text, crt, frame]:
		l.queue_free()

## End of the intro: remember the choices, fade out, and go to the overworld (Twinleaf Town for now; the morning in
## the room comes next).
func _finish_part_one() -> void:
	var f := FileAccess.open("user://intro.json", FileAccess.WRITE)
	f.store_string(JSON.stringify({"gender": _gender, "partner": _partner, "shiny": _shiny, "name": _player_name, "rival": _rival_name}))
	f.close()
	# the first save, so the main menu offers CONTINUE (straight to the overworld) from now on
	var sv := FileAccess.open("user://save.json", FileAccess.WRITE)
	sv.store_string(JSON.stringify({"name": _player_name, "gender": _gender, "play_seconds": 0, "badges": 0,
		"pokedex_obtained": false, "pokedex_seen": 0}))
	sv.close()
	await _fade(0, 16, 6)
	# a new story: the morning in the player's room (location.c sPlayerStartLocation: house 2F, tile (4, 6), facing up)
	Story.reset()        # with Platinum's InitNewGame flags
	var fs = load("res://scripts/field.gd")
	fs.next_map = "interiors/twinleaf_town_player_house_2f"
	fs.next_spawn = {"tile": Vector2i(4, 6), "facing": 0}
	get_tree().change_scene_to_file("res://scenes/field.tscn")

## Taps: the choice box first; during the boy / girl choice a tap on one of them picks them; any tap turns an
## ADVENTURE INFO page. (The message box handles its own taps.)
func _input(e: InputEvent) -> void:
	var tap: bool = (e is InputEventScreenTouch and e.pressed) or (e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT and not DisplayServer.is_touchscreen_available())
	if not tap:
		return
	if has_node("/root/UpdateUI"):
		var ui := get_node("/root/UpdateUI")
		if ui.get("_shade") and ui._shade.visible:
			return
	var p: Vector2 = (e.position - screen.position) / screen.scale.x
	if _choice.tap(p):
		get_viewport().set_input_as_handled()
		return
	if _naming.visible and _naming.tap(p):
		get_viewport().set_input_as_handled()
		return
	_tv_tap = true
	if not _picking:
		return
	_tap_pos = p
	if _boy.visible and _girl.visible and _girl.modulate.a > 0.9:
		_gender = "girl" if p.x < 128 else "boy"
	_picked = true
	get_viewport().set_input_as_handled()
