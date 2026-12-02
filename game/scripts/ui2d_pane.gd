class_name Ui2dPane
extends Node2D
## One pane of a ui2d layout (see ui2d.gd). Node2D in Godot's y-down space: the node sits at the pane's translate from
## its parent's anchor point; the pane's box is drawn around the node by its own origin.

const ORIGIN_X := {0: 0.5, 1: 0.0, 2: 1.0}      # centre, left, right -> fraction of the width left of the point
const ORIGIN_Y := {0: 0.5, 1: 0.0, 2: 1.0}      # centre, top, bottom (y down)

var owner_layout: Ui2d
var part_layout: Ui2d
var kind := "pan"
var pane_name := ""
var p_pos := Vector3.ZERO
var p_rot := Vector3.ZERO
var p_scale := Vector2.ONE
var p_size := Vector2.ZERO
var p_alpha := 255
var p_visible := true
var influence := false
var origin := 0
var colors: Array = [Color.WHITE, Color.WHITE, Color.WHITE, Color.WHITE]
var mat: Dictionary = {}
var mat_name := ""
var black := Color(0, 0, 0, 0)
var white := Color.WHITE
var tex: Texture2D
var tex_srt := [0.0, 0.0, 0.0, 1.0, 1.0]
var uv := [Vector2(0, 0), Vector2(1, 0), Vector2(0, 1), Vector2(1, 1)]
var text := "":
	set(v):
		text = v
		queue_redraw()
var font_size := 24.0
var text_color := Color.WHITE
var text_pos := 0
var text_align := 0
var bold := false
var parent_pane: Ui2dPane
var _shader_mat: ShaderMaterial

static var _shaders := {}

func setup(p: Dictionary, parent: Ui2dPane) -> void:
	parent_pane = parent
	kind = String(p.type)
	pane_name = String(p.name)
	name = pane_name
	p_pos = Vector3(float(p.pos[0]), float(p.pos[1]), float(p.pos[2]))
	p_rot = Vector3(float(p.rot[0]), float(p.rot[1]), float(p.rot[2]))
	p_scale = Vector2(float(p.scale[0]), float(p.scale[1]))
	p_size = Vector2(float(p.size[0]), float(p.size[1]))
	p_alpha = int(p.alpha)
	p_visible = bool(p.visible)
	influence = bool(p.get("influence_alpha", false))
	origin = int(p.origin)
	var L: Dictionary = owner_layout.data
	var mi := -1
	var cols: Array = []
	var uvs: Array = []
	if kind == "pic":
		mi = int(p.material); cols = p.colors; uvs = p.get("uv", [])
	elif kind == "wnd":
		mi = int(p.content.material); cols = p.content.colors; uvs = p.content.get("uv", [])
	elif kind == "txt":
		mi = int(p.material)
		text = String(p.get("text", ""))
		font_size = float(p.font_size[1])
		var tc: Array = p.colors[0]
		text_color = Color8(int(tc[0]), int(tc[1]), int(tc[2]), int(tc[3]))
		text_pos = int(p.get("text_pos", 0))
		text_align = int(p.get("align", 0))
		var fonts: Array = L.get("fonts", [])
		var fi := int(p.get("font", 0))
		bold = fi < fonts.size() and String(fonts[fi]).contains("bold")
	if not cols.is_empty():
		for k in 4:
			var c: Array = cols[k]
			colors[k] = Color8(int(c[0]), int(c[1]), int(c[2]), int(c[3]))
	if not uvs.is_empty():
		var u: Array = uvs[0]
		uv = [Vector2(u[0], u[1]), Vector2(u[2], u[3]), Vector2(u[4], u[5]), Vector2(u[6], u[7])]
	var mats: Array = L.get("materials", [])
	if mi >= 0 and mi < mats.size():
		mat = mats[mi]
		mat_name = String(mat.name)
		black = Color8(int(mat.black[0]), int(mat.black[1]), int(mat.black[2]), int(mat.black[3]))
		white = Color8(int(mat.white[0]), int(mat.white[1]), int(mat.white[2]), int(mat.white[3]))
		var maps: Array = mat.get("maps", [])
		if not maps.is_empty():
			var texs: Array = L.get("textures", [])
			var ti := int(maps[0].tex)
			if ti < texs.size():
				tex = Ui2d.texture(owner_layout.archive, String(texs[ti]))
		var srt: Array = mat.get("srt", [])
		if not srt.is_empty():
			tex_srt = (srt[0] as Array).duplicate()
		_setup_material()

func _setup_material() -> void:
	if kind == "txt":
		return
	var add := false
	var mul := false
	var bl = mat.get("blend")
	if bl is Array and (bl as Array).size() >= 3:
		var src := int(bl[1]); var dst := int(bl[2])
		add = dst == 1                                   # ... + dst * ONE: additive (glows, scanlines)
		mul = src == 2 or (src == 0 and dst == 8)        # dst colour multiply
	var key := "add" if add else ("mul" if mul else "mix")
	if not _shaders.has(key):
		var sh := Shader.new()
		var mode := "blend_add" if add else ("blend_mul" if mul else "blend_mix")
		sh.code = """
shader_type canvas_item;
render_mode %s;
uniform vec4 black_c : source_color = vec4(0.0);
uniform vec4 white_c : source_color = vec4(1.0);
uniform bool has_tex = false;
uniform vec4 srt = vec4(0.0, 0.0, 1.0, 1.0);   // translate xy, scale xy
uniform float srt_rot = 0.0;
void fragment() {
	vec4 t = vec4(1.0);
	if (has_tex) {
		vec2 uv = UV - 0.5;
		float c = cos(radians(srt_rot)), s = sin(radians(srt_rot));
		uv = mat2(vec2(c, s), vec2(-s, c)) * (uv * srt.zw) + 0.5 + vec2(-srt.x, srt.y);
		t = texture(TEXTURE, uv);
	}
	vec4 col = mix(black_c, white_c, t);
	COLOR = col * COLOR;
}
""" % mode
		_shaders[key] = sh
	_shader_mat = ShaderMaterial.new()
	_shader_mat.shader = _shaders[key]
	material = _shader_mat

