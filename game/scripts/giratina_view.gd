class_name GiratinaView
extends SubViewport
## The title's 3D layer (main BG0, priority 1): Giratina, rendered into a 256x192 transparent viewport so
## it can sit between the bottom screen's border (BG3) and its copyright line (BG1), as on the DS.
##
## From src/applications/title_screen.c:
##   - title camera: position (-64, 192, 484) after the 60-frame move-in from (0, 192, 600), target
##     (0, 100, -18), fovY index 15.996 deg (the DS camera stores HALF the vertical angle), aspect 256:192
##   - Giratina at the origin, scale 1, its skeletal + texture animations looping one frame per frame
##   - hover: every frame giratinaHoverAngle += 2 and pos.y -= 0.3 * sin(angle * 0xFFFF / 360 as an index)
##   - light 0 white along (target - camera); light 1 from (-0.5534, 0.4768, -0.6828), grey 5/31 (it flashes
##     to 31/31 with the intro's white flashes)
## Model + animations converted from the decomp's giratina.nsbmd / .nsbca / .nsbta with apicula (0BSD).
## Lighting, texture blend, texture scrolling and colour depth follow the DS (shaders/ds_lit.gdshader); Godot
## still rasterizes it, so polygon edges are not the DS's.

const START_POS := Vector3(0, 192, 600)
const END_POS := Vector3(-64, 192, 484)
const TARGET := Vector3(0, 100, -18)
const LIGHT0 := Vector3(64, -92, -502)          # normalized(target - end position), TitleScreen_InitCoordinates
const LIGHT1 := Vector3(-0.5534, 0.4768, -0.6828)

var cam: Camera3D
var model: Node3D
var anims: Array[AnimationPlayer] = []
var look: DsLook
var _hover_angle := 0
var _hover_y := 0.0
var _move_frame := 60  # 0..60; 60 = moved in
var playing := false   # GIRATINA_ANIM_STATE_PLAY; until then it holds frame 0
var anim_frame := 0

func _init() -> void:
	size = Vector2i(256, 192)
	transparent_bg = true
	render_target_update_mode = SubViewport.UPDATE_ALWAYS
	msaa_3d = Viewport.MSAA_2X  # the DS turns 3D anti-aliasing on for this scene (G3X_AntiAlias)
	own_world_3d = true

func _ready() -> void:
	cam = Camera3D.new()
	cam.fov = 15.996 * 2.0
	cam.keep_aspect = Camera3D.KEEP_HEIGHT
	cam.near = 1.0
	cam.far = 3000.0
	add_child(cam)
	model = (load("res://assets/title3d/title_gira.glb") as PackedScene).instantiate()
	add_child(model)
	for p in model.find_children("*", "AnimationPlayer", true, false):
		var ap := p as AnimationPlayer
		anims.append(ap)
		for n in ap.get_animation_list():
			ap.get_animation(n).loop_mode = Animation.LOOP_LINEAR
	# DS lighting from the NSBMD's materials (ds_look.gd). Light 0: white along the title camera's view;
	# light 1: white (31/31) from the intro's last flash on and in the live title (TitleScreen_RenderMain).
	look = DsLook.new(model, "giratina")
	look.set_lights([LIGHT0, LIGHT1], [Vector3.ONE, Vector3.ONE])
	_place_camera()

## Restart the title camera's move-in (frame 0 of INTRO_STATE_MOVE_IN_TITLE_CAMERA).
func start_move_in() -> void:
	_move_frame = 0
	_place_camera()

func finish_move_in() -> void:
	_move_frame = 60
	_place_camera()

func _place_camera() -> void:
	var t := _move_frame / 60.0
	cam.look_at_from_position(START_POS.lerp(END_POS, t), TARGET, Vector3.UP)

func _physics_process(_d: float) -> void:
	if playing:
		anim_frame += 1
	for ap in anims:
		for n in ap.get_animation_list():
			var a := ap.get_animation(n)
			ap.play(n); ap.pause()
			ap.seek(fmod(anim_frame / 60.0, maxf(a.length, 1.0 / 60.0)), true)
	look.set_frame(anim_frame)
	if _move_frame < 60:
		_move_frame += 1
		_place_camera()
	_hover_angle = (_hover_angle + 2) % 360
	var idx := (_hover_angle * 0xFFFF) / 360          # the decomp's (buggy) degrees-as-index conversion
	var deg := float(idx) / 65536.0 * 360.0
	_hover_y -= 0.3 * sin(deg_to_rad(deg))
	model.position.y = _hover_y
