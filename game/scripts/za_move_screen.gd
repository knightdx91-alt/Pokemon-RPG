class_name ZaMoveScreen
extends CanvasLayer
## Legends Z-A's move screen (assets/ui2d/waza_remember: waza_remember_00), driven the way Z-A's WazaRemember page drives it.
## Two uses:
##  * `await ZaMoveScreen.ask(parent, mon, move_id)` -> slot 0..3 to replace, or -1: a Pokémon that knows four moves is
##    offered one more (level-up). The new move's panel on the left (state list_switch_01), the four known moves on the right
##    with the focused one's details (skill_switch_01).
##  * `await ZaMoveScreen.change(parent, mon)` -> true when a move was learnt: "Change Moves" from the party pop-up. The moves
##    it can relearn are listed on the left (list_switch_00, the bottom band shows the focused one); picking one switches to
##    the forget list (list_off dims the list, skill_switch_00), then a slot is picked.
## Picking a known move: the slot plays "selecting", Z-A's system message asks "If your Pokémon forgets X, it won't be able
## to relearn this move. Are you sure?" with Yes / No at the window's N_context; Yes plays "setting" + WAZA_ACQUIRE and the
## "forgot X and learned Y" line, No plays "release". An empty slot takes the move without asking.

signal done(slot: int)

const W := 1920.0
const H := 1080.0
const TYPES := ["Normal", "Fighting", "Flying", "Poison", "Ground", "Rock", "Bug", "Ghost", "Steel", "Fire", "Water",
	"Grass", "Electric", "Psychic", "Ice", "Dragon", "Dark", "Fairy"]
const LIST_ROW := 76.0
const LIST_ROWS := 6           # the skill panel's scissor shows six rows (P_bg_00..05)

var mon: Dictionary
var new_id := 0
var change_mode := false
var learnt := false
var L: Ui2d
var dim: ColorRect
var phase := "slots"           # "list" (change mode, choosing the move), "slots" (choosing which to forget), "busy"
var slot_sel := 0
var list_ids: Array = []
var list_sel := 0
var list_top := 0
var _rows: Array = []          # list row Ui2d
var _msg: Ui2d
var _back: Ui2dPane
var _rep_t := 0.0
var _rep_dir := Vector2i.ZERO
var _paused := false

static func ask(parent: Node, p: Dictionary, move_id: int) -> int:
	var s := ZaMoveScreen.new()
	s.mon = p
	s.new_id = move_id
	parent.add_child(s)
	var r: int = await s.done
	s.queue_free()
	return r

static func change(parent: Node, p: Dictionary) -> bool:
	var s := ZaMoveScreen.new()
	s.mon = p
	s.change_mode = true
	parent.add_child(s)
	await s.done
	var r := s.learnt
	s.queue_free()
	return r

func _exit_tree() -> void:
	TouchControls.cover(false)

func _ready() -> void:
	layer = 8
	if get_parent() is CanvasLayer:            # opened from a menu: draw above it
		layer = (get_parent() as CanvasLayer).layer + 1
	TouchControls.cover(true)
	dim = ColorRect.new()
	dim.color = Color(0, 0, 0, 0.55)
	dim.set_anchors_preset(Control.PRESET_FULL_RECT)
	dim.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(dim)
	L = Ui2d.make("waza_remember", "waza_remember_00")
	add_child(L)
	if L.play("in"):
		L.settle("in")
	L.play_keep()
	get_viewport().size_changed.connect(_fit)
	_fit()
	_fill_head()
	_setup_guide()
	# the header's arrows switch Pokémon and the tab's arrows / ZL-ZR marks switch to TMs in Z-A: neither here
	for n in ["L_scrollbar_00", "N_arrow_00"]:
		var pp := L.pane(n)
		if pp:
			pp.hide_pane()
	if change_mode:
		list_ids = _relearnable()
		_build_list()
		_list_mode()
	else:
		_learn_mode()
	ZaMenu.sfx("PLAY_UI_COMMON_OPEN")

func _fit() -> void:
	var vp := get_viewport().get_visible_rect().size
	var s := minf(vp.x / W, vp.y / H)
	L.scale = Vector2(s, s)
	L.position = (vp - Vector2(W, H) * s) * 0.5

func _name(id: int) -> String:
	return String(Save.moves.get(str(id), {}).get("name", "?"))

func _text(at: Ui2d, n: String, t: String) -> void:
	var p := at.pane(n) if at else null
	if p:
		p.text = t

