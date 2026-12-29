class_name ControlsHint
extends PanelContainer
## The list of controls in the bottom left corner.

const ROWS: Dictionary[String, String] = {
	"W A S D": "Move",
	"Shift": "Sprint (hold)",
	"X": "Walk / jog",
	"Space": "Jump (hold: higher)",
	"Click or F": "Swing the sword",
	"Mouse, arrows": "Look around",
	"Scroll, pinch": "Zoom",
	"V": "View: centred / over the shoulder",
	"[  ]": "Look sensitivity",
	"Esc": "Free the pointer",
	"C / T": "Next character / attack style",
	"G / R": "Graphics quality / back to start",
	"Alt + Enter": "Full screen",
	"H / I": "This list / debug info",
}


func _init() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	var grid := GridContainer.new()
	grid.columns = 2
	grid.mouse_filter = Control.MOUSE_FILTER_IGNORE
	grid.add_theme_constant_override("h_separation", 16)
	grid.add_theme_constant_override("v_separation", 2)
	add_child(grid)
	for keys: String in ROWS:
		# macOS calls the same key Option.
		var printed: String = keys.replace("Alt", "Option") if OS.has_feature("macos") else keys
		grid.add_child(UiStyle.label(printed, UiStyle.KEY))
		grid.add_child(UiStyle.label(ROWS[keys]))
