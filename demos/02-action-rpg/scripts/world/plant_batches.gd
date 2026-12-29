class_name PlantBatches
extends Node3D
## Everything the map places on the ground (trees, rocks, bushes, grass, props): drawn as one
## MultiMesh per model, level of detail and map cell, and solid where the map says so.
##
## Visibility ranges measure from the camera to the centre of a batch's bounding box (engine source,
## RendererSceneCull::_visibility_range_check), so all levels of one cell get the same box: then one
## level disappears exactly where the next one appears.

## Ground cover is batched in cells of this share of the map's chunk size: it disappears at a short
## distance, and a large cell would draw far more of it than can be seen.
const COVER_CELL_SHARE := 0.5
## Metres the camera must move back before a level of detail switches back.
const LOD_HYSTERESIS_M := 1.5
const COVER := "groundcover"

var batch_count: int = 0
## Instances by category.
var counts: Dictionary = {}
var missing_files: PackedStringArray = []

var _map: ForestMap
## One entry per batch: node, category, range from the map (begin, end, cull), box centre and radius, triangles.
var _batches: Array[Dictionary] = []


func build(map: ForestMap) -> void:
	_map = map
	# Nothing here moves; physics interpolation would only cost time.
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	var library := ModelLibrary.new(map)
	var ids: Array = map.instances.keys()
	for id: String in ids:
		var category: String = (map.models[id] as Dictionary).get("category", "")
		counts[category] = int(counts.get(category, 0)) + map.instance_count(id)
		_build_model(id, library)
	missing_files = library.missing_files
	library.release()
	_build_colliders()


## Applies a preset's plant density and distances (see RenderQuality.PRESETS).
func apply_preset(preset: Dictionary) -> void:
	for batch: Dictionary in _batches:
		var node: MultiMeshInstance3D = batch.node
		if batch.category == COVER:
			node.multimesh.visible_instance_count = ceili(node.multimesh.instance_count * float(preset.cover_share))
			_set_cover_reach(node, float(batch.cull) * float(preset.cover_reach), batch.radius)
		else:
			node.visibility_range_begin = float(batch.begin) * float(preset.lod_reach)
			node.visibility_range_end = float(batch.end) * float(preset.lod_reach)


func _set_cover_reach(node: MultiMeshInstance3D, cull: float, cell_radius: float) -> void:
	# The shader shrinks single plants to nothing at `cull`; the cell may go once all of them have.
	node.visibility_range_end = cull + cell_radius if cull > 0.0 else 0.0
	for k: int in node.multimesh.mesh.get_surface_count():
		var material := node.multimesh.mesh.surface_get_material(k) as ShaderMaterial
		if material != null:
			material.set_shader_parameter(&"fade_out_m", cull)


## Triangles in all batches within their range of `camera`, whichever way it looks, from the
## triangle counts in the map (an estimate: stand-ins have fewer).
func estimate_triangles(camera: Vector3) -> int:
	var total: int = 0
	for batch: Dictionary in _batches:
		var node: MultiMeshInstance3D = batch.node
		var distance: float = camera.distance_to(batch.centre)
		if distance >= node.visibility_range_begin and (node.visibility_range_end <= 0.0 or distance < node.visibility_range_end):
			var shown: int = node.multimesh.visible_instance_count
			total += int(batch.triangles) * (shown if shown >= 0 else node.multimesh.instance_count)
	return total


## Splits an instance list into cells of `cell_m`: cell -> transforms, in the order of the list.
static func group_by_cell(transforms: Array[Transform3D], size_m: float, cell_m: float) -> Dictionary:
	var last: int = maxi(1, ceili(size_m / cell_m - 0.001)) - 1
	var cells: Dictionary = {}
	for transform: Transform3D in transforms:
		var cell := Vector2i(
			clampi(floori((transform.origin.x + size_m * 0.5) / cell_m), 0, last),
			clampi(floori((transform.origin.z + size_m * 0.5) / cell_m), 0, last)
		)
		if not cells.has(cell):
			cells[cell] = [] as Array[Transform3D]
		(cells[cell] as Array[Transform3D]).append(transform)
	return cells


