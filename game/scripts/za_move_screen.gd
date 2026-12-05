class_name ZaMoveScreen
extends CanvasLayer
## Legends Z-A's move screen (assets/ui2d/waza_remember: waza_remember_00), used when a Pokémon wants to learn a move
## but already knows four: the Pokémon at the top (icon, name, level, types, stats), the new move on the left, the four
## moves it knows round the diamond on the right, and each move's type / category / power / cooldown underneath.
## Tap a known move to pick it, tap it again to forget it for the new one; "Don't learn" keeps the four.
## `await ZaMoveScreen.ask(parent, mon, move_id)` -> the slot replaced (0..3), or -1.

signal done(slot: int)

const W := 1920.0
const H := 1080.0
const TYPES := ["Normal", "Fighting", "Flying", "Poison", "Ground", "Rock", "Bug", "Ghost", "Steel", "Fire", "Water",
	"Grass", "Electric", "Psychic", "Ice", "Dragon", "Dark", "Fairy"]

var mon: Dictionary
var new_id := 0
var L: Ui2d
var dim: ColorRect
var sel := -1
var _cancel: Button

static func ask(parent: Node, p: Dictionary, move_id: int) -> int:
	var s := ZaMoveScreen.new()
	s.mon = p
	s.new_id = move_id
	parent.add_child(s)
	var r: int = await s.done
	s.queue_free()
	return r

func _exit_tree() -> void:
	TouchControls.cover(false)

func _ready() -> void:
	layer = 8
	# opened from a menu (ZaMenu is a CanvasLayer at 20): draw above it
	if get_parent() is CanvasLayer:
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
	_fill()
	_cancel = Button.new()
	_cancel.text = "Don't learn " + _name(new_id)
	_cancel.focus_mode = Control.FOCUS_NONE
	_cancel.add_theme_font_override("font", ZaFont.by_name("system32_bold_jpn.fcpx").vec)
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.1, 0.12, 0.22, 0.95)
	sb.set_corner_radius_all(30)
	sb.set_content_margin_all(14)
	for st in ["normal", "hover", "pressed", "focus"]:
		_cancel.add_theme_stylebox_override(st, sb)
	_cancel.pressed.connect(func(): done.emit(-1))
	add_child(_cancel)
	get_viewport().size_changed.connect(_fit)
	_fit()

func _fit() -> void:
	var vp := get_viewport().get_visible_rect().size
	var s := minf(vp.x / W, vp.y / H)
	L.scale = Vector2(s, s)
	L.position = (vp - Vector2(W, H) * s) * 0.5
	_cancel.add_theme_font_size_override("font_size", int(40 * s))
	_cancel.size = Vector2(0, 0)
	_cancel.position = L.position + Vector2(1300, 960) * s

func _name(id: int) -> String:
	return String(Save.moves.get(str(id), {}).get("name", "?"))

func _text(at: Ui2d, n: String, t: String) -> void:
	var p := at.pane(n)
	if p:
		p.text = t

func _fill() -> void:
	var sp := Save.sp(int(mon.dex))
	var head := L.part("L_sec_name_00")
	var rare := head.pane("P_rare_00") if head else null
	if rare:
		rare.force_hidden = not bool(mon.get("shiny", false))     # the shiny mark only for shiny Pokémon
		rare.apply()
	if head == null:
		head = L
	_text(head, "T_nickname_00", Save.display_name(mon))
	_text(head, "T_level_00", "Lv. %d" % int(mon.level))
	_text(head, "T_item_name_00", "")
	_text(L, "T_title_02", "Current Moves")
	_text(L, "T_option_00", "")
	var icon_part := head.part("L_pokeicon_00")
	if icon_part:
		for n in icon_part.panes:
			var p: Ui2dPane = icon_part.panes[n]
			if n.begins_with("P_icon") or n.begins_with("P_poke"):
				p.tex = ZaMenu.poke_icon(int(mon.dex))
				p.tex_lock = true
				p.tex_srt = [0.0, 0.0, 0.0, 1.0, 1.0]
				p.black = Color(0, 0, 0, 0)
				p.white = Color.WHITE
				p.apply_material()
	for n in ["L_switch_l_00", "L_switch_r_00", "L_switch_00", "L_scrollbar_00", "L_opguide_00", "L_cursor_00"]:
		var pp := L.pane(n)
		if pp:
			pp.hide_pane()
	var g := head.part("L_seibetsu_00")
	if g:
		g.visible = String(mon.get("gender", "none")) != "none"
		g.play("ptn_seibetsu", false, 0.0 if String(mon.get("gender", "")) == "female" else 1.0, true)
	var types: Array = sp.get("types", [])
	for i in 2:
		var t := L.part("L_type_%02d" % i)
		if t == null:
			continue
		t.visible = i < types.size()
		if i < types.size():
			_type(t, String(types[i]))
	var st := Save.stats(mon)
	var names := ["HP", "Attack", "Defense", "Sp. Atk", "Sp. Def", "Speed"]
	var keys := ["hp", "atk", "def", "spa", "spd", "spe"]
	for i in 6:
		var s := L.part("L_status_%02d" % i)
		if s:
			_text(s, "T_status_00", names[i])
			_text(s, "T_stat_value_00", str(int(st[keys[i]])))
	# the new move: the list holds just it
	var list := L.part("L_skill_list_00")
	if list:
		list.visible = false
	var learn := L.part("L_learn_skill_00")
	if learn:
		_skill_button(learn, new_id)
	_details("01", new_id)
	for i in 4:
		var b := L.part("L_skill_%02d" % i)
		if b == null:
			continue
		if i < mon.moves.size():
			_skill_button(b, int(mon.moves[i].id))
			b.play("unselect", false, -1.0, true)
		else:
			b.play("empty", false, -1.0, true)
	_details("02", int(mon.moves[0].id) if not mon.moves.is_empty() else 0)
	var w0 := L.pane("N_w_status_00")
	if w0:
		w0.hide_pane()
	# the new move's panel (left) and the picked move's details (right) are shown by the screen code in Z-A
	for n in ["N_w_status_01"]:
		var w := L.pane(n)
		if w:
			w.force_shown = true
			w.visible = true

