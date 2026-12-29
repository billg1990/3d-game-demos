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
	_coarse_ground()
	_merged_plants()
	_near_trees()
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
		if not chunk is MeshInstance3D or chunk.name.ends_with(TerrainBuilder.COARSE_SUFFIX):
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
	check(_level.get_targets() == _level.map.targets and _level.get_targets().size() == 2, "targets")

	# The sun: light travels along -Z of the light's node, away from the sun.
	var towards: Vector3 = _level.sun.global_basis.z
	check(towards.distance_to(Vector3(0.42, 0.67, 0.612).normalized()) < 0.001, "sun direction %s" % towards)
	check(_level.water != null and is_equal_approx(_level.water.global_position.y, _level.get_water_level()), "the water surface is at the water level")


## The coarse level of the ground: closed (no gap to a neighbour of either level), without holes or doubled
## cells, facing up, and never far from the full grid.
func _coarse_ground() -> void:
	var terrain: Node = _level.get_node("Terrain")
	var checked: int = 0
	var shading: int = 0
	for chunk: Node in terrain.get_children():
		if not chunk.name.ends_with(TerrainBuilder.COARSE_SUFFIX):
			continue
		var full: Array = (terrain.get_node(str(chunk.name).trim_suffix(TerrainBuilder.COARSE_SUFFIX)) as MeshInstance3D).mesh.surface_get_arrays(0)
		var coarse: Array = (chunk as MeshInstance3D).mesh.surface_get_arrays(0)
		shading += int((chunk as MeshInstance3D).cast_shadow != GeometryInstance3D.SHADOW_CASTING_SETTING_OFF)
		check(_border_edges(full) == _border_edges(coarse), "%s has the same border as the full level" % chunk.name)
		check_near(_area_from_above(coarse), _area_from_above(full), 0.01, "%s covers the same area" % chunk.name)
		check((coarse[Mesh.ARRAY_INDEX] as PackedInt32Array).size() * 3 < (full[Mesh.ARRAY_INDEX] as PackedInt32Array).size(), "%s is coarser" % chunk.name)
		checked += 1
	check(checked == 16, "%d chunks have a coarse level" % checked)
	check(shading > 0 and shading < checked, "only ground with sides turned away from the sun casts shadows (%d of %d)" % [shading, checked])


## Edges that belong to one triangle only, as pairs of points.
func _border_edges(arrays: Array) -> Dictionary:
	var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var indices: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
	var edges: Dictionary = {}
	for k: int in indices.size():
		var a: Vector3 = vertices[indices[k]]
		var b: Vector3 = vertices[indices[k - k % 3 + (k + 1) % 3]]
		if not edges.erase([b, a]):
			edges[[a, b]] = true
	return edges


## Sum of the triangles' areas seen from above; those that face down count against it.
func _area_from_above(arrays: Array) -> float:
	var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var indices: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
	var area: float = 0.0
	for k: int in range(0, indices.size(), 3):
		var a: Vector3 = vertices[indices[k]]
		area += (vertices[indices[k + 2]] - a).cross(vertices[indices[k + 1]] - a).y * 0.5
	return area


