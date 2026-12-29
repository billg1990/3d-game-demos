class_name Player
extends CharacterBody3D
## The warrior's body: reads the controls, walks, jumps, wades and swings. When jumps and attacks may
## happen is decided in PlayerRules, how water behaves in Wading, and what it all looks like in
## CharacterVisual, which also knows the attack timings and how fast the character's legs can go.

## Another logic state (PlayerRules.State) began.
signal state_changed(state: PlayerRules.State)
## The sword met something solid.
signal hit_landed(target: Node3D, position: Vector3)
## The body was put somewhere else at once: back to the start or out of a hole.
signal teleported
## The player switched between walking and jogging (key X).
signal walking_changed(walking: bool)

const RADIUS := 0.3
const LAYER_WORLD := 1
const LAYER_PLAYER := 2
const LAYER_HITTABLE := 4
## The paces stay apart for a character with slow legs: a jog is at most this share of the sprint, a
## walk this share of the jog.
const JOG_SHARE := 0.72
const WALK_SHARE := 0.45
## A pace is raised to the slowest one the legs can do only while it stays below this share of the next.
const PACE_GAP := 0.85
## A body this far (metres) below the ground has fallen through a hole.
const LOST_DEPTH := 1.0
## Off the floor but not moving for this long (seconds): wedged between two steep things. It counts as
## standing, or the player could neither jump nor walk out.
const WEDGED_TIME := 0.2
## Pushing at a thin obstacle (a trunk) slips round it: the smallest share of the pace kept for the way
## round, how far aside (metres) there must be room, and for how far ahead.
const SLIP_SHARE := 0.6
const SLIP_WIDTH := 0.85
const SLIP_DEPTH := 1.2
## It begins this many seconds before the body would touch.
const SLIP_FORESIGHT := 0.1

@export_group("Paces")
## What the player aims for, m/s. fit_paces() lowers them for a character whose legs are slower.
@export var walk_target: float = 1.4
@export var jog_target: float = 3.5
@export var sprint_target: float = 5.9
@export_group("Running")
## Seconds from standing to full pace.
@export var accelerate_time: float = 0.2
## Seconds from a jog to standing; also how hard a turn-around brakes.
@export var stop_time: float = 0.15
## A change of direction by more than this (degrees) at speed becomes a skid.
@export var skid_angle: float = 120.0
## Share of the ground acceleration available in the air.
@export var air_control: float = 0.33
## Fastest turn of the body, degrees per second, and how it eases in (per second).
@export var turn_speed: float = 720.0
@export var turn_ease: float = 14.0
@export_group("Jumping")
## Metres, with Space held.
@export var jump_height: float = 1.2
## Seconds from the ground to the top of a full jump.
@export var rise_time: float = 0.38
## Gravity while falling, as a multiple of the gravity while rising.
@export var fall_gravity_factor: float = 1.5
## Gravity while still rising after Space was released.
@export var cut_gravity_factor: float = 2.1
## Metres per second.
@export var terminal_speed: float = 25.0
@export_group("Ground")
## Degrees.
@export var max_slope: float = 42.0
## Tallest step (metres) that is walked up and down without leaving the ground.
@export var step_height: float = 0.33
## How fast the drawn body catches up after a step, per second.
@export var step_smoothing: float = 11.0
@export_group("Sword")
## Metres that a full-body swing carries the body forward before the blade cuts.
@export var lunge_distance: float = 0.6
## Longest time (seconds) before the cut in which the lunge happens.
@export var lunge_time: float = 0.25
## Turn towards the held direction at the start of a swing, degrees per second.
@export var attack_turn_speed: float = 1300.0
## The blade reaches this far from the body's centre (metres), across this angle (degrees).
@export var reach: float = 1.9
@export var sweep_angle: float = 140.0
## Knee and head height, metres above the feet.
@export var sweep_bottom: float = 0.45
@export var sweep_top: float = 1.8
## Physics ticks for which body and blade stop when the blade meets something solid (3 = 50 ms).
@export var hit_stop_ticks: int = 3

var visual: CharacterVisual
## Yaw of the direction the camera looks along (see GameWorld for the yaw convention). The camera
## writes it every frame; the movement keys are relative to it.
var view_yaw: float = 0.0
var rules := PlayerRules.new()
## Set by tests: used instead of keyboard and mouse. Its *_pressed fields are cleared once read.
var scripted_intent: PlayerIntent
## Yaw of the body, as opposed to the camera.
var facing_yaw: float = 0.0
## Paces in use, m/s: the targets as far as the active character can follow them.
var walk_speed: float
var jog_speed: float
var sprint_speed: float