func apply() -> void:
	# translate from the parent's anchor (the parent's box corner / centre picked by this pane's parent-origin bits)
	var anchor := Vector2.ZERO
	if parent_pane:
		var ps := parent_pane.p_size
		var pax: float = ORIGIN_X.get((origin >> 4) & 3, 0.5)
		var pay: float = ORIGIN_Y.get((origin >> 6) & 3, 0.5)
		var pox: float = ORIGIN_X.get(parent_pane.origin & 3, 0.5)
		var poy: float = ORIGIN_Y.get((parent_pane.origin >> 2) & 3, 0.5)
		anchor = Vector2((pax - pox) * ps.x, (pay - poy) * ps.y)
	position = anchor + Vector2(p_pos.x, -p_pos.y)
	rotation = deg_to_rad(-p_rot.z)
	scale = p_scale
	visible = p_visible
	var a := p_alpha / 255.0
	if influence:
		modulate.a = a
		self_modulate.a = 1.0
	else:
		self_modulate.a = a
		modulate.a = 1.0
	if part_layout and part_layout.root_pane:
		# a part's root is centred on the part pane
		part_layout.position = _box_origin() + p_size * 0.5 - part_layout.size() * 0.5
		part_layout.root_pane.position = part_layout.size() * 0.5
	if _shader_mat:
		_shader_mat.set_shader_parameter("black_c", black)
		_shader_mat.set_shader_parameter("white_c", white)
		_shader_mat.set_shader_parameter("has_tex", tex != null)
		_shader_mat.set_shader_parameter("srt", Vector4(tex_srt[0], tex_srt[1], tex_srt[3], tex_srt[4]))
		_shader_mat.set_shader_parameter("srt_rot", tex_srt[2])
	queue_redraw()

func _box_origin() -> Vector2:
	var ox: float = ORIGIN_X.get(origin & 3, 0.5)
	var oy: float = ORIGIN_Y.get((origin >> 2) & 3, 0.5)
	return Vector2(-ox * p_size.x, -oy * p_size.y)

func _draw() -> void:
	var o := _box_origin()
	var r := Rect2(o, p_size)
	if kind == "pic" or kind == "wnd":
		if p_size.x == 0.0 or p_size.y == 0.0:
			return
		var pts := PackedVector2Array([r.position, r.position + Vector2(r.size.x, 0), r.end, r.position + Vector2(0, r.size.y)])
		var cs := PackedColorArray([colors[0], colors[1], colors[3], colors[2]])
		var uvs := PackedVector2Array([uv[0], uv[1], uv[3], uv[2]])
		draw_polygon(pts, cs, uvs, tex)
	elif kind == "txt" and text != "":
		var f := SvUi.font(bold)
		var fs := int(maxf(6.0, font_size))
		var lines := text.split("\n")
		var lh := fs * 1.2
		var total := lh * lines.size()
		var vy: float = [0.5, 0.0, 1.0][(text_pos >> 2) & 3] if ((text_pos >> 2) & 3) < 3 else 0.5
		var hx: float = [0.5, 0.0, 1.0][text_pos & 3] if (text_pos & 3) < 3 else 0.5
		var y := r.position.y + (r.size.y - total) * vy + fs * 0.95
		for line in lines:
			var w := f.get_string_size(line, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
			var x := r.position.x + (r.size.x - w) * hx
			draw_string(f, Vector2(x, y), line, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, text_color)
			y += lh

## One animated value (see ui2d.gd for the tags).
func anim_value(tag: String, index: int, target: int, v: float, anim: Dictionary) -> void:
	match tag:
		"FLPA":
			match target:
				0: p_pos.x = v
				1: p_pos.y = v
				2: p_pos.z = v
				3: p_rot.x = v
				4: p_rot.y = v
				5: p_rot.z = v
				6: p_scale.x = v
				7: p_scale.y = v
				8: p_size.x = v
				9: p_size.y = v
		"FLVI":
			p_visible = v >= 0.5
		"FLVC":
			if target == 16:
				p_alpha = int(clampf(v, 0, 255))
			elif target < 16:
				var c: Color = colors[target / 4]
				c[target % 4] = clampf(v / 255.0, 0, 1)
				colors[target / 4] = c
		"FLMC":
			if target < 4:
				black[target] = clampf(v / 255.0, 0, 1)
			elif target < 8:
				white[target - 4] = clampf(v / 255.0, 0, 1)
		"FLTS":
			if index == 0 and target < 5:
				tex_srt[target] = v
		"FLTP":
			if index == 0:
				var names: Array = anim.get("textures", [])
				var i := int(v)
				if i >= 0 and i < names.size():
					tex = Ui2d.texture(owner_layout.archive, String(names[i]))
