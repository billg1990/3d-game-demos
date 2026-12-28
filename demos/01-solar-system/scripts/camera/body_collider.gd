class_name BodyCollider
extends RefCounted
## Keeps the camera out of the bodies with plain sphere maths; there is no physics in this project.

const CLEARANCE_IN_RADII := 1.05
## Keeps small bodies away from the near plane, where 5 % of the radius is not enough.
const MIN_CLEARANCE := 0.06

var _bodies: Array[CelestialBody]


func _init(bodies: Array[CelestialBody]) -> void:
	_bodies = bodies


static func safe_radius(body: CelestialBody) -> float:
	return maxf(body.radius * CLEARANCE_IN_RADII, body.radius + MIN_CLEARANCE)


## The position moved out of any body along the surface normal.
func push_out(pos: Vector3) -> Vector3:
	for body: CelestialBody in _bodies:
		var offset: Vector3 = pos - body.global_position
		var limit: float = safe_radius(body)
		if offset.length_squared() < limit * limit:
			var normal: Vector3 = Vector3.UP if offset.is_zero_approx() else offset.normalized()
			pos = body.global_position + normal * limit
	return pos


## Moves from one free position towards another and stops at the first surface on the way, so that a
## fast camera cannot jump through a planet between two frames.
func move(from: Vector3, to: Vector3) -> Vector3:
	for body: CelestialBody in _bodies:
		# Slightly smaller than the push-out radius, so that a camera resting on it can slide.
		var hit: PackedVector3Array = Geometry3D.segment_intersects_sphere(
			from, to, body.global_position, safe_radius(body) * 0.999
		)
		if not hit.is_empty():
			to = hit[0]
	return push_out(to)


## The velocity without the part that points into a body the camera is touching.
func slide(pos: Vector3, velocity: Vector3) -> Vector3:
	for body: CelestialBody in _bodies:
		var offset: Vector3 = pos - body.global_position
		if offset.length() < safe_radius(body) * 1.001:
			var normal: Vector3 = offset.normalized()
			velocity -= normal * minf(velocity.dot(normal), 0.0)
	return velocity


## Distance to the nearest surface.
func altitude(pos: Vector3) -> float:
	var nearest: float = INF
	for body: CelestialBody in _bodies:
		nearest = minf(nearest, pos.distance_to(body.global_position) - body.radius)
	return maxf(nearest, 0.0)
