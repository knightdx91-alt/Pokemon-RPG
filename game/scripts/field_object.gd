class_name FieldObject
extends Sprite3D
## A person (or other billboard object) on the field: Platinum's MapObject, drawn as its 32x32 billboard sprite
## (tools/compose_npcs.py -> assets/field/npc/<name>.png: walk N, S, W, E, 4 frames each = stand, step, stand, step).
## Moves tile by tile with the movement actions of src/unk_020655F4.c (frames are DS field frames, 30 a second;
## our physics runs at 60, so each counts twice):
##   Walk{Slow,Normal,Fast}<Dir>   one tile in 16 / 8 / 4 frames      WalkOnSpot{Slow,Normal,Fast}<Dir>  turn + step in place
##   Face<Dir>                     turn at once                         Delay<N>                            wait N frames
##   EmoteExclamationMark          the "!" bubble (ov5_021F5A10.c: drawn 32 up and 1 toward the camera, rises 6, 4, 2
##                                 then falls back over 7 frames, stays 30 frames, plays SEQ_SE_DP_DECIDE)

const DS := 2
const DIRS := {"North": 0, "South": 1, "West": 2, "East": 3}
const STEP := [Vector3(0, 0, -16), Vector3(0, 0, 16), Vector3(-16, 0, 0), Vector3(16, 0, 0)]
const WALK_FRAMES := {"Slow": 16, "Normal": 8, "Fast": 4}

var local_id := ""
var tile := Vector2i.ZERO        # in the map's tile coordinates (field.gd's _tile_of)
var facing := 1                  # 0 N, 1 S, 2 W, 3 E
var feet := Vector3.ZERO         # world position of the feet
var field: Node                  # field.gd, for heights
var _anim := 0.0
var _emote: Sprite3D
var invisible := false           # no sprite (signposts: the board is in the map model)
var movement := ""               # MOVEMENT_TYPE_* from the map's events
var range := Vector2i.ZERO       # movement_range_x / _z
var home := Vector2i.ZERO
var _busy := false
var _wait := 60

static var _tex_cache := {}

## Idle life, per frame (MapObject movement types, simplified): LOOK_<DIR> stay; LOOK_AROUND turns now and then;
## WANDER_AROUND / _UP_AND_DOWN / _LEFT_AND_RIGHT take a step inside their range (movement_range_x / _z around where
## they started) every few seconds when the tile is free. Scripts take over (they call run / walk directly).
func ambient() -> void:
	if _busy or field._busy or movement == "" or movement.begins_with("MOVEMENT_TYPE_LOOK_") and movement != "MOVEMENT_TYPE_LOOK_AROUND":
		return
	_wait -= 1
	if _wait > 0:
		return
	_wait = randi_range(60, 200)
	if movement == "MOVEMENT_TYPE_LOOK_AROUND":
		facing = randi() % 4
		_draw()
		return
	var dirs := [0, 1, 2, 3]
	if movement == "MOVEMENT_TYPE_WANDER_UP_AND_DOWN":
		dirs = [0, 1]
	elif movement == "MOVEMENT_TYPE_WANDER_LEFT_AND_RIGHT":
		dirs = [2, 3]
	elif movement != "MOVEMENT_TYPE_WANDER_AROUND":
		return
	var d: int = dirs[randi() % dirs.size()]
	var nt: Vector2i = tile + [Vector2i(0, -1), Vector2i(0, 1), Vector2i(-1, 0), Vector2i(1, 0)][d]
	if absi(nt.x - home.x) > range.x or absi(nt.y - home.y) > range.y:
		facing = d
		_draw()
		return
	var c: Vector3 = field._tile_centre(nt)
	if field.blocked(c) or field._tile_of(field.pos) == nt:
		facing = d
		_draw()
		return
	_busy = true
	await walk(d, 8)
	_busy = false

