class_name FoliageKinds
extends RefCounted
## The one material of all merged plants (foliage_merged.gdshader): collects what differs from kind to
## kind (texture, colour, movement, distances) into the shader's tables, so that a whole map cell of
## different plants is a single draw call. A kind is one surface of one model.

## Size of the tables in the shader.
const MAX_KINDS := 32

## Levels of detail of a merged plant. Trees near the camera have one more, see NearTrees.
enum Level { ONLY, MIDDLE, FAR }

var material: ShaderMaterial = null

## One entry per kind: model, source (the imported material), cutout, motion (sway, flutter, reaction),
## fade_out_m (0 = never), level, lod_from_m (map distance at which MIDDLE follows the detailed level,
## 0 = there is none), is_cover.
var _kinds: Array[Dictionary] = []


## Registers a kind and returns its number.
func add(model_id: String, model: Dictionary, source: BaseMaterial3D, level: Level, lod_from_m := 0.0) -> int:
	if _kinds.size() == MAX_KINDS:
		push_error("The map has more than %d kinds of plants; %s looks like the last one" % [MAX_KINDS, model_id])
		return MAX_KINDS - 1
	_kinds.append({
		"model": model_id, "source": source, "cutout": ModelLibrary.is_cutout(source),
		"motion": ModelLibrary.motion(model),
		"fade_out_m": model.cull_distance_m if model.get("cull_distance_m") != null else 0.0,
		"level": level, "lod_from_m": lod_from_m, "is_cover": model.get("category", "") == PlantBatches.COVER,
	})
	return _kinds.size() - 1


## Makes the material once all kinds are known. `library` provides the pictures.
func finish(library: ModelLibrary) -> void:
	var images: Array[Image] = []
	var layers: Dictionary = {}
	var colors := PackedColorArray()
	for kind: Dictionary in _kinds:
		var source: BaseMaterial3D = kind.source
		var image: Image = library.image(source.albedo_texture)
		if not layers.has(image):
			layers[image] = images.size()
			images.append(image)
		kind["layer"] = layers[image]
		kind["cutoff"] = source.alpha_scissor_threshold if kind.cutout else 0.0
		colors.append(Color(source.albedo_color, source.roughness))
	if images.is_empty():
		return
	material = ShaderMaterial.new()
	material.shader = load("res://shaders/foliage_merged.gdshader")
	material.set_shader_parameter(&"albedo_maps", _array_of(images))
	colors.resize(MAX_KINDS)
	material.set_shader_parameter(&"kind_color", colors)


## Writes the preset's distances and densities into the tables.
func apply_preset(preset: Dictionary) -> void:
	if material == null:
		return
	var motions := PackedVector4Array()
	var looks := PackedVector3Array()
	var ranges := PackedVector2Array()
	for kind: Dictionary in _kinds:
		var motion: Vector3 = kind.motion
		motions.append(Vector4(motion.x, motion.y, motion.z, fade_out(kind, preset)))
		looks.append(Vector3(kind.layer, kind.cutoff, preset.cover_share if kind.is_cover else 1.0))
		ranges.append(level_range(kind, preset))
	motions.resize(MAX_KINDS)
	looks.resize(MAX_KINDS)
	ranges.resize(MAX_KINDS)
	material.set_shader_parameter(&"kind_motion", motions)
	material.set_shader_parameter(&"kind_look", looks)
	material.set_shader_parameter(&"kind_range", ranges)


## Distance at which a plant has shrunk to nothing under a preset; 0 = never.
static func fade_out(kind: Dictionary, preset: Dictionary) -> float:
	return float(kind.fade_out_m) * float(preset.cover_reach)


## Distances at which a level begins and ends (0 = open on that side).
static func level_range(kind: Dictionary, preset: Dictionary) -> Vector2:
	match kind.level:
		Level.MIDDLE:
			return Vector2(float(kind.lod_from_m) * float(preset.lod_reach), preset.far_trees_m)
		Level.FAR:
			return Vector2(preset.far_trees_m, 0.0)
	return Vector2.ZERO


## Kinds of a model, for tests.
func of_model(model_id: String) -> Array[Dictionary]:
	return _kinds.filter(func(kind: Dictionary) -> bool: return kind.model == model_id)


## All layers of a texture array have one size: smaller pictures are enlarged to the largest.
static func _array_of(images: Array[Image]) -> Texture2DArray:
	var size := Vector2i.ONE
	for image: Image in images:
		size = size.max(image.get_size())
	var layers: Array[Image] = []
	for image: Image in images:
		if image.get_size() != size:
			image = image.duplicate()
			image.resize(size.x, size.y, Image.INTERPOLATE_BILINEAR)
			image.generate_mipmaps()
		layers.append(image)
	var array := Texture2DArray.new()
	array.create_from_images(layers)
	return array
