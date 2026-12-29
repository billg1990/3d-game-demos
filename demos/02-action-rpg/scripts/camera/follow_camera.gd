class_name FollowCamera
extends Node3D
## The camera behind the player: orbits with the mouse, trackpad or arrow keys, keeps out of walls and
## ground (CameraCollider), and drifts behind a running player who leaves it alone. It looks at the
## character's middle or, with key V, past the right shoulder, from where the sword shows better.
##
## Angles in radians. `yaw` is the direction the camera looks along (see GameWorld); a positive `pitch`
## looks down.

signal pointer_capture_changed(captured: bool)
## The player pressed [ or ].
signal sensitivity_changed(degrees_per_point: float)
## The player pressed V.
signal shoulder_view_changed(over_shoulder: bool)

## Render layer of the character's and the sword's meshes ("character" in the project settings).
const CHARACTER_LAYER := 2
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
## Closer to the character's head than this (metres) the camera would look through it.
const HIDE_DISTANCE := 0.4
## Seconds the change between the two views takes.
const SHOULDER_TIME := 0.25
## Largest ball (metres) that keeps a distance to what is beside the character: the shift begins to
## shrink before the camera's own ball would touch.
const SHOULDER_BALL := 0.35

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
## How far (metres) the view over the shoulder moves the pivot to the right, and which share of that is
## left at the nearest zoom.
@export var shoulder_shift: float = 0.35
@export var shoulder_near_share: float = 0.7
## With its back to a wall the camera rises by up to this much (metres) and looks down by up to
## `close_tilt` more (degrees), to look over the character's head and not at the back of it. It begins
## when the camera is closer than `lift_distance`.
@export var close_lift: float = 0.65
@export var close_tilt: float = 16.0
@export var lift_distance: float = 1.7
## Nearer to the head than x (metres) the character is as see-through as `close_fade` (0 to 1), farther
## than y not at all.
@export var fade_distance: Vector2 = Vector2(0.55, 1.0)
@export var close_fade: float = 0.65
@export_group("Fill light")
## A weak light from behind the camera that falls on the character only, so that a back in shadow does
## not turn into a dark shape in front of a bright meadow. Energy (the forest's sun has 1.9), colour,
## how far above the line of sight it stands (degrees) and how strongly it glints on steel.
@export var fill_energy: float = 0.4
@export var fill_color: Color = Color("ffeedd")
@export var fill_height: float = 25.0
@export var fill_glint: float = 0.4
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
## The view past the right shoulder (key V) instead of the centred one.
var over_shoulder: bool = false
var fill_light: DirectionalLight3D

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
## 0 is the centred view, 1 the one over the shoulder; and the shift in metres that fits here.
var _shoulder: float = 0.0
var _shift: float = 0.0
## The room there is beside the character, followed smoothly.
var _room: float = 0.0
## How see-through the character is now (0: solid), and the materials that show it.
var _fade: float = 0.0
var _materials: Array[BaseMaterial3D] = []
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
	fill_light = DirectionalLight3D.new()
	fill_light.light_cull_mask = CHARACTER_LAYER
	fill_light.light_energy = fill_energy
	fill_light.light_color = fill_color
	fill_light.light_specular = fill_glint
	# No sun disc in the sky and no glow in the fog.
	fill_light.sky_mode = DirectionalLight3D.SKY_MODE_LIGHT_ONLY
	fill_light.light_volumetric_fog_energy = 0.0
	add_child(fill_light)


func setup(target: Player, world: GameWorld) -> void:
	_target = target
	_world = world
	_collider = CameraCollider.new(world, get_world_3d().direct_space_state)
	sensitivity = Settings.get_value(&"look_sensitivity", sensitivity)
	over_shoulder = Settings.get_value(&"shoulder_view", over_shoulder)
	target.teleported.connect(reset_view)
	target.visual.character_changed.connect(func(_name: String) -> void: _find_materials())
	_find_materials()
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
	_shoulder = float(over_shoulder)
	var centre: Vector3 = feet + Vector3.UP * pivot_height * _target.visual.get_height()
	_find_shift(centre, 0.0)
	_collider.snap(centre + _right() * _shift, _back(), exp(_zoom))
	_target.view_yaw = yaw
	_place(0.0)


## `amount` 1 is the strongest shake there is; amounts add up.
func add_shake(amount: float) -> void:
	_shake = minf(_shake + amount, 1.0)
	_shake_time = 0.0


## Switches between the centred view and the one over the shoulder.
func set_over_shoulder(over: bool) -> void:
	over_shoulder = over
	Settings.set_value(&"shoulder_view", over)
	shoulder_view_changed.emit(over)


## The point the camera turns about, world space: beside the character's neck when it looks over the
## shoulder.
func get_pivot() -> Vector3:
	return _centre() + _right() * _shift


