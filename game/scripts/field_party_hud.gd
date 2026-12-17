class_name FieldPartyHud
extends CanvasLayer
## Legends Z-A's party ribbon on the field HUD (owner, 14 Dec 2026: "is it supposed to be on screen all the time?").
## Z-A registers hud_pokelist_00 as a field HUD page (HudPokeListMainPage, the page registry the HUD / field pages use)
## and its view (ui/data/hud_pokelist/view_hud_pokelist_00.truiv) is a row of six slot buttons with two tab shortcuts
## (PLAY_UI_COMMON_TAB_POKELIST, repeating) on its L / R marks (L_key_l_00 / L_key_r_00) and a decide shortcut
## (PLAY_UI_COMMON_DECIDE_POKE): the slots, the ◀ ▶ marks and HP under each slot are always on the field HUD, and the
## marks step which Pokémon is out front. Here that selection IS your lead (party slot 0): a tap on a slot or a mark
## turns the party round so that Pokémon leads (the order otherwise kept), so the follower / partner / first in battle
## follow it. It plays "out" under menus, talk, story scenes, battles (the battle HUD has its own) and fades, "in" after.
## Z-A's ball picker (hud_ball_00) is also a field HUD page, but what decides when it shows isn't in its view file (only its
## two ball-select shortcuts), so it stays in battles only (ours).
## Keys: Q / E or a pad's L / R step the lead. Used by pk_field.gd (the Pokémon app) and sv_field.gd (Wayfarer).
## The Pokémon app (owner, 17 Dec 2026): the end marks are drawn ◀ / ▶ (Z-A's arrow glyph turned) and step the lead; the
## lead's own ▲ (tap the lead slot, F, or a pad's left-stick press) sends it out to walk as it and brings it back
## (pk_out.gd, through the field's toggle_out()); while it's out its slot plays Z-A's "sent_out". A lead change while
## it's out brings it back first.

const W := 1920.0
const H := 1080.0
var f                         # the field: must answer hud_hidden() -> bool
var L: Ui2d
var _shown := false
var _seen := ""               # party fingerprint last drawn
var _s := 1.0
var _out_t := 0.0

func _ready() -> void:
	layer = 3
	L = Ui2d.make("hud", "hud_pokelist_00")
	add_child(L)
	L.play("out", false, -1.0, true)
	L.settle("out")
	L.visible = false

func _process(_dt: float) -> void:
	if f == null or L == null:
		return
	var want: bool = not bool(f.hud_hidden()) and not (Save.data.get("party", []) as Array).is_empty()
	if want != _shown:
		_shown = want
		_vs = Vector2.ZERO                    # lay it out again once it's drawn
		L.visible = true
		L.play("in" if want else "out")
		_out_t = 0.5
		if want:
			_seen = ""
	if not _shown:
		_out_t -= _dt
		if _out_t <= 0.0:
			L.visible = false
		return
	_layout()
	_arrows()
	var fp := _fingerprint()
	if fp != _seen:
		_seen = fp
		_draw()
		_vs = Vector2.ZERO

func _fingerprint() -> String:
	var s := "out|" if _out() else ""
	for p in Save.data.get("party", []):
		s += "%d:%d:%d|" % [int(p.get("dex", 0)), int(p.get("hp", 0)), int(Save.stats(p).hp)]
	return s

var _vs := Vector2.ZERO
func _layout() -> void:
	var vs := get_viewport().get_visible_rect().size
	if vs == _vs:
		return
	_vs = vs
	_s = minf(vs.x, vs.y) / H
	L.scale = Vector2(_s, _s)
	L.position = Vector2(0, vs.y - H * _s)          # Z-A's spot: the bottom left
	# the HP tabs under the slots hang below the layout's own bottom on screens taller than 16:9: lift it to fit (as the
	# battle HUD does)
	var low := -INF
	for n in L.find_children("*", "Ui2dPane", true, false):
		var pn := n as Ui2dPane
		if not pn.is_visible_in_tree() or pn.kind == "pan" or pn.kind == "scr" or pn.p_alpha <= 0:
			continue
		var r := pn.draw_rect_local()
		if r.size.y <= 0.0:
			continue
		var gt := pn.get_global_transform()
		for c in [r.position, r.end]:
			low = maxf(low, (gt * c).y)
	if low > vs.y - 6.0:
		L.position.y -= low - (vs.y - 6.0)

func _draw() -> void:
	var party: Array = Save.data.get("party", [])
	for i in 6:
		var btn := L.part("L_btn_%02d" % i)
		if btn == null:
			continue
		if i >= party.size():
			btn.play("empty", false, -1.0, true)
			continue
		var p: Dictionary = party[i]
		var mh := int(Save.stats(p).hp)
		var hp := btn.part("L_hp_00")
		if hp:
			var r := clampf(float(p.hp) / maxf(1.0, mh), 0.0, 1.0)
			hp.play("gauge_scale", false, 100.0 * r, true)
			hp.play("gauge_scale_delay", false, 100.0 * r, true)
			hp.play("color_red" if r <= 0.2 else ("color_yellow" if r <= 0.5 else "color_green"), false, -1.0, true)
			var t0 := hp.pane("T_hp_num_00")
			if t0:
				t0.text = str(maxi(0, int(p.hp)))
			var t2 := hp.pane("T_hp_num_02")
			if t2:
				t2.text = str(mh)
		btn.play("hinshi_on" if int(p.hp) <= 0 else "hinshi_off", false, -1.0, true)
		btn.play("select" if i == 0 else "unselect", false, -1.0, true)
		btn.play("active", false, -1.0, true)
		btn.play("change_sent_out" if i == 0 else "change_come_back", false, -1.0, true)     # HP tab on the lead only
		if f.has_method("toggle_out"):
			btn.play("sent_out" if i == 0 and _out() else "come_back", false, -1.0, true)
		var ic := btn.pane("P_icon_00")
		if ic:
			ic.tex = ZaMenu.poke_icon(int(p.dex))
			ic.tex_lock = true
			ic.black = Color(0, 0, 0, 0)
			ic.white = Color.WHITE
			ic.tex_srt = [0.0, 0.0, 0.0, 1.0, 1.0]
			ic.tex2_mode = 0
			var sm = ic.get("_shader_mat")
			if sm:
				sm.set_shader_parameter("tex2_mode", 0)
			ic.apply_material()

