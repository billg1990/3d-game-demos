class_name WaterBuilder
extends RefCounted
## The river's surface: the kit's ribbon mesh when there is one, else one plane at the water level
## that the ground hides everywhere but in the river bed.


## The water, or null for a map without any.
static func build(map: ForestMap) -> MeshInstance3D:
	if not map.has_water:
		return null
	var node := MeshInstance3D.new()
	node.name = "Water"
	node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	node.position.y = map.water_level
	var ribbon: Mesh = _ribbon(map)
	if ribbon != null:
		node.mesh = ribbon
	else:
		var plane := PlaneMesh.new()
		plane.size = Vector2(map.size_m, map.size_m)
		node.mesh = plane
	node.material_override = _material(map, ribbon != null)
	return node


static func _ribbon(map: ForestMap) -> Mesh:
	var surface: Dictionary = map.water.get("surface", {})
	var scene: PackedScene = KitFiles.scene(map, surface.get("file", ""))
	if scene == null:
		return null
	var root: Node = scene.instantiate()
	var node := root.find_child(surface.get("node", ""), true, false) as MeshInstance3D
	if node == null and root is MeshInstance3D and root.name == surface.get("node", ""):
		node = root
	var mesh: Mesh = node.mesh if node != null else null
	if mesh == null:
		push_error("%s%s has no mesh node \"%s\"" % [map.root, surface.file, surface.get("node", "")])
	root.free()
	return mesh


static func _material(map: ForestMap, is_ribbon: bool) -> ShaderMaterial:
	var look: Dictionary = map.water.get("appearance", {})
	var river: Dictionary = map.water.get("river", {})
	var material := ShaderMaterial.new()
	material.shader = load("res://shaders/water.gdshader")
	material.set_shader_parameter(&"depth_map", _depth_texture(map))
	material.set_shader_parameter(&"world_size", map.size_m)
	material.set_shader_parameter(&"map_samples", float(map.samples))
	material.set_shader_parameter(&"shallow_color", ForestMap.color(look, "shallow_color", Color("#5fa39a")))
	material.set_shader_parameter(&"deep_color", ForestMap.color(look, "deep_color", Color("#1f4d55")))
	material.set_shader_parameter(&"foam_color", ForestMap.color(look, "foam_color", Color("#eef6f2")))
	material.set_shader_parameter(&"depth_fade_m", look.get("depth_fade_m", 1.0))
	material.set_shader_parameter(&"opacity_shallow", look.get("opacity_shallow", 0.35))
	material.set_shader_parameter(&"opacity_deep", look.get("opacity_deep", 0.9))
	material.set_shader_parameter(&"roughness", look.get("roughness", 0.08))
	material.set_shader_parameter(&"foam_width_m", look.get("foam_shore_width_m", 0.35))
	material.set_shader_parameter(&"flow_speed", river.get("flow_speed_mps", 0.6))
	material.set_shader_parameter(&"is_ribbon", is_ribbon)
	material.set_shader_parameter(&"ribbon_width_m", _ribbon_width(river.get("points", [])))
	material.set_shader_parameter(&"flow_direction", _flow_direction(river.get("points", [])))
	var ripples: Texture2D = KitFiles.texture(map, look.get("normal_map", ""))
	if ripples != null:
		material.set_shader_parameter(&"ripple_tile_m", look.get("normal_tile_m", 3.0))
	else:
		var image: Image = KitFiles.noise(256, 9, 0.02)
		image.bump_map_to_normal_map(12.0)
		image.generate_mipmaps()
		ripples = ImageTexture.create_from_image(image)
	material.set_shader_parameter(&"ripple_map", ripples)
	return material


## Water depth of every grid point, below 0 on land. Half floats, because not every graphics chip
## filters 32-bit ones; they are good to a millimetre near the water level.
static func _depth_texture(map: ForestMap) -> ImageTexture:
	var depths := PackedFloat32Array()
	depths.resize(map.heights.size())
	for k: int in depths.size():
		depths[k] = map.water_level - map.heights[k]
	var image := Image.create_from_data(map.samples, map.samples, false, Image.FORMAT_RF, depths.to_byte_array())
	image.convert(Image.FORMAT_RH)
	return ImageTexture.create_from_image(image)


## Overall direction of the river on the map (x, z), for the plane, which has no flow of its own.
static func _flow_direction(points: Array) -> Vector2:
	if points.size() < 2:
		return Vector2.RIGHT
	var first: Array = points[0]
	var last: Array = points[-1]
	return Vector2(last[0] - first[0], last[1] - first[1]).normalized()


## Mean width of the river, to give the ripples the same size across the ribbon as along it.
static func _ribbon_width(points: Array) -> float:
	var total: float = 0.0
	for point: Array in points:
		total += 2.0 * float(point[2])
	return total / points.size() if not points.is_empty() else 9.0
