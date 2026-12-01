class_name SvRoot
extends Control
## A full-screen root for the Scarlet-style screens: a virtual screen whose short side is 720 units, scaled to the
## device. Children lay out inside `size` (e.g. 1280 x 720 in landscape, 865 x 720 on the Fold's open screen, 720 x 1544
## in portrait). Emits `resized` like any Control when the screen turns.

func _enter_tree() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	get_viewport().size_changed.connect(_fit)
	_fit()

func _exit_tree() -> void:
	if get_viewport().size_changed.is_connected(_fit):
		get_viewport().size_changed.disconnect(_fit)

func _fit() -> void:
	var vp := get_viewport().get_visible_rect().size
	var u := minf(vp.x, vp.y) / 720.0
	scale = Vector2(u, u)
	position = Vector2.ZERO
	size = vp / u

func is_wide() -> bool:
	return size.x >= size.y * 1.15
