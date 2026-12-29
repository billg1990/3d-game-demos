class_name TerrainBuilder
extends RefCounted
## The ground: drawn as a grid of chunk meshes at the full resolution of the height grid, solid as one
## height map shape.

## Colours of a ground layer whose textures are not there (yet), from the kit's style note.
const LAYER_COLORS: Dictionary = {
	"grass": Color("#567f31"), "dirt": Color("#5b4a33"), "rock": Color("#8a8a82"), "sand": Color("#b8a47c"),
}
## The shader blends the base layer and the three channels of the splat map.
const MAX_LAYERS := 4


static func build(map: ForestMap) -> StaticBody3D:
	var body := StaticBody3D.new()
	body.name = "Terrain"
	body.collision_layer = 1
	body.collision_mask = 0
	body.add_child(_collision(map))
	var material: ShaderMaterial = _material(map)
	var normals: PackedVector3Array = grid_normals(map)
	var per_side: int = map.chunks_per_side()
	for cz: int in per_side:
		for cx: int in per_side:
			var mesh: ArrayMesh = _chunk_mesh(map, normals, Vector2i(cx, cz))
			mesh.surface_set_material(0, material)
			var chunk := MeshInstance3D.new()
			chunk.name = "Chunk_%d_%d" % [cx, cz]
			chunk.mesh = mesh
			body.add_child(chunk)
	return body


## Triangles of the drawn ground.
static func triangle_count(map: ForestMap) -> int:
	return (map.samples - 1) * (map.samples - 1) * 2


## Unit normals of all grid points, from the neighbours on both sides (one side at the map's edge).
static func grid_normals(map: ForestMap) -> PackedVector3Array:
	var n: int = map.samples
	var heights: PackedFloat32Array = map.heights
	var normals := PackedVector3Array()
	normals.resize(n * n)
	for j: int in n:
		var north: int = maxi(j - 1, 0) * n
		var south: int = mini(j + 1, n - 1) * n
		for i: int in n:
			var west: int = maxi(i - 1, 0)
			var east: int = mini(i + 1, n - 1)
			normals[j * n + i] = Vector3(
				(heights[j * n + west] - heights[j * n + east]) / (east - west),
				map.cell,
				(heights[north + i] - heights[south + i]) / ((south - north) / n)
			).normalized()
	return normals


static func _collision(map: ForestMap) -> CollisionShape3D:
	var shape := HeightMapShape3D.new()
	shape.map_width = map.samples
	shape.map_depth = map.samples
	shape.map_data = map.heights
	# The shape has 1 m between samples and its centre at the node.
	var node := CollisionShape3D.new()
	node.name = "Ground"
	node.shape = shape
	node.scale = Vector3(map.cell, 1.0, map.cell)
	return node


static func _chunk_mesh(map: ForestMap, normals: PackedVector3Array, chunk: Vector2i) -> ArrayMesh:
	var n: int = map.samples
	var cells: float = map.chunk_size_m / map.cell
	# Neighbouring chunks share the grid line between them.
	var i0: int = roundi(chunk.x * cells)
	var j0: int = roundi(chunk.y * cells)
	var i1: int = mini(roundi((chunk.x + 1) * cells), n - 1)
	var j1: int = mini(roundi((chunk.y + 1) * cells), n - 1)
	var width: int = i1 - i0 + 1
	var depth: int = j1 - j0 + 1
	var vertices := PackedVector3Array()
	var chunk_normals := PackedVector3Array()
	vertices.resize(width * depth)
	chunk_normals.resize(width * depth)
	var at: int = 0
	for j: int in range(j0, j1 + 1):
		var z: float = j * map.cell - map.size_m * 0.5
		for i: int in range(i0, i1 + 1):
			vertices[at] = Vector3(i * map.cell - map.size_m * 0.5, map.heights[j * n + i], z)
			chunk_normals[at] = normals[j * n + i]
			at += 1
	var indices := PackedInt32Array()
	indices.resize((width - 1) * (depth - 1) * 6)
	at = 0
	for j: int in depth - 1:
		for i: int in width - 1:
			# Split from (i + 1, j) to (i, j + 1), not along the schema's diagonal: that is how the
			# physics engine splits a height map cell (measured), and feet must stand on the drawn
			# ground. On the steepest cells the two choices differ by up to 28 cm.
			var a: int = j * width + i
			indices[at] = a
			indices[at + 1] = a + 1
			indices[at + 2] = a + width
			indices[at + 3] = a + 1
			indices[at + 4] = a + width + 1
			indices[at + 5] = a + width
			at += 6
	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = vertices
	arrays[Mesh.ARRAY_NORMAL] = chunk_normals
	arrays[Mesh.ARRAY_INDEX] = indices
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return mesh


static func _material(map: ForestMap) -> ShaderMaterial:
	var material := ShaderMaterial.new()
	material.shader = load("res://shaders/terrain.gdshader")
	material.set_shader_parameter(&"world_size", map.size_m)
	material.set_shader_parameter(&"water_level", map.water_level)
	var splat: Texture2D = KitFiles.texture(map, map.terrain.get("splat_file", ""))
	if splat != null:
		material.set_shader_parameter(&"splat_map", splat)
	var tint: Texture2D = KitFiles.texture(map, map.terrain.get("tint_file", ""))
	if tint != null:
		material.set_shader_parameter(&"has_tint", true)
		material.set_shader_parameter(&"tint_map", tint)

	var names: PackedStringArray = [map.terrain.get("base_layer", "grass")]
	names.append_array(PackedStringArray(map.terrain.get("splat_channels", [])))
	var layers: Dictionary = map.terrain.get("layers", {})
	var albedo: Array[Texture2D] = []
	var normal: Array[Texture2D] = []
	var surface: PackedColorArray = []
	var tile: PackedFloat32Array = []
	for k: int in MAX_LAYERS:
		var layer_name: String = names[k] if k < names.size() else ""
		var layer: Dictionary = layers.get(layer_name, {})
		var picture: Texture2D = KitFiles.texture(map, layer.get("albedo", ""))
		var bumps: Texture2D = KitFiles.texture(map, layer.get("normal", ""))
		albedo.append(picture if picture != null else _plain(Color.WHITE))
		normal.append(bumps if bumps != null else _plain(Color(0.5, 0.5, 1.0)))
		var color: Color = Color.WHITE if picture != null else (LAYER_COLORS.get(layer_name, Color.GRAY) as Color)
		surface.append(Color(color, float(layer.get("roughness", 0.9))))
		tile.append(float(layer.get("tile_m", 4.0)))
	material.set_shader_parameter(&"layer_albedo", albedo)
	material.set_shader_parameter(&"layer_normal", normal)
	material.set_shader_parameter(&"layer_surface", surface)
	material.set_shader_parameter(&"layer_tile", tile)
	return material


static func _plain(color: Color) -> ImageTexture:
	var image := Image.create_empty(4, 4, false, Image.FORMAT_RGB8)
	image.fill(color)
	return ImageTexture.create_from_image(image)
