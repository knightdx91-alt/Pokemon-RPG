class_name ZaMenu
extends CanvasLayer
## The field menu exactly as Legends Z-A lays it out (owner, 1 Dec 2026: "the menus need to be exactly like ... Legends
## Z-A"): Z-A's own main_menu_top_00 layout, buttons, party strip, money and info panel, played by Ui2d from the game's
## files (assets/ui2d/, tools/ui2d.py), driven the way Z-A's own menu code does it (decompile, 2 Dec 2026): the buttons
## Boxes, Satchel, Pokédex (Z-A's other three, Mable's Research / Z-A Royale / Link Play, don't exist here, so their slots
## show the empty plate), the bar − Outfit & Looks (our Trainer Card), L Help & Settings, R Save Progress, B Close.
## Mable's Research panel is hidden; the mission panel shows where you are and your play time.
##
## Z-A is a 1920 x 1080 landscape game: the layout is scaled to fit the screen and centred (portrait = letterboxed).
## Touch first: tap a button, tap a party slot, tap outside / Back to close. Keys / pad: up / down, A / Enter, B / Esc.
## Open with ZaMenu.open(field); the field is paused (_busy) until it closes.

signal closed

const W := 1920.0
const H := 1080.0
## The main menu's buttons as Z-A's code fills them (main menu class, sub_7331a4 / sub_7363fc / sub_736c5c): one slot per
## unlocked entry, each with a kind 1..6 = Boxes, Satchel, Pokédex, Mable's Research, Z-A Royale, Link Play; the label is
## main_menu_01_0<kind>, the icon is the button's own ptn_icon animation at frame kind - 1 (it swaps P_icon_00 / _01 and
## P_deco_00), and an empty slot hides L_menu_button_NN and shows its P_menu_bg_NN plate (sub_7357c0). Our game has the
## first three. [kind, what it opens]
const BUTTONS := [
	[1, "box"],	# Boxes: Z-A's box_top_00 (_box_open)
	[2, "bag"],
	[3, "dex"],
]
const MENU_SLOTS := 6

var field: Node
var stage: Node2D
var _clip: Control
var L: Ui2d
var _dim: ColorRect
var _closing := false
var _sub: SvMenu
var _ctx: ZaContextMenu           # an open pop-up choice menu takes the input

static var _icons := {}

## One of Z-A's menu sounds (assets/sound/za_ui/<event>.ogg, tools/za_ui_sounds.py), on the tree root so it outlives
## the screen that played it.
static func sfx(ev: String) -> void:
	var p := "res://assets/sound/za_ui/%s.ogg" % ev
	if not ResourceLoader.exists(p):
		return
	var tree := Engine.get_main_loop() as SceneTree
	var a := AudioStreamPlayer.new()
	a.stream = load(p)
	a.volume_db = linear_to_db(maxf(0.001, float(Save.settings.get("sfx", 80)) / 100.0))
	tree.root.add_child(a)
	a.finished.connect(a.queue_free)
	a.play()

## `ev` when it has been rendered, else `fallback`.
static func sfx_or(ev: String, fallback: String) -> void:
	sfx(ev if ResourceLoader.exists("res://assets/sound/za_ui/%s.ogg" % ev) else fallback)

## Z-A's Poké Mart (shop/shop_top_00) on its own: the clerk's item list, tap to look, tap again to buy one.
static func open_shop(f: Node, ids: Array, mode := "buy") -> ZaMenu:
	var m := ZaMenu.new()
	m.field = f
	m.shop_ids = ids if mode == "buy" else [0]
	m.shop_mode = mode
	m.layer = 20
	f.add_child(m)
	return m

var shop_ids: Array = []
var list_names: Array = []           # open_list: a plain list on the shop layout (fly-to places ...)
var list_title := ""
var picked := -1

## A list of choices on Z-A's shop list layout (no prices): `await m.closed`, then `m.picked` (-1 = backed out).
static func open_list(f: Node, names: Array, title := "") -> ZaMenu:
	var m := ZaMenu.new()
	m.field = f
	m.list_names = names
	m.list_title = title
	m.layer = 20
	f.add_child(m)
	return m

## Fly to a place on Z-A's map screen: the field's map with a marker on each of `points` ({name, pos}); tap one.
## `await m.closed`, then `m.picked` (index into points, -1 = backed out).
static func open_fly(f: Node, points: Array) -> ZaMenu:
	var m := ZaMenu.new()
	m.field = f
	m.fly_points = points
	m.layer = 20
	f.add_child(m)
	return m

var fly_points: Array = []
var _fly_marks: Array = []          # [Node2D] on the map, one per fly point

static func open(f: Node) -> ZaMenu:
	var m := ZaMenu.new()
	m.field = f
	m.layer = 20
	f.add_child(m)
	return m

var _capture: Texture2D

func _ready() -> void:
	if field and "_busy" in field:
		field._busy = true
	TouchControls.cover(true)            # Fly / Talk / Menu chips never sit on top of a menu
	# Z-A's backdrop pages show a blurred picture of the field behind them (their C_capture pane)
	var img := get_viewport().get_texture().get_image()
	if img and not img.is_empty():
		var w0 := img.get_width()
		var h0 := img.get_height()
		img.resize(maxi(8, w0 / 12), maxi(8, h0 / 12), Image.INTERPOLATE_BILINEAR)
		img.resize(maxi(8, w0 / 3), maxi(8, h0 / 3), Image.INTERPOLATE_CUBIC)
		_capture = ImageTexture.create_from_image(img)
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
	get_viewport().size_changed.connect(_fit)
	_fit()
	if not fly_points.is_empty():
		L.visible = false
		_map_open()
		sfx("PLAY_UI_COMMON_OPEN")
		return
	if not list_names.is_empty():
		shop_ids = range(list_names.size())
	if not shop_ids.is_empty():
		L.visible = false
		_push(_shop_screen())
		return
	_push(_main_screen())
	sfx("PLAY_UI_COMMON_OPEN")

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
		# Scarlet has no icon for this species (Pidgey, Rattata ...): Ultra Moon's (assets/sv_ui/um_icons.png from
		# tools/usum_icons.py, 64 x 32 cells by dex, the figure in the middle 40 x 32), scaled into a 64 px cell
		var um: Texture2D = load("res://assets/sv_ui/um_icons.png")
		if um != null and dex >= 1 and dex <= 807:
			var src := um.get_image().get_region(Rect2i(((dex - 1) % 32) * 64 + 12, ((dex - 1) / 32) * 32, 40, 32))
			src.resize(60, 48, Image.INTERPOLATE_NEAREST)
			var cell := Image.create(64, 64, false, Image.FORMAT_RGBA8)
			cell.blit_rect(src, Rect2i(0, 0, 60, 48), Vector2i(2, 8))
			t = ImageTexture.create_from_image(cell)
		else:
			t = Ui2d.texture("main_menu", "icon_ball_big_00^t")
	_icons[dex] = t
	return t

## The same icon cropped to the Pokémon and enlarged to fill its cell, as Z-A's menu strip shows them (its 130 px icon
## box is filled by the Pokémon, not a small figure in the middle of an empty square).
static func poke_icon_big(dex: int) -> Texture2D:
	var key := 100000 + dex
	if _icons.has(key):
		return _icons[key]
	var t := poke_icon(dex)
	var img := t.get_image()
	if img == null:
		return t
	img = img.duplicate()
	img.convert(Image.FORMAT_RGBA8)
	var r := img.get_used_rect()
	if r.size.x < 4 or r.size.y < 4:
		return t
	var side := maxi(r.size.x, r.size.y)
	var sq := Image.create(side, side, false, Image.FORMAT_RGBA8)
	sq.blit_rect(img, r, Vector2i((side - r.size.x) / 2, side - r.size.y))
	var out := Image.create(128, 128, false, Image.FORMAT_RGBA8)
	var fit := 112
	sq.resize(fit, fit, Image.INTERPOLATE_NEAREST if side <= 32 else Image.INTERPOLATE_BILINEAR)
	out.blit_rect(sq, Rect2i(0, 0, fit, fit), Vector2i((128 - fit) / 2, 128 - fit - 4))
	var nt: Texture2D = ImageTexture.create_from_image(out)
	_icons[key] = nt
	return nt

## Put a Pokémon icon into a Z-A icon pane as a plain picture (no portrait mask, no texture zoom, full colour).
static func set_icon(p: Ui2dPane, t: Texture2D) -> void:
	if p == null:
		return
	p.tex = t
	p.tex_lock = true
	p.black = Color(0, 0, 0, 0)
	p.white = Color.WHITE
	p.tex_srt = [0.0, 0.0, 0.0, 1.0, 1.0]
	p.tex2_mode = 0
	var sm = p.get("_shader_mat")
	if sm:
		sm.set_shader_parameter("tex2_mode", 0)
	p.apply_material()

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
	for i in MENU_SLOTS:
		var used := i < BUTTONS.size()
		var bp := L.pane("L_menu_button_%02d" % i)
		if bp:
			bp.force_hidden = not used
			bp.apply()
		var plate := L.pane("P_menu_bg_%02d" % i)
		if plate:
			plate.force_hidden = used
			plate.force_shown = not used
			plate.apply()
		if not used:
			continue
		var b := _button(i)
		if b == null:
			continue
		var kind := int(BUTTONS[i][0])
		var label := Ui2d.msg("main_menu.mstxt:main_menu_01_%02d" % kind)
		for t in ["T_00", "T_01"]:
			var tp := b.pane(t)
			if tp:
				tp.text = label
		b.play("ptn_icon", false, float(kind - 1), true)
		b.play("active", false, -1.0, true)
		b.play("unselect", false, -1.0, true)
	# which panel has the focus: the menu list (MENU title lit, party title dimmed) or the party row (ptn_pokelist)
	L.play("ptn_pokelist" if _pl_mode else "ptn_menu", false, 0.0, true)
	# money
	var money := L.pane("T_money_00")
	if money:
		money.text = "\ue300" + commas(int(Save.data.get("money", 0)))
	# Mable's Research -> hidden; the mission panel says where you are
	for n in ["N_mresearch_00", "N_flavor_01", "N_flavor_02", "N_flavor_03", "A_opguide_01"]:
		var p := L.pane(n)
		if p:
			p.hide_pane()
	var loc := String((Save.data.get("location", {}) as Dictionary).get("name", "Pallet Town"))
	_set_text("T_quest_name_00", loc)
	_set_text("T_quest_00", "Play time   %s\nPokédex   %d caught\nBadges   %d" % [Save.play_time(),
		(Save.data.get("caught", []) as Array).size(), (Save.data.get("badges", []) as Array).size()])
	_fill_party()
	if _pl_mode and _screens.size() == 1:
		var party: Array = Save.data.get("party", [])
		if party.is_empty():
			_main_to_menu()
		else:
			_main_to_party(mini(int(_top().get("sel", 0)), party.size() - 1), true)

func _set_text(pane_name: String, t: String) -> void:
	var p := L.pane(pane_name)
	if p:
		p.text = t

func _fill_party() -> void:
	var list := L.part("L_temochi_00")
	if list == null:
		return
	var party: Array = Save.data.get("party", [])
	# no Pokémon yet (the start of the game): Z-A shows no party strip and no party title at all
	for n in ["L_temochi_00", "N_poketitle_00", "N_sec_team_00"]:
		var hp := L.pane(n)
		if hp:
			hp.force_hidden = party.is_empty()
			hp.apply()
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
			ic.tex = poke_icon_big(int(p.dex))
		var lv := b.pane("T_lv_num_00")
		if lv:
			lv.text = "Lv.%d" % int(p.level)      # as the layout's own "Lv.123": "Lv. 100" ran past its 126 px box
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
		# a held item: the button's own item_on with the item's icon (N_item_00 / P_icon_item_00)
		if int(p.get("item", 0)) > 0:
			b.play("item_on", false, -1.0, true)
			var ii := b.pane("P_icon_item_00")
			if ii:
				ii.tex = item_icon(int(Save.item(int(p.item)).get("icon", -1)))
				ii.tex_lock = true
				ii.apply()
		else:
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


# --- the screen stack ---------------------------------------------------------------------------------------
# Each screen: {L: Ui2d, rows: [{ui: Ui2d (the button part), hit: Ui2dPane (its box)}], sel, tap: Callable(i),
# lr: Callable(i, dir) (left / right on a row), touch: Callable(pos) -> bool (extra hit tests), back: Callable}

var _screens: Array = []

func _top() -> Dictionary:
	return _screens.back() if not _screens.is_empty() else {}

func _push(sc: Dictionary) -> void:
	if not _screens.is_empty():
		var under: Ui2d = _top().L
		under.visible = false
		if _top().has("bg_node"):
			(_top().bg_node as Node2D).visible = false
	_screens.append(sc)
	var nl: Ui2d = sc.L
	if sc.get("bg", false):
		# Z-A draws its shared backdrop (common_bg) behind full-screen pages such as Settings
		var bg := Ui2d.make("common_bg", "common_bg_00")
		var cap := bg.pane("P_00")
		if cap and _capture:
			cap.tex = _capture
			cap.apply()
		stage.add_child(bg)
		bg.play("in")
		sc["bg_node"] = bg
	if nl.get_parent() == null:
		stage.add_child(nl)
	else:
		stage.move_child(nl, -1)
	nl.visible = true
	nl.play("in")
	nl.play_keep()
	for r in sc.rows:
		var u: Ui2d = r.ui
		u.play("active", false, -1.0, true)
		u.play("unselect", false, -1.0, true)
	var cur := nl.part("L_cursor_00")
	if cur and not (sc.rows as Array).is_empty() and not sc.get("no_cursor", false):
		var cp := nl.pane("L_cursor_00")
		cp.force_hidden = false
		cp.force_shown = true
		cp.apply()
		cur.play("active", false, -1.0, true)
		cur.play("normal", false, -1.0, true)
		cur.play("keep", true)
	_focus(int(sc.get("sel", 0)), true)
	_apply_bar(sc)

func _pop() -> void:
	if _screens.size() == 1 and _pl_mode:
		sfx("PLAY_UI_COMMON_CANCEL")
		_main_to_menu()
		return
	if _screens.size() <= 1:
		close()
		return
	if _top().has("back"):
		(_top().back as Callable).call()
		return
	sfx("PLAY_UI_COMMON_CANCEL")
	var sc: Dictionary = _screens.pop_back()
	if sc.has("mons") or sc.has("dex"):
		_mv_key = ""
		_mv_sprite = null
		_radar = null
	var old: Ui2d = sc.L
	old.play("out")
	get_tree().create_timer(0.2).timeout.connect(old.queue_free)
	if sc.has("bg_node"):
		get_tree().create_timer(0.2).timeout.connect((sc.bg_node as Node).queue_free)
	if sc.has("extra"):
		(sc.extra as Node).queue_free()
	var t: Ui2d = _top().L
	t.visible = true
	t.play("in")
	_refresh_main()
	_apply_bar(_top())

func _focus(i: int, first := false, quiet := false) -> void:
	var sc := _top()
	if sc.is_empty() or (sc.rows as Array).is_empty():
		return
	var n: int = (sc.rows as Array).size()
	var old := int(sc.get("sel", 0))
	var sel := clampi(i, 0, n - 1)
	sc["sel"] = sel
	if not first and old != sel:
		(sc.rows[old].ui as Ui2d).play("unselect")
		if not quiet:
			sfx(String(sc.get("sel_sfx", "PLAY_UI_COMMON_SELECT")))
	(sc.rows[sel].ui as Ui2d).play("select")
	(sc.rows[sel].ui as Ui2d).play_keep()
	_place_cursor.call_deferred()
	if sc.has("on_focus"):
		(sc.on_focus as Callable).call(sel)

## Z-A's cursor sits on the focused button's N_cursor anchor.
func _place_cursor() -> void:
	var sc := _top()
	if sc.is_empty() or (sc.rows as Array).is_empty():
		return
	var L2: Ui2d = sc.L
	var cp := L2.pane(String(sc.get("cursor", "L_cursor_00")))
	var b: Ui2d = sc.rows[int(sc.get("sel", 0))].ui
	var anchor: Ui2dPane = b.pane("N_cursor") if b else null
	if cp == null or anchor == null or not cp.visible:
		return
	cp.pin_to(anchor.global_position)

func _activate(i: int) -> void:
	var sc := _top()
	if _closing or sc.is_empty():
		return
	# the press: the button's key_select and the cursor's select, then the action (Z-A's decide)
	var b: Ui2d = sc.rows[i].ui if i < (sc.rows as Array).size() else null
	if b and b != sc.L:
		b.play("key_select")
	if not sc.get("no_decide", false):
		sfx("PLAY_UI_COMMON_DECIDE")
	var cur := (sc.L as Ui2d).part("L_cursor_00")
	if cur:
		cur.play("select")
	await get_tree().create_timer(4.0 / 60.0).timeout
	if _screens.is_empty() or _top() != sc:
		return
	(sc.tap as Callable).call(i)

func close() -> void:
	if _closing:
		return
	_closing = true
	sfx("PLAY_UI_COMMON_CLOSE")
	var t := _top()
	if not t.is_empty():
		(t.L as Ui2d).play("out")
	await get_tree().create_timer(0.25).timeout
	if field and "_busy" in field:
		field._busy = false
	closed.emit()
	queue_free()

func _exit_tree() -> void:
	TouchControls.cover(false)

func _input(e: InputEvent) -> void:
	if UpdateUI.open:
		return                         # the update pop-up keeps its own taps
	if e is InputEventMouseButton and e.device == InputEvent.DEVICE_ID_EMULATION:
		return                         # Android's mouse copy of a touch: the touch already counted
	if not visible or _closing or _sub != null or _ctx != null or _modal or _screens.is_empty():
		return
	var g0 := _top()
	if g0.has("grab") and bool((g0.grab as Callable).call(e)):
		get_viewport().set_input_as_handled()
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
	var sc := _top()
	if sc.has("drag"):
		if e is InputEventScreenDrag:
			(sc.drag as Callable).call((e as InputEventScreenDrag).relative)
			return
		if e is InputEventMouseMotion and ((e as InputEventMouseMotion).button_mask & MOUSE_BUTTON_MASK_LEFT):
			(sc.drag as Callable).call((e as InputEventMouseMotion).relative)
			return
	var n: int = (sc.rows as Array).size()
	var sel := int(sc.get("sel", 0))
	if e is InputEventKey and (e as InputEventKey).echo:
		return                             # held keys repeat through _process (the UI kit's own repeat), not the OS
	if sc.has("plus") and ((e is InputEventKey and e.pressed and ((e as InputEventKey).keycode == KEY_PLUS or (e as InputEventKey).keycode == KEY_EQUAL)) or
			(e is InputEventJoypadButton and e.pressed and (e as InputEventJoypadButton).button_index == JOY_BUTTON_START)):
		get_viewport().set_input_as_handled()
		(sc.plus as Callable).call()
		return
	if sc.has("minus") and ((e is InputEventKey and e.pressed and (e as InputEventKey).keycode == KEY_MINUS) or
			(e is InputEventJoypadButton and e.pressed and (e as InputEventJoypadButton).button_index == JOY_BUTTON_BACK)):
		get_viewport().set_input_as_handled()
		(sc.minus as Callable).call()
		return
	if sc.has("box") and _box_held >= 0 and e.is_action_pressed("ui_cancel"):
		get_viewport().set_input_as_handled()
		_box_back()
		return
	if _hswap_from >= 0 and e.is_action_pressed("ui_cancel"):
		get_viewport().set_input_as_handled()
		_hswap_end(-1)
		return
	if _pl_mode and _screens.size() == 1 and e.pressed and not (e is InputEventKey and (e as InputEventKey).echo):
		var k := -1
		if (e is InputEventKey and (e as InputEventKey).keycode == KEY_Y) or (e is InputEventJoypadButton and (e as InputEventJoypadButton).button_index == JOY_BUTTON_Y):
			k = 2
		elif (e is InputEventKey and (e as InputEventKey).keycode == KEY_X) or (e is InputEventJoypadButton and (e as InputEventJoypadButton).button_index == JOY_BUTTON_X):
			k = 1
		elif e is InputEventJoypadButton and (e as InputEventJoypadButton).button_index == JOY_BUTTON_RIGHT_STICK:
			k = 0
		if k >= 0:
			get_viewport().set_input_as_handled()
			for g in sc.get("guides", []):
				if g.get("pl", false) and g.hit == L.pane("L_opguide_%02d" % k):
					(g.cb as Callable).call()
			return
	if _swap_from >= 0 and e.is_action_pressed("ui_cancel"):
		get_viewport().set_input_as_handled()
		_swap_end(-1)
		return
	if e.is_action_pressed("ui_cancel") or (e is InputEventKey and e.pressed and not e.echo and (e as InputEventKey).keycode == KEY_X):
		get_viewport().set_input_as_handled()
		_pop()
	elif e.is_action_pressed("ui_down") or e.is_action_pressed("ui_up") or e.is_action_pressed("ui_left") or e.is_action_pressed("ui_right"):
		get_viewport().set_input_as_handled()
		var d := Vector2i(int(e.is_action_pressed("ui_right")) - int(e.is_action_pressed("ui_left")),
			int(e.is_action_pressed("ui_down")) - int(e.is_action_pressed("ui_up")))
		_held_dir = d
		_held_t = 0.0
		_nav(d, false)
	elif n > 0 and e.is_action_pressed("ui_accept"):
		get_viewport().set_input_as_handled()
		_activate(sel)

