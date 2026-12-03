extends CanvasLayer
## Touch controls (autoload `TouchControls`), modelled on Marrowmark's (owner, 30 Nov 2026): no A / B / X / Y
## buttons on screen.
##   - Free-floating joystick (owner, 30 Nov 2026): nothing is drawn until a finger touches the screen; the
##     stick appears wherever it lands (anywhere but on a button), the knob follows inside the ring, and a
##     thumb that drifts past the ring drags the whole stick along. Let go and it disappears.
##   - Context chips on the right: a chip appears only when its action is possible ("Talk", "Check"), so
##     the screen holds just what can be done. Tapping the person or thing itself is the scene's job.
##   - Menu chip top right; Android's back gesture is B (`back_pressed`).
## Pads and keys drive the same thing: `vector()` reads the stick, arrows / WASD or a pad's left stick /
## d-pad; the first chip answers Enter / pad A; back answers Esc / pad B. The touch drawing hides whenever
## a pad or keyboard is the thing in hand (InputMode).

signal back_pressed
signal menu_pressed

const RUN_AT := 0.85          # pushed this far out = run (Platinum's running shoes, by thumb)

var enabled := false: set = set_enabled
var stick_left_only := false     # true: only touches on the left half start the stick (the right half turns a camera)
var _stick_id := -1
var _origin := Vector2.ZERO
var _vec := Vector2.ZERO
var _radius := 64.0
var _rest := Vector2.ZERO
var _base: Panel
var _knob: Panel
var _chips: Array = []        # [{id, button, cb}]
var _chip_box: VBoxContainer
var _menu_btn: Button
var _covers := 0               # full-screen menus open on top (ZaMenu, the move screen): nothing of ours shows

## A full-screen menu opened over the field: hide the stick, the chips and Menu until it closes (counted).
func cover(on: bool) -> void:
	_covers = maxi(0, _covers + (1 if on else -1))
	if _covers > 0:
		_stick_id = -1
		_vec = Vector2.ZERO
	_refresh()

func covered() -> bool:
	return _covers > 0

func _ready() -> void:
	layer = 50
	process_mode = Node.PROCESS_MODE_ALWAYS
	_base = _circle(Color(1, 1, 1, 0.14), Color(1, 1, 1, 0.45))
	_knob = _circle(Color(1, 1, 1, 0.38), Color(1, 1, 1, 0.7))
	add_child(_base)
	add_child(_knob)
	_chip_box = VBoxContainer.new()
	_chip_box.alignment = BoxContainer.ALIGNMENT_END
	_chip_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_chip_box)
	_menu_btn = _chip_button("Menu")
	_menu_btn.pressed.connect(func(): menu_pressed.emit())
	add_child(_menu_btn)
	get_viewport().size_changed.connect(_layout)
	InputMode.scheme_changed.connect(func(_s): _refresh())
	_layout()
	_refresh()

func set_enabled(v: bool) -> void:
	enabled = v
	if not v:
		_stick_id = -1
		_vec = Vector2.ZERO
		clear_chips()
	_refresh()

## -1..1 each way, y down. Touch stick, else keys / pad.
func stick_touch() -> int:
	return _stick_id

func vector() -> Vector2:
	if _stick_id != -1:
		return _vec
	var v := Input.get_vector("ui_left", "ui_right", "ui_up", "ui_down", 0.2)
	var k := Vector2(
		float(Input.is_physical_key_pressed(KEY_D)) - float(Input.is_physical_key_pressed(KEY_A)),
		float(Input.is_physical_key_pressed(KEY_S)) - float(Input.is_physical_key_pressed(KEY_W)))
	return v if v != Vector2.ZERO else k

func running() -> bool:
	if _stick_id != -1:
		return _vec.length() >= RUN_AT
	return Input.is_physical_key_pressed(KEY_SHIFT) or Input.is_joy_button_pressed(0, JOY_BUTTON_B)

## Show a context chip (replaces one with the same id). The first chip is the one Enter / pad A presses.
## Battles (rt_battle.gd) set this: the chip column moves to the left side, clear of Z-A's move diamond.
var chips_left := false:
	set(v):
		chips_left = v
		_layout_later()

## hidden = the prompt is drawn elsewhere (sv_field's Z-A action help floats by the person); the chip still takes Enter / A.
func show_chip(id: String, label: String, cb: Callable, hidden := false) -> void:
	hide_chip(id)
	var b := _chip_button(label)
	if hidden:
		b.visible = false
	b.pressed.connect(cb)
	_chip_box.add_child(b)
	if id == "talk":                     # the person in front of you comes first (Ⓐ / Enter), as in Z-A
		_chip_box.move_child(b, 0)
		_chips.push_front({"id": id, "button": b, "cb": cb})
	else:
		_chips.append({"id": id, "button": b, "cb": cb})
	_refresh()

