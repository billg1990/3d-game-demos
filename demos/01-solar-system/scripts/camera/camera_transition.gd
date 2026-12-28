class_name CameraTransition
extends RefCounted
## One smooth flight from where the camera is to a view of another body.
##
## Both ends of the path move: the start drifts on with the speed the camera had, the end follows the
## target. The camera therefore leaves and arrives without a jerk even when the planets race around.
##
## The path is half way between a straight line and a spiral around the target. A straight line alone
## would pass close by the target and then whip the view around. On top comes an arch over (or under)
## the ecliptic, just high enough to clear the Sun and any planet in between.

## Seconds for a short hop, and for a flight across the system or one that turns right around.
const MIN_DURATION := 1.1
const MAX_DURATION := 1.6
const LONG_DISTANCE := 90.0
const LONG_TURN := PI * 0.75
## The camera finishes turning to its target after this share of the flight.
const TURN_SHARE := 0.95
## Every flight arches a little, as a share of its length; it shows the system from above.
const BASE_ARCH := 0.07
const MAX_ARCH := 0.6
## The path keeps about this many radii between itself and the centre of a planet or of the Sun.
const PLANET_CLEARANCE := 1.7
const STAR_CLEARANCE := 2.4
## 0 flies in a straight line, 1 spirals around the target.
const SPIRAL_SHARE := 0.5
## Pieces of the path that are checked for bodies in the way.
const PATH_PIECES := 16
## How fast the speed the camera had at the start fades away, per second.
const DRIFT_DAMPING := 8.0
## Units per second. Jumping to another date moves the camera at any speed; that must not count.
const MAX_DRIFT := 300.0
## How fast the arch adapts when bodies move into the path, per second.
const ARCH_DAMPING := 6.0

var finished: bool = false

var _bodies: Array[CelestialBody]
var _collider: BodyCollider
var _start: Vector3
var _drift: Vector3
var _start_angles: Vector2
var _target_yaw: float
## How far the path turns around the target, in radians; accumulated like the target yaw.
var _spiral_turn: float
var _duration: float
var _time: float = 0.0
var _side: float = 1.0  # 1 arches to the north, -1 to the south
var _arch: float = 0.0


## `start` and `velocity` are the camera's pose and speed right now.
func _init(
	bodies: Array[CelestialBody], collider: BodyCollider, start: Transform3D,
	velocity: Vector3, goal: Vector3, target: CelestialBody
) -> void:
	_bodies = bodies
	_collider = collider
	_start = start.origin
	_drift = velocity.limit_length(MAX_DRIFT)
	var euler: Vector3 = start.basis.get_euler()
	_start_angles = Vector2(euler.y, euler.x)
	_target_yaw = euler.y + angle_difference(
		euler.y, look_angles(target.global_position - start.origin).x
	)
	_spiral_turn = _turn_around(target.global_position, start.origin, goal)
	var length: float = start.origin.distance_to(goal)
	var effort: float = maxf(
		length / LONG_DISTANCE, absf(_target_yaw - _start_angles.x) / LONG_TURN
	)
	_duration = lerpf(MIN_DURATION, MAX_DURATION, minf(effort, 1.0))
	var north: float = _needed_arch(start.origin, goal, target.global_position, 1.0)
	var south: float = _needed_arch(start.origin, goal, target.global_position, -1.0)
	_side = 1.0 if north <= south else -1.0
	_arch = minf(north, south)


## Yaw and pitch (radians) that make a camera look along a direction.
static func look_angles(direction: Vector3) -> Vector2:
	var d: Vector3 = direction.normalized()
	return Vector2(atan2(-d.x, -d.z), asin(clampf(d.y, -1.0, 1.0)))


