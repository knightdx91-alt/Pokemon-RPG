class_name ScriptVM
extends RefCounted
## Runs Platinum's own event scripts (tools/compose_scripts.py -> data/scripts/<map>.json, _common.json) for the
## people and signs that have no hand port in FieldScript. Commands are the scrcmd macros as written in scripts.s;
## execution falls through labels like the bytecode. The commands the field can't do yet (battles, items, menus
## beyond yes / no, the Pokédex...) end the script cleanly where they appear (logged), so a person's scene never hangs.
##
## Variables: VAR_0x8000..0x80FF and VAR_RESULT are the script's temporaries; every other VAR_* / FLAG_* is Story's.

const TEXT_DIR := "res://data/text/"
static var _cache := {}

var fs: FieldScript
var field: Node
var map := ""                  # the map the script belongs to (its text bank, its objects)
var target: FieldObject = null # the object that was talked to
var _code: Array
var _labels: Dictionary
var _bank := ""
var _common: Dictionary
var _in_common := false
var _pc := 0
var _stack: Array = []
var _temp := {}
var _bufs := ["", "", "", "", "", "", "", ""]
var _done := false
var _locked := false

static func load_scripts(name: String) -> Dictionary:
	if not _cache.has(name):
		var path := "res://data/scripts/%s.json" % name
		_cache[name] = JSON.parse_string(FileAccess.get_file_as_string(path)) if FileAccess.file_exists(path) else {}
	return _cache[name]

static func has_label(map_name: String, label: String) -> bool:
	return load_scripts(map_name).get("labels", {}).has(label)

func _init(f: FieldScript, map_name: String) -> void:
	fs = f
	field = f.field
	map = map_name
	_common = load_scripts("_common")

## Run the script starting at `label` (in the map's file, or common's).
func run(label: String) -> void:
	var m := load_scripts(map)
	if m.get("labels", {}).has(label):
		_use(m, false)
	elif _common.get("labels", {}).has(label):
		_use(_common, true)
	else:
		push_warning("ScriptVM: no script " + label)
		return
	_pc = int(_labels[label])
	_done = false
	while not _done:
		if _pc >= _code.size():
			break
		var c: Array = _code[_pc]
		_pc += 1
		await _exec(c)
	if _locked:
		fs.close_message()
		fs.release_all()

func _use(d: Dictionary, common: bool) -> void:
	_code = d.get("code", [])
	_labels = d.get("labels", {})
	_bank = String(d.get("bank", ""))
	_in_common = common

func _jump(label: String) -> void:
	var m := load_scripts(map)
	if not _in_common and _labels.has(label):
		_pc = int(_labels[label])
	elif m.get("labels", {}).has(label):
		_use(m, false)
		_pc = int(_labels[label])
	elif _common.get("labels", {}).has(label):
		_use(_common, true)
		_pc = int(_labels[label])
	else:
		push_warning("ScriptVM: no label " + label)
		_done = true

func _call(label: String) -> void:
	_stack.append([_in_common, _pc])
	_jump(label)

func _return() -> void:
	if _stack.is_empty():
		_done = true
		return
	var r: Array = _stack.pop_back()
	_use(_common if r[0] else load_scripts(map), r[0])
	_pc = int(r[1])

# --- values --------------------------------------------------------------------------------------------------

func _is_temp(v: String) -> bool:
	return v == "VAR_RESULT" or (v.begins_with("VAR_0x8") and v.length() == 10)

func get_var(v) -> int:
	if v is int or v is float:
		return int(v)
	var s := String(v)
	if not s.begins_with("VAR_"):
		return 0
	if _is_temp(s):
		return int(_temp.get(s, 0))
	return Story.get_var(s)

func set_var(v: String, value: int) -> void:
	if _is_temp(v):
		_temp[v] = value
	else:
		Story.set_var(v, value)

func text(id: String) -> String:
	for b in [_bank, String(load_scripts(map).get("bank", "")), "common_strings"]:
		if b == "":
			continue
		var t := _bank_texts(b)
		if t.has(id):
			return _fill(String(t[id]))
	return id

static func _bank_texts(b: String) -> Dictionary:
	var key := "text:" + b
	if not _cache.has(key):
		var p := TEXT_DIR + b + ".json"
		_cache[key] = JSON.parse_string(FileAccess.get_file_as_string(p)) if FileAccess.file_exists(p) else {}
	return _cache[key]

func _fill(t: String) -> String:
	for i in _bufs.size():
		t = t.replace("{STRVAR_1 3, %d, 0}" % i, String(_bufs[i]))
	return t

func _obj(id: String) -> FieldObject:
	if id == "LOCALID_PLAYER":
		return null
	var o = field._objects.get(map + ":" + id)
	if o == null:
		o = field._objects.get(id)
	return o

## A movement list at `label`: [[action, count], ...] up to EndMovement.
func _movement(label: String) -> Array:
	var d := load_scripts(map)
	var code: Array = d.get("code", [])
	var i := int(d.get("labels", {}).get(label, -1))
	if i < 0:
		code = _common.get("code", [])
		i = int(_common.get("labels", {}).get(label, -1))
	var out := []
	while i >= 0 and i < code.size():
		var c: Array = code[i]
		if c[0] == "EndMovement":
			break
		out.append([c[0], int(c[1]) if c.size() > 1 else 1])
		i += 1
	return out

static func se_name(s: String) -> String:
	if s.begins_with("SE_CONFIRM"):
		return "seq_se_dp_select"
	return RegEx.create_from_string("_sseq(_\\d+)?$").sub(s, "").to_lower()

