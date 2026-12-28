class_name InfoPanel
extends PanelContainer
## Top left: what the camera is looking at, or the flight status in free flight.

const WIDTH := 330.0
const KEY_WIDTH := 78.0
const FADE_OUT := 0.12
const FADE_IN := 0.22
## Fact key in the data file -> row title.
const FACTS: Dictionary[String, String] = {
	"diameter": "Diameter",
	"distance": "From Sun",
	"period": "Orbit",
	"day": "Day",
	"moons": "Moons",
}

## What the panel shows right now; it trails the camera by the short fade. Null in free flight.
var shown_body: CelestialBody

var _rig: CameraRig
var _title: Label
var _type: Label
var _rows: Dictionary[String, Array] = {}  # fact key -> [title label, value label]
var _live_title: Label
var _live_value: Label
var _live_number: int = -1
var _description: Label
var _fade: Tween


func setup(rig: CameraRig) -> void:
	_rig = rig
	mouse_filter = MOUSE_FILTER_IGNORE
	custom_minimum_size.x = WIDTH
	_build()
	rig.focus_changed.connect(func(_body: CelestialBody) -> void: _cross_fade())
	rig.mode_changed.connect(func(_mode: CameraRig.Mode) -> void: _cross_fade())
	_show_target()


## All visible text, top to bottom.
func get_text() -> String:
	var lines: PackedStringArray = [_title.text, _type.text]
	for row: Array in _rows.values():
		if (row[1] as Label).visible:
			lines.append("%s: %s" % [(row[0] as Label).text, (row[1] as Label).text])
	lines.append("%s: %s" % [_live_title.text, _live_value.text])
	lines.append(_description.text)
	return "\n".join(lines)


func _process(_delta: float) -> void:
	_update_live_row()


func _build() -> void:
	var column := VBoxContainer.new()
	column.mouse_filter = MOUSE_FILTER_IGNORE
	column.add_theme_constant_override("separation", 0)
	add_child(column)
	_title = UiStyle.label("", UiStyle.TITLE)
	column.add_child(_title)
	_type = UiStyle.label("", UiStyle.KEY)
	column.add_child(_type)
	column.add_child(_gap())
	var grid := GridContainer.new()
	grid.columns = 2
	grid.mouse_filter = MOUSE_FILTER_IGNORE
	grid.add_theme_constant_override("h_separation", 10)
	grid.add_theme_constant_override("v_separation", 3)
	column.add_child(grid)
	for key: String in FACTS:
		_rows[key] = _add_row(grid, FACTS[key])
	var live: Array = _add_row(grid, "")
	_live_title = live[0]
	_live_value = live[1]
	column.add_child(_gap())
	_description = UiStyle.label("", UiStyle.DIM)
	_description.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	column.add_child(_description)


func _gap() -> Control:
	var gap := Control.new()
	gap.mouse_filter = MOUSE_FILTER_IGNORE
	gap.custom_minimum_size.y = 9.0
	return gap


func _add_row(grid: GridContainer, title: String) -> Array[Label]:
	var key: Label = UiStyle.label(title, UiStyle.DIM)
	key.custom_minimum_size.x = KEY_WIDTH
	key.size_flags_vertical = SIZE_SHRINK_BEGIN
	grid.add_child(key)
	var value: Label = UiStyle.label()
	value.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	value.size_flags_horizontal = SIZE_EXPAND_FILL
	grid.add_child(value)
	return [key, value]


## The body to describe, or null for the free flight page.
func _target() -> CelestialBody:
	return _rig.focus_body if _rig.mode == CameraRig.Mode.FOCUS else null


func _cross_fade() -> void:
	if _fade != null:
		_fade.kill()
	_fade = create_tween()
	if _target() != shown_body:
		_fade.tween_property(self, "modulate:a", 0.0, FADE_OUT * modulate.a)
		_fade.tween_callback(_show_target)
	_fade.tween_property(self, "modulate:a", 1.0, FADE_IN)


func _show_target() -> void:
	shown_body = _target()
	var info: Dictionary = {}
	if shown_body != null:
		info = shown_body.data["info"]
		_title.text = shown_body.display_name
		_type.text = info["type"]
		_description.text = info["description"]
		_live_title.text = "Camera"
	else:
		_title.text = "Free flight"
		_type.text = "Exploring"
		_description.text = "Press F to return to the last body, or pick one below."
		_live_title.text = "Speed"
	for key: String in _rows:
		var text: String = info.get(key, "")
		for label: Label in _rows[key] as Array[Label]:
			label.visible = not text.is_empty()
		(_rows[key][1] as Label).text = text
	_live_number = -1
	_update_live_row()


## Runs every frame, but only builds a string when the displayed number changes.
func _update_live_row() -> void:
	var value: float = _rig.fly_speed
	if shown_body != null:
		var eye: Vector3 = _rig.camera.global_position
		value = eye.distance_to(shown_body.global_position) / shown_body.radius
	var number: int = roundi(value * 10.0)
	if number == _live_number:
		return
	_live_number = number
	var text: String = "%.1f" % value if value < 100.0 else "%d" % roundi(value)
	if shown_body != null:
		_live_value.text = text + " radii from the centre"
	else:
		_live_value.text = text + " units per second"
