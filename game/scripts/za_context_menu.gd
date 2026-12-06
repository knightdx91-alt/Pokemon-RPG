class_name ZaContextMenu
extends Node2D
## Legends Z-A's pop-up choice menu (UikitContextMenu on context/cmn_context_00): a window of cmn_context_item_00 rows that
## opens from a point. The layout's "pattern" animation frames are its four opening directions (0 down-right, 1 down-left,
## 2 up-right, 3 up-left: the window and its arrows flip about the point), "in" / "out" scale + fade it, rows play
## select / unselect / key_select (the item element's defaults), the cursor sits on each row's N_cursor_00.
## Movement is the UI kit grid (ZaUiGrid, one column, wrapping); A / tap picks, B backs out (-1).
## Use: var c := ZaContextMenu.open(stage, point, ["Use this item", "Favorite", "Cancel"], pattern); var i = await c.chosen

signal chosen(index: int)

const ROW := 78.0
const ROWS_MAX := 8            # the layout's scissor holds 8 rows (624 px)

var L: Ui2d
var rows: Array = []           # Ui2d per row
var labels: Array = []
var sel := 0
var _done := false

static func open(parent: Node, point: Vector2, items: Array, pattern := 0) -> ZaContextMenu:
	var c := ZaContextMenu.new()
	c.labels = items
	parent.add_child(c)
	c._build(point, pattern)
	return c

func _build(point: Vector2, pattern: int) -> void:
	L = Ui2d.make("context", "cmn_context_00")
	add_child(L)
	# the layout's (0, 0) is its centre; put that centre on the point
	L.position = point - L.size() * 0.5
	L.play("pattern", false, float(clampi(pattern, 0, 3)), true)
	var n := mini(labels.size(), ROWS_MAX)
	# the window and its scissor fit the rows (the layout is drawn for eight)
	var win := L.pane("W_window_00")
	if win:
		win.p_size.y = n * ROW + (698.0 - 624.0)
		win.apply()
	var sc := L.pane("S_scissor_00")
	if sc:
		var top := sc.p_pos.y + sc.p_size.y * 0.5
		sc.p_size.y = n * ROW
		sc.p_pos.y = top - n * ROW * 0.5
		sc.apply()
	for i in n:
		var r: Ui2d = L.part("L_item_00") if i == 0 else L.clone_part("L_item_00", Vector2(0, ROW * i))
		if i == 0 and sc:
			# the template row: first row at the scissor's top
			var tp := L.pane("L_item_00")
			tp.p_pos.y = n * ROW * 0.5 - ROW * 0.5
			tp.apply()
		var t := r.pane("T_00")
		if t:
			t.text = String(labels[i])
		r.play("unselect", false, -1.0, true)
		r.play_keep()
		rows.append(r)
	# clones were placed from the template's old spot: line them up under it
	var tpl := L.pane("L_item_00")
	for i in range(1, rows.size()):
		var holder := (rows[i] as Ui2d).get_parent() as Node2D
		holder.position = tpl.position + Vector2(0, ROW * i)
	for arrow in ["N_arrow_00", "N_arrow_01"]:
		var a := L.pane(arrow)
		if a:
			a.hide_pane()
	var cur := L.part("L_cursor")
	if cur:
		cur.play("active", false, -1.0, true)
		cur.play("normal", false, -1.0, true)
		cur.play("keep", true)
	L.play("in")
	_focus(0, true)

func _focus(i: int, first := false) -> void:
	if rows.is_empty():
		return
	if not first and i != sel:
		(rows[sel] as Ui2d).play("unselect")
	sel = i
	(rows[sel] as Ui2d).play("select")
	_place_cursor.call_deferred()

func _place_cursor() -> void:
	var cp := L.pane("L_cursor")
	var a: Ui2dPane = (rows[sel] as Ui2d).pane("N_cursor_00")
	if cp and a:
		cp.pin_to(a.global_position)

func _input(e: InputEvent) -> void:
	if _done:
		return
	if UpdateUI.open and not UpdateUI.is_ancestor_of(self):
		return                      # the update pop-up keeps the taps while it's up
	if e is InputEventMouseButton and e.device == InputEvent.DEVICE_ID_EMULATION:
		return
	if e is InputEventKey and (e as InputEventKey).echo:
		return
	var pos := Vector2(-1, -1)
	if e is InputEventScreenTouch and (e as InputEventScreenTouch).pressed:
		pos = (e as InputEventScreenTouch).position
	elif e is InputEventMouseButton and (e as InputEventMouseButton).pressed and (e as InputEventMouseButton).button_index == MOUSE_BUTTON_LEFT:
		pos = (e as InputEventMouseButton).position
	if pos.x >= 0.0:
		get_viewport().set_input_as_handled()
		for i in rows.size():
			var bg: Ui2dPane = (rows[i] as Ui2d).pane("W_bg_00")
			if bg and bg.global_rect().has_point(pos):
				_focus(i)
				_pick(i)
				return
		_pick(-1)                   # a tap outside the window backs out
		return
	if e.is_action_pressed("ui_cancel"):
		get_viewport().set_input_as_handled()
		_pick(-1)
	elif e.is_action_pressed("ui_accept"):
		get_viewport().set_input_as_handled()
		_pick(sel)
	elif e.is_action_pressed("ui_down") or e.is_action_pressed("ui_up"):
		get_viewport().set_input_as_handled()
		var d := Vector2i(0, 1 if e.is_action_pressed("ui_down") else -1)
		var r := ZaUiGrid.move(sel, d, 1, rows.size(), ZaUiGrid.STOP, ZaUiGrid.WRAP, func(_i): return true)
		if bool(r.moved):
			_focus(int(r.sel))
			ZaMenu.sfx("PLAY_UI_COMMON_SELECT")
			if bool(r.wrapped):
				ZaMenu.sfx("PLAY_UI_COMMON_CURSOR_RETURN")

func _pick(i: int) -> void:
	_done = true
	if i >= 0:
		(rows[i] as Ui2d).play("key_select")
		var cur := L.part("L_cursor")
		if cur:
			cur.play("select")
		ZaMenu.sfx("PLAY_UI_COMMON_DECIDE")
	else:
		ZaMenu.sfx("PLAY_UI_COMMON_CANCEL")
	L.play("out")
	await get_tree().create_timer(4.0 / 60.0).timeout
	chosen.emit(i)
	await get_tree().create_timer(0.1).timeout
	queue_free()