var _world: GameWorld
var _wading: Wading
var _capsule := CapsuleShape3D.new()
var _shape := CollisionShape3D.new()
var _sweep := CylinderShape3D.new()
## Walk instead of jog, until switched back. Sprinting goes on top of either.
var walking: bool = false
# Presses wait here until the next physics tick picks them up.
var _jump_pressed: bool = false
var _attack_pressed: bool = false

## Like is_on_floor(), but also true on the edge of a step and when wedged.
var _grounded: bool = true
var _wedged: float = 0.0
var _skidding: bool = false
## Side on which the body goes round a trunk (1 or -1 along the trunk's face), 0 when it does not.
var _slip_side: float = 0.0
## Space was released during this jump.
var _jump_cut: bool = false
var _attack_yaw: float = 0.0
## What is left of the running speed at which a full-body swing began.
var _carry: Vector3 = Vector3.ZERO
var _hit_stop_left: int = 0
## Where the drawn body still is, relative to the real one, after a step was taken in one tick.
var _step_offset: Vector3 = Vector3.ZERO
var _last_safe: Vector3
var _seconds_safe: float = 0.0
## Fell into a hole and has not stood anywhere since.
var _rescued: bool = false
var _wade_distance: float = 0.0


func _ready() -> void:
	collision_layer = LAYER_PLAYER
	collision_mask = LAYER_WORLD
	floor_max_angle = deg_to_rad(max_slope)
	floor_snap_length = step_height
	# Paces are speeds along the ground, also on a slope.
	floor_constant_speed = true
	_capsule.radius = RADIUS
	_shape.shape = _capsule
	add_child(_shape)
	set_visual(CharacterVisual.new())


func setup(world: GameWorld) -> void:
	_world = world
	_wading = Wading.new(world, self)
	respawn()


## Replaces the drawn character. The game calls it once; tests bring their own.
func set_visual(new_visual: CharacterVisual) -> void:
	if visual != null:
		remove_child(visual)
		visual.free()
	visual = new_visual
	visual.name = "Visual"
	add_child(visual)
	visual.attack_hit_started.connect(_on_attack_hit_started)
	visual.character_changed.connect(_on_character_changed)
	_on_character_changed(visual.get_character_name())


## Back to the start point, as if the game had just begun.
func respawn() -> void:
	var start: Transform3D = _world.get_spawn_transform()
	facing_yaw = start.basis.get_euler().y
	view_yaw = facing_yaw
	teleport(start.origin)


func get_state_name() -> String:
	return rules.get_state_name()


func is_grounded() -> bool:
	return _grounded


func get_horizontal_speed() -> float:
	return Vector2(velocity.x, velocity.z).length()


## Metres of water at the feet.
func get_water_depth() -> float:
	return _wading.depth_at_feet(global_position) if _wading != null else 0.0


## The share of the usual pace that this character manages, at most 1.
func get_pace_scale() -> float:
	return minf(jog_speed / jog_target, 1.0)


## The three paces (walk, jog, sprint) that come closest to `targets` for legs that can follow ground
## speeds from `limits.x` to `limits.y`. They always stay apart and in order: where the range is too
## narrow for that, the slower ones fall below it and the legs step a little too fast.
static func fit_paces(targets: Vector3, limits: Vector2) -> Vector3:
	var top: float = limits.y if limits.y > 0.0 else targets.z
	var sprint: float = clampf(targets.z, minf(limits.x, top), top)
	var jog: float = minf(targets.y, sprint * JOG_SHARE)
	if limits.x <= sprint * PACE_GAP:
		jog = maxf(jog, limits.x)
	var walk: float = minf(targets.x, jog * WALK_SHARE)
	if limits.x <= jog * PACE_GAP:
		walk = maxf(walk, limits.x)
	return Vector3(walk, jog, sprint)