func setup(gfx_name: String) -> bool:
	if not _tex_cache.has(gfx_name):
		_tex_cache[gfx_name] = load("res://assets/field/npc/%s.png" % gfx_name)
	texture = _tex_cache[gfx_name]
	if texture == null:
		return false
	region_enabled = true
	billboard = BaseMaterial3D.BILLBOARD_ENABLED
	texture_filter = BaseMaterial3D.TEXTURE_FILTER_NEAREST
	alpha_cut = SpriteBase3D.ALPHA_CUT_DISCARD
	shaded = false
	pixel_size = 1.0
	_draw()
	return true

func place(t: Vector2i, dir: int) -> void:
	tile = t
	facing = dir
	feet = field._tile_centre(t)
	feet.y = field.height_at(feet, feet.y + 16.0)
	_draw()

func _draw() -> void:
	var frame := int(_anim) % 4
	var n := 16 if texture == null else int(texture.get_width() / 32)
	var idx := mini(facing * 4 + frame, n - 1)
	region_rect = Rect2(idx * 32, 0, 32, 32)
	position = feet + Vector3(0, 16, 0)

## Run one movement list (ApplyMovement): [["WalkFastWest", 2], ["EmoteExclamationMark", 1], ...].
func run(moves: Array) -> void:
	for m in moves:
		var cmd: String = m[0]
		var count: int = int(m[1]) if m.size() > 1 else 1
		for i in count:
			await _one(cmd)

func _one(cmd: String) -> void:
	if cmd.begins_with("Delay"):
		await _frames(int(cmd.substr(5)))
		return
	if cmd == "EmoteExclamationMark":
		await emote()
		return
	if cmd.begins_with("Face"):
		facing = DIRS[cmd.substr(4)]
		_draw()
		return
	var on_spot := cmd.begins_with("WalkOnSpot")
	var rest := cmd.substr(10 if on_spot else 4)
	for sp in WALK_FRAMES:
		if rest.begins_with(sp):
			var dir: int = DIRS[rest.substr(len(sp))]
			await walk(dir, WALK_FRAMES[sp], on_spot)
			return
	push_warning("FieldObject: unknown movement " + cmd)

func walk(dir: int, frames: int, on_spot := false) -> void:
	facing = dir
	var start := feet
	var target: Vector3 = feet + (Vector3.ZERO if on_spot else STEP[dir])
	if not on_spot:
		tile += [Vector2i(0, -1), Vector2i(0, 1), Vector2i(-1, 0), Vector2i(1, 0)][dir]
	var n := frames * DS
	for i in n:
		feet = start.lerp(target, float(i + 1) / n)
		feet.y = field.height_at(feet, feet.y)
		_anim += 2.0 / n              # a 4-frame cycle every two tiles
		_draw()
		await get_tree().physics_frame
	# land on the stand frame
	_anim = float(int(round(_anim)) / 2 * 2)
	_draw()

func emote() -> void:
	if _emote == null:
		_emote = Sprite3D.new()
		_emote.texture = load("res://assets/field/npc/emote_exclamation.png")
		_emote.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		_emote.texture_filter = BaseMaterial3D.TEXTURE_FILTER_NEAREST
		_emote.alpha_cut = SpriteBase3D.ALPHA_CUT_DISCARD
		_emote.shaded = false
		_emote.pixel_size = 1.0
		_emote.offset = Vector2(0, 8)       # the model's quad stands on its origin (y 0..16)
		get_parent().add_child(_emote)
	field._sound("seq_se_dp_decide")
	_emote.visible = true
	var y := 0.0
	var v := 6.0
	while true:                             # rises and falls back: 6, 10, 12, 12, 10, 6, 0
		y += v
		_emote.position = feet + Vector3(0, 32 + y, 1)
		await _frames(1)
		if y != 0.0:
			v -= 2.0
		else:
			break
	await _frames(30)
	_emote.visible = false

func _frames(n: int) -> void:
	for i in n * DS:
		await get_tree().physics_frame
