class_name Wading
extends RefCounted
## How water slows the player down and where it stops them. Plain functions of a position and a
## velocity; the level's height data is the only thing they look at.
##
## The rule: from wadeable water nobody walks into deeper water, they slide along the edge as along a
## wall. Whoever is already too deep (jumped off the bridge) may walk anywhere, slowly, so nobody is
## ever stuck in the river.

## Metres of water at the feet that do not slow anyone down.
const FREE_DEPTH := 0.15
## Pace at the deepest wadeable water, and in water that is too deep, as a share of the normal pace.
const PACE_AT_LIMIT := 0.5
const PACE_TOO_DEEP := 0.42
## The barrier looks this far ahead of the body's centre (metres), so the feet do not hang over.
const LOOK_AHEAD := 0.15
## Sliding along a curved edge drifts a little past the limit; up to this much deeper still counts as
## "at the edge" and may only get shallower.
const DRIFT := 0.12
## Share of the speed along the edge that goes towards the bank, and the speed (m/s) with which someone
## between the limit and DRIFT is led back.
const BANK_BIAS := 0.15
const BANK_PULL := 0.6
## Half the distance over which the slope of the river bed is measured, metres.
const SLOPE_SPAN := 0.1


## Water above the feet, in metres. 0 on dry land and on a bridge.
static func depth_at_feet(world: GameWorld, feet: Vector3) -> float:
	return maxf(0.0, world.get_water_level() - feet.y)


static func is_too_deep(world: GameWorld, feet: Vector3) -> bool:
	return depth_at_feet(world, feet) > world.get_max_wade_depth() + DRIFT


## Share of the normal pace in water of this depth.
static func pace_factor(depth: float, max_wade_depth: float) -> float:
	if depth > max_wade_depth + DRIFT:
		return PACE_TOO_DEEP
	return lerpf(1.0, PACE_AT_LIMIT, clampf(inverse_lerp(FREE_DEPTH, max_wade_depth, depth), 0.0, 1.0))


## The part of a horizontal velocity that does not lead from wadeable into deeper water.
static func keep_out_of_deep(
	world: GameWorld, feet: Vector3, velocity: Vector3, delta: float
) -> Vector3:
	var here: float = depth_at_feet(world, feet)
	if here <= 0.0 or is_too_deep(world, feet):
		return velocity
	var wade: float = world.get_max_wade_depth()
	var ahead: Vector3 = _ahead(feet, velocity, delta)
	var way: Vector3 = velocity
	if world.get_water_depth(ahead.x, ahead.z) > maxf(wade, here):
		# Take away the part that points down the river bed and keep what runs along the edge, turned
		# a little towards the bank: exactly along an uneven edge the next step is often a hair deeper.
		var deeper: Vector3 = _towards_deeper(world, ahead)
		way -= deeper * maxf(velocity.dot(deeper), 0.0)
		way -= deeper * way.length() * BANK_BIAS
		ahead = _ahead(feet, way, delta)
		if world.get_water_depth(ahead.x, ahead.z) > maxf(wade, here):
			way = Vector3.ZERO
	if here > wade:
		# Past the limit, where only shallower water is open: the bank pulls.
		way -= _towards_deeper(world, feet) * BANK_PULL
	return way


static func _ahead(feet: Vector3, velocity: Vector3, delta: float) -> Vector3:
	return feet + velocity * delta + velocity.normalized() * LOOK_AHEAD


## Horizontal unit vector towards deeper water, or zero on a level river bed.
static func _towards_deeper(world: GameWorld, at: Vector3) -> Vector3:
	var x: float = (
		world.get_water_depth(at.x + SLOPE_SPAN, at.z) - world.get_water_depth(at.x - SLOPE_SPAN, at.z)
	)
	var z: float = (
		world.get_water_depth(at.x, at.z + SLOPE_SPAN) - world.get_water_depth(at.x, at.z - SLOPE_SPAN)
	)
	return Vector3(x, 0.0, z).normalized()
