extends "res://scripts/sv_title.gd"
## The "Pokémon" app's title: The Wayfarer's Road's Legends Z-A title layout with this app's own name and choices
## (Continue / New Game -> boy or girl -> Pallet Town, scenes/pk_field.tscn). Its save is user://pk_save.json (the app has
## its own user:// on the phone: another package).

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
	items.append(["New Game", _new_game, 0])
	_show_list(items)

func _continue() -> void:
	var f = load("res://scripts/pk_field.gd")
	f.start = {}
	get_tree().change_scene_to_file("res://scenes/pk_field.tscn")

func _new_game() -> void:
	_confirm = true
	_show_list([["Boy", func(): _go("boy"), 0], ["Girl", func(): _go("girl"), 0], ["Go back", _start, 1]])

## A new adventure: Let's Go Eevee's own start (you and Eevee); the rival's name is Let's Go's default for now.
func _go(g: String) -> void:
	Save.new_game("Red" if g == "boy" else "Elaine", g, "Trace", 133, false)
	Save.data["location"] = {"scene": "pk_field", "inside": "", "name": "Pallet Town"}
	Save.save_game()
	var f = load("res://scripts/pk_field.gd")
	f.start = {"gender": g}
	get_tree().change_scene_to_file("res://scenes/pk_field.tscn")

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