# --- the UI kit's cursor movement (ZaUiGrid; Z-A's UikitGridPanel) ------------------------------------------------
# A screen may set "cols" (default 1 = a vertical list), "loop" [horizontal, vertical] (ZaUiGrid.STOP / WRAP / CARRY;
# default [STOP, WRAP]), "usable" (index -> bool) and keeps "scroll" (list paging) and "lr" (left / right on a one-column
# list) as before. Sounds: move = the screen's sel_sfx (PLAY_UI_COMMON_SELECT), a wrap adds PLAY_UI_COMMON_CURSOR_RETURN,
# a blocked move with somewhere to go the other way plays PLAY_UI_COMMON_SELECT_END, and a held repeat that would wrap
# stops at the edge and plays PLAY_UI_COMMON_CURSOR_PAUSE once.
# Repeat timing = Z-A's own key repeater (built into each pad device): the first repeat 1/3 s after the press, then one
# every 0.1 s, counted in real seconds (not frames).
const REPEAT_DELAY := 0.3333
const REPEAT_EVERY := 0.10
var _held_dir := Vector2i.ZERO
var _held_t := 0.0
var _paused := false

func _process(dt: float) -> void:
	if _held_dir == Vector2i.ZERO:
		return
	var still := Vector2i(int(Input.is_action_pressed("ui_right")) - int(Input.is_action_pressed("ui_left")),
		int(Input.is_action_pressed("ui_down")) - int(Input.is_action_pressed("ui_up")))
	if still != _held_dir or _closing or _screens.is_empty() or _sub != null or _ctx != null:
		_held_dir = Vector2i.ZERO
		_paused = false
		return
	var before := _held_t
	_held_t += dt
	if _held_t < REPEAT_DELAY:
		return
	var k0 := floori((before - REPEAT_DELAY) / REPEAT_EVERY) if before >= REPEAT_DELAY else -1
	var k1 := floori((_held_t - REPEAT_DELAY) / REPEAT_EVERY)
	if k1 > k0:
		_nav(_held_dir, true)

func _nav(d: Vector2i, repeat: bool) -> void:
	var sc := _top()
	if sc.is_empty():
		return
	var n: int = (sc.rows as Array).size()
	var sel := int(sc.get("sel", 0))
	var cols: int = maxi(1, int(sc.get("cols", 1)))
	if cols == 1 and d.x != 0:
		if sc.has("lr"):
			(sc.lr as Callable).call(sel, d.x)
		elif sc.has("edge"):
			(sc.edge as Callable).call(sel, d)
		return
	if n <= 0:
		return
	if sc.has("scroll") and d.y != 0 and bool((sc.scroll as Callable).call(sel, d.y)):
		_paused = false
		sfx(String(sc.get("sel_sfx", "PLAY_UI_COMMON_SELECT")))   # the list moved under the cursor: still a cursor move
		return
	var rows: int = ceili(float(n) / float(cols))
	var loop: Array = sc.get("loop", [ZaUiGrid.STOP, ZaUiGrid.WRAP])
	var usable: Callable = sc.get("usable", func(i: int) -> bool: return i < n and (sc.rows[i] as Dictionary).get("hit") != null)
	var r := ZaUiGrid.move(sel, d, cols, rows, int(loop[0]), int(loop[1]), usable)
	if repeat and bool(r.moved) and bool(r.wrapped):
		# a held key doesn't wrap: the cursor waits at the edge (one pause sound until it moves again)
		if not _paused:
			sfx("PLAY_UI_COMMON_CURSOR_PAUSE")
			_paused = true
		return
	_paused = false
	if not bool(r.moved):
		# the panel's edge hand-off (Z-A's grid callback at +0x260): another panel / page may take the cursor
		if sc.has("edge") and bool((sc.edge as Callable).call(sel, d)):
			return
		if not repeat and bool(ZaUiGrid.move(sel, -d, cols, rows, int(loop[0]), int(loop[1]), usable).moved):
			sfx("PLAY_UI_COMMON_SELECT_END")
		return
	_focus(int(r.sel), false, true)
	sfx(String(sc.get("sel_sfx", "PLAY_UI_COMMON_SELECT")))
	if bool(r.wrapped):
		sfx("PLAY_UI_COMMON_CURSOR_RETURN")

func _tap(pos: Vector2) -> void:
	var sc := _top()
	for g in sc.get("guides", []):
		var gh: Ui2dPane = g.hit
		if gh and gh.visible and gh.global_rect().has_point(pos):
			(g.cb as Callable).call()
			return
	if sc.has("touch") and bool((sc.touch as Callable).call(pos)):
		return
	var rows: Array = sc.rows
	for i in rows.size():
		var h: Ui2dPane = rows[i].hit
		if h and h.global_rect().has_point(pos):
			_focus(i)
			_activate(i)
			return
	# a tap away from everything goes back (closes the menu from the top screen)
	var r := Rect2()
	for i in rows.size():
		var h: Ui2dPane = rows[i].hit
		if h:
			r = h.global_rect() if r.size == Vector2.ZERO else r.merge(h.global_rect())
	if not r.grow(40).has_point(pos):
		_pop()

## Z-A's button-guide bar: [part name, button animation ("button_b", "button_plus" ...), label, callback]; the guides
## sit where the layout puts them and a tap on one does what its button does.
func _guides(sc: Dictionary, holder: String, items: Array) -> void:
	var u: Ui2d = sc.L
	var h := u.pane(holder)
	if h:
		h.force_hidden = false
		h.force_shown = true
		h.apply()
	var gs: Array = []
	for it in items:
		var g := u.part(String(it[0]))
		var gp := u.pane(String(it[0]))
		if g == null or gp == null:
			continue
		gp.force_hidden = false
		gp.force_shown = true
		gp.apply()
		g.play(String(it[1]), false, -1.0, true)
		g.play("active", false, -1.0, true)
		var t := g.pane("T_option_00")
		if t:
			t.text = String(it[2])
		var mark := g.pane("P_option_ds_00")
		if mark:
			mark.force_hidden = not pad_marks()
			mark.apply()
		gs.append({"hit": gp, "cb": it[3]})
	sc["guides"] = gs

## Z-A's shared header and button-guide bar (opguide/cmn_opguide_00), drawn over every menu page as the game does:
## sc["bar"] = {"title": ptn_title frame (4 ITEMS, 7 SUMMARY ...; -1 = none), "money": bool,
##              "items": [[button animation, label, callback], ...] listed left to right, packed to the right edge}.
var _op: Ui2d
const BAR_SLOTS := 5

func _apply_bar(sc: Dictionary) -> void:
	if _op == null:
		_op = Ui2d.make("opguide", "cmn_opguide_00")
		stage.add_child(_op)
		_op.play("f_in")
		_op.play("in_guide")
	stage.move_child(_op, -1)
	var bar: Dictionary = sc.get("bar", {})
	_op.visible = not bar.is_empty()
	sc["guides"] = (sc.get("guides", []) as Array).filter(func(g): return not g.get("bar", false))
	if bar.is_empty():
		return
	# header: the title picture and the money
	var title := int(bar.get("title", -1))
	var tp := _op.pane("N_title_pos_00")
	for n in ["N_title_pos_00", "N_title_02"]:
		var p := _op.pane(n)
		if p:
			p.force_shown = title >= 0
			p.force_hidden = title < 0
			p.apply()
	if title >= 0 and tp:
		_op.play("ptn_title", false, float(title), true)
		_op.play("in_title")
	var m := _op.pane("N_money_00")
	if m:
		m.force_shown = bool(bar.get("money", false))
		m.force_hidden = not m.force_shown
		m.apply()
		var mt := _op.pane("T_money_00")
		if mt:
			mt.text = "\ue300" + commas(int(Save.data.get("money", 0)))
	# the guides, right-aligned; the rightmost slot keeps the layout's place
	var items: Array = bar.get("items", [])
	var x := 0.0
	var first := true
	var gs: Array = sc.get("guides", [])
	for k in BAR_SLOTS:
		var slot := BAR_SLOTS - 1 - k            # 4, 3, 2 ... from the right
		var idx := items.size() - 1 - k          # the matching item from the right
		var gp := _op.pane("L_parts_%02d" % slot)
		var g := _op.part("L_parts_%02d" % slot)
		if gp == null or g == null:
			continue
		gp.force_hidden = idx < 0
		gp.force_shown = idx >= 0
		if idx < 0:
			gp.apply()
			continue
		var it: Array = items[idx]
		g.play(String(it[0]), false, -1.0, true)
		g.play("active", false, -1.0, true)
		var t := g.pane("T_option_00")
		if t:
			t.text = String(it[1])
		# a phone has no B / L / R buttons: just the words (the button marks come back with a controller)
		var mark := g.pane("P_option_ds_00")
		if mark:
			mark.force_hidden = not pad_marks()
			mark.apply()
		var tw := t.text_width() if t else 120.0
		if first:
			x = gp.p_pos.x
			first = false
		else:
			x -= tw + (BAR_GAP if pad_marks() else BAR_GAP_WORDS)
		gp.p_pos.x = x
		gp.apply()
		gs.append({"hit": gp, "cb": it[2], "bar": true})
	sc["guides"] = gs

## Space between two guides: the button icon, its gap to the label and the space before the next one.
const BAR_GAP := 76.0
const BAR_GAP_WORDS := 44.0

## Button marks (Ⓑ, Ⓛ, ...) only when a controller is connected; on touch the guides are words you tap.
static func pad_marks() -> bool:
	return not Input.get_connected_joypads().is_empty()

## A row made from a button part of `u` named `part` (its box is the part pane's).
static func row_of(u: Ui2d, part: String) -> Dictionary:
	return {"ui": u.part(part), "hit": u.pane(part)}

# --- main menu ----------------------------------------------------------------------------------------------

func _main_screen() -> Dictionary:
	var rows: Array = []
	for i in BUTTONS.size():
		rows.append(row_of(L, "L_menu_button_%02d" % i))
	# Z-A's bar here: − Outfit & Looks, L Help & Settings, R Save Progress, B Close (main_menu_02_10 / 02_04 / 02_05 / 02_01)
	var sc := {"L": L, "rows": rows, "sel": 0, "tap": _main_tap, "touch": _main_touch, "edge": _main_edge}
	sc["bar"] = {"items": [["button_minus", "Outfit & Looks", _card_open], ["button_l", "Help & Settings", func(): _push(_help_screen())],
		["button_r", "Save Progress", _quick_save], ["button_b", "Close", close]]}
	return sc

func _quick_save() -> void:
	_store_location()
	Save.save_game()
	sfx("PLAY_UI_COMMON_REPORT")
	_set_text("T_quest_00", "Your progress was saved.")
	get_tree().create_timer(1.6).timeout.connect(func():
		if is_instance_valid(L) and _screens.size() == 1:
			_fill())

func _refresh_main() -> void:
	if _screens.size() == 1:
		_fill()

# --- the main menu's two panels (Z-A's MainMenu::SwitchMenuPokelistPattern) ------------------------------------------------
# The cursor moves between the menu list and the party row: Right off the list goes to the party (the layout's "ptn_pokelist":
# party title lit, menu list dimmed, the Pokémon panel N_poke_info_00 in place of the place / play-time panel), Left off the
# first Pokémon or B comes back ("ptn_menu"). A on a Pokémon opens the party pop-up.
var _pl_mode := false
var _menu_sel := 0

func _main_edge(sel: int, d: Vector2i) -> bool:
	if not _pl_mode and d.x > 0 and not (Save.data.get("party", []) as Array).is_empty():
		_menu_sel = sel
		_main_to_party(0)
		sfx("PLAY_UI_COMMON_SELECT")
		return true
	if _pl_mode and d.x < 0 and sel == 0:
		_main_to_menu()
		sfx("PLAY_UI_COMMON_SELECT")
		return true
	return false

func _main_to_party(i: int, quiet := false) -> void:
	var sc := _top()
	var list := L.part("L_temochi_00")
	var party: Array = Save.data.get("party", [])
	if list == null or party.is_empty():
		return
	if not _pl_mode:
		(sc.rows[int(sc.get("sel", 0))].ui as Ui2d).play("unselect")
	_pl_mode = true
	var rows: Array = []
	for k in party.size():
		rows.append(row_of(list, "L_temochi_btn_%02d" % k))
	sc["rows"] = rows
	sc["cols"] = rows.size()
	sc["loop"] = [ZaUiGrid.STOP, ZaUiGrid.STOP]
	sc["sel"] = clampi(i, 0, rows.size() - 1)
	sc["tap"] = func(k: int):
		if _hswap_from >= 0:
			_hswap_end(k)
		elif _swap_from >= 0:
			_swap_end(k)
		else:
			_party_menu(k, list.pane("L_temochi_btn_%02d" % k))
	sc["on_focus"] = _poke_info
	L.play("ptn_pokelist", false, 0.0, true)
	for k in rows.size():
		if k != int(sc.sel):
			(rows[k].ui as Ui2d).play("unselect", false, -1.0, true)
	_focus(int(sc.sel), true, quiet)

func _main_to_menu() -> void:
	var sc := _top()
	if _pl_mode and int(sc.get("sel", 0)) < (sc.rows as Array).size():
		(sc.rows[int(sc.sel)].ui as Ui2d).play("unselect")
	_pl_mode = false
	_hswap_from = -1
	if _swap_from >= 0:
		_swap_end(-1)
	sc["guides"] = (sc.get("guides", []) as Array).filter(func(g): return not g.get("pl", false))
	var rows: Array = []
	for k in BUTTONS.size():
		rows.append(row_of(L, "L_menu_button_%02d" % k))
	sc["rows"] = rows
	sc.erase("cols")
	sc.erase("loop")
	sc.erase("on_focus")
	sc["tap"] = _main_tap
	sc["sel"] = clampi(_menu_sel, 0, rows.size() - 1)
	L.play("ptn_menu", false, 0.0, true)
	_focus(int(sc.sel), true)

## The party panel's guide (A_opguide_00, Z-A's MainMenu::SetupOptionGuides / MenuWindow::SetOpGuide): entry 0 "Auto Heal"
## (main_menu_02_08, input CAMERA_ANGLE), entry 1 "Swap" (02_03, UI_SP_2), entry 2 "Swap Held Items" (02_09, UI_SP_1). Swap shows
## while the party has the focus, Swap Held Items when the chosen Pokémon holds something; Auto Heal's own condition sits deep in
## the save code, ours = someone is hurt and the bag has a healing item. Button marks (only with a controller): SP_1 = Y,
## SP_2 = X, CAMERA_ANGLE = right stick press: our reading of the inputs' names, not traced to the binding table.
const PL_GUIDES := [["main_menu_02_08", "stick_r_push"], ["main_menu_02_03", "button_x"], ["main_menu_02_09", "button_y"]]
var _hswap_from := -1

func _pl_guides(i: int) -> void:
	var sc := _top()
	var party: Array = Save.data.get("party", [])
	var show := [_can_auto_heal(), _swap_from < 0 and _hswap_from < 0 and party.size() > 1,
		_hswap_from < 0 and i < party.size() and int((party[i] as Dictionary).get("item", 0)) > 0]
	var ag := L.pane("A_opguide_00")
	if ag:
		ag.force_hidden = not show.has(true)
		ag.force_shown = show.has(true)
		ag.apply()
	var gs: Array = (sc.get("guides", []) as Array).filter(func(g): return not g.get("pl", false))
	var cbs := [_auto_heal, func(): _swap_begin(int(_top().sel)), func(): _hswap_begin(int(_top().sel))]
	for k in 3:
		var gp := L.pane("L_opguide_%02d" % k)
		var g := L.part("L_opguide_%02d" % k)
		if gp == null or g == null:
			continue
		gp.force_hidden = not bool(show[k])
		gp.force_shown = bool(show[k])
		gp.apply()
		g.play(String(PL_GUIDES[k][1]), false, -1.0, true)
		g.play("active", false, -1.0, true)
		var t := g.pane("T_option_00")
		if t:
			t.text = Ui2d.msg("main_menu.mstxt:" + String(PL_GUIDES[k][0]))
		var mark := g.pane("P_option_ds_00")
		if mark:
			mark.force_hidden = not pad_marks()
			mark.apply()
		if bool(show[k]):
			gs.append({"hit": gp, "cb": cbs[k], "pl": true})
	sc["guides"] = gs

func _can_auto_heal() -> bool:
	for p in Save.data.get("party", []):
		if int(p.hp) > 0 and int(p.hp) < int(Save.stats(p).hp) and _best_potion(p) > 0:
			return true
	return false

## Auto Heal: each hurt Pokémon (fainted ones need a Revive, which this doesn't use) takes the bag's best-fitting healing items
## until it is full or they run out.
func _auto_heal() -> void:
	var any := false
	for p in Save.data.get("party", []):
		var guard := 0
		while int(p.hp) > 0 and int(p.hp) < int(Save.stats(p).hp) and guard < 50:
			var id := _best_potion(p)
			if id <= 0:
				break
			p.hp = mini(int(Save.stats(p).hp), int(p.hp) + int(Save.item(id).get("heal", 0)))
			Save.add_item(id, -1)
			any = true
			guard += 1
	if any:
		sfx("PLAY_UI_COMMON_RECOVERY")
		_fill()
	else:
		sfx("PLAY_UI_COMMON_BEEP")

## Swap Held Items: the chosen Pokémon's item lifts (button "item_lift"), the next slot picked trades items with it
## ("item_release"); the same slot or B puts it back.
func _hswap_begin(i: int) -> void:
	_hswap_from = i
	var list := L.part("L_temochi_00")
	if list and list.part("L_temochi_btn_%02d" % i):
		list.part("L_temochi_btn_%02d" % i).play("item_lift")
	sfx("PLAY_UI_COMMON_CATCH")
	_pl_guides(i)

func _hswap_end(j: int) -> void:
	var i := _hswap_from
	_hswap_from = -1
	var party: Array = Save.data.get("party", [])
	var list := L.part("L_temochi_00")
	if j >= 0 and j != i and j < party.size():
		var a = (party[i] as Dictionary).get("item", 0)
		var b = (party[j] as Dictionary).get("item", 0)
		for pr in [[i, b], [j, a]]:
			if int(pr[1]) > 0:
				party[pr[0]]["item"] = int(pr[1])
			else:
				(party[pr[0]] as Dictionary).erase("item")
	if list:
		for k in [i, j]:
			if k >= 0 and list.part("L_temochi_btn_%02d" % k):
				list.part("L_temochi_btn_%02d" % k).play("item_release")
	sfx("PLAY_UI_COMMON_RELEASE")
	_fill()

## The party panel's Pokémon details (N_poke_info_00): name, types, level, gender, HP, held item, moves.
func _poke_info(i: int) -> void:
	var party: Array = Save.data.get("party", [])
	if i < 0 or i >= party.size():
		return
	var p: Dictionary = party[i]
	var s := Save.sp(int(p.dex))
	var st := Save.stats(p)
	var win := L.part("L_window_00")
	if win:
		win.play("ptn_tail", false, float(i), true)      # the panel's pointer under the chosen slot (frame = slot)
	_pl_guides(i)
	_set_text("T_poke_name_00", Save.display_name(p))
	_set_text("T_poke_lv_00", "Lv. %d" % int(p.level))
	_set_text("T_hp_num_00", "%d/%d" % [int(p.hp), int(st.hp)])
	# the type labels: Z-A's own pictures (grptxt_icon_type_text_NN, dummy_icon pack) in cmn_type_text_00
	var types: Array = s.get("types", [])
	for k in 2:
		var tp := L.part("L_type_txt_%02d" % k)
		var tpp := L.pane("L_type_txt_%02d" % k)
		if tp and tpp:
			tpp.force_hidden = k >= types.size()
			tpp.force_shown = k < types.size()
			tpp.apply()
			var pic := tp.pane("P_type_text_00")
			if pic and k < types.size():
				set_icon(pic, type_text_tex(String(types[k])))
	# the status label (cmn_sick_text_00): fainted, or the condition the Pokémon carries
	var sick := L.part("L_sick_text_00")
	var sickp := L.pane("L_sick_text_00")
	var stc := "faint" if int(p.hp) <= 0 else String(p.get("status", ""))
	var stt := sick_text_tex(stc)
	if sick and sickp:
		sickp.force_hidden = stt == null
		sickp.force_shown = stt != null
		sickp.apply()
		if stt and sick.pane("P_sick_text_00"):
			set_icon(sick.pane("P_sick_text_00"), stt)
	var g := L.part("L_seibetsu_00")
	var gp := L.pane("L_seibetsu_00")
	if g and gp:
		var gender := String(p.get("gender", "none"))
		gp.force_hidden = gender == "none"
		gp.apply()
		g.play("ptn_seibetsu", false, 0.0 if gender == "male" else 1.0, true)
	for n in ["P_rare_00", "P_bspoke_00", "N_skill_00"]:
		var hp := L.pane(n)
		if hp:
			hp.force_hidden = n != "P_rare_00" or not bool(p.get("shiny", false))
			hp.apply()
	var gauge := L.part("L_gauge_hp_00")
	if gauge:
		_set_gauge(gauge, float(p.hp) / maxf(1.0, float(st.hp)), true)
		var bubble := gauge.pane("A_hp_num_00")
		if bubble:
			bubble.hide_pane()
	var item := int(p.get("item", 0))
	_set_text("T_item_name_00", String(Save.item(item).get("name", "")) if item > 0 else "None")
	var ii := L.pane("P_icon_item_00")
	if ii:
		ii.force_hidden = item <= 0
		if item > 0:
			ii.tex = item_icon(int(Save.item(item).get("icon", -1)))
			ii.tex_lock = true
		ii.apply()
	var mv: Array = p.get("moves", [])
	for k in 4:
		var sk := L.part("L_skill_%02d" % k)
		if sk == null:
			continue
		var t := sk.pane("T_00")
		if k < mv.size():
			var m: Dictionary = Save.moves.get(str(int(mv[k].id)), {})
			sk.play("empty_not", false, -1.0, true)
			sk.play("switch_type", false, float(TYPE_INDEX.get(String(m.get("type", "Normal")), 0)), true)
			sk.play("plus_off", false, -1.0, true)
			if t:
				t.text = String(m.get("name", ""))
		else:
			sk.play("empty", false, -1.0, true)

