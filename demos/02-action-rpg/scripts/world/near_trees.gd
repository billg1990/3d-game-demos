class_name NearTrees
extends Node3D
## The detailed level of the trees around the camera: one MultiMesh per model, refilled with the
## trees that are near enough and in the picture whenever the camera has moved. That costs one draw call
## per model and material, whatever the number of trees. The simple level (PlantBatches, merged) takes
## over tree by tree in the shaders, by the same distance, so nothing here has to be exact: a tree too
## many is only a little work, and none is missing within MARGIN_M.
## These trees cast no shadow; the simple level does it for them.

## Metres added to every tree and distance: for wind, and for a camera that still moves this frame.
const MARGIN_M := 1.5
## The list of trees around the camera is made anew when the camera has moved this far.
const REGION_STEP_M := 4.0

## One entry per model: node, reach_m (from the map), rows (MultiMesh numbers of each tree), centres,
## radii, near (indices of the trees around the camera), drawn (those of them in the picture).
var _models: Array[Dictionary] = []
var _lod_reach: float = 1.0
var _region_centre := Vector3.INF
var _seen_from: Array = []


func _init() -> void:
	# After the camera has moved.
	process_priority = 1000


## `mesh`: the detailed level, `reach_m`: the map's distance for it, `bounds`: the model's at scale 1.
func add_model(model_id: String, mesh: Mesh, reach_m: float, bounds: Dictionary, places: Array[Transform3D]) -> void:
	var height: float = bounds.get("height_m", 10.0)
	var half := Vector3(bounds.get("radius_m", 3.0), height * 0.5, 0.0)
	var rows: Array[PackedFloat32Array] = []
	var centres := PackedVector3Array()
	var radii := PackedFloat32Array()
	var box := AABB(places[0].origin, Vector3.ZERO)
	for place: Transform3D in places:
		rows.append(multimesh_row(place))
		centres.append(place * Vector3(0.0, height * 0.5, 0.0))
		radii.append(half.length() * place.basis.y.length() + MARGIN_M)
		box = box.expand(place.origin)
	var multimesh := MultiMesh.new()
	multimesh.transform_format = MultiMesh.TRANSFORM_3D
	multimesh.mesh = mesh
	var node := MultiMeshInstance3D.new()
	node.name = model_id
	node.multimesh = multimesh
	node.custom_aabb = box.grow(half.length() * 2.0)
	node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(node)
	_models.append({"node": node, "reach_m": reach_m, "rows": rows, "centres": centres, "radii": radii,
			"near": PackedInt32Array(), "drawn": PackedInt32Array()})


func apply_preset(preset: Dictionary) -> void:
	_lod_reach = preset.lod_reach
	for model: Dictionary in _models:
		var node: MultiMeshInstance3D = model.node
		for k: int in node.multimesh.mesh.get_surface_count():
			var material := node.multimesh.mesh.surface_get_material(k) as ShaderMaterial
			if material != null:
				material.set_shader_parameter(&"lod_to_m", float(model.reach_m) * _lod_reach)
	_region_centre = Vector3.INF
	_seen_from.clear()


## Trees drawn in detail at the moment.
func shown_count() -> int:
	var total: int = 0
	for model: Dictionary in _models:
		total += (model.drawn as PackedInt32Array).size()
	return total


func _process(_delta: float) -> void:
	var camera: Camera3D = get_viewport().get_camera_3d()
	if camera == null:
		return
	var view: Array = [camera.get_camera_transform(), camera.fov, camera.h_offset, camera.v_offset, get_viewport().get_visible_rect().size]
	if view != _seen_from:
		_seen_from = view
		show_around((view[0] as Transform3D).origin, camera.get_frustum())


## Fills the batches with the trees within reach of `from` that touch the frustum (planes facing out).
func show_around(from: Vector3, frustum: Array[Plane]) -> void:
	if from.distance_squared_to(_region_centre) > REGION_STEP_M * REGION_STEP_M:
		_collect_region(from)
	for model: Dictionary in _models:
		var centres: PackedVector3Array = model.centres
		var radii: PackedFloat32Array = model.radii
		var rows: Array[PackedFloat32Array] = model.rows
		var reach: float = float(model.reach_m) * _lod_reach
		var buffer := PackedFloat32Array()
		var drawn := PackedInt32Array()
		for index: int in (model.near as PackedInt32Array):
			var centre: Vector3 = centres[index]
			var radius: float = radii[index]
			var seen: bool = from.distance_to(centre) < reach + radius
			for plane: Plane in frustum:
				if not seen:
					break
				seen = plane.distance_to(centre) < radius
			if seen:
				buffer.append_array(rows[index])
				drawn.append(index)
		var multimesh: MultiMesh = (model.node as MultiMeshInstance3D).multimesh
		var shown: int = drawn.size()
		if shown > multimesh.instance_count:
			# Room for more than now, so that a turn of the camera does not make a new buffer every frame.
			multimesh.instance_count = nearest_po2(shown)
		buffer.resize(multimesh.instance_count * 12)
		if shown > 0:
			multimesh.buffer = buffer
		multimesh.visible_instance_count = shown
		model.drawn = drawn


func _collect_region(from: Vector3) -> void:
	_region_centre = from
	for model: Dictionary in _models:
		var centres: PackedVector3Array = model.centres
		var radii: PackedFloat32Array = model.radii
		var limit: float = float(model.reach_m) * _lod_reach + REGION_STEP_M
		var near := PackedInt32Array()
		for index: int in centres.size():
			if from.distance_to(centres[index]) < limit + radii[index]:
				near.append(index)
		model.near = near


## A transform as MultiMesh.buffer wants it: the rows of a 3 x 4 matrix.
static func multimesh_row(place: Transform3D) -> PackedFloat32Array:
	var row := PackedFloat32Array()
	for axis: int in 3:
		row.append_array([place.basis.x[axis], place.basis.y[axis], place.basis.z[axis], place.origin[axis]])
	return row
