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
## naming screen, the friend's name, the send-off and the shrink into the room.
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
	"gender": "Are you a boy?\nOr are you a girl?",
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
	for g in ["boy", "girl"]:
		for i in 4:
			_tex["%s_%d" % [g, i]] = load("res://assets/intro/%s_%d.png" % [g, i])
			_tex["%s_dim_%d" % [g, i]] = load("res://assets/intro/%s_dim_%d.png" % [g, i])
	screen = DsScreen.new()
	_bg = screen.add_layer("bg3", _tex.room)
	_girl = screen.add_layer("bg2", null)
	_rowan = screen.add_layer("bg1", _tex.rowan)
	_boy = screen.add_layer("bg1b", null)
	_text_layer = screen.add_layer("bg0", null)
	for l in [_bg, _rowan, _boy, _girl]:
		l.visible = false
	add_child(screen)
	screen.set_brightness(Color.BLACK, 16)
	_msg = MessageBox.new()
	_msg.position = Vector2(0, 144)
	screen.add_child(_msg)
	_choice = ChoiceBox.new()
	screen.add_child(_choice)
	screen.move_child(screen.get_child(screen.get_child_count() - 3), -1)  # brightness over everything
	get_viewport().size_changed.connect(_layout)
	_layout()
	_run()

func _layout() -> void:
	var vs := get_viewport_rect().size
	var sc := minf(vs.x / 256.0, vs.y / 192.0)
	screen.scale = Vector2(sc, sc)
	screen.position = ((vs - Vector2(256.0, 192.0) * sc) / 2.0).floor()

# --- helpers --------------------------------------------------------------------------------------------

func _frames(n: int) -> void:
	for i in n:
		await get_tree().physics_frame

func _say(text: String) -> void:
	_msg.say(text)
	await _msg.finished
	_msg.close()

## Screen brightness toward black: from level a to b (0 = normal, 16 = black) over `frames` frames.
func _fade(a: float, b: float, frames: int) -> void:
	for i in frames + 1:
		screen.set_brightness(Color.BLACK, lerpf(a, b, float(i) / frames))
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
		await _move(_rowan, 48)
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
	# (Next: the personality quiz, the three partners and the Poké Ball, then "Now, a little more about you.")
	await _fade_layer(_rowan, false)           # GENDR_FADE_OUT_ROWAN
	while true:
		await _gender_choice()
		await _say(T[_gender])
		var yes := await _choose(PackedStringArray(["YES", "NO"]), 2, 3, 6, 4)
		if yes == 0:
			break
		await _fade_layer(_boy if _gender == "boy" else _girl, false)
	_finish_part_one()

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

## End of what's built: remember the choice, fade out, and go to the controls test area for now.
func _finish_part_one() -> void:
	var f := FileAccess.open("user://intro.json", FileAccess.WRITE)
	f.store_string(JSON.stringify({"gender": _gender}))
	f.close()
	await _fade(0, 16, 6)
	get_tree().change_scene_to_file("res://scenes/controls_test.tscn")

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
	if not _picking:
		return
	if _boy.visible and _girl.visible and _girl.modulate.a > 0.9:
		_gender = "girl" if p.x < 128 else "boy"
	_picked = true
	get_viewport().set_input_as_handled()
