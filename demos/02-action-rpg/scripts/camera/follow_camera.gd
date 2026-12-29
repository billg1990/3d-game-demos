class_name FollowCamera
extends Node3D
## The camera behind the player's shoulders: orbits with the mouse, trackpad or arrow keys, keeps out
## of walls and ground (CameraCollider), and drifts behind a running player who leaves it alone.
##
## Angles in radians. `yaw` is the direction the camera looks along (see GameWorld); a positive `pitch`
## looks down.

signal pointer_capture_changed(captured: bool)
## The player pressed [ or ].
signal sensitivity_changed(degrees_per_point: float)

const NEAR := 0.05
const FAR := 600.0
## Longest mouse movement one event can make (points); capturing the pointer may produce a bogus jump.
const MAX_LOOK_STEP := 250.0
## Largest zoom step a single scroll or pinch event can make, as a natural logarithm (0.15 = 16 %).
const MAX_SCROLL_STEP := 0.15
## Godot 4.8 sends every pan and magnify event to the scene twice, so each delivery counts for half
## (see demos/01-solar-system/docs/research-engine.md, pitfalls).
const GESTURE_DELIVERIES := 2.0
const SENSITIVITY_STEP := 1.15
const MIN_SENSITIVITY := 0.02
const MAX_SENSITIVITY := 1.0
## Closer to the pivot than this (metres) the camera would look through the character's head.
const HIDE_DISTANCE := 0.45

@export_group("Framing")
## Height of the point the camera turns about, as a share of the character's height.
@export var pivot_height: float = 0.82
## Metres.
@export var default_distance: float = 4.2
@export var min_distance: float = 1.6
@export var max_distance: float = 8.0
## Degrees; positive looks down.
@export var default_pitch: float = 12.0
@export var max_pitch: float = 70.0
@export var min_pitch: float = -35.0
## Vertical field of view, degrees, and how much a sprint adds.
@export var field_of_view: float = 60.0
@export var sprint_widening: float = 6.0
## With its back to a wall the camera rises by up to this much (metres), to look over the character's
## shoulder and not at the back of the head. It begins when it is closer than `lift_distance`.
@export var close_lift: float = 0.45
@export var lift_distance: float = 1.6
@export_group("Looking")
## Degrees per point of mouse or finger movement.
@export var sensitivity: float = 0.15
## Arrow keys, degrees per second.
@export var key_look_speed: float = 120.0
## Zoom steps are natural logarithms: 0.12 per notch multiplies the distance by 1.13.
@export var wheel_zoom_strength: float = 0.12
## Per point of two-finger scrolling (a swipe adds up to 200 points or more).
@export var pan_zoom_strength: float = 0.004
@export var pinch_zoom_strength: float = 1.3
@export_group("Following")
## How fast the pivot follows the player's height, per second, on the ground and in the air, and how
## far (metres) it may lag. Slow in the air: a jump then moves the character more than the picture.
@export var height_follow: float = 9.0
@export var height_follow_in_air: float = 3.0
@export var max_height_lag: float = 0.75
## Seconds without look input after which the camera drifts behind a moving player.
@export var auto_delay: float = 1.5
## Fastest drift, degrees per second.
@export var auto_turn_speed: float = 38.0
## How fast the drift's speed changes, per second.
@export var auto_ease: float = 4.0
## Seconds until the drift reaches its full strength.
@export var auto_ramp: float = 1.0
## How much of the ground's slope the pitch takes on, and at most (degrees).
@export var slope_share: float = 0.35
@export var max_slope_lean: float = 8.0
@export_group("Shake")
## Movement (metres) and rotation (degrees) at full shake, and how fast it dies down, per second.
@export var shake_offset: float = 0.05
@export var shake_angle: float = 0.9
@export var shake_decay: float = 4.0

var camera: Camera3D
var yaw: float = 0.0
var pitch: float = 0.0
## True while the mouse turns the view. Under --headless there is no real capture, but this still says
## what the game believes.
var pointer_captured: bool = false

