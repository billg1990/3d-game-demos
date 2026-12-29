class_name ModelLibrary
extends RefCounted
## The meshes of the map's models as they are in the kit's .glb files, or simple stand-ins for models
## whose file is not there (yet), and the materials and pictures to draw them with. Plants that are
## merged per map cell get their material from FoliageKinds; this file makes those of the detailed
## trees, the rocks and the props.

## Metres a plant moves at bend weight 1, by the model's "wind" (schema section 6.3).
const SWAY_M: Dictionary = {"tree": 0.25, "plant": 0.08, "none": 0.0}
const FLUTTER_M := 0.03
## How far plants bend away from the player and the sword, in metres at bend weight 1.
const REACTION_M := 0.6
## Beginnings of the names of cut-out materials (schema section 6.2).
const CUTOUT_NAMES: PackedStringArray = ["leaves", "needles", "plant", "grass"]

## Model files named by the map that do not exist.
var missing_files: PackedStringArray = []

var _map: ForestMap
## File path -> instantiated scene (null when missing). Freed by release().
var _scenes: Dictionary = {}
## Prepared materials, pictures and textures by what they were made from.
var _materials: Dictionary = {}
var _images: Dictionary = {}
var _textures: Dictionary = {}


func _init(map: ForestMap) -> void:
	_map = map


## Meshes of a model with the materials of its file, nearest level of detail first. A stand-in has only
## one level.
func get_lods(model_id: String) -> Array[Mesh]:
	var model: Dictionary = _map.models[model_id]
	var lods: Array[Mesh] = []
	var root: Node = _scene(model.get("file", ""))
	if root != null:
		for lod: Dictionary in model.get("lods", []):
			var node := _find_mesh(root, lod.get("node", ""))
			if node == null:
				push_error("%s%s has no mesh node \"%s\"" % [_map.root, model.file, lod.get("node", "")])
				lods.clear()
				break
			lods.append(node.mesh)
	if lods.is_empty():
		lods.append(_stand_in(model_id, model))
	return lods


## Frees the loaded scenes; the meshes and materials live on in the batches.
func release() -> void:
	for scene: Node in _scenes.values():
		if scene != null:
			scene.free()
	_scenes.clear()


func _scene(file: String) -> Node:
	if not _scenes.has(file):
		var packed: PackedScene = KitFiles.scene(_map, file)
		_scenes[file] = packed.instantiate() if packed != null else null
		if packed == null:
			missing_files.append(file)
	return _scenes[file]


static func _find_mesh(root: Node, node_name: String) -> MeshInstance3D:
	# A file with a single mesh may arrive with that mesh as its root.
	return (root if root.name == node_name else root.find_child(node_name, true, false)) as MeshInstance3D


## True for leaves, needles and other surfaces with holes.
static func is_cutout(source: BaseMaterial3D) -> bool:
	for beginning: String in CUTOUT_NAMES:
		if source.resource_name.begins_with(beginning):
			return true
	return false


## A mesh's material as it came from the file; plain grey where there is none.
static func source_material(mesh: Mesh, surface: int) -> BaseMaterial3D:
	var material := mesh.surface_get_material(surface) as BaseMaterial3D
	return material if material != null else StandardMaterial3D.new()


## How a model moves: x = sway, y = flutter (metres at weight 1), z = reaction to player and sword.
static func motion(model: Dictionary) -> Vector3:
	var wind: String = model.get("wind", "none")
	return Vector3(SWAY_M.get(wind, 0.0), FLUTTER_M if wind != "none" else 0.0, REACTION_M if wind == "plant" else 0.0)


## A copy of a tree's detailed mesh with our leaf and bark materials (for NearTrees). Made from the plain
## arrays, which leaves out the coarser versions Godot's importer adds: they would thin out the leaf cards,
## and the engine counts the triangles of a MultiMesh only once per batch when a mesh has them.
func detailed_tree(mesh: Mesh, model: Dictionary) -> ArrayMesh:
	var copy := ArrayMesh.new()
	var sway: Vector3 = motion(model)
	for k: int in mesh.get_surface_count():
		copy.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, mesh.surface_get_arrays(k))
		var source: BaseMaterial3D = source_material(mesh, k)
		var cutout: bool = is_cutout(source)
		var material := ShaderMaterial.new()
		material.shader = load("res://shaders/foliage.gdshader" if cutout else "res://shaders/foliage_solid.gdshader")
		material.set_shader_parameter(&"motion", Vector4(sway.x, sway.y, sway.z, 0.0))
		material.set_shader_parameter(&"albedo_color", source.albedo_color)
		material.set_shader_parameter(&"roughness", source.roughness)
		if source.albedo_texture != null:
			material.set_shader_parameter(&"albedo_map", _with_mipmaps(source.albedo_texture))
		if cutout:
			material.set_shader_parameter(&"alpha_cutoff", source.alpha_scissor_threshold)
		elif source.normal_texture != null:
			material.set_shader_parameter(&"normal_map", _with_mipmaps(source.normal_texture))
			material.set_shader_parameter(&"normal_strength", source.normal_scale)
		copy.surface_set_material(k, material)
	return copy