func _main_touch(pos: Vector2) -> bool:
	if _pl_mode:
		# a tap on a menu button while the party has the focus: back to the list and press it
		for k in BUTTONS.size():
			var bp := L.pane("L_menu_button_%02d" % k)
			if bp and bp.global_rect().has_point(pos):
				_menu_sel = k
				_main_to_menu()
				_activate(k)
				return true
	var list := L.part("L_temochi_00")
	if list == null:
		return false
	var party: Array = Save.data.get("party", [])
	for i in party.size():
		var pane := list.pane("L_temochi_btn_%02d" % i)
		if pane and pane.global_rect().has_point(pos):
			if _hswap_from >= 0:
				_hswap_end(i)
			elif _swap_from >= 0:
				_swap_end(i)
			else:
				_party_menu(i, pane)
			return true
	return false

# --- Boxes (Z-A's box/box_top_00) ---------------------------------------------------------------------------------------
# The party row (L_i_tmc_00..05) over the box (L_icon_box_00..29, 6 x 5; the layout's other 60 icons are the neighbouring
# boxes for the slide animation and the "catch" layer, hidden here), Z-A's status panel for the Pokémon under the cursor,
# the common cursor on each button's N_cursor. A / tap picks a Pokémon up (base + button "lift", PLAY_UI_COMMON_CATCH_POKE),
# A / tap on another slot puts it down, swapping with whatever is there (both "release", PLAY_UI_COMMON_RELEASE); the party
# must keep one Pokémon that can battle (else PLAY_UI_COMMON_BEEP). The left / right edges of the box turn to the
# neighbouring box (the grid's edge hand-off; switch_box_l / _r, PLAY_UI_PAGE_SCROLL). Save.data.box is one flat list,
# box b slot s = index b * 30 + s, null = empty.
const BOX_SLOTS := 30
const BOX_COUNT := 8
const NATURES := ["Hardy", "Lonely", "Brave", "Adamant", "Naughty", "Bold", "Docile", "Relaxed", "Impish", "Lax", "Timid",
	"Hasty", "Serious", "Jolly", "Naive", "Modest", "Mild", "Quiet", "Bashful", "Rash", "Calm", "Gentle", "Sassy", "Careful", "Quirky"]
var _box := 0
var _box_held := -1            # cell index (0..5 party, 6..35 box) of the Pokémon being moved

func _box_list() -> Array:
	var box: Array = Save.data.get("box", [])
	while box.size() < BOX_SLOTS * BOX_COUNT:
		box.append(null)
	Save.data["box"] = box
	return box

func _box_get(cell: int):
	var party: Array = Save.data.get("party", [])
	if cell < 6:
		return party[cell] if cell < party.size() else null
	var v = _box_list()[_box * BOX_SLOTS + cell - 6]
	return v if v is Dictionary else null

func _box_btn(u: Ui2d, cell: int) -> String:
	return "L_i_tmc_%02d" % cell if cell < 6 else "L_icon_box_%02d" % (cell - 6)

func _box_open() -> void:
	var u := Ui2d.make("box", "box_top_00")
	for n in ["L_c_marking_w_00", "L_cursor_box_00", "N_switch_ms_00", "N_mode_tab_00", "N_team_00", "N_box_catch_00",
			"N_tmc_catch_00", "N_blist_out_04", "N_j_activate_01"]:
		var hp := u.pane(n)
		if hp:
			hp.hide_pane()
	for k in range(BOX_SLOTS, 90):
		var hp := u.pane("L_icon_box_%02d" % k)
		if hp:
			hp.hide_pane()
		var bp := u.pane("L_bg_poke_%02d" % k)
		if bp:
			bp.hide_pane()
	var rows: Array = []
	for cell in 6 + BOX_SLOTS:
		rows.append({"ui": u.part(_box_btn(u, cell)), "hit": u.pane(_box_btn(u, cell))})
	var sc := {"L": u, "rows": rows, "sel": 6, "tap": _box_tap, "bg": true, "box": true, "cols": 6, "cursor": "L_cursor_cmn_00",
		"loop": [ZaUiGrid.STOP, ZaUiGrid.STOP], "edge": _box_edge, "touch": _box_touch,
		"usable": func(i: int) -> bool: return i < 6 + BOX_SLOTS,
		"on_focus": func(k: int): _box_status(k),
		"bar": {"title": -1, "items": [["button_b", "Back", _box_back]]}}
	_box_held = -1
	_push(sc)
	var cur := u.part("L_cursor_cmn_00")
	if cur:
		var cp := u.pane("L_cursor_cmn_00")
		cp.force_shown = true
		cp.apply()
		cur.play("active", false, -1.0, true)
		cur.play("normal", false, -1.0, true)
		cur.play("keep", true)
	_box_fill()
	_box_status(6)

func _box_fill() -> void:
	var sc := _top()
	var u: Ui2d = sc.L
	var nm := u.pane("T_name_box_00")
	if nm:
		nm.text = "Box %d" % (_box + 1)
	for cell in 6 + BOX_SLOTS:
		var b: Ui2d = sc.rows[cell].ui
		if b == null:
			continue
		var p = _box_get(cell)
		b.play("active", false, -1.0, true)
		b.play("empty_not" if p != null else "empty", false, -1.0, true)
		b.play("lift" if cell == _box_held else "release", false, -1.0, true)
		# the buttons' own cursor marks (N_cursor_00 / 01) belong to other box modes; the common cursor shows the focus
		for cn in ["N_cursor_00", "N_cursor_01"]:
			var cpn := b.pane(cn)
			if cpn:
				cpn.hide_pane()
		if p != null:
			set_icon(b.pane("P_icon_00"), poke_icon_big(int(p.dex)))
			b.play("hinshi_on" if int(p.hp) <= 0 else "hinshi_off", false, -1.0, true)
			var lv := b.pane("T_lv_00")
			if lv:
				lv.text = "Lv.%d" % int(p.level)
		if p != null and int(p.get("item", 0)) > 0:
			b.play("item_on", false, -1.0, true)
			var ii := b.pane("P_icon_item_00")
			if ii:
				ii.tex = item_icon(int(Save.item(int(p.item)).get("icon", -1)))
				ii.tex_lock = true
				ii.apply()
		else:
			b.play("item_off", false, -1.0, true)
		var sick := b.pane("L_sick_00")
		if sick:
			sick.hide_pane()
		if cell != int(sc.get("sel", 0)):
			b.play("unselect", false, -1.0, true)

func _box_status(cell: int) -> void:
	var u: Ui2d = _top().L
	var p = _box_get(cell)
	# the panel comes and goes with the layout's own status_on / status_off states
	u.play("status_on" if p != null else "status_off", false, -1.0, true)
	if p == null:
		return
	var put := func(n: String, t: String):
		var tp := u.find(n) if "/" in n else u.pane(n)
		if tp:
			tp.text = t
	put.call("T_nickname_00", Save.display_name(p))
	put.call("T_Lv_00", "Lv. %d" % int(p.level))
	put.call("T_dex_num_00", "%04d" % int(p.dex))
	put.call("T_race_name_00", String(Save.sp(int(p.dex)).get("name", "")))
	put.call("T_v_item_00", "None" if String(p.get("item", "")) == "" else String(Save.item(int(p.item)).get("name", "")))
	put.call("T_v_perso_00", NATURES[int(p.get("nature", 0)) % 25])
	var mv: Array = p.get("moves", [])
	for k in 4:
		var sk := u.part("L_skill_%02d" % k)
		if sk == null:
			continue
		var t := sk.pane("T_name_skill_00")
		if k < mv.size():
			var m: Dictionary = Save.moves.get(str(int(mv[k].id)), {})
			sk.play("empty_not", false, -1.0, true)
			sk.play("switch_type", false, float(TYPE_INDEX.get(String(m.get("type", "Normal")), 0)), true)
			sk.play("plus_off", false, -1.0, true)
			if t:
				t.text = String(m.get("name", ""))
		else:
			sk.play("empty", false, -1.0, true)
	# the shiny mark only for shiny ones; the language tag isn't used in this game
	var rare := u.pane("P_rare_00")
	if rare:
		rare.force_hidden = not bool(p.get("shiny", false))
		rare.apply()
	var lang := u.pane("L_c_lang_00")
	if lang:
		lang.hide_pane()
	var g := u.part("L_c_seibestu_00")
	if g:
		g.play("ptn_seibetsu", false, 0.0 if String(p.get("gender", "")) == "male" else 1.0, true)

func _box_edge(sel: int, d: Vector2i) -> bool:
	if d.x == 0 or sel < 6:
		return false
	_box = posmod(_box + d.x, BOX_COUNT)
	var u: Ui2d = _top().L
	u.play("switch_box_r" if d.x > 0 else "switch_box_l")
	sfx("PLAY_UI_PAGE_SCROLL")
	var col := (sel - 6) % 6
	var to := sel - col + (0 if d.x > 0 else 5)       # land on the far side of the new box
	_box_fill()
	_focus(to, false, true)
	return true

func _box_touch(pos: Vector2) -> bool:
	var u: Ui2d = _top().L
	var sw := u.part("L_switch_01")
	if sw:
		for k in 2:
			var ic := sw.pane("P_icon_%02d" % k)
			if ic and ic.visible and ic.global_rect().grow(30).has_point(pos):
				_box_edge(int(_top().sel) if int(_top().sel) >= 6 else 6, Vector2i(-1 if k == 0 else 1, 0))
				return true
	return false

func _box_tap(cell: int) -> void:
	var p = _box_get(cell)
	if _box_held < 0:
		if p == null:
			return
		_box_held = cell
		sfx_or("PLAY_UI_COMMON_CATCH_POKE", "PLAY_UI_COMMON_CATCH")
		var u: Ui2d = _top().L
		var base := u.part(("L_bg_tmc_%02d" % cell) if cell < 6 else ("L_bg_poke_%02d" % (cell - 6)))
		if base:
			base.play("lift")
		(_top().rows[cell].ui as Ui2d).play("lift")
		return
	var from := _box_held
	_box_held = -1
	if from != cell:
		var a = _box_get(from)
		var b = p
		# the party must keep a Pokémon that can battle
		var party: Array = (Save.data.get("party", []) as Array).duplicate()
		var after := party.duplicate()
		if from < 6:
			after[from] = b
		if cell < 6:
			if cell < after.size():
				after[cell] = a
			else:
				after.append(a)
		var able := false
		for m in after:
			if m is Dictionary and int(m.hp) > 0:
				able = true
		if not able:
			sfx("PLAY_UI_COMMON_BEEP")
			_box_fill()
			return
		var box := _box_list()
		var put := func(c: int, v):
			if c >= 6:
				box[_box * BOX_SLOTS + c - 6] = v
		put.call(from, b)
		put.call(cell, a)
		var np: Array = []
		for m in after:
			if m is Dictionary:
				np.append(m)
		Save.data["party"] = np
	sfx_or("PLAY_UI_COMMON_RELEASE_POKE", "PLAY_UI_COMMON_RELEASE")
	_box_fill()
	_box_status(int(_top().sel))

func _box_back() -> void:
	if _box_held >= 0:
		_box_held = -1
		sfx("PLAY_UI_COMMON_RELEASE")
		_box_fill()
		return
	_pop()

# --- the party Pokémon pop-up (Z-A's static table: main_menu_03_01 Check summary, 03_02 Swap Pokémon, 03_03 Change moves,
# 03_04 Restore health, 03_06 Cancel, 03_07 Give an item to hold; a short Restore health / Cancel table too). Shown here:
# Check summary, Swap Pokémon (two or more), Restore health (hurt + a healing item in the bag), Cancel. Change moves and held
# items wait for move relearning / held items.
var _swap_from := -1

func _party_menu(i: int, pane: Ui2dPane) -> void:
	var party: Array = Save.data.get("party", [])
	var p: Dictionary = party[i]
	var acts: Array = ["summary"]
	if party.size() > 1:
		acts.append("swap")
	if not _relearnable(p).is_empty():
		acts.append("moves")
	if int(p.hp) > 0 and int(p.hp) < int(Save.stats(p).hp) and _best_potion(p) > 0:
		acts.append("heal")
	if int(p.get("item", 0)) > 0:
		acts.append("takeitem")
	acts.append("cancel")
	var text := {"summary": "main_menu_03_01", "swap": "main_menu_03_02", "moves": "main_menu_03_03", "heal": "main_menu_03_04", "takeitem": "main_menu_03_11",
		"cancel": "main_menu_03_06"}
	var names: Array = []
	for a in acts:
		names.append(Ui2d.msg("main_menu.mstxt:" + String(text[a])))
	var r := pane.global_rect()
	var inv := stage.get_global_transform().affine_inverse()
	var pt := inv * Vector2(r.position.x + r.size.x * 0.5, r.end.y)
	pt.x = minf(pt.x, W - 700.0)
	pt.y = minf(pt.y, H - 40.0 - (names.size() * ZaContextMenu.ROW + 74.0))
	sfx("PLAY_UI_COMMON_SELECT_POKE")
	_held_dir = Vector2i.ZERO
	_ctx = ZaContextMenu.open(stage, pt, names, 0)
	var k: int = await _ctx.chosen
	_ctx = null
	if k < 0 or _screens.is_empty():
		return
	match String(acts[k]):
		"summary":
			_status_open(i)
		"swap":
			_swap_begin(i)
		"moves":
			_change_moves(p)
		"takeitem":
			var old := int(p.get("item", 0))
			p.erase("item")
			Save.add_item(old, 1)
			sfx("PLAY_UI_COMMON_DECIDE")
			_fill()
			_set_text("T_quest_00", "You took the %s from %s." % [String(Save.item(old).get("name", "")), Save.display_name(p)])
		"heal":
			var id := _best_potion(p)
			var before := int(p.hp)
			p.hp = mini(int(Save.stats(p).hp), int(p.hp) + int(Save.item(id).get("heal", 0)))
			Save.add_item(id, -1)
			sfx("PLAY_UI_COMMON_RECOVERY")
			_fill()
			_set_text("T_quest_00", "%s's HP was restored by %d points." % [Save.display_name(p), int(p.hp) - before])

## Change moves (main_menu_03_03): Z-A lets a Pokémon take back any move its level allows. The moves it could know and
## doesn't (newest first; the pop-up holds eight) -> one picked -> Z-A's move screen (waza_remember) picks the move it
## replaces, or it simply learns it with fewer than four.
var _modal := false

func _relearnable(p: Dictionary) -> Array:
	var known: Array = []
	for m in p.get("moves", []):
		known.append(int(m.id))
	var out: Array = []
	for e in Save.sp(int(p.dex)).get("moves", []):
		var id := int(e[1])
		if int(e[0]) <= int(p.level) and not known.has(id) and not out.has(id) and Save.moves.has(str(id)):
			out.append(id)
	out.reverse()
	return out

## Change moves (party pop-up main_menu_03_03): Z-A's move screen in its list mode (ZaMoveScreen.change).
func _change_moves(p: Dictionary) -> void:
	if _relearnable(p).is_empty():
		return
	_modal = true
	stage.visible = false            # the move screen is see-through: nothing of the menu behind it
	var any: bool = await ZaMoveScreen.change(self, p)
	stage.visible = true
	_modal = false
	if _screens.is_empty():
		return
	_fill()
	if any:
		_set_text("T_quest_00", "")

## The bag's healing item that covers the missing HP with the least to spare (else the strongest one), 0 when none.
func _best_potion(p: Dictionary) -> int:
	var need := int(Save.stats(p).hp) - int(p.hp)
	var best := 0
	var best_heal := 0
	for k in (Save.data.get("bag", {}) as Dictionary):
		if int(Save.data.bag[k]) <= 0:
			continue
		var h := int(Save.item(int(k)).get("heal", 0))
		if h <= 0:
			continue
		var better := best == 0 or (h >= need and (best_heal < need or h < best_heal)) or (best_heal < need and h > best_heal)
		if better:
			best = int(k)
			best_heal = h
	return best

## Swap: the picked slot lifts (Z-A's base "lift" + button "lift", PLAY_UI_COMMON_CATCH); tapping another slot swaps the
## two and both release (PLAY_UI_COMMON_RELEASE); tapping the same slot or B puts it back.
func _swap_begin(i: int) -> void:
	_swap_from = i
	var list := L.part("L_temochi_00")
	if list:
		var base := list.part("L_base_%02d" % i)
		if base:
			base.play("lift")
		var b := list.part("L_temochi_btn_%02d" % i)
		if b:
			b.play("lift")
	sfx("PLAY_UI_COMMON_CATCH")
	_set_text("T_quest_00", "Choose where to move it.")
	if _pl_mode:
		_pl_guides(i)

func _swap_end(j: int) -> void:
	var i := _swap_from
	_swap_from = -1
	var list := L.part("L_temochi_00")
	var party: Array = Save.data.get("party", [])
	if j >= 0 and j != i and j < party.size():
		var t = party[i]
		party[i] = party[j]
		party[j] = t
	if list:
		for k in [i, j]:
			if k < 0:
				continue
			var base := list.part("L_base_%02d" % k)
			if base:
				base.play("release")
			var b := list.part("L_temochi_btn_%02d" % k)
			if b:
				b.play("release")
	sfx("PLAY_UI_COMMON_RELEASE")
	_fill()

func _main_tap(i: int) -> void:
	match String(BUTTONS[i][1]):
		"box":
			_box_open()
		"settings":
			_push(_help_screen())
		"bag":
			_bag_open()
		"party":
			_status_open(0)
		"dex":
			_dex_open()
		"map":
			_map_open()
		"profile":
			_card_open()
		_:
			_open_old(String(BUTTONS[i][1]))

## Screens not moved to Z-A's layouts yet open the earlier Scarlet-style page.
func _open_old(id: String) -> void:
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

# --- Help & Settings (Z-A's option_top) ---------------------------------------------------------------------

const HELP := [["option_top.mstxt:msg_ui_option_top_setting_title_00", 2], ["main_menu.mstxt:main_menu_02_05", 1], ["Back to Title", 0]]

func _help_screen() -> Dictionary:
	var u := Ui2d.make("option_top", "option_top_top_00")
	var rows: Array = []
	for i in HELP.size():
		var r := row_of(u, "L_button_%02d" % i)
		var b: Ui2d = r.ui
		var lab := String(HELP[i][0])
		b.pane("T_option_top_00").text = Ui2d.msg(lab) if lab.contains(".mstxt:") else lab
		b.play("ptn_icon", false, float(HELP[i][1]), true)
		rows.append(r)
	var sc := {"L": u, "rows": rows, "sel": 0, "tap": _help_tap}
	_guides(sc, "A_alignment_00", [["L_opg_00", "button_b", Ui2d.msg("option_top.mstxt:msg_ui_option_top_option_01"), _pop]])
	return sc

func _help_tap(i: int) -> void:
	match i:
		0:
			_push(_settings_screen())
		1:
			_store_location()
			Save.save_game()
			sfx("PLAY_UI_COMMON_REPORT")
			var b: Ui2d = _top().rows[1].ui
			b.pane("T_option_top_00").text = "Progress saved!"
			get_tree().create_timer(1.6).timeout.connect(func():
				if is_instance_valid(b):
					b.pane("T_option_top_00").text = Ui2d.msg("main_menu.mstxt:main_menu_02_05"))
		2:
			get_tree().change_scene_to_file(String(ProjectSettings.get_setting("application/run/main_scene", "res://scenes/sv_title.tscn")))

func _store_location() -> void:
	if field == null or not ("pos" in field):
		return
	Save.data["location"] = {"scene": String(field.get_meta("scene_id", "sv_pallet")), "inside": String(field.get("inside")),
		"pos": [field.pos.x, field.pos.y, field.pos.z], "heading": float(field.get("heading")), "kanto_x3": true,
		"name": String((Save.data.get("location", {}) as Dictionary).get("name", "Pallet Town"))}
	if field.has_method("region_name"):        # the "Pokémon" app: which region's world you're in (pk_field.region)
		Save.data.location["region"] = String(field.call("region_name"))

# --- Settings (Z-A's option_gamesetting, OptionUi) -----------------------------------------------------------
# Z-A's three tabs (msg_option_setting_tab_01..03: Gameplay / Camera / Sound) on N_switch_00; L / R or a tap switches.
# Rows: [label, key, choices (empty = a 0..10 gauge stored as 0..100), explanation]; "option:" = a label of Z-A's option bank.
const SETTINGS_TABS := [
	[["option:msg_ui_option_01", "text_speed", ["option:msg_ui_option_01_01", "option:msg_ui_option_01_02", "option:msg_ui_option_01_03"], "option:msg_ui_option_01_info"],
	 ["Always Run", "auto_run", ["option:msg_ui_option_common_02", "option:msg_ui_option_common_01"], "Run without holding the run button."],
	 ["Button Hints", "hints", ["option:msg_ui_option_common_02", "option:msg_ui_option_common_01"], "Show the button hints at the edges of the screen."],
	 ["Battle Style", "battle_pilot", ["Command", "Control"], "Command your Pokémon from where you stand, or move it yourself."],
	 ["Wild Pokémon target you", "wild_target", ["Off", "On"], "Wild Pokémon can also attack you, not only your Pokémon."]],
	[["option:msg_ui_option_15", "invert_camera", ["option:msg_ui_option_15_01", "option:msg_ui_option_15_02"], "option:msg_ui_option_15_info"],
	 ["option:msg_ui_option_27", "camera", [], "option:msg_ui_option_27_info"]],
	[["option:msg_ui_option_10", "music", [], "option:msg_ui_option_10_info"],
	 ["option:msg_ui_option_11", "sfx", [], "option:msg_ui_option_11_info"],
	 ["option:msg_ui_option_12", "cries", [], "option:msg_ui_option_12_info"]],
]
const SETTINGS_DEFAULTS := {"text_speed": 1, "music": 80, "sfx": 80, "cries": 80, "camera": 50, "invert_camera": false,
	"auto_run": false, "hints": true, "battle_pilot": true, "wild_target": false}
