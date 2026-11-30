class_name IntroView
extends SubViewport
## The title intro's 3D scene (drawn on the DS's bottom screen before Giratina appears): the Distortion
## World portal, looping, and Giratina's face, which holds its first pose until intro frame 75, then plays
## once while fading out (giratina_face.nsbma) and disappears.
##
## Intro camera, from src/applications/title_screen.c + src/camera.c:
##   - Camera_InitWithTarget(target 0,0,0, distance 160, pitch 319.94 deg, fovY 21.994 deg = HALF the angle),
##     then Camera_Move(0, 0, 37.5); position = target + (0, sin(-pitch)*d, cos(pitch)*d) for yaw 0
##   - frames 0-59: Camera_Move(0, 0, -0.625) each frame (back to the portal)
##   - from frame 250: pitch steps from 319.94 to 270.094 over 30 frames; once there the FOV narrows each
##     frame by (step >> 8) index units, step starting at ANGLE(168.75), shrinking by ANGLE(3.516) to ANGLE(22.5)

const PITCH_START := 319.94
const PITCH_END := 270.094
const DIST := 160.0
const FaceAlpha := preload("res://scripts/face_alpha.gd")

var cam: Camera3D
var portal: Node3D
var face: Node3D
var _portal_anims: Array = []   # [AnimationPlayer, name]
var _face_anims: Array = []
var _face_mats: Array[StandardMaterial3D] = []
var frame := 0
var _target := Vector3(0, 0, 37.5)
var _pitch := PITCH_START
var _fov_idx := 0               # u16 angle index of the HALF fov
var _fov_step := 0
var _face_frame := -1           # -1 = holding frame 0
var _face_done := false

static func idx(deg: float) -> int:
	return int(deg / 360.0 * 65536.0)

func _init() -> void:
	size = Vector2i(256, 192)
	transparent_bg = false
	render_target_update_mode = SubViewport.UPDATE_ALWAYS
	msaa_3d = Viewport.MSAA_2X
	own_world_3d = true

func _ready() -> void:
	cam = Camera3D.new()
	cam.keep_aspect = Camera3D.KEEP_HEIGHT
	cam.near = 1.0
	cam.far = 3000.0
	add_child(cam)
	portal = (load("res://assets/title3d/op_ana.glb") as PackedScene).instantiate()
	add_child(portal)
	face = (load("res://assets/title3d/op_kao.glb") as PackedScene).instantiate()
	add_child(face)
	_portal_anims = _players(portal)
	_face_anims = _players(face)
	for mi in face.find_children("*", "MeshInstance3D", true, false):
		var m := mi as MeshInstance3D
		for s in m.mesh.get_surface_count():
			var mat := m.get_active_material(s)
			if mat is StandardMaterial3D and str(mat.resource_name).begins_with("lambert20"):
				var copy := (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
				copy.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
				m.set_surface_override_material(s, copy)
				_face_mats.append(copy)
	var e := Environment.new()
	e.background_mode = Environment.BG_COLOR
	e.background_color = Color.BLACK
	var we := WorldEnvironment.new()
	we.environment = e
	add_child(we)
	restart()

static func _players(root: Node) -> Array:
	var out := []
	for p in root.find_children("*", "AnimationPlayer", true, false):
		for n in (p as AnimationPlayer).get_animation_list():
			out.append([p, n])
	return out

func restart() -> void:
	frame = 0
	_target = Vector3(0, 0, 37.5)
	_pitch = PITCH_START
	_fov_idx = idx(21.994)
	_fov_step = idx(168.75)
	_face_frame = -1
	_face_done = false
	face.visible = true
	_apply()

## One DS frame (TitleScreen_RenderIntroGraphics + TitleScreen_UpdateIntroCamera).
func step() -> void:
	# animations advance first, as RenderIntroGraphics does
	if _face_frame >= 0 and not _face_done:
		_face_frame += 1
		if _face_frame >= FaceAlpha.ALPHA.size():
			_face_done = true
			face.visible = false
	# camera
	if frame < 60:
		_target.z -= 0.625
	if frame == 75:
		_face_frame = 0
	if frame >= 250:
		_pitch += (PITCH_END - PITCH_START) / 30.0
		if _pitch < PITCH_END:
			_pitch = PITCH_END
			_fov_idx -= _fov_step >> 8
			_fov_step = maxi(_fov_step - idx(3.516), idx(22.5))
	frame += 1
	_apply()

func _apply() -> void:
	var p := deg_to_rad(_pitch)
	var pos := _target + Vector3(0, sin(-p) * DIST, cos(p) * DIST)
	cam.fov = float(_fov_idx) / 65536.0 * 360.0 * 2.0
	var up := Vector3.UP if absf(cos(p)) > 0.01 else Vector3(0, 0, -1)
	cam.look_at_from_position(pos, _target, up)
	for pa in _portal_anims:
		var ap: AnimationPlayer = pa[0]
		var a := ap.get_animation(pa[1])
		ap.play(pa[1]); ap.pause()
		ap.seek(fmod(frame / 60.0, maxf(a.length, 1.0 / 60.0)), true)
	var ff := maxi(_face_frame, 0)
	for fa in _face_anims:
		var ap: AnimationPlayer = fa[0]
		var a := ap.get_animation(fa[1])
		ap.play(fa[1]); ap.pause()
		ap.seek(minf(ff / 60.0, a.length), true)
	var alpha := float(FaceAlpha.ALPHA[mini(ff, FaceAlpha.ALPHA.size() - 1)]) / 31.0
	for m in _face_mats:
		m.albedo_color.a = alpha
