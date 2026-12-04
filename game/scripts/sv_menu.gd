class_name SvMenu
extends CanvasLayer
## The X menu in Scarlet's style, over the field: your party down the left, the menu tiles on the right (Pokémon, Bag,
## Pokédex, Map, Profile, Settings, Save), each opening its own full screen with the orange header and footer. One
## screen, touch first (tap a tile, tap Back), keys / pad work too (arrows, A / Enter, B / Esc / X).
## Open with SvMenu.open(field); the field is paused (_busy) until it closes.

signal closed

var field: Node
var R: SvRoot
var _page: Control
var _stack: Array = []        # page builders to go back to

const TILES := [["Pokémon", "party"], ["Bag", "bag"], ["Pokédex", "dex"], ["Map", "map"], ["Profile", "profile"],
	["Settings", "settings"], ["Save", "save"], ["Title screen", "title"]]

static func open(f: Node) -> SvMenu:
	var m := SvMenu.new()
	m.field = f
	m.layer = 20
	f.add_child(m)
	return m

func _ready() -> void:
	if field and "_busy" in field:
		field._busy = true
	R = SvUi.root(self)
	R.add_child(SvUi.backdrop(0.9))
	_show(_main)
	R.resized.connect(func(): _show(_stack.back() if not _stack.is_empty() else _main, false))

func close() -> void:
	if field and "_busy" in field:
		field._busy = false
	closed.emit()
	queue_free()

func _input(e: InputEvent) -> void:
	if e.is_action_pressed("ui_cancel") or (e is InputEventKey and e.pressed and not e.echo and (e as InputEventKey).keycode == KEY_X):
		get_viewport().set_input_as_handled()
		_back()

func _back() -> void:
	if _stack.size() <= 1:
		close()
		return
	_stack.pop_back()
	_show(_stack.back(), false)

## Replace the page with `builder` (a Callable returning a Control).
func _show(builder: Callable, push := true) -> void:
	if push:
		_stack.append(builder)
	if _page:
		_page.queue_free()
	_page = builder.call()
	R.add_child(_page)
	_page.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	await get_tree().process_frame
	var b := _first_button(_page)
	if b and not DisplayServer.is_touchscreen_available():
		b.grab_focus()

func _first_button(n: Node) -> Button:
	for c in n.get_children():
		if c is Button and (c as Button).visible and not (c as Button).disabled:
			return c
		var r := _first_button(c)
		if r:
			return r
	return null

## The frame every screen shares: header, the body, footer.
func _frame(title: String, body: Control, right := "", hints := "Ⓑ Back") -> Control:
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 0)
	v.add_child(SvUi.header(title, right))
	var m := MarginContainer.new()
	for side in ["left", "right", "top", "bottom"]:
		m.add_theme_constant_override("margin_" + side, 22)
	m.size_flags_vertical = Control.SIZE_EXPAND_FILL
	m.add_child(body)
	v.add_child(m)
	var bar := HBoxContainer.new()
	var back := SvUi.button("◀  Back", _back, 22, 48)
	back.custom_minimum_size.x = 170
	var f := SvUi.footer(hints)
	f.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	bar.add_child(back)
	bar.add_child(f)
	v.add_child(bar)
	return v

# --- main: party + tiles ------------------------------------------------------------------------------------

func _main() -> Control:
	var wide := R.is_wide()
	var box: BoxContainer = HBoxContainer.new() if wide else VBoxContainer.new()
	box.add_theme_constant_override("separation", 22)
	var party := _party_column(wide)
	party.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	party.size_flags_stretch_ratio = 1.2
	box.add_child(party)
	var tiles := GridContainer.new()
	tiles.columns = 1 if wide else 2
	tiles.add_theme_constant_override("h_separation", 14)
	tiles.add_theme_constant_override("v_separation", 12)
	tiles.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	for t in TILES:
		var b := SvUi.button("   " + String(t[0]), _open_tile.bind(String(t[1])), 30, 70)
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		tiles.add_child(b)
	box.add_child(tiles)
	var money := "₽%s   %s" % [_commas(int(Save.data.get("money", 0))), Save.play_time()]
	return _frame("Menu", box, money, "Ⓐ Select   Ⓑ / Ⓧ Close")