## The camera (which comes first with unhandled input) has already taken the click that captures the
## pointer, so a click that arrives here is an attack.
func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseButton:
		var button := event as InputEventMouseButton
		# macOS turns Ctrl+click into a right click.
		var is_attack: bool = button.button_index == MOUSE_BUTTON_LEFT or (
			button.button_index == MOUSE_BUTTON_RIGHT and button.ctrl_pressed
		)
		_attack_pressed = _attack_pressed or (is_attack and button.pressed)
	elif event is InputEventKey:
		var key := event as InputEventKey
		if not key.pressed or key.echo or key.meta_pressed or key.alt_pressed:
			return
		_jump_pressed = _jump_pressed or key.physical_keycode == KEY_SPACE
		_attack_pressed = _attack_pressed or key.physical_keycode == KEY_F
		if key.physical_keycode == KEY_X:
			walking = not walking
			walking_changed.emit(walking)


func _physics_process(delta: float) -> void:
	if _world == null:
		return
	var intent: PlayerIntent = _read_intent()
	if _hit_stop_left > 0:
		_hit_stop_left -= 1
		return
	visual.process_mode = Node.PROCESS_MODE_INHERIT

	var old_state: PlayerRules.State = rules.state
	rules.begin_tick(delta, _jump_pressed, _attack_pressed)
	_jump_pressed = false
	_attack_pressed = false
	var wish: Vector3 = _wish_direction(intent.move.limit_length(1.0))
	_start_actions(wish)
	_turn(wish, delta)
	_push(wish, intent, delta)
	_move(intent.jump_held, delta)
	rules.end_tick(delta, _grounded)
	if rules.state == PlayerRules.State.AIR and visual.is_attacking():
		visual.cancel_attack()

	visual.rotation.y = facing_yaw
	visual.position = _step_offset
	visual.update_motion(get_horizontal_speed(), velocity.y, _grounded)
	_world.set_actor_position(global_position)
	if rules.state != old_state:
		state_changed.emit(rules.state)


# --- Deciding ---


## The held keys are in the returned intent; presses are collected in _jump_pressed and
## _attack_pressed, because an event may arrive in any frame and ticks can be skipped (hit-stop).
func _read_intent() -> PlayerIntent:
	if scripted_intent == null:
		return PlayerIntent.from_keyboard(walking)
	_jump_pressed = _jump_pressed or scripted_intent.jump_pressed
	_attack_pressed = _attack_pressed or scripted_intent.attack_pressed
	scripted_intent.jump_pressed = false
	scripted_intent.attack_pressed = false
	return scripted_intent


## Camera space to world space, on the ground plane.
func _wish_direction(move: Vector2) -> Vector3:
	var forward := Vector3(sin(view_yaw), 0.0, cos(view_yaw))
	var right := Vector3(-cos(view_yaw), 0.0, sin(view_yaw))
	return right * move.x + forward * move.y


func _start_actions(wish: Vector3) -> void:
	var clip_over: bool = rules.state == PlayerRules.State.ATTACK and not visual.is_attacking()
	if clip_over:
		rules.recover_now()
	var attack: int = rules.take_attack(visual.attack_count)
	if attack >= 0 and visual.play_attack(attack):
		rules.start_attack(attack, visual.get_attack_timing(attack))
		_carry = Vector3(velocity.x, 0.0, velocity.z)
		_attack_yaw = facing_yaw if wish.is_zero_approx() else atan2(wish.x, wish.z)
	elif rules.take_jump():
		visual.cancel_attack()
		visual.play_jump()
		velocity.y = 2.0 * jump_height / rise_time
		_grounded = false
		_jump_cut = false
	elif rules.state == PlayerRules.State.ATTACK and rules.has_recovered() and not wish.is_zero_approx():
		visual.cancel_attack()
		rules.end_attack()
	elif clip_over:
		rules.end_attack()


## True while a full-body swing holds the player in place.
func _is_committed() -> bool:
	return (
		rules.state == PlayerRules.State.ATTACK
		and visual.attack_style == CharacterVisual.AttackStyle.COMMIT
	)


# --- Moving ---


func _turn(wish: Vector3, delta: float) -> void:
	var target: float = facing_yaw
	var limit: float = deg_to_rad(turn_speed)
	if _is_committed():
		target = _attack_yaw
		limit = deg_to_rad(attack_turn_speed)
	elif not wish.is_zero_approx() and not (_skidding and get_horizontal_speed() > 0.5 * jog_speed):
		# In a skid the body turns only when most of the speed is gone.
		target = atan2(wish.x, wish.z)
		if not _grounded:
			limit *= air_control
	var difference: float = angle_difference(facing_yaw, target)
	# Proportional near the goal, so that the turn eases out, and never past the goal.
	var step: float = minf(absf(difference) * minf(turn_ease * delta, 1.0), limit * delta)
	facing_yaw = wrapf(facing_yaw + signf(difference) * step, -PI, PI)


