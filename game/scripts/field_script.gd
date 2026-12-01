class_name FieldScript
extends Node
## Map scripts: Platinum's event scripts (res/field/maps/<map>/scripts.s + init.s), ported by hand command for command
## onto a small runtime whose calls are named after the scrcmd macros (LockAll, Message, ApplyMovement, WaitMovement,
## AddObject, ...). Text comes from the decomp's banks (tools/compose_text.py -> data/text/) and The Last Order's
## new lines (data/text/the_last_order_*.json, from the Books repo's text plan).
## Triggers, as in the game: OnFrame tables (init.s: a script runs once when a variable matches), coord events
## (stepping onto a tile while a variable matches), talking to an object (A / tap facing it).
##
## Port changes (owner / text plan): the TV news (text plan §2.6) follows Platinum's TV lines; Barry adds one box about
## the Raichu before "So, if we ask him...". Mom's "Don't go into the tall grass... you don't [have a Pokémon]" (the
## 1F door-mat coord event TwinleafTownPlayerHouse1F_CoordEvent_DontGoIntoTallGrass) is CUT (owner, 1 Dec 2026): the
## player already has a partner from the intro. Never port it.

var field: Node
var _texts := {}
var _moving := 0
var _fanfare: AudioStreamPlayer
var running := false

func _init(f: Node) -> void:
	field = f

# --- the runtime (scrcmd) --------------------------------------------------------------------------------------

func text(bank: String, id: String) -> String:
	if not _texts.has(bank):
		_texts[bank] = JSON.parse_string(FileAccess.get_file_as_string("res://data/text/%s.json" % bank))
	return String(_texts[bank].get(id, id))

## Buffer N = what {STRVAR_1 3, N, 0} prints (BufferPlayerName N / BufferRivalName N).
func fill(t: String, bufs: Array) -> String:
	for i in bufs.size():
		t = t.replace("{STRVAR_1 3, %d, 0}" % i, String(bufs[i]))
	return t

## Message: print in the field's message box. A message ending in \r waits for a tap (the ▼); one that doesn't
## returns once it's printed (the box stays up until the next message or CloseMessage).
func message(t: String) -> void:
	var box: MessageBox = field._msg
	var waits := t.ends_with("\r")
	if waits:
		t = t.substr(0, t.length() - 1)
	box.wait_at_end = waits
	box.say(t)
	await box.finished

func close_message() -> void:
	field._msg.close()
	field._msg.wait_at_end = true

func lock_all() -> void:
	running = true
	field._busy = true

func release_all() -> void:
	running = false
	field._busy = false

func wait_time(frames: int) -> void:
	for i in frames * 2:
		await field.get_tree().physics_frame

func obj(id: String) -> FieldObject:
	var o = field._objects.get(id)
	if o == null and id.contains(":"):
		o = field._objects.get(id.get_slice(":", 1))
	return o

## ApplyMovement (starts; WaitMovement waits for every one started).
func apply_movement(id: String, moves: Array) -> void:
	_moving += 1
	if id == "LOCALID_PLAYER":
		await _player_run(moves)
	else:
		var o := obj(id)
		if o:
			await o.run(moves)
	_moving -= 1

func wait_movement() -> void:
	while _moving > 0:
		await field.get_tree().physics_frame

func add_object(id: String) -> void:
	field._show_object(id, true)

func remove_object(id: String) -> void:
	field._show_object(id, false)

func play_se(sname: String) -> void:
	field._sound(sname)

## SetBGM (the music stays until PlayDefaultMusic / FadeToDefaultMusic).
func set_bgm(seq: String, volume := 127) -> void:
	field.music_hold = true
	Music.play(seq, volume)

func play_default_music() -> void:
	field.music_hold = false
	field.update_music()

