extends PlayerCase
## A check by hand of the level's river, not part of run_checks.sh: tries to get across the deep water at a
## dozen places away from ford and bridge, running and jumping, which must fail everywhere; then over the
## ford and the bridge, both ways, which must work.
##   godot --headless --path . --fixed-fps 60 [res://scenes/arena.tscn] -- --run-script=res://tests/arena/river_check.gd

const PLACES := 12
## Distance (metres) that a place keeps from bridge, ford and the other places. A try that slides along the
## bank until it comes this near to a bridge or ford may get across there.
const APART := 9.0

var _crossings: Array[Vector3] = []


func _ready() -> void:
	await take_over()
	for landmark: Dictionary in world.get_landmarks():
		if landmark.type == "bridge" or landmark.type == "ford":
			_crossings.append(landmark.position)
	var wade: float = world.get_max_wade_depth()
	var random := RandomNumberGenerator.new()
	random.seed = 11
	var bounds: Rect2 = world.get_bounds().grow(-2.0)
	var places: Array[Vector3] = []
	var tries: int = 0
	var across_count: int = 0
	var deepest: float = 0.0
	var longest_still: int = 0
	for i: int in 20000:
		if places.size() >= PLACES:
			break
		var middle := Vector3(
			random.randf_range(bounds.position.x, bounds.end.x), 0.0, random.randf_range(bounds.position.y, bounds.end.y)
		)
		if world.get_water_depth(middle.x, middle.z) < 1.6 * wade or _is_near(middle, places + _crossings):
			continue
		var way: Dictionary = _way_across(middle)
		if way.is_empty():
			continue
		places.append(middle)
		for turn: float in [0.0, 0.6, -0.6] as Array[float]:
			for mode: String in ["run", "one jump", "hopping"]:
				tries += 1
				var result: Vector3 = await _try(way, turn, mode)
				deepest = maxf(deepest, result.y)
				longest_still = maxi(longest_still, roundi(result.z))
				across_count += int(result.x > 0.0)
				check(result.x == 0.0 and result.y < wade + 0.12, "%s, %s, turned %.1f: across %s, ground %.2f m deep" % [
					middle, mode, turn, result.x > 0.0, result.y
				])
	check(places.size() >= 3, "%d places to try" % places.size())
	for landmark: Dictionary in world.get_landmarks():
		if landmark.type == "bridge":
			await _cross(landmark.position as Vector3, bridge_way(landmark.position as Vector3, 3.0))
		elif landmark.type == "ford":
			var way: Dictionary = _way_across(landmark.position as Vector3)
			check(not way.is_empty(), "a way through the ford")
			if not way.is_empty():
				var along := Vector3(sin(way.yaw as float), 0.0, cos(way.yaw as float))
				var from: Vector3 = way.from
				await _cross(landmark.position as Vector3, {"from": from, "to": from + along * ((way.length as float) + 3.0)})
	done("%d places, %d tries, %d got across, deepest ground under the body %.2f m (limit %.2f)" % [
		places.size(), tries, across_count, deepest, wade
	])


func _is_near(at: Vector3, others: Array[Vector3]) -> bool:
	for other: Vector3 in others:
		if Vector2(at.x - other.x, at.z - other.z).length() < APART:
			return true
	return false


## Close enough to ford or bridge to use it.
func _is_at_crossing(at: Vector3) -> bool:
	for crossing: Vector3 in _crossings:
		if Vector2(at.x - crossing.x, at.z - crossing.z).length() < APART:
			return true
	return false


