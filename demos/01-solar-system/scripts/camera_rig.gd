class_name CameraRig
extends Node3D
## The player's camera. In focus mode it orbits a body and follows it; in free flight it goes where
## the player steers it. Every focus change is a smooth flight (see CameraTransition).
##
## Angles: yaw 0 looks from +Z and turns towards +X; positive orbit pitch looks from the north.

## The followed body changed; null when free flight starts.
signal focus_changed(body: CelestialBody)
signal mode_changed(mode: Mode)

enum Mode { FOCUS, FLY }

const FOV := 60.0
const NEAR := 0.03
const FAR := 4000.0

## Sun-centred view with the inner planets and Jupiter's orbit in frame.
const OVERVIEW_YAW := 20.0
const OVERVIEW_PITCH := 32.0
const OVERVIEW_DISTANCE := 17.0
## Arrival distances in body radii; a ringed planet counts with the radius of its rings.
const PLANET_DISTANCE := 3.8
const STAR_DISTANCE := 6.0
const RINGED_DISTANCE := 2.7
## Angle between the Sun and the arriving camera: lit, but with a visible terminator.
const MIN_SUN_ANGLE := 30.0
const MAX_SUN_ANGLE := 60.0
const ARRIVAL_PITCH := 14.0
## Tried in this order until the rings are open enough and seen from their lit side.
const RINGED_PITCHES: Array[float] = [16.0, 26.0, 36.0, -16.0, -26.0, -36.0]
const MIN_RING_OPENING := 12.0

const MIN_DISTANCE_IN_RADII := 1.2
## Scene units: the whole system fits, and the camera cannot get lost.
const MAX_ORBIT_DISTANCE := 500.0
const MAX_FLY_DISTANCE := 1000.0
const MAX_ORBIT_PITCH := 85.0
const MAX_LOOK_PITCH := 89.0
const MIN_FLY_SPEED := 0.5
const MAX_FLY_SPEED := 500.0
## A press that moves less than this (in 1280x720 canvas pixels) is a click.
const CLICK_SLOP := 6.0
## Largest step a single scroll or pinch event can make, as a natural logarithm (0.15 = 16 %).
const MAX_SCROLL_STEP := 0.15
## How far (natural logarithm) scrolling can run ahead of the smoothed zoom: at most a factor of 3.
const MAX_ZOOM_LEAD := 1.1
## Longest mouse movement one event can make; capturing the pointer may produce a bogus jump.
const MAX_LOOK_STEP := 250.0
## Godot 4.8 sends every pan and magnify event to the scene twice (core/input/input.cpp dispatches
## gestures once by themselves and once with all other events), so each delivery counts for half.
const GESTURE_DELIVERIES := 2.0

# The values to tune by feel on real hardware. "Strength" values are natural logarithms: 0.12 per
# notch multiplies the distance by exp(0.12) = 1.13.
@export_group("Mouse and trackpad")
## Degrees per canvas pixel while dragging around a body.
@export var drag_sensitivity: float = 0.25
## Degrees per point of pointer movement in free flight.
@export var look_sensitivity: float = 0.12
## Zoom per mouse wheel notch.
@export var wheel_zoom_strength: float = 0.12
## Zoom per point of two-finger scrolling. macOS sends raw points: a swipe adds up to 200 or more.
@export var pan_zoom_strength: float = 0.004
## Exponent on the pinch factor: 1 follows the fingers exactly.
@export var pinch_zoom_strength: float = 1.3
## Free flight: speed change per wheel notch and per point of two-finger scrolling.
@export var wheel_speed_strength: float = 0.15
@export var pan_speed_strength: float = 0.004
@export_group("Following")
## Turns the view along with the planet on its orbit, so that its lighting stays as the player framed
## it. Otherwise the camera keeps its direction in space and ends up over the night side.
@export var keep_sunlit_view: bool = true
## Fastest turn this may add, in degrees per second. At extreme time speeds the view then lags
## behind and the phase changes, but the sky does not spin.
@export var max_sunlit_turn: float = 30.0
@export_group("Keys")
## Degrees per second.
@export var key_orbit_speed: float = 60.0
@export var key_look_speed: float = 55.0
@export var boost_factor: float = 5.0
## Free flight slows down near a body: its speed is at most this many times the altitude per second.
@export var approach_rate: float = 2.5
## ... but never below this, in units per second.
@export var min_approach_speed: float = 1.0
@export_group("Smoothing")
## Rates per second; higher follows the input more tightly.
@export var orbit_damping: float = 12.0
@export var zoom_damping: float = 8.0
@export var look_damping: float = 22.0
@export var fly_damping: float = 5.0

