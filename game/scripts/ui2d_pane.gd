class_name Ui2dPane
extends Node2D
## One pane of a ui2d layout (see ui2d.gd). Node2D in Godot's y-down space: the node sits at the pane's translate from
## its parent's anchor point; the pane's box is drawn around the node by its own origin.

const ORIGIN_X := {0: 0.5, 1: 0.0, 2: 1.0}      # centre, left, right -> fraction of the width left of the point
const ORIGIN_Y := {0: 0.5, 1: 0.0, 2: 1.0}      # centre, top, bottom (y down)
const PARENT_REL := {1: -0.5, 2: 0.5}           # parent-relative left / top, right / bottom (y down), else 0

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
var tex_wanted := false          # the material names a texture (a missing one is a runtime picture: draw nothing)
var tex_srt := [0.0, 0.0, 0.0, 1.0, 1.0]
var tex2: Texture2D                 # texture map 1: a mask (HP / EXP gauges slide it; Pokémon icons are cut out by it)
var tex2_srt := [0.0, 0.0, 0.0, 1.0, 1.0]
var map1_is_main := false          # map 0 was a plain white sheet: map 1 is drawn as the picture
var tex2_mode := 0                  # 1 = gauge (map 1 picks black / white colour), 2 = cut-out (map 1 alpha)
var uv := [Vector2(0, 0), Vector2(1, 0), Vector2(0, 1), Vector2(1, 1)]
var text := "":
	set(v):
		text = v
		queue_redraw()
		if parent_pane and parent_pane.kind == "ali":
			parent_pane.layout_align()
var font_size := 24.0
var text_color := Color.WHITE
var text_pos := 0
var text_align := 0
var bold := false
var font_name := ""
var line_space := 0.0
var parent_pane: Ui2dPane
var force_hidden := false
var force_shown := false
var pos_override = null            # a Vector2 in the parent's space (menu code pins a cursor to a button)         # the menu code shows it whatever the animations say
var tex_lock := false            # set by menu code that gave the pane its own picture: pattern animations keep off
var align_h := 0
var spacing := 0.0
var vertical := false        # set by menu code: stays hidden whatever the animations say
var shape := ""              # "tri_down": an untextured procedural shape drawn as a downward triangle (msg cursor)
var ps_stroke := -1.0        # >= 0: drawn as a procedural ring / pill outline this wide (FLPS)
var _shader_mat: ShaderMaterial

static var _shaders := {}

## `mat_from`: the layout whose materials / textures the pane's indices point into (a part's replacement panes come
## from the outer layout).
func setup(p: Dictionary, parent: Ui2dPane, mat_from: Ui2d = null) -> void:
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
	var L: Dictionary = (mat_from if mat_from else owner_layout).data
	var mi := -1
	var cols: Array = []
	var uvs: Array = []
	if kind == "pic":
		mi = int(p.material); cols = p.colors; uvs = p.get("uv", [])
	elif kind == "wnd":
		mi = int(p.content.material); cols = p.content.colors; uvs = p.content.get("uv", [])
	elif kind == "scr":
		clip_children = CanvasItem.CLIP_CHILDREN_ONLY
	elif kind == "ali":
		align_h = int(p.get("align_h", 0))
		spacing = float(p.get("spacing", 0.0))
		var fl: Array = p.get("ali_flags", [0, 0])
		vertical = fl.size() > 1 and int(fl[1]) != 0
	elif kind == "txt":
		mi = int(p.material)
		# placeholder digits ("Lv.123", "１２３４５６") start empty; the menu code fills them. Z-A's own lines come from
		# their message tables.
		text = ""
		var tid := String(p.get("text_id", ""))
		if tid != "":
			text = Ui2d.msg(tid)
		font_size = float(p.font_size[1])
		var tc: Array = p.colors[0]
		text_color = Color8(int(tc[0]), int(tc[1]), int(tc[2]), int(tc[3]))
		var tcs: Array = p.colors
		for k in mini(2, tcs.size()):
			var c2: Array = tcs[k]
			colors[k] = Color8(int(c2[0]), int(c2[1]), int(c2[2]), int(c2[3]))
		text_pos = int(p.get("text_pos", 0))
		text_align = int(p.get("align", 0))
		var fonts: Array = L.get("fonts", [])
		var fi := int(p.get("font", 0))
		bold = fi < fonts.size() and String(fonts[fi]).contains("bold")
		font_name = String(fonts[fi]) if fi < fonts.size() else ""
		line_space = float(p.get("line_space", 0.0))
	if not cols.is_empty():
		for k in 4:
			var c: Array = cols[k]
			colors[k] = Color8(int(c[0]), int(c[1]), int(c[2]), int(c[3]))
	if not uvs.is_empty():
		var u: Array = uvs[0]
		uv = [Vector2(u[0], u[1]), Vector2(u[2], u[3]), Vector2(u[4], u[5]), Vector2(u[6], u[7])]
	_load_material(L, mi)
	if kind == "wnd":
		_make_frames(p, L)