## Sets the horizontal velocity.
func _push(wish: Vector3, intent: PlayerIntent, delta: float) -> void:
	var flat := Vector3(velocity.x, 0.0, velocity.z)
	var brake: float = jog_speed / stop_time
	if _is_committed():
		_carry = _carry.move_toward(Vector3.ZERO, brake * delta)
		flat = _carry + _lunge(rules.attack_time, delta)
	else:
		var target: Vector3 = wish * _pace(intent)
		_skidding = _wants_skid(flat, target)
		var rate: float = maxf(target.length(), jog_speed) / accelerate_time
		if target.is_zero_approx() or _skidding:
			target = Vector3.ZERO
			rate = brake
		if not _grounded:
			rate *= air_control
		flat = _slip_round(flat.move_toward(target, rate * delta), target, rate * delta)
	flat = _wading.steer(global_position, flat, delta, _air_time())
	velocity.x = flat.x
	velocity.z = flat.z


## Pushing straight at a trunk would hold the player fast. Turns such a push into a way round, on the
## side the push already leans to if there is room. Walls and boulders are too wide for that, and in
## front of something to hit one wants to stop. `target` is the velocity the player asks for.
func _slip_round(flat: Vector3, target: Vector3, change: float) -> Vector3:
	var hit := KinematicCollision3D.new()
	var near: float = 0.08 + target.length() * SLIP_FORESIGHT
	var side := Vector3.ZERO
	if _grounded and target.length() > 0.1:
		side = _way_round(target.normalized(), near, hit)
	if side.is_zero_approx():
		_slip_side = 0.0
		return flat
	# What an ordinary slide along the surface would keep, but never less than SLIP_SHARE.
	var share: float = maxf(target.normalized().dot(side), SLIP_SHARE)
	var aside: float = move_toward(maxf(flat.dot(side), 0.0), target.length() * share, change)
	# The speed straight at the obstacle fades as it comes closer.
	var onward: Vector3 = flat - side * flat.dot(side)
	return side * aside + onward * clampf(hit.get_travel().length() / near, 0.0, 1.0)


## Unit vector along the face of a thin obstacle right in the way, at most `near` metres ahead, or zero.
func _way_round(ahead: Vector3, near: float, hit: KinematicCollision3D) -> Vector3:
	if not test_move(global_transform, ahead * near, hit, safe_margin, false, 4):
		return Vector3.ZERO
	var into := Vector3.ZERO
	for i: int in hit.get_collision_count():
		var thing := hit.get_collider(i) as CollisionObject3D
		if thing != null and thing.collision_layer & LAYER_HITTABLE:
			return Vector3.ZERO
		if hit.get_angle(i) > floor_max_angle:
			into = -hit.get_normal(i)
	into = Vector3(into.x, 0.0, into.z).normalized()
	# What does not reach above a step's height is climbed, not walked round.
	var raised: Transform3D = global_transform.translated(Vector3.UP * step_height)
	if into.is_zero_approx() or not test_move(raised, ahead * (hit.get_travel().length() + 0.15)):
		return Vector3.ZERO
	var along := Vector3(-into.z, 0.0, into.x)
	if _slip_side == 0.0:
		var leaning: float = -1.0 if ahead.dot(along) < 0.0 else 1.0
		if _has_room(ahead, along * leaning):
			_slip_side = leaning
		elif _has_room(ahead, along * -leaning):
			_slip_side = -leaning
	return along * _slip_side


## True if the body can step aside by SLIP_WIDTH and then go on. Measured a step height up and along
## the ground, so that neither roots nor a slope count.
func _has_room(ahead: Vector3, side: Vector3) -> bool:
	var up: Vector3 = get_floor_normal() if is_on_floor() else Vector3.UP
	var from: Transform3D = global_transform.translated(Vector3.UP * step_height - ahead * 0.05)
	var aside: Vector3 = side.slide(up) * SLIP_WIDTH
	return (
		not test_move(from, aside)
		and not test_move(from.translated(aside), ahead.slide(up) * SLIP_DEPTH)
	)


