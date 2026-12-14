class_name PkTrade
extends CanvasLayer
## A trade with another player (multiplayer part c, tools/pokemon/multiplayer.md). Opened for both players when a trade
## request is accepted. Each side puts up to 3 Pokémon and some items on the table; both see both offers; "Ready" on both
## sides for the same offers makes the server swap them in one step, and each device saves its side. Changing an offer
## clears both "Ready". Your partner Pokémon and story items can't be traded, and you always keep one Pokémon able to battle.

signal closed

var f
var net: PkNet
var sid := ""
var other := ""
var rev := 0
var my_mons: Array = []          # party indexes on the table
var my_items := {}               # item id (string) -> count
var theirs := {}
var my_ok := false
var their_ok := false
var _done := false

var _mine_box: VBoxContainer
var _theirs_box: VBoxContainer
var _status: Label
var _ready_btn: Button

func setup(field, n: PkNet, session: String, other_name: String) -> void:
	f = field
	net = n
	sid = session
	other = other_name

func _ready() -> void:
	layer = 25
	TouchControls.cover(true)
	f._busy = true
	net.trade_state.connect(_on_state)
	net.trade_done.connect(_on_done)
	net.trade_end.connect(_on_end)
	net.trade_bad.connect(func(d): if String(d.get("sid", "")) == sid: _status.text = String(d.get("text", "That can't be traded.")))
	var bg := ColorRect.new()
	bg.color = Color(0.07, 0.1, 0.2, 0.96)
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(bg)
	var vp := get_viewport().get_visible_rect().size
	var root := VBoxContainer.new()
	root.position = Vector2(vp.x * 0.05, vp.y * 0.05)
	root.custom_minimum_size = Vector2(vp.x * 0.9, vp.y * 0.9)
	root.add_theme_constant_override("separation", 16)
	add_child(root)
	root.add_child(_label("Trade with %s" % other, 40, HORIZONTAL_ALIGNMENT_CENTER))
	var cols := HBoxContainer.new()
	cols.size_flags_vertical = Control.SIZE_EXPAND_FILL
	cols.add_theme_constant_override("separation", 30)
	root.add_child(cols)
	_mine_box = _column(cols, "You give")
	_theirs_box = _column(cols, "%s gives" % other)
	_status = _label("Put something on the table.", 26, HORIZONTAL_ALIGNMENT_CENTER)
	root.add_child(_status)
	var row := HBoxContainer.new()
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	row.add_theme_constant_override("separation", 18)
	root.add_child(row)
	_button(row, "Add Pokémon", _add_mon)
	_button(row, "Add item", _add_item)
	_button(row, "Clear", func():
		my_mons.clear()
		my_items.clear()
		_send())
	_ready_btn = _button(row, "Ready", _toggle_ready)
	_button(row, "Cancel", func(): net.trade_cancel(sid))
	_refresh()

func _exit_tree() -> void:
	TouchControls.cover(false)
	if f and is_instance_valid(f):
		f._busy = false

func _label(t: String, size: int, al := HORIZONTAL_ALIGNMENT_LEFT) -> Label:
	var l := Label.new()
	l.text = t
	l.horizontal_alignment = al
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.add_theme_font_size_override("font_size", size)
	return l

func _button(parent: Node, t: String, cb: Callable) -> Button:
	var b := Button.new()
	b.text = t
	b.custom_minimum_size = Vector2(190, 70)
	b.add_theme_font_size_override("font_size", 26)
	b.pressed.connect(cb)
	parent.add_child(b)
	return b

func _column(parent: Node, title: String) -> VBoxContainer:
	var v := VBoxContainer.new()
	v.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	v.add_theme_constant_override("separation", 8)
	parent.add_child(v)
	v.add_child(_label(title, 32))
	var inner := VBoxContainer.new()
	inner.add_theme_constant_override("separation", 6)
	v.add_child(inner)
	return inner

static func mon_line(p: Dictionary) -> String:
	var g: String = {"male": " ♂", "female": " ♀"}.get(String(p.get("gender", "")), "")
	return "%s%s  Lv. %d%s" % [Save.display_name(p), g, int(p.get("level", 1)), "  ★" if bool(p.get("shiny", false)) else ""]

static func item_line(id: String, n: int) -> String:
	return "%s  x%d" % [String(Save.item(id).get("name", "Item %s" % id)), n]

## Pokémon you may put up: not your partner, not one already up, and you keep at least one able to battle.
func _can_give(i: int) -> bool:
	var party: Array = Save.data.get("party", [])
	var p: Dictionary = party[i]
	if my_mons.has(i) or my_mons.size() >= 3:
		return false
	if int(p.get("dex", 0)) == f.partner_dex():
		return false
	var able := 0
	for j in party.size():
		if j != i and not my_mons.has(j) and int((party[j] as Dictionary).get("hp", 0)) > 0:
			able += 1
	return able >= 1

func _add_mon() -> void:
	var party: Array = Save.data.get("party", [])
	var idx: Array = []
	var names: Array = []
	for i in party.size():
		if _can_give(i):
			idx.append(i)
			names.append(mon_line(party[i]))
	if idx.is_empty():
		_status.text = "No Pokémon you can trade (your partner stays, and you keep one able to battle)."
		return
	names.append("Cancel")
	var m := ZaMenu.open_list(f, names, "Put up which Pokémon?")
	m.layer = 30
	await m.closed
	if m.picked >= 0 and m.picked < idx.size():
		my_mons.append(idx[m.picked])
		_send()

