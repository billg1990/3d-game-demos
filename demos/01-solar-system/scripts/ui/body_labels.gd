class_name BodyLabels
extends Control
## Places a marker and a name over every body in the 3D view.
##
## The names are not GUI controls: a control would swallow scrolling and pinching over it. Clicks
## are read in _unhandled_input instead, where the HUD comes before the camera because it is lower
## in the scene tree, and everything that is not a click on a name passes on to the camera.

## Bodies between these radii (pixels) fade their label out; the name is in the info panel then.
const DISC_FADE := Vector2(70.0, 110.0)
## A moon closer to its planet than this (pixels) is not labelled.
const MOON_CLEARANCE := 36.0
## Bodies smaller than this (pixels) are not worth an occlusion test.
const MIN_OCCLUDER := 2.0
const TEXT_GAP := Vector2(5.0, 1.0)
## Directions from the body to its name, best first.
const SLOTS: Array[Vector2] = [
	Vector2(1.0, 0.0), Vector2(-1.0, 0.0), Vector2(0.0, -1.0), Vector2(0.0, 1.0),
	Vector2(0.7, -0.7), Vector2(0.7, 0.7), Vector2(-0.7, -0.7), Vector2(-0.7, 0.7),
]
## Staying in the current slot is worth this many steps down the list; stops names from flapping.
const KEEP_BONUS := 3.5
## Lying on a large disc is legible but not nice.
const DISC_PENALTY := 10.0
const BLOCKED := 1000.0

## Panels that names must not run under.
var blockers: Array[Control] = []

var _rig: CameraRig
var _labels: Array[BodyLabel] = []  # in the order of the bodies: earlier ones choose first
var _hovered: BodyLabel
var _pressed: BodyLabel
var _blocked_rects: Array[Rect2] = []  # of the visible blockers, refreshed every frame
var _mouse: Vector2 = Vector2.INF


func setup(system: SolarSystem, rig: CameraRig) -> void:
	_rig = rig
	mouse_filter = MOUSE_FILTER_IGNORE
	set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	# After the camera has moved, or the names would trail one frame behind the planets.
	process_priority = 100
	for body: CelestialBody in system.bodies:
		var label := BodyLabel.new()
		add_child(label)
		label.setup(body)
		_labels.append(label)


func get_label(body: CelestialBody) -> BodyLabel:
	for label: BodyLabel in _labels:
		if label.body == body:
			return label
	return null


func _process(delta: float) -> void:
	_blocked_rects.clear()
	for panel: Control in blockers:
		if panel.is_visible_in_tree():
			_blocked_rects.append(panel.get_global_rect())
	_project()
	_update_hover()
	_place_names()
	for label: BodyLabel in _labels:
		label.animate(delta)


func _input(event: InputEvent) -> void:
	var motion := event as InputEventMouseMotion
	if motion != null:
		_mouse = (make_input_local(motion) as InputEventMouseMotion).position


func _unhandled_input(event: InputEvent) -> void:
	var click := event as InputEventMouseButton
	if click == null or click.button_index != MOUSE_BUTTON_LEFT:
		return
	if click.pressed:
		_pressed = _label_at((make_input_local(click) as InputEventMouseButton).position)
		if _pressed != null:
			get_viewport().set_input_as_handled()
	elif _pressed != null:
		get_viewport().set_input_as_handled()
		if _label_at((make_input_local(click) as InputEventMouseButton).position) == _pressed:
			_rig.focus_on(_pressed.body)
		_pressed = null


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_MOUSE_EXIT:
		_mouse = Vector2.INF
	elif what == NOTIFICATION_VISIBILITY_CHANGED and not is_visible_in_tree():
		_pressed = null
		_set_hovered(null)


## Finds every body on screen and decides which ones may have a label.
func _project() -> void:
	var camera: Camera3D = _rig.camera
	var eye: Vector3 = camera.global_position
	var forward: Vector3 = -camera.global_basis.z.normalized()
	var focal: float = size.y / 2.0 / tan(deg_to_rad(camera.fov) / 2.0)
	var screen := Rect2(Vector2.ZERO, size)
	for label: BodyLabel in _labels:
		var centre: Vector3 = label.body.global_position
		if camera.is_position_behind(centre):
			label.disc = 0.0
			label.goal_alpha = 0.0
			continue
		var radius: float = label.body.radius
		var depth: float = (centre - eye).dot(forward)
		label.anchor = camera.unproject_position(centre)
		label.disc = focal * radius / sqrt(maxf(depth * depth - radius * radius, 1e-6))
		label.stretch = eye.distance_to(centre) / maxf(depth, 1e-3)
		label.goal_alpha = 1.0 - smoothstep(DISC_FADE.x, DISC_FADE.y, label.disc)
		if not screen.has_point(label.anchor) or _is_blocked(Rect2(label.anchor, Vector2.ZERO)):
			label.goal_alpha = 0.0
	for label: BodyLabel in _labels:
		if label.goal_alpha > 0.0 and (_is_occluded(label, eye) or _is_crowded_moon(label)):
			label.goal_alpha = 0.0