func _show(n: String, on: bool) -> void:
	var p := L.pane(n)
	if p:
		p.force_hidden = not on
		p.force_shown = on
		p.apply()

# --- header ------------------------------------------------------------------------------------------------------

func _fill_head() -> void:
	var sp := Save.sp(int(mon.dex))
	var head := L.part("L_sec_name_00")
	if head == null:
		head = L
	var rare := head.pane("P_rare_00")
	if rare:
		rare.force_hidden = not bool(mon.get("shiny", false))
		rare.apply()
	_text(head, "T_nickname_00", Save.display_name(mon))
	_text(head, "T_level_00", "Lv. %d" % int(mon.level))
	var held := int(mon.get("held", 0))
	_text(head, "T_item_name_00", String(Save.item(held).get("name", "")) if held > 0 else "—")
	var icon_part := head.part("L_pokeicon_00")
	if icon_part:
		for n in icon_part.panes:
			if n.begins_with("P_icon") or n.begins_with("P_poke"):
				ZaMenu.set_icon(icon_part.panes[n], ZaMenu.poke_icon(int(mon.dex)))
	for n in ["L_switch_l_00", "L_switch_r_00"]:     # Z-A switches Pokémon with these: not here
		var sw := head.pane(n)
		if sw:
			sw.hide_pane()
	var g := head.part("L_seibetsu_00")
	if g:
		g.visible = String(mon.get("gender", "none")) != "none"
		g.play("ptn_seibetsu", false, 0.0 if String(mon.get("gender", "")) == "female" else 1.0, true)
	var st := Save.stats(mon)
	var keys := ["hp", "atk", "def", "spa", "spd", "spe"]
	var labels := ["hp", "atk", "def", "spatk", "spdef", "agi"]
	var slots := [0, 2, 4, 3, 5, 1]       # the six boxes in reading order: HP Attack Defense / Sp. Atk Sp. Def Speed
	for i in 6:
		var s := L.part("L_status_%02d" % slots[i])
		if s:
			_text(s, "T_status_00", Ui2d.msg("waza_remember.mstxt:msg_ui_waza_%s_00" % labels[i]))
			_text(s, "T_stat_value_00", str(int(st[keys[i]])))
	var types: Array = sp.get("types", [])
	for i in 2:
		var t := head.part("L_type_%02d" % i)
		if t:
			t.visible = i < types.size()
			if i < types.size():
				_type(t, String(types[i]))

## The "Back" guide on the title line (WazaRemember::SetupGuide: one button, msg_ui_waza_buttan_01); a bare word without a pad.
func _setup_guide() -> void:
	var g := L.part("L_opguide_00")
	if g == null:
		return
	g.play("button_b", false, -1.0, true)
	g.play("active", false, -1.0, true)
	_text(g, "T_option_00", Ui2d.msg("waza_remember.mstxt:msg_ui_waza_buttan_01"))
	var mark := g.pane("P_option_ds_00")
	if mark:
		mark.force_hidden = not ZaMenu.pad_marks()
		mark.apply()
	_back = L.pane("L_opguide_00")

func _type(t: Ui2d, type_name: String) -> void:
	var i := maxi(0, TYPES.find(type_name))
	var pic := t.pane("P_type_text_00")
	var tex := ZaMenu.type_text_tex(type_name)
	if pic and tex:
		ZaMenu.set_icon(pic, tex)
	for a in ["ptn_type", "type"]:
		if t.play(a, false, float(i), true):
			break

# --- states ------------------------------------------------------------------------------------------------------

## Level-up: the new move's panel on the left, the known moves on the right (list_switch_01 + skill_switch_01).
func _learn_mode() -> void:
	L.play("list_switch_01", false, -1.0, true)
	L.play("skill_switch_01", false, -1.0, true)
	L.play("opguide_switch_00", false, -1.0, true)
	L.play("tab_switch", false, 1.0, true)
	_show("N_switch_00", false)
	L.play("empty_skill", false, 1.0, true)
	for n in ["P_line_v_00", "P_line_v_01", "P_line_v_11", "P_line_dot_v_00"]:   # the bottom band's dividers
		_show(n, false)
	var learn := L.part("L_learn_skill_00")
	if learn:
		_list_row(learn, new_id)
		learn.play("select", false, -1.0, true)
	_details("01", new_id)
	_fill_slots()
	phase = "slots"
	_focus_slot(0, true)

