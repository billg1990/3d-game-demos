extends TestCase
## The built level (test kit) inside the running game: what is solid is where the map says, and the
## GameWorld functions answer correctly. Known coordinates: tests/fixtures/forest/README.md.
## args: --forest-root=res://tests/fixtures/forest/

var _level: ForestLevel


func _ready() -> void:
	_level = DevTools.main().get_node("World") as ForestLevel
	# Physics knows about new shapes only after its first step.
	await DevTools.wait_physics_frames(3)
	_ground()
	_drawn_ground()
	_solids()
	_answers()
	await _presets()
	await _reactions()
	done("%d batches" % _level.plants.batch_count)


## First thing on layer 1 between two points: {} or the ray result.
func _hit(from: Vector3, to: Vector3) -> Dictionary:
	return _level.get_world_3d().direct_space_state.intersect_ray(PhysicsRayQueryParameters3D.create(from, to, 1))


func _ground() -> void:
	var random := RandomNumberGenerator.new()
	random.seed = 7
	var worst: float = 0.0
	var on_ground: int = 0
	for k: int in 400:
		var x: float = random.randf_range(-49.0, 49.0)
		var z: float = random.randf_range(-49.0, 49.0)
		var hit: Dictionary = _hit(Vector3(x, 60.0, z), Vector3(x, -20.0, z))
		if hit.is_empty():
			check(false, "no ground at %f, %f" % [x, z])
		elif (hit.collider as Node).name == &"Terrain":
			worst = maxf(worst, absf((hit.position as Vector3).y - _level.get_ground_height(x, z)))
			on_ground += 1
	check(on_ground > 350, "%d of 400 rays reach the ground" % on_ground)
	check(worst < 0.03, "the solid ground is where get_ground_height says (worst %f m)" % worst)


## The drawn ground is the solid ground, triangle by triangle: a cell split along the other diagonal
## would leave feet in the air on steep places.
func _drawn_ground() -> void:
	var random := RandomNumberGenerator.new()
	random.seed = 9
	var worst: float = 0.0
	var checked: int = 0
	for chunk: Node in _level.get_node("Terrain").get_children():
		if not chunk is MeshInstance3D:
			continue
		var arrays: Array = (chunk as MeshInstance3D).mesh.surface_get_arrays(0)
		var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
		var indices: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
		for k: int in 40:
			var first: int = random.randi_range(0, indices.size() / 3 - 1) * 3
			var centre: Vector3 = (vertices[indices[first]] + vertices[indices[first + 1]] + vertices[indices[first + 2]]) / 3.0
			var hit: Dictionary = _hit(centre + Vector3(0.0, 0.5, 0.0), centre - Vector3(0.0, 0.5, 0.0))
			if not hit.is_empty() and (hit.collider as Node).name == &"Terrain":
				worst = maxf(worst, absf((hit.position as Vector3).y - centre.y))
				checked += 1
	check(checked > 500 and worst < 0.002, "the drawn ground is the solid ground (%d triangles, worst %f m)" % [checked, worst])


func _solids() -> void:
	# Trunks as cylinders: radius 0.25 x scale. The second tree is scaled by 1.25.
	for tree: Array in [[Vector2(12.0, 14.0), 0.25], [Vector2(-12.0, 14.0), 0.3125], [Vector2(14.0, 26.0), 0.3]]:
		var at: Vector2 = tree[0]
		var y: float = _level.get_ground_height(at.x, at.y) + 1.5
		var hit: Dictionary = _hit(Vector3(at.x - 3.0, y, at.y), Vector3(at.x + 3.0, y, at.y))
		check(not hit.is_empty(), "a trunk stands at %s" % at)
		if not hit.is_empty():
			check_near(at.x - (hit.position as Vector3).x, tree[1], 0.02, "trunk radius at %s" % at)
	# Top of the scaled trunk's shape: 4 m x 1.25.
	var ground: float = _level.get_ground_height(-12.0, 14.0)
	var top: Dictionary = _hit(Vector3(-12.0, ground + 20.0, 14.0), Vector3(-12.0, ground - 1.0, 14.0))
	check_near((top.get("position", Vector3.ZERO) as Vector3).y - ground, 5.0, 0.03, "height of the scaled trunk")

	var deck: Dictionary = _hit(Vector3(0.0, 5.0, -10.0), Vector3(0.0, -5.0, -10.0))
	check_near((deck.get("position", Vector3.ZERO) as Vector3).y, 0.4, 0.005, "bridge deck height")
	var end: Dictionary = _hit(Vector3(0.5, 5.0, -15.8), Vector3(0.5, -5.0, -15.8))
	check_near((end.get("position", Vector3.ZERO) as Vector3).y, 0.4, 0.005, "the deck reaches z = -15.8")
	for side: float in [-1.0, 1.0]:
		var rail: Dictionary = _hit(Vector3(0.0, 1.0, -10.0), Vector3(side * 3.0, 1.0, -10.0))
		check_near(absf((rail.get("position", Vector3.ZERO) as Vector3).x), 1.04, 0.005, "bridge rail on side %d" % int(side))
	check(_hit(Vector3(0.0, 1.0, -17.5), Vector3(0.0, 1.0, -2.5)).is_empty(), "one can walk across the bridge between the rails")
	# The log is turned by 90 degrees: 4 m along x, 0.6 m along z.
	check(not _hit(Vector3(17.8, 5.0, 4.0), Vector3(17.8, 0.5, 4.0)).is_empty(), "the log is solid along x")
	var beside: Dictionary = _hit(Vector3(16.0, 5.0, 5.5), Vector3(16.0, -5.0, 5.5))
	check((beside.get("collider") as Node).name == &"Terrain", "the log is not solid along z")


