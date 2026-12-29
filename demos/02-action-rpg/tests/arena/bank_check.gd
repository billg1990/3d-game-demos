extends PlayerCase
## A check by hand of the level's river, not part of run_checks.sh: puts the player on many spots of the
## river bed at any depth and pushes in eight directions. From every spot at least three of them must
## lead away, or the player can feel stuck there.
##   godot --headless --path . --fixed-fps 60 [res://scenes/arena.tscn] -- --run-script=res://tests/arena/bank_check.gd

const SPOTS := 60


func _ready() -> void:
	await take_over()
	var random := RandomNumberGenerator.new()
	random.seed = 3
	var bounds: Rect2 = world.get_bounds().grow(-1.0)
	var tried: int = 0
	var fewest: int = 8
	while tried < SPOTS:
		var x: float = random.randf_range(bounds.position.x, bounds.end.x)
		var z: float = random.randf_range(bounds.position.y, bounds.end.y)
		var depth: float = world.get_water_depth(x, z)
		# Mostly around the wading limit, where the rules change.
		if depth < 0.1 or (tried % 3 != 0 and absf(depth - world.get_max_wade_depth()) > 0.15):
			continue
		# Nobody gets under a bridge or an overhanging rock by himself.
		var above := Vector3(x, world.get_ground_height(x, z) + 0.05, z)
		var line := PhysicsRayQueryParameters3D.create(above, above + Vector3.UP * 2.2, Player.LAYER_WORLD)
		if not world.get_world_3d().direct_space_state.intersect_ray(line).is_empty():
			continue
		tried += 1
		var ways: int = 0
		for turn: int in 8:
			await place(x, z, turn * TAU / 8.0)
			var from: Vector3 = player.global_position
			forward()
			await seconds(1.0)
			ways += int(player.global_position.distance_to(from) > 0.5)
		fewest = mini(fewest, ways)
		check(ways >= 3, "%d of 8 ways out of (%.2f, %.2f), %.2f m deep" % [ways, x, z, depth])
	done("fewest ways out of a spot: %d of 8" % fewest)