## Change Moves: the relearnable moves on the left, the known moves on the right without details (list_switch_00 +
## skill_switch_00), the focused list move's details in the bottom band (N_w_status_00; empty_skill hides it).
func _list_mode() -> void:
	L.play("list_switch_00", false, -1.0, true)
	L.play("list_off", false, 0.0, true)
	L.play("skill_switch_00", false, -1.0, true)
	L.play("opguide_switch_00", false, -1.0, true)
	L.play("tab_switch", false, 0.0, true)
	_show("N_switch_00", true)
	_text(L.part("L_switchitem_00"), "T_switch_00", Ui2d.msg("waza_remember.mstxt:msg_ui_waza_tab_01"))
	var tm := L.pane("L_switchitem_01")
	if tm:
		tm.hide_pane()                     # no TMs in this game
	var sw := L.part("L_switch_00")
	if sw:
		sw.play("select_00", false, -1.0, true)
		for n in ["N_arrow_00", "N_arrow_01"]:     # one tab: nothing to switch to
			var a := sw.pane(n)
			if a:
				a.hide_pane()
	_fill_slots()
	for i in 4:
		var b := L.part("L_skill_%02d" % i)
		if b:
			b.play("unselect", false, -1.0, true)
	phase = "list"
	_cursor_off()
	_focus_list(clampi(list_sel, 0, maxi(0, list_ids.size() - 1)), true)

## WazaRememberUi::ShowForgetList: the list stays, dimmed (list_off 1), the slots take the cursor.
func _forget_mode() -> void:
	L.play("list_switch_00", false, -1.0, true)
	L.play("skill_switch_00", false, -1.0, true)
	L.play("list_off", false, 1.0, true)
	L.play("opguide_switch_00", false, -1.0, true)
	phase = "slots"
	_focus_slot(0, true)

func _fill_slots() -> void:
	for i in 4:
		var b := L.part("L_skill_%02d" % i)
		if b == null:
			continue
		if i < mon.moves.size():
			_skill_button(b, int(mon.moves[i].id))
		else:
			b.play("empty", false, -1.0, true)
		b.play("release", false, -1.0, true)

func _skill_button(b: Ui2d, id: int) -> void:
	var m: Dictionary = Save.moves.get(str(id), {})
	_text(b, "T_skill_00", String(m.get("name", "?")))
	b.play("switch_type", false, float(maxi(0, TYPES.find(String(m.get("type", "Normal"))))), true)
	b.play("plus_off", false, -1.0, true)
	b.play("empty_not", false, -1.0, true)
	b.play("active", false, -1.0, true)

## A move-list row (waza_remember_skill_list_00): type colour, name, no TM icon.
func _list_row(r: Ui2d, id: int) -> void:
	var m: Dictionary = Save.moves.get(str(id), {})
	_text(r, "T_skill_00", String(m.get("name", "?")))
	r.play("switch_type", false, float(maxi(0, TYPES.find(String(m.get("type", "Normal"))))), true)
	r.play("switch_icon", false, 0.0, true)
	r.play("switch_plus", false, 0.0, true)
	r.play("active", false, -1.0, true)
	var rem := r.pane("N_remember_00")
	if rem:
		rem.hide_pane()

## Type, category, power and cooldown of a move (suffix "00" bottom band, "01" new move, "02" focused known move).
func _details(sfx: String, id: int) -> void:
	var m: Dictionary = Save.moves.get(str(id), {})
	var pw := int(m.get("power", 0))
	_text(L, "T_power_value_" + sfx, str(pw) if pw > 0 else Ui2d.msg("waza_remember.mstxt:msg_ui_waza_count_03"))
	BattleRules.init()
	var cd := BattleRules.cooldown(BattleRules.make(mon), id) if id > 0 else 0.0
	_text(L, "T_cd_value_" + sfx, "%.1f" % cd)
	_text(L, "T_waza_desc_" + sfx, String(m.get("desc", "")))
	var tp := L.part("L_type_" + sfx)
	if tp:
		_type(tp, String(m.get("type", "Normal")))
	var cl := L.part("L_class_" + sfx)
	if cl:
		var c := String(m.get("cat", "Physical"))
		cl.play("ptn_class", false, 0.0 if c == "Physical" else (1.0 if c == "Special" else 2.0), true)

# --- the move list (change mode) ----------------------------------------------------------------------------------

