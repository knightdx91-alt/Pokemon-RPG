class_name DsScreen
extends Control
## One 256x192 DS screen: stacked image layers drawn at a whole-number scale (nearest neighbour),
## plus the screen's master brightness (the DS fades a screen toward white or black in 16 steps).

const W := 256
const H := 192

var _layers: Dictionary = {}
var _fade: ColorRect

func _init() -> void:
	custom_minimum_size = Vector2(W, H)
	size = Vector2(W, H)
	clip_contents = true
	mouse_filter = Control.MOUSE_FILTER_IGNORE   # a DS screen is a picture: taps go to the scene
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	var back := ColorRect.new()
	back.color = Color.BLACK
	back.size = Vector2(W, H)
	back.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(back)

func add_layer(id: String, tex: Texture2D) -> TextureRect:
	var r := TextureRect.new()
	r.texture = tex
	r.size = Vector2(W, H)
	r.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	r.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(r)
	_layers[id] = r
	if _fade:
		move_child(_fade, -1)
	return r

func layer(id: String) -> TextureRect:
	return _layers[id]

## level 0..16 toward `color` (white or black), like the DS master brightness register.
func set_brightness(color: Color, level: float) -> void:
	if _fade == null:
		_fade = ColorRect.new()
		_fade.size = Vector2(W, H)
		_fade.mouse_filter = Control.MOUSE_FILTER_IGNORE
		add_child(_fade)
	var steps := clampf(roundf(level), 0.0, 16.0)
	_fade.color = Color(color.r, color.g, color.b, steps / 16.0)
	_fade.visible = steps > 0.0
