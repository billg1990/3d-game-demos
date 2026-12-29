extends TestCase
## The real forest kit in assets/forest/ against its own schema (shared/forest-kit/map.schema.md) and
## against the built level. Passes with a note when there is no kit yet.
## args: --forest-root=res://assets/forest/

var _level: ForestLevel
var _map: ForestMap
var _missing: PackedStringArray = []


func _ready() -> void:
	if not FileAccess.file_exists("res://assets/forest/map.json"):
		done("NOTE: no kit in assets/forest/, nothing was tested")
		return
	_level = DevTools.main().get_node("World") as ForestLevel
	_map = _level.map
	await DevTools.wait_physics_frames(3)
	check(_map.root == "res://assets/forest/", "the kit is the one in use")
	if _map.root == "res://assets/forest/":
		_terrain()
		_gameplay()
		_instances()
		_models()
		_plant_kinds()
		_textures()
	done("%d trees, %d triangles built, missing files: %s" % [
		_level.get_stats().trees, _level.get_stats().triangles_built, "none" if _missing.is_empty() else ", ".join(_missing)])


func _hit(from: Vector3, to: Vector3) -> Dictionary:
	return _level.get_world_3d().direct_space_state.intersect_ray(PhysicsRayQueryParameters3D.create(from, to, 1))


func _terrain() -> void:
	var random := RandomNumberGenerator.new()
	random.seed = 3
	var half: float = _map.size_m * 0.5 - 1.0
	var worst: float = 0.0
	var far_off: int = 0
	var on_ground: int = 0
	for k: int in 600:
		var x: float = random.randf_range(-half, half)
		var z: float = random.randf_range(-half, half)
		var hit: Dictionary = _hit(Vector3(x, 80.0, z), Vector3(x, -40.0, z))
		if not hit.is_empty() and (hit.collider as Node).name == &"Terrain":
			on_ground += 1
			var error: float = absf((hit.position as Vector3).y - _map.height_at(x, z))
			worst = maxf(worst, error)
			far_off += int(error > 0.03)
	# On the steepest cells two flat triangles and a bilinear surface differ by more than 3 cm.
	check(on_ground > 450 and far_off < on_ground / 50 and worst < 0.2,
			"%d of 600 rays reach the ground, %d are more than 3 cm off, worst %f m" % [on_ground, far_off, worst])

	# Water only in the river: every wet grid point lies in the corridor of the centreline.
	var points: Array = (_map.water.get("river", {}) as Dictionary).get("points", [])
	var outside: int = 0
	for j: int in range(0, _map.samples, 4):
		for i: int in range(0, _map.samples, 4):
			if _map.heights[j * _map.samples + i] < _map.water_level:
				var at := Vector2(i, j) * _map.cell - Vector2.ONE * _map.size_m * 0.5
				if _river_distance(at, points) > 3.0:
					outside += 1
	check(outside == 0, "%d wet grid points are more than 3 m outside the river" % outside)


## Distance from the river's banks, 0 inside.
func _river_distance(at: Vector2, points: Array) -> float:
	var best: float = INF
	for k: int in points.size() - 1:
		var a := Vector2(points[k][0], points[k][1])
		var b := Vector2(points[k + 1][0], points[k + 1][1])
		var width: float = maxf(points[k][2], points[k + 1][2])
		best = minf(best, at.distance_to(Geometry2D.get_closest_point_to_segment(at, a, b)) - width)
	return maxf(best, 0.0)


func _gameplay() -> void:
	var spawn: Vector3 = _map.spawn.origin
	check(_map.playable.has_point(Vector2(spawn.x, spawn.z)), "spawn lies in the playable area")
	check_near(spawn.y, _map.height_at(spawn.x, spawn.z), 0.02, "spawn height")
	check(_map.water_depth_at(spawn.x, spawn.z) == 0.0, "the spawn point is dry")
	check(_hit(spawn + Vector3(0.0, 0.3, 0.0), spawn + Vector3(0.0, 2.2, 0.0)).is_empty(), "nothing stands on the spawn point")
	check(_map.targets.size() > 0, "the map offers places for things to hit")
	for target: Dictionary in _map.targets:
		var foot: Vector3 = target.position
		check_near(foot.y, _map.height_at(foot.x, foot.z), 0.1, "target %s is on the ground" % foot)
		check(_map.playable.has_point(Vector2(foot.x, foot.z)) and _map.water_depth_at(foot.x, foot.z) == 0.0, "target %s can be reached" % foot)
		check(_hit(foot + Vector3(0.0, 0.3, 0.0), foot + Vector3(0.0, 1.9, 0.0)).is_empty(), "nothing solid stands at target %s" % foot)
	check(_map.views.size() > 0 and _map.landmarks.size() > 0, "views and landmarks")
	for landmark: Dictionary in _map.landmarks:
		var at: Vector3 = landmark.position
		if landmark.type == "bridge":
			var deck: Dictionary = _hit(at + Vector3(0.0, 3.0, 0.0), at - Vector3(0.0, 3.0, 0.0))
			check(not deck.is_empty() and absf((deck.position as Vector3).y - at.y) < 0.05, "the bridge deck is solid at %s: %s" % [at, deck.get("position")])
			check(_map.water_depth_at(at.x, at.z) > 0.0, "there is water under the bridge")
		elif landmark.type == "ford":
			check(_map.water_depth_at(at.x, at.z) <= 0.26, "the ford is %f m deep" % _map.water_depth_at(at.x, at.z))
			check_between(_map.max_wade_depth, 0.26, 1.0, "a player can wade the ford")
		else:
			check_near(at.y, _map.height_at(at.x, at.z), 0.05, "landmark %s is on the ground" % landmark.name)