func _answers() -> void:
	check(_level.get_bounds() == Rect2(-40.0, -40.0, 80.0, 80.0), "bounds")
	var spawn: Transform3D = _level.get_spawn_transform()
	check_near(spawn.origin.y, _level.get_ground_height(spawn.origin.x, spawn.origin.z), 0.01, "the spawn point is on the ground")
	var yaw: float = spawn.basis.get_euler().y
	check(Vector3(sin(yaw), 0.0, cos(yaw)).distance_to(Vector3.FORWARD) < 0.001, "spawn yaw follows our convention (faces north)")
	check_near(_level.get_water_level(), -0.6, 0.0001, "water level")
	check_near(_level.get_water_depth(0.0, -10.0), 1.2, 0.01, "deep water")
	check_near(_level.get_water_depth(25.0, -10.0), 0.2, 0.01, "ford")
	check(_level.get_water_depth(0.0, 20.0) == 0.0, "dry land")
	check_near(_level.get_max_wade_depth(), 0.4, 0.0001, "wade depth")
	check(_level.get_ground_normal(0.0, 20.0).is_equal_approx(Vector3.UP), "normal of flat ground")
	check(_level.get_landmarks().size() == 3 and _level.get_landmarks()[1].position == Vector3(0.0, 0.4, -10.0), "landmarks")
	check(_level.get_views().size() == 3, "views")

	# The sun: light travels along -Z of the light's node, away from the sun.
	var towards: Vector3 = _level.sun.global_basis.z
	check(towards.distance_to(Vector3(0.42, 0.67, 0.612).normalized()) < 0.001, "sun direction %s" % towards)
	check(_level.water != null and is_equal_approx(_level.water.global_position.y, _level.get_water_level()), "the water surface is at the water level")


func _presets() -> void:
	var drawn: Array[int] = []
	for index: int in GameWorld.QUALITY_NAMES.size():
		_level.set_quality(index)
		await DevTools.wait_frames(2)
		var stats: Dictionary = _level.get_stats()
		check(stats.quality == GameWorld.QUALITY_NAMES[index], "preset name %s" % stats.quality)
		check(stats.missing_files == 1, "one model file is missing: %s" % stats.missing_files)
		check(stats.trees == 74 and stats.props == 2, "trees and props are never thinned out")
		check(stats.triangles > 0 and stats.batches == _level.plants.batch_count, "triangles and batches")
		check(_level.sun.directional_shadow_max_distance == RenderQuality.PRESETS[index].shadow_m, "shadow distance follows the preset")
		check(_level.environment.ssao_enabled == RenderQuality.PRESETS[index].ssao, "ambient occlusion follows the preset")
		drawn.append(stats.ground_cover)
	check(drawn[0] < drawn[1] and drawn[1] < drawn[2] and drawn[2] == 516, "more grass with every preset: %s" % [drawn])
	_level.set_quality(99)
	check(_level.quality == 2, "a preset index out of range is clamped")
	_level.set_quality(1)

	# A Retina window must not be computed in full at medium quality; a small one must be.
	var medium: Dictionary = RenderQuality.PRESETS[1]
	var retina: float = RenderQuality.render_scale(medium, Vector2i(3024, 1890))
	check_between(retina, 0.6, 0.75, "render scale in a Retina window")
	check(RenderQuality.render_scale(medium, Vector2i(1280, 720)) == 1.0, "a small window is drawn at full size")
	check(RenderQuality.render_scale(RenderQuality.PRESETS[0], Vector2i(7680, 4320)) == 0.5, "the scale has a lower limit")


func _reactions() -> void:
	for k: int in 5:
		_level.set_actor_position(Vector3(k * 0.1, 1.0, 20.0))
		_level.apply_slash(Vector3(0.0, 1.5, 19.0), Vector3(1.0, 0.0, 0.2), 1.6)
		_level.apply_splash(Vector3(25.0, -0.6, -10.0), 0.5)
		await DevTools.wait_frames(1)
	check(_level.world_time > 0.0, "the level's clock runs")
	# A swing straight down has no horizontal direction; it must not break anything.
	_level.apply_slash(Vector3(0.0, 1.0, 20.0), Vector3.DOWN, 1.0)
	await DevTools.wait_frames(1)