func _type(t: Ui2d, type_name: String) -> void:
	var i := maxi(0, TYPES.find(type_name))
	for a in ["ptn_type", "type"]:
		if t.play(a, false, float(i), true):
			break
	_text(t, "T_type_00", type_name)

func _skill_button(b: Ui2d, id: int) -> void:
	var m: Dictionary = Save.moves.get(str(id), {})
	_text(b, "T_skill_00", String(m.get("name", "?")))
	b.play("switch_type", false, float(maxi(0, TYPES.find(String(m.get("type", "Normal"))))), true)
	b.play("plus_off", false, -1.0, true)
	b.play("empty_not", false, -1.0, true)
	b.play("active", false, -1.0, true)

## Type, category, power and cooldown of a move into one of the detail rows (suffix "01" new move, "02" picked move).
func _details(sfx: String, id: int) -> void:
	var m: Dictionary = Save.moves.get(str(id), {})
	_text(L, "T_type_" + sfx, "Type")
	_text(L, "T_class_" + sfx, "Category")
	_text(L, "T_power_" + sfx, "Power")
	_text(L, "T_cd_" + sfx, "Cooldown Time")
	var pw := int(m.get("power", 0))
	_text(L, "T_power_value_" + sfx, str(pw) if pw > 0 else "—")
	BattleRules.init()
	var cd := BattleRules.cooldown(BattleRules.make(mon), id) if id > 0 else 0.0
	_text(L, "T_cd_value_" + sfx, "%.1f s" % cd)
	_text(L, "T_waza_desc_" + sfx, String(m.get("desc", "")))
	var tp := L.part("L_type_" + sfx)
	if tp:
		_type(tp, String(m.get("type", "Normal")))
	var cl := L.part("L_class_" + sfx)
	if cl:
		var c := String(m.get("cat", "Physical"))
		cl.visible = c != "Status"
		cl.play("ptn_class", false, 0.0 if c == "Physical" else 1.0, true)

func _input(e: InputEvent) -> void:
	var at := Vector2.INF
	if e is InputEventScreenTouch and e.pressed:
		at = e.position
	elif e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT \
			and e.device != InputEvent.DEVICE_ID_EMULATION:
		at = e.position
	if at == Vector2.INF:
		if e.is_action_pressed("ui_cancel"):
			done.emit(-1)
		return
	if _cancel.get_global_rect().has_point(at):
		return
	get_viewport().set_input_as_handled()
	for i in mini(4, mon.moves.size()):
		var b := L.part("L_skill_%02d" % i)
		if b and _rect(b).has_point(at):
			if sel == i:
				done.emit(i)
				return
			if sel >= 0:
				L.part("L_skill_%02d" % sel).play("unselect", false, -1.0, true)
			sel = i
			b.play("select", false, -1.0, true)
			_details("02", int(mon.moves[i].id))
			for n in ["N_w_status_02", "N_w_status_03"]:
				var w := L.pane(n)
				if w:
					w.force_shown = true
					w.visible = true
			if L.play("skill_switch_01"):
				L.settle("skill_switch_01")
			_cancel.text = "Tap %s again to forget it" % _name(int(mon.moves[i].id))
			return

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