func hide_chip(id: String) -> void:
	for c in _chips.duplicate():
		if c.id == id:
			c.button.queue_free()
			_chips.erase(c)

func clear_chips() -> void:
	for c in _chips:
		c.button.queue_free()
	_chips.clear()

## Whether a chip is being held down right now (flying's Rise / Dive chips).
func chip_held(id: String) -> bool:
	for c in _chips:
		if c.id == id:
			return (c.button as BaseButton).is_pressed()
	return false

func has_chip(id: String) -> bool:
	for c in _chips:
		if c.id == id:
			return true
	return false

# --- drawing ---

func _scale() -> float:
	var vs := get_viewport().get_visible_rect().size
	return clampf(minf(vs.x, vs.y) / 400.0, 1.0, 3.5)

func _layout() -> void:
	var vs := get_viewport().get_visible_rect().size
	var s := _scale()
	_radius = 62.0 * s
	var gutter := maxf(16.0, vs.x * 0.03)
	_rest = Vector2(gutter + _radius, vs.y - gutter - _radius - vs.y * 0.03)
	for p in [_base, _knob]:
		p.custom_minimum_size = Vector2.ONE * (_radius * (2.0 if p == _base else 1.0))
		p.size = p.custom_minimum_size
		(p.get_theme_stylebox("panel") as StyleBoxFlat).set_corner_radius_all(int(p.size.x))
		(p.get_theme_stylebox("panel") as StyleBoxFlat).set_border_width_all(int(maxf(2.0, 2.0 * s)))
	_style_chip(_menu_btn, "button_x")
	for i in _chips.size():
		_style_chip(_chips[i].button, GLYPHS[mini(i, GLYPHS.size() - 1)])
		(_chips[i].button as Control).size_flags_horizontal = Control.SIZE_SHRINK_BEGIN if chips_left else Control.SIZE_SHRINK_END
	_chip_box.add_theme_constant_override("separation", int(2 * s))
	_chip_box.size = Vector2(minf(vs.x * 0.5, 700.0 * _ui_scale()), vs.y * 0.5)
	_chip_box.position = Vector2(vs.x - gutter - _chip_box.size.x, vs.y - gutter - _chip_box.size.y - vs.y * 0.03)
	if chips_left:                       # in a battle the move diamond owns the bottom right: chips go top left, out of the fight
		_chip_box.size = Vector2(_chip_box.size.x, vs.y * 0.3)
		_chip_box.position = Vector2(gutter, gutter + vs.y * 0.02)
	_chip_box.alignment = BoxContainer.ALIGNMENT_BEGIN if chips_left else BoxContainer.ALIGNMENT_END
	_menu_btn.position = Vector2(vs.x - gutter - _menu_btn.size.x, gutter + 24.0)

func _refresh() -> void:
	var touch := enabled and InputMode.is_touch() and _covers == 0
	_base.visible = touch and _stick_id != -1   # only while a finger is on it
	_knob.visible = touch and _stick_id != -1
	_menu_btn.visible = touch
	_chip_box.visible = enabled and _covers == 0  # chips also name the action for keys / pad
	_layout_later()

func _layout_later() -> void:
	call_deferred("_layout")

func _place(center: Vector2, off: Vector2) -> void:
	_base.position = center - _base.size / 2.0
	_knob.position = center + off - _knob.size / 2.0

func _circle(fill: Color, edge: Color) -> Panel:
	var p := Panel.new()
	var sb := StyleBoxFlat.new()
	sb.bg_color = fill
	sb.border_color = edge
	sb.anti_aliasing = true
	p.add_theme_stylebox_override("panel", sb)
	p.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return p

## Chips look like Legends Z-A's field guide (hud_guide_00's lines: cmn_opguide_parts_02 = a button mark + the word on a
## soft dark shadow, bottom right): "Ⓐ Talk", "Ⓨ Fly". They stay tappable; the mark says which pad button does the same.
const GLYPHS := ["button_a", "button_y", "button_r", "button_l", "button_zr", "button_zl"]
const PAD_FOR := [JOY_BUTTON_A, JOY_BUTTON_Y, JOY_BUTTON_RIGHT_SHOULDER, JOY_BUTTON_LEFT_SHOULDER]