## The end marks as ◀ / ▶ in the Pokémon app (the layout draws ▲ / ▼: Z-A's d-pad up / down).
func _arrows() -> void:
	if not f.has_method("toggle_out"):
		return
	for k in [["L_key_l_00", 90.0], ["L_key_r_00", -90.0]]:
		var pt := L.part(k[0])
		var b := pt.pane("P_btn_00") if pt != null else null
		if b != null and b.p_rot.z != k[1]:
			b.p_rot.z = k[1]
			b.apply()

func _out() -> bool:
	return f != null and f.has_method("out_on") and bool(f.out_on())

## ▲: your lead goes out / comes back (pk_out.gd).
func send_out() -> void:
	if f == null or not f.has_method("toggle_out"):
		return
	if bool(f.toggle_out()):
		ZaMenu.sfx_or("PLAY_UI_COMMON_DECIDE_POKE", "PLAY_UI_COMMON_DECIDE")
		_seen = ""
	else:
		ZaMenu.sfx("PLAY_UI_COMMON_BEEP")

## Make party slot k the lead: the party turns round (k first, the rest in their cyclic order). Fainted ones can't lead.
func lead(k: int) -> bool:
	var party: Array = Save.data.get("party", [])
	if k <= 0 or k >= party.size() or int(party[k].get("hp", 0)) <= 0:
		return false
	if f != null and f.has_method("out_back"):
		f.out_back()
	Save.data["party"] = party.slice(k) + party.slice(0, k)
	_seen = ""
	return true

## Step the lead to the next (+1) / previous (-1) able Pokémon.
func step(dir: int) -> void:
	var party: Array = Save.data.get("party", [])
	var n := party.size()
	for i in range(1, n):
		var k := posmod(dir * i, n)
		if int(party[k].get("hp", 0)) > 0:
			lead(k)
			ZaMenu.sfx_or("PLAY_UI_COMMON_TAB_POKELIST", "PLAY_UI_COMMON_TAB_POKE")
			return
	ZaMenu.sfx("PLAY_UI_COMMON_BEEP")

func _input(e: InputEvent) -> void:
	if not _shown:
		return
	var up := get_node_or_null("/root/UpdateUI")
	if up != null and bool(up.get("open")):
		return                       # the update pop-up has the taps
	if e is InputEventKey and e.pressed and not e.echo:
		if e.keycode == KEY_Q:
			step(-1)
		elif e.keycode == KEY_E:
			step(1)
		elif e.keycode == KEY_F:
			send_out()
	elif e is InputEventJoypadButton and e.pressed:
		if e.button_index == JOY_BUTTON_LEFT_SHOULDER:
			step(-1)
		elif e.button_index == JOY_BUTTON_RIGHT_SHOULDER:
			step(1)
		elif e.button_index == JOY_BUTTON_LEFT_STICK:
			send_out()
	var at := Vector2.INF
	if e is InputEventScreenTouch and e.pressed:
		at = e.position
	elif e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT and e.device != InputEvent.DEVICE_ID_EMULATION:
		at = e.position
	if at == Vector2.INF:
		return
	if _hit("L_key_l_00", at):
		step(-1)
	elif _hit("L_key_r_00", at):
		step(1)
	else:
		var hit := false
		for i in 6:
			if _hit("L_btn_%02d" % i, at):
				hit = true
				if i == 0 and f.has_method("toggle_out"):
					send_out()
				elif i > 0 and lead(i):
					ZaMenu.sfx("PLAY_UI_COMMON_DECIDE_POKE")
				elif i > 0:
					ZaMenu.sfx("PLAY_UI_COMMON_BEEP")
				break
		if not hit:
			return
	get_viewport().set_input_as_handled()

## Whether a screen point falls on a part (its visible panes' union, grown 8 px for fingers).
func _hit(part: String, at: Vector2) -> bool:
	var pt := L.part(part)
	if pt == null:
		return false
	var box := Rect2()
	var any := false
	for n in pt.find_children("*", "Ui2dPane", true, false):
		var pn := n as Ui2dPane
		if not pn.is_visible_in_tree() or pn.kind == "pan":
			continue
		var r := pn.draw_rect_local()
		if r.size.x <= 0.0:
			continue
		var gt := pn.get_global_transform()
		for c in [r.position, r.end, Vector2(r.position.x, r.end.y), Vector2(r.end.x, r.position.y)]:
			var q: Vector2 = gt * c
			box = Rect2(q, Vector2.ZERO) if not any else box.expand(q)
			any = true
	return any and box.grow(8.0).has_point(at)