func _open_tile(id: String) -> void:
	match id:
		"party": _show(_party)
		"bag": _show(_bag)
		"dex": _show(_dex)
		"map": _show(_map)
		"profile": _show(_profile)
		"settings": _show(_settings)
		"save": _show(_save)
		"title":
			get_tree().change_scene_to_file("res://scenes/sv_title.tscn")

func _party_column(compact: bool) -> Control:
	var g := GridContainer.new()
	g.columns = 1 if compact else 2
	g.add_theme_constant_override("v_separation", 10)
	g.add_theme_constant_override("h_separation", 10)
	var party: Array = Save.data.get("party", [])
	for i in 6:
		if i < party.size():
			g.add_child(_mon_card(party[i], _show.bind(_summary.bind(i))))
		else:
			var empty := SvUi.panel(Color(0.17, 0.24, 0.37, 0.5), 14, 10)
			empty.custom_minimum_size = Vector2(0, 78)
			empty.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			g.add_child(empty)
	return g

## One party slot: icon, name, Lv., HP bar (a button: tap for the summary).
func _mon_card(p: Dictionary, cb: Callable) -> Button:
	var b := SvUi.dark_button("", cb, 22, 78)
	b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var h := HBoxContainer.new()
	h.set_anchors_preset(Control.PRESET_FULL_RECT)
	h.offset_left = 10; h.offset_right = -14
	h.mouse_filter = Control.MOUSE_FILTER_IGNORE
	h.add_child(SvUi.icon("pokemon_icons", int(p.dex) - 1, 70))
	var v := VBoxContainer.new()
	v.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	v.alignment = BoxContainer.ALIGNMENT_CENTER
	v.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var top := HBoxContainer.new()
	top.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var nm := SvUi.label(Save.display_name(p) + ("  ★" if p.get("shiny", false) else ""), 24, Color.WHITE, true)
	nm.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	top.add_child(nm)
	top.add_child(SvUi.label("Lv. %d" % int(p.level), 22, SvUi.CURSOR, true))
	v.add_child(top)
	var st := Save.stats(p)
	var hb := HBoxContainer.new()
	hb.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var bar := SvUi.hp_bar(int(p.hp), int(st.hp), 150)
	bar.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	hb.add_child(bar)
	hb.add_child(SvUi.label("  %d / %d" % [int(p.hp), int(st.hp)], 20, SvUi.MUTED))
	v.add_child(hb)
	h.add_child(v)
	b.add_child(h)
	return b

# --- party + summary ----------------------------------------------------------------------------------------

func _party() -> Control:
	var col := _party_column(false)
	var s := ScrollContainer.new()
	s.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	col.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	s.add_child(col)
	return _frame("Pokémon", s, "", "Ⓐ Summary   Ⓑ Back")

var _sum_tab := 0