## A fanfare pauses the music and plays over it (PlayFanfare / WaitFanfare); the music carries on afterwards.
func play_fanfare(sname: String) -> void:
	Music.pause(true)
	if _fanfare == null:
		_fanfare = AudioStreamPlayer.new()
		field.add_child(_fanfare)
	_fanfare.stream = load("res://assets/sound/se/%s.wav" % sname)
	_fanfare.play()

func wait_fanfare() -> void:
	while _fanfare and _fanfare.playing:
		await field.get_tree().physics_frame
	Music.pause(false)

func player_name() -> String:
	return field.player_name

func rival_name() -> String:
	return field.rival_name

func _player_run(moves: Array) -> void:
	for m in moves:
		var cmd: String = m[0]
		for i in (int(m[1]) if m.size() > 1 else 1):
			if cmd.begins_with("Delay"):
				await wait_time(int(cmd.substr(5)))
			elif cmd.begins_with("Face"):
				field.facing = FieldObject.DIRS[cmd.substr(4)]
			else:
				var on_spot := cmd.begins_with("WalkOnSpot")
				var rest := cmd.substr(10 if on_spot else 4)
				for sp in FieldObject.WALK_FRAMES:
					if rest.begins_with(sp):
						var dir: int = FieldObject.DIRS[rest.substr(len(sp))]
						field.facing = dir
						var target: Vector3 = field.pos if on_spot else field._tile_centre(field._tile_of(field.pos) + field.DIRS[dir])
						await field._walk_to(target, FieldObject.WALK_FRAMES[sp], false)

# --- triggers --------------------------------------------------------------------------------------------------

## OnTransition scripts (init.s), run as the map loads. True = the script chose the music itself.
func on_transition(map: String) -> bool:
	match map:
		"twinleaf_town_player_house_2f":
			if Story.get_var("VAR_PLAYER_HOUSE_SPECIAL_PROGRAM_STATE") == 0:
				set_bgm("SEQ_TV_HOUSOU", 50)     # SetInitialVolumeForSequence SEQ_TV_HOUSOU 50 (the TV in the room)
				return true
	return false

## After the map has loaded and the arrival sequence is done: the OnFrame table.
func on_frame(map: String) -> void:
	match map:
		"twinleaf_town_player_house_2f":
			if Story.get_var("VAR_PLAYER_HOUSE_SPECIAL_PROGRAM_STATE") == 0:
				await house2f_conclude_special_program()
		"twinleaf_town_player_house_1f":
			if Story.get_var("VAR_PLAYER_HOUSE_STATE") == 0:
				await house1f_rival_already_left()

## A coord event's script (field.gd checks the tile and the variable from map.json coord_events).
func coord(script: String) -> void:
	match script:
		"TwinleafTownPlayerHouse2F_CoordEvent_RivalNorth": await house2f_rival(0)
		"TwinleafTownPlayerHouse2F_CoordEvent_RivalWest": await house2f_rival(1)
		"TwinleafTownPlayerHouse2F_CoordEvent_RivalEast": await house2f_rival(2)
		"TwinleafTownPlayerHouse2F_CoordEvent_RivalSouth": await house2f_rival(3)

## Talking to an object (its script name from map.json objects): a hand port if there is one, else Platinum's own
## script through the interpreter (the script's map: the object's own, or for a copied sign the map it was copied from).
func talk(script: String, o: FieldObject, map: String) -> void:
	match script:
		"TwinleafTownPlayerHouse1F_Mom":
			await house1f_mom(o)
		_:
			var vm := ScriptVM.new(self, map)
			vm.target = o
			await vm.run(script)

## Run one of Platinum's scripts through the interpreter (coord events / OnFrame of maps without a hand port).
func run_platinum(map: String, script: String) -> void:
	var vm := ScriptVM.new(self, map)
	await vm.run(script)