## The file's material of a rock or prop, with mipmaps. Vertex colours stay on: they carry the
## kit's ambient occlusion and moss.
func still_material(source: BaseMaterial3D) -> BaseMaterial3D:
	if not _materials.has(source):
		var material := source.duplicate() as BaseMaterial3D
		for slot: BaseMaterial3D.TextureParam in [BaseMaterial3D.TEXTURE_ALBEDO, BaseMaterial3D.TEXTURE_NORMAL,
				BaseMaterial3D.TEXTURE_ROUGHNESS, BaseMaterial3D.TEXTURE_METALLIC, BaseMaterial3D.TEXTURE_AMBIENT_OCCLUSION]:
			if source.get_texture(slot) != null:
				material.set_texture(slot, _with_mipmaps(source.get_texture(slot)))
		material.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
		material.vertex_color_use_as_albedo = true
		_materials[source] = material
	return _materials[source]


## The picture of a texture (white for none) with mipmaps, uncompressed. Plain mipmaps are enough for the
## kit's leaves: the share of visible pixels stays within a tenth of the full size's down to 1/64
## (measured), and keeping it exactly would cost half a second per picture.
func image(source: Texture2D) -> Image:
	if not _images.has(source):
		var picture: Image
		if source == null:
			picture = Image.create_empty(4, 4, false, Image.FORMAT_RGBA8)
			picture.fill(Color.WHITE)
		else:
			picture = source.get_image()
			if picture.is_compressed():
				picture.decompress()
		picture.clear_mipmaps()
		picture.convert(Image.FORMAT_RGBA8)
		picture.generate_mipmaps()
		_images[source] = picture
	return _images[source]


## Textures inside a .glb arrive without mipmaps and would sparkle at a distance.
func _with_mipmaps(source: Texture2D) -> Texture2D:
	if not _textures.has(source):
		_textures[source] = ImageTexture.create_from_image(image(source))
	return _textures[source]


# --- stand-ins ---

func _stand_in(model_id: String, model: Dictionary) -> ArrayMesh:
	var bounds: Dictionary = model.get("bounds", {})
	var radius: float = bounds.get("radius_m", 0.5)
	var height: float = bounds.get("height_m", 1.0)
	# A shade of its own for every model, the same on every run.
	var shade: float = 0.85 + 0.3 * (absi(model_id.hash()) % 100) / 100.0
	var mesh := ArrayMesh.new()
	match model.get("category", ""):
		"tree":
			var trunk_radius: float = _trunk_radius(model)
			var trunk := CylinderMesh.new()
			trunk.bottom_radius = trunk_radius
			trunk.top_radius = trunk_radius * 0.6
			trunk.height = height * 0.7
			trunk.radial_segments = 8
			trunk.rings = 3
			_add_part(mesh, trunk, Vector3(0.0, trunk.height * 0.5 - 0.2, 0.0), height, 0.0,
					_stand_in_material("solid", Color("#5a4634") * shade))
			var narrow: bool = height > radius * 4.0
			if narrow:
				var cone := CylinderMesh.new()
				cone.bottom_radius = radius
				cone.top_radius = 0.05
				cone.height = height * 0.75
				cone.radial_segments = 12
				_add_part(mesh, cone, Vector3(0.0, height * 0.625, 0.0), height, 0.4,
						_stand_in_material("leaves", Color("#3d6a2c") * shade))
			else:
				var crown: SphereMesh = _sphere(radius, height * 0.65)
				_add_part(mesh, crown, Vector3(0.0, height * 0.675, 0.0), height, 0.4,
						_stand_in_material("leaves", Color("#4f8a2e") * shade))
		"rock":
			_add_part(mesh, _sphere(radius, height * 1.3), Vector3(0.0, height * 0.35, 0.0), height, 0.0,
					_stand_in_material("solid", Color("#8a8a82") * shade))
		"bush":
			_add_part(mesh, _sphere(radius, height * 1.1), Vector3(0.0, height * 0.45, 0.0), height, 0.3,
					_stand_in_material("leaves", Color("#4a7d30") * shade))
		"groundcover":
			_add_blades(mesh, radius, height, _stand_in_material("leaves", Color("#6a9a3a") * shade))
		_:
			for collider: Dictionary in model.get("colliders", []):
				_add_collider_shape(mesh, collider, height, _stand_in_material("solid", Color("#7a5c3e") * shade))
	if mesh.get_surface_count() == 0:
		# Nothing to go by: a box of the model's bounds.
		var box := BoxMesh.new()
		box.size = Vector3(radius, height, radius)
		_add_part(mesh, box, Vector3(0.0, height * 0.5, 0.0), height, 0.0, _stand_in_material("solid", Color.GRAY))
	return mesh