func _summary(i: int) -> Control:
	var party: Array = Save.data.get("party", [])
	var p: Dictionary = party[i]
	var spc := Save.sp(int(p.dex))
	var st := Save.stats(p)
	var wide := R.is_wide()
	var box: BoxContainer = HBoxContainer.new() if wide else VBoxContainer.new()
	box.add_theme_constant_override("separation", 22)
	# left: the Pokémon
	var left := SvUi.panel(SvUi.NAVY_2, 18, 18)
	left.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var lv := VBoxContainer.new()
	lv.alignment = BoxContainer.ALIGNMENT_CENTER
	var ic := SvUi.icon("pokemon_icons", int(p.dex) - 1, 220)
	ic.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	lv.add_child(ic)
	var g: String = {"male": " ♂", "female": " ♀"}.get(String(p.get("gender", "")), "")
	lv.add_child(SvUi.label(Save.display_name(p) + g, 34, Color.WHITE, true, HORIZONTAL_ALIGNMENT_CENTER))
	lv.add_child(SvUi.label("Lv. %d   No. %04d" % [int(p.level), int(p.dex)], 24, SvUi.MUTED, false, HORIZONTAL_ALIGNMENT_CENTER))
	var types := HBoxContainer.new()
	types.alignment = BoxContainer.ALIGNMENT_CENTER
	for t in spc.get("types", []):
		types.add_child(SvUi.type_chip(String(t)))
	lv.add_child(types)
	left.add_child(lv)
	box.add_child(left)
	# right: tabs
	var right := VBoxContainer.new()
	right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	right.size_flags_stretch_ratio = 1.4
	right.add_theme_constant_override("separation", 12)
	var tabs := HBoxContainer.new()
	tabs.add_theme_constant_override("separation", 10)
	for k in 3:
		var b := SvUi.button(["Info", "Stats", "Moves"][k], _set_tab.bind(k, i), 24, 52)
		b.alignment = HORIZONTAL_ALIGNMENT_CENTER
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		if k == _sum_tab:
			b.add_theme_stylebox_override("normal", SvUi.style(SvUi.ORANGE, 14, 0, Color.TRANSPARENT, 18))
			b.add_theme_color_override("font_color", Color.WHITE)
		tabs.add_child(b)
	right.add_child(tabs)
	var card := SvUi.panel(SvUi.CARD, 18, 22)
	card.size_flags_vertical = Control.SIZE_EXPAND_FILL
	var cv := VBoxContainer.new()
	cv.add_theme_constant_override("separation", 10)
	if _sum_tab == 0:
		var nat: Array = Save.names.get("natures", [])
		var ab_i := clampi(int(p.get("ability", 0)), 0, maxi(0, (spc.get("abilities", []) as Array).size() - 1))
		var rows := [["Trainer", String(Save.data.get("name", ""))], ["ID No.", "%06d" % int(Save.data.get("trainer_id", 0))],
			["Nature", String(nat[int(p.nature)]) if int(p.nature) < nat.size() else ""],
			["Ability", String(spc.get("abilities", [""])[ab_i])],
			["Met", "%s, Lv. %d" % [String(p.get("met", "")), int(p.get("met_level", 1))]],
			["Exp. Points", str(int(p.get("exp", 0)))],
			["To next level", str(maxi(0, Save.exp_for(int(p.dex), int(p.level) + 1) - int(p.get("exp", 0))))]]
		for r in rows:
			cv.add_child(_kv(String(r[0]), String(r[1])))
		var info := SvUi.wrap_label(String((spc.get("ability_info", [""]) as Array)[ab_i] if (spc.get("ability_info", []) as Array).size() > ab_i else ""), 22, SvUi.INK)
		cv.add_child(info)
	elif _sum_tab == 1:
		var labels := {"hp": "HP", "atk": "Attack", "def": "Defense", "spa": "Sp. Atk", "spd": "Sp. Def", "spe": "Speed"}
		var nm = Save.NATURE_MOD.get(int(p.nature))
		for k in ["hp", "atk", "def", "spa", "spd", "spe"]:
			var h := HBoxContainer.new()
			var c := SvUi.INK
			if nm != null:
				c = Color(0.85, 0.2, 0.2) if nm[0] == k else (Color(0.2, 0.4, 0.9) if nm[1] == k else SvUi.INK)
			var l := SvUi.label(String(labels[k]), 24, c, true)
			l.custom_minimum_size = Vector2(150, 0)
			h.add_child(l)
			var val := ("%d / %d" % [int(p.hp), int(st.hp)]) if k == "hp" else str(int(st[k]))
			var vl := SvUi.label(val, 24, SvUi.INK, false, HORIZONTAL_ALIGNMENT_RIGHT)
			vl.custom_minimum_size = Vector2(120, 0)
			h.add_child(vl)
			var bar := ColorRect.new()
			bar.color = SvUi.ORANGE
			bar.custom_minimum_size = Vector2(minf(260.0, float(spc.get("stats", {}).get(k, 50)) * 1.4), 14)
			bar.size_flags_vertical = Control.SIZE_SHRINK_CENTER
			var pad := Control.new(); pad.custom_minimum_size = Vector2(16, 0)
			h.add_child(pad)
			h.add_child(bar)
			cv.add_child(h)
		cv.add_child(SvUi.label("Base stats shown as bars. Red = raised by nature, blue = lowered.", 18, Color(0.4, 0.42, 0.5)))
	else:
		for m in p.get("moves", []):
			var mv: Dictionary = Save.moves.get(str(int(m.id)), {})
			var h := HBoxContainer.new()
			h.add_theme_constant_override("separation", 12)
			h.add_child(SvUi.type_chip(String(mv.get("type", "Normal")), 18))
			var nl := SvUi.label(String(mv.get("name", "?")), 26, SvUi.INK, true)
			nl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			h.add_child(nl)
			h.add_child(SvUi.label("PP %d/%d" % [int(m.pp), int(mv.get("pp", 0))], 22, SvUi.INK))
			cv.add_child(h)
			var pw := "—" if int(mv.get("power", 0)) == 0 else str(int(mv.power))
			var ac := "—" if int(mv.get("acc", 0)) > 100 or int(mv.get("acc", 0)) == 0 else str(int(mv.acc))
			cv.add_child(SvUi.label("   %s · Power %s · Accuracy %s" % [String(mv.get("cat", "")), pw, ac], 19, Color(0.38, 0.4, 0.48)))
			cv.add_child(SvUi.wrap_label("   " + String(mv.get("desc", "")), 19, Color(0.3, 0.32, 0.4)))
	var sc := ScrollContainer.new()
	sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	cv.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	sc.add_child(cv)
	card.add_child(sc)
	right.add_child(card)
	box.add_child(right)
	var nav := ""
	if party.size() > 1:
		nav = "  %d / %d" % [i + 1, party.size()]
	return _frame("Pokémon Summary", box, nav, "Ⓐ Tabs   Ⓑ Back")

