extends "res://scripts/sv_title.gd"
## The "Pokémon" app's title: The Wayfarer's Road's Legends Z-A title layout with this app's own name and choices
## (Continue -> scenes/pk_field.tscn; New Game -> Oak's opening, scenes/pk_intro.tscn). Its save is user://pk_save.json (the app has
## its own user:// on the phone: another package).

## Johto's title entry stays off until the owner signs off its look (13 Dec 2026: the 0.1.15 preview didn't look right).
const JOHTO_PREVIEW := true

func _ready() -> void:
	super._ready()
	var old := _logo
	_logo = PkLogo.new()
	_logo.position = old.position
	old.get_parent().add_child(_logo)
	old.queue_free()

func _start() -> void:
	ZaMenu.sfx("PLAY_UI_TITLE_OPEN" if not _started else "PLAY_UI_COMMON_CANCEL")
	_started = true
	_confirm = false
	_press.visible = false
	var tw := create_tween()
	tw.tween_property(_logo, "position:y", H * 0.17, 0.35).set_trans(Tween.TRANS_CUBIC)
	tw.parallel().tween_property(_logo, "scale", Vector2(0.62, 0.62), 0.35)
	PkNet.mode = ""
	# owner, 14 Dec 2026: Offline (the game as it was) and Online (Family / Open servers, tools/pokemon/multiplayer.md)
	_show_list([["Play offline", _offline, 0], ["Play online", _online, 0]])

func _has_save() -> bool:
	return Save.has_save() and Save.load_game() and String((Save.data.get("location", {}) as Dictionary).get("scene", "")) == "pk_field"

func _offline() -> void:
	PkNet.mode = ""
	var items: Array = []
	if _has_save():
		items.append(["Continue  ·  %s  ·  %s" % [String(Save.data.get("name", "")), Save.play_time()], _continue, 1])
	items.append(["New Game", _new_game, 0])
	items.append(["More…", _more, 0])
	_show_list(items)

func _more() -> void:
	var items: Array = []
	# the region kit's first Johto stretch (tools/kit/compose_region.py), until a way there exists in the world
	if JOHTO_PREVIEW and _has_save() and FileAccess.file_exists(PkAssets.dir() + "johto/index.json"):
		var here := String((Save.data.get("location", {}) as Dictionary).get("region", "world"))
		items.append(["Back to Kanto" if here == "johto" else "Visit Johto (preview)", _travel, 0])
	if FileAccess.file_exists(PkAssets.dir() + "manifest.json"):
		items.append(["Copy the game to another device", _copy, 0])
	items.append(["Back", _offline, 0])
	_show_list(items)

func _online() -> void:
	if not _has_save():
		_show_list([["Start a game offline first", _offline, 0], ["Back", _start, 0]])
		return
	_show_list([["Family server", _family, 0], ["Open server", _open_server, 0], ["Back", _start, 0]])

func _open_server() -> void:
	PkNet.mode = "open"
	_continue()

