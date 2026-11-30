class_name PokemonStage
extends TextureRect
## A transparent 3D stage for Ultra Moon Pokémon models, drawn as one layer of a 256x192 DsScreen. The viewport
## renders at 4x the DS resolution so the models stay sharp on the phone's screen; the rest of the picture keeps
## Platinum's pixels. Slots are placed along a row in DS pixel coordinates (x = centre, y = feet), `height` in DS
## pixels.

const RES := 4

var viewport: SubViewport
var camera: Camera3D
var models: Array = []   # [{node, slot}]

func _init() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	size = Vector2(256, 192)
	expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	stretch_mode = TextureRect.STRETCH_SCALE
	viewport = SubViewport.new()
	viewport.size = Vector2i(256 * RES, 192 * RES)
	viewport.transparent_bg = true
	viewport.own_world_3d = true
	viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	add_child(viewport)
	camera = Camera3D.new()
	camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	camera.size = 192.0          # world units = DS pixels vertically
	camera.position = Vector3(128, 96, 500)
	camera.far = 2000.0
	viewport.add_child(camera)
	var env := WorldEnvironment.new()
	env.environment = Environment.new()
	env.environment.background_mode = Environment.BG_CLEAR_COLOR
	viewport.add_child(env)
	texture = viewport.get_texture()

## Show the model at `path` with its feet at DS pixel (x, y_feet), scaled to `height` DS pixels tall.
func show_model(path: String, x: float, y_feet: float, height: float, motion := "battle_00") -> PokemonModel:
	var pm := PokemonModel.new()
	viewport.add_child(pm)
	if not pm.load_model(path):
		pm.queue_free()
		return null
	pm.play(motion)
	var b := pm.visible_aabb()
	var s := height / maxf(maxf(b.size.y, b.size.x * 0.8), 0.001)
	pm.scale = Vector3(s, s, s)
	pm.position = Vector3(x - (b.position.x + b.size.x / 2.0) * s, (192.0 - y_feet) - b.position.y * s, 0)
	models.append(pm)
	return pm

func clear() -> void:
	for m in models:
		m.queue_free()
	models.clear()