func _set_tab(k: int, i: int) -> void:
	_sum_tab = k
	_show(_summary.bind(i), false)

func _set_pocket(pk: String) -> void:
	_pocket = pk
	_sel_item = -1
	_msg = ""
	_show(_bag, false)

func _set_item(id: int) -> void:
	_sel_item = id
	_msg = ""
	_show(_bag, false)

func _toss() -> void:
	Save.add_item(_sel_item, -1)
	_msg = "Tossed one."
	_show(_bag, false)

func _set_dex(d: int) -> void:
	_dex_sel = d
	_show(_dex, false)

func _kv(k: String, v: String) -> Control:
	var h := HBoxContainer.new()
	var a := SvUi.label(k, 23, Color(0.4, 0.42, 0.5), true)
	a.custom_minimum_size = Vector2(190, 0)
	h.add_child(a)
	var b := SvUi.label(v, 23, SvUi.INK)
	b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	h.add_child(b)
	return h

# --- bag ----------------------------------------------------------------------------------------------------

const POCKETS := ["Medicine", "Poké Balls", "Battle Items", "Berries", "Other Items", "TMs", "Treasures",
	"Picnic Items", "Key Items"]
var _pocket := "Medicine"
var _sel_item := -1
var _msg := ""

func _bag() -> Control:
	var bag: Dictionary = Save.data.get("bag", {})
	var wide := R.is_wide()
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 12)
	var tabs_s := ScrollContainer.new()
	tabs_s.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	tabs_s.custom_minimum_size = Vector2(0, 62)
	var tabs := HBoxContainer.new()
	tabs.add_theme_constant_override("separation", 8)
	for pk in POCKETS:
		var n := 0
		for id in bag:
			if String(Save.item(id).get("pocket", "")) == pk:
				n += 1
		var b := SvUi.button(pk + ("  %d" % n if n else ""), _set_pocket.bind(pk), 20, 52)
		b.alignment = HORIZONTAL_ALIGNMENT_CENTER
		if pk == _pocket:
			b.add_theme_stylebox_override("normal", SvUi.style(SvUi.ORANGE, 14, 0, Color.TRANSPARENT, 16))
			b.add_theme_color_override("font_color", Color.WHITE)
		tabs.add_child(b)
	tabs_s.add_child(tabs)
	v.add_child(tabs_s)
	var body: BoxContainer = HBoxContainer.new() if wide else VBoxContainer.new()
	body.add_theme_constant_override("separation", 18)
	body.size_flags_vertical = Control.SIZE_EXPAND_FILL
	var list := VBoxContainer.new()
	list.add_theme_constant_override("separation", 8)
	var ids: Array = []
	for id in bag:
		if String(Save.item(id).get("pocket", "")) == _pocket:
			ids.append(int(id))
	ids.sort()
	for id in ids:
		var it := Save.item(id)
		var b := SvUi.dark_button("", _set_item.bind(id), 24, 64)
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		var h := HBoxContainer.new()
		h.set_anchors_preset(Control.PRESET_FULL_RECT)
		h.offset_left = 8; h.offset_right = -18
		h.mouse_filter = Control.MOUSE_FILTER_IGNORE
		h.add_child(SvUi.icon("item_icons", int(it.get("icon", -1)), 56))
		var nl := SvUi.label("  " + String(it.get("name", "?")), 24, Color.WHITE, true)
		nl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		h.add_child(nl)
		h.add_child(SvUi.label("× %d" % int(bag[str(id)]), 24, Color.WHITE))
		b.add_child(h)
		list.add_child(b)
		if id == _sel_item:
			b.add_theme_stylebox_override("normal", SvUi.style(SvUi.ORANGE, 12, 0, Color.TRANSPARENT, 16))
	if ids.is_empty():
		list.add_child(SvUi.label("Nothing in this pocket yet.", 24, SvUi.MUTED))
	var ls := ScrollContainer.new()
	ls.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	ls.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	ls.size_flags_vertical = Control.SIZE_EXPAND_FILL
	list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	ls.add_child(list)
	body.add_child(ls)
	var det := SvUi.panel(SvUi.NAVY_2, 18, 20)
	det.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	det.size_flags_vertical = Control.SIZE_EXPAND_FILL
	var dv := VBoxContainer.new()
	dv.add_theme_constant_override("separation", 12)
	if _sel_item >= 0 and bag.has(str(_sel_item)):
		var it := Save.item(_sel_item)
		var top := HBoxContainer.new()
		top.add_child(SvUi.icon("item_icons", int(it.get("icon", -1)), 96))
		top.add_child(SvUi.label("  " + String(it.get("name", "")), 30, Color.WHITE, true))
		dv.add_child(top)
		dv.add_child(SvUi.wrap_label(String(it.get("desc", "")), 22, Color(0.88, 0.9, 0.95)))
		var acts := HBoxContainer.new()
		acts.add_theme_constant_override("separation", 10)
		if int(it.get("heal", 0)) > 0 or int(it.get("revive", 0)) > 0:
			var u := SvUi.button("Use", _show.bind(_use_on.bind(_sel_item)), 24, 54)
			u.alignment = HORIZONTAL_ALIGNMENT_CENTER
			u.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			acts.add_child(u)
		if _pocket != "Key Items":
			var t := SvUi.button("Toss one", _toss, 24, 54)
			t.alignment = HORIZONTAL_ALIGNMENT_CENTER
			t.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			acts.add_child(t)
		dv.add_child(acts)
	else:
		dv.add_child(SvUi.wrap_label("Choose an item to see what it does.", 22, SvUi.MUTED))
	if _msg != "":
		dv.add_child(SvUi.wrap_label(_msg, 22, SvUi.CURSOR))
	det.add_child(dv)
	body.add_child(det)
	v.add_child(body)
	return _frame("Bag", v, "₽" + _commas(int(Save.data.get("money", 0))), "Ⓐ Choose   Ⓑ Back")

