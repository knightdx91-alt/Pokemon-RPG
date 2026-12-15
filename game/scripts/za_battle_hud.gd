class_name ZaBattleHud
extends CanvasLayer
## Legends Z-A's battle HUD, drawn from the game's own ui2d layouts (assets/ui2d/battle + hud, tools/za_ui_export.py):
##   btl_app_pokeplate_00   bottom left: your Pokémon's card (icon, Lv., name, gender, HP gauge and numbers)
##   hud_pokelist_00        under it: the party row (icons + HP), tap one to send it out
##   btl_app_waza_00        bottom right: the four moves round a diamond, type colours, cooldown gauges
##   btl_app_pokeplate_enemy_parts_00   over the wild Pokémon: Lv., gender, name, HP gauge (follows it on screen)
##   btl_app_skill_name_parts_00        a move's name over whoever used it (blue yours, red theirs)
##   btl_app_announce_parts_00          the log on the right: icon + "X used Y!", blue / red by side
##   hud_ball_00            the ball picker: ◀ ball ▶, tap the ball to throw
## Each layout is 1920 x 1080; it's scaled by the short side of the screen / 1080 and pinned to its own corner, so
## phones in either orientation and the Fold's square screen keep every piece in its corner at Z-A's proportions.

const W := 1920.0
const H := 1080.0
const LOG_MAX := 3
const LOG_LIFE := 4.5

var b: RtBattle
var s := 1.0
var vs := Vector2(1920, 1080)
var plate: Ui2d
var plist: Ui2d
var waza: Ui2d
var foe_plate: Ui2d
var foe_full: Ui2d
var ballui: Ui2d
var warning: Ui2d
var hurt: ColorRect
var _warn_on := false
var plus_ready := false
var tballs: Ui2d
var dodge_btn: Ui2d
const HURT_SHADER := """shader_type canvas_item;
uniform float amount = 0.0;
void fragment() {
	vec2 d = UV - 0.5;
	float r = length(d * vec2(1.0, 0.8)) * 1.6;
	COLOR = vec4(0.85, 0.05, 0.08, smoothstep(0.55, 1.05, r) * amount);
}"""
var _rows: Array = []               # [{L, t}]
var _banners: Array = []            # [{L, node, t}]
var _type_names := ["Normal", "Fighting", "Flying", "Poison", "Ground", "Rock", "Bug", "Ghost", "Steel", "Fire",
	"Water", "Grass", "Electric", "Psychic", "Ice", "Dragon", "Dark", "Fairy"]
var _gauge_shown := {}
var gauge: Ui2d
var _plus_shown := -1.0

## The Plus charge on Z-A's ring gauge (btl_app_gauge_00 "gauge", frame 0..100 = empty..full: its two half rings'
## masks turn round); full plays its "ready" glow.
func show_plus(v: float) -> void:
	v = clampf(v, 0.0, 100.0)
	if gauge == null or absf(v - _plus_shown) < 0.5:
		return
	var was := _plus_shown
	_plus_shown = v
	gauge.play("gauge", false, v, true)
	# filling up plays the gauge's "ready" burst (P_eff_00: a procedural ring growing 104 -> 400 px while its outline
	# thins 50 -> 0, drawn by Ui2dPane's FLPS support)
	if v >= 100.0 and was >= 0.0 and was < 100.0:
		gauge.play("ready")

func _init(battle: RtBattle) -> void:
	b = battle
	layer = 6