func _build_model(id: String, library: ModelLibrary) -> void:
	var model: Dictionary = _map.models[id]
	var category: String = model.get("category", "")
	var lods: Array[Mesh] = library.get_lods(id)
	var entries: Array = model.get("lods", [])
	var ends: Array = model.get("lod_distances_m", [])
	var cull: float = model.cull_distance_m if model.get("cull_distance_m") != null else 0.0
	var bounds: Dictionary = model.get("bounds", {})
	var cell_m: float = _map.chunk_size_m * (COVER_CELL_SHARE if category == COVER else 1.0)
	var cells: Dictionary = group_by_cell(_map.instance_transforms(id), _map.size_m, cell_m)
	var shuffle := RandomNumberGenerator.new()
	shuffle.seed = id.hash()
	for cell: Vector2i in cells:
		var transforms: Array[Transform3D] = cells[cell]
		if category == COVER:
			# In random order, drawing only the first part thins the meadow evenly.
			_shuffle(transforms, shuffle)
		var box: AABB = _box_around(transforms, float(bounds.get("radius_m", 1.0)), float(bounds.get("height_m", 1.0)))
		var buffer: PackedFloat32Array = _multimesh_buffer(transforms)
		for k: int in lods.size():
			var multimesh := MultiMesh.new()
			multimesh.transform_format = MultiMesh.TRANSFORM_3D
			multimesh.mesh = lods[k]
			multimesh.instance_count = transforms.size()
			multimesh.buffer = buffer
			var node := MultiMeshInstance3D.new()
			node.name = "%s_%d_%d_lod%d" % [id, cell.x, cell.y, k]
			node.multimesh = multimesh
			node.custom_aabb = box
			node.cast_shadow = (GeometryInstance3D.SHADOW_CASTING_SETTING_ON if model.get("cast_shadow", true)
					else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF)
			# The kit brings its own levels of detail; Godot's automatic ones would thin out the leaf cards.
			node.lod_bias = 1000.0
			# The ranges themselves are set by apply_preset().
			node.visibility_range_begin_margin = LOD_HYSTERESIS_M if k > 0 else 0.0
			node.visibility_range_end_margin = LOD_HYSTERESIS_M
			add_child(node)
			batch_count += 1
			_batches.append({
				"node": node, "category": category, "cull": cull, "centre": box.get_center(),
				"begin": float(ends[k - 1]) if k > 0 else 0.0, "end": float(ends[k]) if k < lods.size() - 1 else cull,
				"radius": Vector2(box.size.x, box.size.z).length() * 0.5,
				"triangles": (entries[k] as Dictionary).get("triangles", 0) if k < entries.size() else 0,
			})


static func _shuffle(transforms: Array[Transform3D], random: RandomNumberGenerator) -> void:
	for k: int in range(transforms.size() - 1, 0, -1):
		var other: int = random.randi_range(0, k)
		var swapped: Transform3D = transforms[k]
		transforms[k] = transforms[other]
		transforms[other] = swapped


## Box around plants of the given size at scale 1, with some room for the wind.
static func _box_around(transforms: Array[Transform3D], radius: float, height: float) -> AABB:
	var box := AABB(transforms[0].origin, Vector3.ZERO)
	for transform: Transform3D in transforms:
		var scale_factor: float = transform.basis.y.length()
		var reach: float = radius * scale_factor + 0.4
		box = box.merge(AABB(
			transform.origin - Vector3(reach, 0.5, reach),
			Vector3(2.0 * reach, height * scale_factor + 1.0, 2.0 * reach)
		))
	return box


## The transforms as MultiMesh.buffer wants them: the rows of a 3 x 4 matrix.
static func _multimesh_buffer(transforms: Array[Transform3D]) -> PackedFloat32Array:
	var buffer := PackedFloat32Array()
	buffer.resize(transforms.size() * 12)
	var at: int = 0
	for transform: Transform3D in transforms:
		for row: int in 3:
			buffer[at] = transform.basis.x[row]
			buffer[at + 1] = transform.basis.y[row]
			buffer[at + 2] = transform.basis.z[row]
			buffer[at + 3] = transform.origin[row]
			at += 4
	return buffer


## One static body per map chunk with the shapes of everything in it.
func _build_colliders() -> void:
	var bodies: Dictionary = {}
	for id: String in _map.instances:
		var colliders: Array = (_map.models[id] as Dictionary).get("colliders", [])
		if colliders.is_empty():
			continue
		# One shape resource per collider of the model; the instance's scale goes on the node.
		var shapes: Array[Shape3D] = []
		var places: Array[Transform3D] = []
		for collider: Dictionary in colliders:
			shapes.append(_shape(collider))
			places.append(Transform3D(Basis(Vector3.UP, float(collider.get("yaw", 0.0))), ForestMap.vector(collider.get("center"))))
		for transform: Transform3D in _map.instance_transforms(id):
			var chunk: Vector2i = _map.chunk_of(transform.origin.x, transform.origin.z)
			if not bodies.has(chunk):
				var body := StaticBody3D.new()
				body.name = "Solid_%d_%d" % [chunk.x, chunk.y]
				body.collision_layer = 1
				body.collision_mask = 0
				bodies[chunk] = body
			for k: int in shapes.size():
				var node := CollisionShape3D.new()
				node.shape = shapes[k]
				node.transform = transform * places[k]
				(bodies[chunk] as StaticBody3D).add_child(node)
	for body: StaticBody3D in bodies.values():
		add_child(body)


static func _shape(collider: Dictionary) -> Shape3D:
	if collider.get("type") == "box":
		var box := BoxShape3D.new()
		box.size = ForestMap.vector(collider.get("size"), Vector3.ONE)
		return box
	var cylinder := CylinderShape3D.new()
	cylinder.radius = collider.get("radius", 0.5)
	cylinder.height = collider.get("height", 1.0)
	return cylinder