var SETTINGS: Array = SETTINGS_TABS[0]
var _set_tab := 0
var _set_rows: Array = []          # every row button made (the longest tab's count)
var _set_entry: Dictionary = {}    # the settings when the page opened (No at the leave prompt puts them back)

static func _opt(t: String) -> String:
	return Ui2d.msg("option.mstxt:" + t.substr(7)) if t.begins_with("option:") else t

func _settings_screen() -> Dictionary:
	var u := Ui2d.make("option", "option_gamesetting_00")
	var list := u.part("L_list_00")
	_set_rows.clear()
	var most := 0
	for t in SETTINGS_TABS:
		most = maxi(most, (t as Array).size())
	for i in most:
		var b: Ui2d = list.part("L_button_00") if i == 0 else list.clone_part("L_button_00", Vector2(0, 72.0 * i))
		_set_rows.append({"ui": b, "hit": b.pane("P_bg_00")})
	var sb := list.pane("L_scrollbar_00")
	if sb:
		sb.hide_pane()
	_set_entry = {}
	for k in SETTINGS_DEFAULTS:
		_set_entry[k] = Save.settings.get(k, SETTINGS_DEFAULTS[k])
	var sc := {"L": u, "rows": [], "sel": 0, "tap": _setting_tap, "lr": _setting_lr, "touch": _setting_touch, "bg": true,
		"on_focus": _setting_focus, "grab": _setting_grab, "back": _settings_leave}
	_guides(sc, "A_alignment_00", [["L_opg_00", "button_x", _opt("option:msg_ui_option_common_07"), _settings_defaults],
		["L_opg_01", "button_b", _opt("option:msg_ui_option_common_04"), _settings_leave]])
	for i in 3:
		var it := u.part("L_switchitem_%02d" % i)
		if it:
			it.pane("T_tab_00").text = Ui2d.msg("option.mstxt:msg_option_setting_tab_%02d" % (i + 1))
	u.play("ptn_text", false, 0.0, true)
	var sw := u.part("L_switch_00")
	if sw:
		sw.play("select_00", false, -1.0, true)
		for n in ["N_arrow_00", "N_arrow_01"]:    # the L / R marks only with a controller (the tabs take taps)
			var ar := sw.pane(n)
			if ar and not pad_marks():
				ar.hide_pane()
	_set_tab_to(sc, 0, true)
	return sc

## OptionTopUi::SelectSwitch / OptionUi::SetSwitchItems: the chosen tab active, the others passive, its rows filled.
func _set_tab_to(sc: Dictionary, t: int, first := false) -> void:
	_set_tab = posmod(t, SETTINGS_TABS.size())
	SETTINGS = SETTINGS_TABS[_set_tab]
	var u: Ui2d = sc.L
	for i in 3:
		var it := u.part("L_switchitem_%02d" % i)
		if it:
			it.play("active" if i == _set_tab else "passive", false, -1.0, true)
	var rows: Array = []
	for i in _set_rows.size():
		var b: Ui2d = _set_rows[i].ui
		var on := i < SETTINGS.size()
		(b.get_parent() as Node2D).visible = on if i > 0 else true
		b.visible = on
		if on:
			_fill_setting(b, i)
			b.play("unselect", false, -1.0, true)
			rows.append(_set_rows[i])
	sc["rows"] = rows
	if not first:
		sfx("PLAY_UI_COMMON_TAB")
		_focus(0, true)

func _setting_focus(i: int) -> void:
	var sc := _top()
	var t := (sc.L as Ui2d).pane("T_explanation_00")
	if t and i < SETTINGS.size():
		t.text = _opt(String(SETTINGS[i][3]))

func _setting_grab(e: InputEvent) -> bool:
	if _ctx:
		return false
	if e is InputEventKey and (e as InputEventKey).pressed and not (e as InputEventKey).echo:
		var k := (e as InputEventKey).keycode
		if k == KEY_Q or k == KEY_E:
			_set_tab_to(_top(), _set_tab + (1 if k == KEY_E else -1))
			return true
	if e is InputEventJoypadButton and (e as InputEventJoypadButton).pressed:
		var jb := (e as InputEventJoypadButton).button_index
		if jb == JOY_BUTTON_LEFT_SHOULDER or jb == JOY_BUTTON_RIGHT_SHOULDER:
			_set_tab_to(_top(), _set_tab + (1 if jb == JOY_BUTTON_RIGHT_SHOULDER else -1))
			return true
		if jb == JOY_BUTTON_X:
			_settings_defaults()
			return true
	return false

## Restore Defaults asks first (msg_ui_option_select_03).
func _settings_defaults() -> void:
	if _ctx:
		return
	sfx("PLAY_UI_COMMON_DECIDE")
	if not await _settings_ask(_opt("option:msg_ui_option_select_03"), "option:msg_ui_option_common_05", "option:msg_ui_option_common_06"):
		return
	for k in SETTINGS_DEFAULTS:
		Save.settings[k] = SETTINGS_DEFAULTS[k]
	_apply_volumes()
	sfx("PLAY_UI_COMMON_RESET")
	_set_tab_to(_top(), _set_tab, true)
	_focus(int(_top().get("sel", 0)), true)

## Leaving with changes asks "Would you like to save these settings?" (msg_option_10_01); No puts back what was there.
func _settings_leave() -> void:
	if _ctx:
		return
	var changed := false
	for k in _set_entry:
		if Save.settings.get(k, SETTINGS_DEFAULTS[k]) != _set_entry[k]:
			changed = true
	if changed:
		if await _settings_ask(_opt("option:msg_option_10_01"), "option:msg_option_10_02", "option:msg_option_10_03"):
			Save.save_settings()
			sfx("PLAY_UI_COMMON_DECIDE")
		else:
			for k in _set_entry:
				Save.settings[k] = _set_entry[k]
			_apply_volumes()
	var sc := _top()
	sc.erase("back")
	_pop()

## A question in the page's explanation line with Z-A's Yes / No pop-up; the row's explanation comes back after.
func _settings_ask(q: String, yes: String, no: String) -> bool:
	var sc := _top()
	var t := (sc.L as Ui2d).pane("T_explanation_00")
	if t:
		t.text = q
	_ctx = ZaContextMenu.open(stage, Vector2(1330, 700), [_opt(yes), _opt(no)], 0)
	var k: int = await _ctx.chosen
	_ctx = null
	_setting_focus(int(sc.get("sel", 0)))
	return k == 0

func _apply_volumes() -> void:
	var mus := AudioServer.get_bus_index("Master")
	AudioServer.set_bus_volume_db(mus, linear_to_db(maxf(0.001, float(Save.settings.get("music", 80)) / 100.0)))

func _setting_value(i: int) -> int:
	var d: Array = SETTINGS[i]
	var v = Save.settings.get(String(d[1]), SETTINGS_DEFAULTS.get(String(d[1]), 0))
	if v is bool:
		return 1 if v else 0
	return int(v)

func _fill_setting(b: Ui2d, i: int) -> void:
	var d: Array = SETTINGS[i]
	b.pane("T_option_00").text = _opt(String(d[0]))
	var choices: Array = d[2]
	var v := _setting_value(i)
	if choices.is_empty():
		b.play("ptn_setting", false, 2.0, true)
		var g := b.part("L_gauge_00")
		var step := clampi(int(round(v / 10.0)), 0, 10)
		if g:
			g.play("step_10", false, float(10 - step), true)
			var s10 := g.pane("N_step10_00")
			if s10:
				s10.p_visible = true
				s10.apply()
			var s05 := g.pane("N_step05_00")
			if s05:
				s05.hide_pane()
		var t := b.pane("T_volume_00")
		if t:
			t.text = str(step)
		return
	b.play("ptn_setting", false, 0.0 if choices.size() == 3 else 1.0, true)
	var items := ["L_switchitem_00", "L_switchitem_01", "L_switchitem_02"] if choices.size() == 3 else ["L_switchitem_03", "L_switchitem_04"]
	for k in items.size():
		var it := b.part(items[k])
		if it == null:
			continue
		it.pane("T_switchitem_00").text = _opt(String(choices[k]))
		it.play("active" if k == v else "passive", false, -1.0, true)

func _set_setting(i: int, v: int) -> void:
	var d: Array = SETTINGS[i]
	var key := String(d[1])
	var choices: Array = d[2]
	if choices.is_empty():
		Save.settings[key] = clampi(v, 0, 10) * 10
	elif Save.settings.get(key) is bool:
		Save.settings[key] = v == 1
	else:
		Save.settings[key] = clampi(v, 0, choices.size() - 1)
	# OptionUi::OnValueChanged: a slider row plays the slide; the volume rows let you hear the level
	if choices.is_empty():
		sfx({"music": "PLAY_UI_CONFIG_BGM_VOL", "sfx": "PLAY_UI_CONFIG_SE_VOL", "cries": "PLAY_UI_CONFIG_PM_VOL"}.get(key, "PLAY_UI_CONFIG_SLIDE"))
	else:
		sfx("PLAY_UI_CONFIG_SELECT")
	_apply_volumes()
	_fill_setting(_top().rows[i].ui, i)

func _setting_lr(i: int, dir: int) -> void:
	var choices: Array = SETTINGS[i][2]
	if choices.is_empty():
		_set_setting(i, int(round(_setting_value(i) / 10.0)) + dir)
	else:
		_set_setting(i, clampi(_setting_value(i) + dir, 0, choices.size() - 1))

func _setting_tap(i: int) -> void:
	var choices: Array = SETTINGS[i][2]
	if not choices.is_empty():
		_set_setting(i, (_setting_value(i) + 1) % choices.size())

## Tapping a tab switches to it, a choice picks it; tapping along a gauge sets it.
func _setting_touch(pos: Vector2) -> bool:
	var sc := _top()
	for t in 3:
		var tp := (sc.L as Ui2d).pane("L_switchitem_%02d" % t)
		if tp and t != _set_tab and tp.global_rect().has_point(pos):
			_set_tab_to(sc, t)
			return true
	for i in SETTINGS.size():
		var b: Ui2d = sc.rows[i].ui
		var choices: Array = SETTINGS[i][2]
		if choices.is_empty():
			var bar := b.part("L_gauge_00")
			var sl: Ui2dPane = bar.pane("P_slidebar_00") if bar else null
			if sl and sl.global_rect().grow(24).has_point(pos):
				var r := sl.global_rect()
				_focus(i)
				_set_setting(i, int(round(clampf((pos.x - r.position.x) / maxf(1.0, r.size.x), 0.0, 1.0) * 10.0)))
				return true
		else:
			var items := ["L_switchitem_00", "L_switchitem_01", "L_switchitem_02"] if choices.size() == 3 else ["L_switchitem_03", "L_switchitem_04"]
			for k in items.size():
				var hp := b.pane(items[k])
				if hp and hp.global_rect().has_point(pos):
					_focus(i)
					_set_setting(i, k)
					return true
	return false

# --- Bag (Z-A's satchel: bag_top_00) ------------------------------------------------------------------------
# Z-A's nine tabs carry our pockets (its icons: medicine, balls, berries, candy, rings, DNA, treasures, keys, food)
const BAG_TABS := [["Medicine"], ["Poké Balls"], ["Berries"], ["Other Items"], ["Battle Items"], ["TMs"],
	["Treasures", "Materials"], ["Key Items"], ["Picnic Items"]]
const BAG_TAB_NAMES := ["Medicines", "Poké Balls", "Berries", "Other Items", "Battle Items", "TMs", "Treasures",
	"Key Items", "Picnic Items"]
const BAG_ROWS := 7

var _bag_tab := 0
var _bag_ids: Array = []
var _bag_scroll := 0
var _bag_item := -1
var _bag_using := false

static func item_icon(index: int) -> Texture2D:
	var key := -1000 - index
	if _icons.has(key):
		return _icons[key]
	if index < 0:
		return null
	var atlas: Texture2D = load("res://assets/sv_ui/item_icons.png")
	var img := atlas.get_image().get_region(Rect2i((index % 32) * 64, (index / 32) * 64, 64, 64))
	var t := ImageTexture.create_from_image(img)
	_icons[key] = t
	return t

func _bag_screen() -> Dictionary:
	var u := Ui2d.make("bag", "bag_top_00")
	var list := u.part("L_list_item_00")
	var rows: Array = []
	for i in BAG_ROWS:
		var b: Ui2d = list.part("L_button_item_00") if i == 0 else list.clone_part("L_button_item_00", Vector2(0, 108.0 * i))
		rows.append({"ui": b, "hit": b.pane("P_bg_00")})
	for n in ["L_scrollbar_00", "L_numselect_00"]:
		var p := u.pane(n)
		if p:
			p.hide_pane()
	var sb := list.pane("L_scrollbar_00")
	if sb:
		sb.hide_pane()
	u.play("ptn_item", false, 0.0, true)
	var sc := {"L": u, "rows": rows, "sel": 0, "tap": _bag_tap, "lr": _bag_lr, "touch": _bag_touch, "bg": true,
		"scroll": _bag_key_scroll}
	sc["bar"] = {"title": 4, "money": true, "items": [["button_plus", "Favorite", _bag_favorite], ["button_b", "Back", _pop]]}
	sc["minus"] = _bag_sort_menu
	sc["on_focus"] = func(k: int):
		var idx := _bag_scroll + k
		if idx < _bag_ids.size():
			_bag_item = int(_bag_ids[idx])
			_bag_using = false
			_bag_giving = false
			_bag_detail()
	_bag_fill_party(u)
	return sc

# --- the Poké Mart ------------------------------------------------------------------------------------------------
const SHOP_ROWS := 7
var _shop_scroll := 0
var _shop_sel := -1
## Z-A's shop (ShopBuyUi / ShopSellUi on shop_top_00 + the shop_parts_00 overlay), written from its code's names and texts:
##  - Buy: A on an item opens the count selector (cmn_numselect_00: up / down 1, left / right 10, PLAY_UI_COMMON_ITEM_COUNT;
##    the price for that many beside it), A buys, B backs out;
##  - Bulk Buy / Bulk Sell (+, shop_guide_03 / 04, PLAY_UI_SHOP_BULKBUY_ON / OFF): A adds one to the list (the row's cart
##    badge, ptn_cart 0 + switch_cart_00, PLAY_UI_COMMON_REGISTER), X takes one off (shop_guide_06, REGISTER_OUT), the total
##    panel (cmn_shop_total_00) keeps the sum, Confirm (shop_guide_07 / Y) opens the summary (shop_pop_finalcheck_00 "Bulk Buy
##    Summary") and A settles it;
##  - Sell (shop_mode "sell"): the satchel's sellable items (half price, as in every Pokémon game), same controls.
## Money changes play PLAY_UI_COMMON_MONEY_MINUS / _PLUS. The clerk's greeting and buy / sell / leave choice are sv_world._shop.
var shop_mode := "buy"
var _bulk := false
var _cart := {}                  # item id -> count in the bulk list
var _parts: Ui2d
var _num := {}                   # the open count selector: {idx, n, max}

func _shop_screen() -> Dictionary:
	var u := Ui2d.make("shop", "shop_top_00")
	var list := u.part("L_list_item_00")
	var rows: Array = []
	for i in SHOP_ROWS:
		var b: Ui2d = list.part("L_button_item_00") if i == 0 else list.clone_part("L_button_item_00", Vector2(0, 96.0 * i))
		rows.append({"ui": b, "hit": b.pane("P_bg_00")})
	for n in ["L_list_item_01", "L_list_item_02", "L_scrollbar_00"]:
		var p := u.pane(n)
		if p:
			p.hide_pane()
	var sb := list.pane("L_scrollbar_00")
	if sb:
		sb.hide_pane()
	u.play("ptn_shop", false, 0.0, true)
	var tt := u.pane("T_title_tab_00")
	if tt:
		tt.text = list_title if list_title != "" else (Ui2d.msg("shop.mstxt:shop_35") if shop_mode == "buy" else Ui2d.msg("shop.mstxt:shop_guide_02"))
	var sc := {"L": u, "rows": rows, "sel": 0, "tap": _shop_tap, "bg": true, "scroll": _shop_key_scroll}
	if list_names.is_empty():
		if shop_mode == "sell":
			shop_ids = _sell_ids()
		# the overlay with the count selector, the total panel and the summary (ShopUi's L_selectnum_00 / L_total / L_check_pop_00)
		_parts = Ui2d.make("shop", "shop_parts_00")
		u.add_child(_parts)
		for n in ["L_selectnum_00", "N_total_00", "N_check_00", "L_cursor_00"]:
			var p := _parts.pane(n)
			if p:
				p.hide_pane()
		sc["plus"] = _shop_bulk_toggle
		sc["grab"] = _shop_grab
		sc["touch"] = _shop_touch
	sc["on_focus"] = func(k: int):
		_shop_sel = _shop_scroll + k
		_shop_detail()
	_shop_bar(sc)
	_shop_rows.call_deferred()
	return sc

## The guide bar for the mode: Buy / Sell, Bulk Buy / Bulk Sell, and in bulk mode Deselect + Confirm.
func _shop_bar(sc: Dictionary) -> void:
	if not list_names.is_empty():
		sc["bar"] = {"title": -1, "money": false, "items": [["button_a", "OK", func(): _shop_tap(int(_top().get("sel", 0)), true)],
			["button_b", "Back", _pop]]}
		return
	var g := func(k: String) -> String: return Ui2d.msg("shop.mstxt:" + k)
	var items: Array = []
	if _bulk:
		items.append(["button_y", g.call("shop_guide_07"), _shop_confirm])
		items.append(["button_x", g.call("shop_guide_06"), func(): _shop_unlist(int(_top().get("sel", 0)))])
		items.append(["button_a", g.call("shop_14"), func(): _shop_tap(int(_top().get("sel", 0)), true)])
	else:
		items.append(["button_plus", g.call("shop_guide_03" if shop_mode == "buy" else "shop_guide_04"), _shop_bulk_toggle])
		items.append(["button_a", g.call("shop_guide_01" if shop_mode == "buy" else "shop_guide_02"), func(): _shop_tap(int(_top().get("sel", 0)), true)])
	items.append(["button_b", g.call("shop_guide_10"), _pop])
	sc["bar"] = {"title": -1, "money": true, "items": items}

func _sell_ids() -> Array:
	var out: Array = []
	var bag: Dictionary = Save.data.get("bag", {})
	for k in bag:
		var it := Save.item(int(k))
		if int(bag[k]) > 0 and int(it.get("price", 0)) > 0 and String(it.get("pocket", "")) != "Key Items":
			out.append(int(k))
	out.sort()
	return out

func _unit_price(id: int) -> int:
	var p := int(Save.item(id).get("price", 0))
	return p if shop_mode == "buy" else p / 2

func _shop_rows() -> void:
	var sc := _top()
	if not sc.has("rows"):
		return
	var bag: Dictionary = Save.data.get("bag", {})
	for i in SHOP_ROWS:
		var b: Ui2d = sc.rows[i].ui
		var idx := _shop_scroll + i
		b.visible = idx < shop_ids.size()
		if not b.visible:
			continue
		var it := Save.item(shop_ids[idx]) if list_names.is_empty() else {"name": list_names[idx]}
		b.pane("T_name_00").text = String(it.get("name", "?"))
		var pr := b.pane("T_price_00")
		if pr:
			pr.text = "" + commas(_unit_price(int(shop_ids[idx]))) if list_names.is_empty() else ""
		if not list_names.is_empty():
			for hide in ["T_num_00", "P_icon_item_00", "N_cart_00", "N_cart_01", "L_icon_new_00", "P_deco_00"]:
				var hp := b.pane(hide)
				if hp:
					hp.hide_pane()
			continue
		var id := int(shop_ids[idx])
		var ic := b.pane("P_icon_item_00")
		if ic:
			ic.tex = item_icon(int(it.get("icon", -1)))
			ic.tex_lock = true
			ic.apply_material()
		for hide in ["L_icon_new_00", "N_soldout_00", "N_selectnum_00"]:
			var p := b.pane(hide)
			if p:
				p.hide_pane()
		# the cart badge (ptn_cart 0) with the listed count, or none (ptn_cart 1: the price slides into its place)
		var listed := int(_cart.get(id, 0))
		b.play("ptn_cart", false, 0.0 if listed > 0 else 1.0, true)
		if listed > 0:
			b.play("switch_cart_01", false, -1.0, true)       # the badge with the count
		var cn := b.pane("T_num_00")
		if cn:
			cn.text = str(listed)
	_shop_detail()

func _shop_detail(msg := "") -> void:
	var u: Ui2d = _top().L
	var nm := u.pane("T_name_00")
	var dt := u.pane("T_detail_00")
	var have := u.pane("T_num_00")
	if _shop_sel < 0 or _shop_sel >= shop_ids.size():
		_shop_sel = 0
	if not list_names.is_empty() or shop_ids.is_empty():
		if nm:
			nm.text = String(list_names[_shop_sel]) if not list_names.is_empty() else ""
		if dt:
			dt.text = msg
		if have:
			have.text = ""
		for n in ["N_num_00", "P_icon_knr_00"]:
			var hp := u.pane(n)
			if hp:
				hp.hide_pane()
		return
	var id := int(shop_ids[_shop_sel])
	var it := Save.item(id)
	if nm:
		nm.text = String(it.get("name", ""))
	if dt:
		dt.text = msg if msg != "" else String(it.get("desc", ""))
	if have:
		have.text = str(int(Save.data.get("bag", {}).get(str(id), 0)))
	for n in ["N_waza_00", "T_waza_id_00", "T_waza_name_00", "T_Lv_00", "T_class_00", "T_power_00", "T_power_value_00",
			"T_cd_00", "T_cd_value_00", "T_waza_desc_00"]:
		var p := u.pane(n)
		if p:
			p.hide_pane()

