class_name Ui2d
extends Node2D
## A Nintendo ui2d (LayoutKit) layout played in Godot: Legends Z-A's menus exactly as the game lays them out
## (tools/ui2d.py exports each archive to assets/ui2d/<archive>/: layouts/*.json, anims/*.json, tex/*.png).
##
## ui2d coordinates: y up, a pane's translate is from its parent's anchor point (origin bits 4-7 pick left / centre /
## right and top / centre / bottom of the parent's box), the pane's own box is placed around that point by origin bits
## 0-3. Pictures draw texture map 0 as lerp(black, white, texel) x the corner colours; windows draw their content quad;
## text panes draw with Scarlet / Z-A's Rodin font; parts load the named layout from the same archive and apply the
## part's property overrides (a replacement pane and / or new position, size, alpha). Animations (FLAN): pane SRT +
## size (FLPA), visibility (FLVI), corner colours + alpha (FLVC), material colours (FLMC), texture SRT (FLTS), texture
## pattern (FLTP); hermite / step keys, 60 frames a second.
##
## Use: var L := Ui2d.make("main_menu", "main_menu_top_00"); add_child(L); L.play("in"); L.pane("T_name").text = "..."

const BASE := "res://assets/ui2d/"

var archive := ""
var layout_name := ""
var data: Dictionary = {}
var panes: Dictionary = {}          # name -> Ui2dPane (this layout's own panes; parts keep theirs)
var parts: Dictionary = {}          # part pane name -> Ui2d (the part's layout)
var root_pane: Ui2dPane
var _anims: Array = []              # [{a, frame, loop, speed, done}]
signal anim_done(name: String)

static var _json_cache := {}
static var _tex_cache := {}

static func load_json(path: String) -> Dictionary:
	if _json_cache.has(path):
		return _json_cache[path]
	var d := {}
	if FileAccess.file_exists(path):
		var v = JSON.parse_string(FileAccess.get_file_as_string(path))
		if v is Dictionary:
			d = v
	_json_cache[path] = d
	return d

## Z-A's own English line for a text id "main_menu.mstxt:main_menu_01_01" (data/za_text/<table>.json); "" when missing.
## Placeholders ([VAR ...]) come out empty; the menu code fills those panes.
static func msg(text_id: String) -> String:
	var bits := text_id.split(":")
	if bits.size() != 2:
		return ""
	var t := load_json("res://data/za_text/" + bits[0].get_basename() + ".json")
	var s := String(t.get(bits[1], ""))
	if s == "ダミー":            # the layout's dummy line ("dummy"): nothing until the menu fills it
		return ""
	var re := RegEx.create_from_string("\\[VAR [^\\]]*\\]")
	return re.sub(s, "", true).replace("\ue300", "₽")

static func texture(archive_name: String, tex_name: String) -> Texture2D:
	var key := archive_name + "/" + tex_name
	if _tex_cache.has(key):
		return _tex_cache[key]
	# each texture is kept once, in whichever archive the exporter met it first (assets/ui2d/tex_index.json)
	var idx := load_json(BASE + "tex_index.json")
	var t: Texture2D = null
	var a := String(idx.get(tex_name, archive_name))
	var p: String = BASE + a + "/tex/" + tex_name + ".png"
	if ResourceLoader.exists(p):
		t = load(p)
	_tex_cache[key] = t
	return t

static func make(archive_name: String, name: String) -> Ui2d:
	var u := Ui2d.new()
	u.archive = archive_name
	u.layout_name = name
	u.data = load_json(BASE + archive_name + "/layouts/" + name + ".json")
	u._build()
	return u

func size() -> Vector2:
	var l: Dictionary = data.get("layout", {})
	return Vector2(float(l.get("width", 1920)), float(l.get("height", 1080)))

func _build() -> void:
	if data.is_empty():
		push_warning("ui2d: no layout %s/%s" % [archive, layout_name])
		return
	root_pane = _make_pane(data.root, null)
	add_child(root_pane)
	# the layout's (0, 0) is the screen centre; place it at the node's origin + half the layout size
	root_pane.position = size() * 0.5