func _relearnable() -> Array:
	var known: Array = []
	for m in mon.get("moves", []):
		known.append(int(m.id))
	var out: Array = []
	for e in Save.sp(int(mon.dex)).get("moves", []):
		var id := int(e[1])
		if int(e[0]) <= int(mon.level) and not known.has(id) and not out.has(id) and Save.moves.has(str(id)):
			out.append(id)
	out.reverse()
	return out

func _build_list() -> void:
	var panel := L.part("L_skill_list_00")
	if panel == null:
		return
	for i in LIST_ROWS:
		var r: Ui2d = panel.part("L_waza_list_00") if i == 0 else panel.clone_part("L_waza_list_00", Vector2(0, LIST_ROW * i))
		if r:
			_rows.append(r)
	_refresh_list()

func _refresh_list() -> void:
	for i in _rows.size():
		var r: Ui2d = _rows[i]
		var k := list_top + i
		r.visible = k < list_ids.size()
		if k < list_ids.size():
			_list_row(r, int(list_ids[k]))
			r.play("select" if k == list_sel and phase == "list" else "unselect", false, -1.0, true)
	var empty := list_ids.is_empty()
	L.play("empty_skill", false, 1.0 if empty else 0.0, true)

func _focus_list(i: int, first := false) -> void:
	if list_ids.is_empty():
		_refresh_list()
		return
	list_sel = clampi(i, 0, list_ids.size() - 1)
	if list_sel < list_top:
		list_top = list_sel
	elif list_sel >= list_top + LIST_ROWS:
		list_top = list_sel - LIST_ROWS + 1
	_refresh_list()
	var r: Ui2d = _rows[list_sel - list_top]
	if not first:
		r.play("select")
	_details("00", int(list_ids[list_sel]))

# --- slots ---------------------------------------------------------------------------------------------------------

func _focus_slot(i: int, first := false) -> void:
	slot_sel = clampi(i, 0, 3)
	for k in 4:
		var b := L.part("L_skill_%02d" % k)
		if b:
			b.play("select" if k == slot_sel else "unselect", false, -1.0 if first else 0.0, first)
	var b := L.part("L_skill_%02d" % slot_sel)
	if b and not first:
		b.play("key_select")
	if slot_sel < mon.moves.size():
		_details("02", int(mon.moves[slot_sel].id))
		L.play("empty_skill_set", false, 0.0, true)
	else:
		L.play("empty_skill_set", false, 1.0, true)
	_cursor_to.call_deferred(b)

func _cursor_to(b: Ui2d) -> void:
	var cp := L.pane("L_cursor_00")
	var cur := L.part("L_cursor_00")
	if cp == null or cur == null or b == null:
		return
	cp.force_hidden = false
	cp.apply()
	cur.play("active", false, -1.0, true)
	cur.play("normal", false, -1.0, true)
	var a := b.pane("N_cursor")
	if a:
		cp.pin_to(a.global_position)

func _cursor_off() -> void:
	var cp := L.pane("L_cursor_00")
	if cp:
		cp.force_hidden = true
		cp.apply()

## A slot picked: an empty one takes the move, a known one asks first (WazaRemember::AskForget).
func _pick_slot(i: int) -> void:
	var id := new_id if not change_mode else int(list_ids[list_sel])
	phase = "busy"
	ZaMenu.sfx("PLAY_UI_COMMON_DECIDE")
	var b := L.part("L_skill_%02d" % i)
	var cur := L.part("L_cursor_00")
	if cur:
		cur.play("decide")
	if i < mon.moves.size():
		if b:
			b.play("selecting")
		var old := _name(int(mon.moves[i].id))
		var q := _line("msg_ui_omoidashi_waza_msg_05", [old])
		var yes: bool = await _ask(q)
		if not yes:
			if b:
				b.play("release")
			phase = "slots"
			return
	if not change_mode:
		await _setting(b)
		done.emit(i)
		return
	var entry := {"id": id, "pp": int(Save.moves.get(str(id), {}).get("pp", 10))}
	var was := _name(int(mon.moves[i].id)) if i < mon.moves.size() else ""
	if i < mon.moves.size():
		mon.moves[i] = entry
	else:
		mon.moves.append(entry)
		i = mon.moves.size() - 1
		b = L.part("L_skill_%02d" % i)
	learnt = true
	_fill_slots()
	await _setting(b)
	if was != "":
		await _say(_line("msg_ui_oshie_waza_msg_10", [was, _name(id)]))
	list_ids = _relearnable()
	_list_mode()

