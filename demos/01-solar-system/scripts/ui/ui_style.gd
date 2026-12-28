class_name UiStyle
extends RefCounted
## Colours, sizes and the theme shared by every HUD part. Change the look of the HUD here.

const TEXT := Color(0.92, 0.95, 1.0)
const TEXT_DIM := Color(0.67, 0.73, 0.83)
## The one accent colour: focused body, key names, paused state.
const ACCENT := Color(1.0, 0.79, 0.46)
const PANEL := Color(0.025, 0.04, 0.075, 0.74)
## For the help, which lies over whatever is on screen and holds a lot of text.
const PANEL_DENSE := Color(0.025, 0.04, 0.075, 0.92)
const PANEL_BORDER := Color(0.75, 0.85, 1.0, 0.12)
const OUTLINE := Color(0.0, 0.01, 0.03, 0.75)

const FONT_SIZE := 14
const TITLE_SIZE := 30
const DATE_SIZE := 20
const HEADING_SIZE := 18
## Distance of the panels from the window edge.
const MARGIN := 18.0
const RADIUS := 10
const OUTLINE_SIZE := 4

# Theme type variations; assign them to `theme_type_variation`.
const TITLE := &"TitleLabel"
const HEADING := &"HeadingLabel"
const DATE := &"DateLabel"
const DIM := &"DimLabel"
const KEY := &"KeyLabel"
const DENSE_PANEL := &"DensePanel"
const CHIP := &"ChipButton"
const CHIP_ACTIVE := &"ActiveChipButton"


static func build_theme() -> Theme:
	var font := FontVariation.new()
	# The built-in font is a semi-bold; thinning the strokes gives the light look without a file.
	font.base_font = ThemeDB.fallback_font
	font.variation_embolden = -0.3
	var theme := Theme.new()
	theme.default_font = font
	theme.default_font_size = FONT_SIZE
	theme.set_color("font_color", "Label", TEXT)
	theme.set_color("font_outline_color", "Label", OUTLINE)
	theme.set_constant("outline_size", "Label", OUTLINE_SIZE)
	theme.set_constant("line_spacing", "Label", 1)
	_add_label(theme, TITLE, TEXT, TITLE_SIZE)
	_add_label(theme, HEADING, TEXT, HEADING_SIZE)
	_add_label(theme, DATE, TEXT, DATE_SIZE)
	_add_label(theme, DIM, TEXT_DIM, FONT_SIZE)
	_add_label(theme, KEY, ACCENT, FONT_SIZE)
	var padding := Vector2(16.0, 12.0)
	theme.set_stylebox("panel", "PanelContainer", _box(PANEL, RADIUS, padding, PANEL_BORDER))
	theme.set_type_variation(DENSE_PANEL, "PanelContainer")
	theme.set_stylebox("panel", DENSE_PANEL, _box(PANEL_DENSE, RADIUS, padding * 1.4, PANEL_BORDER))
	_add_buttons(theme)
	return theme


## Pins a control to a corner, edge or the centre: (0, 0) is top left, (1, 1) bottom right. It keeps
## its minimum size and grows away from the pinned side.
static func pin(control: Control, anchor: Vector2, margin := Vector2(MARGIN, MARGIN)) -> void:
	control.anchor_left = anchor.x
	control.anchor_right = anchor.x
	control.anchor_top = anchor.y
	control.anchor_bottom = anchor.y
	var inward: Vector2 = (Vector2.ONE - 2.0 * anchor) * margin
	control.offset_left = inward.x
	control.offset_right = inward.x
	control.offset_top = inward.y
	control.offset_bottom = inward.y
	control.grow_horizontal = _growth(anchor.x)
	control.grow_vertical = _growth(anchor.y)


## A label that never takes the mouse.
static func label(text := "", variation := &"") -> Label:
	var node := Label.new()
	node.text = text
	node.theme_type_variation = variation
	node.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return node


## Makes a button that takes clicks but never the keyboard: with keyboard focus, Space and the
## arrows would operate the button instead of the game.
static func make_mouse_only(button: Button) -> void:
	button.focus_mode = Control.FOCUS_NONE
	button.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND


static func _growth(anchor: float) -> Control.GrowDirection:
	if anchor < 0.5:
		return Control.GROW_DIRECTION_END
	return Control.GROW_DIRECTION_BEGIN if anchor > 0.5 else Control.GROW_DIRECTION_BOTH


static func _add_label(theme: Theme, variation: StringName, color: Color, size: int) -> void:
	theme.set_type_variation(variation, "Label")
	theme.set_color("font_color", variation, color)
	theme.set_font_size("font_size", variation, size)


static func _add_buttons(theme: Theme) -> void:
	for type: StringName in [&"Button", CHIP, CHIP_ACTIVE] as Array[StringName]:
		var active: bool = type == CHIP_ACTIVE
		if type != &"Button":
			theme.set_type_variation(type, "Button")
		var padding := Vector2(9.0, 4.0)
		var idle := Color(ACCENT, 0.16) if active else Color(1.0, 1.0, 1.0, 0.0)
		theme.set_stylebox("normal", type, _box(idle, 6, padding))
		theme.set_stylebox("disabled", type, _box(Color(1.0, 1.0, 1.0, 0.0), 6, padding))
		theme.set_stylebox("hover", type, _box(Color(1.0, 1.0, 1.0, 0.13), 6, padding))
		theme.set_stylebox("pressed", type, _box(Color(ACCENT, 0.3), 6, padding))
		theme.set_color("font_color", type, ACCENT if active else TEXT)
		theme.set_color("font_hover_color", type, ACCENT if active else Color.WHITE)
		theme.set_color("font_pressed_color", type, ACCENT)
		theme.set_color("font_hover_pressed_color", type, ACCENT)
		theme.set_color("font_disabled_color", type, Color(TEXT_DIM, 0.35))


static func _box(
	color: Color, radius: int, padding: Vector2, border := Color.TRANSPARENT
) -> StyleBoxFlat:
	var box := StyleBoxFlat.new()
	box.bg_color = color
	box.set_corner_radius_all(radius)
	box.content_margin_left = padding.x
	box.content_margin_right = padding.x
	box.content_margin_top = padding.y
	box.content_margin_bottom = padding.y
	if border.a > 0.0:
		box.border_color = border
		box.set_border_width_all(1)
	return box