func _next_waits() -> bool:
	return _pc < _code.size() and String(_code[_pc][0]) in ["WaitButton", "WaitABPress", "WaitABXPadPress", "WaitABPressTime"]

# --- commands --------------------------------------------------------------------------------------------------

func _cmp(op: String, a: int, b: int) -> bool:
	match op:
		"Eq": return a == b
		"Ne": return a != b
		"Lt": return a < b
		"Le": return a <= b
		"Gt": return a > b
		"Ge": return a >= b
	return false

func _exec(c: Array) -> void:
	var cmd: String = c[0]
	if cmd.begins_with("GoToIf") or cmd.begins_with("CallIf"):
		var go := cmd.begins_with("GoTo")
		var op := cmd.substr(6)
		var yes := false
		var label := String(c[-1])
		if op == "Set" or op == "Unset":
			yes = Story.flag(String(c[1])) == (op == "Set")
		elif op in ["Eq", "Ne", "Lt", "Le", "Gt", "Ge"]:
			yes = _cmp(op, get_var(c[1]), get_var(c[2]))
		else:
			_unsupported(cmd)
			return
		if yes:
			if go:
				_jump(label)
			else:
				_call(label)
		return
	match cmd:
		"End":
			_done = true
		"Return", "ReturnCommonScript":
			_return()
		"GoTo":
			_jump(String(c[1]))
		"Call", "CallCommonScript":
			_call(String(c[1]))
		"LockAll", "Lock":
			_locked = true
			fs.lock_all()
		"ReleaseAll", "Release":
			_locked = false
			fs.release_all()
		"FacePlayer":
			if target:
				target.facing = [1, 0, 3, 2][field.facing]
				target._draw()
		"SetVar":
			set_var(String(c[1]), get_var(c[2]))
		"AddVar":
			set_var(String(c[1]), get_var(c[1]) + get_var(c[2]))
		"SubVar":
			set_var(String(c[1]), get_var(c[1]) - get_var(c[2]))
		"SetFlag":
			Story.set_flag(String(c[1]))
		"ClearFlag":
			Story.set_flag(String(c[1]), false)
		"BufferPlayerName":
			_bufs[int(c[1])] = fs.player_name()
		"BufferRivalName", "BufferCounterpartName":
			_bufs[int(c[1])] = fs.rival_name()
		"Message":
			var t := text(String(c[1]))
			if _next_waits() and not t.ends_with("\r"):
				t += "\r"
			await fs.message(t)
		"WaitButton", "WaitABPress", "WaitABXPadPress":
			pass                              # folded into the message before it
		"CloseMessage":
			fs.close_message()
		"NPCMessage", "EventMessage":
			fs.play_se("seq_se_dp_select")
			_locked = true
			fs.lock_all()
			if cmd == "NPCMessage" and target:
				target.facing = [1, 0, 3, 2][field.facing]
				target._draw()
			var t2 := text(String(c[1]))
			if not t2.ends_with("\r"):
				t2 += "\r"
			await fs.message(t2)
			fs.close_message()
			_locked = false
			fs.release_all()
		"ShowMapSign", "ShowArrowSign", "ShowLandmarkSign", "ShowScrollingSign":
			await fs.signpost(["ShowMapSign", "ShowArrowSign", "ShowLandmarkSign", "ShowScrollingSign"].find(cmd),
				text(String(c[1])), String(field._object_defs.get(target.local_id, {}).get("signpost", "")) if target else "")
		"PlaySE":
			fs.play_se(se_name(String(c[1])))
		"WaitSE":
			await fs.wait_time(20)
		"PlayFanfare":
			fs.play_fanfare(se_name(String(c[1])))
		"WaitFanfare":
			await fs.wait_fanfare()
		"PlayDefaultMusic":
			fs.play_default_music()
		"StopMusic", "FadeOutBGM":
			pass
		"SetBGM", "PlayMusic":
			fs.set_bgm(se_name(String(c[1])))
		"ApplyMovement":
			fs.apply_movement(map + ":" + String(c[1]) if String(c[1]) != "LOCALID_PLAYER" else "LOCALID_PLAYER", _movement(String(c[2])))
		"WaitMovement":
			await fs.wait_movement()
		"AddObject":
			field._show_object(map + ":" + String(c[1]), true)
		"RemoveObject":
			field._show_object(map + ":" + String(c[1]), false)
		"WaitTime":
			await fs.wait_time(int(c[1]))
		"GetPlayerMapPos":
			var t3: Vector2i = field._tile_of(field.pos)
			set_var(String(c[1]), t3.x)
			set_var(String(c[2]), t3.y)
		"GetPlayerDir":
			set_var(String(c[1]), field.facing)
		"GetPlayerGender":
			set_var(String(c[1]), 1 if field.gender == "girl" else 0)
		"ShowYesNoMenu":
			set_var(String(c[1]), await fs.yes_no())
		"SetObjectEventPos":
			var od: Dictionary = field._object_defs.get(map + ":" + String(c[1]), field._object_defs.get(String(c[1]), {}))
			if not od.is_empty():
				od["x"] = int(c[2])
				od["z"] = int(c[3])
		"SetObjectEventDir":
			var od2: Dictionary = field._object_defs.get(map + ":" + String(c[1]), field._object_defs.get(String(c[1]), {}))
			if not od2.is_empty():
				od2["initial_dir"] = String(c[2])
		"SetObjectEventMovementType", "SetSignpostCommand", "GetSignpostInput", "WaitForSignpostDone", "ScrCmd_Unused_03F":
			pass
		_:
			_unsupported(cmd)

func _unsupported(cmd: String) -> void:
	print("ScriptVM: '%s' isn't supported yet (map %s); the script stops here" % [cmd, map])
	_done = true