## A material: black / white colours, texture maps 0 / 1 and their SRTs, blend.
func _load_material(L: Dictionary, mi: int) -> void:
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
				var tn := String(texs[ti])
				# "dummy" pictures are filled at run time by the game (3D renders, icons): none until the menu sets one
				tex = null if tn.contains("dummy") else Ui2d.texture(owner_layout.archive, tn)
				tex_wanted = true
		var srt: Array = mat.get("srt", [])
		if not srt.is_empty():
			tex_srt = (srt[0] as Array).duplicate()
		if maps.size() > 1:
			var texs2: Array = L.get("textures", [])
			var t2 := int(maps[1].tex)
			if t2 < texs2.size():
				var n2 := String(texs2[t2])
				tex2 = Ui2d.texture(owner_layout.archive, n2)
				# gauge masks slide (the shader works the edge out); icon cut-out masks: the icon is drawn whole
				tex2_mode = 1 if n2.contains("mask") else 0
				# a turning mask over a shape (Z-A's ring gauge: map 0 the half-white mask its animation rotates, map 1
				# the half ring): drawn where both are
				if tex2_mode == 0 and String(texs2[int(maps[0].tex)] if int(maps[0].tex) < texs2.size() else "").contains("mask"):
					tex2_mode = 3
			if srt.size() > 1:
				tex2_srt = (srt[1] as Array).duplicate()
			# map 0 = Z-A's plain white sheet (common_wt_*, projected for a sheen): map 1 is the picture
			var n0 := String(texs2[int(maps[0].tex)]) if int(maps[0].tex) < texs2.size() else ""
			if n0.begins_with("common_wt") and tex2:
				tex = tex2
				tex2 = null
				tex2_mode = 0
				tex_srt = tex2_srt.duplicate() if srt.size() > 1 else [0.0, 0.0, 0.0, 1.0, 1.0]
				map1_is_main = true
		_setup_material()

# --- windows ----------------------------------------------------------------------------------------------------
# ui2d window frame modes (window flags bits 2-3): 0 around (corners + edges + content), 1 horizontal (left / right caps
# + content between), 2 horizontal without content (the left cap's inner edge stretches to the right cap). Frame size =
# left, right, top, bottom. One frame = the same texture mirrored for the other corners / the right cap.
# Flips: 0 none, 1 horizontal, 2 vertical, 3 90, 4 180, 5 270 degrees.
var wnd_mode := 0
var frame_size := [0, 0, 0, 0]
var frames: Array = []          # Ui2dPane (kind "frame"), one per frame material
var pieces: Array = []          # for a frame: [[Rect2 local, Rect2 uv (before flip), flip]]
var frame_flip := 0
var frames_vcol := false
var no_content := false         # window flag bit 4: the frames only
var inflation := [0.0, 0.0, 0.0, 0.0]   # content inflation l r t b (the file's s16 / 16)

