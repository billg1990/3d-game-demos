class_name PlantBatches
extends Node3D
## Everything the map places on the ground (trees, rocks, bushes, grass, props), drawn with few draw
## calls, and solid where the map says so.
##
## - Ground cover, bushes and the simple levels of the trees: one mesh per map cell and level
##   (MergedPlants), all with one material (FoliageKinds). Whether a single plant is shown is decided in
##   the shader.
## - Trees around the camera: NearTrees. They cast no shadow, the kit's simple level does it for them.
## - Trees far away: an even simpler level made here (FarTree), beyond the reach of the shadows.
## - Rocks and props: they never move, so all of a cell and material are one mesh.
##
## Visibility ranges measure from the camera to the centre of a batch's bounding box (engine source,
## RendererSceneCull::_visibility_range_check).

const COVER := "groundcover"
## Side of a cell in chunks of the map. Smaller cells draw fewer triangles outside the picture but cost
## more draw calls (measured on the kit; half a chunk for the trees too: 100 calls more, 5 % fewer triangles).
const COVER_CELL_CHUNKS := 0.5
const CELL_CHUNKS := 1.0
## Trees begin to change to the far level this long before the preset's distance (the shader's LOD_BAND_M).
const FAR_BAND_M := 4.0
## Names of the kinds of things in get_nodes_by_kind(), by category of the map.
const KIND_NAMES: Dictionary = {COVER: "ground cover", "tree": "trees far and tree shadows", "bush": "bushes"}
const KIND_OTHERS := "rocks and props"
const KIND_NEAR_TREES := "trees near"

## Meshes built, plus one batch per model of the near trees.
var batch_count: int = 0
## Triangles in all of them together (the detailed trees counted once per model).
var triangle_count: int = 0
## Instances by category.
var counts: Dictionary = {}
var missing_files: PackedStringArray = []
var kinds := FoliageKinds.new()
var near_trees := NearTrees.new()

var _map: ForestMap
## One entry per merged mesh: node, category, cull (the largest distance of the map, 0 = never),
## radius of its box, level (FoliageKinds.Level).
var _batches: Array[Dictionary] = []


func build(map: ForestMap) -> void:
	_map = map
	# Nothing here moves; physics interpolation would only cost time.
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	near_trees.name = "NearTrees"
	add_child(near_trees)
	var library := ModelLibrary.new(map)
	# "category cast" -> cell -> {plants: MergedPlants, box, cull}, and the same for still things.
	var plant_cells: Dictionary = {}
	var still_cells: Dictionary = {}
	for id: String in map.instances:
		var model: Dictionary = map.models[id]
		var category: String = model.get("category", "")
		counts[category] = int(counts.get(category, 0)) + map.instance_count(id)
		if map.instance_count(id) == 0:
			continue
		var lods: Array[Mesh] = library.get_lods(id)
		if model.get("wind", "none") != "none" or _has_cutout(lods[-1]):
			_collect_plants(id, model, lods, library, plant_cells)
		else:
			_collect_still(id, model, lods[0], library, still_cells)
	kinds.finish(library)
	for group: Array in plant_cells:
		for cell: Vector2i in plant_cells[group]:
			var entry: Dictionary = plant_cells[group][cell]
			var plants: MergedPlants = entry.plants
			triangle_count += plants.triangle_count()
			_add_batch(plants.commit(kinds.material), group, cell, entry)
	for group: Array in still_cells:
		for cell: Vector2i in still_cells[group]:
			var entry: Dictionary = still_cells[group][cell]
			var mesh: ArrayMesh = (entry.tool as SurfaceTool).commit()
			triangle_count += mesh.surface_get_array_index_len(0) / 3
			_add_batch(mesh, group, cell, entry)
	missing_files = library.missing_files
	library.release()
	_build_colliders()