## ShowMapSign / ShowArrowSign / ShowLandmarkSign / ShowScrollingSign (signpost.c, render_window.c): the sign's window
## slides up from 48 px below (16 a frame), map / arrow / landmark text appears at once, the scrolling sign's prints;
## a tap closes it and it slides back down. Pictures: the object's `signpost` (city_map_<town>_NCGR, route_map_NN_NCGR).
static var _sign_meta := {}
func signpost(type: int, t: String, picture: String) -> void:
	if _sign_meta.is_empty():
		_sign_meta = JSON.parse_string(FileAccess.get_file_as_string("res://assets/signs/signs.json"))
	var m: Dictionary = _sign_meta[str(type)]
	var pic: Texture2D = null
	if type <= 1 and picture != "":
		var n := picture.trim_suffix("_NCGR").replace("city_map_", "city_").replace("route_map_", "route_")
		if ResourceLoader.exists("res://assets/signs/%s.png" % n):
			pic = load("res://assets/signs/%s.png" % n)
	var box: MessageBox = field._msg
	lock_all()
	await box.set_style("res://assets/signs/frame_%d.png" % type, int(m.win[0]), int(m.win[1]),
		Color8(m.fill[0], m.fill[1], m.fill[2]), Color8(m.fg[0], m.fg[1], m.fg[2]), Color8(m.shadow[0], m.shadow[1], m.shadow[2]),
		pic, Vector2(16, 8))
	box.instant = type != 3
	var base: Vector2 = box.position
	var px: float = box.scale.y
	box.position = base + Vector2(0, 48 * px)
	box.wait_at_end = true
	box.say(t.trim_suffix("\r"))
	for i in 3:
		box.position = base + Vector2(0, (32 - 16 * i) * px)
		await wait_time(1)
	box.position = base
	await box.finished
	box.visible = true
	for i in 3:
		box.position = base + Vector2(0, 16 * (i + 1) * px)
		await wait_time(1)
	box.close()
	box.position = base
	box.instant = false
	await box.set_style()
	release_all()

## ShowYesNoMenu: Platinum's YES / NO list (MENU_YES 0, MENU_NO 1); B = NO.
func yes_no() -> int:
	var ch: ChoiceBox = field._choice
	ch.bottom = 144
	ch.open(PackedStringArray(["YES", "NO"]), 0, 0, 0, 0, true)
	var r: int = await ch.chosen
	return 0 if r == 0 else 1

# --- Twinleaf Town, player's house 2F ----------------------------------------------------------------------------

const B2F := "twinleaf_town_player_house_2f"
const B1F := "twinleaf_town_player_house_1f"
const NEWS := "the_last_order_morning"

func house2f_conclude_special_program() -> void:
	lock_all()
	Story.set_var("VAR_PLAYER_HOUSE_SPECIAL_PROGRAM_STATE", 1)
	await message(text(B2F, "TwinleafTownPlayerHouse2F_Text_ConcludesSpecialProgram"))
	play_fanfare("seq_tv_end")
	await message(text(B2F, "TwinleafTownPlayerHouse2F_Text_SeeYouNextWeek"))
	await wait_fanfare()
	# The Last Order: the morning news (text plan §2.6)
	await message(text(NEWS, "Morning_Text_TheNews"))
	close_message()
	play_default_music()
	release_all()

const H2_ENTER := [["WalkFastWest", 2], ["EmoteExclamationMark"], ["Delay8"]]
const H2_APPROACH_PLAYER := [
	[["WalkFastWest"], ["WalkFastSouth"], ["WalkFastWest", 2]],
	[["WalkFastWest"], ["WalkFastSouth", 2], ["WalkFastWest", 3]],
	[["WalkFastSouth", 2], ["WalkFastWest", 2]],
	[["WalkFastWest"], ["WalkFastSouth", 3], ["WalkFastWest", 2]]]
const H2_PLAYER_FACE := [[["Delay8"], ["Delay4"], ["WalkOnSpotNormalEast"]], [["Delay8", 2], ["WalkOnSpotNormalEast"]], [],
	[["Delay8", 2], ["WalkOnSpotNormalEast"]]]
