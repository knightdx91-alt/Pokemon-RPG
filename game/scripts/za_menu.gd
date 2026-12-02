class_name ZaMenu
extends CanvasLayer
## The field menu exactly as Legends Z-A lays it out (owner, 1 Dec 2026: "the menus need to be exactly like ... Legends
## Z-A"): Z-A's own main_menu_top_00 layout, buttons, party strip, money and info panel, played by Ui2d from the game's
## files (assets/ui2d/, tools/ui2d.py). Z-A's six buttons carry our six menus with Z-A's icons: Pokémon (Boxes icon),
## Bag (Satchel), Pokédex, Trainer Card, Map, Settings (Help & Settings). Mable's Research panel is hidden; the mission
## panel shows where you are and your play time.
##
## Z-A is a 1920 x 1080 landscape game: the layout is scaled to fit the screen and centred (portrait = letterboxed).
## Touch first: tap a button, tap a party slot, tap outside / Back to close. Keys / pad: up / down, A / Enter, B / Esc.
## Open with ZaMenu.open(field); the field is paused (_busy) until it closes.

signal closed

const W := 1920.0
const H := 1080.0
## [label, icon texture (small), icon texture (big), what it opens]
const BUTTONS := [
	["Pokémon", "main_menu_list_icon_00^s", "main_menu_list_icon_big_00^s", "party"],
	["Bag", "main_menu_list_icon_01^s", "main_menu_list_icon_big_01^s", "bag"],
	["Pokédex", "main_menu_list_icon_02^s", "main_menu_list_icon_big_02^s", "dex"],
	["Trainer Card", "icon_parent^s", "icon_parent^s", "profile"],
	["Map", "icon_mresearch_rw^s", "icon_mresearch_rw^s", "map"],
	["Settings", "icon_option_00^s", "icon_option_00^s", "settings"],
]

var field: Node
var stage: Node2D
var _clip: Control
var L: Ui2d
var _dim: ColorRect
var _sel := 0
var _closing := false
var _sub: SvMenu

static var _icons := {}

static func open(f: Node) -> ZaMenu:
	var m := ZaMenu.new()
	m.field = f
	m.layer = 20
	f.add_child(m)
	return m

func _ready() -> void:
	if field and "_busy" in field:
		field._busy = true
	_dim = ColorRect.new()
	_dim.color = Color(0.02, 0.03, 0.06, 0.55)
	_dim.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_dim)
	_clip = Control.new()
	_clip.clip_contents = true
	_clip.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_clip)
	stage = Node2D.new()
	_clip.add_child(stage)
	L = Ui2d.make("main_menu", "main_menu_top_00")
	stage.add_child(L)
	_fill()
	L.play("in")
	get_viewport().size_changed.connect(_fit)
	_fit()
	_focus(0, true)

func _fit() -> void:
	var vp := get_viewport().get_visible_rect().size
	_dim.size = vp
	var s := minf(vp.x / W, vp.y / H)
	stage.scale = Vector2(s, s)
	_clip.position = (vp - Vector2(W, H) * s) * 0.5
	_clip.size = Vector2(W, H) * s
	stage.position = Vector2.ZERO

## A Pokémon's menu icon (assets/sv_ui/pokemon_icons.png, 64 px cells by national dex number).
static func poke_icon(dex: int) -> Texture2D:
	if _icons.has(dex):
		return _icons[dex]
	var atlas: Texture2D = load("res://assets/sv_ui/pokemon_icons.png")
	var img := atlas.get_image().get_region(Rect2i(((dex - 1) % 32) * 64, ((dex - 1) / 32) * 64, 64, 64))
	var t: Texture2D = ImageTexture.create_from_image(img)
	if img.is_invisible():
		# Scarlet has no icon for this species (Pidgey, Rattata ...): Z-A's Poké Ball until the full icon set is in
		t = Ui2d.texture("main_menu", "icon_ball_big_00^t")
	_icons[dex] = t
	return t

static func commas(n: int) -> String:
	var s := str(absi(n))
	var out := ""
	while s.length() > 3:
		out = "," + s.substr(s.length() - 3) + out
		s = s.substr(0, s.length() - 3)
	return ("-" if n < 0 else "") + s + out