## The speed of the lunge in the tick that ends at attack time `time`. It covers exactly
## the lunge's length between its start and the moment the blade begins to cut.
func _lunge(time: float, delta: float) -> Vector3:
	var hit: float = visual.get_attack_timing(rules.attack_index).get("hit_start", 0.0)
	var length: float = minf(lunge_time, hit)
	if length <= 0.0 or time <= 0.0:
		return Vector3.ZERO
	var share: float = _ease((time - hit) / length + 1.0) - _ease((time - delta - hit) / length + 1.0)
	return Vector3(sin(_attack_yaw), 0.0, cos(_attack_yaw)) * (get_lunge_length() * share / delta)


## Metres. A character with slow legs lunges less far, or it would seem to be pushed.
func get_lunge_length() -> float:
	return lunge_distance * lerpf(0.5, 1.0, get_pace_scale())


static func _ease(x: float) -> float:
	return 0.5 - 0.5 * cos(PI * clampf(x, 0.0, 1.0))


func _pace(intent: PlayerIntent) -> float:
	var pace: float = jog_speed
	var depth: float = get_water_depth()
	if intent.walk or rules.state == PlayerRules.State.ATTACK:
		pace = walk_speed
	elif intent.sprint and depth <= Wading.FREE_DEPTH:
		pace = sprint_speed
	return pace * _wading.pace_factor(depth)


## Seconds until a flying body is down at the edge of the deep water, 0 on the ground.
func _air_time() -> float:
	if _grounded:
		return 0.0
	var edge: float = _world.get_water_level() - _world.get_max_wade_depth()
	var height: float = maxf(global_position.y - edge, 0.0)
	var gravity: float = 2.0 * jump_height / (rise_time * rise_time)
	var up: float = maxf(velocity.y, 0.0)
	var rising: float = gravity * (cut_gravity_factor if _jump_cut else 1.0)
	var falling: float = gravity * fall_gravity_factor
	# First up to the top, then down from there with the speed the body has.
	var drop: float = height + up * up / (2.0 * rising)
	var down: float = maxf(-velocity.y, 0.0)
	return up / rising + (sqrt(down * down + 2.0 * falling * drop) - down) / falling + get_physics_process_delta_time()


func _wants_skid(flat: Vector3, target: Vector3) -> bool:
	if not _grounded or target.is_zero_approx():
		return false
	# It starts only at a jog, and once started it ends when the speed is nearly gone.
	var threshold: float = 0.25 if _skidding else 0.7
	return flat.length() > threshold * jog_speed and flat.angle_to(target) > deg_to_rad(skid_angle)


func _move(jump_held: bool, delta: float) -> void:
	var was_grounded: bool = _grounded
	var fall_speed: float = -velocity.y
	if _grounded:
		velocity.y = 0.0
	else:
		_jump_cut = _jump_cut or (velocity.y > 0.0 and not jump_held)
		# Half of the gravity before the move and half after it: the height of a jump then comes out
		# exact and does not depend on the tick rate.
		_fall(delta * 0.5)
	var before: Vector3 = global_position
	if _grounded and get_horizontal_speed() > 0.1:
		_step_up(Vector3(velocity.x, 0.0, velocity.z) * delta)
	move_and_slide()
	_stay_in_bounds()
	global_position = _wading.hold_back(before, global_position)
	_grounded = is_on_floor() or (was_grounded and velocity.y <= 0.0 and _step_down())
	if _grounded:
		velocity.y = 0.0
	else:
		_fall(delta * 0.5)
	_notice_wedged(global_position - before, delta)
	if _grounded:
		_wading.stand(global_position)
	_smooth_step(global_position - before, was_grounded, delta)
	_look_after(delta)
	_touch_water(before, was_grounded, fall_speed)


func _fall(delta: float) -> void:
	var gravity: float = 2.0 * jump_height / (rise_time * rise_time)
	if velocity.y <= 0.0:
		gravity *= fall_gravity_factor
	elif _jump_cut:
		gravity *= cut_gravity_factor
	velocity.y = maxf(velocity.y - gravity * delta, -terminal_speed)