var mode: Mode = Mode.FOCUS
## The followed body; null in free flight.
var focus_body: CelestialBody
## The body F returns to: the current focus, or the last one while in free flight.
var last_focus_body: CelestialBody
var fly_speed: float = 20.0
var camera: Camera3D
## True while the mouse steers the view in free flight.
var pointer_captured: bool = false

var _system: SolarSystem
var _collider: BodyCollider
var _transition: CameraTransition

# Focus mode: smoothed values and their targets. Radians, and the logarithm of the distance.
var _yaw: float
var _pitch: float
var _zoom: float
var _yaw_target: float
var _pitch_target: float
var _zoom_target: float
## Direction from the followed body to the Sun when the view was last turned along with it.
var _sun_yaw: float

# Free flight.
var _look: Vector2  # yaw, pitch
var _look_target: Vector2

## Speed of the camera in units per second.
var _velocity: Vector3

var _pressed: bool = false
var _dragging: bool = false
## Pointer movement since the press.
var _press_travel: Vector2


func setup(system: SolarSystem) -> void:
	_system = system
	_collider = BodyCollider.new(system.bodies)
	camera = Camera3D.new()
	camera.fov = FOV
	camera.near = NEAR
	camera.far = FAR
	add_child(camera)
	camera.make_current()
	SimClock.date_jumped.connect(_on_date_jumped)
	show_overview(true)


## Flies to a body, or jumps there with `instant`. Focusing the current body again resets the view.
func focus_on(body: CelestialBody, instant := false) -> void:
	if body == null:
		return
	var yaw: float = _arrival_yaw(body)
	if body.kind == "star":
		_go_to(body, yaw, ARRIVAL_PITCH, STAR_DISTANCE, instant)
	elif _ring_outer(body) > 1.0:
		_go_to(body, yaw, _ringed_pitch(body, yaw), RINGED_DISTANCE * _ring_outer(body), instant)
	else:
		_go_to(body, yaw, ARRIVAL_PITCH, PLANET_DISTANCE, instant)


func focus_on_id(id: String, instant := false) -> void:
	focus_on(_system.get_body(id), instant)


## The whole inner system from above, centred on the Sun.
func show_overview(instant := false) -> void:
	_go_to(
		_system.get_body("sun"), OVERVIEW_YAW, OVERVIEW_PITCH, OVERVIEW_DISTANCE, instant
	)


## Places the camera around the focused body at once. In free flight it goes back to the last body.
func set_orbit_view(yaw_deg: float, pitch_deg: float, distance_in_radii: float) -> void:
	_go_to(last_focus_body, yaw_deg, pitch_deg, distance_in_radii, true)


## Starts free flight from the current view and captures the mouse.
func enter_fly_mode() -> void:
	_start_flying()
	_capture_pointer(true)


## Places the free camera at once. Leaves the mouse pointer alone, because only scripts use this.
func set_fly_pose(pos: Vector3, look_at_point: Vector3) -> void:
	_start_flying()
	_look_target = CameraTransition.look_angles(look_at_point - pos)
	_look_target.y = _clamp_degrees(_look_target.y, MAX_LOOK_PITCH)
	_look = _look_target
	_velocity = Vector3.ZERO
	camera.global_transform = Transform3D(_look_basis(), pos)