const H2_EXCLAIM := [["EmoteExclamationMark"], ["Delay8"]]
const H2_APPROACH_PC := [
	[["WalkFastSouth"], ["WalkFastWest", 4], ["WalkFastNorth"]],
	[["WalkFastNorth"], ["WalkFastWest", 3], ["WalkOnSpotFastNorth"]],
	[["WalkFastNorth"], ["WalkFastWest", 5], ["WalkOnSpotFastNorth"]],
	[["WalkFastNorth"], ["WalkFastWest", 4], ["WalkFastNorth"]]]
const H2_PLAYER_WATCH_PC := [[["Delay8", 2], ["WalkOnSpotFastWest"]], [["Delay8"], ["WalkOnSpotNormalWest"]],
	[["Delay8"], ["WalkOnSpotNormalWest"]], [["Delay8", 2], ["WalkOnSpotFastWest"]]]
const H2_TURN_BACK := [["WalkOnSpotNormalEast"]]
const H2_BACK_TO_PLAYER := [
	[["WalkFastEast", 2]],
	[["WalkFastEast"], ["WalkFastSouth"], ["WalkOnSpotFastEast"]],
	[["WalkFastEast"], ["WalkFastSouth"], ["WalkFastEast", 2]],
	[["WalkFastEast"], ["WalkFastSouth", 2], ["WalkFastEast"]]]
const H2_LEAVE := [
	[["WalkFastSouth"], ["WalkFastEast", 3], ["WalkFastNorth", 2], ["WalkFastEast", 4]],
	[["WalkFastNorth"], ["WalkFastEast", 4], ["WalkFastNorth"], ["WalkFastEast", 3]],
	[["WalkFastNorth"], ["WalkFastEast", 2], ["WalkFastNorth"], ["WalkFastEast", 3]],
	[["WalkFastNorth"], ["WalkFastEast", 3], ["WalkFastNorth", 2], ["WalkFastEast", 3]]]
const H2_PLAYER_WATCH_LEAVE := [["Delay8"], ["WalkOnSpotNormalEast"]]

func house2f_rival(side: int) -> void:
	lock_all()
	Story.set_flag("FLAG_HIDE_TWINLEAF_TOWN_PLAYER_HOUSE_2F_RIVAL", false)
	add_object("LOCALID_RIVAL")
	apply_movement("LOCALID_RIVAL", H2_ENTER)
	await wait_movement()
	set_bgm("SEQ_THE_RIV")           # CommonScript_SetRivalBGM
	await message(fill(text(B2F, "TwinleafTownPlayerHouse2F_Text_ThereYouAre"), [rival_name()]))
	close_message()
	if not H2_PLAYER_FACE[side].is_empty():
		apply_movement("LOCALID_PLAYER", H2_PLAYER_FACE[side])
	apply_movement("LOCALID_RIVAL", H2_APPROACH_PLAYER[side])
	await wait_movement()
	# The Last Order: one box about the Raichu before "So, if we ask him..." (text plan §2.6)
	var t := fill(text(B2F, "TwinleafTownPlayerHouse2F_Text_ProfRowanWouldGivePokemon"), [rival_name(), player_name()])
	var cut := t.find("So, if we ask him")
	if cut > 0:
		t = t.substr(0, cut) + text(NEWS, "Morning_Text_BarryRaichu") + t.substr(cut)
	await message(t)
	close_message()
	apply_movement("LOCALID_RIVAL", H2_EXCLAIM)
	await wait_movement()
	apply_movement("LOCALID_PLAYER", H2_PLAYER_WATCH_PC[side])
	apply_movement("LOCALID_RIVAL", H2_APPROACH_PC[side])
	await wait_movement()
	await message(text(B2F, "TwinleafTownPlayerHouse2F_Text_IsThisANewPC"))
	close_message()
	apply_movement("LOCALID_RIVAL", H2_TURN_BACK)
	await wait_movement()
	await message(fill(text(B2F, "TwinleafTownPlayerHouse2F_Text_WhereWasI"), [rival_name()]))
	close_message()
	apply_movement("LOCALID_RIVAL", H2_BACK_TO_PLAYER[side])
	await wait_movement()
	await message(fill(text(B2F, "TwinleafTownPlayerHouse2F_Text_SeeProfRowanAndGetPokemon"), [rival_name(), player_name()]))
	close_message()
	apply_movement("LOCALID_PLAYER", H2_PLAYER_WATCH_LEAVE)
	apply_movement("LOCALID_RIVAL", H2_LEAVE[side])
	await wait_movement()
	play_se("seq_se_dp_kaidan2")
	remove_object("LOCALID_RIVAL")
	play_default_music()             # CommonScript_FadeToDefaultMusic_2 (FadeOutBGM 0, 30)
	await wait_time(45)       # WaitSE SEQ_SE_DP_KAIDAN2 (1.5 s)
	Story.set_flag("FLAG_HIDE_TWINLEAF_TOWN_PLAYER_HOUSE_2F_RIVAL", true)
	Story.set_var("VAR_PLAYER_HOUSE_RIVAL_STATE", 1)
	release_all()