func _shop_tap(i: int, buy := false) -> void:
	var idx := _shop_scroll + i
	if idx >= shop_ids.size():
		return
	if idx != _shop_sel and not buy:
		_shop_sel = idx
		_shop_detail()
		return
	if not list_names.is_empty():
		picked = idx
		close()
		return
	if _bulk:
		_shop_list_add(idx)
	else:
		_num_open(idx)

## The most of one item: what the money covers (buy) or how many you have (sell), at most 999 (the count's three digits).
func _shop_max(id: int) -> int:
	if shop_mode == "sell":
		return int(Save.data.get("bag", {}).get(str(id), 0)) - int(_cart.get(id, 0))
	var spent := 0
	for k in _cart:
		if int(k) != id:
			spent += _unit_price(int(k)) * int(_cart[k])
	var price := maxi(1, _unit_price(id))
	return mini(999, (int(Save.data.get("money", 0)) - spent) / price)

# --- the count selector (cmn_numselect_00 in shop_parts_00, pinned beside the row) -------------------------------------
func _num_open(idx: int) -> void:
	var id := int(shop_ids[idx])
	var mx := mini(999, _shop_max(id))
	if mx <= 0:
		sfx("PLAY_UI_COMMON_BEEP")
		_shop_detail("You don’t have enough money." if shop_mode == "buy" else "")
		return
	sfx("PLAY_UI_COMMON_DECIDE")
	_num = {"idx": idx, "n": 1, "max": mx}
	var ns := _parts.part("L_selectnum_00")
	var np := _parts.pane("L_selectnum_00")
	var row: Ui2d = _top().rows[idx - _shop_scroll].ui
	var anchor := row.pane("N_selectnum_00")
	np.force_hidden = false
	np.force_shown = true
	np.apply()
	if anchor:
		np.pin_to(anchor.global_position)
	ns.play("in")
	var ic := ns.pane("P_icon_00")
	if ic:
		ic.tex = item_icon(int(Save.item(id).get("icon", -1)))
		ic.tex_lock = true
		ic.apply()
	var key := ns.part("L_key_00")
	if key:
		key.play("button_a", false, -1.0, true)
		key.play("active", false, -1.0, true)
		var kt := key.pane("T_option_00")
		if kt:
			kt.text = Ui2d.msg("shop.mstxt:shop_guide_01" if shop_mode == "buy" else "shop.mstxt:shop_guide_02")
		var mk := key.pane("P_option_ds_00")
		if mk:
			mk.force_hidden = not pad_marks()
			mk.apply()
	_num_show()

func _num_show() -> void:
	var ns := _parts.part("L_selectnum_00")
	var id := int(shop_ids[int(_num.idx)])
	ns.pane("T_num_00").text = str(int(_num.n))
	# ptn_shop 0 = Poké Dollars: the amount in T_money_00 (shop_04); the icon + digits row is for other currencies
	ns.play("ptn_shop", false, 0.0, true)
	var tm := ns.pane("T_money_00")
	if tm:
		tm.text = "\ue300" + commas(_unit_price(id) * int(_num.n))

func _num_step(d: int) -> void:
	var n := int(_num.n) + d
	var mx := int(_num.max)
	# past either end the count wraps (1 <-> the most), a step of 10 stops at the end first
	if n > mx:
		n = 1 if int(_num.n) == mx else mx
	elif n < 1:
		n = mx if int(_num.n) == 1 else 1
	if n == int(_num.n):
		return
	_num.n = n
	var arrow := _parts.part("L_selectnum_00").part("L_arrow_00")
	if arrow:
		arrow.play("key_up" if d > 0 else "key_down")
	sfx("PLAY_UI_COMMON_ITEM_COUNT")
	_num_show()

func _num_close() -> void:
	_num = {}
	var ns := _parts.part("L_selectnum_00")
	ns.play("out")
	get_tree().create_timer(0.12).timeout.connect(func():
		var np := _parts.pane("L_selectnum_00") if is_instance_valid(_parts) else null
		if np and _num.is_empty():
			np.force_hidden = true
			np.force_shown = false
			np.apply())

## Input while the count selector or the summary is up (the screen's "grab").
func _shop_grab(e: InputEvent) -> bool:
	if not _num.is_empty():
		if e is InputEventScreenTouch or e is InputEventMouseButton:
			if not e.pressed:
				return true
			var ns := _parts.pane("L_selectnum_00")
			var r := ns.global_rect() if ns else Rect2()
			var ar := _parts.part("L_selectnum_00").pane("L_arrow_00")
			if ar and ar.global_rect().grow(30).has_point(e.position):
				_num_step(1 if e.position.y < ar.global_rect().get_center().y else -1)
			elif r.has_point(e.position):
				_num_done()
			else:
				sfx("PLAY_UI_COMMON_CANCEL")
				_num_close()
			return true
		if e.is_action_pressed("ui_up"):
			_num_step(1)
		elif e.is_action_pressed("ui_down"):
			_num_step(-1)
		elif e.is_action_pressed("ui_right"):
			_num_step(10)
		elif e.is_action_pressed("ui_left"):
			_num_step(-10)
		elif e.is_action_pressed("ui_accept"):
			_num_done()
		elif e.is_action_pressed("ui_cancel"):
			sfx("PLAY_UI_COMMON_CANCEL")
			_num_close()
		return e is InputEventKey or e is InputEventJoypadButton or e is InputEventAction
	if _check_open:
		if e is InputEventScreenTouch or e is InputEventMouseButton:
			if e.pressed:
				var cp := _parts.pane("L_check_pop_00")
				if cp and cp.global_rect().has_point(e.position):
					_shop_settle()
				else:
					_check_close()
			return true
		if e.is_action_pressed("ui_accept"):
			_shop_settle()
		elif e.is_action_pressed("ui_cancel"):
			_check_close()
		return e is InputEventKey or e is InputEventJoypadButton or e is InputEventAction
	if _bulk and e is InputEventKey and e.pressed and not e.echo:
		if (e as InputEventKey).keycode == KEY_X:
			_shop_unlist(int(_top().get("sel", 0)))
			return true
		if (e as InputEventKey).keycode == KEY_Y:
			_shop_confirm()
			return true
	if _bulk and e is InputEventJoypadButton and e.pressed:
		if (e as InputEventJoypadButton).button_index == JOY_BUTTON_X:
			_shop_unlist(int(_top().get("sel", 0)))
			return true
		if (e as InputEventJoypadButton).button_index == JOY_BUTTON_Y:
			_shop_confirm()
			return true
	return false

func _shop_touch(pos: Vector2) -> bool:
	var tp := _parts.pane("N_total_00") if _parts else null
	if _bulk and tp and tp.visible and tp.global_rect().grow(10).has_point(pos):
		_shop_confirm()
		return true
	return false

func _num_done() -> void:
	var idx := int(_num.idx)
	var n := int(_num.n)
	_num_close()
	_shop_trade({int(shop_ids[idx]): n})

## Buy or sell the given {id: count}, with Z-A's money sound and the clerk's line.
func _shop_trade(what: Dictionary) -> void:
	var total := 0
	for id in what:
		total += _unit_price(int(id)) * int(what[id])
	if shop_mode == "buy":
		if total > int(Save.data.get("money", 0)):
			sfx("PLAY_UI_COMMON_BEEP")
			_shop_detail("You don’t have enough money.")
			return
		Save.data["money"] = int(Save.data.get("money", 0)) - total
		for id in what:
			Save.add_item(int(id), int(what[id]))
		sfx("PLAY_UI_COMMON_MONEY_MINUS")
	else:
		Save.data["money"] = int(Save.data.get("money", 0)) + total
		for id in what:
			Save.add_item(int(id), -int(what[id]))
		sfx("PLAY_UI_COMMON_MONEY_PLUS")
	if field and field.has_method("se"):
		field.se("seq_se_dp_regi")
	var line := ""
	if what.size() == 1:
		var id := int(what.keys()[0])
		var n := int(what[id])
		var nm := String(Save.item(id).get("name", ""))
		if shop_mode == "buy":
			line = "You bought %s and put %s in your satchel." % [("a " + nm) if n == 1 else ("%d %ss" % [n, nm]), "it" if n == 1 else "them"]
		else:
			line = "You sold %s for %s." % [("a " + nm) if n == 1 else ("%d %ss" % [n, nm]), commas(total)]
	else:
		line = Ui2d.msg("shop.mstxt:shop_talk_11").strip_edges() if shop_mode == "buy" else "You sold everything on the list for %s." % commas(total)
	if shop_mode == "sell":
		shop_ids = _sell_ids()
		_shop_sel = clampi(_shop_sel, 0, maxi(0, shop_ids.size() - 1))
	_shop_rows()
	_shop_detail(line)
	_apply_bar(_top())

# --- bulk mode (the list, the total panel, the summary) ----------------------------------------------------------------
var _check_open := false

func _shop_bulk_toggle() -> void:
	_bulk = not _bulk
	if not _bulk:
		_cart.clear()
	sfx("PLAY_UI_SHOP_BULKBUY_ON" if _bulk else "PLAY_UI_SHOP_BULKBUY_OFF")
	_shop_bar(_top())
	_apply_bar(_top())
	_shop_rows()
	_shop_total()

func _shop_list_add(idx: int) -> void:
	var id := int(shop_ids[idx])
	if _shop_max(id) - (int(_cart.get(id, 0)) if shop_mode == "buy" else 0) <= 0 and shop_mode == "buy" or (shop_mode == "sell" and _shop_max(id) <= 0):
		sfx("PLAY_UI_COMMON_BEEP")
		return
	_cart[id] = int(_cart.get(id, 0)) + 1
	sfx("PLAY_UI_COMMON_REGISTER")
	_shop_rows()
	_shop_total()

func _shop_unlist(i: int) -> void:
	var idx := _shop_scroll + i
	if idx >= shop_ids.size():
		return
	var id := int(shop_ids[idx])
	if int(_cart.get(id, 0)) <= 0:
		return
	_cart[id] = int(_cart[id]) - 1
	if int(_cart[id]) <= 0:
		_cart.erase(id)
	sfx("PLAY_UI_COMMON_REGISTER_OUT")
	_shop_rows()
	_shop_total()

func _shop_total() -> void:
	if _parts == null:
		return
	var tp := _parts.pane("N_total_00")
	var show := _bulk and not _cart.is_empty()
	if tp:
		tp.force_hidden = not show
		tp.force_shown = show
		tp.apply()
	if not show:
		return
	_parts.play("total", false, 0.0, true)
	var tot := _parts.part("L_total")
	var sum := 0
	for id in _cart:
		sum += _unit_price(int(id)) * int(_cart[id])
	if tot:
		tot.play("active", false, -1.0, true)
		tot.play("ptn_shop", false, 0.0, true)
		for n in ["N_key_select_01"]:
			var hp := tot.pane(n)
			if hp:
				hp.hide_pane()
		var mt := tot.pane("T_money_00")
		if mt:
			mt.text = "\ue300" + commas(sum)
		# its guide (ShopUi::SetTotalPanel): shop_guide_03 / 04 on the button that opens the summary
		_shop_guide(tot.part("L_opg_total_00"), "button_y", "shop_guide_03" if shop_mode == "buy" else "shop_guide_04")

func _shop_confirm() -> void:
	if _cart.is_empty():
		sfx("PLAY_UI_COMMON_BEEP")
		return
	sfx("PLAY_UI_COMMON_DECIDE")
	_check_open = true
	var cn := _parts.pane("N_check_00")
	cn.force_hidden = false
	cn.force_shown = true
	cn.apply()
	_parts.play("checkpop")
	var cp := _parts.part("L_check_pop_00")
	cp.play("active", false, -1.0, true)
	cp.play("ptn_shop", false, 0.0, true)
	var t := cp.pane("T_title_00")
	if t:
		t.text = Ui2d.msg("shop.mstxt:shop_title_01" if shop_mode == "buy" else "shop.mstxt:shop_title_02")
	var sum := 0
	for id in _cart:
		sum += _unit_price(int(id)) * int(_cart[id])
	var tm := cp.pane("T_totalmoney_00")
	if tm:
		tm.text = "\ue300" + commas(sum)
	# the summary's own guide is a bare button mark (cmn_opguide_parts_03): shown only with a controller
	var og := cp.part("L_opguide_00")
	var ogp := cp.pane("L_opguide_00")
	if og and ogp:
		og.play("button_a", false, -1.0, true)
		ogp.force_hidden = not pad_marks()
		ogp.apply()
	# the summary's list: one row per item on the list (shop_button_item_list_02 / shop_button_item_02), at most 7
	var fl := cp.part("L_finalllist_00")
	if fl:
		var ids := _cart.keys()
		for k in mini(7, ids.size()):
			var r: Ui2d = fl.part("L_button_item_00") if k == 0 else fl.clone_part("L_button_item_00", Vector2(0, 72.0 * k))
			r.play("active", false, -1.0, true)
			r.play("ptn_shop", false, 0.0, true)
			var ic := r.pane("P_icon_item_00")
			if ic:
				ic.tex = item_icon(int(Save.item(int(ids[k])).get("icon", -1)))
				ic.tex_lock = true
				ic.apply()
			for pn in r.panes:
				var p: Ui2dPane = r.panes[pn]
				if p.kind == "txt":
					if pn.begins_with("T_name"):
						p.text = String(Save.item(int(ids[k])).get("name", ""))
					elif pn.begins_with("T_num"):
						p.text = str(int(_cart[ids[k]]))          # the × is the row's own P_times_00
					elif pn.begins_with("T_price"):
						p.text = "" + commas(_unit_price(int(ids[k])) * int(_cart[ids[k]]))
		var sbp := fl.pane("L_scrollbar_00")
		if sbp:
			sbp.hide_pane()

## One of the shop's in-panel guides (cmn_opguide_parts_01 / 03): the button's look, its word; the mark only with a pad.
func _shop_guide(g: Ui2d, button: String, label: String) -> void:
	if g == null:
		return
	g.play(button, false, -1.0, true)
	g.play("active", false, -1.0, true)
	var t := g.pane("T_option_00")
	if t:
		t.text = Ui2d.msg("shop.mstxt:" + label)
	var mk := g.pane("P_option_ds_00")
	if mk:
		mk.force_hidden = not pad_marks()
		mk.apply()

func _check_close() -> void:
	_check_open = false
	sfx("PLAY_UI_COMMON_CANCEL")
	var cn := _parts.pane("N_check_00")
	cn.force_hidden = true
	cn.force_shown = false
	cn.apply()

func _shop_settle() -> void:
	_check_open = false
	var cn := _parts.pane("N_check_00")
	cn.force_hidden = true
	cn.force_shown = false
	cn.apply()
	var what := _cart.duplicate()
	_cart.clear()
	_bulk = false
	_shop_bar(_top())
	_shop_trade(what)
	_shop_total()

func _shop_key_scroll(sel: int, d: int) -> bool:
	var n := mini(SHOP_ROWS, shop_ids.size())
	if (d > 0 and sel >= n - 1 and _shop_scroll + n < shop_ids.size()) or (d < 0 and sel == 0 and _shop_scroll > 0):
		_shop_scroll = clampi(_shop_scroll + d, 0, maxi(0, shop_ids.size() - SHOP_ROWS))
		_shop_sel = _shop_scroll + sel
		_shop_rows()
		return true
	return false

func _bag_open() -> void:
	var sc := _bag_screen()
	_push(sc)
	_bag_set_tab(_bag_tab)
	_bag_sort_label()

## The pockets on show: Z-A always shows Medicines and Key Items, the others once you carry something in them.
func _bag_visible() -> Array:
	var bag: Dictionary = Save.data.get("bag", {})
	var out: Array = []
	for k in BAG_TABS.size():
		var keep := k == 0 or k == 7
		if not keep:
			for id in bag:
				if int(bag[id]) > 0 and (BAG_TABS[k] as Array).has(String(Save.item(id).get("pocket", ""))):
					keep = true
					break
		if keep:
			out.append(k)
	return out

const BAG_TAB_PITCH := 66.0

func _bag_set_tab(t: int) -> void:
	var shown := _bag_visible()
	if not shown.has(t):
		t = int(shown[0])
	if t != _bag_tab:
		sfx("PLAY_UI_COMMON_TAB")
	_bag_tab = t
	var sc := _top()
	var u: Ui2d = sc.L
	var tabs := u.part("L_tab_00")
	for k in BAG_TABS.size():
		var ip := tabs.pane("L_icon_%02d" % k) if tabs else null
		var ic := tabs.part("L_icon_%02d" % k) if tabs else null
		if ic == null or ip == null:
			continue
		var j := shown.find(k)
		ip.force_hidden = j < 0
		if j >= 0:
			# the shown pockets close up around the middle at the layout's spacing
			ip.p_pos.x = (float(j) - float(shown.size() - 1) * 0.5) * BAG_TAB_PITCH
		ip.apply()
		ic.play("ptn_icon", false, float(k), true)
		ic.play("active" if k == _bag_tab else "passive", false, -1.0, true)
		var tt := ic.pane("T_title_tab_00")
		tt.text = String(BAG_TAB_NAMES[k])
		# the bubble fits its word
		var wb := ic.pane("W_title_bg_00")
		if wb:
			wb.p_size.x = maxf(110.0, tt.text_width() + 64.0)
			wb.apply()
		for hide in ["P_icon_check", "L_icon_new"]:
			var hp := ic.pane(hide)
			if hp:
				hp.hide_pane()
	# the L / R button marks either side (the layout carries arrows; the game puts the shoulder buttons there)
	var sw := tabs.part("L_switch_h_00") if tabs else null
	if sw:
		for k in 2:
			var ip := sw.pane("P_icon_%02d" % k)
			if ip:
				ip.tex = Ui2d.texture("opguide", "icon_key_l_00^t" if k == 0 else "icon_key_r_00^t")
				ip.uv = [Vector2(0, 0), Vector2(1, 0), Vector2(0, 1), Vector2(1, 1)]
				ip.apply()
	var bag: Dictionary = Save.data.get("bag", {})
	_bag_ids = []
	for id in bag:
		if int(bag[id]) > 0 and (BAG_TABS[_bag_tab] as Array).has(String(Save.item(id).get("pocket", ""))):
			_bag_ids.append(int(id))
	_bag_sort_ids()
	_bag_scroll = 0
	_bag_item = int(_bag_ids[0]) if not _bag_ids.is_empty() else -1
	_bag_using = false
	_bag_giving = false
	# Z-A (BagPage::ShowNoItem): an empty pocket shows T_noitem_00 and plays the page state "noitem_bag" (list, party
	# and info sections away, the empty-list plates and the deco in); a pocket with items plays "ptn_item" back
	var empty := _bag_ids.is_empty()
	var nt := u.pane("T_noitem_00")
	if nt:
		nt.p_visible = empty
		nt.apply()
	u.play("noitem_bag" if empty else "ptn_item", false, 0.0, true)
	for n in ["L_cursor_00", "P_bg_item_00"]:
		var hp := u.pane(n)
		if hp:
			hp.force_hidden = empty
			hp.force_shown = not empty and n == "L_cursor_00"
			hp.apply()
	_bag_rows()
	sc["sel"] = 0
	_focus(0, true)
	_bag_detail()

func _bag_rows() -> void:
	var sc := _top()
	var bag: Dictionary = Save.data.get("bag", {})
	for i in BAG_ROWS:
		var b: Ui2d = sc.rows[i].ui
		var idx := _bag_scroll + i
		b.visible = idx < _bag_ids.size()
		if not b.visible:
			continue
		var id := int(_bag_ids[idx])
		var it := Save.item(id)
		b.pane("T_name_00").text = String(it.get("name", "?"))
		b.pane("T_num_00").text = str(int(bag.get(str(id), 0)))
		var ic := b.pane("P_icon_item_00")
		if ic:
			ic.tex = item_icon(int(it.get("icon", -1)))
		for hide in ["L_icon_new_00", "L_check_00"]:
			var p := b.pane(hide)
			if p:
				p.hide_pane()
		var fav := b.pane("P_icon_favo_00")
		if fav:
			fav.force_hidden = not (Save.data.get("favorites", []) as Array).has(id)
			fav.force_shown = not fav.force_hidden
			fav.apply()
		b.play("unselect", false, -1.0, true)
	var rows: Array = sc.rows
	var vis: Array = []
	for i in BAG_ROWS:
		vis.append(rows[i] if (rows[i].ui as Ui2d).visible else {"ui": rows[i].ui, "hit": null})
	sc["rows"] = vis

func _bag_detail(msg := "") -> void:
	var u: Ui2d = _top().L
	var nm := u.pane("T_name_00")
	var dt := u.pane("T_detail_00")
	if _bag_item < 0:
		if nm: nm.text = ""
		if dt: dt.text = msg
		return
	var it := Save.item(_bag_item)
	if nm:
		nm.text = String(it.get("name", ""))
	if dt:
		var d := String(it.get("desc", ""))
		if _bag_using:
			d = "Tap the Pokémon to use the %s on." % String(it.get("name", ""))
		dt.text = msg if msg != "" else d

static func _wrap(t: String, n: int) -> String:
	var out := ""
	var line := ""
	for w in t.split(" "):
		if line.length() + w.length() + 1 > n and line != "":
			out += line + "\n"
			line = w
		else:
			line = w if line == "" else line + " " + w
	return out + line