func _ready() -> void:
	plate = _add("battle", "btl_app_pokeplate_00", "in")
	plist = _add("hud", "hud_pokelist_00", "in")
	waza = _add("battle", "btl_app_waza_00", "in")
	foe_full = _add("battle", "btl_app_pokeplate_enemy_00", "in")
	for n in ["L_ryl_info_00", "L_status_00", "L_btlnet_info_00", "L_btlnet_info_01", "L_btlnet_info_02", "L_btlnet_info_03"]:
		_hide(foe_full, n)
	for i in range(1, 20):
		var e := foe_full.part("L_pokeplate_%02d" % i)
		if e:
			e.visible = false
	foe_plate = foe_full.part("L_pokeplate_00")
	foe_plate.play("in", false, -1.0, true)
	foe_plate.settle("in")
	ballui = _add("hud", "hud_ball_00", "in")
	gauge = _add("battle", "btl_app_gauge_00", "in")   # Z-A's ring gauge at the top right: here the Plus charge
	for n in ["N_passive_00", "P_bg_00", "P_bg_01"]:   # its R-stick prompt (no stick on a phone), the equip state's plates
		_hide(gauge, n)
	show_plus(0.0)
	dodge_btn = Ui2d.make("opguide", "cmn_opguide_parts_00")
	add_child(dodge_btn)
	dodge_btn.play("button_b", false, -1.0, true)
	dodge_btn.play("active", false, -1.0, true)
	_text(dodge_btn, "T_option_00", "Dodge")
	warning = _add("battle", "btl_app_warning_00", "")
	warning.visible = false
	hurt = ColorRect.new()
	hurt.mouse_filter = Control.MOUSE_FILTER_IGNORE
	hurt.set_anchors_preset(Control.PRESET_FULL_RECT)
	var sm := ShaderMaterial.new()
	sm.shader = Shader.new()
	sm.shader.code = HURT_SHADER
	hurt.material = sm
	add_child(hurt)
	move_child(hurt, 0)
	_hide(plate, "L_status_00")
	_hide(waza, "N_ng_00")
	for n in ["N_gauge_00", "L_gauge_00"]:
		_hide(plist, n)
	for n in ["N_buff_00", "N_buff_01", "N_arrow_00", "N_mark_00", "N_mark_01", "N_rare_00", "N_cap_00", "N_bspoke_00"]:
		_hide(foe_plate, n)
	_hide(ballui, "T_guide_00")
	_hide(ballui, "A_alignment_00")
	get_viewport().size_changed.connect(_layout)
	_layout()
	get_tree().create_timer(0.6).timeout.connect(_layout)     # again once the "in" animations have placed the labels

func _add(arch: String, name: String, start: String) -> Ui2d:
	var L := Ui2d.make(arch, name)
	add_child(L)
	if L.play(start):
		L.settle(start)
	return L

func _hide(L: Ui2d, name: String) -> void:
	var p := L.pane(name)
	if p:
		p.hide_pane()

func _text(L: Ui2d, name: String, t: String) -> void:
	var p := L.pane(name)
	if p:
		p.text = t

func _layout() -> void:
	vs = get_viewport().get_visible_rect().size
	s = minf(vs.x, vs.y) / H
	for L in [plate, plist]:
		_pin(L, Vector2(0, 1))
	_fit_bottom()
	_pin(waza, Vector2(1, 1))
	_pin(gauge, Vector2(1, 1))                       # its layout spot is the bottom right, by the moves
	_pin(warning, Vector2(0.5, 0))
	dodge_btn.scale = Vector2(s, s) * 1.4
	dodge_btn.position = Vector2.ZERO
	var r := _dodge_rect()
	dodge_btn.position += waza.position + Vector2(1600.0, 610.0) * s - r.get_center()
	if tballs:
		_pin(tballs, Vector2(0.5, 0))
		tballs.position.y += 150.0 * s
	# the ball picker sits bottom centre in Z-A's layout; on a tall phone it moves up above the moves
	_pin(ballui, Vector2(0.5, 1))
	if vs.x < vs.y:
		ballui.position.y -= 330.0 * s