func _add_item() -> void:
	var bag: Dictionary = Save.data.get("bag", {})
	var ids: Array = []
	var names: Array = []
	for id in bag:
		var it := Save.item(id)
		var have := int(bag[id]) - int(my_items.get(String(id), 0))
		if have <= 0 or int(String(id)) >= 20000 or String(it.get("pocket", "")) == "Key Items" or it.is_empty():
			continue
		ids.append(String(id))
		names.append("%s  (%d)" % [String(it.get("name", id)), have])
		if ids.size() >= 30:
			break
	if ids.is_empty():
		_status.text = "No items you can trade."
		return
	names.append("Cancel")
	var m := ZaMenu.open_list(f, names, "Put up one of which item?")
	m.layer = 30
	await m.closed
	if m.picked >= 0 and m.picked < ids.size():
		var id: String = ids[m.picked]
		if my_items.size() < 12 or my_items.has(id):
			my_items[id] = int(my_items.get(id, 0)) + 1
		_send()

func offer() -> Dictionary:
	var party: Array = Save.data.get("party", [])
	var mons: Array = []
	for i in my_mons:
		var p: Dictionary = (party[i] as Dictionary).duplicate(true)
		if not p.has("ot"):
			p["ot"] = String(Save.data.get("name", ""))
		mons.append(p)
	return {"mons": mons, "items": my_items.duplicate()}

func _send() -> void:
	net.trade_offer(sid, offer())
	_refresh()

func _toggle_ready() -> void:
	net.trade_ok(sid, rev, not my_ok)

func _on_state(d: Dictionary) -> void:
	if String(d.get("sid", "")) != sid:
		return
	rev = int(d.get("rev", 0))
	theirs = d.get("theirs") if d.get("theirs") is Dictionary else {}
	my_ok = bool(d.get("my_ok", false))
	their_ok = bool(d.get("their_ok", false))
	_refresh()

func _refresh() -> void:
	for c in _mine_box.get_children():
		c.queue_free()
	for c in _theirs_box.get_children():
		c.queue_free()
	var party: Array = Save.data.get("party", [])
	for i in my_mons:
		_mine_box.add_child(_label(mon_line(party[i]), 28))
	for id in my_items:
		_mine_box.add_child(_label(item_line(id, int(my_items[id])), 26))
	for p in theirs.get("mons", []):
		var known: bool = not Save.sp(int(p.get("dex", 0))).is_empty()
		_theirs_box.add_child(_label(mon_line(p) if known else "?", 28))
	for id in theirs.get("items", {}):
		_theirs_box.add_child(_label(item_line(String(id), int(theirs.items[id])), 26))
	_ready_btn.text = "Not ready" if my_ok else "Ready"
	if my_ok and their_ok:
		_status.text = "Trading…"
	elif their_ok:
		_status.text = "%s is ready. Tap Ready to trade." % other
	elif my_ok:
		_status.text = "Waiting for %s…" % other
	elif not (my_mons.is_empty() and my_items.is_empty() and theirs.get("mons", []).is_empty() and theirs.get("items", {}).is_empty()):
		_status.text = "When you're both happy, both tap Ready."

## The server swapped the offers: give ours, take theirs, save.
func _on_done(d: Dictionary) -> void:
	if String(d.get("sid", "")) != sid or _done:
		return
	_done = true
	var give: Dictionary = d.get("give", {})
	var get_: Dictionary = d.get("get", {})
	apply(my_mons, give, get_)
	Save.save_game()
	f.se("lge_item_get")
	_status.text = "Trade complete!"
	for c in _theirs_box.get_children():
		c.queue_free()
	await get_tree().create_timer(1.6).timeout
	closed.emit()
	queue_free()

## Give the Pokémon at `idx` (party indexes) and the offer's items; take the other side's. Static for the tests.
static func apply(idx: Array, give: Dictionary, get_: Dictionary) -> void:
	var party: Array = Save.data.get("party", [])
	var sorted := idx.duplicate()
	sorted.sort()
	sorted.reverse()
	for i in sorted:
		if int(i) < party.size():
			party.remove_at(int(i))
	Save.data["party"] = party
	for id in give.get("items", {}):
		Save.add_item(int(String(id)), -int(give.items[id]))
	for p in get_.get("mons", []):
		var m: Dictionary = (p as Dictionary).duplicate(true)
		m["traded"] = true
		if party.size() < 6:
			party.append(m)
		else:
			var box: Array = Save.data.get("box", [])
			var free := box.find(null)
			if free >= 0:
				box[free] = m
			else:
				box.append(m)
			Save.data["box"] = box
		for k in ["seen", "caught"]:
			var l: Array = Save.data.get(k, [])
			if not l.has(int(m.dex)):
				l.append(int(m.dex))
			Save.data[k] = l
	Save.data["party"] = party
	for id in get_.get("items", {}):
		Save.add_item(int(String(id)), int(get_.items[id]))

func _on_end(d: Dictionary) -> void:
	if String(d.get("sid", "")) != sid or _done:
		return
	_done = true
	_status.text = "The trade was cancelled." if String(d.get("why", "")) == "cancelled" else "%s left. Nothing was traded." % other
	await get_tree().create_timer(1.6).timeout
	closed.emit()
	queue_free()