func _bag_tap(i: int) -> void:
	var idx := _bag_scroll + i
	if idx >= _bag_ids.size():
		return
	var id := int(_bag_ids[idx])
	if id != _bag_item:
		_bag_item = id
		_bag_using = false
		_bag_giving = false
		_bag_detail()
		return
	_bag_context(i, id)

# --- the bag's sort menu (BagUi::OpenSortMenu / ApplySort) -----------------------------------------------------------
# Z-A's five orders (bag.mstxt msg_ui_bag_sort_01..05: Type, Name, Numerical, Newest first, Favorites first), chosen from a
# pop-up opened by − or a tap on the bottom-left sort label (T_option_00, which shows the current order); applying one plays
# PLAY_UI_COMMON_SORT_COMPLETION and says msg_ui_bag_sort_msg_0N. Our items carry no category, so "Type" = pocket, then number.
func _bag_sort_ids() -> void:
	var order := int(Save.data.get("bag_sort", 0))
	var keys: Array = (Save.data.get("bag", {}) as Dictionary).keys()
	var favs: Array = Save.data.get("favorites", [])
	match order:
		1:
			_bag_ids.sort_custom(func(a, b): return String(Save.item(a).get("name", "")) < String(Save.item(b).get("name", "")))
		3:
			# newest first: the bag keeps items in the order they arrived
			_bag_ids.sort_custom(func(a, b): return keys.find(str(a)) > keys.find(str(b)))
		4:
			_bag_ids.sort_custom(func(a, b):
				var fa := favs.has(a); var fb := favs.has(b)
				return fa and not fb if fa != fb else a < b)
		_:
			_bag_ids.sort()

func _bag_sort_label() -> void:
	var t := (_top().L as Ui2d).pane("T_option_00") if not _screens.is_empty() else null
	if t:
		t.text = Ui2d.msg("bag.mstxt:msg_ui_bag_sort_%02d" % (int(Save.data.get("bag_sort", 0)) + 1))

func _bag_sort_menu() -> void:
	if _ctx != null:
		return
	var names: Array = []
	for k in 5:
		names.append(Ui2d.msg("bag.mstxt:msg_ui_bag_sort_%02d" % (k + 1)))
	var t := (_top().L as Ui2d).pane("T_option_00")
	var pt := Vector2(140, H - 40.0 - (5 * ZaContextMenu.ROW + 74.0))
	if t:
		var r := t.global_rect()
		pt.x = (stage.get_global_transform().affine_inverse() * r.position).x
	sfx("PLAY_UI_COMMON_DECIDE")
	_held_dir = Vector2i.ZERO
	_ctx = ZaContextMenu.open(stage, pt, names, 0)
	_ctx._focus(int(Save.data.get("bag_sort", 0)), true)
	var k: int = await _ctx.chosen
	_ctx = null
	if k < 0 or _screens.is_empty():
		return
	Save.data["bag_sort"] = k
	_bag_set_tab(_bag_tab)
	_bag_sort_label()
	sfx("PLAY_UI_COMMON_SORT_COMPLETION")
	_bag_detail(Ui2d.msg("bag.mstxt:msg_ui_bag_sort_msg_%02d" % (k + 1)).strip_edges())

# --- held items: "Give to Pokémon" from the bag, "Put away held item" from the party pop-up; a Pokémon already holding
# something gets the new item and the old one goes back to the bag. Effects in battle: BattleRules.held / berry.
var _bag_giving := false

static func holdable(id: int) -> bool:
	var pk := String(Save.item(id).get("pocket", ""))
	return pk in ["Berries", "Other Items", "Battle Items", "Medicine"] and not bool(Save.item(id).get("ball", false))

func _bag_give_to(i: int) -> void:
	var party: Array = Save.data.get("party", [])
	var p: Dictionary = party[i]
	var old := int(p.get("item", 0))
	p["item"] = _bag_item
	Save.add_item(_bag_item, -1)
	var msg := "%s was given the %s to hold." % [Save.display_name(p), String(Save.item(_bag_item).get("name", ""))]
	if old > 0:
		Save.add_item(old, 1)
		msg = "%s's %s was swapped for the %s." % [Save.display_name(p), String(Save.item(old).get("name", "")),
			String(Save.item(_bag_item).get("name", ""))]
	sfx("PLAY_UI_COMMON_DECIDE")
	_bag_giving = false
	_bag_fill_party(_top().L)
	if int((Save.data.get("bag", {}) as Dictionary).get(str(_bag_item), 0)) <= 0:
		_bag_set_tab(_bag_tab)
	else:
		_bag_rows()
	_bag_detail(msg)

## Z-A's item pop-up (BagUi: msg_ui_bag_03_01 "Use this item", 03_02 "Give to Pokémon", 03_08 "Favorite", 03_09 "Cancel"),
## opened beside the item's row. Give isn't offered: Pokémon don't hold items in this game yet.
func _bag_context(i: int, id: int) -> void:
	var it := Save.item(id)
	var usable := int(it.get("heal", 0)) > 0 or int(it.get("revive", 0)) > 0 or BattleRules.STONE_TARGET.has(id) or id == BattleRules.LINKING_CORD
	var acts: Array = []
	var names: Array = []
	if usable:
		acts.append("use"); names.append(Ui2d.msg("bag.mstxt:msg_ui_bag_03_01"))
	if holdable(id):
		acts.append("give"); names.append(Ui2d.msg("bag.mstxt:msg_ui_bag_03_02"))
	acts.append("fav"); names.append(Ui2d.msg("bag.mstxt:msg_ui_bag_03_08"))
	acts.append("cancel"); names.append(Ui2d.msg("bag.mstxt:msg_ui_bag_03_09"))
	var sc := _top()
	var hit: Ui2dPane = sc.rows[i].hit if i < (sc.rows as Array).size() else null
	var pt := Vector2(W * 0.5, H * 0.5)
	var pattern := 0
	if hit:
		var r := hit.global_rect()
		var inv := stage.get_global_transform().affine_inverse()
		pt = inv * Vector2(r.end.x - r.size.x * 0.12, r.get_center().y)
	# opened down-right (pattern 0) and moved up to stay on screen: in the upward patterns the layout flips only the
	# window, the game's code moves the rows itself
	var win_h := mini(names.size(), ZaContextMenu.ROWS_MAX) * ZaContextMenu.ROW + 74.0
	pt.y = minf(pt.y, H - 40.0 - win_h)
	_held_dir = Vector2i.ZERO
	_ctx = ZaContextMenu.open(stage, pt, names, pattern)
	var k: int = await _ctx.chosen
	_ctx = null
	if k < 0 or _screens.is_empty():
		return
	match String(acts[k]):
		"use":
			_bag_using = true
			_bag_giving = false
			_bag_detail()
		"give":
			_bag_giving = true
			_bag_using = false
			_bag_detail("Tap the Pokémon to give the %s to." % String(it.get("name", "")))
		"fav":
			_bag_favorite()

## Z-A's + Favorite: a star on the item, kept with the save.
func _bag_favorite() -> void:
	if _bag_item < 0:
		return
	var favs: Array = Save.data.get("favorites", [])
	var adding := not favs.has(_bag_item)
	if adding:
		favs.append(_bag_item)
	else:
		favs.erase(_bag_item)
	Save.data["favorites"] = favs
	# Z-A's BagUi::ToggleFavorite sounds (DECIDE until those two events are rendered into assets/sound/za_ui)
	sfx_or("PLAY_UI_BAG_FAVORITE" if adding else "PLAY_UI_BAG_FAVORITE_REMOVE", "PLAY_UI_COMMON_DECIDE")
	_bag_rows()
	# the list refresh puts every entry back to "unselect": the focused one gets its select + active again
	var sc := _top()
	var sel := int(sc.get("sel", 0))
	if sel < (sc.rows as Array).size():
		var b: Ui2d = sc.rows[sel].ui
		b.play("select")
		b.play("active", false, -1.0, true)

func _bag_lr(_i: int, dir: int) -> void:
	var shown := _bag_visible()
	_bag_set_tab(int(shown[posmod(shown.find(_bag_tab) + dir, shown.size())]))

func _bag_touch(pos: Vector2) -> bool:
	var u: Ui2d = _top().L
	var so := u.pane("T_option_00")
	if so and so.visible and so.global_rect().grow(30).has_point(pos):
		_bag_sort_menu()
		return true
	var tabs := u.part("L_tab_00")
	for k in BAG_TABS.size():
		var p := tabs.pane("L_icon_%02d" % k) if tabs else null
		if p and p.visible and p.global_rect().grow(-110).has_point(pos):
			_bag_set_tab(k)
			return true
	# the L / R marks either side of the pockets step through them
	var sw := tabs.part("L_switch_h_00") if tabs else null
	if sw:
		for k in 2:
			var ic := sw.pane("P_icon_%02d" % k)
			if ic and ic.visible and ic.global_rect().grow(24).has_point(pos):
				_bag_lr(0, -1 if k == 0 else 1)
				return true
	var list := u.part("L_temochi_00")
	var party: Array = Save.data.get("party", [])
	if list:
		for i in party.size():
			var pane := list.pane("L_temochi_btn_%02d" % i)
			if pane and pane.global_rect().has_point(pos):
				if _bag_giving:
					_bag_give_to(i)
				elif _bag_using:
					_bag_use_on(i)
				return true
	# swipe-free scrolling: taps above / below the list page it
	var first: Ui2dPane = (_top().rows[0] as Dictionary).hit
	if first and _bag_ids.size() > BAG_ROWS:
		var r := first.global_rect()
		var lr: Ui2dPane = u.part("L_list_item_00").pane("S_scissor_00")
		if lr and lr.global_rect().has_point(pos) and not r.has_point(pos):
			pass
	return false

## Keys past the last / first visible row scroll the list.
func _bag_key_scroll(sel: int, d: int) -> bool:
	var n := mini(BAG_ROWS, _bag_ids.size())
	if (d > 0 and sel >= n - 1 and _bag_scroll + n < _bag_ids.size()) or (d < 0 and sel == 0 and _bag_scroll > 0):
		_bag_scroll_by(d)
		_bag_item = int(_bag_ids[_bag_scroll + sel])
		_bag_detail()
		return true
	return false

func _bag_scroll_by(d: int) -> void:
	var mx := maxi(0, _bag_ids.size() - BAG_ROWS)
	_bag_scroll = clampi(_bag_scroll + d, 0, mx)
	_bag_rows()

func _bag_use_on(i: int) -> void:
	var party: Array = Save.data.get("party", [])
	var p: Dictionary = party[i]
	var it := Save.item(_bag_item)
	var mx := int(Save.stats(p).hp)
	var msg := "It won't have any effect."
	var evo := BattleRules.item_evolution(p, _bag_item) if int(p.hp) > 0 else 0
	if evo > 0:
		Save.add_item(_bag_item, -1)
		sfx("PLAY_UI_COMMON_DECIDE")
		var fld = field
		close()
		RtBattle.evolve_now(fld, p, evo)
		return
	if int(it.get("revive", 0)) > 0 and int(p.hp) <= 0:
		p.hp = maxi(1, mx / 2)
		msg = "%s was revived!" % Save.display_name(p)
		Save.add_item(_bag_item, -1)
	elif int(it.get("heal", 0)) > 0 and int(p.hp) > 0 and int(p.hp) < mx:
		var before := int(p.hp)
		p.hp = mini(mx, int(p.hp) + int(it.heal))
		msg = "%s's HP was restored by %d points." % [Save.display_name(p), int(p.hp) - before]
		sfx("PLAY_UI_COMMON_RECOVERY")
		Save.add_item(_bag_item, -1)
	_bag_using = false
	_bag_fill_party(_top().L)
	var keep := _bag_item
	var bag: Dictionary = Save.data.get("bag", {})
	if int(bag.get(str(keep), 0)) <= 0:
		_bag_set_tab(_bag_tab)
	else:
		_bag_rows()
	_bag_detail(msg)

func _bag_fill_party(u: Ui2d) -> void:
	var save_L := L
	L = u
	_fill_party()
	L = save_L

# --- Pokémon summary (Z-A's status_top_00) ------------------------------------------------------------------
# Party along the top, the Pokémon (its icon for now) with name / level / types, and Z-A's four pages: info, moves,
# stats (the radar chart, drawn from the real stats) and the trainer memo.
const TYPE_INDEX := {"Normal": 0, "Fighting": 1, "Flying": 2, "Poison": 3, "Ground": 4, "Rock": 5, "Bug": 6,
	"Ghost": 7, "Steel": 8, "Fire": 9, "Water": 10, "Grass": 11, "Electric": 12, "Psychic": 13, "Ice": 14,
	"Dragon": 15, "Dark": 16, "Fairy": 17}
const TYPE_FILE := ["normal", "kakutou", "hikou", "doku", "jimen", "iwa", "mushi", "ghost", "hagane", "honoo", "mizu",
	"kusa", "denki", "esper", "koori", "dragon", "aku", "yousei"]
const RADAR_KEYS := ["hp", "atk", "def", "spe", "spd", "spa"]   # the chart's six corners, clockwise from the top

var _st_mon := 0
var _st_page := 0
var _radar: Node2D

## Z-A's type label (icon + name, 150 x 36: the size of cmn_type_text_00's picture), from the dummy_icon pack.
static func type_text_tex(t: String) -> Texture2D:
	var i := int(TYPE_INDEX.get(t, 0))
	return Ui2d.texture("dummy_icon", "grptxt_icon_type_text_%02d_%s_00^q" % [i, TYPE_FILE[i]])

## Z-A's status label (172 x 36, cmn_sick_text_00) for a status code, or null for none.
const SICK_FILE := {"psn": "doku", "tox": "dokudoku", "par": "mahi", "slp": "nemuri", "brn": "yakedo", "frz": "koori", "faint": "hinshi"}
static func sick_text_tex(st: String) -> Texture2D:
	if not SICK_FILE.has(st):
		return null
	return Ui2d.texture("dummy_icon", "grptxt_icon_sick_text_%s_00^q" % SICK_FILE[st])

## Z-A's small status icon (52 x 36, cmn_sick_00's picture), or null.
static func sick_icon_tex(st: String) -> Texture2D:
	if not SICK_FILE.has(st):
		return null
	return Ui2d.texture("dummy_icon", "grptxt_icon_sick_%s_00^q" % SICK_FILE[st])

static func type_tex(t: String) -> Texture2D:
	var i := int(TYPE_INDEX.get(t, 0))
	return Ui2d.texture("status", "grptxt_icon_type_%02d_%s_00^s" % [i, TYPE_FILE[i]])

func _status_open(mon := 0) -> void:
	var u := Ui2d.make("status", "status_top_00")
	var list := u.part("L_temochi_00")
	var party: Array = Save.data.get("party", [])
	var mons: Array = []
	for i in 6:
		var b: Ui2d = list.part("L_temochi_btn_00") if i == 0 else list.clone_part("L_temochi_btn_00", Vector2(84.0 * i, 0))
		mons.append(b)
		b.play("active", false, -1.0, true)
		if i < party.size():
			b.play("empty_not", false, -1.0, true)
			b.play("unselect", false, -1.0, true)
			set_icon(b.pane("P_icon_00"), poke_icon(int(party[i].dex)))
		else:
			b.play("empty", false, -1.0, true)
	list.play("ptn_num", false, float(clampi(party.size() - 1, 0, 5)), true)
	for n in ["L_cursor_00", "N_box_poke_00"]:
		var p := u.pane(n)
		if p:
			p.hide_pane()
	for n in ["N_left_00", "N_right_00", "N_visible_00"]:
		var p := list.pane(n)
		if p:
			p.hide_pane()
	var tabs := u.part("L_tab_icon_00")
	var rows: Array = []
	for k in 4:
		var ti := tabs.part("L_icon_tab_%02d" % k) if tabs else null
		if ti:
			ti.play("ptn_icon", false, float(k), true)
		rows.append({"ui": ti if ti else u, "hit": tabs.pane("L_icon_tab_%02d" % k) if tabs else null})
	var sw := tabs.part("L_tab_switch") if tabs else null
	if sw:
		sw.visible = false
	var sc := {"L": u, "rows": [], "sel": 0, "tap": func(_i): pass, "touch": _status_touch, "bg": true,
		"lr": func(_i, d): _status_mon(_st_mon + d), "tabs": rows, "mons": mons,
		"bar": {"title": -1, "items": [["button_b", "Back", _pop]]}}
	_push(sc)
	_st_page = 0
	_status_mon(mon)

func _status_touch(pos: Vector2) -> bool:
	var sc := _top()
	var party: Array = Save.data.get("party", [])
	for k in 4:
		var h: Ui2dPane = sc.tabs[k].hit
		if h and h.global_rect().grow(-6).has_point(pos):
			_status_page(k)
			return true
	for i in mini(6, party.size()):
		var b: Ui2d = sc.mons[i]
		var hp := b.pane("P_bg_00")
		if hp and hp.global_rect().has_point(pos):
			_status_mon(i)
			return true
	var u: Ui2d = sc.L
	if _st_page == 1:
		for k in 4:
			var sp := u.pane("L_skill_list_%02d" % k)
			if sp and sp.global_rect().has_point(pos):
				_status_move(k)
				return true
	return pos.y > 0.0     # anything else on this page does nothing (Back closes it)

func _status_page(k: int) -> void:
	if posmod(k, 4) != _st_page:
		sfx("PLAY_UI_COMMON_RADERCHART" if posmod(k, 4) == 2 else "PLAY_UI_COMMON_TAB")
	_st_page = posmod(k, 4)
	var sc := _top()
	var u: Ui2d = sc.L
	u.play("ptn_status", false, float(_st_page), true)
	for i in 4:
		var t: Ui2d = sc.tabs[i].ui
		t.play("active" if i == _st_page else "passive", false, -1.0, true)
	if _radar:
		_radar.visible = _st_page == 2

func _status_mon(i: int) -> void:
	var party: Array = Save.data.get("party", [])
	if party.is_empty():
		return
	if posmod(i, party.size()) != _st_mon and _top().has("mons"):
		sfx("PLAY_UI_COMMON_TAB_POKE")       # StatusPage::PlayTabPokeSound
	_st_mon = posmod(i, party.size())
	var sc := _top()
	var u: Ui2d = sc.L
	for k in mini(6, party.size()):
		(sc.mons[k] as Ui2d).play("select" if k == _st_mon else "unselect", false, -1.0, true)
	var p: Dictionary = party[_st_mon]
	var s := Save.sp(int(p.dex))
	var st := Save.stats(p)
	u.pane("T_nickname_00").text = Save.display_name(p)
	u.pane("T_lvl_00").text = "Lv. %d" % int(p.level)
	var types: Array = s.get("types", [])
	for k in 2:
		var tp := u.part("L_type_%02d" % k)
		if tp:
			tp.visible = k < types.size()
			if k < types.size():
				set_icon(tp.pane("P_type_text_00"), type_text_tex(String(types[k])))
	var g := u.part("L_seibetsu_00")
	if g:
		var gender := String(p.get("gender", "none"))
		g.visible = gender != "none"
		g.play("ptn_seibetsu", false, 0.0 if gender == "male" else 1.0, true)
	var rare := u.pane("P_rare_00")
	if rare:
		rare.p_visible = bool(p.get("shiny", false))
		rare.apply()
	var bs := u.pane("P_bspoke_00")
	if bs:
		bs.hide_pane()
	_status_model(u, p)
	for n in ["L_sick_00", "N_parent_00/L_lang_00"]:
		var hp := u.pane(n)
		if hp:
			hp.hide_pane()
	# page 0: info
	u.pane("T_dex_num_00").text = "%04d" % int(p.dex)
	u.pane("T_name_00").text = String(s.get("name", ""))
	var lo := Save.exp_for(int(p.dex), int(p.level))
	var hi := Save.exp_for(int(p.dex), int(p.level) + 1)
	var ex := int(p.get("exp", lo))
	u.pane("T_exp_num_00").text = commas(ex)
	u.pane("T_nextexp_num_00").text = commas(maxi(0, hi - ex))
	var eg := u.part("L_gauge_exp_00")
	if eg:
		_set_gauge(eg, float(ex - lo) / maxf(1.0, float(hi - lo)))
	u.pane("T_parent_name_00").text = String(Save.data.get("name", ""))
	u.pane("T_id_num_00").text = "%06d" % (int(Save.data.get("trainer_id", 0)) % 1000000)
	# the generation mark isn't used; the marking row shows (no marks set) without its edit window
	for n in ["L_gen_00", "L_mark_window_00"]:
		var hp := u.pane(n)
		if hp:
			hp.hide_pane()
	# size classification (StatusPage::SetSizeHeight): the height roll's bucket picks size_change's frame
	var sz := u.part("L_size_height_00")
	if sz:
		var roll := int(p.get("size", 128))
		var f := 0 if (roll >= 48 and roll < 208) else (2 if roll < 16 else (1 if roll < 48 else (3 if roll < 240 else 4)))
		sz.play("size_change", false, float(f), true)
	# the ball it was caught in (StatusPage::SetBallIcon)
	var bi := u.pane("P_icon_ball_00")
	if bi:
		bi.tex = item_icon(int(Save.item(int(p.get("ball", 4))).get("icon", -1)))
		bi.tex_lock = true
		bi.apply()
	# page 1: moves
	var mv: Array = p.get("moves", [])
	for k in 4:
		var b := u.part("L_skill_list_%02d" % k)
		if b == null:
			continue
		if k < mv.size():
			var m: Dictionary = Save.moves.get(str(int(mv[k].id)), {})
			b.play("empty_not", false, -1.0, true)
			b.play("unselect", false, -1.0, true)
			b.pane("T_skill_00").text = String(m.get("name", "?"))
			b.play("switch_type", false, float(TYPE_INDEX.get(String(m.get("type", "Normal")), 0)), true)
			b.play("plus_off", false, -1.0, true)
		else:
			b.play("empty", false, -1.0, true)
	for n in ["N_skill_guide_00", "A_skill_guide_00", "A_skill_guide_01", "N_skill_bg_00"]:
		var hp := u.pane(n)
		if hp:
			hp.hide_pane()
	_status_move(0)
	# page 2: stats + held item
	_status_radar(u, st, s)
	# held item (StatusPage::SetHeldItem): name, icon and the item's description, or "—" alone
	var it := int(p.get("item", 0))
	var ic := u.pane("P_item_icon_00")
	var t2 := u.pane("T_item_02")
	if it > 0:
		u.pane("T_item_01").text = String(Save.item(it).get("name", ""))
		if ic:
			ic.force_hidden = false
			ic.force_shown = true
			ic.tex = item_icon(int(Save.item(it).get("icon", -1)))
			ic.tex_lock = true
			ic.apply()
		if t2:
			t2.force_hidden = false
			t2.force_shown = true
			t2.text = String(Save.item(it).get("desc", ""))
			t2.apply()
	else:
		u.pane("T_item_01").text = Ui2d.msg("status.mstxt:msg_ui_status_pokemon_equip_02")
		for h in [ic, t2]:
			if h:
				h.force_hidden = true
				h.force_shown = false
				h.apply()
	var al := u.pane("A_item_00")
	if al:
		al.layout_align()
	# page 3: trainer memo
	var nat := Save.names.get("natures", []) as Array
	var nature := String(nat[int(p.nature)]) if int(p.nature) < nat.size() else ""
	u.pane("T_tmemo_00").text = "%s nature." % nature
	u.pane("T_tmemo_01").text = "Met in %s at Lv. %d." % [String(p.get("met", "Pallet Town")), int(p.get("met_level", p.level))]
	var abil: Array = s.get("abilities", [])
	u.pane("T_tmemo_02").text = "Ability: %s" % (String(abil[mini(int(p.get("ability", 0)), abil.size() - 1)]) if not abil.is_empty() else "—")
	_status_page(_st_page)