## Every plant of the map is in a merged mesh once, at its place, and the cells lose nothing.
func _merged_plants() -> void:
	var expected: Dictionary = {}
	for id: String in _level.map.instances:
		for kind: Dictionary in _level.plants.kinds.of_model(id):
			for place: Transform3D in _level.map.instance_transforms(id):
				var key: Vector3i = Vector3i(place.origin * 100.0)
				expected[key] = int(expected.get(key, 0)) + 1
	var found: Dictionary = {}
	var stray: float = 0.0
	var casters: Dictionary = {true: 0, false: 0}
	for batch: Dictionary in _level.plants._batches:
		var node: MeshInstance3D = batch.node
		if node.mesh.surface_get_material(0) != _level.plants.kinds.material:
			continue
		casters[node.cast_shadow == GeometryInstance3D.SHADOW_CASTING_SETTING_ON] += 1
		check(batch.category != PlantBatches.COVER or node.cast_shadow == GeometryInstance3D.SHADOW_CASTING_SETTING_OFF,
				"ground cover casts no shadow")
		var arrays: Array = node.mesh.surface_get_arrays(0)
		var marks: PackedFloat32Array = arrays[Mesh.ARRAY_CUSTOM0]
		var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
		var last := Vector4.INF
		for k: int in vertices.size():
			var mark := Vector4(marks[k * 4], marks[k * 4 + 1], marks[k * 4 + 2], marks[k * 4 + 3])
			var origin := Vector3(mark.x, mark.y, mark.z)
			stray = maxf(stray, Vector2(vertices[k].x - origin.x, vertices[k].z - origin.z).length())
			if mark != last:
				last = mark
				found[Vector3i(origin * 100.0)] = int(found.get(Vector3i(origin * 100.0), 0)) + 1
			if not node.custom_aabb.has_point(vertices[k]):
				check(false, "%s: vertex %s lies outside the box used for culling" % [node.name, vertices[k]])
				return
	check(found.size() > 500 and found == expected, "all plants are in the merged meshes once (%d places, expected %d)" % [found.size(), expected.size()])
	_far_trees()
	check(stray < 6.0, "every vertex is near the foot of its plant (worst %f m)" % stray)
	check(casters[true] > 0 and casters[false] > 0, "some merged plants cast shadows, some do not")


## The far level is simpler, and takes over beyond the shadows, which the middle level casts.
func _far_trees() -> void:
	var triangles: Dictionary = {}
	for batch: Dictionary in _level.plants._batches:
		if batch.category == "tree":
			triangles[batch.level] = int(triangles.get(batch.level, 0)) + (batch.node as MeshInstance3D).mesh.surface_get_array_index_len(0) / 3
			check((batch.node as MeshInstance3D).cast_shadow == GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
					or batch.level != FoliageKinds.Level.FAR, "far trees cast no shadow")
	check(triangles[FoliageKinds.Level.FAR] < triangles[FoliageKinds.Level.MIDDLE], "far trees are simpler: %s" % triangles)
	for preset: Dictionary in RenderQuality.PRESETS:
		check(preset.far_trees_m >= preset.shadow_m, "no tree within the shadows' reach is of the level without shadow")
	# A card of four triangles in a cross becomes two, the second of two cards is kept, larger.
	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	var vertices := PackedVector3Array()
	var uvs := PackedVector2Array()
	var indices := PackedInt32Array()
	for card: int in 2:
		for corner: Vector2 in [Vector2(-1, -1), Vector2(1, -1), Vector2(1, 1), Vector2(-1, 1), Vector2.ZERO]:
			vertices.append(Vector3(corner.x + card * 5.0, corner.y, 0.0))
			uvs.append(corner * 0.5 + Vector2(0.5, 0.5))
		for k: int in 4:
			indices.append_array([card * 5 + k, card * 5 + (k + 1) % 4, card * 5 + 4])
	arrays[Mesh.ARRAY_VERTEX] = vertices
	arrays[Mesh.ARRAY_NORMAL] = vertices
	arrays[Mesh.ARRAY_TEX_UV] = uvs
	arrays[Mesh.ARRAY_INDEX] = indices
	var far: Array = FarTree.simplify(arrays)
	check((far[Mesh.ARRAY_INDEX] as PackedInt32Array).size() == 6 and (far[Mesh.ARRAY_VERTEX] as PackedVector3Array).size() == 4, "one flat card is left")
	var card_box := AABB(far[Mesh.ARRAY_VERTEX][0], Vector3.ZERO)
	for vertex: Vector3 in far[Mesh.ARRAY_VERTEX]:
		card_box = card_box.expand(vertex)
	check_near(card_box.size.x, 2.0 * FarTree.ENLARGE, 0.001, "it is enlarged")
	check_near(card_box.get_center().x, 5.0, 0.001, "around its middle")
	check(FarTree._facing(far[Mesh.ARRAY_INDEX], far[Mesh.ARRAY_VERTEX]).z > 0.0, "it faces the way it did")