func _make_frames(p: Dictionary, L: Dictionary) -> void:
	wnd_mode = (int(p.get("window_flags", 0)) >> 2) & 3
	# window flag bit 1: the frames take the window's vertex colours too (Z-A's green tab bubble)
	frames_vcol = (int(p.get("window_flags", 0)) & 2) != 0
	frame_size = p.get("frame_size", [0, 0, 0, 0])
	no_content = (int(p.get("window_flags", 0)) & 16) != 0
	var inf: Array = p.get("inflation", [0, 0, 0, 0])
	for k in mini(4, inf.size()):
		inflation[k] = float(inf[k]) / 16.0
	for fr in p.get("frames", []):
		var f := Ui2dPane.new()
		f.owner_layout = owner_layout
		f.kind = "frame"
		f.name = "frame"
		f.frame_flip = int(fr.flip)
		f._load_material(L, int(fr.material))
		f.apply_material()
		f.show_behind_parent = true     # nn::ui2d draws a window's frames first, then its content over them
		add_child(f)
		frames.append(f)
	# window flag bit 0 (one material for all): the other frames keep only their pictures (their materials are
	# texture-only) and take the first frame's colours (Z-A's dark system message window)
	if (int(p.get("window_flags", 0)) & 1) != 0 and frames.size() > 1:
		var f0: Ui2dPane = frames[0]
		for k in range(1, frames.size()):
			var f: Ui2dPane = frames[k]
			f.black = f0.black
			f.white = f0.white
			f.apply_material()

func _layout_frames() -> void:
	if frames.is_empty():
		return
	var r := Rect2(_box_origin(), p_size)
	var W := r.size.x
	var H := r.size.y
	var l := float(frame_size[0])
	var rr := float(frame_size[1])
	var t := float(frame_size[2])
	var bb := float(frame_size[3])
	var o := r.position
	var full := Rect2(0, 0, 1, 1)
	var e := 0.98   # the inner texel column / row a stretched edge repeats
	for f in frames:
		(f as Ui2dPane).pieces = []
	var f0: Ui2dPane = frames[0]
	if wnd_mode == 0:
		var corners := [Rect2(o, Vector2(l, t)), Rect2(o + Vector2(W - rr, 0), Vector2(rr, t)),
			Rect2(o + Vector2(0, H - bb), Vector2(l, bb)), Rect2(o + Vector2(W - rr, H - bb), Vector2(rr, bb))]
		var mirror := [0, 1, 2, 4]
		for k in 4:
			var f: Ui2dPane = frames[k] if frames.size() >= 4 else f0
			var fl: int = f.frame_flip if frames.size() >= 4 else mirror[k]
			f.pieces.append([corners[k], full, fl])
		if frames.size() >= 8:
			var edges := [Rect2(o + Vector2(0, t), Vector2(l, H - t - bb)), Rect2(o + Vector2(W - rr, t), Vector2(rr, H - t - bb)),
				Rect2(o + Vector2(l, 0), Vector2(W - l - rr, t)), Rect2(o + Vector2(l, H - bb), Vector2(W - l - rr, bb))]
			for k in 4:
				var f: Ui2dPane = frames[4 + k]
				f.pieces.append([edges[k], full, f.frame_flip])
		else:
			# edges: the corner pictures' inner row / column stretched (top / left from LT, right / bottom mirrored)
			var lt: Ui2dPane = f0
			var lb: Ui2dPane = frames[2] if frames.size() >= 4 else f0
			var rtp: Ui2dPane = frames[1] if frames.size() >= 4 else f0
			lt.pieces.append([Rect2(o + Vector2(l, 0), Vector2(W - l - rr, t)), Rect2(e, 0, 1.0 - e, 1), lt.frame_flip if frames.size() >= 4 else 0])
			lt.pieces.append([Rect2(o + Vector2(0, t), Vector2(l, H - t - bb)), Rect2(0, e, 1, 1.0 - e), lt.frame_flip if frames.size() >= 4 else 0])
			lb.pieces.append([Rect2(o + Vector2(l, H - bb), Vector2(W - l - rr, bb)), Rect2(e, 0, 1.0 - e, 1), lb.frame_flip if frames.size() >= 4 else 2])
			rtp.pieces.append([Rect2(o + Vector2(W - rr, t), Vector2(rr, H - t - bb)), Rect2(0, e, 1, 1.0 - e), rtp.frame_flip if frames.size() >= 4 else 1])
	else:
		var right: Ui2dPane = frames[1] if frames.size() >= 2 else f0
		var rflip: int = right.frame_flip if frames.size() >= 2 else 1
		f0.pieces.append([Rect2(o, Vector2(l, H)), full, f0.frame_flip])
		right.pieces.append([Rect2(o + Vector2(W - rr, 0), Vector2(rr, H)), full, rflip])
		if wnd_mode == 2:
			f0.pieces.append([Rect2(o + Vector2(l, 0), Vector2(maxf(0.0, W - l - rr), H)), Rect2(e, 0, 1.0 - e, 1), f0.frame_flip])
	for f in frames:
		(f as Ui2dPane).queue_redraw()

