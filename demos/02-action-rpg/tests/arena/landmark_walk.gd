extends PlayerCase
## A check by hand, not part of run_checks.sh: runs from the start to every landmark of the level and back
## to the start, looking for its way a few metres ahead as a player would, and reports where it got stuck.
##   godot --headless --path . --fixed-fps 60 [res://scenes/arena.tscn] -- --run-script=res://tests/arena/landmark_walk.gd

## How far (metres) the way ahead is checked, and how long one stage may take (seconds).
const SIGHT := 4.0
const STAGE_TIME := 90.0

var _rescues: int = 0


func _ready() -> void:
	await take_over()
	player.teleported.connect(func() -> void: _rescues += 1)
	var bridge := Vector3.INF
	var stops: Array[Dictionary] = []
	for landmark: Dictionary in world.get_landmarks():
		if landmark.type == "bridge":
			bridge = landmark.position
		if landmark.type != "wall" and landmark.type != "trunk":
			stops.append(landmark)
	stops.append({"name": "start again", "position": world.get_spawn_transform().origin})
	var side: float = _river_side(world.get_spawn_transform().origin)
	for stop: Dictionary in stops:
		var goal: Vector3 = stop.position
		# To the other side of the river by way of the bridge.
		if bridge != Vector3.INF and stop.name != "bridge" and _river_side(goal) != side:
			var along: Vector3 = _bridge_direction(bridge) * side
			await _go("the bridge", bridge - along * 6.0)
			await _go("over the bridge", bridge + along * 6.0)
			side = -side
		await _go(stop.name as String, goal)
	check(_rescues == 0, "%d falls through the ground" % _rescues)
	done()


## 1 north of the river and -1 south of it, told by the bridge: good enough for a river from west to east.
func _river_side(at: Vector3) -> float:
	for landmark: Dictionary in world.get_landmarks():
		if landmark.type == "bridge":
			var along: Vector3 = _bridge_direction(landmark.position as Vector3)
			return 1.0 if (at - (landmark.position as Vector3)).dot(along) < 0.0 else -1.0
	return 1.0


## Unit vector over the bridge, towards the south: the way on which dry land is nearest on both sides.
func _bridge_direction(bridge: Vector3) -> Vector3:
	var best := Vector3.BACK
	var shortest: float = INF
	for i: int in 24:
		var along := Vector3(sin(i * PI / 24.0 - PI / 2.0), 0.0, cos(i * PI / 24.0 - PI / 2.0))
		var length: float = 0.0
		for direction: float in [-1.0, 1.0] as Array[float]:
			for step: int in 60:
				var at: Vector3 = bridge + along * direction * step * 0.25
				if world.get_water_depth(at.x, at.z) <= 0.0:
					break
				length += 0.25
		if length < shortest:
			shortest = length
			best = along
	return best


func _go(name_of: String, goal: Vector3) -> void:
	var from: Vector3 = player.global_position
	var time: float = 0.0
	var still: int = 0
	var turn: float = 0.0
	forward()
	while _flat_distance(goal) > 1.0 and time < STAGE_TIME:
		if roundi(time / DT) % 10 == 0:
			turn = _best_turn(goal, turn)
		rig.set_view(atan2(goal.x - player.global_position.x, goal.z - player.global_position.z) + turn, 0.2, 4.2)
		var before: Vector3 = player.global_position
		await ticks(1)
		time += DT
		still = still + 1 if player.global_position.distance_to(before) < 0.005 else 0
		if still == 120:
			print("2 s without moving at %s on the way to %s" % [player.global_position, name_of])
	check(time < STAGE_TIME, "reaches %s; stands at %s" % [name_of, player.global_position])
	print("%s: %.0f m in %.0f s" % [name_of, from.distance_to(goal), time])


func _flat_distance(goal: Vector3) -> float:
	return Vector2(goal.x - player.global_position.x, goal.z - player.global_position.z).length()


## The smallest turn away from the straight line with a free way, preferring the side taken so far.
func _best_turn(goal: Vector3, now: float) -> float:
	var straight: float = atan2(goal.x - player.global_position.x, goal.z - player.global_position.z)
	var side: float = -1.0 if now < 0.0 else 1.0
	var sight: float = minf(SIGHT, _flat_distance(goal))
	for step: int in 9:
		for direction: float in [side, -side] as Array[float]:
			if _is_free(straight + step * direction * 0.3, sight):
				return step * direction * 0.3
	return now


func _is_free(yaw: float, length: float) -> bool:
	var along := Vector3(sin(yaw), 0.0, cos(yaw))
	var space: PhysicsDirectSpaceState3D = world.get_world_3d().direct_space_state
	var from: Vector3 = player.global_position + Vector3.UP * 0.9
	for side: float in [-0.35, 0.0, 0.35] as Array[float]:
		var beside: Vector3 = along.cross(Vector3.UP) * side
		var to: Vector3 = from + along * length
		to.y = maxf(to.y, world.get_ground_height(to.x, to.z) + 0.9)
		var line := PhysicsRayQueryParameters3D.create(from + beside, to + beside, 1, [player.get_rid()])
		if not space.intersect_ray(line).is_empty():
			return false
	for step: int in 4:
		var at: Vector3 = player.global_position + along * length * (step + 1) / 4.0
		if world.get_water_depth(at.x, at.z) > world.get_max_wade_depth():
			# A bridge carries over it.
			var down := PhysicsRayQueryParameters3D.create(
				at + Vector3.UP * 1.5, Vector3(at.x, world.get_water_level(), at.z), 1, [player.get_rid()]
			)
			if space.intersect_ray(down).is_empty():
				return false
	return true