## Pick a party Pokémon to use an item on (Potions, Revives).
func _use_on(id: int) -> Control:
	var it := Save.item(id)
	var g := VBoxContainer.new()
	g.add_theme_constant_override("separation", 10)
	g.add_child(SvUi.label("Use the %s on which Pokémon?" % String(it.get("name", "")), 26, Color.WHITE, true))
	var party: Array = Save.data.get("party", [])
	for i in party.size():
		g.add_child(_mon_card(party[i], func():
			var p: Dictionary = party[i]
			var mx := int(Save.stats(p).hp)
			if int(it.get("revive", 0)) > 0 and int(p.hp) <= 0:
				p.hp = maxi(1, mx / 2)
				_msg = "%s was revived!" % Save.display_name(p)
				Save.add_item(id, -1)
			elif int(it.get("heal", 0)) > 0 and int(p.hp) > 0 and int(p.hp) < mx:
				var before := int(p.hp)
				p.hp = mini(mx, int(p.hp) + int(it.heal))
				_msg = "%s's HP was restored by %d points." % [Save.display_name(p), int(p.hp) - before]
				Save.add_item(id, -1)
			else:
				_msg = "It won't have any effect."
			_back()))
	return _frame("Bag", g, "", "Ⓐ Choose   Ⓑ Back")

# --- Pokédex ------------------------------------------------------------------------------------------------

var _dex_sel := 1