## The party row's labels (the selected Pokémon's name tab under its button) reach below Z-A's 1080 frame on some screens
## (owner's Fold shots: cut by the bottom edge): lift the card and the row together until their lowest visible picture /
## text is on screen. Measured from the drawn panes, so any screen size works.
func _fit_bottom() -> void:
	var low := -INF
	for L in [plate, plist]:
		for n in L.find_children("*", "Ui2dPane", true, false):
			var pn := n as Ui2dPane
			if not pn.is_visible_in_tree() or pn.kind == "pan" or pn.kind == "scr" or pn.p_alpha <= 0:
				continue
			var r := pn.draw_rect_local()
			if r.size.y <= 0.0:
				continue
			var gt := pn.get_global_transform()
			for c in [r.position, r.end, Vector2(r.position.x, r.end.y), Vector2(r.end.x, r.position.y)]:
				low = maxf(low, (gt * c).y)
	var over := low - (vs.y - 6.0 * s)
	if over > 0.0 and over < vs.y * 0.3:
		plate.position.y -= over
		plist.position.y -= over

## The lowest point the card and party row reach on screen (for the play test).
func bottom_edge() -> float:
	var low := -INF
	for L in [plate, plist]:
		for n in L.find_children("*", "Ui2dPane", true, false):
			var pn := n as Ui2dPane
			if not pn.is_visible_in_tree() or pn.kind == "pan" or pn.kind == "scr" or pn.p_alpha <= 0:
				continue
			var r := pn.draw_rect_local()
			var gt := pn.get_global_transform()
			low = maxf(low, (gt * r.end).y)
			low = maxf(low, (gt * r.position).y)
	return low

## Pin a 1920 x 1080 layout to a corner of the screen (0 / 0.5 / 1 across and down).
func _pin(L: Ui2d, corner: Vector2) -> void:
	L.scale = Vector2(s, s)
	L.position = Vector2((vs.x - W * s) * corner.x, (vs.y - H * s) * corner.y)

## Z-A's red eye banner at the top: a wild Pokémon is about to attack you, the trainer (dir -1 left, 0 ahead, 1 right).
func warn(on: bool, dir := 0) -> void:
	if on == _warn_on:
		return
	_warn_on = on
	if on:
		warning.visible = true
		warning.play("mode_poke", false, -1.0, true)
		warning.play("dir_left" if dir < 0 else ("dir_right" if dir > 0 else "dir_center"), false, -1.0, true)
		warning.play("in")
	else:
		warning.play("out")
		var tw := create_tween()
		tw.tween_interval(0.35)
		tw.tween_callback(func(): if not _warn_on: warning.visible = false)

## Z-A's row of the opposing trainer's Poké Balls at the top: `left` still able to fight out of `total`.
func show_trainer_balls(left: int, total: int) -> void:
	if tballs == null:
		tballs = _add("battle", "btl_app_trainer_ball_00", "in")
		_layout()
	var row := tballs.part("L_ball_set_00")
	if row == null:
		row = tballs
	for i in 12:
		var e := row.pane("P_empty_%02d" % i)
		if e:
			e.hide_pane()
	for i in 6:
		var b := row.part("L_ball_%02d" % i)
		if b == null:
			continue
		b.visible = i < total
		b.modulate = Color.WHITE if i < left else Color(0.35, 0.35, 0.4, 0.8)

## The red edges that show how hurt you are (0 = fine, 1 = about to fall).
func hurt_amount(a: float) -> void:
	(hurt.material as ShaderMaterial).set_shader_parameter("amount", clampf(a, 0.0, 1.0))

# --- filling in ---------------------------------------------------------------------------------------------------

func show_mine(me: Dictionary) -> void:
	if me.is_empty():
		plate.visible = false
		return
	plate.visible = true
	var mon: Dictionary = me.mon
	_text(plate, "T_name_00", Save.display_name(mon))
	_text(plate, "T_lvl_00", str(int(mon.level)))
	_text(plate, "T_hp_00", "%d/%d" % [BattleRules.hp(me), BattleRules.max_hp(me)])
	_gender(plate.part("L_seibetsu_00"), String(mon.get("gender", "none")))
	var ic := plate.pane("P_icon_00")
	var bg := plate.pane("P_icon_bg_00")
	_icon(ic, int(mon.dex))
	if ic and bg:
		ic.p_size = bg.p_size * 1.15
		ic.apply()
		_portrait(ic, bg, int(mon.dex))
	_hp(plate.part("L_gauge_00"), float(BattleRules.hp(me)) / maxf(1.0, BattleRules.max_hp(me)))
	_sick_mine(String(mon.get("status", "")))
	show_party(int(me.get("index", 0)))