## The trees in detail: all within reach and in the picture are there, from many places, and few others.
func _near_trees() -> void:
	var trees: NearTrees = _level.plants.near_trees
	var id := "tree_fixture"
	var reach: float = (_level.map.models[id].lod_distances_m as Array)[0]
	check(trees.get_child_count() == 1, "one batch for the one model with two levels")
	trees.apply_preset({"lod_reach": 1.0})
	var random := RandomNumberGenerator.new()
	random.seed = 5
	var camera := Camera3D.new()
	camera.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	add_child(camera)
	var missing: int = 0
	var needed: int = 0
	var shown: int = 0
	for k: int in 200:
		var from := Vector3(random.randf_range(-45.0, 45.0), random.randf_range(1.0, 8.0), random.randf_range(-45.0, 45.0))
		camera.look_at_from_position(from, from + Vector3(random.randf_range(-1.0, 1.0), random.randf_range(-0.4, 0.4), 1.0 if k % 2 else -1.0))
		trees.show_around(from, camera.get_frustum())
		shown += trees.shown_count()
		var rows: Array = trees._models[0].rows
		var drawn: Dictionary = {}
		for index: int in trees._models[0].drawn:
			drawn[index] = true
		var places: Array[Transform3D] = _level.map.instance_transforms(id)
		for index: int in places.size():
			var foot: Vector3 = places[index].origin
			if foot.distance_to(from) < reach and (camera.is_position_in_frustum(foot + Vector3.UP) or camera.is_position_in_frustum(foot + Vector3.UP * 4.0)):
				needed += 1
				missing += int(not drawn.has(index))
		check(rows.size() == places.size(), "a row for every tree")
	check(needed > 100 and missing == 0, "%d of %d trees near the camera are missing" % [missing, needed])
	check(shown < needed * 3, "%d trees drawn for %d in the picture" % [shown, needed])
	camera.free()
	_level.set_quality(_level.quality)


## At every distance exactly one level of a chunk is drawn, also when it was never drawn before: the
## engine applies a margin on the far side only to what is already visible, and two levels that
## both wait for the other left holes in the ground.
func _check_ground_ranges(change_m: float) -> void:
	var fits: bool = true
	for node: Node in _level.get_node("Terrain").get_children():
		var chunk := node as MeshInstance3D
		if chunk == null:
			continue
		var is_coarse: bool = chunk.name.ends_with(TerrainBuilder.COARSE_SUFFIX)
		fits = fits and chunk.visibility_range_begin == (change_m if is_coarse else 0.0)
		fits = fits and chunk.visibility_range_end == (0.0 if is_coarse else change_m)
		fits = fits and chunk.visibility_range_begin_margin == 0.0 and chunk.visibility_range_end_margin == 0.0
	check(fits, "one level of the ground ends where the other begins, at %.0f m" % change_m)


func _presets() -> void:
	var drawn: Array[int] = []
	for index: int in GameWorld.QUALITY_NAMES.size():
		_level.set_quality(index)
		await DevTools.wait_frames(2)
		var stats: Dictionary = _level.get_stats()
		check(stats.quality == GameWorld.QUALITY_NAMES[index], "preset name %s" % stats.quality)
		check(stats.missing_files == 1, "one model file is missing: %s" % stats.missing_files)
		check(stats.trees == 74 and stats.props == 2, "trees and props are never thinned out")
		check(stats.triangles_built > 0 and stats.batches == _level.plants.batch_count, "triangles and batches")
		check(stats.draw_calls == 0 and stats.triangles_drawn == 0, "nothing is counted as drawn in a headless run")
		check(_level.sun.directional_shadow_max_distance == RenderQuality.PRESETS[index].shadow_m, "shadow distance follows the preset")
		check(_level.environment.ssao_enabled == RenderQuality.PRESETS[index].ssao, "ambient occlusion follows the preset")
		drawn.append(stats.ground_cover)
		_check_ground_ranges(RenderQuality.PRESETS[index].ground_lod_m)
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