var _target: Player
var _world: GameWorld
var _collider: CameraCollider
## Natural logarithm of the chosen distance: the smoothed value and its goal.
var _zoom: float
var _zoom_target: float
var _pivot_y: float
## Pitch added because the ground slopes. Becomes part of `pitch` as soon as the player looks around.
var _lean: float = 0.0
## Speed of the drift behind the player, radians per second.
var _drift: float = 0.0
var _since_look: float = 0.0
var _shake: float = 0.0
var _shake_time: float = 0.0
## Goal (yaw, pitch) of a set_view() that is not instant; the player's hand overrules it.
var _glide_goal: Vector2
var _gliding: bool = false


func _ready() -> void:
	# This node moves in _process and must not be interpolated between physics ticks.
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	camera = Camera3D.new()
	camera.fov = field_of_view
	camera.near = NEAR
	camera.far = FAR
	add_child(camera)
	camera.make_current()


func setup(target: Player, world: GameWorld) -> void:
	_target = target
	_world = world
	_collider = CameraCollider.new(world, get_world_3d().direct_space_state)
	sensitivity = Settings.get_value(&"look_sensitivity", sensitivity)
	target.teleported.connect(reset_view)
	target.hit_landed.connect(func(_hit: Node3D, _at: Vector3) -> void: add_shake(0.6))
	reset_view()


## Behind the player at the default distance, at once.
func reset_view() -> void:
	set_view(_target.facing_yaw, deg_to_rad(default_pitch), default_distance)


## Looks along `new_yaw`, `new_pitch` (radians, positive looks down) from `new_distance` metres. The
## distance still gives way to walls.
func set_view(new_yaw: float, new_pitch: float, new_distance: float, instant := true) -> void:
	_zoom_target = log(clampf(new_distance, min_distance, max_distance))
	_glide_goal = Vector2(new_yaw, _clamp_pitch(new_pitch))
	_gliding = not instant
	_since_look = 0.0
	if not instant:
		return
	yaw = _glide_goal.x
	pitch = _glide_goal.y
	_lean = 0.0
	_drift = 0.0
	_shake = 0.0
	_zoom = _zoom_target
	# The interpolated position is still the old one right after the player was put somewhere else.
	var feet: Vector3 = _target.visual.global_position
	_pivot_y = feet.y
	_collider.snap(feet + Vector3.UP * pivot_height * _target.visual.get_height(), _back(), exp(_zoom))
	_target.view_yaw = yaw
	_place(0.0)


## `amount` 1 is the strongest shake there is; amounts add up.
func add_shake(amount: float) -> void:
	_shake = minf(_shake + amount, 1.0)
	_shake_time = 0.0


## The point the camera turns about, world space.
func get_pivot() -> Vector3:
	var feet: Vector3 = _target_feet()
	return Vector3(feet.x, _pivot_y + pivot_height * _target.visual.get_height(), feet.z)


## Metres between pivot and camera.
func get_distance() -> float:
	return _collider.distance


func set_pointer_captured(capture: bool) -> void:
	if capture == pointer_captured:
		return
	pointer_captured = capture
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED if capture else Input.MOUSE_MODE_VISIBLE
	pointer_capture_changed.emit(capture)


func _process(delta: float) -> void:
	if _target == null:
		return
	var keys: Vector2 = _arrow_keys() * deg_to_rad(key_look_speed) * delta
	if keys != Vector2.ZERO:
		_look(-keys.x, -keys.y)
	_since_look += delta
	if _gliding:
		yaw = lerp_angle(yaw, _glide_goal.x, _damp(5.0, delta))
		pitch = lerpf(pitch, _glide_goal.y, _damp(5.0, delta))
	else:
		_follow_travel(delta)
	_zoom = lerpf(_zoom, _zoom_target, _damp(10.0, delta))
	_follow_height(delta)
	_collider.update(get_pivot(), _back(), exp(_zoom), delta)
	_place(delta)


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_WINDOW_FOCUS_OUT or what == NOTIFICATION_APPLICATION_FOCUS_OUT:
		set_pointer_captured(false)


# --- Following ---