func _make_pane(p: Dictionary, parent: Ui2dPane, overrides := {}, outer: Ui2d = null) -> Ui2dPane:
	var ov: Dictionary = overrides.get(String(p.name), {})
	var src: Dictionary = p
	var from_outer := false
	if ov.has("pane"):
		# a part property replaces only what its usage byte 2 flags: pictures 1 / 2 = their material (+ colours, UVs),
		# text 1 = its line; everything else (size, position, font) stays the part's own
		var u2: int = int((ov.get("usage", [0, 0, 0, 0]) as Array)[2])
		var op: Dictionary = ov.pane
		src = p.duplicate()
		if String(op.type) == String(p.type) and p.type == "pic" and (u2 & 3) != 0:
			for k in ["material", "colors", "uv"]:
				if op.has(k):
					src[k] = op[k]
			from_outer = true
		elif String(op.type) == "txt" and p.type == "txt":
			# a text property always carries its colours (dark text on light windows); its line only with flag 1
			if op.has("colors"):
				src["colors"] = op.colors
			if (u2 & 1) != 0:
				for k in ["text", "text_id"]:
					if op.has(k):
						src[k] = op[k]
	var n := Ui2dPane.new()
	n.owner_layout = self
	n.setup(src, parent, outer if from_outer else null)
	if ov.has("basic"):
		# usage byte 1 says which basic fields the part overrides: 8 translate, 16 size, 32 scale, 64 rotate, 128 alpha
		var b: Dictionary = ov.basic
		var u: int = int((ov.get("usage", [0, 0]) as Array)[1])
		if u & 8:
			n.p_pos = Vector3(float(b.pos[0]), float(b.pos[1]), float(b.pos[2]))
		if u & 64:
			n.p_rot = Vector3(float(b.rot[0]), float(b.rot[1]), float(b.rot[2]))
		if u & 32:
			n.p_scale = Vector2(float(b.scale[0]), float(b.scale[1]))
		if u & 16:
			n.p_size = Vector2(float(b.size[0]), float(b.size[1]))
		if u & 128:
			n.p_alpha = int(b.alpha)
	panes[String(p.name)] = n
	if String(src.type) == "prt":
		var sub := Ui2d.new()
		sub.archive = archive
		sub.layout_name = String(src.part)
		sub.data = load_json(BASE + archive + "/layouts/" + String(src.part) + ".json")
		if not sub.data.is_empty():
			var ovs := {}
			for prop in src.get("props", []):
				ovs[String(prop.name)] = prop
			sub.root_pane = sub._make_pane(sub.data.root, null, ovs, self)
			sub.add_child(sub.root_pane)
			n.add_child(sub)
			n.part_layout = sub
			parts[String(p.name)] = sub
	for c in p.children:
		n.add_child(_make_pane(c, n, overrides, outer))
	n.apply()
	return n

func pane(name: String) -> Ui2dPane:
	return panes.get(name)

## A pane anywhere, parts included ("N_button_00/T_text_00" walks into a part).
func find(path: String) -> Ui2dPane:
	var bits := path.split("/")
	var u: Ui2d = self
	for i in bits.size() - 1:
		u = u.parts.get(bits[i])
		if u == null:
			return null
	return u.panes.get(bits[bits.size() - 1])

func part(name: String) -> Ui2d:
	return parts.get(name)

# --- animations ------------------------------------------------------------------------------------------------

## Play `<layout>_<name>` (e.g. "in", "out", "keep", "ptn_menu"); `at` = start frame (a pattern's variant), `hold`
## stops on that frame.
func play(name: String, loop := false, at := -1.0, hold := false) -> bool:
	var a := load_json(BASE + archive + "/anims/" + layout_name + "_" + name + ".json")
	if a.is_empty():
		return false
	for e in _anims:
		if e.name == name:
			_anims.erase(e)
			break
	var st := anim_start(a)
	var e := {"name": name, "a": a, "frame": maxf(0.0, at) if at >= 0.0 else st, "loop": loop, "hold": hold, "end": anim_end(a), "start": st}
	_apply_anim(a, e.frame)
	if not hold:
		_anims.append(e)
	return true

## Start the layout's idle loop ("keep"), as the game does while a screen is up.
func play_keep() -> void:
	var a := load_json(BASE + archive + "/anims/" + layout_name + "_keep.json")
	if not a.is_empty():
		play("keep", bool(a.get("loop", false)))