## The family code: typed once (the phone's keyboard), kept on this device only if asked.
func _family() -> void:
	var saved := PkNet.remembered_code()
	if saved != "":
		PkNet.code = saved
		PkNet.mode = "family"
		_continue()
		return
	var cl := CanvasLayer.new()
	cl.layer = 15
	add_child(cl)
	var bg := ColorRect.new()
	bg.color = Color(0.06, 0.08, 0.15, 0.9)
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	cl.add_child(bg)
	var vp := get_viewport().get_visible_rect().size
	var box := VBoxContainer.new()
	box.custom_minimum_size = Vector2(minf(vp.x * 0.8, 760), 0)
	box.position = Vector2((vp.x - box.custom_minimum_size.x) * 0.5, vp.y * 0.22)
	box.add_theme_constant_override("separation", 22)
	cl.add_child(box)
	var l := Label.new()
	l.text = "Family code"
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	l.add_theme_font_size_override("font_size", 40)
	box.add_child(l)
	var le := LineEdit.new()
	le.secret = true
	le.custom_minimum_size = Vector2(0, 76)
	le.add_theme_font_size_override("font_size", 34)
	le.placeholder_text = "Type the code"
	box.add_child(le)
	var rem := CheckButton.new()
	rem.text = "Remember on this device"
	rem.add_theme_font_size_override("font_size", 28)
	box.add_child(rem)
	var row := HBoxContainer.new()
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	row.add_theme_constant_override("separation", 24)
	box.add_child(row)
	var res := {"ok": false, "done": false}
	for pair in [["Join", true], ["Back", false]]:
		var b := Button.new()
		b.text = pair[0]
		b.custom_minimum_size = Vector2(220, 72)
		b.add_theme_font_size_override("font_size", 30)
		var yes: bool = pair[1]
		b.pressed.connect(func():
			res.ok = yes
			res.done = true)
		row.add_child(b)
	le.text_submitted.connect(func(_x):
		res.ok = true
		res.done = true)
	le.grab_focus()
	if DisplayServer.has_feature(DisplayServer.FEATURE_VIRTUAL_KEYBOARD):
		DisplayServer.virtual_keyboard_show("", Rect2(), DisplayServer.KEYBOARD_TYPE_PASSWORD, 32)
	while not res.done and is_inside_tree():
		await get_tree().process_frame
	if DisplayServer.has_feature(DisplayServer.FEATURE_VIRTUAL_KEYBOARD):
		DisplayServer.virtual_keyboard_hide()
	var c := le.text.strip_edges()
	cl.queue_free()
	if not res.ok or c == "":
		_online()
		return
	PkNet.code = c
	if rem.button_pressed:
		PkNet.remember_code(c)
	PkNet.mode = "family"
	_continue()

func _continue() -> void:
	var f = load("res://scripts/pk_field.gd")
	f.start = {}
	get_tree().change_scene_to_file("res://scenes/pk_field.tscn")

func _travel() -> void:
	var here := String((Save.data.get("location", {}) as Dictionary).get("region", "world"))
	var f = load("res://scripts/pk_field.gd")
	f.start = {"gender": String(Save.data.get("gender", "boy")), "map": "world", "region": "world" if here == "johto" else "johto"}
	get_tree().change_scene_to_file("res://scenes/pk_field.tscn")

## For a device with no internet (owner, 14 Dec 2026): the app + every game file into Download (pk_transfer_ui.gd).
func _copy() -> void:
	var ui = load("res://scripts/pk_transfer_ui.gd").new()
	add_child(ui)
	await ui.closed
	_more()

func _new_game() -> void:
	# Let's Go's own opening: Professor Oak, your look, your name, your rival's (scenes/pk_intro.tscn)
	get_tree().change_scene_to_file("res://scenes/pk_intro.tscn")

class PkLogo extends Node2D:
	func _draw() -> void:
		var f: Font = ZaFont.by_name("system32_bold_jpn.fcpx").vec
		var big := "POKéMON"
		var bs := 170
		var w := f.get_string_size(big, HORIZONTAL_ALIGNMENT_LEFT, -1, bs).x
		for k in range(6, 0, -1):
			draw_string_outline(f, Vector2(-w * 0.5, 40), big, HORIZONTAL_ALIGNMENT_LEFT, -1, bs, k * 7, Color(0.16, 0.36, 0.75, 0.06 * (7 - k)))
		draw_string_outline(f, Vector2(-w * 0.5, 40), big, HORIZONTAL_ALIGNMENT_LEFT, -1, bs, 14, Color(0.16, 0.3, 0.66))
		draw_string(f, Vector2(-w * 0.5, 40), big, HORIZONTAL_ALIGNMENT_LEFT, -1, bs, Color(1.0, 0.82, 0.1))
		var sub := "KANTO"
		var sw := f.get_string_size(sub, HORIZONTAL_ALIGNMENT_LEFT, -1, 56).x
		draw_string(f, Vector2(-sw * 0.5, 130), sub, HORIZONTAL_ALIGNMENT_LEFT, -1, 56, Color.WHITE)
