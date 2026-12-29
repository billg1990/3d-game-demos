class_name FarTree
extends RefCounted
## Makes a third, very simple level of a tree from the kit's simple one, for trees far away. The kit
## draws a twig as a slightly folded card of a few triangles: here every second card is left out, the others
## are flattened to two triangles and enlarged to fill the gaps. Trunk and thick branches stay.

const KEEP_EVERY := 2
const ENLARGE := 1.32
## Connected parts with more triangles than this are wood, not a card.
const CARD_TRIANGLES := 6


## `arrays`: one surface of a mesh, with indices. Returns the same with fewer triangles.
static func simplify(arrays: Array) -> Array:
	var vertices: PackedVector3Array = (arrays[Mesh.ARRAY_VERTEX] as PackedVector3Array).duplicate()
	var uvs: PackedVector2Array = arrays[Mesh.ARRAY_TEX_UV]
	var indices := PackedInt32Array()
	var cards: int = 0
	for part: PackedInt32Array in _parts(arrays[Mesh.ARRAY_INDEX], vertices.size()):
		if part.size() > CARD_TRIANGLES * 3 or part.size() < 6:
			indices.append_array(part)
			continue
		cards += 1
		if cards % KEEP_EVERY != 0:
			continue
		var corners: PackedInt32Array = _corners(part, uvs)
		var centre: Vector3 = (vertices[corners[0]] + vertices[corners[1]] + vertices[corners[2]] + vertices[corners[3]]) * 0.25
		for corner: int in corners:
			vertices[corner] = centre + (vertices[corner] - centre) * ENLARGE
		# Same side up as before.
		if _facing(part, vertices).dot(_facing([corners[0], corners[1], corners[2]], vertices)) < 0.0:
			corners.reverse()
		indices.append_array([corners[0], corners[1], corners[2], corners[0], corners[2], corners[3]])
	return _compact(arrays, vertices, indices)


## The triangles of each connected part, as lists of vertex numbers.
static func _parts(indices: PackedInt32Array, vertex_count: int) -> Array[PackedInt32Array]:
	var root := PackedInt32Array(range(vertex_count))
	for k: int in range(0, indices.size(), 3):
		var a: int = _find(root, indices[k])
		root[_find(root, indices[k + 1])] = a
		root[_find(root, indices[k + 2])] = a
	var by_root: Dictionary = {}
	for k: int in range(0, indices.size(), 3):
		var part: int = _find(root, indices[k])
		var triangles: PackedInt32Array = by_root.get(part, PackedInt32Array())
		triangles.append_array(indices.slice(k, k + 3))
		by_root[part] = triangles
	var parts: Array[PackedInt32Array] = []
	parts.assign(by_root.values())
	return parts


static func _find(root: PackedInt32Array, vertex: int) -> int:
	while root[vertex] != vertex:
		vertex = root[vertex]
	return vertex


## The four vertices of a card at the corners of its picture, in order around it.
static func _corners(part: PackedInt32Array, uvs: PackedVector2Array) -> PackedInt32Array:
	var corners := PackedInt32Array()
	for direction: Vector2 in [Vector2(-1, -1), Vector2(1, -1), Vector2(1, 1), Vector2(-1, 1)]:
		var best: int = part[0]
		for vertex: int in part:
			if uvs[vertex].dot(direction) > uvs[best].dot(direction):
				best = vertex
		corners.append(best)
	return corners


## Sum of the triangles' normals.
static func _facing(part: PackedInt32Array, vertices: PackedVector3Array) -> Vector3:
	var sum := Vector3.ZERO
	for k: int in range(0, part.size(), 3):
		var a: Vector3 = vertices[part[k]]
		sum += (vertices[part[k + 1]] - a).cross(vertices[part[k + 2]] - a)
	return sum


## Leaves out the vertices that no triangle uses any more.
static func _compact(arrays: Array, vertices: PackedVector3Array, indices: PackedInt32Array) -> Array:
	var result: Array = []
	result.resize(Mesh.ARRAY_MAX)
	var used := PackedInt32Array()
	var new_number: Dictionary = {}
	var new_indices := PackedInt32Array()
	for index: int in indices:
		if not new_number.has(index):
			new_number[index] = used.size()
			used.append(index)
		new_indices.append(new_number[index])
	var points := PackedVector3Array()
	var normals := PackedVector3Array()
	var uvs := PackedVector2Array()
	var weights := PackedVector2Array()
	var colors := PackedColorArray()
	for index: int in used:
		points.append(vertices[index])
		normals.append(arrays[Mesh.ARRAY_NORMAL][index])
		uvs.append(arrays[Mesh.ARRAY_TEX_UV][index])
		if arrays[Mesh.ARRAY_TEX_UV2] != null:
			weights.append(arrays[Mesh.ARRAY_TEX_UV2][index])
		if arrays[Mesh.ARRAY_COLOR] != null:
			colors.append(arrays[Mesh.ARRAY_COLOR][index])
	result[Mesh.ARRAY_VERTEX] = points
	result[Mesh.ARRAY_NORMAL] = normals
	result[Mesh.ARRAY_TEX_UV] = uvs
	if not weights.is_empty():
		result[Mesh.ARRAY_TEX_UV2] = weights
	if not colors.is_empty():
		result[Mesh.ARRAY_COLOR] = colors
	result[Mesh.ARRAY_INDEX] = new_indices
	return result
