extends Node3D
## The "Pokémon" app's new game: Let's Go's own opening (common/opening_demo + strinput, word for word, from story.json
## "intro"): Professor Oak's welcome, what you look like, your name, your rival's name, "Let's go!". Shown on Legends Z-A's
## talk window with Oak's Let's Go model. OURS: the stage (a plain bright room, Let's Go draws a white void), the partner
## choice (Let's Go is one game per partner; this app offers both, with a line of our own), the phone's keyboard for names
## (as Wayfarer's intro: Z-A's settings card shows what's typed). Then you wake up in your room upstairs and the rival
## comes up (main_event_0010, story.json "morning"), as in Let's Go.

const BED := [65.5, 0.0, 6.0]          # your room (t001r01's upstairs floor, x 60-69, z 1-7): open floor south of the TV table
const OAK := "Professor Oak"

var A: PkAssets
var _t := {}                           # intro lines by Let's Go label
var _morning: Array = []
var _msg: ZaMsgBox
var _ui: CanvasLayer
var _fade: ColorRect
var _tapped := false
var _tap_at := Vector2(-1, -1)
var _done := false
var _menu: ZaContextMenu = null
var _stage := {}                       # name -> {node, anim}
var cam: Camera3D
var gender := "boy"
var pname := ""
var rival := ""
var partner := 133

const DOME_SHADER := """
shader_type spatial;
render_mode unshaded, cull_front, depth_draw_never, fog_disabled;
varying vec3 dir;
void vertex() { dir = normalize(VERTEX); }
void fragment() {
	vec3 navy = vec3(0.0, 0.062, 0.193);
	vec3 teal = vec3(0.0, 0.354, 0.393);
	vec3 blue = vec3(0.0, 0.174, 1.0);
	float h = clamp(dir.y, -0.2, 1.0);
	vec3 c = mix(teal, navy, smoothstep(-0.05, 0.75, h));
	float a = atan(dir.x, dir.z);
	float bands = pow(0.5 + 0.5 * sin(a * 7.0 + dir.y * 3.0), 6.0) * smoothstep(0.7, 0.05, abs(h - 0.18));
	c += blue * bands * 0.12;
	c += teal * 0.35 * smoothstep(0.25, 0.0, abs(h));        // a glow along the horizon
	ALBEDO = c;
}
"""

const FLOOR_SHADER := """
shader_type spatial;
render_mode cull_disabled, depth_draw_opaque, fog_disabled;
varying vec3 wp;
void vertex() { wp = VERTEX; }
void fragment() {
	vec3 navy = vec3(0.0, 0.062, 0.193);
	vec3 teal = vec3(0.0, 0.354, 0.393);
	vec3 mint = vec3(0.417, 1.0, 0.479);
	float r = length(wp.xz);
	vec3 pad = mix(teal * 0.9, mint, 0.5);                    // the disc: mint at Alpha_Multiply 0.5 over the teal
	float fade = smoothstep(7.5, 2.5, r);
	ALBEDO = mix(mix(teal, navy, 0.35), pad, fade);
	ROUGHNESS = 1.0;
	SPECULAR = 0.0;
}
"""

func _ready() -> void:
	A = PkAssets.new()
	add_child(A)
	TouchControls.enabled = false
	_ui = CanvasLayer.new()
	_ui.layer = 4
	add_child(_ui)
	_msg = ZaMsgBox.new()
	_msg.visible = false
	_ui.add_child(_msg)
	var top := CanvasLayer.new()
	top.layer = 10
	add_child(top)
	_fade = ColorRect.new()
	_fade.color = Color.BLACK
	_fade.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_fade.set_anchors_preset(Control.PRESET_FULL_RECT)
	top.add_child(_fade)
	await A.load_manifest()
	await A.fetch(["story.json", "chara/"])
	var j = JSON.parse_string(FileAccess.get_file_as_string(A.path("story.json")))
	if typeof(j) == TYPE_DICTIONARY:
		_t = j.get("intro", {})
		_morning = j.get("morning", [])
	_build()
	_run()

