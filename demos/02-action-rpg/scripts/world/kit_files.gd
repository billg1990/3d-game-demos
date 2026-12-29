class_name KitFiles
extends RefCounted
## Loads the optional files of a forest kit. Models and textures arrive one by one, so a missing file
## is normal and silent (the caller uses a stand-in); a file that is there but does not load is an error.


## The texture at `path` (relative to the kit's folder), or null when the kit does not have it.
static func texture(map: ForestMap, path: String) -> Texture2D:
	return _load(map, path) as Texture2D


## The scene of a .glb file of the kit, or null when the kit does not have it.
static func scene(map: ForestMap, path: String) -> PackedScene:
	return _load(map, path) as PackedScene


## Seamless greyscale noise, the same on every run. `frequency` is in cycles per pixel.
static func noise(size: int, noise_seed: int, frequency: float) -> Image:
	var source := FastNoiseLite.new()
	source.seed = noise_seed
	source.frequency = frequency
	source.fractal_octaves = 4
	var image: Image = source.get_seamless_image(size, size)
	image.generate_mipmaps()
	return image


static func _load(map: ForestMap, path: String) -> Resource:
	if path.is_empty() or map.root.is_empty():
		return null
	var full: String = map.root + path
	# An exported game holds only the imported form, a fresh checkout only the source file.
	if not ResourceLoader.exists(full):
		if FileAccess.file_exists(full):
			push_error("%s exists but is not imported (run godot --headless --import)" % full)
		return null
	var resource: Resource = load(full)
	if resource == null:
		push_error("%s exists but cannot be loaded" % full)
	return resource