func is_transitioning() -> bool:
	return _transition != null


# The rig comes after SolarSystem in the scene, so the bodies have already moved in this frame.
func _process(delta: float) -> void:
	if mode == Mode.FOCUS:
		_update_focus(delta)
	else:
		_update_flight(delta)


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_WINDOW_FOCUS_OUT or what == NOTIFICATION_APPLICATION_FOCUS_OUT:
		_capture_pointer(false)
		_pressed = false


# --- Focus mode ---


func _go_to(
	body: CelestialBody, yaw_deg: float, pitch_deg: float, distance_in_radii: float, instant: bool
) -> void:
	var start: Transform3D = camera.global_transform
	var old_body: CelestialBody = focus_body
	var old_mode: Mode = mode

	_yaw = deg_to_rad(yaw_deg)
	_pitch = deg_to_rad(pitch_deg)
	_zoom = log(distance_in_radii * body.radius)
	_yaw_target = _yaw
	_pitch_target = _pitch
	_zoom_target = _zoom
	mode = Mode.FOCUS
	focus_body = body
	last_focus_body = body
	_sun_yaw = _yaw_to_sun(body)
	_capture_pointer(false)
	if instant:
		_transition = null
		_velocity = Vector3.ZERO
		camera.global_transform = _orbit_pose()
	else:
		_transition = CameraTransition.new(
			_system.bodies, _collider, start, _velocity, _orbit_position(), body
		)
	# Signals last, so that listeners see the finished state.
	if old_mode != mode:
		mode_changed.emit(mode)
	if old_body != body:
		focus_changed.emit(body)


func _update_focus(delta: float) -> void:
	_turn_with_sun(deg_to_rad(max_sunlit_turn) * delta)
	_steer_orbit(_arrow_keys() * deg_to_rad(key_orbit_speed) * delta)
	var follow: float = _damp(orbit_damping, delta)
	_yaw = lerpf(_yaw, _yaw_target, follow)
	_pitch = lerpf(_pitch, _pitch_target, follow)
	_zoom = lerpf(_zoom, _zoom_target, _damp(zoom_damping, delta))

	var before: Vector3 = camera.global_position
	if _transition == null:
		camera.global_transform = _orbit_pose()
	else:
		camera.global_transform = _transition.advance(delta, _orbit_position(), focus_body)
		if _transition.finished:
			_transition = null
	# If the player picks another body now, the next flight continues with this speed.
	if delta > 0.0:
		_velocity = (camera.global_position - before) / delta


## Turns the view by as much as the direction to the Sun has turned, up to a limit in radians. What
## exceeds the limit is dropped, not caught up later. Smoothing and input work as if nothing turned.
func _turn_with_sun(limit: float) -> void:
	var sun_yaw: float = _yaw_to_sun(focus_body)
	if keep_sunlit_view and focus_body.kind != "star":
		var turn: float = clampf(angle_difference(_sun_yaw, sun_yaw), -limit, limit)
		_yaw += turn
		_yaw_target += turn
	_sun_yaw = sun_yaw


## The body is suddenly elsewhere. The camera jumps with it, so it can keep the framed lighting in the
## same cut; turning there afterwards would be a pan for no visible reason. A flight that is under way
## only gets a new direction for later, because a jump of its goal would make it swerve.
func _on_date_jumped() -> void:
	if mode == Mode.FOCUS:
		_turn_with_sun(TAU if _transition == null else 0.0)


## Yaw of the direction from a body to the Sun; 0 for the Sun itself.
func _yaw_to_sun(body: CelestialBody) -> float:
	var to_sun: Vector3 = _system.get_body("sun").global_position - body.global_position
	return atan2(to_sun.x, to_sun.z)


func _steer_orbit(turn: Vector2) -> void:
	_yaw_target += turn.x
	_pitch_target = _clamp_degrees(_pitch_target + turn.y, MAX_ORBIT_PITCH)