func _build() -> void:
	# the set: Let's Go's own game-start backdrop (demo sd9030_gamestart, sd9030_BG01: a sky dome and a floor disc drawn
	# by its effect shader FxMulti01, which isn't decoded). Rebuilt from that model's own colours: the dome runs from
	# ConstantColor01 (deep navy) overhead to ConstantColor02 (teal) at the horizon with soft light bands in
	# ConstantColor04, the floor disc is ConstantColor01 of its floor material (mint) at Alpha_Multiply 0.5, fading out at
	# its rim. The colours are linear in the file. OURS: the bands' shape, the disc's size.
	var env := WorldEnvironment.new()
	var e := Environment.new()
	e.background_mode = Environment.BG_COLOR
	e.background_color = Color(0.0, 0.062, 0.193).linear_to_srgb()
	# lit as the field is (pk_field): no ambient light, Let's Go's toon materials carry their own shadow colour; the old
	# bright ambient + pale backdrop washed Oak and Pikachu out to white (owner's shots)
	e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	e.ambient_light_color = Color.BLACK
	e.ambient_light_energy = 0.0
	e.reflected_light_source = Environment.REFLECTION_SOURCE_DISABLED
	e.tonemap_mode = Environment.TONE_MAPPER_LINEAR
	env.environment = e
	add_child(env)
	var sun := DirectionalLight3D.new()
	# from in front, up and to one side, so faces are lit and shadows fall behind (OURS: the field's own sun comes from
	# behind this stage's camera)
	sun.transform = Transform3D(Basis.looking_at(Vector3(0.45, -0.75, -0.55).normalized(), Vector3.UP), Vector3.ZERO)
	sun.shadow_enabled = true
	sun.directional_shadow_mode = DirectionalLight3D.SHADOW_ORTHOGONAL
	sun.directional_shadow_max_distance = 12.0
	sun.shadow_blur = 2.0
	add_child(sun)
	var dome := MeshInstance3D.new()
	var sm := SphereMesh.new()
	sm.radius = 60.0
	sm.height = 120.0
	sm.flip_faces = true
	dome.mesh = sm
	dome.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var dmat := ShaderMaterial.new()
	dmat.shader = Shader.new()
	dmat.shader.code = DOME_SHADER
	dome.material_override = dmat
	add_child(dome)
	var floor_ := MeshInstance3D.new()
	var pm := PlaneMesh.new()
	pm.size = Vector2(24, 24)
	floor_.mesh = pm
	var fmat := ShaderMaterial.new()
	fmat.shader = Shader.new()
	fmat.shader.code = FLOOR_SHADER
	floor_.material_override = fmat
	add_child(floor_)
	cam = Camera3D.new()
	cam.fov = 30.0
	cam.position = Vector3(0, 1.25, 5.2)
	add_child(cam)
	cam.look_at(Vector3(0, 0.95, 0), Vector3.UP)
	cam.make_current()
	_add("oak", "chara/npc_tr0004_00_doctor.glb", Vector3.ZERO)
	_add("boy", "chara/lge_hero.glb", Vector3(-0.75, 0, 0.2))
	_add("girl", "chara/lge_heroine.glb", Vector3(0.75, 0, 0.2))
	# the partner candidates: Let's Go's own standing Pokémon models (the battle ones), not the head / shoulder riders
	_add_mon("p25", 25, Vector3(-0.3, 0, 0.8))
	_add_mon("p133", 133, Vector3(0.3, 0, 0.8))
	_show(["oak"])

func _add_mon(id: String, dex: int, at: Vector3) -> void:
	ModelCache.prefer = "lge"
	var path: String = await ModelCache.fetch(ModelCache.key_for(dex))
	if path == "" or not is_inside_tree():
		return
	var pm := PokemonModel.new()
	add_child(pm)
	if not pm.load_model(path):
		pm.queue_free()
		return
	var mo := pm.motions()
	pm.play("field_00" if mo.has("field_00") else ("battle_00" if mo.has("battle_00") else (mo[0] if mo.size() > 0 else "")))
	var bb := pm.visible_aabb()
	var sc := BattleRules.world_scale(pm, dex, 128, bb)
	pm.scale = Vector3.ONE * sc
	pm.position = at + Vector3(0, -pm.posed_floor() * sc, 0)
	pm.rotation.y = -0.25 if at.x > 0.0 else 0.25        # turned a little toward each other / the camera
	for mi in pm.find_children("*", "MeshInstance3D", true, false):    # as pk_field._lit: no ambient here either
		var m: Mesh = (mi as MeshInstance3D).mesh
		if m == null:
			continue
		for i in m.get_surface_count():
			var mat = (mi as MeshInstance3D).get_active_material(i)
			if mat is ShaderMaterial and (mat as ShaderMaterial).shader != null:
				var spath: String = (mat as ShaderMaterial).shader.resource_path
				if spath.ends_with("swsh_base.gdshader") or spath.ends_with("swsh_layer.gdshader"):
					(mat as ShaderMaterial).set_shader_parameter("fill", 0.45)
	pm.visible = _stage.has(id) and (_stage[id].node as Node3D).visible
	_stage[id] = {"node": pm, "anim": null}

