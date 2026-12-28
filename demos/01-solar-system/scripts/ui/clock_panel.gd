class_name ClockPanel
extends PanelContainer
## Top right: simulated date, speed, and buttons for people who prefer the pointer.

const WIDTH := 290.0
const MINUTES_PER_DAY := 1440.0

var slower_button: TransportButton
var pause_button: TransportButton
var faster_button: TransportButton

var _date: Label
var _time: Label
var _speed: Label
var _shown_minute: int = -1


func setup() -> void:
	mouse_filter = MOUSE_FILTER_IGNORE
	custom_minimum_size.x = WIDTH
	var column := VBoxContainer.new()
	column.mouse_filter = MOUSE_FILTER_IGNORE
	column.add_theme_constant_override("separation", 4)
	add_child(column)

	var date_row: HBoxContainer = _row(column)
	_date = UiStyle.label("", UiStyle.DATE)
	_date.size_flags_horizontal = SIZE_EXPAND_FILL
	date_row.add_child(_date)
	_time = UiStyle.label("", UiStyle.DIM)
	_time.size_flags_vertical = SIZE_SHRINK_CENTER
	date_row.add_child(_time)

	var speed_row: HBoxContainer = _row(column)
	_speed = UiStyle.label()
	_speed.size_flags_horizontal = SIZE_EXPAND_FILL
	_speed.size_flags_vertical = SIZE_SHRINK_CENTER
	speed_row.add_child(_speed)
	slower_button = _add_button(speed_row, TransportButton.Icon.SLOWER, SimClock.slower)
	pause_button = _add_button(speed_row, TransportButton.Icon.PAUSE, SimClock.toggle_pause)
	faster_button = _add_button(speed_row, TransportButton.Icon.FASTER, SimClock.faster)

	SimClock.speed_changed.connect(_update_speed)
	_update_speed()
	_update_date()


## The displayed date, time and speed as one line.
func get_text() -> String:
	return "%s %s %s" % [_date.text, _time.text, _speed.text]


func _process(_delta: float) -> void:
	_update_date()


func _update_date() -> void:
	var minute: int = floori(SimClock.sim_days * MINUTES_PER_DAY)
	if minute == _shown_minute:
		return
	_shown_minute = minute
	var text: String = SimClock.get_date_string()
	var split: int = text.find(" ")
	_date.text = text.left(split)
	_time.text = text.substr(split + 1)


func _update_speed() -> void:
	# While paused, keep showing the speed it will resume with: the speed keys still work then.
	_speed.text = SimClock.get_speed_label()
	if SimClock.paused:
		_speed.text += "  (%s)" % SimClock.SPEED_LABELS[SimClock.speed_index]
	_speed.theme_type_variation = UiStyle.KEY if SimClock.paused else &""
	pause_button.set_shape(
		TransportButton.Icon.PLAY if SimClock.paused else TransportButton.Icon.PAUSE
	)
	pause_button.theme_type_variation = UiStyle.CHIP_ACTIVE if SimClock.paused else UiStyle.CHIP
	slower_button.disabled = SimClock.speed_index == 0
	faster_button.disabled = SimClock.speed_index == SimClock.SPEED_STEPS.size() - 1


func _row(column: VBoxContainer) -> HBoxContainer:
	var row := HBoxContainer.new()
	row.mouse_filter = MOUSE_FILTER_IGNORE
	row.add_theme_constant_override("separation", 4)
	column.add_child(row)
	return row


func _add_button(
	row: HBoxContainer, shape: TransportButton.Icon, action: Callable
) -> TransportButton:
	var button := TransportButton.new()
	button.set_shape(shape)
	button.pressed.connect(action)
	row.add_child(button)
	return button
