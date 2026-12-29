class_name Wading
extends RefCounted
## How water slows the player down and where it stops them.
##
## The rule: from the ground nobody gets into water deeper than the level's wading limit, not on foot
## and not with a jump. The edge of the deep is led along as a wall is, only softer. Whoever left
## something that is not the ground (the bridge, a boulder) may drop into the deep, and whoever is in
## it may walk anywhere, slowly, until they stand in wadeable water again: nobody is ever stuck.

## Metres of water at the feet that do not slow anyone down.
const FREE_DEPTH := 0.15
## Pace at the deepest wadeable water, and in water that is too deep, as a share of the normal pace.
const PACE_AT_LIMIT := 0.5
const PACE_TOO_DEEP := 0.42
## Feet at least this far (metres) above the highest ground under the body stand on something else.
const OFF_GROUND := 0.2
## The barrier stands this far before the edge (metres, seen from the body's centre), so the feet do
## not hang over.
const LOOK_AHEAD := 0.15
## Hardest braking before the edge, m/s2: about that of a jogger who lets go of the key. A jump is
## braked more gently, over the whole way that is left.
const BRAKE := 30.0
## Step (metres) in which the way ahead is searched for the edge.
const SCAN_STEP := 0.1
## Sliding along a curved edge drifts a little past the limit; up to this much deeper still counts as
## "at the edge" and may only get shallower.
const DRIFT := 0.12
## Share of the speed along the edge that goes towards the bank, and the speed (m/s) with which someone
## between the limit and DRIFT is led back.
const BANK_BIAS := 0.15
const BANK_PULL := 0.6
## Half the distance over which the slope of the river bed is measured, metres.
const SLOPE_SPAN := 0.1

## The body stands on, or left, something from which one may drop into the deep.
var may_enter: bool = false

var _world: GameWorld
var _body: CollisionObject3D


func _init(world: GameWorld, body: CollisionObject3D) -> void:
	_world = world
	_body = body


## Water above the feet, in metres. 0 on dry land, on a bridge and in the air.
func depth_at_feet(feet: Vector3) -> float:
	return maxf(0.0, _world.get_water_level() - feet.y)


func is_too_deep(feet: Vector3) -> bool:
	return depth_at_feet(feet) > _world.get_max_wade_depth() + DRIFT


## Share of the normal pace in water of this depth.
func pace_factor(depth: float) -> float:
	var limit: float = _world.get_max_wade_depth()
	if depth > limit + DRIFT:
		return PACE_TOO_DEEP
	return lerpf(1.0, PACE_AT_LIMIT, clampf(inverse_lerp(FREE_DEPTH, limit, depth), 0.0, 1.0))


## Call in every tick in which the body stands. What it stands on decides what the next jump may do.
func stand(feet: Vector3) -> void:
	# All round the body and not just below its centre, which hangs over at the lip of a steep bank.
	var ground: float = _world.get_ground_height(feet.x, feet.z)
	for i: int in 8:
		var rim: Vector3 = feet + Vector3(Player.RADIUS, 0.0, 0.0).rotated(Vector3.UP, i * TAU / 8.0)
		ground = maxf(ground, _world.get_ground_height(rim.x, rim.z))
	may_enter = is_too_deep(feet) or feet.y > ground + OFF_GROUND


## The horizontal velocity that keeps to the rule. `air_time` is how long the body will still fly, in
## seconds; 0 on the ground.
func steer(feet: Vector3, velocity: Vector3, delta: float, air_time := 0.0) -> Vector3:
	if may_enter:
		return velocity
	var wade: float = _world.get_max_wade_depth()
	var here: float = _world.get_water_depth(feet.x, feet.z)
	# Someone who has drifted past the limit is kept from going further, not from moving.
	var limit: float = maxf(wade, here)
	var way: Vector3 = _brake(feet, velocity, delta, air_time, limit)
	if _is_closed(_ahead(feet, way, delta), feet.y, limit):
		# Take away the part that points down the river bed and keep what runs along the edge, turned
		# a little towards the bank: exactly along an uneven edge the next step is often a hair deeper.
		var deeper: Vector3 = _towards_deeper(_ahead(feet, way, delta))
		way -= deeper * maxf(way.dot(deeper), 0.0)
		way -= deeper * way.length() * BANK_BIAS
		if _is_closed(_ahead(feet, way, delta), feet.y, limit):
			way = Vector3.ZERO
	if here > wade and air_time <= 0.0:
		# Past the limit, where only shallower water is open: the bank pulls.
		way -= _towards_deeper(feet) * BANK_PULL
	return way