func _add(id: String, rel: String, at: Vector3) -> void:
	var n := A.glb(rel)
	if n == null:
		return
	add_child(n)
	n.position = at
	for mi in n.find_children("*", "MeshInstance3D", true, false):
		var mesh: Mesh = (mi as MeshInstance3D).mesh
		for i in mesh.get_surface_count():
			mesh.surface_set_material(i, PkMaterial.chara(mesh.surface_get_material(i) as BaseMaterial3D, A))
	var ap: AnimationPlayer = null
	var aps := n.find_children("*", "AnimationPlayer", true, false)
	if aps.size() > 0:
		ap = aps[0]
		for a in ["idle", "stand", "speak"]:
			if ap.has_animation(a):
				ap.get_animation(a).loop_mode = Animation.LOOP_LINEAR
		ap.play("stand" if ap.has_animation("stand") else "idle")
	_stage[id] = {"node": n, "anim": ap}

## The screen part the talk window (bottom) and a choice menu of `opts` rows (right, just above the window) leave free,
## in pixels: the whole width above the menu, or above the window when there's no menu (owner's shots: Oak's feet
## showed under the window, the partners sat up on the left).
func _free_rect(opts := 0) -> Rect2:
	var vp := get_viewport().get_visible_rect().size
	var bottom := vp.y * 0.95
	if _msg != null:
		var wr := _msg.window_rect()
		if wr.size.y > 0.0:
			bottom = wr.position.y - vp.y * 0.03
		if opts > 0:
			var pt := _msg.context_point()
			var top_y := pt.y - opts * ZaContextMenu.ROW - 74.0
			bottom = minf(bottom, _msg.L.global_position.y + top_y * _msg.L.scale.y - vp.y * 0.03)
	var top := vp.y * 0.05
	return Rect2(vp.x * 0.05, top, vp.x * 0.9, maxf(bottom - top, vp.y * 0.25))

## Frames the shown models (their whole bodies) in `rect` (screen pixels), centred in it.
func _frame(ids: Array, rect := Rect2()) -> void:
	var box := AABB()
	var first := true
	for id in ids:
		var n: Node3D = _stage.get(id, {}).get("node")
		if n == null:
			continue
		for mi in n.find_children("*", "MeshInstance3D", true, false):
			var b: AABB = (mi as MeshInstance3D).global_transform * (mi as MeshInstance3D).get_aabb()
			box = b if first else box.merge(b)
			first = false
	if first:
		return
	if box.size.y < 0.75:                     # a small Pokémon alone isn't blown up to fill the screen (OURS)
		box.size.y = 0.75
	var vp := get_viewport().get_visible_rect().size
	if rect.size.x <= 0.0:
		rect = _free_rect()
	var c := box.get_center()
	var hy := box.size.y * 0.5 * 1.15
	var hx := maxf(box.size.x, box.size.z) * 0.5 * 1.15
	var aspect := vp.x / maxf(vp.y, 1.0)
	var t := tan(deg_to_rad(cam.fov * 0.5))
	var fy := rect.size.y / vp.y
	var fx := rect.size.x / vp.x
	var d := maxf(hy / (fy * t), hx / (fx * t * aspect))
	cam.h_offset = 0.0
	cam.v_offset = 0.0
	cam.transform = Transform3D(Basis(), c + Vector3(0, 0.12 * d, d))
	cam.look_at(c, Vector3.UP)
	var hh := d * t
	var cx := (rect.position.x + rect.size.x * 0.5) / vp.x
	var cy := (rect.position.y + rect.size.y * 0.5) / vp.y
	cam.h_offset = (0.5 - cx) * 2.0 * hh * aspect
	cam.v_offset = -(0.5 - cy) * 2.0 * hh

func _show(ids: Array) -> void:
	for id in _stage:
		(_stage[id].node as Node3D).visible = ids.has(id)

func _anim(id: String, a: String) -> void:
	var ap: AnimationPlayer = _stage.get(id, {}).get("anim")
	if ap and ap.has_animation(a) and ap.current_animation != a:
		ap.play(a, 0.2)

# --- talking ------------------------------------------------------------------------------------------------------------

func _line(label: String, who := "") -> String:
	var t := String(_t.get(label, ""))
	return PkFieldText.fill(t, who if who != "" else pname, rival, gender)