func _button(i: int) -> Ui2d:
	return L.part("L_menu_button_%02d" % i)

func _fill() -> void:
	for i in BUTTONS.size():
		var b := _button(i)
		if b == null:
			continue
		var d: Array = BUTTONS[i]
		for t in ["T_00", "T_01"]:
			var tp := b.pane(t)
			if tp:
				tp.text = String(d[0])
		for ic in ["P_icon_00", "P_icon_01"]:
			var p := b.pane(ic)
			if p:
				p.tex = Ui2d.texture("main_menu", String(d[1]))
		for dc in ["P_deco_00", "P_deco_01", "P_deco_03"]:
			var p := b.pane(dc)
			if p:
				p.tex = Ui2d.texture("main_menu", String(d[2]))
		b.play("active", false, -1.0, true)
		b.play("unselect", false, -1.0, true)
	# money
	var money := L.pane("T_money_00")
	if money:
		money.text = commas(int(Save.data.get("money", 0)))
	# Mable's Research -> hidden; the mission panel says where you are
	for n in ["N_mresearch_00", "N_flavor_01", "N_flavor_02", "N_flavor_03", "A_opguide_01", "L_cursor_00"]:
		var p := L.pane(n)
		if p:
			p.hide_pane()
	var loc := String((Save.data.get("location", {}) as Dictionary).get("name", "Pallet Town"))
	_set_text("T_quest_name_00", loc)
	_set_text("T_quest_00", "Play time   %s\nPokédex   %d caught\nBadges   %d" % [Save.play_time(),
		(Save.data.get("caught", []) as Array).size(), (Save.data.get("badges", []) as Array).size()])
	_fill_party()

func _set_text(pane_name: String, t: String) -> void:
	var p := L.pane(pane_name)
	if p:
		p.text = t

func _fill_party() -> void:
	var list := L.part("L_temochi_00")
	if list == null:
		return
	var party: Array = Save.data.get("party", [])
	for i in 7:
		var b := list.part("L_temochi_btn_%02d" % i)
		if b == null:
			continue
		if i >= party.size() or i == 6:
			b.play("empty", false, -1.0, true)
			if i == 6:
				b.visible = false
			continue
		var p: Dictionary = party[i]
		var ic := b.pane("P_icon_00")
		if ic:
			ic.tex = poke_icon(int(p.dex))
		var lv := b.pane("T_lv_num_00")
		if lv:
			lv.text = "Lv. %d" % int(p.level)
		var ex := b.pane("T_exp_00")
		if ex:
			ex.hide_pane()
		b.play("empty_not", false, -1.0, true)
		b.play("unselect", false, -1.0, true)
		b.play("exp_out", false, 6.0, true)
		b.play("ptn_gauge", false, 0.0, true)
		for hide in ["N_item_ptn_01", "N_item_ptn_00"]:
			var hp_ := b.pane(hide)
			if hp_:
				hp_.hide_pane()
		for hide_part in ["L_icon_01", "L_icon_02", "L_wazamachine_00", "L_sick_00"]:
			var pp := b.pane(hide_part)
			if pp:
				pp.hide_pane()
		b.play("item_off", false, -1.0, true)
		b.play("hinshi_on" if int(p.hp) <= 0 else "hinshi_off", false, -1.0, true)
		var hp := b.part("L_hp_00")
		if hp:
			var st := Save.stats(p)
			_set_gauge(hp, float(p.hp) / maxf(1.0, float(st.hp)), true)
			var bubble := hp.pane("A_hp_num_00")
			if bubble:
				bubble.hide_pane()
			var h0 := hp.pane("T_hp_num_00")
			if h0:
				h0.text = str(int(p.hp))
			var h2 := hp.pane("T_hp_num_02")
			if h2:
				h2.text = str(int(st.hp))
		var exp_part := b.part("L_exp_00")
		if exp_part:
			var lo := Save.exp_for(int(p.dex), int(p.level))
			var hi := Save.exp_for(int(p.dex), int(p.level) + 1)
			_set_gauge(exp_part, clampf(float(int(p.get("exp", lo)) - lo) / maxf(1.0, float(hi - lo)), 0.0, 1.0))