## Our card's status mark: btl_app_pokeplate_sick_00's "switch" pattern picks the picture (frame 0 paralysis, 1 poison,
## 2 bad poison, 3 freeze, 4 burn, 5 sleep, 6 fainted: the order its texture keys list).
const SICK_FRAME := {"par": 0, "psn": 1, "tox": 2, "frz": 3, "brn": 4, "slp": 5, "faint": 6}
func _sick_mine(st: String) -> void:
	var sp := plate.pane("L_sick_00")
	var sk := plate.part("L_sick_00")
	if sp == null or sk == null:
		return
	sp.force_hidden = not SICK_FRAME.has(st)
	sp.force_shown = SICK_FRAME.has(st)
	sp.apply()
	if SICK_FRAME.has(st):
		sk.play("switch", false, float(SICK_FRAME[st]), true)

## The foe plate's status mark (cmn_sick_00): its picture is filled at run time from the dummy_icon pack.
func _sick_foe(st: String) -> void:
	var sp := foe_plate.pane("L_sick_00")
	var sk := foe_plate.part("L_sick_00")
	if sp == null or sk == null:
		return
	var t := ZaMenu.sick_icon_tex(st)
	sp.force_hidden = t == null
	sp.force_shown = t != null
	sp.apply()
	if t and sk.pane("P_sick_00"):
		ZaMenu.set_icon(sk.pane("P_sick_00"), t)

func show_party(active: int) -> void:
	var party: Array = Save.data.get("party", [])
	for i in 6:
		var btn := plist.part("L_btn_%02d" % i)
		if btn == null:
			continue
		if i >= party.size():
			btn.play("empty", false, -1.0, true)
			continue
		var p: Dictionary = party[i]
		var mh := int(Save.stats(p).hp)
		var hp := btn.part("L_hp_00")
		if hp:
			_hp(hp, float(p.hp) / maxf(1.0, mh))
			_text(hp, "T_hp_num_00", str(maxi(0, int(p.hp))))     # the tab under the slot: "hp / max"
			_text(hp, "T_hp_num_02", str(mh))
		btn.play("hinshi_on" if int(p.hp) <= 0 else "hinshi_off", false, -1.0, true)
		btn.play("select" if i == active else "unselect", false, -1.0, true)
		btn.play("active", false, -1.0, true)
		# the HP tab is in Z-A's sent-out group: only the Pokémon that's out shows it (side by side they cut each other off)
		btn.play("change_sent_out" if i == active else "change_come_back", false, -1.0, true)
		_icon(btn.pane("P_icon_00"), int(p.dex))

func show_foe(foe: Dictionary) -> void:
	var mon: Dictionary = foe.mon
	_text(foe_plate, "T_name_00", Save.display_name(mon))
	_text(foe_plate, "T_lvl_00", "Lv. %d" % int(mon.level))
	_gender(foe_plate.part("L_seibetsu_00"), String(mon.get("gender", "none")))
	var g := foe_plate.pane("N_seibetsu_00")
	if g and String(mon.get("gender", "none")) == "none":
		g.hide_pane()
	_hp(foe_plate.part("L_gauge_00"), float(BattleRules.hp(foe)) / maxf(1.0, BattleRules.max_hp(foe)))
	_after_text(foe_plate.pane("T_lvl_00"), foe_plate.pane("N_seibetsu_00"))
	_sick_foe(String(mon.get("status", "")))