func _say(text: String, who := OAK) -> void:
	if who == OAK:
		_anim("oak", "speak")
	for page in _msg.paginate(text):
		_msg.show_page(page, who)
		_msg.cursor(true)
		_tapped = false
		while not _tapped and is_inside_tree():
			await get_tree().process_frame
		ZaMenu.sfx("PLAY_UI_COMMON_MESSAGE_ON")
	_msg.cursor(false)
	_anim("oak", "idle")

func _choose(opts: Array) -> int:
	var got := -1
	while got < 0:
		var pt := _msg.context_point()
		pt.y -= opts.size() * ZaContextMenu.ROW + 74.0
		pt.x = minf(pt.x, 1920.0 - 700.0)
		_menu = ZaContextMenu.open(_msg.L, pt, opts, 0)
		got = await _menu.chosen
		_menu = null
		await get_tree().process_frame
	return got

func _input(e: InputEvent) -> void:
	if e is InputEventMouseButton and e.device == InputEvent.DEVICE_ID_EMULATION:
		return
	if UpdateUI.open or _menu != null:
		return
	var at := Vector2(-1, -1)
	if e is InputEventScreenTouch and e.pressed:
		at = e.position
	elif e is InputEventMouseButton and e.pressed:
		at = e.position
	if at.x >= 0.0 or e.is_action_pressed("ui_accept"):
		_tapped = true
		_tap_at = at

## A name on Z-A's settings card (player_select_confirm_00), typed with the phone's own keyboard (Wayfarer's intro does
## the same); 10 letters at most, the fallback when left empty.
func _type_name(prompt: String, fallback: String) -> String:
	_msg.visible = false
	var holder := Node2D.new()
	_ui.add_child(holder)
	var vp := get_viewport().get_visible_rect().size
	var sc := minf(vp.x / 1920.0, vp.y / 1080.0)
	holder.scale = Vector2(sc, sc)
	holder.position = (vp - Vector2(1920, 1080) * sc) * 0.5
	# Z-A draws a blurred, darkened copy of the screen behind the card's left half (P_off_screen_00, a run-time
	# capture our ui2d can't fill): a dark panel stands in, so the white heading and the typed name read
	var back := ColorRect.new()
	back.color = Color(0.06, 0.08, 0.15, 0.86)
	back.position = -holder.position / sc                  # from the screen's left edge, top to bottom
	back.size = Vector2(960.0 + holder.position.x / sc, vp.y / sc)
	back.mouse_filter = Control.MOUSE_FILTER_IGNORE
	holder.add_child(back)
	var u := Ui2d.make("player_select", "player_select_confirm_00")
	holder.add_child(u)
	if u.play("in"):
		u.settle("in")
	u.play_keep()
	for n in ["W_h_base_00", "T_h_lang_00", "T_v_lang_00", "L_btn_00", "L_btn_02", "N_opguide_00",
			"L_cmn_cursor_00", "P_title_text_01", "P_h_deco_00"]:
		var hp := u.pane(n)
		if hp:
			hp.hide_pane()
	u.pane("T_heading_00").text = prompt
	u.pane("T_notice_00").text = "Tap the name to type it."
	var name_pane := u.pane("T_v_name_00")
	var ok := u.part("L_btn_01")
	if ok:
		ok.pane("T_heading_00").text = "OK"
		ok.play("active", false, -1.0, true)
		ok.play("select", false, -1.0, true)
		ok.play_keep()
	var le := LineEdit.new()
	le.max_length = 10
	le.modulate = Color(1, 1, 1, 0)
	le.position = Vector2(-4000, -4000)
	le.size = Vector2(400, 60)
	_ui.add_child(le)
	_done = false
	var show := func():
		name_pane.text = le.text if le.text != "" else fallback
	le.text_changed.connect(func(_x): show.call())
	le.text_submitted.connect(func(_x): _done = true)
	show.call()
	ZaMenu.sfx("PLAY_UI_COMMON_OPEN")
	await get_tree().process_frame
	le.grab_focus()
	if DisplayServer.has_feature(DisplayServer.FEATURE_VIRTUAL_KEYBOARD):
		DisplayServer.virtual_keyboard_show(le.text, Rect2(), DisplayServer.KEYBOARD_TYPE_DEFAULT, 10)
	var okp := u.pane("L_btn_01")
	_tap_at = Vector2(-1, -1)
	while not _done and is_inside_tree():
		await get_tree().process_frame
		var at: Vector2 = _tap_at
		_tap_at = Vector2(-1, -1)
		if at.x < 0.0:
			continue
		if okp and okp.global_rect().has_point(at):
			_done = true
		elif name_pane and name_pane.global_rect().grow(60).has_point(at):
			le.grab_focus()
			if DisplayServer.has_feature(DisplayServer.FEATURE_VIRTUAL_KEYBOARD):
				DisplayServer.virtual_keyboard_show(le.text, Rect2(), DisplayServer.KEYBOARD_TYPE_DEFAULT, 10)
	ZaMenu.sfx("PLAY_UI_COMMON_DECIDE")
	if DisplayServer.has_feature(DisplayServer.FEATURE_VIRTUAL_KEYBOARD):
		DisplayServer.virtual_keyboard_hide()
	var out := le.text.strip_edges()
	le.queue_free()
	holder.queue_free()
	_tapped = false
	return out if out != "" else fallback