## Positive steps move away from the body. `step` is a natural logarithm.
func _zoom_by(step: float) -> void:
	var nearest: float = focus_body.radius * maxf(
		MIN_DISTANCE_IN_RADII, 1.05 * _ring_outer(focus_body)
	)
	_zoom_target = clampf(_zoom_target + step, _zoom - MAX_ZOOM_LEAD, _zoom + MAX_ZOOM_LEAD)
	_zoom_target = clampf(_zoom_target, log(nearest), log(MAX_ORBIT_DISTANCE))


func _orbit_position() -> Vector3:
	var direction: Vector3 = Basis.from_euler(Vector3(-_pitch, _yaw, 0.0)) * Vector3.BACK
	return focus_body.global_position + direction * exp(_zoom)


func _orbit_pose() -> Transform3D:
	var pos: Vector3 = _orbit_position()
	var free: Vector3 = _collider.push_out(pos)
	var angles := Vector2(_yaw, -_pitch)
	if free != pos:
		angles = CameraTransition.look_angles(focus_body.global_position - free)
	return Transform3D(Basis.from_euler(Vector3(angles.y, angles.x, 0.0)), free)


## The sunlit side of the body, as close as possible to where the camera comes from: the flight is
## short and never has to swing around the target.
func _arrival_yaw(body: CelestialBody) -> float:
	var approach: Vector3 = camera.global_position - body.global_position
	var approach_yaw: float = atan2(approach.x, approach.z)
	if body.kind == "star":
		return rad_to_deg(approach_yaw)
	var sun_yaw: float = _yaw_to_sun(body)
	var angle: float = rad_to_deg(angle_difference(sun_yaw, approach_yaw))
	var side: float = -1.0 if angle < 0.0 else 1.0
	return rad_to_deg(sun_yaw) + side * clampf(absf(angle), MIN_SUN_ANGLE, MAX_SUN_ANGLE)


## Outer radius of the rings in body radii, 1 without rings.
func _ring_outer(body: CelestialBody) -> float:
	var look: Dictionary = body.data["look"]
	if not look.has("rings"):
		return 1.0
	var rings: Dictionary = look["rings"]
	return rings["outer_radii"]


func _ringed_pitch(body: CelestialBody, yaw_deg: float) -> float:
	var normal: Vector3 = (body.get_node("Tilt") as Node3D).global_basis.y.normalized()
	var to_sun: Vector3 = _system.get_body("sun").global_position - body.global_position
	if normal.dot(to_sun) < 0.0:
		normal = -normal
	for pitch: float in RINGED_PITCHES:
		var angles := Vector3(-deg_to_rad(pitch), deg_to_rad(yaw_deg), 0.0)
		if normal.dot(Basis.from_euler(angles) * Vector3.BACK) >= sin(deg_to_rad(MIN_RING_OPENING)):
			return pitch
	return RINGED_PITCHES[0]


# --- Free flight ---


func _start_flying() -> void:
	if mode == Mode.FLY:
		return
	_transition = null
	_velocity = Vector3.ZERO
	_pressed = false
	var euler: Vector3 = camera.global_basis.get_euler()
	_look = Vector2(euler.y, euler.x)
	_look_target = _look
	mode = Mode.FLY
	focus_body = null
	mode_changed.emit(mode)
	focus_changed.emit(null)


func _update_flight(delta: float) -> void:
	var keys: Vector2 = _arrow_keys() * deg_to_rad(key_look_speed) * delta
	_steer_look(Vector2(-keys.x, keys.y))
	_look = _look.lerp(_look_target, _damp(look_damping, delta))
	var turn: Basis = _look_basis()

	var pos: Vector3 = _collider.push_out(camera.global_position)
	var wanted: Vector3 = _steering(turn) * _current_speed(pos)
	# The exact solution of exponential damping, so that the path does not depend on the frame rate.
	var settle: float = _damp(fly_damping, delta)
	var step: Vector3 = wanted * delta + (_velocity - wanted) * settle / fly_damping
	_velocity = _velocity.lerp(wanted, settle)
	pos = _collider.move(pos, (pos + step).limit_length(MAX_FLY_DISTANCE))
	_velocity = _collider.slide(pos, _velocity)
	camera.global_transform = Transform3D(turn, pos)