## WazaRememberUi::LearnSelectedMove: the slot's "setting" + WAZA_ACQUIRE.
func _setting(b: Ui2d) -> void:
	ZaMenu.sfx_or("PLAY_UI_COMMON_WAZA_ACQUIRE", "PLAY_UI_COMMON_DECIDE")
	if b:
		b.play("setting")
	await get_tree().create_timer(10.0 / 60.0).timeout

## One of Z-A's lines with the move names in its [VAR 0107] slots (the rest of the codes dropped, spacing tidied).
func _line(label: String, names: Array) -> String:
	var t := Ui2d.load_json("res://data/za_text/waza_remember.json")
	var s := String(t.get(label, ""))
	var k := 0
	var re := RegEx.create_from_string("\\[VAR ([0-9A-F]{4}) [0-9A-F]{4}\\]")
	var out := ""
	var at := 0
	for m in re.search_all(s):
		out += s.substr(at, m.get_start() - at)
		if m.get_string(1) == "0107":
			out += String(names[k]) if k < names.size() else ""
			k += 1
		at = m.get_end()
	out += s.substr(at)
	return " ".join(out.split("\n", false)).replace("  ", " ").strip_edges()

# --- Z-A's system message (msg/msg_sys_00) ---------------------------------------------------------------------------

func _open_msg(text: String) -> void:
	if _msg == null:
		_msg = Ui2d.make("msg", "msg_sys_00")
		add_child(_msg)
	_msg.visible = true
	_msg.scale = L.scale
	_msg.position = L.position
	var t0 := _msg.pane("T_00")
	var t1 := _msg.pane("T_01")
	var lines := _wrap(text, t0)
	t0.text = lines[0] if lines.size() > 0 else ""
	t1.text = " ".join(lines.slice(1)) if lines.size() > 1 else ""
	_msg.play("in")
	_msg.play_keep()
	ZaMenu.sfx("PLAY_UI_COMMON_MESSAGE_ON")

func _wrap(text: String, p: Ui2dPane) -> Array:
	var out: Array = []
	var cur := ""
	for w in text.split(" ", false):
		var t := w if cur == "" else cur + " " + w
		p.text = t
		if cur != "" and p.text_width() > p.p_size.x:
			out.append(cur)
			cur = w
		else:
			cur = t
	if cur != "":
		out.append(cur)
	return out

func _close_msg() -> void:
	if _msg:
		_msg.play("out")
		await get_tree().create_timer(8.0 / 60.0).timeout
		_msg.visible = false

## Yes / No at the window's N_context (WazaRemember::AskForget: msg_ui_waza_msg_yes / no).
func _ask(text: String) -> bool:
	_open_msg(text)
	var mc := _msg.pane("L_cursor_00")
	if mc:
		mc.force_hidden = true
		mc.apply()
	var c := _msg.pane("N_context")
	var pt := Vector2(1420, 560)
	if c:
		pt = (c.global_position - _msg.position) / _msg.scale.x
	var menu := ZaContextMenu.open(_msg, pt,
		[Ui2d.msg("waza_remember.mstxt:msg_ui_waza_msg_yes"), Ui2d.msg("waza_remember.mstxt:msg_ui_waza_msg_no")], 0)
	var k: int = await menu.chosen
	await _close_msg()
	return k == 0

## A line that waits for a tap / A (WazaRemember::ShowTeachMessage).
func _say(text: String) -> void:
	_open_msg(text)
	var mc := _msg.pane("L_cursor_00")
	if mc:
		mc.force_hidden = false
		mc.apply()
	var cur := _msg.part("L_cursor_00")
	if cur:
		cur.play("in")
		cur.play("keep", true)
	phase = "wait"
	while phase == "wait":
		await get_tree().process_frame
	await _close_msg()

# --- input -----------------------------------------------------------------------------------------------------------

func _back_out() -> void:
	ZaMenu.sfx("PLAY_UI_COMMON_CANCEL")
	if change_mode and phase == "slots":
		_list_mode()
		return
	phase = "busy"
	if L.play("out"):
		await get_tree().create_timer(8.0 / 60.0).timeout
	ZaMenu.sfx("PLAY_UI_COMMON_CLOSE")
	done.emit(-1)

func _process(dt: float) -> void:
	if _rep_dir == Vector2i.ZERO:
		return
	_rep_t -= dt
	if _rep_t <= 0.0:
		_rep_t = ZaMenu.REPEAT_EVERY
		_step(_rep_dir, true)