## CharacterBody3D treats the edge of even a low step as a wall. If the way is free one step height
## further up and there is walkable ground to land on, lift the body onto it.
func _step_up(motion: Vector3) -> void:
	var hit := KinematicCollision3D.new()
	# Several contacts, because the first one is often the floor the body stands on.
	if not test_move(global_transform, motion, hit, safe_margin, false, 4):
		return
	var into := Vector3.ZERO
	for i: int in hit.get_collision_count():
		if hit.get_angle(i) > floor_max_angle:
			into = -hit.get_normal(i)
	into = Vector3(into.x, 0.0, into.z).normalized()
	if into.is_zero_approx():
		return
	var up := Vector3.UP * step_height
	if test_move(global_transform, up):
		return
	var raised: Transform3D = global_transform.translated(up)
	# The round bottom of the capsule rests on the flat of the step only some way past its edge. Straight
	# into the step and not along the motion, or a body that slides along the stairs would not climb.
	for distance: float in [0.04, 0.1, 0.16] as Array[float]:
		var forward: Vector3 = motion + into * distance
		if test_move(raised, forward):
			return
		if not test_move(raised.translated(forward), -up, hit):
			continue
		var gain: float = step_height + hit.get_travel().y
		if hit.get_angle() <= floor_max_angle and gain > 0.01:
			global_position += forward - motion + Vector3.UP * gain
			return


## The floor ended under the feet. If it goes on at most one step lower, this is a step and not a
## fall: the body goes down as far as it can (it may still rest on the edge) and stays "on the floor".
func _step_down() -> bool:
	var query := PhysicsRayQueryParameters3D.create(
		global_position + Vector3.UP * 0.1, global_position + Vector3.DOWN * (step_height + 0.02),
		LAYER_WORLD, [get_rid()]
	)
	var ground: Dictionary = get_world_3d().direct_space_state.intersect_ray(query)
	if ground.is_empty() or (ground.normal as Vector3).angle_to(Vector3.UP) > floor_max_angle:
		return false
	apply_floor_snap()
	if not is_on_floor():
		move_and_collide(Vector3(0.0, minf(ground.position.y - global_position.y, 0.0), 0.0))
	return true


## A step up or down happens within one tick. The drawn body (and with it the camera) starts from where
## it was and catches up.
func _smooth_step(moved: Vector3, was_grounded: bool, delta: float) -> void:
	_step_offset *= exp(-step_smoothing * delta)
	if not was_grounded or not _grounded:
		return
	var flat := Vector3(moved.x, 0.0, moved.z)
	var expected := Vector3(velocity.x, 0.0, velocity.z) * delta
	# What a walkable slope could explain is not a step.
	if absf(moved.y) > expected.length() + 0.02:
		_step_offset.y -= moved.y
		if moved.y > 0.0:
			_step_offset -= flat - expected
	_step_offset = _step_offset.limit_length(2.0 * step_height)


func _notice_wedged(moved: Vector3, delta: float) -> void:
	_wedged = _wedged + delta if not _grounded and moved.length() < 0.2 * delta else 0.0
	if _wedged > WEDGED_TIME:
		_grounded = true
		velocity.y = 0.0


func _stay_in_bounds() -> void:
	var area: Rect2 = _world.get_bounds().grow(-RADIUS)
	var inside := Vector3(
		clampf(global_position.x, area.position.x, area.end.x), global_position.y,
		clampf(global_position.z, area.position.y, area.end.y)
	)
	if inside.x != global_position.x:
		velocity.x = 0.0
	if inside.z != global_position.z:
		velocity.z = 0.0
	global_position = inside


## Remembers safe ground, and goes back to it after a fall through the world.
func _look_after(delta: float) -> void:
	var feet: Vector3 = global_position
	if feet.y < _world.get_ground_height(feet.x, feet.z) - LOST_DEPTH:
		print("Player: fell below the ground at %s, put back" % feet)
		if _rescued:
			respawn()
		else:
			teleport(_last_safe)
			_rescued = true
		return
	if is_on_floor() and get_water_depth() < _world.get_max_wade_depth():
		_seconds_safe += delta
		if _seconds_safe > 0.3:
			_seconds_safe = 0.0
			_last_safe = feet
			_rescued = false


func _touch_water(before: Vector3, was_grounded: bool, fall_speed: float) -> void:
	var depth: float = get_water_depth()
	if depth <= 0.02:
		_wade_distance = 0.0
		return
	if _grounded and not was_grounded:
		_world.apply_splash(global_position, clampf(fall_speed / 8.0, 0.3, 1.0))
	# One splash per stride.
	_wade_distance += Vector2(global_position.x - before.x, global_position.z - before.z).length()
	if _grounded and _wade_distance > 0.7:
		_wade_distance = 0.0
		_world.apply_splash(global_position, clampf(depth, 0.1, 0.4))