func _instances() -> void:
	var half: float = _map.size_m * 0.5
	for id: String in _map.instances:
		var category: String = (_map.models[id] as Dictionary).category
		var worst: float = 0.0
		var outside: int = 0
		for transform: Transform3D in _map.instance_transforms(id):
			var at: Vector3 = transform.origin
			if category != "prop":
				worst = maxf(worst, absf(at.y - _map.height_at(at.x, at.z)))
			if absf(at.x) > half or absf(at.z) > half:
				outside += 1
		check(worst < 0.02, "%s: y differs from the ground by up to %f m" % [id, worst])
		check(outside == 0, "%s: %d instances outside the world" % [id, outside])


## The model files that are there: nodes, triangle counts, extra vertex data and materials.
func _models() -> void:
	for id: String in _map.models:
		var model: Dictionary = _map.models[id]
		var packed: PackedScene = KitFiles.scene(_map, model.file)
		if packed == null:
			if not _missing.has(model.file):
				_missing.append(model.file)
			continue
		var root: Node = packed.instantiate()
		check((model.lods as Array).size() == (model.lod_distances_m as Array).size() + 1, "%s: number of LOD distances" % id)
		for lod: Dictionary in model.lods:
			var node := (root if root.name == lod.node else root.find_child(lod.node, true, false)) as MeshInstance3D
			check(node != null, "%s has a node %s" % [model.file, lod.node])
			if node != null:
				_mesh(id, model, lod, node)
		root.free()


func _mesh(id: String, model: Dictionary, lod: Dictionary, node: MeshInstance3D) -> void:
	check(node.transform.is_equal_approx(Transform3D.IDENTITY), "%s: node %s has a transform of its own" % [id, lod.node])
	var triangles: int = 0
	for k: int in node.mesh.get_surface_count():
		var arrays: Array = node.mesh.surface_get_arrays(k)
		triangles += (arrays[Mesh.ARRAY_INDEX] as PackedInt32Array).size() / 3
		var surface: String = "%s surface %d" % [lod.node, k]
		if model.wind != "none":
			check(arrays[Mesh.ARRAY_TEX_UV2] != null, surface + " has wind weights")
			if arrays[Mesh.ARRAY_TEX_UV2] != null:
				_weights(surface, arrays)
	check_near(triangles, lod.triangles, 0.0, "%s: triangles of %s" % [id, lod.node])
	var height: float = node.mesh.get_aabb().end.y
	check_between(height / float((model.bounds as Dictionary).height_m), 0.8, 1.2, "%s: height %f m against its bounds" % [id, height])


## Bend is 0 to 1, small at the foot and large at the top: catches a flipped or swapped channel.
func _weights(surface: String, arrays: Array) -> void:
	var low: float = 0.0
	var high: float = 0.0
	var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var weights: PackedVector2Array = arrays[Mesh.ARRAY_TEX_UV2]
	var top: float = 0.0
	for vertex: Vector3 in vertices:
		top = maxf(top, vertex.y)
	for k: int in vertices.size():
		if weights[k].x < -0.001 or weights[k].x > 1.001 or weights[k].y < -0.001 or weights[k].y > 1.001:
			check(false, "%s: wind weight %s outside 0..1" % [surface, weights[k]])
			return
		if vertices[k].y < top * 0.08:
			low = maxf(low, weights[k].x)
		if vertices[k].y > top * 0.8:
			high = maxf(high, weights[k].x)
	check(low < 0.25 and high > low, "%s: bend is %f at the foot and %f at the top" % [surface, low, high])


## Every plant shrinks away at its own model's distance, although all of them share one material, and grass
## is as matt as the ground it grows from (a glossier meadow glitters against the sun).
func _plant_kinds() -> void:
	_level.set_quality(1)
	var preset: Dictionary = RenderQuality.PRESETS[1]
	var ground: float = ((_map.terrain.layers as Dictionary)[_map.terrain.base_layer] as Dictionary).roughness
	for id: String in _map.instances:
		var model: Dictionary = _map.models[id]
		if model.wind == "none":
			continue
		var kinds: Array[Dictionary] = _level.plants.kinds.of_model(id)
		check(not kinds.is_empty(), "%s is drawn" % id)
		for kind: Dictionary in kinds:
			var cull: float = model.cull_distance_m if model.cull_distance_m != null else 0.0
			check_near(FoliageKinds.fade_out(kind, preset), cull * float(preset.cover_reach), 0.001, "%s: fade distance" % id)
			if model.category == PlantBatches.COVER:
				check_near((kind.source as BaseMaterial3D).roughness, ground, 0.051, "%s: roughness against the ground's" % id)


func _textures() -> void:
	var paths: Array = [_map.terrain.get("splat_file", ""), _map.terrain.get("tint_file", ""),
			(_map.environment.get("sky", {}) as Dictionary).get("texture", ""),
			(_map.water.get("appearance", {}) as Dictionary).get("normal_map", "")]
	for layer: Dictionary in (_map.terrain.layers as Dictionary).values():
		paths.append_array([layer.get("albedo", ""), layer.get("normal", "")])
	for path: String in paths:
		if not path.is_empty() and KitFiles.texture(_map, path) == null:
			_missing.append(path)
