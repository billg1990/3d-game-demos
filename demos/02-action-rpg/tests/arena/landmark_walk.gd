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
	var way: Dictionary = {}
	var stops: Array[Dictionary] = []
	for landmark: Dictionary in world.get_landmarks():
		if landmark.type == "bridge":
			way = bridge_way(landmark.position as Vector3, 3.0)
		elif landmark.type != "wall" and landmark.type != "trunk":
			stops.append(landmark)
	stops.append({"name": "the start again", "position": world.get_spawn_transform().origin})
	for stop: Dictionary in stops:
		var goal: Vector3 = stop.position
		# To the other bank by way of the bridge.
		if not way.is_empty() and _is_beyond(goal, way) != _is_beyond(player.global_position, way):
			var over: bool = _is_beyond(goal, way)
			await _go("the bridge", way.from if over else way.to)
			await _go("its other end", way.to if over else way.from)
		await _go(stop.name as String, goal)
	check(_rescues == 0, "%d falls through the ground" % _rescues)
	done()


## On the far side of the river, told by the bridge: good enough for a river without big bends.
func _is_beyond(at: Vector3, way: Dictionary) -> bool:
	var middle: Vector3 = ((way.from as Vector3) + (way.to as Vector3)) * 0.5
	return (at - middle).dot((way.to as Vector3) - (way.from as Vector3)) > 0.0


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