## Puts the body somewhere at once: standing still, facing `facing_yaw`, everything forgotten.
func teleport(feet: Vector3) -> void:
	global_transform = Transform3D(Basis.IDENTITY, feet)
	velocity = Vector3.ZERO
	visual.cancel_attack()
	visual.process_mode = Node.PROCESS_MODE_INHERIT
	visual.rotation.y = facing_yaw
	visual.position = Vector3.ZERO
	rules.reset()
	_grounded = true
	_wedged = 0.0
	_skidding = false
	_slip_side = 0.0
	_hit_stop_left = 0
	_step_offset = Vector3.ZERO
	_last_safe = feet
	_seconds_safe = 0.0
	_wading.stand(feet)
	_jump_pressed = false
	_attack_pressed = false
	reset_physics_interpolation()
	teleported.emit()


# --- The character model ---


func _on_character_changed(_display_name: String) -> void:
	_capsule.height = maxf(visual.get_height(), 2.0 * RADIUS)
	_shape.position.y = _capsule.height * 0.5
	var paces: Vector3 = fit_paces(
		Vector3(walk_target, jog_target, sprint_target), visual.get_speed_limits()
	)
	walk_speed = paces.x
	jog_speed = paces.y
	sprint_speed = paces.z


# --- The sword ---


func _on_attack_hit_started(_index: int) -> void:
	var forward := Vector3(sin(facing_yaw), 0.0, cos(facing_yaw))
	var middle: Vector3 = Vector3.UP * (sweep_bottom + sweep_top) * 0.5
	var stopped: bool = false
	for target: CollisionObject3D in _find_targets(global_position + middle, forward):
		var away: Vector3 = target.global_position - global_position
		away = Vector3(away.x, 0.0, away.z).normalized()
		var at: Vector3 = _point_on(target, global_position + middle)
		target.call(&"take_hit", HitInfo.new(at, away))
		hit_landed.emit(target, at)
		stopped = stopped or (target.collision_layer & LAYER_WORLD) != 0
	_world.apply_slash(global_position + middle + forward * reach * 0.5, forward, reach * 0.55)
	if stopped and hit_stop_ticks > 0:
		# Only this body and its animation stop. Slowing down the whole engine (Engine.time_scale)
		# would also stop the target, the camera and the chips, which should fly.
		_hit_stop_left = hit_stop_ticks
		visual.process_mode = Node.PROCESS_MODE_DISABLED


## Everything the blade reaches: within the reach, at a height between knee and head, inside the
## angle it sweeps, and not behind something solid.
func _find_targets(centre: Vector3, forward: Vector3) -> Array[CollisionObject3D]:
	_sweep.radius = reach
	_sweep.height = sweep_top - sweep_bottom
	var query := PhysicsShapeQueryParameters3D.new()
	query.shape = _sweep
	query.transform = Transform3D(Basis.IDENTITY, centre)
	query.collision_mask = LAYER_HITTABLE
	var space: PhysicsDirectSpaceState3D = get_world_3d().direct_space_state
	var found: Array[CollisionObject3D] = []
	var shields: Array[RID] = [get_rid()]
	for overlap: Dictionary in space.intersect_shape(query):
		var body := overlap.collider as CollisionObject3D
		if body == null or not body.has_method(&"take_hit") or body in found:
			continue
		shields.append(body.get_rid())
		var towards: Vector3 = body.global_position - centre
		towards.y = 0.0
		if towards.is_zero_approx() or forward.angle_to(towards) <= deg_to_rad(sweep_angle * 0.5):
			found.append(body)
	return found.filter(func(body: CollisionObject3D) -> bool:
		var there := Vector3(body.global_position.x, centre.y, body.global_position.z)
		var line := PhysicsRayQueryParameters3D.create(centre, there, LAYER_WORLD, shields)
		return space.intersect_ray(line).is_empty())


## Where the blade meets the target's surface.
func _point_on(target: CollisionObject3D, from: Vector3) -> Vector3:
	var there := Vector3(target.global_position.x, from.y, target.global_position.z)
	var query := PhysicsRayQueryParameters3D.create(from, there, LAYER_HITTABLE, [get_rid()])
	var hit: Dictionary = get_world_3d().direct_space_state.intersect_ray(query)
	return hit.position if not hit.is_empty() and hit.collider == target else there