## Applies a preset's plant density and distances (see RenderQuality.PRESETS).
func apply_preset(preset: Dictionary) -> void:
	kinds.apply_preset(preset)
	near_trees.apply_preset(preset)
	for batch: Dictionary in _batches:
		var node: MeshInstance3D = batch.node
		if float(batch.cull) > 0.0:
			# The shader shrinks single plants to nothing at their distance; the cell may go once all of them have.
			node.visibility_range_end = float(batch.cull) * float(preset.cover_reach) + float(batch.radius)
		elif batch.level == FoliageKinds.Level.MIDDLE:
			node.visibility_range_end = float(preset.far_trees_m) + float(batch.radius)
		elif batch.level == FoliageKinds.Level.FAR:
			node.visibility_range_begin = maxf(0.0, float(preset.far_trees_m) - FAR_BAND_M - float(batch.radius))
		if batch.is_small:
			node.cast_shadow = (GeometryInstance3D.SHADOW_CASTING_SETTING_ON if preset.small_shadows
					else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF)


## The drawn nodes by kind of thing, for measuring what each costs.
func get_nodes_by_kind() -> Dictionary:
	var nodes: Dictionary = {KIND_NEAR_TREES: [near_trees]}
	for batch: Dictionary in _batches:
		var kind: String = KIND_NAMES.get(batch.category, KIND_OTHERS)
		if not nodes.has(kind):
			nodes[kind] = []
		(nodes[kind] as Array).append(batch.node)
	return nodes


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


static func _has_cutout(mesh: Mesh) -> bool:
	for k: int in mesh.get_surface_count():
		if ModelLibrary.is_cutout(ModelLibrary.source_material(mesh, k)):
			return true
	return false


## Cells of a model's instances.
func _cells_of(id: String) -> Dictionary:
	var chunks: float = COVER_CELL_CHUNKS if (_map.models[id] as Dictionary).get("category", "") == COVER else CELL_CHUNKS
	return group_by_cell(_map.instance_transforms(id), _map.size_m, _map.chunk_size_m * chunks)


## Merges the last level of detail of a model into its cells. If there are several levels, the first is
## drawn by NearTrees and a far level is made from the last; levels between are not used (the kit has two).
func _collect_plants(id: String, model: Dictionary, lods: Array[Mesh], library: ModelLibrary, cells: Dictionary) -> void:
	if lods.size() == 1:
		_merge(id, model, lods[0], library, cells, FoliageKinds.Level.ONLY, 0.0)
		return
	var lod_from: float = (model.lod_distances_m as Array)[0]
	near_trees.add_model(id, library.detailed_tree(lods[0], model), lod_from, model.get("bounds", {}), _map.instance_transforms(id))
	batch_count += 1
	for k: int in lods[0].get_surface_count():
		triangle_count += lods[0].surface_get_array_index_len(k) / 3
	_merge(id, model, lods[-1], library, cells, FoliageKinds.Level.MIDDLE, lod_from)
	_merge(id, model, lods[-1], library, cells, FoliageKinds.Level.FAR, lod_from)


func _merge(id: String, model: Dictionary, mesh: Mesh, library: ModelLibrary, cells: Dictionary, level: FoliageKinds.Level, lod_from: float) -> void:
	var surfaces: Array[MergedPlants.Surface] = []
	for k: int in mesh.get_surface_count():
		var arrays: Array = mesh.surface_get_arrays(k)
		if level == FoliageKinds.Level.FAR and arrays[Mesh.ARRAY_INDEX] != null:
			arrays = FarTree.simplify(arrays)
		var kind: int = kinds.add(id, model, ModelLibrary.source_material(mesh, k), level, lod_from)
		surfaces.append(MergedPlants.Surface.new(arrays, kind))
	var random := RandomNumberGenerator.new()
	random.seed = id.hash()
	var of_model: Dictionary = _cells_of(id)
	for cell: Vector2i in of_model:
		var places: Array[Transform3D] = of_model[cell]
		var entry: Dictionary = _cell_entry(cells, model, cell, places, null, level)
		if not entry.has("plants"):
			entry["plants"] = MergedPlants.new()
		var picks: PackedFloat32Array = _even_numbers(places.size(), random)
		for k: int in places.size():
			for surface: MergedPlants.Surface in surfaces:
				(entry.plants as MergedPlants).add(surface, places[k], picks[k])


