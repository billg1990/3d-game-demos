class_name HintLine
extends HBoxContainer
## Bottom left: how to get help, and what the pointer does right now.

var _rig: CameraRig
var _hint: Label
var _captured: bool


func setup(rig: CameraRig) -> void:
	_rig = rig
	mouse_filter = MOUSE_FILTER_IGNORE
	add_theme_constant_override("separation", 6)
	add_child(UiStyle.label("H", UiStyle.KEY))
	add_child(UiStyle.label("help"))
	_hint = UiStyle.label("", UiStyle.DIM)
	add_child(_hint)
	rig.focus_changed.connect(func(_body: CelestialBody) -> void: _update())
	rig.mode_changed.connect(func(_mode: CameraRig.Mode) -> void: _update())
	_update()


func get_text() -> String:
	return _hint.text


func _process(_delta: float) -> void:
	# The engine has no signal for this.
	if _captured != (Input.mouse_mode == Input.MOUSE_MODE_CAPTURED):
		_update()


func _update() -> void:
	_captured = Input.mouse_mode == Input.MOUSE_MODE_CAPTURED
	if _rig.mode == CameraRig.Mode.FLY:
		_hint.text = "   Free flight - WASD to move, " + (
			"Esc frees the pointer" if _captured else "click empty space to steer again"
		)
	elif _rig.focus_body != null:
		_hint.text = "   Focus: %s - drag to orbit, scroll to zoom" % _rig.focus_body.display_name
