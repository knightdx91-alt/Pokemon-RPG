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
	var items: Array = []
	if Save.has_save() and Save.load_game() and String((Save.data.get("location", {}) as Dictionary).get("scene", "")) == "pk_field":
		items.append(["Continue  ·  %s  ·  %s" % [String(Save.data.get("name", "")), Save.play_time()], _continue, 1])
		# the region kit's first Johto stretch (tools/kit/compose_region.py), until a way there exists in the world
		if JOHTO_PREVIEW and FileAccess.file_exists(PkAssets.dir() + "johto/index.json"):
			var here := String((Save.data.get("location", {}) as Dictionary).get("region", "world"))
			items.append(["Back to Kanto" if here == "johto" else "Visit Johto (preview)", _travel, 0])
	items.append(["New Game", _new_game, 0])
	if FileAccess.file_exists(PkAssets.dir() + "manifest.json"):
		items.append(["Copy the game to another device", _copy, 0])
	_show_list(items)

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
	_start()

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