## How far the pivot is to the right of the character's middle now, metres.
func get_shift() -> float:
	return _shift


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
	_shoulder = move_toward(_shoulder, float(over_shoulder), delta / SHOULDER_TIME)
	_find_shift(_centre(), delta)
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


## Unit vector to the right in the picture.
func _right() -> Vector3:
	return Vector3(-cos(yaw), 0.0, sin(yaw))


## The character's neck, the pivot of the centred view.
func _centre() -> Vector3:
	var feet: Vector3 = _target_feet()
	return Vector3(feet.x, _pivot_y + pivot_height * _target.visual.get_height(), feet.z)


## Moves the pivot aside for the view over the shoulder, as far as there is room beside the character.
func _find_shift(centre: Vector3, delta: float) -> void:
	var near: float = inverse_lerp(min_distance, 3.0, exp(_zoom))
	var wanted: float = (
		shoulder_shift * smoothstep(0.0, 1.0, _shoulder) * lerpf(shoulder_near_share, 1.0, clampf(near, 0.0, 1.0))
	)
	if wanted <= 0.0:
		_shift = 0.0
		_room = shoulder_shift
		return
	# A wide ball gives early notice, so that the shift can glide; the camera's own ball must fit always.
	var room: float = _collider.room_beside(centre, _right(), shoulder_shift, SHOULDER_BALL)
	_room = lerpf(_room, room, _damp(12.0 if room < _room else 3.5, delta) if delta > 0.0 else 1.0)
	_shift = minf(wanted, _room)
	_shift = minf(_shift, _collider.room_beside(centre, _right(), shoulder_shift, CameraCollider.BALL_RADIUS))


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
	var lift: float = _collider.headroom(at, close_lift * near)
	at.y += lift
	# Looking down more only as far as it really rose.
	var tilt: float = deg_to_rad(close_tilt) * lift / close_lift
	var turn := Basis.from_euler(Vector3(-_clamp_pitch(pitch + _lean + tilt), yaw + PI, 0.0))
	fill_light.global_basis = Basis.from_euler(
		Vector3(-_clamp_pitch(pitch + _lean) - deg_to_rad(fill_height), yaw + PI, 0.0)
	)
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
	# A character whose sprint is slow does not get the rush of a fast one.
	var wide: float = field_of_view + sprint_widening * _target.get_pace_scale() * clampf(sprint, 0.0, 1.0)
	camera.fov = lerpf(camera.fov, wide, _damp(4.0, delta))
	_show_character(at.distance_to(_head()), delta)
	_target.view_yaw = yaw


## Where the back of the character's head is about.
func _head() -> Vector3:
	return _target_feet() + Vector3.UP * 0.92 * _target.visual.get_height()


## Fades the character out when the camera, with its back to a wall, comes close to the head, and hides
## him only if it ends up inside. `distance` is from the camera to the head.
func _show_character(distance: float, delta: float) -> void:
	var goal: float = close_fade * (1.0 - smoothstep(fade_distance.x, fade_distance.y, distance))
	var before: float = _fade
	_fade = lerpf(_fade, goal, _damp(10.0, delta)) if delta > 0.0 else goal
	if _fade < 0.01:
		_fade = 0.0
	if _fade != before:
		_set_dither(1.0 - _fade, distance)
	_target.visual.visible = distance > HIDE_DISTANCE


## The materials are told once per character to leave out pixels: what is left out stays correct in depth.
## (GeometryInstance3D.transparency draws the back of the body over its front: legs through the skirt.)
func _find_materials() -> void:
	_materials.clear()
	for node: Node in _target.visual.find_children("*", "MeshInstance3D", true, false):
		var instance := node as MeshInstance3D
		for surface: int in instance.get_surface_override_material_count():
			var material := instance.get_active_material(surface) as BaseMaterial3D
			if material != null and material not in _materials:
				material.distance_fade_mode = BaseMaterial3D.DISTANCE_FADE_PIXEL_DITHER
				_materials.append(material)
	_set_dither(1.0 - _fade, 1.0)


## Draws the given share of the pixels of a character whose head is `distance` metres away. The engine
## offers this as a fade over distance: so wide a range makes it even over the whole body.
func _set_dither(share: float, distance: float) -> void:
	const RANGE := 12.0
	# Wholly solid at every distance, also as seen from the sun, for the shadow.
	var nearest: float = -2.0 * RANGE
	if share < 1.0:
		# The inverse of smoothstep().
		nearest = distance - RANGE * (0.5 - sin(asin(1.0 - 2.0 * share) / 3.0))
	for material: BaseMaterial3D in _materials:
		material.distance_fade_min_distance = nearest
		material.distance_fade_max_distance = nearest + RANGE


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
	if key.physical_keycode == KEY_V and not key.echo:
		set_over_shoulder(not over_shoulder)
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
