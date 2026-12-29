class_name MergedPlants
extends RefCounted
## Collects the plants of one map cell into a single mesh in world space, for foliage_merged.gdshader.
## Whole arrays are transformed and joined by the engine; only the indices need a loop.

var _vertices := PackedVector3Array()
var _normals := PackedVector3Array()
var _uvs := PackedVector2Array()
var _weights := PackedVector2Array()
var _colors := PackedColorArray()
var _marks := PackedVector4Array()
var _indices := PackedInt32Array()


## One surface of a model with every channel the shader reads, filled in where the file has none.
class Surface:
	var vertices: PackedVector3Array
	var normals: PackedVector3Array
	var uvs: PackedVector2Array
	var weights: PackedVector2Array
	var colors: PackedColorArray
	var indices: PackedInt32Array
	## Number of the kind in FoliageKinds.
	var kind: int

	func _init(arrays: Array, kind_number: int) -> void:
		kind = kind_number
		vertices = arrays[Mesh.ARRAY_VERTEX]
		normals = arrays[Mesh.ARRAY_NORMAL]
		if arrays[Mesh.ARRAY_TEX_UV] != null:
			uvs = arrays[Mesh.ARRAY_TEX_UV]
		if arrays[Mesh.ARRAY_TEX_UV2] != null:
			weights = arrays[Mesh.ARRAY_TEX_UV2]
		if arrays[Mesh.ARRAY_COLOR] != null:
			colors = arrays[Mesh.ARRAY_COLOR]
		else:
			colors.resize(vertices.size())
			colors.fill(Color.WHITE)
		uvs.resize(vertices.size())
		weights.resize(vertices.size())
		if arrays[Mesh.ARRAY_INDEX] != null:
			indices = arrays[Mesh.ARRAY_INDEX]
		else:
			indices = PackedInt32Array(range(vertices.size()))


## Adds a plant. `pick` is its own number from 0 to 1; a preset that draws 45 % of the ground cover
## shows the plants up to 0.45.
func add(surface: Surface, place: Transform3D, pick: float) -> void:
	var first: int = _vertices.size()
	_vertices.append_array(place * surface.vertices)
	_normals.append_array(Transform3D(place.basis.orthonormalized(), Vector3.ZERO) * surface.normals)
	_uvs.append_array(surface.uvs)
	_weights.append_array(surface.weights)
	_colors.append_array(surface.colors)
	var mark := PackedVector4Array()
	mark.resize(surface.vertices.size())
	# Kept away from 0 and 1, so that rounding never changes the whole part, the kind.
	mark.fill(Vector4(place.origin.x, place.origin.y, place.origin.z, surface.kind + 0.01 + 0.98 * pick))
	_marks.append_array(mark)
	for index: int in surface.indices:
		_indices.append(first + index)


func commit(material: Material) -> ArrayMesh:
	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = _vertices
	arrays[Mesh.ARRAY_NORMAL] = _normals
	arrays[Mesh.ARRAY_TEX_UV] = _uvs
	arrays[Mesh.ARRAY_TEX_UV2] = _weights
	arrays[Mesh.ARRAY_COLOR] = _colors
	arrays[Mesh.ARRAY_CUSTOM0] = _marks.to_byte_array().to_float32_array()
	arrays[Mesh.ARRAY_INDEX] = _indices
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays, [], {},
			Mesh.ARRAY_CUSTOM_RGBA_FLOAT << Mesh.ARRAY_FORMAT_CUSTOM0_SHIFT)
	mesh.surface_set_material(0, material)
	return mesh


func triangle_count() -> int:
	return _indices.size() / 3
