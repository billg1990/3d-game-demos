class_name HelpOverlay
extends PanelContainer
## Centred list of all controls.

const FADE := 0.18
const KEY_WIDTH := 172.0
const ACTION_WIDTH := 214.0
## Columns -> groups -> [keys, action].
const COLUMNS: Array[Dictionary] = [
	{
		"Camera - focus": [
			["0,  1 to 8,  9", "Sun, planets, Moon"],
			["Tab,  Shift+Tab", "Next, previous body"],
			["Click a body or name", "Go there"],
			["Drag,  arrow keys", "Orbit around the body"],
			["Two-finger scroll,  pinch", "Zoom (or mouse wheel)"],
			["V", "Overview of the system"],
		],
		"Camera - free flight": [
			["F", "Free flight on / off"],
			["W A S D", "Fly (also starts free flight)"],
			["E,  Q", "Up, down"],
			["Pointer,  arrow keys", "Look around"],
			["Shift", "Boost"],
			["Two-finger scroll", "Change speed (or mouse wheel)"],
			["Esc", "Release the pointer"],
		],
	},
	{
		"Time": [
			["Space", "Pause / resume"],
			[".  or  =", "Faster"],
			[",  or  -", "Slower"],
			["R", "Back to today, normal speed"],
		],
		"View": [
			["H", "This help"],
			["L", "Names of the bodies"],
			["O", "Orbit lines"],
			["U", "Hide / show all panels"],
			["Option+Enter", "Full screen"],
			["Cmd+Q", "Quit"],
		],
	},
]

var _fade: Tween


func setup() -> void:
	mouse_filter = MOUSE_FILTER_IGNORE
	theme_type_variation = UiStyle.DENSE_PANEL
	visible = false
	modulate.a = 0.0
	var page := VBoxContainer.new()
	page.mouse_filter = MOUSE_FILTER_IGNORE
	page.add_theme_constant_override("separation", 10)
	add_child(page)
	page.add_child(UiStyle.label("Controls", UiStyle.HEADING))
	var columns := HBoxContainer.new()
	columns.mouse_filter = MOUSE_FILTER_IGNORE
	columns.add_theme_constant_override("separation", 28)
	page.add_child(columns)
	for groups: Dictionary in COLUMNS:
		var column := VBoxContainer.new()
		column.mouse_filter = MOUSE_FILTER_IGNORE
		column.add_theme_constant_override("separation", 14)
		columns.add_child(column)
		for title: String in groups:
			column.add_child(_group(title, groups[title]))


func fade_to(shown: bool) -> void:
	if _fade != null:
		_fade.kill()
	_fade = create_tween()
	if shown:
		visible = true
		_fade.tween_property(self, "modulate:a", 1.0, FADE)
	else:
		_fade.tween_property(self, "modulate:a", 0.0, FADE)
		_fade.tween_callback(hide)


func _group(title: String, rows: Array) -> VBoxContainer:
	var group := VBoxContainer.new()
	group.mouse_filter = MOUSE_FILTER_IGNORE
	group.add_theme_constant_override("separation", 3)
	group.add_child(UiStyle.label(title, UiStyle.DIM))
	var grid := GridContainer.new()
	grid.columns = 2
	grid.mouse_filter = MOUSE_FILTER_IGNORE
	grid.add_theme_constant_override("h_separation", 12)
	grid.add_theme_constant_override("v_separation", 3)
	group.add_child(grid)
	for row: Array in rows:
		var keys: Label = UiStyle.label(row[0], UiStyle.KEY)
		keys.custom_minimum_size.x = KEY_WIDTH
		grid.add_child(keys)
		var action: Label = UiStyle.label(row[1])
		action.custom_minimum_size.x = ACTION_WIDTH
		grid.add_child(action)
	return group
