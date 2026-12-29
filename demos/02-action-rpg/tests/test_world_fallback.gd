extends TestCase
## Without a forest kit the game starts on a flat lawn, silently, and GameWorld still answers sensibly.
## args: --forest-root=res://none/


func _ready() -> void:
	var level := DevTools.main().get_node("World") as ForestLevel
	await DevTools.wait_physics_frames(3)
	check(level.map.root.is_empty(), "the built-in map is used")
	check(level.get_spawn_transform().origin == Vector3.ZERO, "spawn point")
	check(level.get_bounds().has_area(), "bounds")
	check(level.get_ground_height(3.0, 4.0) == 0.0 and level.get_ground_normal(3.0, 4.0) == Vector3.UP, "flat ground")
	check(level.get_water_depth(0.0, 0.0) == 0.0 and level.water == null, "no water")
	check(level.get_views().size() == 1 and level.get_landmarks().size() == 1, "one view, one landmark")
	var query := PhysicsRayQueryParameters3D.create(Vector3(5.0, 5.0, -7.0), Vector3(5.0, -5.0, -7.0), 1)
	var hit: Dictionary = level.get_world_3d().direct_space_state.intersect_ray(query)
	check(not hit.is_empty() and absf((hit.position as Vector3).y) < 0.001, "the lawn is solid")
	for index: int in GameWorld.QUALITY_NAMES.size():
		level.set_quality(index)
		check(level.get_stats().kit == "built-in", "stats")
	level.set_actor_position(Vector3.ZERO)
	level.apply_slash(Vector3.ZERO, Vector3.RIGHT, 1.0)
	level.apply_splash(Vector3.ZERO, 1.0)
	await DevTools.wait_frames(2)
	done()