## Where the movement keys point, at most 1 long.
func _steering(turn: Basis) -> Vector3:
	var direction: Vector3 = (
		turn.x * _axis(KEY_A, KEY_D) + turn.z * _axis(KEY_W, KEY_S)
		+ Vector3.UP * _axis(KEY_Q, KEY_E)
	)
	return direction.limit_length(1.0)


func _current_speed(pos: Vector3) -> float:
	var approach: float = maxf(_collider.altitude(pos) * approach_rate, min_approach_speed)
	var speed: float = minf(fly_speed, approach)
	return speed * boost_factor if Input.is_key_pressed(KEY_SHIFT) else speed


func _steer_look(turn: Vector2) -> void:
	_look_target.x += turn.x
	_look_target.y = _clamp_degrees(_look_target.y + turn.y, MAX_LOOK_PITCH)


func _look_basis() -> Basis:
	return Basis.from_euler(Vector3(_look.y, _look.x, 0.0))


func _change_fly_speed(step: float) -> void:
	fly_speed = clampf(fly_speed * exp(step), MIN_FLY_SPEED, MAX_FLY_SPEED)


func _capture_pointer(capture: bool) -> void:
	if capture != pointer_captured:
		pointer_captured = capture
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED if capture else Input.MOUSE_MODE_VISIBLE


# --- Input ---


func _unhandled_input(event: InputEvent) -> void:
	var handled: bool = false
	if event is InputEventKey:
		handled = _on_key(event as InputEventKey)
	elif event is InputEventMouseButton:
		handled = _on_mouse_button(event as InputEventMouseButton)
	elif event is InputEventMouseMotion:
		handled = _on_mouse_motion(event as InputEventMouseMotion)
	elif event is InputEventPanGesture:
		var pan := event as InputEventPanGesture
		_scroll(
			pan.delta.y * (pan_zoom_strength if mode == Mode.FOCUS else pan_speed_strength),
			GESTURE_DELIVERIES
		)
		handled = true
	elif event is InputEventMagnifyGesture:
		var factor: float = maxf((event as InputEventMagnifyGesture).factor, 0.01)
		_scroll(-log(factor) * pinch_zoom_strength, GESTURE_DELIVERIES)
		handled = true
	if handled:
		get_viewport().set_input_as_handled()


func _on_key(key: InputEventKey) -> bool:
	# Leave system shortcuts such as Cmd+W and Alt+Tab alone.
	if not key.pressed or key.echo or key.is_command_or_control_pressed() or key.alt_pressed:
		return false
	var code: Key = key.physical_keycode
	var digit: int = code - KEY_KP_0 if code >= KEY_KP_0 and code <= KEY_KP_9 else code - KEY_0
	if digit >= 0 and digit <= 9:
		for body: CelestialBody in _system.bodies:
			if body.hotkey == digit:
				focus_on(body)
		return true
	match code:
		KEY_TAB, KEY_BACKTAB:
			_focus_next(-1 if key.shift_pressed else 1)
		KEY_V:
			show_overview()
		KEY_F:
			if mode == Mode.FLY:
				focus_on(last_focus_body)
			else:
				enter_fly_mode()
		KEY_W, KEY_A, KEY_S, KEY_D, KEY_E, KEY_Q:
			if mode == Mode.FLY:
				return false
			enter_fly_mode()
		KEY_ESCAPE:
			if not pointer_captured:
				return false
			_capture_pointer(false)
		_:
			return false
	return true