## Put an icon just after a text pane's glyphs: the gender mark leaves the alignment row (which drew it over the
## level's digits) and is placed by hand right of the centred "Lv. N".
func _after_text(t: Ui2dPane, g: Ui2dPane) -> void:
	if t == null or g == null:
		return
	var row := t.get_parent() as Ui2dPane
	if g.get_parent() == row:
		g.reparent(row.get_parent(), true)
		row.layout_align()
	var w := t.text_width()
	var hx: float = [0.5, 0.0, 1.0][t.text_pos & 3] if (t.text_pos & 3) < 3 else 0.5
	var ox: float = Ui2dPane.ORIGIN_X.get(t.origin & 3, 0.5)
	var right := -ox * t.p_size.x + (t.p_size.x - w) * hx + w
	var at := t.get_global_transform() * Vector2(right * 1.08 + 16.0, 0.0)
	g.global_position = at
	g.pos_override = g.position

func show_moves(me: Dictionary) -> void:
	var struggle: bool = not me.is_empty() and not BattleRules.any_pp(me.mon)
	for i in 4:
		var p := waza.part("L_waza_%02d" % i)
		if p == null:
			continue
		var has: bool = not me.is_empty() and i < me.mon.moves.size()
		if not has and not (struggle and i == 0):
			p.play("unset", false, -1.0, true)
			_text(p, "T_00", "")
			_text(p, "T_01", "")
			continue
		var id := BattleRules.STRUGGLE if struggle else int(me.mon.moves[i].id)
		var m := BattleRules.mv(id)
		p.play("set", false, -1.0, true)
		p.play("type", false, float(maxi(0, _type_names.find(String(m.get("type", "Normal"))))), true)
		var nm := String(m.get("name", "?"))
		_text(p, "T_00", nm)
		_text(p, "T_01", nm)

func show_balls(ball: int) -> void:
	var n := int(Save.data.get("bag", {}).get(str(ball), 0))
	ballui.play("ptn_ball", false, float([0, 3, 2, 1, 0][clampi(ball, 0, 4)]), true)
	_text(ballui, "T_name_00", String(Save.item(ball).get("name", "Poké Ball")))
	for k in ["L_select_00"]:
		var pl := ballui.part(k)
		if pl:
			_text(pl, "T_count_00", "×%d" % n)
			var ic := pl.pane("P_item_00")
			if ic:
				ic.tex = _ball_tex(ball)
				ic.tex_lock = true
				ic.apply_material()

func _ball_tex(ball: int) -> Texture2D:
	return SvUi.icon("item_icons", int(Save.item(ball).get("icon", 3))).texture

func _gender(L: Ui2d, g: String) -> void:
	if L == null:
		return
	L.visible = g != "none"
	L.play("ptn_seibetsu", false, 0.0 if g == "female" else 1.0, true)

func _icon(p: Ui2dPane, dex: int) -> void:
	if p == null:
		return
	# a plain Scarlet / Ultra Moon box icon: no portrait mask, no texture zoom
	p.tex = ZaMenu.poke_icon(dex)
	p.tex_lock = true
	p.black = Color(0, 0, 0, 0)
	p.white = Color.WHITE
	p.tex_srt = [0.0, 0.0, 0.0, 1.0, 1.0]
	p.tex2_mode = 0
	var sm = p.get("_shader_mat")
	if sm:
		sm.set_shader_parameter("tex2_mode", 0)
	p.apply_material()

var _face_dex := -1

## Z-A's card shows the Pokémon's face: Mystery Dungeon DX's portrait (Portraits autoload) when there is one.
func _portrait(ic: Ui2dPane, bg: Ui2dPane, dex: int) -> void:
	if _face_dex == dex:
		if _face_tex:
			ic.tex = _face_tex
			ic.p_size = bg.p_size
			ic.apply()
			ic.apply_material()
		return
	_face_dex = dex
	_face_tex = null
	var t: Texture2D = await Portraits.face(dex, "normal")
	if t == null or _face_dex != dex or not is_instance_valid(ic):
		return
	_face_tex = t
	ic.tex = t
	ic.p_size = bg.p_size
	ic.apply()
	ic.apply_material()

var _face_tex: Texture2D

func _hp(g: Ui2d, r: float) -> void:
	if g == null:
		return
	r = clampf(r, 0.0, 1.0)
	g.play("gauge_scale", false, 100.0 * r, true)
	g.play("gauge_scale_delay", false, 100.0 * r, true)
	g.play("color_red" if r <= 0.2 else ("color_yellow" if r <= 0.5 else "color_green"), false, -1.0, true)