func _is_occluded(label: BodyLabel, eye: Vector3) -> bool:
	var ray: Vector3 = label.body.global_position - eye
	var ray_squared: float = ray.length_squared()
	for other: BodyLabel in _labels:
		if other == label or other.disc < MIN_OCCLUDER:
			continue
		var to_other: Vector3 = other.body.global_position - eye
		var along: float = to_other.dot(ray) / ray_squared
		if along <= 0.0 or along >= 1.0:
			continue
		var radius: float = other.body.radius
		if (to_other - ray * along).length_squared() < radius * radius:
			return true
	return false


func _is_crowded_moon(label: BodyLabel) -> bool:
	if label.body.kind != "moon":
		return false
	for other: BodyLabel in _labels:
		if other.body == label.body.parent_body:
			return label.anchor.distance_to(other.anchor) < MOON_CLEARANCE
	return false


func _is_blocked(rect: Rect2) -> bool:
	for blocked: Rect2 in _blocked_rects:
		if blocked.intersects(rect, true):
			return true
	return false


## Gives each name the best free place around its body. Names that find none stay hidden; the marker
## remains, and hovering it brings the name up.
func _place_names() -> void:
	for label: BodyLabel in _labels:
		label.text_shown = false
	if _hovered != null:
		_place_name(_hovered)
	for label: BodyLabel in _labels:
		if label != _hovered and label.goal_alpha > 0.0:
			_place_name(label)


func _place_name(label: BodyLabel) -> void:
	var best: int = -1
	var best_cost: float = BLOCKED
	if label.slot >= 0:
		var cost: float = _slot_cost(label, label.slot) - KEEP_BONUS
		if cost < best_cost:
			best_cost = cost
			best = label.slot
	for slot: int in SLOTS.size():
		if slot >= best_cost:
			break  # later slots cost at least their number, so none can be better
		var cost: float = _slot_cost(label, slot)
		if cost < best_cost:
			best_cost = cost
			best = slot
	label.text_shown = best >= 0
	if best < 0:
		best = maxi(label.slot, 0)
	label.slot = best
	label.text_goal = _slot_offset(label, best)


## Centre of the name relative to the body when it uses the given slot.
func _slot_offset(label: BodyLabel, slot: int) -> Vector2:
	var direction: Vector2 = SLOTS[slot]
	var ring := Vector2(label.ring_radius(), label.ring_radius())
	var reach: Vector2 = ring.max(label.disc * label.stretch * label.reach)
	return direction * reach + direction.sign() * (label.text_size / 2.0 + TEXT_GAP)


## The slot's number plus penalties for what the name would lie on; BLOCKED or more if it cannot.
func _slot_cost(label: BodyLabel, slot: int) -> float:
	label.text_goal = _slot_offset(label, slot)
	var rect: Rect2 = label.text_rect().grow(2.0)
	if not Rect2(Vector2.ZERO, size).encloses(rect) or _is_blocked(rect):
		return 2.0 * BLOCKED
	var cost: float = slot
	for other: BodyLabel in _labels:
		if other == label or other.disc <= 0.0:
			continue
		if other.text_shown and other.text_rect().intersects(rect):
			return 2.0 * BLOCKED
		# Distance from the other body's marker to the nearest point of the name.
		var nearest: Vector2 = other.anchor.clamp(rect.position, rect.end)
		var is_large: bool = other.disc > DISC_FADE.x
		if not is_large and other.goal_alpha <= 0.0:
			continue
		var clearance: float = other.disc if is_large else other.ring_radius()
		if nearest.distance_squared_to(other.anchor) < clearance * clearance:
			if not is_large:
				return 2.0 * BLOCKED
			cost += DISC_PENALTY
	return cost


func _label_at(point: Vector2) -> BodyLabel:
	if Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		return null
	var found: BodyLabel = null
	for label: BodyLabel in _labels:
		if label.contains(point) and (
			found == null
			or point.distance_squared_to(label.anchor) < point.distance_squared_to(found.anchor)
		):
			found = label
	return found


func _update_hover() -> void:
	var over_control: bool = get_viewport().gui_get_hovered_control() != null
	_set_hovered(null if over_control else _label_at(_mouse))


func _set_hovered(label: BodyLabel) -> void:
	if label == _hovered:
		return
	if _hovered != null:
		_hovered.hovered = false
	_hovered = label
	if label != null:
		label.hovered = true
	Input.set_default_cursor_shape(
		Input.CURSOR_ARROW if label == null else Input.CURSOR_POINTING_HAND
	)