## The camera pose `delta` seconds later. `goal` is where the camera has to end up right now.
func advance(delta: float, goal: Vector3, target: CelestialBody) -> Transform3D:
	_time += delta
	var progress: float = minf(_time / _duration, 1.0)
	finished = progress >= 1.0

	var fade: float = 1.0 - exp(-DRIFT_DAMPING * delta)
	_start += _drift * fade / DRIFT_DAMPING
	_drift *= 1.0 - fade

	var centre: Vector3 = target.global_position
	_spiral_turn += angle_difference(_spiral_turn, _turn_around(centre, _start, goal))
	var needed: float = _needed_arch(_start, goal, centre, _side)
	_arch = lerpf(_arch, needed, 1.0 - exp(-ARCH_DAMPING * delta))
	var w: float = _ease(progress)
	var pos: Vector3 = _path_point(_start, goal, centre, w) + Vector3.UP * _side * _arch * _bump(w)
	pos = _collider.push_out(pos)

	# Interpolating yaw and pitch instead of a quaternion keeps the horizon level. The yaw is
	# accumulated, so it cannot flip to the other way round while the target moves.
	var look: Vector2 = look_angles(target.global_position - pos)
	_target_yaw += angle_difference(_target_yaw, look.x)
	# Smoothstep: a half turn already looks fast, and this has a lower peak speed than _ease().
	var turn: float = smoothstep(0.0, TURN_SHARE, progress)
	var yaw: float = lerpf(_start_angles.x, _target_yaw, turn)
	var pitch: float = lerpf(_start_angles.y, look.y, turn)
	return Transform3D(Basis.from_euler(Vector3(pitch, yaw, 0.0)), pos)


## Smootherstep: starts and ends with zero speed and zero acceleration.
func _ease(t: float) -> float:
	return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


## The shape of the arch: 0 at both ends, 1 in the middle.
func _bump(w: float) -> float:
	return 4.0 * w * (1.0 - w)


## The angle around the target between the two ends of the path.
func _turn_around(centre: Vector3, start: Vector3, goal: Vector3) -> float:
	return angle_difference(look_angles(centre - start).x, look_angles(centre - goal).x)


## The path without the arch. `centre` is the target body's position.
func _path_point(start: Vector3, goal: Vector3, centre: Vector3, w: float) -> Vector3:
	var start_angles: Vector2 = look_angles(centre - start)
	var yaw: float = start_angles.x + _spiral_turn * w
	var pitch: float = lerpf(start_angles.y, look_angles(centre - goal).y, w)
	var distance: float = lerpf(start.distance_to(centre), goal.distance_to(centre), w)
	var spiral: Vector3 = Basis.from_euler(Vector3(pitch, yaw, 0.0)) * Vector3.BACK * distance
	return start.lerp(goal, w).lerp(centre + spiral, SPIRAL_SHARE)


## Height in the middle of the arch that lifts the path over everything in its way.
func _needed_arch(start: Vector3, goal: Vector3, centre: Vector3, side: float) -> float:
	var length: float = start.distance_to(goal)
	var arch: float = length * BASE_ARCH
	var from: Vector3 = start
	for i: int in PATH_PIECES:
		var to: Vector3 = _path_point(start, goal, centre, float(i + 1) / PATH_PIECES)
		for body: CelestialBody in _bodies:
			var closest: Vector3 = Geometry3D.get_closest_point_to_segment(
				body.global_position, from, to
			)
			var offset: Vector3 = closest - body.global_position
			var clearance: float = body.radius * (
				STAR_CLEARANCE if body.kind == "star" else PLANET_CLEARANCE
			)
			if offset.length_squared() >= clearance * clearance:
				continue
			var share: float = 0.5
			if not from.is_equal_approx(to):
				share = from.distance_to(closest) / from.distance_to(to)
			var bump: float = _bump((i + share) / PATH_PIECES)
			if bump > 0.0:
				var sideways_squared: float = offset.x * offset.x + offset.z * offset.z
				var lift: float = sqrt(clearance * clearance - sideways_squared) - offset.y * side
				arch = maxf(arch, lift / bump)
		from = to
	return minf(arch, length * MAX_ARCH)