## The shortest way over the water through `middle`: start on dry land, yaw and length; empty if there is
## none within 20 metres or the start is not a place to stand on.
func _way_across(middle: Vector3) -> Dictionary:
	var best: Dictionary = {}
	var shortest: float = 40.0
	for i: int in 24:
		var yaw: float = i * TAU / 24.0
		var along := Vector3(sin(yaw), 0.0, cos(yaw))
		var back: float = _to_dry_land(middle, -along)
		var ahead: float = _to_dry_land(middle, along)
		var from: Vector3 = middle - along * (back + 3.0)
		if back + ahead < shortest and world.get_bounds().grow(-2.0).has_point(Vector2(from.x, from.z)):
			if _is_open(from):
				shortest = back + ahead
				best = {"from": from, "yaw": yaw, "length": back + ahead + 3.0}
	return best


func _to_dry_land(from: Vector3, along: Vector3) -> float:
	for step: int in 80:
		var at: Vector3 = from + along * step * 0.25
		if world.get_water_depth(at.x, at.z) <= 0.0:
			return step * 0.25
	return INF


func _is_open(from: Vector3) -> bool:
	var sphere := SphereShape3D.new()
	sphere.radius = 0.4
	var query := PhysicsShapeQueryParameters3D.new()
	query.shape = sphere
	query.collision_mask = Player.LAYER_WORLD
	query.exclude = [player.get_rid()]
	query.transform.origin = Vector3(from.x, world.get_ground_height(from.x, from.z) + 1.2, from.z)
	return world.get_world_3d().direct_space_state.intersect_shape(query, 1).is_empty()


## One try. Returns x: 1 if the player got to the other bank, y: the deepest water over the ground below
## him, z: ticks without moving.
func _try(way: Dictionary, turn: float, mode: String) -> Vector3:
	var from: Vector3 = way.from
	var yaw: float = way.yaw
	var along := Vector3(sin(yaw), 0.0, cos(yaw))
	await place(from.x, from.z, yaw + turn)
	forward()
	intent.sprint = true
	var result := Vector3.ZERO
	var jumped: bool = false
	var used_crossing: bool = false
	for i: int in 360:
		var at: Vector3 = player.global_position
		var next: Vector3 = at + Vector3(player.velocity.x, 0.0, player.velocity.z) * 0.15
		var by_water: bool = world.get_water_depth(next.x, next.z) > 0.1
		if (mode == "hopping" and i % 12 == 0) or (mode == "one jump" and by_water and not jumped):
			jump(true)
			jumped = true
		await ticks(1)
		used_crossing = used_crossing or _is_at_crossing(at)
		var depth: float = world.get_water_depth(at.x, at.z)
		# From the deck of a bridge he may jump over anything.
		if not _is_at_crossing(at):
			result.y = maxf(result.y, depth)
		var way_so_far: Vector3 = player.global_position - from
		var gone: float = way_so_far.dot(along)
		# Far to the side he may just have followed the same bank round a bend.
		if absf(way_so_far.dot(along.cross(Vector3.UP))) > 8.0:
			continue
		if gone > (way.length as float) - 0.5 and player.get_water_depth() == 0.0 and player.is_grounded():
			result.x = 0.0 if used_crossing else 1.0
	return result


func _cross(crossing: Vector3, way: Dictionary) -> void:
	for back: bool in [false, true] as Array[bool]:
		var from: Vector3 = way.to if back else way.from
		var goal: Vector3 = way.from if back else way.to
		await place(from.x, from.z, 0.0)
		var time: float = 0.0
		var slowest: float = INF
		var deepest: float = 0.0
		while time < 30.0 and Vector2(goal.x - player.global_position.x, goal.z - player.global_position.z).length() > 1.0:
			rig.set_view(atan2(goal.x - player.global_position.x, goal.z - player.global_position.z), 0.2, 4.2)
			forward()
			await ticks(1)
			time += DT
			deepest = maxf(deepest, player.get_water_depth())
			if time > 0.5:
				slowest = minf(slowest, flat_speed())
		check(time < 30.0, "crosses at %s, %s" % [crossing, "back" if back else "there"])
		print("crossing at %s: from %s to %s, %.1f m in %.1f s, slowest %.2f m/s, %.2f m deep" % [
			crossing, from, goal, from.distance_to(goal), time, slowest, deepest
		])