## The last word after a move, for what steer() cannot foresee (sliding down a cliff or off a rock):
## the place where the body may be.
func hold_back(before: Vector3, feet: Vector3) -> Vector3:
	if may_enter:
		return feet
	var limit: float = _world.get_max_wade_depth() + DRIFT * 0.5
	if not _is_closed(feet, feet.y, maxf(limit, _world.get_water_depth(before.x, before.z))):
		return feet
	return Vector3(before.x, maxf(feet.y, _world.get_ground_height(before.x, before.z)), before.z)


## Slows the part of the velocity that leads to the edge of the deep, early enough that nobody runs
## into it as into a wall. On foot at the last moment; in the air evenly over the whole way, and only
## if the body would come down beyond the edge.
func _brake(feet: Vector3, velocity: Vector3, delta: float, air_time: float, limit: float) -> Vector3:
	var speed: float = velocity.length()
	if speed < 0.01:
		return velocity
	var direction: Vector3 = velocity / speed
	var reach: float = speed * air_time if air_time > 0.0 else speed * speed / (2.0 * BRAKE)
	var gap: float = _way_to_edge(feet, direction, reach + LOOK_AHEAD, limit)
	if gap == INF:
		return velocity
	var deeper: Vector3 = _towards_deeper(feet + direction * gap)
	if deeper.is_zero_approx():
		deeper = direction
	var across: float = velocity.dot(deeper)
	if across <= 0.0:
		return velocity
	# From here both parts are seen across the edge, which most ways meet at an angle.
	var room: float = maxf((gap - LOOK_AHEAD) * direction.dot(deeper), 0.001)
	var allowed: float = sqrt(2.0 * BRAKE * room)
	if air_time > 0.0:
		# Braking at v2 / 2s stops exactly at the edge, and the same number comes out in every tick.
		allowed = minf(allowed, maxf(across - across * across / (2.0 * room) * delta, 0.0))
	return velocity - deeper * maxf(across - allowed, 0.0)


## Metres from `feet` along `direction` to the first place that is closed, INF if there is none within
## `reach`.
func _way_to_edge(feet: Vector3, direction: Vector3, reach: float, limit: float) -> float:
	var open: float = 0.0
	while open < reach:
		var closed: float = minf(open + SCAN_STEP, reach)
		if not _is_closed(feet + direction * closed, feet.y, limit):
			open = closed
			continue
		# Narrow it down, or the braking would jump with every step of the search.
		for i: int in 4:
			var middle: float = (open + closed) * 0.5
			if _is_closed(feet + direction * middle, feet.y, limit):
				closed = middle
			else:
				open = middle
		return closed
	return INF


## True where the water is deeper than `limit` and nothing carries the body over it.
func _is_closed(at: Vector3, feet_height: float, limit: float) -> bool:
	if _world.get_water_depth(at.x, at.z) <= limit:
		return false
	# A bridge deck or a boulder below the feet, or at most a step above them.
	var bottom: float = _world.get_water_level() - limit
	var top: float = maxf(feet_height, bottom) + 0.5
	var line := PhysicsRayQueryParameters3D.create(
		Vector3(at.x, top, at.z), Vector3(at.x, bottom, at.z), Player.LAYER_WORLD, [_body.get_rid()]
	)
	return _body.get_world_3d().direct_space_state.intersect_ray(line).is_empty()


static func _ahead(feet: Vector3, velocity: Vector3, delta: float) -> Vector3:
	return feet + velocity * delta + velocity.normalized() * LOOK_AHEAD


## Horizontal unit vector towards deeper water, or zero on a level river bed.
func _towards_deeper(at: Vector3) -> Vector3:
	var x: float = (
		_world.get_water_depth(at.x + SLOPE_SPAN, at.z) - _world.get_water_depth(at.x - SLOPE_SPAN, at.z)
	)
	var z: float = (
		_world.get_water_depth(at.x, at.z + SLOPE_SPAN) - _world.get_water_depth(at.x, at.z - SLOPE_SPAN)
	)
	return Vector3(x, 0.0, z).normalized()