func _chip_button(label: String) -> Button:
	var b := Button.new()
	b.set_meta("label", label)
	b.focus_mode = Control.FOCUS_NONE
	b.size_flags_horizontal = Control.SIZE_SHRINK_END
	b.button_down.connect(func(): b.modulate = Color(0.75, 0.75, 0.75))
	b.button_up.connect(func(): b.modulate = Color.WHITE)
	_style_chip(b)
	return b

func _ui_scale() -> float:
	var vs := get_viewport().get_visible_rect().size
	return clampf(minf(vs.x, vs.y) / 1080.0, 0.6, 3.0)

func _style_chip(b: Button, glyph := "") -> void:
	var s := _ui_scale()
	var empty := StyleBoxEmpty.new()
	for st in ["normal", "hover", "pressed", "focus", "disabled"]:
		b.add_theme_stylebox_override(st, empty)
	b.text = ""
	var ui: Ui2d = b.get_meta("ui") if b.has_meta("ui") else null
	if ui == null:
		ui = Ui2d.make("hud", "cmn_opguide_parts_02")
		ui.process_mode = Node.PROCESS_MODE_ALWAYS
		b.add_child(ui)
		b.set_meta("ui", ui)
		ui.play("active", false, -1.0, true)
	if glyph == "":
		glyph = String(b.get_meta("glyph", "button_a"))
	b.set_meta("glyph", glyph)
	ui.play(glyph, false, -1.0, true)
	var tw := 120.0
	var t := ui.pane("T_option_00")
	if t:
		t.text = String(b.get_meta("label", ""))
		t.p_size.x = 1200.0
		t.apply()
		tw = t.text_width()
		t.p_size.x = tw + 8.0
		t.apply()
	var bg := ui.pane("W_bg_00")
	var w := maxf(300.0, tw + 200.0)
	if bg:
		bg.p_size.x = w
		bg.apply()
	ui.scale = Vector2.ONE * s
	b.custom_minimum_size = Vector2(w * 0.82, 76.0) * s
	b.size = b.custom_minimum_size
	ui.position = b.custom_minimum_size * 0.5 - Vector2(960.0, 540.0) * s

# --- input ---

func _input(e: InputEvent) -> void:
	if UpdateUI.open:
		return                         # the update pop-up keeps its own taps
	if not enabled or _covers > 0:
		return
	if e is InputEventScreenTouch:
		var t := e as InputEventScreenTouch
		if t.pressed and _stick_id == -1 and not _over_button(t.position) and (not stick_left_only or t.position.x < get_viewport().get_visible_rect().size.x * 0.5):
			_stick_id = t.index
			_origin = t.position
			_vec = Vector2.ZERO
			_place(_origin, Vector2.ZERO)
			_refresh()
			get_viewport().set_input_as_handled()
		elif not t.pressed and t.index == _stick_id:
			_stick_id = -1
			_vec = Vector2.ZERO
			_refresh()
	elif e is InputEventScreenDrag and (e as InputEventScreenDrag).index == _stick_id:
		var off: Vector2 = (e as InputEventScreenDrag).position - _origin
		if off.length() > _radius:
			_origin += off - off.normalized() * _radius   # the stick follows a thumb that drifts away
			off = off.normalized() * _radius
		_vec = off / _radius
		_place(_origin, off)
		get_viewport().set_input_as_handled()

func _unhandled_input(e: InputEvent) -> void:
	if not enabled:
		return
	if e.is_action_pressed("ui_accept") or (e is InputEventJoypadButton and e.pressed and e.button_index == JOY_BUTTON_A):
		if _chips.size() > 0 and _covers == 0:
			_chips[0].cb.call()
			get_viewport().set_input_as_handled()
	elif e is InputEventJoypadButton and e.pressed and PAD_FOR.find(e.button_index) > 0:
		var k := PAD_FOR.find(e.button_index)
		if k < _chips.size() and _covers == 0:
			_chips[k].cb.call()
			get_viewport().set_input_as_handled()
	elif e.is_action_pressed("ui_cancel") or (e is InputEventJoypadButton and e.pressed and e.button_index == JOY_BUTTON_B):
		back_pressed.emit()
	elif (e is InputEventKey and e.pressed and not e.echo and e.physical_keycode == KEY_TAB) \
			or (e is InputEventJoypadButton and e.pressed and e.button_index in [JOY_BUTTON_X, JOY_BUTTON_START]):
		menu_pressed.emit()

func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_GO_BACK_REQUEST and enabled:
		back_pressed.emit()

func _over_button(p: Vector2) -> bool:
	for b in [_menu_btn] + _chips.map(func(c): return c.button):
		if b.visible and b.get_global_rect().has_point(p):
			return true
	return false