func _step(d: Vector2i, held := false) -> void:
	if d.y == 0 or phase not in ["list", "slots"]:
		return
	var n := list_ids.size() if phase == "list" else 4
	var cur := list_sel if phase == "list" else slot_sel
	if n == 0:
		return
	var r := ZaUiGrid.move(cur, d, 1, n, ZaUiGrid.STOP, ZaUiGrid.WRAP, func(_i): return true)
	if not bool(r.moved):
		return
	if held and bool(r.wrapped):
		# a held key doesn't wrap: the cursor waits at the end (one pause sound)
		if not _paused:
			ZaMenu.sfx("PLAY_UI_COMMON_CURSOR_PAUSE")
			_paused = true
		return
	_paused = false
	if phase == "list":
		(_rows[list_sel - list_top] as Ui2d).play("unselect")
		_focus_list(int(r.sel))
	else:
		_focus_slot(int(r.sel))
	ZaMenu.sfx("PLAY_UI_COMMON_SELECT")
	if bool(r.wrapped):
		ZaMenu.sfx("PLAY_UI_COMMON_CURSOR_RETURN")

func _input(e: InputEvent) -> void:
	if e is InputEventMouseButton and e.device == InputEvent.DEVICE_ID_EMULATION:
		return
	if e is InputEventKey and (e as InputEventKey).echo:
		get_viewport().set_input_as_handled()
		return
	if phase == "wait":
		if (e is InputEventScreenTouch and e.pressed) or (e is InputEventMouseButton and e.pressed) or e.is_action_pressed("ui_accept"):
			get_viewport().set_input_as_handled()
			phase = "busy"
		return
	if phase == "busy":
		return
	for a in ["ui_up", "ui_down"]:
		if e.is_action_released(a):
			_rep_dir = Vector2i.ZERO
			_paused = false
	var at := Vector2.INF
	if e is InputEventScreenTouch and e.pressed:
		at = e.position
	elif e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
		at = e.position
	if at != Vector2.INF:
		get_viewport().set_input_as_handled()
		_tap(at)
		return
	if e.is_action_pressed("ui_cancel"):
		get_viewport().set_input_as_handled()
		_back_out()
	elif e.is_action_pressed("ui_accept"):
		get_viewport().set_input_as_handled()
		_accept()
	elif e.is_action_pressed("ui_up") or e.is_action_pressed("ui_down"):
		get_viewport().set_input_as_handled()
		_rep_dir = Vector2i(0, -1 if e.is_action_pressed("ui_up") else 1)
		_rep_t = ZaMenu.REPEAT_DELAY
		_step(_rep_dir)

func _accept() -> void:
	if phase == "list" and not list_ids.is_empty():
		ZaMenu.sfx("PLAY_UI_COMMON_DECIDE")
		(_rows[list_sel - list_top] as Ui2d).play("key_select")
		_forget_mode()
	elif phase == "slots":
		_pick_slot(slot_sel)

func _tap(at: Vector2) -> void:
	if _back and _back.is_visible_in_tree() and _back.global_rect().has_point(at):
		_back_out()
		return
	if phase == "list":
		for i in _rows.size():
			var r: Ui2d = _rows[i]
			if r.visible and _rect(r).has_point(at):
				var k := list_top + i
				if k == list_sel:
					_accept()
				else:
					(_rows[list_sel - list_top] as Ui2d).play("unselect")
					_focus_list(k)
					ZaMenu.sfx("PLAY_UI_COMMON_SELECT")
				return
		return
	for i in 4:
		var b := L.part("L_skill_%02d" % i)
		if b and _rect(b).has_point(at):
			if i >= mon.moves.size() and not change_mode:
				return
			if i == slot_sel:
				_pick_slot(i)
			else:
				_focus_slot(i)
				ZaMenu.sfx("PLAY_UI_COMMON_SELECT")
			return
	if change_mode and phase == "slots":
		_back_out()                       # a tap off the slots goes back to the list

func _rect(u: Ui2d) -> Rect2:
	var r := Rect2()
	var first := true
	for n in u.panes:
		var p: Ui2dPane = u.panes[n]
		if (p.kind == "pic" or p.kind == "wnd") and p.is_visible_in_tree():
			var g := p.global_rect()
			if g.size.x <= 0.0:
				continue
			r = g if first else r.merge(g)
			first = false
	return r
