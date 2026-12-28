class_name BodyBar
extends PanelContainer
## Bottom centre: one chip per body with its number key; the focused one is highlighted.

var _rig: CameraRig
var _chips: Dictionary[CelestialBody, Button] = {}


func setup(system: SolarSystem, rig: CameraRig) -> void:
	_rig = rig
	mouse_filter = MOUSE_FILTER_IGNORE
	var row := HBoxContainer.new()
	row.mouse_filter = MOUSE_FILTER_IGNORE
	row.add_theme_constant_override("separation", 2)
	add_child(row)
	for body: CelestialBody in system.bodies:
		var chip := Button.new()
		chip.text = "%d %s" % [body.hotkey, body.display_name]
		UiStyle.make_mouse_only(chip)
		chip.pressed.connect(func() -> void: _rig.focus_on(body))
		row.add_child(chip)
		_chips[body] = chip
	rig.focus_changed.connect(func(_body: CelestialBody) -> void: _update())
	rig.mode_changed.connect(func(_mode: CameraRig.Mode) -> void: _update())
	_update()


func get_chip(body: CelestialBody) -> Button:
	return _chips[body]


func is_highlighted(body: CelestialBody) -> bool:
	return _chips[body].theme_type_variation == UiStyle.CHIP_ACTIVE


func _update() -> void:
	for body: CelestialBody in _chips:
		var active: bool = _rig.mode == CameraRig.Mode.FOCUS and body == _rig.focus_body
		_chips[body].theme_type_variation = UiStyle.CHIP_ACTIVE if active else UiStyle.CHIP