func _dex() -> Control:
	var seen: Array = Save.data.get("seen", [])
	var caught: Array = Save.data.get("caught", [])
	var wide := R.is_wide()
	var body: BoxContainer = HBoxContainer.new() if wide else VBoxContainer.new()
	body.add_theme_constant_override("separation", 18)
	var list := VBoxContainer.new()
	list.add_theme_constant_override("separation", 6)
	list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	for dex in range(1, 152):
		var known := seen.has(dex) or seen.has(float(dex))
		var have := caught.has(dex) or caught.has(float(dex))
		var b := SvUi.dark_button("", _set_dex.bind(dex), 22, 56)
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		var h := HBoxContainer.new()
		h.set_anchors_preset(Control.PRESET_FULL_RECT)
		h.offset_left = 12; h.offset_right = -14
		h.mouse_filter = Control.MOUSE_FILTER_IGNORE
		h.add_child(SvUi.label("%03d" % dex, 22, SvUi.MUTED, true))
		var ic := SvUi.icon("pokemon_icons", dex - 1, 52)
		if not known:
			ic.modulate = Color(0, 0, 0, 0.55)
		h.add_child(ic)
		var nl := SvUi.label(String(Save.sp(dex).get("name", "")) if known else "- - - - -", 22, Color.WHITE, true)
		nl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		h.add_child(nl)
		if have:
			h.add_child(SvUi.label("●", 22, SvUi.ORANGE))
		b.add_child(h)
		if dex == _dex_sel:
			b.add_theme_stylebox_override("normal", SvUi.style(SvUi.ORANGE, 12, 0, Color.TRANSPARENT, 16))
		list.add_child(b)
	var ls := ScrollContainer.new()
	ls.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	ls.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	ls.size_flags_vertical = Control.SIZE_EXPAND_FILL
	ls.add_child(list)
	body.add_child(ls)
	var det := SvUi.panel(SvUi.CARD, 18, 22)
	det.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	det.size_flags_vertical = Control.SIZE_EXPAND_FILL
	det.size_flags_stretch_ratio = 1.2
	var dv := VBoxContainer.new()
	dv.add_theme_constant_override("separation", 10)
	var s := Save.sp(_dex_sel)
	var known := seen.has(_dex_sel) or seen.has(float(_dex_sel))
	var have := caught.has(_dex_sel) or caught.has(float(_dex_sel))
	var ic := SvUi.icon("pokemon_icons", _dex_sel - 1, 180)
	ic.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	if not known:
		ic.modulate = Color(0, 0, 0, 0.7)
	dv.add_child(ic)
	dv.add_child(SvUi.label("No. %04d  %s" % [_dex_sel, String(s.get("name", "")) if known else "?????"], 30, SvUi.INK, true, HORIZONTAL_ALIGNMENT_CENTER))
	if known:
		dv.add_child(SvUi.label(String(s.get("category", "")), 22, Color(0.4, 0.42, 0.5), false, HORIZONTAL_ALIGNMENT_CENTER))
		var types := HBoxContainer.new()
		types.alignment = BoxContainer.ALIGNMENT_CENTER
		for t in s.get("types", []):
			types.add_child(SvUi.type_chip(String(t)))
		dv.add_child(types)
	if have:
		dv.add_child(SvUi.label("Height %.1f m    Weight %.1f kg" % [float(s.get("height", 0)) / 100.0, float(s.get("weight", 0)) / 10.0], 22, SvUi.INK, false, HORIZONTAL_ALIGNMENT_CENTER))
		dv.add_child(SvUi.wrap_label(String(s.get("entry", "")), 22, SvUi.INK))
	elif known:
		dv.add_child(SvUi.wrap_label("Catch one to learn more about it.", 22, Color(0.4, 0.42, 0.5)))
	else:
		dv.add_child(SvUi.wrap_label("You haven't seen this Pokémon yet.", 22, Color(0.4, 0.42, 0.5)))
	det.add_child(dv)
	body.add_child(det)
	return _frame("Pokédex", body, "Seen %d   Caught %d" % [seen.size(), caught.size()], "Ⓐ Choose   Ⓑ Back")

# --- map ----------------------------------------------------------------------------------------------------