## Cooldowns: each move's gauge fills back up; a move on cooldown goes grey and refills (Z-A's "passive").
func show_cooldowns(cd: Array, cd_max: Array, queued: int) -> void:
	for i in 4:
		var p := waza.part("L_waza_%02d" % i)
		if p == null:
			continue
		var r := clampf(float(cd[i]) / maxf(float(cd_max[i]), 0.01), 0.0, 1.0)
		# Z-A's "passive" is the cooling-down look (grey diamond refilling from the bottom, gauge_cd); its "lock" is the
		# padlock for a move that can't be used and never shows the gauge (0.4.77-0.4.82 played lock: no gauge at all)
		var state := "passive" if r > 0.0 else ("select" if queued == i else "active")
		var key := state + ("+" if plus_ready else "")
		if _gauge_shown.get(i, "") != key:
			_gauge_shown[i] = key
			p.play(state, false, -1.0, true)
			if plus_ready:
				p.play("plus", false, -1.0, true)
				p.play("plus_%02d" % i, false, -1.0, true)
		p.play("gauge_cd", false, 100.0 * (1.0 - r), true)

# --- per frame ----------------------------------------------------------------------------------------------------

func follow(cam: Camera3D, foe_top: Vector3, visible_foe: bool) -> void:
	var on := visible_foe and not cam.is_position_behind(foe_top)
	foe_full.visible = on
	if on:
		# move the whole layout so its first plate's anchor lands just over the Pokémon's head
		var p := cam.unproject_position(foe_top)
		foe_full.scale = Vector2(s, s)
		var anchor := foe_plate.root_pane.global_position if foe_plate.root_pane else foe_full.global_position
		foe_full.position += p - anchor - Vector2(0, 30.0 * s)
	for e in _banners.duplicate():
		e.t -= get_process_delta_time()
		if e.t <= 0.0 or not is_instance_valid(e.node):
			(e.L as Ui2d).queue_free()
			_banners.erase(e)
			continue
		var top: Vector3 = (e.node as Node3D).global_position + Vector3(0, float(e.h) + 0.35, 0)
		var L: Ui2d = e.L
		L.visible = not cam.is_position_behind(top)
		L.scale = Vector2(s, s)
		L.position = cam.unproject_position(top) - Vector2(W * 0.5, H * 0.5) * s - Vector2(0, (90.0 if e.mine else 62.0) * s)
	for r in _rows.duplicate():
		r.t -= get_process_delta_time()
		if r.t <= 0.0:
			_drop_row(r)

## A move's name over whoever used it.
func banner(node: Node3D, h: float, move: String, mine: bool) -> void:
	var L := Ui2d.make("battle", "btl_app_skill_name_parts_00")
	add_child(L)
	L.play("ptn", false, 0.0 if mine else 1.0, true)
	L.play("in")
	_text(L, "T_skill_00", move)
	_hide(L, "N_00")
	_hide(L, "N_01")
	_banners.append({"L": L, "node": node, "h": h, "t": 1.6, "mine": mine})

## A line in the log on the right; `side` 0 = yours (blue), 1 = theirs (red), 2 = neutral.
func log_line(text: String, side: int, dex := 0) -> void:
	var L := Ui2d.make("battle", "btl_app_announce_parts_00")
	add_child(L)
	# ptn_base: 0 blue (yours), 1 green, 2 red (the foe's), 3 purple; ptn_type 0 = a plain line
	L.play("ptn_type", false, 0.0, true)
	L.play("ptn_base", false, [0.0, 2.0, 1.0][clampi(side, 0, 2)], true)
	L.play("in")
	_text(L, "T_announce_00", text)
	for n in ["N_icon_01", "N_use_item_00", "N_use_item_02", "N_use_plus_00", "N_use_plus_01"]:
		_hide(L, n)
	var ic := L.pane("P_i_poke_00")
	if dex > 0 and ic:
		_icon(ic, dex)
	else:
		_hide(L, "N_icon_00")
	_rows.push_front({"L": L, "t": LOG_LIFE})
	while _rows.size() > LOG_MAX:
		_drop_row(_rows.back())
	_place_rows()

