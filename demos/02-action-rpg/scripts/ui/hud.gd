class_name HUD
extends CanvasLayer
## Everything drawn over the game: controls hint (H), "Click to play", a line for short messages and
## the debug overlay (I). Built in code; colours and sizes come from UiStyle.

## Seconds a message stays, and how long it takes to fade after that.
const TOAST_TIME := 2.0
const TOAST_FADE := 0.4
## The banner of a new character says who made it, which takes longer to read.
const BANNER_TIME := 5.0
## Longest line of the small print before it wraps, in points.
const NOTE_WIDTH := 480.0

var _root := Control.new()
var _hint := ControlsHint.new()
var _overlay := DebugOverlay.new()
var _click_to_play: PanelContainer = UiStyle.panel()
var _toast: PanelContainer = UiStyle.panel()
var _toast_label: Label = UiStyle.label()
var _toast_note: Label = UiStyle.label("", UiStyle.DIM)
var _toast_left: float = 0.0
var _player: Player


func _ready() -> void:
	_root.theme = UiStyle.build_theme()
	_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_root)
	_root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)

	_root.add_child(_hint)
	UiStyle.pin(_hint, Vector2(0.0, 1.0))
	_hint.visible = Settings.get_value(&"show_hint", true)

	_root.add_child(_overlay)
	# Opposite the hint: with a level that has much to report the two would meet on one side.
	UiStyle.pin(_overlay, Vector2(1.0, 0.0))
	_overlay.visible = false

	_click_to_play.add_child(UiStyle.label("Click to play", UiStyle.HEADING))
	_root.add_child(_click_to_play)
	# Below the character, who stands in the middle.
	UiStyle.pin(_click_to_play, Vector2(0.5, 0.97))

	var lines := VBoxContainer.new()
	lines.mouse_filter = Control.MOUSE_FILTER_IGNORE
	lines.add_theme_constant_override("separation", 2)
	for label: Label in [_toast_label, _toast_note] as Array[Label]:
		label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		lines.add_child(label)
	_toast.add_child(lines)
	_root.add_child(_toast)
	UiStyle.pin(_toast, Vector2(0.5, 0.0), Vector2(0.0, 28.0))
	_toast.visible = false


func setup(player: Player, camera_rig: FollowCamera, world: GameWorld) -> void:
	_player = player
	_overlay.setup(player, camera_rig, world)
	_click_to_play.visible = not camera_rig.pointer_captured
	camera_rig.pointer_capture_changed.connect(
		func(captured: bool) -> void: _click_to_play.visible = not captured
	)
	camera_rig.sensitivity_changed.connect(
		func(degrees: float) -> void: show_toast("Look sensitivity %.2f" % degrees)
	)
	player.walking_changed.connect(
		func(walking: bool) -> void: show_toast("Pace: walk" if walking else "Pace: jog")
	)
	camera_rig.shoulder_view_changed.connect(
		func(over: bool) -> void: show_toast("View: over the shoulder" if over else "View: centred")
	)
	player.visual.character_changed.connect(_show_character)


## Hides everything, for clean screenshots.
func set_hud_visible(shown: bool) -> void:
	visible = shown


## Shows a short message near the top; a new one replaces the old one. `note` is small print below it.
func show_toast(text: String, note := "", time := TOAST_TIME) -> void:
	_toast_label.text = text
	_toast_label.theme_type_variation = &"" if note.is_empty() else UiStyle.HEADING
	_toast_note.text = _wrap(note)
	_toast_note.visible = not note.is_empty()
	# Shrink back to the new text; a container only ever grows by itself.
	_toast.reset_size()
	_toast.visible = true
	_toast.modulate.a = 1.0
	_toast_left = time + TOAST_FADE


## Breaks a text into lines of at most NOTE_WIDTH. (A label that wraps by itself does not know its height
## until the next layout, and the panel around it would flash up as tall as the window.)
func _wrap(text: String) -> String:
	var font: Font = _toast_note.get_theme_font(&"font")
	var lines: PackedStringArray = [""]
	for word: String in text.split(" ", false):
		var longer: String = (lines[-1] + " " + word).strip_edges()
		var width: float = font.get_string_size(longer, HORIZONTAL_ALIGNMENT_LEFT, -1, UiStyle.FONT_SIZE).x
		if width <= NOTE_WIDTH or lines[-1].is_empty():
			lines[-1] = longer
		else:
			lines.append(word)
	return "\n".join(lines)


## This project studies who (or what) made which character, so the moment of switching says it.
func _show_character(display_name: String) -> void:
	var made_by: String = _player.visual.get_character_info().get("made_by", "")
	show_toast(display_name, made_by, TOAST_TIME if made_by.is_empty() else BANNER_TIME)


func set_overlay_visible(shown: bool) -> void:
	_overlay.visible = shown
	if shown:
		_overlay.refresh()


func _process(delta: float) -> void:
	if _toast_left <= 0.0:
		return
	_toast_left -= delta
	_toast.modulate.a = clampf(_toast_left / TOAST_FADE, 0.0, 1.0)
	_toast.visible = _toast_left > 0.0


func _unhandled_key_input(event: InputEvent) -> void:
	var key := event as InputEventKey
	if key == null or not key.pressed or key.echo:
		return
	if key.is_command_or_control_pressed() or key.alt_pressed:
		return
	match key.physical_keycode:
		KEY_H:
			_hint.visible = not _hint.visible
			Settings.set_value(&"show_hint", _hint.visible)
		KEY_I:
			set_overlay_visible(not _overlay.visible)
		_:
			return
	get_viewport().set_input_as_handled()