## Jump an animation to its last frame (the state it leaves the layout in).
func settle(name: String) -> void:
	var a := load_json(BASE + archive + "/anims/" + layout_name + "_" + name + ".json")
	if not a.is_empty():
		_apply_anim(a, anim_end(a))

## The first frame: the tag's start (pat1 start frame) when the tag has a range, else 0.
static func anim_start(a: Dictionary) -> float:
	var tg: Dictionary = a.get("tag", {}) if a.get("tag") is Dictionary else {}
	var s := float(tg.get("start", 0)); var e := float(tg.get("end", 0))
	return s if e > s else 0.0

## The last frame: the tag's end when it has one, else the animation's own length.
static func anim_end(a: Dictionary) -> float:
	var tg: Dictionary = a.get("tag", {}) if a.get("tag") is Dictionary else {}
	var s := float(tg.get("start", 0)); var e := float(tg.get("end", 0))
	return e if e > s else float(a.get("frames", 0))

func _process(dt: float) -> void:
	for e in _anims.duplicate():
		e.frame += dt * 60.0
		if e.frame >= e.end:
			if e.loop:
				# a looping animation wraps inside its tag's range
				var st: float = e.get("start", 0.0)
				e.frame = st + fmod(e.frame - st, maxf(1.0, e.end - st))
			else:
				e.frame = e.end
				_anims.erase(e)
				_apply_anim(e.a, e.frame)
				anim_done.emit(e.name)
				continue
		_apply_anim(e.a, e.frame)

func _apply_anim(a: Dictionary, f: float) -> void:
	var touched := {}
	for pname in a.panes:
		var n: Ui2dPane = panes.get(pname)
		if n == null:
			continue
		for t in a.panes[pname]:
			n.anim_value(String(t.tag), int(t.index), int(t.target), _eval(t, f), a)
		touched[n] = true
	for mname in a.materials:
		for n in panes.values():
			var np := n as Ui2dPane
			if np.mat_name == mname:
				for t in a.materials[mname]:
					np.anim_value(String(t.tag), int(t.index), int(t.target), _eval(t, f), a)
				touched[np] = true
			# a window's frames have materials of their own (W_..._LT / RT ...)
			for fr in np.frames:
				var fp := fr as Ui2dPane
				if fp.mat_name == mname:
					for t in a.materials[mname]:
						fp.anim_value(String(t.tag), int(t.index), int(t.target), _eval(t, f), a)
					fp.apply_material()
	for n in touched:
		(n as Ui2dPane).apply()

static func _eval(t: Dictionary, f: float) -> float:
	var keys: Array = t["keys"]
	if keys.is_empty():
		return 0.0
	if f <= float(keys[0][0]) or keys.size() == 1:
		return float(keys[0][1])
	var last: Array = keys[keys.size() - 1]
	if f >= float(last[0]):
		return float(last[1])
	for i in keys.size() - 1:
		var k0: Array = keys[i]
		var k1: Array = keys[i + 1]
		if f >= float(k0[0]) and f < float(k1[0]):
			if int(t["curve"]) != 2:
				return float(k0[1])
			var d := float(k1[0]) - float(k0[0])
			if d <= 0.0:
				return float(k1[1])
			var s := (f - float(k0[0])) / d
			var s2 := s * s
			var s3 := s2 * s
			var h1 := 2.0 * s3 - 3.0 * s2 + 1.0
			var h2 := -2.0 * s3 + 3.0 * s2
			var h3 := s3 - 2.0 * s2 + s
			var h4 := s3 - s2
			return h1 * float(k0[1]) + h2 * float(k1[1]) + (h3 * float(k0[2]) + h4 * float(k1[2])) * d
	return float(last[1])

## Another copy of the part `name` (lists: Z-A clones one template row per entry), `offset` below / beside it in the
## template's own units. The copy keeps no property overrides of the template.
func clone_part(name: String, offset: Vector2) -> Ui2d:
	var pane: Ui2dPane = panes.get(name)
	var src: Ui2d = parts.get(name)
	if pane == null or src == null:
		return null
	var u := Ui2d.make(archive, src.layout_name)
	var holder := Node2D.new()
	holder.position = pane.position + offset
	holder.rotation = pane.rotation
	holder.scale = pane.scale
	pane.get_parent().add_child(holder)
	u.position = src.position
	holder.add_child(u)
	if u.root_pane:
		u.root_pane.position = src.root_pane.position
	return u