func _status_move(k: int) -> void:
	var u: Ui2d = _top().L
	var party: Array = Save.data.get("party", [])
	var mv: Array = (party[_st_mon] as Dictionary).get("moves", [])
	var info := u.pane("N_move_info_00")
	if k >= mv.size():
		if info:
			info.p_visible = false
			info.apply()
		return
	for i in 4:
		var b := u.part("L_skill_list_%02d" % i)
		if b and i < mv.size():
			b.play("select" if i == k else "unselect", false, -1.0, true)
	var m: Dictionary = Save.moves.get(str(int(mv[k].id)), {})
	if info:
		info.p_visible = true
		info.apply()
	var cls := u.part("L_class_00")
	if cls:
		cls.play("ptn_class", false, {"Physical": 0.0, "Special": 1.0, "Status": 2.0}.get(String(m.get("cat", "Status")), 2.0), true)
	u.pane("T_power_value_00").text = str(int(m.get("power", 0))) if int(m.get("power", 0)) > 0 else "—"
	u.pane("T_cd_00").text = "PP"
	u.pane("T_cd_value_00").text = "%d/%d" % [int(mv[k].get("pp", m.get("pp", 0))), int(m.get("pp", 0))]
	u.pane("T_waza_desc_00").text = String(m.get("desc", ""))

func _status_radar(u: Ui2d, st: Dictionary, s: Dictionary) -> void:
	var rc := u.part("L_radar_00")
	if rc == null:
		return
	for k in 6:
		var t := rc.pane("T_h_gstatus_%02d" % k)
		if t:
			t.text = "%s %d" % [Ui2d.msg(["box.mstxt:msg_ui_box_hp_00", "box.mstxt:msg_ui_box_atk", "box.mstxt:msg_ui_box_def",
				"box.mstxt:msg_ui_box_agi", "box.mstxt:msg_ui_box_spdef", "box.mstxt:msg_ui_box_spatk"][k]), int(st.get(RADAR_KEYS[k], 0))]
	for n in ["L_page_switch_00"]:
		var hp := u.pane(n)
		if hp:
			hp.hide_pane()
	var bg := rc.pane("P_chart_bg_00")
	if bg == null:
		return
	if _radar == null or not is_instance_valid(_radar):
		_radar = Radar.new()
		bg.add_child(_radar)
	var pts := PackedVector2Array()
	var base: Dictionary = s.get("stats", {})
	for k in 6:
		var v := rc.pane("N_vertex_%02d" % k)
		var corner := Vector2(v.p_pos.x, -v.p_pos.y) if v else Vector2.ZERO
		# the shape follows the species' base stats (Z-A's chart), 0..160 out to the corner
		var r := clampf(float(base.get(RADAR_KEYS[k], 50)) / 160.0, 0.06, 1.0)
		pts.append(corner * r)
	(_radar as Radar).pts = pts
	_radar.queue_redraw()

class Radar extends Node2D:
	var pts := PackedVector2Array()
	func _draw() -> void:
		if pts.size() < 3:
			return
		draw_colored_polygon(pts, Color(0.71, 0.84, 0.3, 0.75))
		var loop := pts.duplicate()
		loop.append(pts[0])
		draw_polyline(loop, Color(0.82, 0.95, 0.4), 3.0, true)

# --- the Pokémon's 3D model in the summary (Z-A's offscreen view) -------------------------------------------
var _mv: SubViewport
var _mv_sprite: Sprite2D
var _mv_model: Node3D
var _mv_key := ""

func _status_model(u: Ui2d, p: Dictionary) -> void:
	var off := u.pane("P_offscreen_00")
	if off:
		_model_in(off, int(p.dex), bool(p.get("shiny", false)), off.p_size.y / 640.0 * 1.15, Vector2(-60, 0))

## The Pokémon's 3D model drawn where a layout's offscreen / picture pane is.
func _model_in(off: Ui2dPane, dex: int, shiny: bool, scl: float, shift := Vector2.ZERO) -> void:
	off.force_hidden = true
	off.visible = false
	if _mv == null or not is_instance_valid(_mv):
		_mv = SubViewport.new()
		_mv.size = Vector2i(900, 640)
		_mv.transparent_bg = true
		_mv.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		_mv.own_world_3d = true
		add_child(_mv)
		var cam := Camera3D.new()
		cam.fov = 30.0
		cam.position = Vector3(0, 0.5, 3.1)
		cam.look_at_from_position(cam.position, Vector3(0, 0.45, 0))
		_mv.add_child(cam)
		var sun := DirectionalLight3D.new()
		sun.rotation_degrees = Vector3(-40, 30, 0)
		_mv.add_child(sun)
	if _mv_sprite == null or not is_instance_valid(_mv_sprite) or _mv_sprite.get_parent() != off.get_parent():
		if _mv_sprite and is_instance_valid(_mv_sprite):
			_mv_sprite.queue_free()
		_mv_sprite = Sprite2D.new()
		_mv_sprite.texture = _mv.get_texture()
		off.get_parent().add_child(_mv_sprite)
	_mv_sprite.visible = true
	_mv_sprite.position = off.position + shift
	_mv_sprite.scale = Vector2.ONE * scl
	var key := ModelCache.key_for(dex, 0, shiny)
	if key == _mv_key:
		return
	_mv_key = key
	if _mv_model and is_instance_valid(_mv_model):
		_mv_model.queue_free()
		_mv_model = null
	var path: String = await ModelCache.fetch(key)
	if path == "" or key != _mv_key or not is_instance_valid(_mv):
		return
	var pm := PokemonModel.new()
	_mv.add_child(pm)
	if not pm.load_model(path):
		pm.queue_free()
		return
	var b := pm.visible_aabb()
	var s := 0.9 / maxf(maxf(b.size.y, b.size.x), 0.001)
	pm.scale = Vector3.ONE * s
	pm.position = Vector3(-(b.position.x + b.size.x * 0.5) * s, -b.position.y * s, 0)
	pm.rotation.y = deg_to_rad(20.0)
	pm.play("field_00" if pm.motions().has("field_00") else "battle_00")
	_mv_model = pm

# --- Pokédex (Z-A's pokedex_list) ---------------------------------------------------------------------------
# Z-A's grid of cards, 7 x 5 a page, over Kanto's 151 (more regions come later); seen / caught counters at the top.
const DEX_MAX := 151
const DEX_COLS := 7
const DEX_PAGE := 35

var _dex_page := 0

func _dex_open() -> void:
	var u := Ui2d.make("pokedex_list", "pokedex_list")
	var sp := u.part("L_scroll_00")
	var cards: Array = []
	for i in DEX_PAGE:
		var off := Vector2(122.0 * (i % DEX_COLS), 162.0 * (i / DEX_COLS))
		var b: Ui2d = sp.part("L_button_item_00") if i == 0 else sp.clone_part("L_button_item_00", off)
		cards.append({"ui": b, "hit": b.pane("P_base_00")})
	for n in ["L_cursor_00", "N_context", "N_empty_00"]:
		var p := u.pane(n)
		if p:
			p.hide_pane()
	var mt := u.part("L_mode_tab_00")
	if mt:
		mt.pane("T_h_select_00").text = "Kanto Pokédex"
		for n in ["T_h_select_01", "L_i_key_00", "L_i_key_01"]:
			var p := mt.pane(n)
			if p:
				p.hide_pane()
	var sb := sp.pane("L_scrollbar_00")
	if sb:
		sb.hide_pane()
	var seen: Array = Save.data.get("seen", [])
	var caught: Array = Save.data.get("caught", [])
	for k in 2:
		var c := u.part("L_counter_%02d" % k)
		if c:
			c.pane("T_v_find_00").text = str((seen if k == 0 else caught).size())
			c.play("switch_icon", false, float(k), true)
	# the card list is a UI kit grid (7 across): arrows move in it, stopping at its sides; past the top / bottom row the
	# page turns (the cursor keeps its column)
	var sc := {"L": u, "rows": cards, "sel": 0, "tap": _dex_tap, "bg": true, "dex": true,
		"cols": DEX_COLS, "loop": [ZaUiGrid.STOP, ZaUiGrid.STOP], "scroll": _dex_scroll,
		"usable": func(i: int) -> bool: return i < cards.size() and (cards[i].ui as Ui2d).visible,
		"bar": {"title": -1, "items": [["button_b", "Back", _pop]]}}
	sc["on_focus"] = func(k: int): _dex_info(_dex_at(_dex_page * DEX_PAGE + k))
	# + (key plus / pad Start) or a tap on the sort corner: Z-A's six orders (msg_ui_pokedex_list_sort_00..05)
	sc["plus"] = _dex_sort_menu
	sc["touch"] = func(pos: Vector2) -> bool:
		for n in ["T_sort_00", "A_sort_00"]:
			var p := u.pane(n)
			if p and p.visible and p.global_rect().grow(24).has_point(pos):
				_dex_sort_menu()
				return true
		return false
	# the sort label is Z-A's own; the picked Pokémon's number and name go in Z-A's race plate (pokedex_race_00)
	var st := u.pane("T_sort_00")
	_dex_order = []
	if st:
		st.text = Ui2d.msg("pokedex.mstxt:msg_ui_pokedex_list_sort_%02d" % int(Save.data.get("dex_sort", 0)))
		if u.pane("A_sort_00"):
			u.pane("A_sort_00").layout_align()
	var race := Ui2d.make("pokedex_list", "pokedex_race_00")
	race.name = "Race"
	race.position = Vector2(-500.0, -330.0)     # over the left half, where the 3D Pokémon stands
	for n in ["N_pos_icon_00", "P_icon_dex_00", "N_mark_00"]:
		var hp := race.pane(n)
		if hp:
			hp.hide_pane()
	u.add_child(race)
	_push(sc)
	_dex_set_page(0)

## The list order (PokedexUi::SetSortText's seven orders; the six in the text table): number, name A-Z, weight heavy / light
## first, height tall / short first. Entries never seen have no name, height or weight to sort by: they keep number order
## after the known ones (our choice; Z-A's list only shows registered Pokémon in those orders).
var _dex_order: Array = []

func _dex_at(i: int) -> int:
	if _dex_order.is_empty():
		_dex_sort(int(Save.data.get("dex_sort", 0)))
	return int(_dex_order[i]) if i >= 0 and i < _dex_order.size() else 0

func _dex_sort(order: int) -> void:
	var seen: Array = Save.data.get("seen", [])
	var caught: Array = Save.data.get("caught", [])
	var known: Array = []
	var rest: Array = []
	for d in range(1, DEX_MAX + 1):
		(known if (seen.has(d) or caught.has(d)) else rest).append(d)
	if order > 0:
		var key := func(d: int):
			var e := Save.sp(d)
			match order:
				1: return String(e.get("name", ""))
				2, 3: return float(e.get("weight", 0))
				_: return float(e.get("height", 0))
		known.sort_custom(func(a, b):
			var ka = key.call(a)
			var kb = key.call(b)
			if ka == kb:
				return a < b
			return (ka > kb) if order in [2, 4] else (ka < kb))
	_dex_order = known + rest if order > 0 else range(1, DEX_MAX + 1)

func _dex_sort_menu() -> void:
	var u: Ui2d = _top().L
	var labels: Array = []
	for k in 6:
		labels.append(Ui2d.msg("pokedex.mstxt:msg_ui_pokedex_list_sort_%02d" % k))
	var st := u.pane("T_sort_00")
	var at := st.global_position + Vector2(-260.0, 30.0) if st else Vector2(W * 0.5, H * 0.3)
	_ctx = ZaContextMenu.open(stage, at, labels, 0)
	var k: int = await _ctx.chosen
	_ctx = null
	if k < 0 or _screens.is_empty() or not _top().has("dex"):
		return
	Save.data["dex_sort"] = k
	_dex_sort(k)
	sfx("PLAY_UI_COMMON_SORT_COMPLETION")
	if st:
		st.text = labels[k]
	var al := u.pane("A_sort_00")              # PokedexUi::RefreshSortAlignment
	if al:
		al.layout_align()
	_dex_page = 0
	_dex_set_page(0)

func _dex_scroll(sel: int, d: int) -> bool:
	var pages := int(ceil(DEX_MAX / float(DEX_PAGE)))
	if d > 0 and sel + DEX_COLS >= DEX_PAGE and _dex_page + 1 < pages:
		_dex_set_page(_dex_page + 1)
		var col := sel % DEX_COLS
		var sc := _top()
		while col > 0 and not (sc.rows[col].ui as Ui2d).visible:
			col -= 1
		_focus(col, false, true)
		return true
	if d < 0 and sel < DEX_COLS and _dex_page > 0:
		_dex_set_page(_dex_page - 1)
		_focus(sel + DEX_PAGE - DEX_COLS, false, true)
		return true
	return false

func _dex_set_page(pg: int) -> void:
	var pages := int(ceil(DEX_MAX / float(DEX_PAGE)))
	if posmod(pg, pages) != _dex_page:
		sfx("PLAY_UI_PAGE_SCROLL")
	_dex_page = posmod(pg, pages)
	var sc := _top()
	var seen: Array = Save.data.get("seen", [])
	var caught: Array = Save.data.get("caught", [])
	for i in DEX_PAGE:
		var b: Ui2d = sc.rows[i].ui
		var dex := _dex_at(_dex_page * DEX_PAGE + i)
		b.visible = dex > 0
		if not b.visible:
			continue
		var known := seen.has(dex) or caught.has(dex)
		b.play("empty_not", false, -1.0, true)
		b.play("unselect", false, -1.0, true)
		b.pane("T_dexnum_00").text = "%04d" % dex
		# seen: the icon (Z-A's N_vis_pk_00); never seen: Z-A's "?" card
		var vis := b.pane("N_vis_pk_00")
		var ic := b.pane("P_i_poke_01")
		if vis and ic:
			if not ic.has_meta("unknown_tex"):
				ic.set_meta("unknown_tex", ic.tex)      # Z-A's "?" picture
			vis.force_shown = true
			vis.apply()
		var q := b.pane("N_vis_pk_02")
		if q:
			q.force_hidden = true
			q.apply()
			ic.tex = poke_icon(dex) if known else ic.get_meta("unknown_tex")
			ic.tex_lock = true
			ic.apply()
		var got := b.pane("N_find_get_sel_00")
		if got:
			got.p_visible = caught.has(dex)
			got.apply()
		var nw := b.pane("L_new_00")
		if nw:
			nw.hide_pane()
	_focus(0, true)

func _dex_info(dex: int) -> void:
	var u: Ui2d = _top().L
	var race: Ui2d = u.get_node_or_null("Race")
	var t: Ui2dPane = race.pane("T_race_00") if race else null
	if t == null or dex > DEX_MAX:
		return
	var num := race.pane("T_dexnum_v_00")
	if num:
		num.text = "%04d" % dex
	var seen: Array = Save.data.get("seen", [])
	var caught: Array = Save.data.get("caught", [])
	var nd := u.pane("P_no_data_00")
	if seen.has(dex) or caught.has(dex):
		var s := Save.sp(dex)
		t.text = String(s.get("name", ""))
		if nd:
			_model_in(nd, dex, false, 1.6)
	else:
		t.text = "???"
		if nd:
			nd.force_hidden = false
			nd.apply()
			if _mv_sprite and is_instance_valid(_mv_sprite):
				_mv_sprite.visible = false

## A on a registered entry opens its page (PokedexDetailPage); unseen ones can't be opened.
func _dex_tap(i: int) -> void:
	var dex := _dex_at(_dex_page * DEX_PAGE + i)
	var seen: Array = Save.data.get("seen", [])
	var caught: Array = Save.data.get("caught", [])
	if not (seen.has(dex) or caught.has(dex)):
		sfx("PLAY_UI_COMMON_BEEP")
		return
	sfx("PLAY_UI_COMMON_DECIDE")
	_dex_detail(dex)

# --- Pokédex entry page (Z-A's pokedex_detail: PokedexDetailPage::RefreshEntry) ------------------------------------
var _dexd := 0

func _dex_known() -> Array:
	var out: Array = []
	var seen: Array = Save.data.get("seen", [])
	var caught: Array = Save.data.get("caught", [])
	for k in DEX_MAX:
		if seen.has(k + 1) or caught.has(k + 1):
			out.append(k + 1)
	return out

func _dex_detail(dex: int) -> void:
	_dexd = dex
	var u := Ui2d.make("pokedex_top", "pokedex_detail")
	for n in ["N_form_name_00", "N_inout_01", "P_empty_00", "N_switch_mode_00"]:
		var hp := u.pane(n)
		if hp:
			hp.hide_pane()
	var sc := {"L": u, "rows": [], "sel": 0, "tap": func(_i): pass, "bg": true, "grab": _dex_detail_grab,
		"touch": _dex_detail_touch, "back": _dex_detail_back,
		"bar": {"title": -1, "items": [["button_y", Ui2d.msg("pokedex.mstxt:pokedex_05_19"), func(): _dex_habitat(_dexd)],
			["button_b", Ui2d.msg("pokedex.mstxt:pokedex_05_16"), _dex_detail_back]]}}
	_push(sc)
	u.play("ptn_dex", false, 0.0, true)
	u.play("ptn_icon", false, 0.0, true)
	_dex_detail_fill(u, dex)

func _dex_detail_fill(u: Ui2d, dex: int) -> void:
	var s := Save.sp(dex)
	var caught: Array = Save.data.get("caught", [])
	var num := u.pane("T_dexnum_v_00")
	if num:
		num.text = ("%04d" if dex > 999 else "%03d") % dex
	var al := u.pane("A_dexnum_00")
	if al:
		al.layout_align()
	var t := u.pane("T_race_00")
	if t:
		t.text = String(s.get("name", ""))
	# gender marks: the possible ones lit, the others empty (genderless: both empty)
	var g := int(s.get("gender", -1))
	if g == 127:                 # species Scarlet lacks carry the 0-254 ratio: 127 = half and half
		g = 50
	for k in 2:
		var can := g >= 0 and (g < 100 if k == 0 else g > 0)
		for n in ([["P_i_male_00", true], ["P_empty_m_00", false]] if k == 0 else [["P_i_female_00", true], ["P_empty_f_00", false]]):
			var hp := u.pane(String(n[0]))
			if hp:
				hp.force_hidden = can != bool(n[1])
				hp.apply()
	var types: Array = s.get("types", [])
	for k in 2:
		var tp := u.part("L_type_%02d" % k)
		var tpp := u.pane("L_type_%02d" % k)
		if tpp:
			tpp.force_hidden = k >= types.size()
			tpp.apply()
		if tp and k < types.size():
			var pic := tp.pane("P_type_text_00")
			var tex := type_text_tex(String(types[k]))
			if pic and tex:
				set_icon(pic, tex)
	var known := caught.has(dex)
	# height is stored in cm, weight in 100 g; species Scarlet lacks have neither (nor an entry): the height comes
	# from the battle data, the rest shows a dash
	var h := float(s.get("height", 0)) / 100.0
	if h <= 0.0:
		BattleRules.init()
		h = float(BattleRules.species.get(str(dex), {}).get("h", 0))
	var wkg := float(s.get("weight", 0)) / 10.0
	var hh := u.pane("T_h_max_00")
	if hh:
		hh.text = ("%.1f m" % h if h > 0.0 else "— m") if known else "??? m"
	var ww := u.pane("T_w_max_00")
	if ww:
		ww.text = ("%.1f kg" % wkg if wkg > 0.0 else "— kg") if known else "??? kg"
	var d := u.pane("T_detail_00")
	if d:
		var en := String(s.get("entry", ""))
		d.text = en.replace("\n", " ") if known and not en.begins_with("[VAR") else " "
	# the 3D Pokémon on the right half
	var anchor := u.pane("N_keep_00")
	if anchor:
		_mv_key = ""
		_model_in(anchor, dex, false, 1.7, Vector2(400, 40))

