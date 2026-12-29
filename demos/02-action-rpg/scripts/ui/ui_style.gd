class_name UiStyle
extends RefCounted
## Colours, sizes and the theme shared by every HUD part. Change the look of the HUD here.

const TEXT := Color(0.96, 0.95, 0.9)
const TEXT_DIM := Color(0.78, 0.79, 0.72)
## The one accent colour: key names.
const ACCENT := Color(1.0, 0.81, 0.45)
const PANEL := Color(0.05, 0.06, 0.045, 0.66)
const PANEL_BORDER := Color(1.0, 0.95, 0.8, 0.12)
const OUTLINE := Color(0.02, 0.02, 0.01, 0.8)

const FONT_SIZE := 14
const HEADING_SIZE := 22
## Distance of the panels from the window edge.
const MARGIN := 18.0
const RADIUS := 8
const OUTLINE_SIZE := 4

# Theme type variations; assign them to `theme_type_variation`.
const HEADING := &"HeadingLabel"
const DIM := &"DimLabel"
const KEY := &"KeyLabel"


static func build_theme() -> Theme:
	var font := FontVariation.new()
	# The built-in font is a semi-bold; thinning the strokes gives a lighter look without a font file.
	font.base_font = ThemeDB.fallback_font
	font.variation_embolden = -0.3
	var theme := Theme.new()
	theme.default_font = font
	theme.default_font_size = FONT_SIZE
	theme.set_color("font_color", "Label", TEXT)
	theme.set_color("font_outline_color", "Label", OUTLINE)
	theme.set_constant("outline_size", "Label", OUTLINE_SIZE)
	theme.set_constant("line_spacing", "Label", 1)
	_add_label(theme, HEADING, TEXT, HEADING_SIZE)
	_add_label(theme, DIM, TEXT_DIM, FONT_SIZE)
	_add_label(theme, KEY, ACCENT, FONT_SIZE)
	var box := StyleBoxFlat.new()
	box.bg_color = PANEL
	box.set_corner_radius_all(RADIUS)
	box.border_color = PANEL_BORDER
	box.set_border_width_all(1)
	box.content_margin_left = 14.0
	box.content_margin_right = 14.0
	box.content_margin_top = 10.0
	box.content_margin_bottom = 10.0
	theme.set_stylebox("panel", "PanelContainer", box)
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


## A panel that never takes the mouse.
static func panel() -> PanelContainer:
	var node := PanelContainer.new()
	node.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return node


static func _growth(anchor: float) -> Control.GrowDirection:
	if anchor < 0.5:
		return Control.GROW_DIRECTION_END
	return Control.GROW_DIRECTION_BEGIN if anchor > 0.5 else Control.GROW_DIRECTION_BOTH


static func _add_label(theme: Theme, variation: StringName, color: Color, size: int) -> void:
	theme.set_type_variation(variation, "Label")
	theme.set_color("font_color", variation, color)
	theme.set_font_size("font_size", variation, size)