## Numbers spread evenly between 0 and 1, in random order: any share of them is an even thinning.
static func _even_numbers(count: int, random: RandomNumberGenerator) -> PackedFloat32Array:
	var numbers := PackedFloat32Array()
	for k: int in count:
		numbers.append((k + random.randf()) / count)
	for k: int in range(count - 1, 0, -1):
		var other: int = random.randi_range(0, k)
		var swapped: float = numbers[k]
		numbers[k] = numbers[other]
		numbers[other] = swapped
	return numbers


func _collect_still(id: String, model: Dictionary, mesh: Mesh, library: ModelLibrary, cells: Dictionary) -> void:
	var of_model: Dictionary = _cells_of(id)
	for k: int in mesh.get_surface_count():
		var material: Material = library.still_material(ModelLibrary.source_material(mesh, k))
		for cell: Vector2i in of_model:
			var places: Array[Transform3D] = of_model[cell]
			var entry: Dictionary = _cell_entry(cells, model, cell, places, material)
			if not entry.has("tool"):
				entry["tool"] = SurfaceTool.new()
				(entry.tool as SurfaceTool).begin(Mesh.PRIMITIVE_TRIANGLES)
				(entry.tool as SurfaceTool).set_material(material)
			for place: Transform3D in places:
				(entry.tool as SurfaceTool).append_from(mesh, k, place)


## The entry of `cells` that a model's instances in a cell belong to, with room made for them.
## Things that cast shadows and things that do not, and small things (which the map hides at a distance)
## and large ones, are kept apart.
func _cell_entry(cells: Dictionary, model: Dictionary, cell: Vector2i, places: Array[Transform3D], material: Material = null, level := FoliageKinds.Level.ONLY) -> Dictionary:
	var cull: float = model.cull_distance_m if model.get("cull_distance_m") != null else 0.0
	var casts: bool = model.get("cast_shadow", true) and level != FoliageKinds.Level.FAR
	var group: Array = [model.get("category", ""), casts, cull > 0.0, level, material]
	if not cells.has(group):
		cells[group] = {}
	var bounds: Dictionary = model.get("bounds", {})
	var box: AABB = _box_around(places, float(bounds.get("radius_m", 1.0)) + (0.4 if level == FoliageKinds.Level.FAR else 0.0), float(bounds.get("height_m", 1.0)))
	if not cells[group].has(cell):
		cells[group][cell] = {"box": box, "cull": cull}
	var entry: Dictionary = cells[group][cell]
	entry.box = (entry.box as AABB).merge(box)
	entry.cull = maxf(entry.cull, cull)
	return entry


## `group` = [category, casts a shadow, has a cull distance, level, material].
func _add_batch(mesh: ArrayMesh, group: Array, cell: Vector2i, entry: Dictionary) -> void:
	var box: AABB = entry.box
	var node := MeshInstance3D.new()
	node.name = "%s%s_%d_%d" % [group[0], "_small" if group[2] else ("_far" if group[3] == FoliageKinds.Level.FAR else ""), cell.x, cell.y]
	node.mesh = mesh
	node.custom_aabb = box
	node.cast_shadow = (GeometryInstance3D.SHADOW_CASTING_SETTING_ON if group[1]
			else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF)
	add_child(node)
	batch_count += 1
	_batches.append({
		"node": node, "category": group[0], "cull": entry.cull,
		"radius": box.size.length() * 0.5, "level": group[3],
		"is_small": group[0] == "rock" and group[1] and group[2],
	})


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