## L / R or the arrows: the previous / next registered Pokémon.
func _dex_detail_step(d: int) -> void:
	var known := _dex_known()
	var i := known.find(_dexd)
	if known.size() < 2 or i < 0:
		return
	_dexd = int(known[posmod(i + d, known.size())])
	sfx("PLAY_UI_COMMON_TAB_POKE")
	_dex_detail_fill(_top().L, _dexd)

func _dex_detail_grab(e: InputEvent) -> bool:
	if e.is_action_pressed("ui_left") or e.is_action_pressed("ui_right"):
		_dex_detail_step(1 if e.is_action_pressed("ui_right") else -1)
		return true
	if e is InputEventJoypadButton and (e as InputEventJoypadButton).pressed and (e as InputEventJoypadButton).button_index == JOY_BUTTON_Y:
		_dex_habitat(_dexd)
		return true
	if e is InputEventKey and (e as InputEventKey).pressed and not (e as InputEventKey).echo and (e as InputEventKey).keycode == KEY_Y:
		_dex_habitat(_dexd)
		return true
	return false

func _dex_detail_touch(pos: Vector2) -> bool:
	var u: Ui2d = _top().L
	for k in [[ "L_i_key_02", -1], ["L_i_key_03", 1]]:
		var hp := u.pane(String(k[0]))
		if hp and hp.is_visible_in_tree() and hp.global_rect().has_point(pos):
			_dex_detail_step(int(k[1]))
			return true
	return true

func _dex_detail_back() -> void:
	var sc := _top()
	sc.erase("back")
	_pop()
	# back on the list: its 3D Pokémon and plate show the one you left on
	_mv_key = ""
	var lsc := _top()
	if lsc.has("dex"):
		var k := int(lsc.get("sel", 0))
		_dex_info(_dex_at(_dex_page * DEX_PAGE + k))

# --- Habitat (Z-A's pokedex_distribution: PokedexMapPage::Refresh) --------------------------------------------------
# Z-A's habitat map frame with our region's map in it and its zone marks (pokedex_distribution_zone_00, "active") where
# the Pokémon lives: routes (land + water tables), towns' water and cave floors. Nowhere = "Habitat unknown."
func _dex_habitat(dex: int) -> void:
	var u := Ui2d.make("pokedex_top", "pokedex_distribution")
	u.play("ptn_dex", false, 0.0, true)
	for n in ["N_ptn_dex_01", "N_unique_00", "N_sa_dex_00", "N_weather_00", "N_ptn_sa_00", "N_ptn_nor_00"]:
		var hp := u.pane(n)
		if hp:
			hp.hide_pane()
	var sa := u.pane("N_ptn_sa_01")
	if sa:
		sa.force_hidden = false
		sa.force_shown = true
		sa.apply()
		for c in sa.get_children():
			if c is Ui2dPane:
				(c as Ui2dPane).hide_pane()
	var mp := u.part("L_map_00")
	var info: Dictionary = field.map_info() if field and field.has_method("map_info") else {}
	var reg: Array = info.get("region", [])
	if mp:
		var sw := mp.pane("N_onoff_switch_00")
		if sw:
			sw.hide_pane()
		var base := mp.pane("P_mbase_00")
		var img := String(info.get("image", ""))
		if base and img != "" and ResourceLoader.exists(img):
			set_icon(base, load(img))
		# day / night as the species appears (Legends Arceus' time limits, la_time.json)
		var lt: Array = Ui2d.load_json("res://data/la_time.json").get(str(dex), [])
		var hr := int(Time.get_time_dict_from_system().hour)
		var night: bool = hr >= 20 or hr < 4
		var st := "night" if night else "day"
		if lt.size() == 4:
			if float(lt[3]) > 0.0 and float(lt[0]) + float(lt[1]) + float(lt[2]) == 0.0:
				st = "only_night"
			elif float(lt[3]) == 0.0:
				st = "only_day"
		mp.play(st, false, -1.0, true)
	var spots := _dex_spots(dex)
	var marks := 0
	if not reg.is_empty() and sa:
		var x0 := float(reg[0]); var x1 := float(reg[1]); var z0 := float(reg[2]); var z1 := float(reg[3])
		for sp in spots:
			var off := Vector2(((float(sp[0]) - x0) / (x1 - x0) - 0.5) * 940.0, ((float(sp[1]) - z0) / (z1 - z0) - 0.5) * 940.0)
			var mk: Ui2d = u.clone_part("L_w_a0601_w01", off)
			if mk == null:
				break
			(mk.get_parent() as Node2D).scale = Vector2(0.42, 0.42)
			mk.play("active", false, -1.0, true)
			mk.play_keep()
			marks += 1
	var nf := u.pane("N_no_find_00")
	if nf:
		nf.force_hidden = marks > 0
		nf.apply()
	var race := Ui2d.make("pokedex_list", "pokedex_race_00")
	race.position = Vector2(-500.0, -330.0)
	for n in ["N_pos_icon_00", "P_icon_dex_00", "N_mark_00"]:
		var hp := race.pane(n)
		if hp:
			hp.hide_pane()
	u.add_child(race)
	var rn := race.pane("T_race_00")
	if rn:
		rn.text = String(Save.sp(dex).get("name", ""))
	var rv := race.pane("T_dexnum_v_00")
	if rv:
		rv.text = "%04d" % dex
	_push({"L": u, "rows": [], "sel": 0, "tap": func(_i): pass, "bg": true, "touch": func(_p): return true,
		"bar": {"title": -1, "items": [["button_b", Ui2d.msg("pokedex.mstxt:pokedex_05_16"), _pop]]}})
	sfx("PLAY_UI_COMMON_PAGE_SWTICH")

## Where a species lives in the world, as [x, z] points: each route's middle, each town's water, each cave entrance.
func _dex_spots(dex: int) -> Array:
	var out: Array = []
	var lay := Ui2d.load_json("res://assets/sv/world_layout.json")
	var has := func(tbl) -> bool:
		for w in (tbl if tbl is Array else []):
			if int(w.get("dex", 0)) == dex:
				return true
		return false
	var routes: Dictionary = lay.get("routes", {})
	for k in routes:
		var r: Dictionary = routes[k]
		if has.call(r.get("wild", [])) or has.call(r.get("surf", [])):
			var pts: Array = r.get("pts", [])
			if pts.is_empty():
				continue
			var c := Vector2.ZERO
			for p in pts:
				c += Vector2(float(p[0]), float(p[1]))
			out.append([c.x / pts.size(), c.y / pts.size()])
	var towns: Dictionary = lay.get("surf_towns", {})
	for k in towns:
		var tw: Dictionary = towns[k]
		if has.call(tw.get("wild", [])) and tw.has("at"):
			var at: Array = tw.at
			out.append([float(at[0]), float(at[at.size() - 1])])
	var caves := Ui2d.load_json("res://data/kanto/caves.json")
	for k in caves:
		var cv: Dictionary = caves[k]
		var found := false
		for f in (cv.get("floors", {}) as Dictionary).values():
			if has.call((f as Dictionary).get("wild", [])):
				found = true
		var ents: Array = cv.get("entrances", [])
		if found and not ents.is_empty():
			var wpos: Array = ents[0].world
			out.append([float(wpos[0]), float(wpos[2])])
	return out

# --- Map (Z-A's map_top_00) ---------------------------------------------------------------------------------
# Z-A's frame (header, zoom gauge, weather, player marker) over our town map (assets/sv/<town>/map.png); drag to pan.
var _map_sprite: Sprite2D
var _map_marker: Ui2dPane
var _map_fp := Vector2.ZERO

func _map_open() -> void:
	var u := Ui2d.make("map", "map_top_00")
	for n in ["N_map_name_00", "N_zone_00", "N_dungeon_all_00", "L_info_poke_00", "L_info_guide_00", "L_center_00",
			"N_comp_on_of_00", "N_holov_00", "N_shop_00", "N_passage_00", "N_dim_00", "N_zone_btl_00", "N_zone_wild_00",
			"N_cafe_00", "N_building_00", "N_quest_sub_00", "N_poke_mark_00", "N_quest_dim_00",
			"N_quest_main_00", "N_guide_00", "N_pin_00"]:
		var p := u.pane(n)
		if p:
			p.hide_pane()
	var holder := Node2D.new()
	stage.add_child(holder)
	var sea := ColorRect.new()                        # past the map's edges: open sea, not the field behind
	sea.color = Color8(128, 182, 214)
	sea.position = Vector2(-200, -200)
	sea.size = Vector2(2320, 1480)
	sea.mouse_filter = Control.MOUSE_FILTER_IGNORE
	holder.add_child(sea)
	_map_sprite = Sprite2D.new()
	# the field's own map (sv_world: the Kanto map from tools/kanto_map.py), else Pallet's
	var info: Dictionary = field.map_info() if field and field.has_method("map_info") else {}
	var img := String(info.get("image", "res://assets/sv/pallet/map.png"))
	if ResourceLoader.exists(img):
		_map_sprite.texture = load(img)
	holder.add_child(_map_sprite)
	var sc := {"L": u, "rows": [], "sel": 0, "tap": func(_i): pass, "touch": _map_touch,
		"drag": _map_drag, "extra": holder, "bar": {"title": -1, "items": [["button_b", "Back", _pop]]}}
	_push(sc)
	# the map fills the screen: 1080 tall at the town's scale, centred on you
	var tex := _map_sprite.texture
	var reg: Array = info.get("region", [])
	if not reg.is_empty() or (field and "P" in field and not (field.P as Dictionary).is_empty()):
		if reg.is_empty():
			reg = field.P.region
		var fp: Vector3 = field.pos
		if String(field.get("inside")) != "":
			for h in field.L.houses:
				if String(h.key) == String(field.inside):
					fp = Vector3(float(h.door[0]), 0, float(h.door[1]))
		if tex:
			_map_fp = Vector2((fp.x - float(reg[0])) / (float(reg[1]) - float(reg[0])) * tex.get_width(),
				(fp.z - float(reg[2])) / (float(reg[3]) - float(reg[2])) * tex.get_height())
	elif tex:
		_map_fp = Vector2(tex.get_width(), tex.get_height()) * 0.5
	if tex:
		var s := 1700.0 / float(tex.get_height())
		_map_sprite.scale = Vector2(s, s)
		_map_sprite.centered = false
		_map_sprite.position = Vector2(960, 540) - _map_fp * s
	_map_marker = u.pane("L_player_00")
	_map_place_marker()
	_map_player_turn(u)
	# the cursor sits in the middle of the screen and the map moves under it, as in Z-A
	var cur := u.part("L_cursor_00")
	var cp := u.pane("L_cursor_00")
	if cur and cp:
		cp.force_hidden = false
		cp.force_shown = true
		cp.apply()
		var g := cur.pane("N_guide_01")
		if g:
			g.hide_pane()
		cur.play("switch_normal", false, -1.0, true)
		cur.play("in")
		cur.play("keep", true)
	_fly_marks.clear()
	_map_fly_sel = -1
	if tex and not reg.is_empty() and not fly_points.is_empty():
		# fly points = Z-A's Pokémon Center icons (map_icon_center_00) with their names, in their fly state
		var cn := u.pane("N_center_00")
		if cn:
			cn.force_hidden = false
			cn.force_shown = true
			cn.apply()
		for i in fly_points.size():
			var pp: Array = fly_points[i].pos
			var at := Vector2((float(pp[0]) - float(reg[0])) / (float(reg[1]) - float(reg[0])) * tex.get_width(),
				(float(pp[2]) - float(reg[2])) / (float(reg[3]) - float(reg[2])) * tex.get_height())
			var mk: Ui2d = u.clone_part("L_center_00", Vector2.ZERO)
			if mk == null:
				break
			var t := mk.pane("T_name_00")
			if t:
				t.text = String(fly_points[i].name)
			mk.play("active", false, -1.0, true)
			mk.play("fly_onoff", false, 1.0, true)
			mk.play("unselect", false, -1.0, true)
			mk.play("in")
			mk.play_keep()
			_fly_marks.append({"u": mk, "at": at})
		_map_place_marks()
		sc["grab"] = _map_grab

var _map_fly_sel := -1

## The map position (texture pixels) on screen, in the layout's own coordinates.
func _map_screen_at(at: Vector2) -> Vector2:
	return _map_sprite.position + at * _map_sprite.scale

func _map_place_marks() -> void:
	for m in _fly_marks:
		var mk: Ui2d = m.u
		var holder := mk.get_parent() as Node2D
		var par := holder.get_parent() as Node2D
		holder.position = par.get_global_transform().affine_inverse() * (stage.get_global_transform() * _map_screen_at(m.at))

## MapUi::SetPlayerRotation: the arrow at your heading ("rotate_icon"), the view cone at the camera's ("rotate_camera");
## the map is north-up, so no map rotation is added.
func _map_player_turn(u: Ui2d) -> void:
	var pl := u.part("L_player_00")
	if pl == null or field == null:
		return
	var hd := rad_to_deg(float(field.get("heading"))) if field.get("heading") != null else 180.0
	pl.play("rotate_icon", false, fposmod(360.0 - hd, 360.0), true)
	var c = field.get("cam")
	if c is Camera3D:
		var fwd := -(c as Camera3D).global_transform.basis.z
		var b := rad_to_deg(atan2(fwd.x, -fwd.z))
		pl.play("rotate_camera", false, fposmod(90.0 + b, 360.0), true)

## Fly mode: a tap on a town's icon moves the cursor onto it (the map slides it to the middle) and selects it; a tap on
## the selected one, or A, opens Z-A's "Travel Here / Cancel" menu.
func _map_touch(pos: Vector2) -> bool:
	if _fly_marks.is_empty():
		return true
	var best := -1
	var bd := 70.0 * stage.scale.x
	for i in _fly_marks.size():
		var mk: Ui2d = _fly_marks[i].u
		var d := (mk.get_parent() as Node2D).get_global_transform().origin.distance_to(pos)
		var t := mk.pane("T_name_00")
		if t and t.global_rect().grow(10).has_point(pos):
			d = 0.0
		if d < bd:
			bd = d
			best = i
	if best < 0:
		return true
	if best == _map_fly_sel:
		_map_fly_ask()
	else:
		_map_fly_focus(best)
	return true

func _map_fly_focus(i: int) -> void:
	if _map_fly_sel >= 0:
		(_fly_marks[_map_fly_sel].u as Ui2d).play("unselect", false, -1.0, true)
	_map_fly_sel = i
	var mk: Ui2d = _fly_marks[i].u
	mk.play("select", false, -1.0, true)
	mk.play("key_select")
	sfx("PLAY_UI_COMMON_SELECT")
	var tw := create_tween()
	var to: Vector2 = _map_sprite.position + (Vector2(960, 540) - _map_screen_at(_fly_marks[i].at))
	tw.tween_method(func(v: Vector2):
		_map_sprite.position = v
		_map_place_marker()
		_map_place_marks(), _map_sprite.position, to, 0.18)
	var cur := _top().L.part("L_cursor_00") as Ui2d
	if cur:
		cur.play("select")

func _map_fly_ask() -> void:
	if _map_fly_sel < 0 or _ctx:
		return
	sfx("PLAY_UI_COMMON_DECIDE")
	var labels := [Ui2d.msg("map.mstxt:map_03_04"), Ui2d.msg("map.mstxt:map_03_08")]
	_ctx = ZaContextMenu.open(stage, Vector2(1010, 560), labels, 0)
	var k: int = await _ctx.chosen
	_ctx = null
	if k == 0:
		picked = _map_fly_sel
		sfx_or("PLAY_UI_MAP_WARP", "PLAY_UI_COMMON_DECIDE")
		close()

func _map_grab(e: InputEvent) -> bool:
	if _ctx or _fly_marks.is_empty():
		return false
	if e.is_action_pressed("ui_accept"):
		if _map_fly_sel < 0:
			_map_fly_focus(_map_nearest())
		else:
			_map_fly_ask()
		return true
	for d in [["ui_left", Vector2.LEFT], ["ui_right", Vector2.RIGHT], ["ui_up", Vector2.UP], ["ui_down", Vector2.DOWN]]:
		if e.is_action_pressed(d[0]):
			var nx := _map_next(d[1])
			if nx >= 0:
				_map_fly_focus(nx)
			return true
	return false

## The town nearest the cursor (the middle of the screen).
func _map_nearest() -> int:
	var best := 0
	var bd := INF
	for i in _fly_marks.size():
		var d := _map_screen_at(_fly_marks[i].at).distance_to(Vector2(960, 540))
		if d < bd:
			bd = d
			best = i
	return best

## The nearest town roughly in a direction from the selected one (pad / arrows).
func _map_next(dir: Vector2) -> int:
	var from := _map_screen_at(_fly_marks[_map_fly_sel].at) if _map_fly_sel >= 0 else Vector2(960, 540)
	var best := -1
	var bs := INF
	for i in _fly_marks.size():
		if i == _map_fly_sel:
			continue
		var v := _map_screen_at(_fly_marks[i].at) - from
		var along := v.dot(dir)
		var side := absf(v.dot(Vector2(-dir.y, dir.x)))
		if along <= 1.0 or side > along * 1.5:
			continue
		var score := along + 2.0 * side
		if score < bs:
			bs = score
			best = i
	return best

func _map_place_marker() -> void:
	if _map_marker == null or _map_sprite == null or _map_sprite.texture == null:
		return
	var at := _map_sprite.position + _map_fp * _map_sprite.scale
	# the marker's parent (N_pos_01) sits at the layout's centre
	var par := _map_marker.get_parent() as Node2D
	var local := par.get_global_transform().affine_inverse() * (stage.get_global_transform() * at)
	_map_marker.p_pos = Vector3(local.x, -local.y, 0)
	_map_marker.apply()

func _map_drag(rel: Vector2) -> void:
	if _map_sprite == null:
		return
	_map_sprite.position += rel / stage.scale.x
	_map_place_marker()
	_map_place_marks()

# --- Trainer Card (Z-A's player_select_confirm_00) ----------------------------------------------------------
func _card_open() -> void:
	var u := Ui2d.make("player_select", "player_select_confirm_00")
	var d := Save.data
	u.pane("T_heading_00").text = "Trainer Card"
	u.pane("T_h_lang_00").text = "Name"
	u.pane("T_v_lang_00").text = String(d.get("name", ""))
	u.pane("T_h_name_00").text = "Play Time"
	u.pane("T_v_name_00").text = Save.play_time()
	u.pane("T_notice_00").text = "Money  ₽%s" % commas(int(d.get("money", 0)))
	var lines := ["Pokédex  %d caught · %d seen" % [(d.get("caught", []) as Array).size(), (d.get("seen", []) as Array).size()],
		"Badges  %d" % (d.get("badges", []) as Array).size()]
	var rows: Array = []
	for k in 2:
		var b := u.part("L_btn_%02d" % [1, 2][k])
		if b:
			var t := b.pane("T_heading_00")
			if t:
				t.text = String(lines[k])
			rows.append(b)
	for n in ["N_opguide_00", "L_cmn_cursor_00", "L_btn_00", "P_title_text_00", "P_title_text_01", "P_title_sl_00"]:
		var p := u.pane(n)
		if p:
			p.hide_pane()
	var off := u.pane("P_off_screen_00")
	var sc := {"L": u, "rows": [], "sel": 0, "tap": func(_i): pass, "bg": true, "dex": true,
		"bar": {"title": -1, "items": [["button_b", "Back", _pop]]}}
	_push(sc)
	for r in rows:
		(r as Ui2d).play("active", false, -1.0, true)
		(r as Ui2d).play("unselect", false, -1.0, true)
	if off:
		_player_in(off)

## Your own 3D trainer (Scarlet's player model) where the layout's offscreen picture is.
func _player_in(off: Ui2dPane) -> void:
	off.force_hidden = true
	off.visible = false
	var who := "player2_girl" if String(Save.data.get("gender", "boy")) == "girl" else "player2_boy"
	var model: Node3D = SvAssets.scene(who) if SvAssets.has(who) else null
	if model == null:
		return
	var vp := SubViewport.new()
	vp.size = Vector2i(640, 900)
	vp.transparent_bg = true
	vp.own_world_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	add_child(vp)
	var cam := Camera3D.new()
	cam.fov = 30.0
	vp.add_child(cam)
	cam.look_at_from_position(Vector3(0, 1.0, 4.4), Vector3(0, 0.85, 0))
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-35, 25, 0)
	vp.add_child(sun)
	var env := WorldEnvironment.new()
	env.environment = Environment.new()
	env.environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.environment.ambient_light_color = Color(0.8, 0.82, 0.9)
	env.environment.ambient_light_energy = 0.8
	vp.add_child(env)
	vp.add_child(model)
	model.rotation.y = deg_to_rad(-15.0)
	var ap := model.find_child("AnimationPlayer", true, false) as AnimationPlayer
	if ap and ap.get_animation_list().size() > 0:
		var idle := ""
		for a in ap.get_animation_list():
			if String(a).contains("wait") or String(a).contains("idle"):
				idle = String(a)
		ap.play(idle if idle != "" else String(ap.get_animation_list()[0]))
	var spr := Sprite2D.new()
	spr.texture = vp.get_texture()
	off.get_parent().add_child(spr)
	spr.position = off.position
	spr.scale = Vector2.ONE * (maxf(off.p_size.y, 600.0) / 900.0)
	tree_exiting.connect(vp.queue_free)
	_top()["extra"] = vp
	vp.tree_exiting.connect(spr.queue_free)