func _drop_row(r: Dictionary) -> void:
	_rows.erase(r)
	var L: Ui2d = r.L
	# slide out to the right as it fades: the next row takes its place at once, and the two lines must not overlap
	var tw := L.create_tween().set_parallel()
	tw.tween_property(L, "modulate:a", 0.0, 0.15)
	tw.tween_property(L, "position:x", L.position.x + W * s * 0.6, 0.15)
	tw.chain().tween_callback(L.queue_free)
	_place_rows()

func _place_rows() -> void:
	# Z-A stacks the log down the right side, newest on top, under the minimap's height
	var y0 := vs.y * 0.24
	if vs.x < vs.y:
		y0 = vs.y * 0.16
	for i in _rows.size():
		var L: Ui2d = _rows[i].L
		L.scale = Vector2(s, s)
		# the row sits on the layout's right edge, centred on y 540
		L.position = Vector2(vs.x - W * s, y0 + i * 92.0 * s - H * 0.5 * s)

# --- touch --------------------------------------------------------------------------------------------------------

## Which move the point is on (-1 = none): the move's diamond button or its name.
func move_at(p: Vector2) -> int:
	for i in 4:
		var part := waza.part("L_waza_%02d" % i)
		if part == null:
			continue
		for n in ["N_set_00", "T_00", "N_type_00"]:
			var pn := part.pane(n)
			if pn and pn.is_visible_in_tree() and _grow(pn.global_rect(), 18.0 * s).has_point(p):
				return i
	return -1

func party_at(p: Vector2) -> int:
	for i in 6:
		var btn := plist.part("L_btn_%02d" % i)
		if btn == null:
			continue
		var pn := btn.pane("P_icon_bg_00")
		if pn and _grow(pn.global_rect(), 6.0 * s).has_point(p):
			return i
	return -1

## "throw", "prev", "next" or "" for the ball picker.
func ball_at(p: Vector2) -> String:
	if not ballui.visible:
		return ""
	for k in [["L_key_l_00", "prev"], ["L_key_r_00", "next"]]:
		var pl := ballui.part(k[0])
		if pl and pl.root_pane and _grow(_part_rect(pl), 20.0 * s).has_point(p):
			return k[1]
	var sel := ballui.part("L_select_00")
	if sel and _grow(_part_rect(sel), 10.0 * s).has_point(p):
		return "throw"
	return ""

func _part_rect(L: Ui2d) -> Rect2:
	var r := Rect2()
	var first := true
	for n in L.panes:
		var pn: Ui2dPane = L.panes[n]
		if (pn.kind == "pic" or pn.kind == "wnd") and pn.is_visible_in_tree():
			var g := pn.global_rect()
			if g.size.x <= 0.0:
				continue
			r = g if first else r.merge(g)
			first = false
	return r

static func _grow(r: Rect2, m: float) -> Rect2:
	return r.grow(m)

## The Dodge guide (Ⓑ Dodge) above the moves.
func dodge_at(p: Vector2) -> bool:
	var r := _dodge_rect()
	return r.size.x > 0.0 and _grow(r, 24.0 * s).has_point(p)

func _dodge_rect() -> Rect2:
	var r := Rect2()
	var first := true
	for n in dodge_btn.panes:
		var pn: Ui2dPane = dodge_btn.panes[n]
		if (pn.kind == "pic" or pn.kind == "txt" or pn.kind == "wnd") and pn.is_visible_in_tree():
			var g := pn.global_rect()
			if g.size.x > 0.0:
				r = g if first else r.merge(g)
				first = false
	return r

func over(p: Vector2) -> bool:
	return move_at(p) >= 0 or party_at(p) >= 0 or ball_at(p) != "" or dodge_at(p)
