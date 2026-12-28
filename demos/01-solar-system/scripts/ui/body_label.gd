class_name BodyLabel
extends Control
## Marker ring and name of one body. [BodyLabels] decides where it goes and whether it shows; this
## node eases towards that and draws. It never takes the mouse itself, see [BodyLabels].

## Smallest ring, so that a planet a few pixels wide can still be found.
const MIN_RING := 7.0
const RING_GAP := 4.5
## Planets with a disc between these radii (pixels) lose the ring: they can be seen without it.
const RING_FADE := Vector2(13.0, 24.0)
const FADE_RATE := 9.0
const MOVE_RATE := 14.0
const CLICK_RADIUS := 14.0
const TEXT_PADDING := Vector2(4.0, 3.0)

var body: CelestialBody
## Size of the drawn name.
var text_size: Vector2
## How far the body reaches sideways and up, in body radii: more than 1 with rings.
var reach := Vector2.ONE

# Set by BodyLabels every frame.
var anchor: Vector2  # the body's centre on screen
var disc: float  # its radius on screen, in pixels
var stretch: float = 1.0  # perspective widens things towards the screen edges by this much
var goal_alpha: float
var text_shown: bool
var text_goal: Vector2  # centre of the name, relative to the anchor
var slot: int = -1
var hovered: bool:
	set(value):
		if value != hovered:
			hovered = value
			queue_redraw()

var _text_offset: Vector2
var _text_alpha: float
# What the last _draw used, to notice when the picture is out of date.
var _drawn_offset: Vector2
var _drawn_text_alpha: float = -1.0
var _drawn_ring: float = -1.0
var _font: Font


func setup(target: CelestialBody) -> void:
	body = target
	name = target.display_name
	mouse_filter = MOUSE_FILTER_IGNORE
	modulate.a = 0.0
	_font = get_theme_default_font()
	var look: Dictionary = body.data["look"]
	if look.has("rings"):
		var rings: Dictionary = look["rings"]
		reach = Vector2(rings["outer_radii"], 1.5)
	text_size = _font.get_string_size(
		body.display_name, HORIZONTAL_ALIGNMENT_LEFT, -1.0, UiStyle.FONT_SIZE
	)


## Radius of the marker, which is also the space the name must keep clear.
func ring_radius() -> float:
	return maxf(MIN_RING, disc + RING_GAP)


## Where the name will rest, on screen.
func text_rect() -> Rect2:
	return Rect2(anchor + text_goal - text_size / 2.0, text_size)


## Where the name was last drawn; equals text_rect() once it has settled.
func drawn_text_rect() -> Rect2:
	return Rect2(position + _drawn_offset - text_size / 2.0, text_size)


func is_shown() -> bool:
	return goal_alpha > 0.3


func contains(point: Vector2) -> bool:
	if not is_shown():
		return false
	if point.distance_squared_to(anchor) < CLICK_RADIUS * CLICK_RADIUS:
		return true
	return text_shown and text_rect().grow_individual(
		TEXT_PADDING.x, TEXT_PADDING.y, TEXT_PADDING.x, TEXT_PADDING.y
	).has_point(point)


func animate(delta: float) -> void:
	var fade: float = 1.0 - exp(-FADE_RATE * delta)
	if modulate.a < 0.02:
		# Invisible until now: appear in place instead of sliding in.
		_text_offset = text_goal
		_text_alpha = 1.0 if text_shown else 0.0
	modulate.a = lerpf(modulate.a, goal_alpha, fade)
	visible = modulate.a > 0.01
	if not visible:
		return
	position = anchor
	_text_alpha = move_toward(_text_alpha, 1.0 if text_shown else 0.0, FADE_RATE * delta)
	_text_offset = _text_offset.lerp(text_goal, 1.0 - exp(-MOVE_RATE * delta))
	# Moving the node is free; only redraw when the picture itself changes.
	if (
		_text_alpha != _drawn_text_alpha
		or _text_offset.distance_squared_to(_drawn_offset) > 0.01
		or absf(ring_radius() - _drawn_ring) > 0.1
	):
		queue_redraw()


func _draw() -> void:
	_drawn_ring = ring_radius()
	_drawn_offset = _text_offset
	_drawn_text_alpha = _text_alpha
	var color: Color = Color.WHITE if hovered else body.color().lerp(Color.WHITE, 0.45)
	var ring_alpha: float = 1.0 - smoothstep(RING_FADE.x, RING_FADE.y, disc)
	if hovered:
		ring_alpha = 1.0
	if ring_alpha > 0.0:
		draw_arc(Vector2.ZERO, _drawn_ring, 0.0, TAU, 40, Color(color, 0.8 * ring_alpha), 1.2, true)
	if _text_alpha <= 0.0:
		return
	# draw_string starts at the left end of the base line.
	var origin: Vector2 = _text_offset - text_size / 2.0
	origin.y += _font.get_ascent(UiStyle.FONT_SIZE)
	var text_color: Color = UiStyle.ACCENT if hovered else UiStyle.TEXT
	draw_string_outline(
		_font, origin, body.display_name, HORIZONTAL_ALIGNMENT_LEFT, -1.0, UiStyle.FONT_SIZE,
		UiStyle.OUTLINE_SIZE, Color(UiStyle.OUTLINE, UiStyle.OUTLINE.a * _text_alpha)
	)
	draw_string(
		_font, origin, body.display_name, HORIZONTAL_ALIGNMENT_LEFT, -1.0, UiStyle.FONT_SIZE,
		Color(text_color, _text_alpha)
	)
