extends Node
## Which controls are in hand right now (autoload `InputMode`), the Marrowmark way: it follows the last
## thing actually used, never asks. Touch the screen and the touch controls show; press a pad button or
## move a stick (past PAD_WAKE) and they hide; a key press counts as keyboard. Nothing is consumed here.

signal scheme_changed(scheme: int)
enum { TOUCH, PAD, KEYBOARD }
const PAD_WAKE := 0.45

var scheme := TOUCH if OS.has_feature("mobile") else KEYBOARD

func is_touch() -> bool:
	return scheme == TOUCH

func _input(e: InputEvent) -> void:
	var s := scheme
	if e is InputEventScreenTouch or e is InputEventScreenDrag:
		s = TOUCH
	elif e is InputEventJoypadButton and e.pressed:
		s = PAD
	elif e is InputEventJoypadMotion and absf(e.axis_value) > PAD_WAKE:
		s = PAD
	elif e is InputEventKey and e.pressed and not e.echo:
		s = KEYBOARD
	if s != scheme:
		scheme = s
		scheme_changed.emit(s)
