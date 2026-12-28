class_name HUD
extends CanvasLayer
## Everything drawn over the 3D view: info panel, clock, body bar, hints, help and body labels.
##
## Only the chips and the clock buttons are controls that take the mouse. All panels ignore it, so
## dragging and scrolling over them still moves the camera.

## The help shows itself at the start for this long, or until the first key, click or scroll.
const INTRO_SECONDS := 12.0

var labels_visible: bool = true:
	set(value):
		labels_visible = value
		labels.visible = value
		labels.process_mode = PROCESS_MODE_INHERIT if value else PROCESS_MODE_DISABLED
var help_visible: bool = false:
	set(value):
		if value != help_visible:
			help_visible = value
			help.fade_to(value)
			info.visible = not value  # the two overlap in a small window

# The parts, public for tests.
var info: InfoPanel
var clock: ClockPanel
var bar: BodyBar
var hint: HintLine
var help: HelpOverlay
var labels: BodyLabels

var _root: Control
var _captured: bool = false


func setup(system: SolarSystem, camera_rig: CameraRig) -> void:
	_root = Control.new()
	_root.name = "Root"
	_root.theme = UiStyle.build_theme()
	_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(_root)

	labels = BodyLabels.new()
	info = InfoPanel.new()
	clock = ClockPanel.new()
	bar = BodyBar.new()
	hint = HintLine.new()
	help = HelpOverlay.new()
	for part: Control in [labels, info, clock, bar, hint, help] as Array[Control]:
		_root.add_child(part)
	labels.setup(system, camera_rig)
	info.setup(camera_rig)
	clock.setup()
	bar.setup(system, camera_rig)
	hint.setup(camera_rig)
	help.setup()
	labels.blockers = [info, clock, bar, hint, help]

	UiStyle.pin(info, Vector2(0.0, 0.0))
	UiStyle.pin(clock, Vector2(1.0, 0.0))
	UiStyle.pin(bar, Vector2(0.5, 1.0), Vector2(0.0, 40.0))
	UiStyle.pin(hint, Vector2(0.0, 1.0), Vector2(UiStyle.MARGIN, 10.0))
	UiStyle.pin(help, Vector2(0.5, 0.5))

	help_visible = true
	create_tween().tween_callback(_end_intro).set_delay(INTRO_SECONDS)


## Hides or shows everything, for clean screenshots.
func set_hud_visible(v: bool) -> void:
	visible = v
	_root.process_mode = PROCESS_MODE_INHERIT if v else PROCESS_MODE_DISABLED


func _process(_delta: float) -> void:
	# In free flight the pointer is captured; clicks must then never land on a chip.
	var captured: bool = Input.mouse_mode == Input.MOUSE_MODE_CAPTURED
	if captured != _captured:
		_captured = captured
		_root.mouse_behavior_recursive = (
			Control.MOUSE_BEHAVIOR_DISABLED if captured else Control.MOUSE_BEHAVIOR_INHERITED
		)


## Only watches for the first input, and never consumes it.
func _input(event: InputEvent) -> void:
	var key := event as InputEventKey
	if key != null and key.physical_keycode == KEY_H:
		set_process_input(false)  # the H key toggles the help itself
	elif (
		(event.is_pressed() and not event is InputEventMouseMotion)
		or event is InputEventGesture
	):
		_end_intro()


func _unhandled_key_input(event: InputEvent) -> void:
	var key := event as InputEventKey
	if key == null or not key.pressed or key.echo:
		return
	if key.is_command_or_control_pressed() or key.alt_pressed:
		return
	match key.physical_keycode:
		KEY_H:
			# With the HUD hidden, H is the way back for someone who pressed U by accident.
			help_visible = not (help_visible and visible)
			set_hud_visible(true)
		KEY_L:
			labels_visible = not labels_visible
		KEY_U:
			set_hud_visible(not visible)
		_:
			return
	get_viewport().set_input_as_handled()


func _end_intro() -> void:
	if is_processing_input():
		set_process_input(false)
		help_visible = false