## The content's box inside a window (between the frames).
func _content_rect() -> Rect2:
	var r := Rect2(_box_origin(), p_size)
	if frames.is_empty():
		return r
	var l := float(frame_size[0])
	var rr := float(frame_size[1])
	if wnd_mode == 0:
		var t := float(frame_size[2])
		var bb := float(frame_size[3])
		r = Rect2(r.position + Vector2(l, t), r.size - Vector2(l + rr, t + bb))
	elif wnd_mode == 1:
		r = Rect2(r.position + Vector2(l, 0), r.size - Vector2(l + rr, 0))
	else:
		return Rect2()
	# grown by the content inflation (the game applies it only when one of the four is non-zero)
	return Rect2(r.position - Vector2(inflation[0], inflation[2]), r.size + Vector2(inflation[0] + inflation[1], inflation[2] + inflation[3]))

static func _flip_uv(u: Vector2, fl: int) -> Vector2:
	match fl:
		1: return Vector2(1.0 - u.x, u.y)
		2: return Vector2(u.x, 1.0 - u.y)
		3: return Vector2(u.y, 1.0 - u.x)
		4: return Vector2(1.0 - u.x, 1.0 - u.y)
		5: return Vector2(1.0 - u.y, u.x)
	return u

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
uniform sampler2D tex2 : filter_linear, repeat_disable;
uniform int tex2_mode = 0;
uniform vec4 srt2 = vec4(0.0, 0.0, 1.0, 1.0);
uniform vec2 wrap0 = vec2(4.0, 4.0);           // map 0's wrap per axis: 4 clamp, 5 repeat, 6 mirrored repeat
varying vec4 vcol;
void vertex() {
	vcol = COLOR;               // the corner colours alone (in fragment() Godot's COLOR already holds the texel too)
}
vec2 xf(vec2 uv0, vec4 m, float rot) {
	vec2 uv = uv0 - 0.5;
	float c = cos(radians(rot)), s = sin(radians(rot));
	return mat2(vec2(c, s), vec2(-s, c)) * (uv * m.zw) + 0.5 + vec2(-m.x, m.y);
}
float wr(float u, float m) {
	if (m == 5.0) { return fract(u); }
	if (m == 6.0) { return 1.0 - abs(mod(u, 2.0) - 1.0); }
	return u;
}
void fragment() {
	vec4 t = vec4(1.0);
	if (has_tex) {
		vec2 tu = xf(UV, srt, srt_rot);
		t = texture(TEXTURE, vec2(wr(tu.x, wrap0.x), wr(tu.y, wrap0.y)));
	}
	vec4 col = mix(black_c, white_c, t);
	if (tex2_mode == 1) {
		// the gauge masks are white on their left half, clear on the right: filled where the slid mask is white
		float m = xf(UV, srt2, 0.0).x < 0.5 ? 1.0 : 0.0;
		col = vec4(mix(black_c.rgb, white_c.rgb, m), mix(t.a, white_c.a, m));
	} else if (tex2_mode == 3) {
		vec4 b = texture(tex2, xf(UV, srt2, 0.0));
		col = vec4(mix(black_c, white_c, b).rgb, white_c.a * b.a * t.a);
	} else if (tex2_mode == 2) {
		col = vec4(t.rgb * white_c.rgb, t.a * white_c.a * texture(tex2, xf(UV, srt2, 0.0)).a);
	}
	COLOR = col * vcol;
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
		# nn::ui2d (Z-A's Pane matrix code): the translate is from the parent's own point, moved by half the parent's
		# CURRENT size when the parent-relative bits ask for it (4-5: 1 left -w/2, 2 right +w/2; 6-7: 1 top, 2 bottom),
		# whatever the parent's own origin is. No bits = the parent's point itself.
		var ps := parent_pane.p_size
		anchor = Vector2(PARENT_REL.get((origin >> 4) & 3, 0.0) * ps.x, PARENT_REL.get((origin >> 6) & 3, 0.0) * ps.y)
	position = anchor + Vector2(p_pos.x, -p_pos.y) if pos_override == null else pos_override
	rotation = deg_to_rad(-p_rot.z)
	scale = p_scale
	visible = (p_visible or force_shown) and not force_hidden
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
	if kind == "wnd":
		# horizontal windows (modes 1 / 2) are as tall as their top frame size, whatever the pane says (Window draw)
		if wnd_mode != 0 and not frames.is_empty():
			p_size.y = float(frame_size[2])
		_layout_frames()
		# the pane's own alpha (self_modulate) covers its frames too
		for f in frames:
			(f as Ui2dPane).self_modulate.a = self_modulate.a
	if kind == "ali":
		layout_align.call_deferred()
	elif parent_pane and parent_pane.kind == "ali":
		parent_pane.layout_align.call_deferred()
	if _shader_mat:
		_shader_mat.set_shader_parameter("black_c", black)
		_shader_mat.set_shader_parameter("white_c", white)
		_shader_mat.set_shader_parameter("has_tex", tex != null)
		_shader_mat.set_shader_parameter("srt", Vector4(tex_srt[0], tex_srt[1], tex_srt[3], tex_srt[4]))
		_shader_mat.set_shader_parameter("srt_rot", tex_srt[2])
		_shader_mat.set_shader_parameter("tex2_mode", tex2_mode)
		_shader_mat.set_shader_parameter("wrap0", _wrap0())
		if tex2:
			_shader_mat.set_shader_parameter("tex2", tex2)
			_shader_mat.set_shader_parameter("srt2", Vector4(tex2_srt[0], tex2_srt[1], tex2_srt[3], tex2_srt[4]))
	queue_redraw()

## Map 0's wrap modes as the shader takes them (ui2d: 4 clamp, 5 repeat, 6 mirrored repeat; the rest clamp).
func _wrap0() -> Vector2:
	var maps: Array = mat.get("maps", []) if mat is Dictionary else []
	if maps.is_empty():
		return Vector2(4, 4)
	var w: Array = maps[0].get("wrap", [4, 4])
	return Vector2(float(w[0]), float(w[1]))

## Push the material's colours / texture SRT to the shader (frames, which have no transform of their own).
func apply_material() -> void:
	if _shader_mat:
		_shader_mat.set_shader_parameter("black_c", black)
		_shader_mat.set_shader_parameter("white_c", white)
		_shader_mat.set_shader_parameter("has_tex", tex != null)
		_shader_mat.set_shader_parameter("srt", Vector4(tex_srt[0], tex_srt[1], tex_srt[3], tex_srt[4]))
		_shader_mat.set_shader_parameter("srt_rot", tex_srt[2])
	queue_redraw()

## The pane's box on the canvas (for touch hit tests).
func global_rect() -> Rect2:
	var t := get_global_transform()
	var r := Rect2(_box_origin(), p_size)
	var a := t * r.position
	var b := t * r.end
	return Rect2(Vector2(minf(a.x, b.x), minf(a.y, b.y)), (b - a).abs())

## Keep this pane at a canvas point (Z-A's cursor sits on the focused button's N_cursor anchor).
func pin_to(global_point: Vector2) -> void:
	var par := get_parent() as Node2D
	pos_override = par.get_global_transform().affine_inverse() * global_point if par else global_point
	position = pos_override

func hide_pane() -> void:
	force_hidden = true
	visible = false

func _box_origin() -> Vector2:
	var ox: float = ORIGIN_X.get(origin & 3, 0.5)
	var oy: float = ORIGIN_Y.get((origin >> 2) & 3, 0.5)
	return Vector2(-ox * p_size.x, -oy * p_size.y)

func _draw() -> void:
	var r := draw_rect_local()
	if kind == "scr":
		# a scissor pane: its box is the mask its children are cut to (CLIP_CHILDREN_ONLY: the box itself is not shown)
		draw_rect(r, Color.WHITE)
		return
	if kind == "frame":
		if tex_wanted and tex == null:
			return
		for pc in pieces:
			var pr: Rect2 = pc[0]
			var ur: Rect2 = pc[1]
			var fl: int = pc[2]
			if pr.size.x <= 0.0 or pr.size.y <= 0.0:
				continue
			var q := PackedVector2Array([pr.position, pr.position + Vector2(pr.size.x, 0), pr.end, pr.position + Vector2(0, pr.size.y)])
			var cu := [ur.position, ur.position + Vector2(ur.size.x, 0), ur.end, ur.position + Vector2(0, ur.size.y)]
			var uvq := PackedVector2Array()
			for c in cu:
				uvq.append(_flip_uv(c, fl))
			var fc := Color.WHITE
			var wp := get_parent() as Ui2dPane
			if wp and wp.frames_vcol:
				fc = wp.colors[0]
			draw_polygon(q, PackedColorArray([fc, fc, fc, fc]), uvq, tex)
		return
	if kind == "wnd" and not frames.is_empty():
		r = _content_rect()
		if r.size.x <= 0.0 or r.size.y <= 0.0 or (tex_wanted and tex == null) or wnd_mode == 2 or no_content:
			return
	if kind == "pic" and shape == "tri_down":
		var c: Color = colors[0]
		draw_colored_polygon(PackedVector2Array([r.position, r.position + Vector2(r.size.x, 0), r.position + Vector2(r.size.x * 0.5, r.size.y)]),
			Color(white.r, white.g, white.b, white.a * c.a))
		return
	if kind == "pic" and ps_stroke >= 0.0:
		_draw_ring(r)
		return
	if kind == "pic" or kind == "wnd":
		if p_size.x == 0.0 or p_size.y == 0.0 or (tex_wanted and tex == null):
			return
		var pts := PackedVector2Array([r.position, r.position + Vector2(r.size.x, 0), r.end, r.position + Vector2(0, r.size.y)])
		var cs := PackedColorArray([colors[0], colors[1], colors[3], colors[2]])
		var uvs := PackedVector2Array([uv[0], uv[1], uv[3], uv[2]])
		draw_polygon(pts, cs, uvs, tex)
	elif kind == "txt" and text != "":
		var f := zfont()
		var h := text_h()
		var lines := lines_at(h)
		var lh := f.line_h(h) + line_space
		var total := lh * (lines.size() - 1) + h
		var vy: float = [0.5, 0.0, 1.0][(text_pos >> 2) & 3] if ((text_pos >> 2) & 3) < 3 else 0.5
		var hx: float = [0.5, 0.0, 1.0][text_pos & 3] if (text_pos & 3) < 3 else 0.5
		var y := r.position.y + (r.size.y - total) * vy
		# nn::ui2d TextBox: the block of lines (as wide as its widest line) is placed in the box by the text position;
		# each line sits in the block by the line alignment (0 = follow the text position, 1 left, 2 centre, 3 right)
		var bw := 0.0
		for line in lines:
			bw = maxf(bw, f.width(line, h))
		var bx := r.position.x + (r.size.x - bw) * hx
		var la: float = hx if text_align <= 0 or text_align > 3 else [0.0, 0.5, 1.0][text_align - 1]
		var col: Color = colors[0]
		var lum := col.r * 0.299 + col.g * 0.587 + col.b * 0.114
		var use_sh := lum > 0.72 and col.a > 0.2
		var sh_col := Color(0.04, 0.07, 0.13, col.a * 0.78)
		var sh_off := maxf(1.2, h * 0.055)
		for line in lines:
			var w := f.width(line, h)
			var pt := Vector2(bx + (bw - w) * la, y)
			if use_sh:
				f.draw(self, pt + Vector2(sh_off, sh_off), line, h, sh_col)
			f.draw(self, pt, line, h, col)
			y += lh

## A procedural shape's outline: a circle / pill inside the box, `ps_stroke` wide, in the pane's colour.
func _draw_ring(r: Rect2) -> void:
	var w := minf(ps_stroke, minf(r.size.x, r.size.y) * 0.5)
	if w <= 0.01 or r.size.x <= 0.0 or r.size.y <= 0.0:
		return
	var c: Color = colors[0] * white
	var rad := minf(r.size.x, r.size.y) * 0.5
	var c0 := r.get_center()
	var hx := r.size.x * 0.5 - rad
	if hx <= 0.5:
		draw_arc(c0, rad - w * 0.5, 0.0, TAU, 64, c, w, true)
		return
	# a pill: two half circles joined by straight sides
	var pts := PackedVector2Array()
	for k in 33:
		var a := -PI * 0.5 + PI * float(k) / 32.0
		pts.append(c0 + Vector2(hx, 0) + Vector2(cos(a), sin(a)) * (rad - w * 0.5))
	for k in 33:
		var a := PI * 0.5 + PI * float(k) / 32.0
		pts.append(c0 - Vector2(hx, 0) + Vector2(cos(a), sin(a)) * (rad - w * 0.5))
	pts.append(pts[0])
	draw_polyline(pts, c, w, true)

## The box this pane draws.
func draw_rect_local() -> Rect2:
	return Rect2(_box_origin(), p_size)

## Z-A's font this text pane names (Univers Condensed / the DIN bitmaps).
func zfont() -> ZaFont:
	return ZaFont.by_name(font_name)

## The line height to draw at: the pane's font height, smaller when a line would overflow its box (the layouts' boxes
## are sized for the longest line the game puts there).
func text_h() -> float:
	var h := maxf(4.0, font_size)
	if text != "" and p_size.x > 0.0:
		if wraps():
			return h
		var f := zfont()
		var w := 0.0
		for line in text.split("\n"):
			w = maxf(w, f.width(line, h))
		if w > p_size.x:
			h = maxf(4.0, h * p_size.x / w)
	return h

## A box tall enough for two lines or more wraps its text at its width (Z-A's descriptions, messages); a one-line box
## shrinks the text to fit instead.
func wraps() -> bool:
	return p_size.y >= font_size * 1.25 * 2.0 + line_space

## The lines drawn at height `h`: the text's own line breaks, and in a wrapping box each long line broken at spaces.
func lines_at(h: float) -> PackedStringArray:
	var src := text.split("\n")
	if not wraps():
		return src
	var f := zfont()
	var out := PackedStringArray()
	for para in src:
		var line := ""
		for word in para.split(" "):
			var t: String = word if line == "" else line + " " + word
			if line != "" and f.width(t, h) > p_size.x:
				out.append(line)
				line = word
			else:
				line = t
		out.append(line)
	return out

func font_px() -> int:
	return zfont().px(text_h())

func text_width() -> float:
	if text == "":
		return 0.0
	var f := zfont()
	var h := text_h()
	var w := 0.0
	for line in lines_at(h):
		w = maxf(w, f.width(line, h))
	return w

## An alignment pane lines its visible children up in a row (or a column), packed with `spacing`; align_h 0 / 1 / 2
## = starting at the pane / centred on it / ending at it.
func layout_align() -> void:
	if kind != "ali":
		return
	# rows of parts / pictures were laid out by the layout tool already; only rows with text move (their width changes)
	var has_text := false
	for c in get_children():
		if c is Ui2dPane and (c as Ui2dPane).kind == "txt":
			has_text = true
	if not has_text:
		return
	var kids: Array = []
	var text_h := 0.0
	for c in get_children():
		if c is Ui2dPane and (c as Ui2dPane).kind == "txt":
			text_h = maxf(text_h, (c as Ui2dPane).p_size.y)
	for c in get_children():
		if c is Ui2dPane and (c as Ui2dPane).visible:
			var cp: Ui2dPane = c
			# a backdrop wider than the text row (the HP numbers' plate) keeps its place; icons and text pack
			if text_h > 0.0 and cp.kind == "pic" and cp.p_size.x > text_h * 1.6:
				continue
			kids.append(c)
	if kids.is_empty():
		return
	var sizes: Array = []
	var total := 0.0
	for c in kids:
		var cp: Ui2dPane = c
		var w := cp.p_size.y if vertical else (cp.text_width() if cp.kind == "txt" else (cp.draw_rect_local().size.x if cp.kind == "wnd" else cp.p_size.x))
		w *= absf(cp.p_scale.y if vertical else cp.p_scale.x)
		sizes.append(w)
		total += w
	total += spacing * (kids.size() - 1)
	# aligned inside the pane's own box (left edge / centre / right edge; a zero-size pane = its point)
	var bo := _box_origin()
	var span := p_size.y if vertical else p_size.x
	var b0 := bo.y if vertical else bo.x
	var start: float = [b0, b0 + (span - total) * 0.5, b0 + span - total][align_h] if align_h < 3 else b0 + (span - total) * 0.5
	var cur := start
	for i in kids.size():
		var cp: Ui2dPane = kids[i]
		var w: float = sizes[i]
		if vertical:
			var oy: float = ORIGIN_Y.get((cp.origin >> 2) & 3, 0.5)
			cp.position.y = cur + oy * w
		else:
			var ox: float = ORIGIN_X.get(cp.origin & 3, 0.5)
			# a text pane's glyphs sit inside its box by text_pos: place the box so the glyphs start at the cursor
			if cp.kind == "txt":
				var hx: float = [0.5, 0.0, 1.0][cp.text_pos & 3] if (cp.text_pos & 3) < 3 else 0.5
				cp.position.x = cur - (cp.p_size.x - w) * hx + ox * cp.p_size.x
			else:
				cp.position.x = cur + ox * w
		cur += w + spacing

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
				# a text pane has two colours: LT / RT set the top one, LB / RB the bottom one
				var ci: int = target / 4 if kind != "txt" else target / 8
				var c: Color = colors[ci]
				c[target % 4] = clampf(v / 255.0, 0, 1)
				colors[ci] = c
		"FLPS":
			# procedural shape (nn::ui2d rounded shapes): target 8 = the outline's width (Z-A's *_eff_* rings and
			# pulses, the Plus gauge's "ready" burst). The shape itself sits in the pane's system user data, which isn't
			# exported: drawn as a circle (square panes) or a pill.
			if target == 8:
				ps_stroke = maxf(0.0, v)
		"FLMC":
			if target < 4:
				black[target] = clampf(v / 255.0, 0, 1)
			elif target < 8:
				white[target - 4] = clampf(v / 255.0, 0, 1)
		"FLTS":
			if map1_is_main:
				if index == 1 and target < 5:
					tex_srt[target] = v
			elif index == 0 and target < 5:
				tex_srt[target] = v
			elif index == 1 and target < 5:
				tex2_srt[target] = v
		"FLTP":
			if index == (1 if map1_is_main else 0) and not tex_lock:
				var names: Array = anim.get("textures", [])
				var i := int(v)
				if i >= 0 and i < names.size():
					tex = Ui2d.texture(owner_layout.archive, String(names[i]))