# --- Twinleaf Town, player's house 1F ----------------------------------------------------------------------------

func house1f_rival_already_left() -> void:
	lock_all()
	apply_movement("LOCALID_PLAYER", [["Delay4"], ["WalkOnSpotNormalSouth"]])
	apply_movement("LOCALID_PLAYER_HOUSE_MOM", [["WalkOnSpotNormalNorth"], ["EmoteExclamationMark"], ["Delay8"],
		["WalkNormalNorth"], ["WalkNormalEast", 3], ["WalkNormalNorth", 3]])
	await wait_movement()
	Story.set_flag("FLAG_TALKED_TO_MOM")
	await message(fill(text(B1F, "TwinleafTownPlayerHouse1F_Text_RivalAlreadyLeft"), [player_name(), rival_name()]))
	close_message()
	await wait_time(15)
	apply_movement("LOCALID_PLAYER_HOUSE_MOM", [["WalkNormalSouth", 2], ["WalkNormalWest", 3], ["WalkNormalSouth", 2],
		["WalkOnSpotNormalNorth"]])
	await wait_movement()
	Story.set_var("VAR_PLAYER_HOUSE_STATE", 1)
	release_all()

## TwinleafTownPlayerHouse1F_Mom, the branches reachable before the briefcase (later states come with the story).
func house1f_mom(o: FieldObject) -> void:
	play_se("seq_se_dp_select")     # PlaySE SE_CONFIRM_sseq_3 (= SEQ_SE_DP_SELECT, the 4th sequence using SE_CONFIRM.sseq)
	lock_all()
	o.facing = [1, 0, 3, 2][field.facing]      # FacePlayer
	o._draw()
	var t := ""
	if Story.get_var("VAR_PLAYER_HOUSE_STATE") >= 2:
		t = fill(text(B1F, "TwinleafTownPlayerHouse1F_Text_YouTakeCareNow"), [player_name()])
	elif Story.flag("FLAG_TALKED_TO_MOM"):
		t = fill(text(B1F, "TwinleafTownPlayerHouse1F_Text_KnowHowImpatientRivalIs"), [rival_name()])
	else:
		Story.set_flag("FLAG_TALKED_TO_MOM")
		t = fill(text(B1F, "TwinleafTownPlayerHouse1F_Text_RivalAlreadyLeft"), [player_name(), rival_name()])
	if t.ends_with("\r"):
		t = t.substr(0, t.length() - 1)
	field._msg.wait_at_end = true          # WaitButton
	field._msg.say(t)
	await field._msg.finished
	close_message()
	release_all()