func _map() -> Control:
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 12)
	var area := "Pallet Town"
	var img_path := "res://assets/sv/pallet/map.png"
	var holder := Control.new()
	holder.size_flags_vertical = Control.SIZE_EXPAND_FILL
	holder.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	holder.clip_contents = true
	if ResourceLoader.exists(img_path):
		var t := TextureRect.new()
		t.texture = load(img_path)
		t.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		t.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		t.set_anchors_preset(Control.PRESET_FULL_RECT)
		holder.add_child(t)
		# your position, from the field (map.png covers the field's region)
		if field and "pos" in field and field.has_method("height_at") and "P" in field and not (field.P as Dictionary).is_empty():
			var reg: Array = field.P.region
			var fp: Vector3 = field.pos
			if String(field.get("inside")) != "":
				for h in field.L.houses:
					if String(h.key) == String(field.inside):
						fp = Vector3(float(h.door[0]), 0, float(h.door[1]))
			var dot := ColorRect.new()
			dot.color = Color(1, 0.25, 0.2)
			dot.size = Vector2(22, 22)
			holder.add_child(dot)
			holder.resized.connect(func():
				var tex: Texture2D = t.texture
				var s := minf(holder.size.x / tex.get_width(), holder.size.y / tex.get_height())
				var off := (holder.size - Vector2(tex.get_width(), tex.get_height()) * s) * 0.5
				var u := (fp.x - float(reg[0])) / (float(reg[1]) - float(reg[0]))
				var w := (fp.z - float(reg[2])) / (float(reg[3]) - float(reg[2]))
				dot.position = off + Vector2(u * tex.get_width(), w * tex.get_height()) * s - Vector2(11, 11))
	v.add_child(holder)
	v.add_child(SvUi.label("Kanto — %s" % area, 28, Color.WHITE, true, HORIZONTAL_ALIGNMENT_CENTER))
	return _frame("Map", v, "", "Ⓑ Back")

# --- profile ------------------------------------------------------------------------------------------------

func _profile() -> Control:
	var card := SvUi.panel(SvUi.CARD, 22, 28)
	card.size_flags_vertical = Control.SIZE_EXPAND_FILL
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 12)
	var top := HBoxContainer.new()
	var nm := SvUi.label(String(Save.data.get("name", "")), 40, SvUi.INK, true)
	nm.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	top.add_child(nm)
	top.add_child(SvUi.label("ID No. %06d" % int(Save.data.get("trainer_id", 0)), 26, SvUi.ORANGE, true))
	v.add_child(top)
	var line := ColorRect.new(); line.color = SvUi.ORANGE; line.custom_minimum_size = Vector2(0, 4)
	v.add_child(line)
	var rows := [["Money", "₽" + _commas(int(Save.data.get("money", 0)))],
		["Pokédex", "%d seen, %d caught" % [(Save.data.get("seen", []) as Array).size(), (Save.data.get("caught", []) as Array).size()]],
		["Play time", Save.play_time()], ["Adventure started", String(Save.data.get("started", ""))],
		["Home", "Pallet Town, Kanto"]]
	for r in rows:
		v.add_child(_kv(String(r[0]), String(r[1])))
	v.add_child(SvUi.label("Badges", 26, SvUi.INK, true))
	var bg := HBoxContainer.new()
	bg.add_theme_constant_override("separation", 12)
	var have: Array = Save.data.get("badges", [])
	for i in 8:
		var b := PanelContainer.new()
		b.add_theme_stylebox_override("panel", SvUi.style(SvUi.ORANGE if i < have.size() else Color(0.82, 0.84, 0.88), 32, 0))
		b.custom_minimum_size = Vector2(54, 54)
		bg.add_child(b)
	v.add_child(bg)
	card.add_child(v)
	return _frame("Trainer Profile", card, "", "Ⓑ Back")

# --- settings -----------------------------------------------------------------------------------------------

func _settings() -> Control:
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 12)
	v.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	v.add_child(_choice_row("Text speed", ["Slow", "Normal", "Fast"], "text_speed"))
	v.add_child(_slider_row("Music volume", "music"))
	v.add_child(_slider_row("Sound effects", "sfx"))
	v.add_child(_slider_row("Camera speed", "camera"))
	v.add_child(_choice_row("Invert camera", ["Off", "On"], "invert_camera"))
	v.add_child(_choice_row("Always run", ["Off", "On"], "auto_run"))
	v.add_child(_choice_row("Button hints", ["Off", "On"], "hints"))
	var s := ScrollContainer.new()
	s.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	s.add_child(v)
	return _frame("Settings", s, "", "Ⓐ Change   Ⓑ Back")

func _row(title: String) -> HBoxContainer:
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 14)
	var l := SvUi.label(title, 26, Color.WHITE, true)
	l.custom_minimum_size = Vector2(260, 0)
	h.add_child(l)
	return h