func _fade_to(a: float, secs := 0.5) -> void:
	var tw := create_tween()
	tw.tween_property(_fade, "color:a", a, secs)
	await tw.finished

# --- the opening ----------------------------------------------------------------------------------------------------------

func _run() -> void:
	Music.play("lge_labo")
	_msg.visible = true                  # the window's place frames Oak above it
	await get_tree().process_frame
	_frame(["oak"])
	_msg.visible = false
	await _fade_to(0.0, 0.8)
	for l in ["msg_opening_doctor_01", "msg_opening_doctor_02", "msg_opening_doctor_03", "msg_opening_doctor_12",
			"msg_opening_doctor_13", "msg_opening_doctor_14", "msg_opening_doctor_04", "msg_opening_doctor_05"]:
		await _say(_line(l))
	_show(["boy", "girl"])
	_frame(["boy", "girl"], _free_rect(2))
	gender = "girl" if await _choose(["Boy", "Girl"]) == 1 else "boy"
	_show([gender])
	_frame([gender], _free_rect())
	await get_tree().create_timer(0.6).timeout
	_show(["oak"])
	_frame(["oak"])
	while true:
		await _say(_line("msg_opening_doctor_06"))
		pname = await _type_name(_line("msg_strinput_01_01"), "Chase" if gender == "boy" else "Elaine")
		_msg.visible = true
		await _say(_line("msg_opening_doctor_07"))
		if await _choose([_line("msg_opening_doctor_yes"), _line("msg_opening_doctor_no")]) == 0:
			break
	while true:
		await _say(_line("msg_opening_doctor_08"))
		rival = await _type_name(_line("msg_strinput_01_04"), "Trace")
		_msg.visible = true
		await _say(_line("msg_opening_doctor_09", rival))
		if await _choose([_line("msg_opening_doctor_yes"), _line("msg_opening_doctor_no")]) == 0:
			break
	await _say(_line("msg_opening_doctor_10", rival))
	# OURS: Let's Go is one game per partner; here you pick
	_show(["p25", "p133"])
	_frame(["p25", "p133"], _free_rect(2))
	await _say("And which Pokémon will be your partner on this journey?")
	partner = 25 if await _choose(["Pikachu", "Eevee"]) == 0 else 133
	_show(["p25" if partner == 25 else "p133"])
	_frame(["p25" if partner == 25 else "p133"], _free_rect())
	await get_tree().create_timer(0.9).timeout
	_show(["oak"])
	_frame(["oak"])
	for l in ["msg_opening_doctor_11", "msg_opening_doctor_15", "msg_opening_doctor_16", "msg_opening_doctor_17"]:
		await _say(_line(l))
	_msg.visible = false
	await _fade_to(1.0, 0.8)
	Save.new_game(pname, gender, rival, partner, false)
	Save.data["location"] = {"scene": "pk_field", "inside": "t001r01", "name": "Your house"}
	Save.data["story_marks"] = []          # a new story: the morning (event 0010, pk_events.gd) plays in your room
	Save.save_game()
	var f = load("res://scripts/pk_field.gd")
	f.start = {"gender": gender, "map": "t001r01", "arrive": BED, "heading": 0.0}
	get_tree().change_scene_to_file("res://scenes/pk_field.tscn")


class PkFieldText:
	static func fill(t: String, p: String, r: String, g: String) -> String:
		var s := t.replace("{PLAYER}", p if p != "" else "{PLAYER}").replace("{RIVAL}", r)
		return load("res://scripts/pk_field.gd").gendered(s, g)