static func _trunk_radius(model: Dictionary) -> float:
	for collider: Dictionary in model.get("colliders", []):
		if collider.get("type") == "cylinder":
			return collider.get("radius", 0.25)
	return 0.25


static func _sphere(radius: float, height: float) -> SphereMesh:
	var sphere := SphereMesh.new()
	sphere.radius = radius
	sphere.height = height
	sphere.radial_segments = 14
	sphere.rings = 8
	return sphere


static func _add_collider_shape(mesh: ArrayMesh, collider: Dictionary, height: float, material: Material) -> void:
	var centre: Vector3 = ForestMap.vector(collider.get("center"))
	if collider.get("type") == "box":
		var box := BoxMesh.new()
		box.size = ForestMap.vector(collider.get("size"), Vector3.ONE)
		_add_part(mesh, box, centre, height, 0.0, material, float(collider.get("yaw", 0.0)))
	else:
		var cylinder := CylinderMesh.new()
		cylinder.bottom_radius = collider.get("radius", 0.5)
		cylinder.top_radius = cylinder.bottom_radius
		cylinder.height = collider.get("height", 1.0)
		cylinder.radial_segments = 12
		_add_part(mesh, cylinder, centre, height, 0.0, material)


## Adds a primitive as one surface, with the kit's extra channels: vertex colour (white) and wind
## weights in UV2 (bend rises with height).
static func _add_part(mesh: ArrayMesh, part: PrimitiveMesh, offset: Vector3, height: float, flutter: float,
		material: Material, yaw := 0.0) -> void:
	var arrays: Array = part.get_mesh_arrays()
	var turn := Basis(Vector3.UP, yaw)
	var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var normals: PackedVector3Array = arrays[Mesh.ARRAY_NORMAL]
	for k: int in vertices.size():
		vertices[k] = turn * vertices[k] + offset
		normals[k] = turn * normals[k]
	_add_surface(mesh, vertices, normals, arrays[Mesh.ARRAY_TEX_UV], arrays[Mesh.ARRAY_INDEX], height, flutter, material)


## Five narrow blades in a rosette.
static func _add_blades(mesh: ArrayMesh, radius: float, height: float, material: Material) -> void:
	var vertices := PackedVector3Array()
	var normals := PackedVector3Array()
	var uvs := PackedVector2Array()
	var indices := PackedInt32Array()
	for k: int in 5:
		var angle: float = TAU * k / 5.0
		var out := Vector3(cos(angle), 0.0, sin(angle))
		var side := Vector3(-out.z, 0.0, out.x) * 0.035
		var foot: Vector3 = out * radius * 0.2
		var tip: Vector3 = out * radius * 0.8 + Vector3(0.0, height * (0.75 + 0.25 * (k % 2)), 0.0)
		var first: int = vertices.size()
		vertices.append_array([foot - side, foot + side, foot.lerp(tip, 0.55) + Vector3(0.0, height * 0.12, 0.0) + side * 0.6, tip])
		for i: int in 4:
			normals.append((out * 0.4 + Vector3.UP).normalized())
		uvs.append_array([Vector2(0, 1), Vector2(1, 1), Vector2(1, 0.4), Vector2(0.5, 0)])
		indices.append_array([first, first + 1, first + 2, first, first + 2, first + 3])
	_add_surface(mesh, vertices, normals, uvs, indices, height, 0.5, material)


static func _add_surface(mesh: ArrayMesh, vertices: PackedVector3Array, normals: PackedVector3Array,
		uvs: PackedVector2Array, indices: PackedInt32Array, height: float, flutter: float, material: Material) -> void:
	var weights := PackedVector2Array()
	var colors := PackedColorArray()
	for vertex: Vector3 in vertices:
		var bend: float = clampf(vertex.y / maxf(height, 0.01), 0.0, 1.0)
		weights.append(Vector2(bend, flutter * bend))
		colors.append(Color.WHITE)
	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = vertices
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_TEX_UV] = uvs
	arrays[Mesh.ARRAY_TEX_UV2] = weights
	arrays[Mesh.ARRAY_COLOR] = colors
	arrays[Mesh.ARRAY_INDEX] = indices
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	mesh.surface_set_material(mesh.get_surface_count() - 1, material)


## Stand-ins use plain materials named like the kit's, so that they take the same way as real models.
static func _stand_in_material(material_name: String, color: Color) -> StandardMaterial3D:
	var material := StandardMaterial3D.new()
	material.resource_name = material_name
	material.albedo_color = Color(color, 1.0)
	material.roughness = 0.9
	return material
