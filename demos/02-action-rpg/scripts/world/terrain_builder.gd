class_name TerrainBuilder
extends RefCounted
## The ground: drawn as a grid of chunk meshes, solid as one height map shape. Every chunk has two
## levels: the full height grid near the camera, every second sample beyond. Both keep the full grid
## along the chunk's border, so no gap can open between neighbours of different levels.

## Colours of a ground layer whose textures are not there (yet), from the kit's style note.
const LAYER_COLORS: Dictionary = {
	"grass": Color("#567f31"), "dirt": Color("#5b4a33"), "rock": Color("#8a8a82"), "sand": Color("#b8a47c"),
}
## The shader blends the base layer and the three channels of the splat map.
const MAX_LAYERS := 4
## Metres the camera must move back before a chunk switches back.
const LOD_HYSTERESIS_M := 2.0
const COARSE_SUFFIX := "_coarse"


static func build(map: ForestMap) -> StaticBody3D:
	var body := StaticBody3D.new()
	body.name = "Terrain"
	body.collision_layer = 1
	body.collision_mask = 0
	body.add_child(_collision(map))
	var material: ShaderMaterial = _material(map)
	var normals: PackedVector3Array = grid_normals(map)
	var towards_sun: Vector3 = SkyBuilder.sun_direction(map)
	var per_side: int = map.chunks_per_side()
	for cz: int in per_side:
		for cx: int in per_side:
			var chunk := Vector2i(cx, cz)
			var grid: PackedInt32Array = _chunk_grid(map, chunk)
			var arrays: Array = _chunk_arrays(map, normals, grid)
			var shades: bool = _shades_itself(arrays[Mesh.ARRAY_VERTEX], grid, towards_sun)
			for coarse: bool in [false, true]:
				arrays[Mesh.ARRAY_INDEX] = _coarse_indices(grid) if coarse else _full_indices(grid)
				var mesh := ArrayMesh.new()
				mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
				mesh.surface_set_material(0, material)
				var node := MeshInstance3D.new()
				node.name = "Chunk_%d_%d%s" % [cx, cz, COARSE_SUFFIX if coarse else ""]
				node.mesh = mesh
				# Both levels switch by the distance to the centre of the same box.
				node.custom_aabb = mesh.get_aabb()
				# Ground that faces the sun everywhere throws no shadow anywhere. Where it turns away,
				# that side is the one the light meets first, so both sides are drawn.
				node.cast_shadow = (GeometryInstance3D.SHADOW_CASTING_SETTING_DOUBLE_SIDED if shades
						else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF)
				body.add_child(node)
	return body


## Distance from the camera to a chunk's centre at which its coarse level takes over.
static func apply_preset(body: Node, preset: Dictionary) -> void:
	for node: Node in body.get_children():
		var chunk := node as MeshInstance3D
		if chunk == null:
			continue
		if chunk.name.ends_with(COARSE_SUFFIX):
			chunk.visibility_range_begin = preset.ground_lod_m
			chunk.visibility_range_begin_margin = LOD_HYSTERESIS_M
		else:
			chunk.visibility_range_end = preset.ground_lod_m
			chunk.visibility_range_end_margin = LOD_HYSTERESIS_M


## Triangles of the ground at full resolution.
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


## First column, first row, points per row and points per column of a chunk in the height grid.
## Neighbouring chunks share the grid line between them.
static func _chunk_grid(map: ForestMap, chunk: Vector2i) -> PackedInt32Array:
	var cells: float = map.chunk_size_m / map.cell
	var i0: int = roundi(chunk.x * cells)
	var j0: int = roundi(chunk.y * cells)
	var i1: int = mini(roundi((chunk.x + 1) * cells), map.samples - 1)
	var j1: int = mini(roundi((chunk.y + 1) * cells), map.samples - 1)
	return [i0, j0, i1 - i0 + 1, j1 - j0 + 1]


static func _chunk_arrays(map: ForestMap, normals: PackedVector3Array, grid: PackedInt32Array) -> Array:
	var vertices := PackedVector3Array()
	var chunk_normals := PackedVector3Array()
	vertices.resize(grid[2] * grid[3])
	chunk_normals.resize(grid[2] * grid[3])
	var at: int = 0
	for j: int in range(grid[1], grid[1] + grid[3]):
		var z: float = j * map.cell - map.size_m * 0.5
		for i: int in range(grid[0], grid[0] + grid[2]):
			vertices[at] = Vector3(i * map.cell - map.size_m * 0.5, map.heights[j * map.samples + i], z)
			chunk_normals[at] = normals[j * map.samples + i]
			at += 1
	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = vertices
	arrays[Mesh.ARRAY_NORMAL] = chunk_normals
	return arrays


static func _full_indices(grid: PackedInt32Array) -> PackedInt32Array:
	var width: int = grid[2]
	var indices := PackedInt32Array()
	indices.resize((width - 1) * (grid[3] - 1) * 6)
	var at: int = 0
	for j: int in grid[3] - 1:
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
	return indices


## Cells of twice the size on the same points. A cell on the chunk's border also uses the point in the
## middle of that side.
static func _coarse_indices(grid: PackedInt32Array) -> PackedInt32Array:
	var width: int = grid[2]
	var depth: int = grid[3]
	var indices := PackedInt32Array()
	for j: int in range(0, depth - 1, 2):
		for i: int in range(0, width - 1, 2):
			var i1: int = mini(i + 2, width - 1)
			var j1: int = mini(j + 2, depth - 1)
			# Around the cell, clockwise seen from above.
			var ring: PackedInt32Array = [j * width + i]
			if j == 0 and i1 - i == 2:
				ring.append(j * width + i + 1)
			ring.append(j * width + i1)
			if i1 == width - 1 and j1 - j == 2:
				ring.append((j + 1) * width + i1)
			ring.append(j1 * width + i1)
			if j1 == depth - 1 and i1 - i == 2:
				ring.append(j1 * width + i + 1)
			ring.append(j1 * width + i)
			if i == 0 and j1 - j == 2:
				ring.append((j + 1) * width + i)
			if ring.size() == 4:
				indices.append_array([ring[0], ring[1], ring[3], ring[1], ring[2], ring[3]])
			else:
				# Around the cell's centre, which is a point of the full grid too.
				var centre: int = ((j + j1) / 2) * width + (i + i1) / 2
				for k: int in ring.size():
					indices.append_array([centre, ring[k], ring[(k + 1) % ring.size()]])
	return indices


## True when some triangle of the full grid faces away from the sun.
static func _shades_itself(vertices: PackedVector3Array, grid: PackedInt32Array, towards_sun: Vector3) -> bool:
	var width: int = grid[2]
	for j: int in grid[3] - 1:
		for i: int in width - 1:
			var a: Vector3 = vertices[j * width + i]
			var b: Vector3 = vertices[j * width + i + 1]
			var c: Vector3 = vertices[(j + 1) * width + i]
			var d: Vector3 = vertices[(j + 1) * width + i + 1]
			if (c - a).cross(b - a).dot(towards_sun) < 0.0 or (c - d).cross(b - d).dot(-towards_sun) < 0.0:
				return true
	return false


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