## Where the player's feet are drawn in this frame. The visual and not the body, because the visual
## smooths steps; interpolated, because physics runs at 60 ticks and the display may show 120 frames.
func _target_feet() -> Vector3:
	return _target.visual.get_global_transform_interpolated().origin


## Unit vector from the pivot to the camera.
func _back() -> Vector3:
	var down: float = _clamp_pitch(pitch + _lean)
	return Vector3(-sin(yaw) * cos(down), sin(down), -cos(yaw) * cos(down))


func _follow_height(delta: float) -> void:
	var feet: float = _target_feet().y
	var rate: float = height_follow if _target.is_grounded() else height_follow_in_air
	_pivot_y = lerpf(_pivot_y, feet, _damp(rate, delta))
	_pivot_y = clampf(_pivot_y, feet - max_height_lag, feet + max_height_lag)


## Turns slowly behind the direction of travel once the player has left the view alone for a while.
func _follow_travel(delta: float) -> void:
	var speed: float = _target.get_horizontal_speed()
	var moving: float = clampf(speed / _target.jog_speed, 0.0, 1.0)
	var ramp: float = clampf((_since_look - auto_delay) / auto_ramp, 0.0, 1.0)
	var lean_goal: float = 0.0
	var drift_goal: float = 0.0
	if ramp <= 0.0:
		return
	if moving > 0.2:
		var travel: float = atan2(_target.velocity.x, _target.velocity.z)
		var off: float = angle_difference(yaw, travel)
		# Strongest when running sideways; nothing when running straight ahead or towards the camera.
		if absf(off) < deg_to_rad(135.0):
			drift_goal = sin(off) * deg_to_rad(auto_turn_speed) * moving * ramp
		if _target.is_on_floor():
			var along := Vector3(sin(yaw), 0.0, cos(yaw))
			var slope: float = asin(clampf(_target.get_floor_normal().dot(along), -1.0, 1.0))
			var most: float = deg_to_rad(max_slope_lean)
			# Downhill the camera looks down more.
			lean_goal = clampf(slope * slope_share, -most, most)
	_drift = lerpf(_drift, drift_goal, _damp(auto_ease, delta))
	yaw = wrapf(yaw + _drift * delta, -PI, PI)
	_lean = lerpf(_lean, lean_goal, _damp(1.5 * ramp, delta))


func _place(delta: float) -> void:
	var pivot: Vector3 = get_pivot()
	var at: Vector3 = pivot + _back() * _collider.distance
	at.y = maxf(at.y, _collider.lowest(at))
	var near: float = 1.0 - smoothstep(HIDE_DISTANCE, lift_distance, _collider.distance)
	at.y += _collider.headroom(at, close_lift * near)
	var turn := Basis.from_euler(Vector3(-_clamp_pitch(pitch + _lean), yaw + PI, 0.0))
	_shake = maxf(_shake - shake_decay * _shake * delta - 0.1 * delta, 0.0)
	_shake_time += delta
	if _shake > 0.0:
		# Three sine waves that do not repeat together: repeatable, unlike random numbers.
		var wave := Vector3(
			sin(_shake_time * 61.0), sin(_shake_time * 73.0 + 1.0), sin(_shake_time * 47.0 + 2.0)
		)
		var strength: float = _shake * _shake
		at += turn * Vector3(wave.x, wave.y, 0.0) * shake_offset * strength
		turn = turn * Basis.from_euler(
			Vector3(wave.y, wave.x, wave.z) * deg_to_rad(shake_angle) * strength
		)
	camera.global_transform = Transform3D(turn, at)
	var sprint: float = inverse_lerp(_target.jog_speed, _target.sprint_speed, _target.get_horizontal_speed())
	var wide: float = field_of_view + sprint_widening * clampf(sprint, 0.0, 1.0)
	camera.fov = lerpf(camera.fov, wide, _damp(4.0, delta))
	_target.visual.visible = _collider.distance > HIDE_DISTANCE
	_target.view_yaw = yaw


# --- Looking ---


func _look(turn: float, tilt: float) -> void:
	yaw = wrapf(yaw + turn, -PI, PI)
	pitch = _clamp_pitch(pitch + _lean + tilt)
	_lean = 0.0
	_drift = 0.0
	_since_look = 0.0
	_gliding = false


