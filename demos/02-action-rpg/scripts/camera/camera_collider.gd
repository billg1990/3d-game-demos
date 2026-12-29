class_name CameraCollider
extends RefCounted
## Finds how far behind the player the camera may be without being inside something, below the ground
## or under water.
##
## Thick things (walls, ground, boulders) pull the camera in at once and let it out gently. Thin things
## (tree trunks) would make it jump in and out on every step through a forest, so one that merely
## stands between camera and player is ignored for a moment, and if the player stays behind it the
## camera glides past it.

## Radius (metres) of the ball that must fit where the camera is. Larger than the reach of the camera's
## near plane, smaller than the player's body, so that the ball always fits at the player.
const BALL_RADIUS := 0.2
const LAYER_WORLD := 1
## Sight lines next to the one that is blocked, metres to the side. A trunk of up to 0.7 m blocks at most
## THIN_LINES of them; the end of a wall that is in the way blocks more.
const LINES: Array[float] = [-1.2, -0.8, -0.4, 0.0, 0.4, 0.8, 1.2]
const THIN_LINES := 2

## Seconds a thin thing may hide the player before the camera moves in front of it.
var patience: float = 0.45
## How fast the camera glides in (thin things) and out (always), per second.
var glide_in: float = 9.0
var glide_out: float = 3.5
## Seconds the way must be free before the camera moves out again.
var hold_time: float = 0.2
## Metres above the ground and above the water surface.
var ground_margin: float = 0.3
var water_margin: float = 0.2
## Never closer to the pivot than this, even if that means being inside something.
var min_distance: float = 0.1

## Where the camera is now, in metres from the pivot.
var distance: float = 4.0

var _world: GameWorld
var _space: PhysicsDirectSpaceState3D
var _ball := PhysicsShapeQueryParameters3D.new()
var _hidden_for: float = 0.0
var _free_for: float = 0.0
## Something keeps, or has just kept, the camera closer than wanted.
var _held_in: bool = false


func _init(world: GameWorld, space: PhysicsDirectSpaceState3D) -> void:
	_world = world
	_space = space
	var sphere := SphereShape3D.new()
	sphere.radius = BALL_RADIUS
	_ball.shape = sphere
	_ball.collision_mask = LAYER_WORLD


## Advances by one frame. `back` is the unit vector from the pivot to the camera, `wanted` the
## distance the player chose. Returns the new distance.
func update(pivot: Vector3, back: Vector3, wanted: float, delta: float) -> float:
	var reachable: float = _free_distance(pivot, back, wanted)
	if reachable >= wanted:
		_hidden_for = 0.0
		_free_for += delta
		if not _held_in or distance > wanted:
			# The player's own zoom is followed at once.
			distance = wanted
		elif _free_for > hold_time:
			distance = _glide(distance, wanted, glide_out, delta)
		_held_in = _held_in and distance < wanted - 0.01
	elif distance > reachable and _is_thin(pivot, back, reachable, wanted):
		# The camera is behind the thing, or passing it.
		_hidden_for += delta
		_held_in = true
		if _hidden_for > patience:
			distance = _glide(distance, reachable, glide_in, delta)
		else:
			distance = minf(distance, wanted)
	else:
		# Something solid, or a thin thing with the camera already in front of it.
		_free_for = 0.0
		_held_in = true
		distance = minf(_glide(distance, reachable, glide_out, delta), reachable)
	# Gliding past a thin thing must not lead through it.
	if distance > reachable and _is_inside(pivot + back * distance):
		distance = reachable
		_free_for = 0.0
	return distance


## Jumps to where the camera belongs, without gliding.
func snap(pivot: Vector3, back: Vector3, wanted: float) -> void:
	distance = _free_distance(pivot, back, wanted)
	_hidden_for = 0.0
	_free_for = hold_time
	_held_in = distance < wanted


## The lowest height the camera may have at this place.
func lowest(at: Vector3) -> float:
	var ground: float = _world.get_ground_height(at.x, at.z)
	var water: float = _world.get_water_level()
	return maxf(ground + ground_margin, water + water_margin if water > ground else -INF)


## How far (metres, at most `wanted`) the camera at this place can be raised without hitting anything.
func headroom(at: Vector3, wanted: float) -> float:
	if wanted <= 0.0:
		return 0.0
	_ball.transform = Transform3D(Basis.IDENTITY, at)
	_ball.motion = Vector3.UP * wanted
	return wanted * _space.cast_motion(_ball)[0]


## How far (metres, at most `wanted`) a ball of this radius can move from `centre` along `side`.
func room_beside(centre: Vector3, side: Vector3, wanted: float, radius: float) -> float:
	var sphere := _ball.shape as SphereShape3D
	sphere.radius = radius
	_ball.transform = Transform3D(Basis.IDENTITY, centre)
	_ball.motion = side * wanted
	var room: float = wanted * _space.cast_motion(_ball)[0]
	sphere.radius = BALL_RADIUS
	return room


func _free_distance(pivot: Vector3, back: Vector3, wanted: float) -> float:
	var free: float = wanted
	_ball.transform = Transform3D(Basis.IDENTITY, pivot)
	_ball.motion = back * wanted
	if _is_inside(pivot):
		# Rare: the ball does not even fit at the pivot. A shape cast ignores what it starts in, so
		# look along a line instead.
		var line := PhysicsRayQueryParameters3D.create(pivot, pivot + back * wanted, LAYER_WORLD)
		var hit: Dictionary = _space.intersect_ray(line)
		if not hit.is_empty():
			free = pivot.distance_to(hit.position as Vector3) - BALL_RADIUS
	else:
		free = wanted * _space.cast_motion(_ball)[0]
	free = maxf(free, min_distance)
	# The water surface has no collider, and the ground could have a gap.
	var at: Vector3 = pivot + back * free
	var floor_height: float = lowest(at)
	if at.y < floor_height and back.y < -0.01 and pivot.y > floor_height:
		free = maxf(minf(free, (floor_height - pivot.y) / back.y), min_distance)
	return free


func _is_inside(at: Vector3) -> bool:
	_ball.transform = Transform3D(Basis.IDENTITY, at)
	return not _space.intersect_shape(_ball, 1).is_empty()


func _is_thin(pivot: Vector3, back: Vector3, reachable: float, wanted: float) -> bool:
	if _is_inside(pivot + back * wanted):
		return false
	var side: Vector3 = back.cross(Vector3.UP).normalized()
	# Parallel lines from a little before the thing to the camera.
	var from: Vector3 = pivot + back * maxf(reachable - 0.3, 0.0)
	var to: Vector3 = pivot + back * wanted
	var blocked: int = 0
	for offset: float in LINES:
		var line := PhysicsRayQueryParameters3D.create(
			from + side * offset, to + side * offset, LAYER_WORLD
		)
		blocked += int(not _space.intersect_ray(line).is_empty())
	return blocked <= THIN_LINES


static func _glide(from: float, to: float, rate: float, delta: float) -> float:
	return lerpf(from, to, 1.0 - exp(-rate * delta))