## Z-A's HP / EXP gauges: "gauge_scale" runs frame 0..100 for empty..full; HP turns yellow / red when low.
func _set_gauge(g: Ui2d, r: float, hp := false) -> void:
	r = clampf(r, 0.0, 1.0)
	g.play("gauge_scale", false, 100.0 * r, true)
	if hp:
		g.play("color_red" if r <= 0.2 else ("color_yellow" if r <= 0.5 else "color_green"), false, -1.0, true)

func _focus(i: int, first := false) -> void:
	var old := _sel
	_sel = clampi(i, 0, BUTTONS.size() - 1)
	if not first and old != _sel:
		var ob := _button(old)
		if ob:
			ob.play("unselect")
	var b := _button(_sel)
	if b:
		b.play("select")

func _activate(i: int) -> void:
	if _closing:
		return
	var id := String(BUTTONS[i][3])
	# the screens behind the buttons are being moved to Z-A's layouts one by one; until then they open Scarlet's
	visible = false
	_sub = SvMenu.open(field)
	_sub.closed.connect(_sub_closed)
	await get_tree().process_frame
	if is_instance_valid(_sub):
		_sub._open_tile(id)
		_sub._stack = [_sub._stack.back()] if not _sub._stack.is_empty() else []

func _sub_closed() -> void:
	_sub = null
	visible = true
	if field and "_busy" in field:
		field._busy = true

func close() -> void:
	if _closing:
		return
	_closing = true
	L.play("out")
	await get_tree().create_timer(0.25).timeout
	if field and "_busy" in field:
		field._busy = false
	closed.emit()
	queue_free()

func _input(e: InputEvent) -> void:
	if not visible or _closing or _sub != null:
		return
	var pos := Vector2(-1, -1)
	if e is InputEventScreenTouch and (e as InputEventScreenTouch).pressed:
		pos = (e as InputEventScreenTouch).position
	elif e is InputEventMouseButton and (e as InputEventMouseButton).pressed and (e as InputEventMouseButton).button_index == MOUSE_BUTTON_LEFT:
		pos = (e as InputEventMouseButton).position
	if pos.x >= 0.0:
		get_viewport().set_input_as_handled()
		_tap(pos)
		return
	if e.is_action_pressed("ui_cancel") or (e is InputEventKey and e.pressed and not e.echo and (e as InputEventKey).keycode == KEY_X):
		get_viewport().set_input_as_handled()
		close()
	elif e.is_action_pressed("ui_down"):
		get_viewport().set_input_as_handled()
		_focus((_sel + 1) % BUTTONS.size())
	elif e.is_action_pressed("ui_up"):
		get_viewport().set_input_as_handled()
		_focus((_sel + BUTTONS.size() - 1) % BUTTONS.size())
	elif e.is_action_pressed("ui_accept"):
		get_viewport().set_input_as_handled()
		_activate(_sel)

func _tap(pos: Vector2) -> void:
	for i in BUTTONS.size():
		var b := _button(i)
		if b and b.root_pane and _part_rect(i).has_point(pos):
			_focus(i)
			_activate(i)
			return
	var list := L.part("L_temochi_00")
	if list:
		var party: Array = Save.data.get("party", [])
		for i in party.size():
			var pane := list.pane("L_temochi_btn_%02d" % i)
			if pane and pane.global_rect().has_point(pos):
				_focus(0)
				_activate(0)
				return
	# a tap away from the buttons and the party closes the menu
	if not _in_list(pos):
		close()

func _part_rect(i: int) -> Rect2:
	var pane := L.pane("L_menu_button_%02d" % i)
	return pane.global_rect() if pane else Rect2()

func _in_list(pos: Vector2) -> bool:
	var r := _part_rect(0)
	for i in range(1, BUTTONS.size()):
		r = r.merge(_part_rect(i))
	return r.grow(20).has_point(pos)