func _choice_row(title: String, opts: Array, key: String) -> Control:
	var h := _row(title)
	var cur = Save.settings.get(key, 0)
	var idx := int(cur) if not (cur is bool) else (1 if cur else 0)
	for i in opts.size():
		var b := SvUi.button(String(opts[i]), func():
			Save.settings[key] = (i == 1) if (cur is bool) else i
			Save.save_settings()
			_apply_settings()
			_show(_settings, false), 22, 52)
		b.alignment = HORIZONTAL_ALIGNMENT_CENTER
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		if i == idx:
			b.add_theme_stylebox_override("normal", SvUi.style(SvUi.ORANGE, 14, 0, Color.TRANSPARENT, 18))
			b.add_theme_color_override("font_color", Color.WHITE)
		h.add_child(b)
	return h

func _slider_row(title: String, key: String) -> Control:
	var h := _row(title)
	var s := HSlider.new()
	s.min_value = 0; s.max_value = 100; s.step = 5
	s.value = float(Save.settings.get(key, 80))
	s.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	s.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	s.custom_minimum_size = Vector2(0, 48)
	s.add_theme_stylebox_override("slider", SvUi.style(SvUi.NAVY_3, 8, 0, Color.TRANSPARENT, 4))
	s.add_theme_stylebox_override("grabber_area", SvUi.style(SvUi.ORANGE, 8, 0, Color.TRANSPARENT, 4))
	s.add_theme_stylebox_override("grabber_area_highlight", SvUi.style(SvUi.ORANGE, 8, 0, Color.TRANSPARENT, 4))
	var val := SvUi.label(str(int(s.value)), 24, Color.WHITE)
	val.custom_minimum_size = Vector2(60, 0)
	s.value_changed.connect(func(x):
		Save.settings[key] = int(x)
		val.text = str(int(x))
		Save.save_settings()
		_apply_settings())
	h.add_child(s)
	h.add_child(val)
	return h

func _apply_settings() -> void:
	var mus := AudioServer.get_bus_index("Master")
	AudioServer.set_bus_volume_db(mus, linear_to_db(maxf(0.001, float(Save.settings.get("music", 80)) / 100.0)))

# --- save ---------------------------------------------------------------------------------------------------

func _save() -> Control:
	var v := VBoxContainer.new()
	v.alignment = BoxContainer.ALIGNMENT_CENTER
	v.add_theme_constant_override("separation", 18)
	var card := SvUi.panel(SvUi.CARD, 22, 26)
	var cv := VBoxContainer.new()
	cv.add_child(SvUi.label("Save your adventure?", 32, SvUi.INK, true, HORIZONTAL_ALIGNMENT_CENTER))
	var last := String(Save.data.get("saved_at", ""))
	cv.add_child(SvUi.label("Last saved: " + (last.replace("T", " ") if last != "" else "never"), 22, Color(0.4, 0.42, 0.5), false, HORIZONTAL_ALIGNMENT_CENTER))
	card.add_child(cv)
	v.add_child(card)
	var yes := SvUi.button("Save", func():
		_store_location()
		Save.save_game()
		_msg = "Your progress was saved."
		_show(_saved, false), 28, 66)
	yes.alignment = HORIZONTAL_ALIGNMENT_CENTER
	v.add_child(yes)
	var no := SvUi.button("Don't save", _back, 28, 66)
	no.alignment = HORIZONTAL_ALIGNMENT_CENTER
	v.add_child(no)
	return _frame("Save", v, "", "Ⓐ Choose   Ⓑ Back")

func _saved() -> Control:
	var v := VBoxContainer.new()
	v.alignment = BoxContainer.ALIGNMENT_CENTER
	v.add_child(SvUi.label(_msg, 32, Color.WHITE, true, HORIZONTAL_ALIGNMENT_CENTER))
	var ok := SvUi.button("OK", _back, 28, 66)
	ok.alignment = HORIZONTAL_ALIGNMENT_CENTER
	v.add_child(ok)
	return _frame("Save", v, "", "Ⓐ OK")

func _store_location() -> void:
	if field == null or not ("pos" in field):
		return
	var loc := {"scene": String(field.get_meta("scene_id", "sv_pallet")), "inside": String(field.get("inside")),
		"pos": [field.pos.x, field.pos.y, field.pos.z], "heading": float(field.get("heading")), "kanto_x3": true}
	Save.data["location"] = loc

static func _commas(n: int) -> String:
	var s := str(n)
	var out := ""
	while s.length() > 3:
		out = "," + s.substr(s.length() - 3) + out
		s = s.substr(0, s.length() - 3)
	return s + out