func _clamp_pitch(angle: float) -> float:
	return clampf(angle, deg_to_rad(min_pitch), deg_to_rad(max_pitch))


## Positive steps move away from the player. `step` is a natural logarithm.
func _zoom_by(step: float, deliveries := 1.0) -> void:
	var limited: float = clampf(step, -MAX_SCROLL_STEP, MAX_SCROLL_STEP) / deliveries
	_zoom_target = clampf(_zoom_target + limited, log(min_distance), log(max_distance))


func _change_sensitivity(factor: float) -> void:
	sensitivity = clampf(sensitivity * factor, MIN_SENSITIVITY, MAX_SENSITIVITY)
	Settings.set_value(&"look_sensitivity", sensitivity)
	sensitivity_changed.emit(sensitivity)


## Runs before the Player's, because Godot asks the last node of the scene first.
func _unhandled_input(event: InputEvent) -> void:
	if _target != null and _handle(event):
		get_viewport().set_input_as_handled()


func _handle(event: InputEvent) -> bool:
	if event is InputEventMouseMotion:
		return _on_mouse_motion(event as InputEventMouseMotion)
	if event is InputEventMouseButton:
		return _on_mouse_button(event as InputEventMouseButton)
	if event is InputEventPanGesture:
		_zoom_by((event as InputEventPanGesture).delta.y * pan_zoom_strength, GESTURE_DELIVERIES)
		return true
	if event is InputEventMagnifyGesture:
		var factor: float = maxf((event as InputEventMagnifyGesture).factor, 0.01)
		_zoom_by(-log(factor) * pinch_zoom_strength, GESTURE_DELIVERIES)
		return true
	return event is InputEventKey and _on_key(event as InputEventKey)


func _on_mouse_motion(motion: InputEventMouseMotion) -> bool:
	if not pointer_captured:
		return false
	# macOS reports pixels; dividing by the screen scale gives points, the same on every display.
	var points: Vector2 = motion.screen_relative / DisplayServer.screen_get_max_scale()
	points = points.limit_length(MAX_LOOK_STEP) * deg_to_rad(sensitivity)
	_look(-points.x, points.y)
	return true


func _on_mouse_button(button: InputEventMouseButton) -> bool:
	match button.button_index:
		MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN:
			if button.pressed:
				# The factor is a fraction for high-resolution wheels, and 0 where it is unsupported.
				var notches: float = button.factor if button.factor > 0.0 else 1.0
				if button.button_index == MOUSE_BUTTON_WHEEL_UP:
					notches = -notches
				_zoom_by(notches * wheel_zoom_strength)
			return true
	if button.pressed and not pointer_captured:
		set_pointer_captured(true)
		return true
	return false


func _on_key(key: InputEventKey) -> bool:
	if not key.pressed or key.is_command_or_control_pressed() or key.alt_pressed:
		return false
	if key.physical_keycode == KEY_ESCAPE and pointer_captured and not key.echo:
		set_pointer_captured(false)
		return true
	# By what is printed on the key, or by position where another layout has no brackets.
	for code: Key in [key.keycode, key.physical_keycode] as Array[Key]:
		if code == KEY_BRACKETLEFT or code == KEY_BRACKETRIGHT:
			_change_sensitivity(
				SENSITIVITY_STEP if code == KEY_BRACKETRIGHT else 1.0 / SENSITIVITY_STEP
			)
			return true
	return false


## Right and up are positive. Held keys are polled, so none can get stuck.
func _arrow_keys() -> Vector2:
	if Input.is_key_pressed(KEY_META) or Input.is_key_pressed(KEY_ALT):
		return Vector2.ZERO
	return Vector2(
		float(Input.is_physical_key_pressed(KEY_RIGHT)) - float(Input.is_physical_key_pressed(KEY_LEFT)),
		float(Input.is_physical_key_pressed(KEY_UP)) - float(Input.is_physical_key_pressed(KEY_DOWN))
	)


static func _damp(rate: float, delta: float) -> float:
	return 1.0 - exp(-rate * delta)
