class_name TransportButton
extends Button
## A small media-player button. The symbols are drawn, not typed, because the built-in font does not
## have them.

enum Icon { SLOWER, PAUSE, PLAY, FASTER }

const SIZE := Vector2(30.0, 26.0)
## Half the height of a symbol.
const H := 5.0

var _shape: Icon


func _init() -> void:
	theme_type_variation = UiStyle.CHIP
	custom_minimum_size = SIZE
	UiStyle.make_mouse_only(self)


func set_shape(shape: Icon) -> void:
	_shape = shape
	queue_redraw()


func _draw() -> void:
	var color: Color = get_theme_color("font_disabled_color" if disabled else "font_color")
	var c: Vector2 = size / 2.0
	match _shape:
		Icon.SLOWER:
			_triangle(c + Vector2(-4.0, 0.0), -1.0, color)
			_triangle(c + Vector2(4.0, 0.0), -1.0, color)
		Icon.FASTER:
			_triangle(c + Vector2(-4.0, 0.0), 1.0, color)
			_triangle(c + Vector2(4.0, 0.0), 1.0, color)
		Icon.PLAY:
			_triangle(c, 1.2, color)
		Icon.PAUSE:
			draw_rect(Rect2(c + Vector2(-4.5, -H), Vector2(3.0, 2.0 * H)), color)
			draw_rect(Rect2(c + Vector2(1.5, -H), Vector2(3.0, 2.0 * H)), color)


## A triangle that points right (positive scale) or left (negative).
func _triangle(centre: Vector2, factor: float, color: Color) -> void:
	var points := PackedVector2Array([
		centre + Vector2(-3.5, -H) * factor,
		centre + Vector2(3.5, 0.0) * factor,
		centre + Vector2(-3.5, H) * factor,
	])
	draw_colored_polygon(points, color)
	points.append(points[0])
	draw_polyline(points, color, 1.0, true)