func _on_mouse_button(button: InputEventMouseButton) -> bool:
	match button.button_index:
		MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN:
			if button.pressed:
				# The factor is a fraction for high-resolution wheels, and 0 where it is unsupported.
				var notches: float = button.factor if button.factor > 0.0 else 1.0
				if button.button_index == MOUSE_BUTTON_WHEEL_UP:
					notches = -notches
				_scroll(
					notches * (wheel_zoom_strength if mode == Mode.FOCUS else wheel_speed_strength)
				)
			return true
		MOUSE_BUTTON_LEFT:
			if button.pressed:
				_pressed = true
				_dragging = false
				_press_travel = Vector2.ZERO
			elif _pressed:
				_pressed = false
				if not _dragging:
					_click(button.position)
			return true
	return false


func _on_mouse_motion(motion: InputEventMouseMotion) -> bool:
	if _pressed:
		_press_travel += motion.relative
	return _drag_orbit(motion) if mode == Mode.FOCUS else _look_around(motion)


func _drag_orbit(motion: InputEventMouseMotion) -> bool:
	if not _pressed:
		return false
	if not motion.button_mask & MOUSE_BUTTON_MASK_LEFT:
		# The release went to a HUD control or to another window.
		_pressed = false
		return false
	if _dragging:
		# The body turns with the pointer, so the camera moves the other way.
		_steer_orbit(Vector2(-motion.relative.x, motion.relative.y) * deg_to_rad(drag_sensitivity))
	else:
		# The first pixels only tell a drag from a click; using them would make the view hop.
		_dragging = _press_travel.length() > CLICK_SLOP
	return true


func _look_around(motion: InputEventMouseMotion) -> bool:
	if not pointer_captured:
		return false
	# Looking around with the button held down must not end in a click.
	_dragging = _dragging or _press_travel.length() > CLICK_SLOP
	# Unscaled by the window size, and in points instead of pixels on a Retina display.
	var points: Vector2 = motion.screen_relative / DisplayServer.screen_get_max_scale()
	_steer_look(-points.limit_length(MAX_LOOK_STEP) * deg_to_rad(look_sensitivity))
	return true


## Scroll and pinch. Positive steps (scrolling down, pinching in) zoom out or slow the flight down.
func _scroll(step: float, deliveries := 1.0) -> void:
	var limited: float = clampf(step, -MAX_SCROLL_STEP, MAX_SCROLL_STEP) / deliveries
	if mode == Mode.FOCUS:
		_zoom_by(limited)
	else:
		_change_fly_speed(-limited)


func _click(screen_position: Vector2) -> void:
	# A captured pointer has no position of its own; the player points with the view.
	var point: Vector2 = screen_position
	if pointer_captured:
		point = get_viewport().get_visible_rect().size / 2.0
	var body: CelestialBody = _system.pick_body(
		camera.project_ray_origin(point), camera.project_ray_normal(point)
	)
	if body == null:
		if mode == Mode.FLY:
			_capture_pointer(true)
	elif body != focus_body:
		focus_on(body)


func _focus_next(step: int) -> void:
	var index: int = _system.bodies.find(last_focus_body)
	focus_on(_system.bodies[posmod(index + step, _system.bodies.size())])


## Right and up are positive.
func _arrow_keys() -> Vector2:
	return Vector2(_axis(KEY_LEFT, KEY_RIGHT), _axis(KEY_DOWN, KEY_UP))


## Held keys are polled: Godot forgets them when the window loses focus, so none can get stuck.
func _axis(negative: Key, positive: Key) -> float:
	if Input.is_key_pressed(KEY_META) or Input.is_key_pressed(KEY_CTRL):
		return 0.0
	return (
		float(Input.is_physical_key_pressed(positive))
		- float(Input.is_physical_key_pressed(negative))
	)


func _clamp_degrees(angle: float, limit_deg: float) -> float:
	return clampf(angle, -deg_to_rad(limit_deg), deg_to_rad(limit_deg))


## Share of the remaining way to go in this frame; the same speed at any frame rate.
func _damp(rate: float, delta: float) -> float:
	return 1.0 - exp(-rate * delta)
