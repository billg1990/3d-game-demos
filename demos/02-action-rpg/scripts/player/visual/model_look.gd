class_name ModelLook
extends RefCounted
## Finishes a loaded character or weapon for this game. The model's own glTF materials stay as their
## authors made them; this adds what the import leaves out and what the game's light needs.

## Render layers of everything that belongs to the character: 1 (the world) and 2 ("character", which
## the camera's fill light is limited to).
const LAYERS: int = 0b11
## Rim light: a thin sheen where a surface turns away from the camera. It is lit by the scene's own
## lights (StandardMaterial3D's built-in rim), so it is sun-coloured on the sunny side.
## Mostly in the colour of the surface itself, or red cloth turns pink.
const RIM: float = 0.25
const RIM_TINT: float = 0.7
const DONE: StringName = &"model_look_done"

const TEXTURES: Dictionary[BaseMaterial3D.TextureParam, bool] = {  # value: is it a normal map
	BaseMaterial3D.TEXTURE_ALBEDO: false,
	BaseMaterial3D.TEXTURE_METALLIC: false,
	BaseMaterial3D.TEXTURE_ROUGHNESS: false,
	BaseMaterial3D.TEXTURE_AMBIENT_OCCLUSION: false,
	BaseMaterial3D.TEXTURE_EMISSION: false,
	BaseMaterial3D.TEXTURE_NORMAL: true,
}

## Characters are prepared on a worker thread and share the sword and its material.
static var _lock := Mutex.new()


static func finish(model: Node3D) -> void:
	for node: Node in [model] + model.find_children("*", "MeshInstance3D", true, false):
		var instance := node as MeshInstance3D
		if instance == null:
			continue
		instance.layers = LAYERS
		instance.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
		for surface: int in instance.mesh.get_surface_count():
			var material := instance.mesh.surface_get_material(surface) as BaseMaterial3D
			if material == null:
				continue
			# A material belongs to the imported file and is shared by all its instances: once is enough.
			_lock.lock()
			if not material.has_meta(DONE):
				material.set_meta(DONE, true)
				_add_mipmaps(material)
				_add_rim(material, true)
			_lock.unlock()


## finish() switches it on; off is for comparison pictures.
static func set_rim(model: Node3D, enabled: bool) -> void:
	for node: Node in model.find_children("*", "MeshInstance3D", true, false):
		var mesh: Mesh = (node as MeshInstance3D).mesh
		for surface: int in mesh.get_surface_count():
			var material := mesh.surface_get_material(surface) as BaseMaterial3D
			if material != null:
				_add_rim(material, enabled)


static func _add_rim(material: BaseMaterial3D, enabled: bool) -> void:
	material.rim_enabled = enabled
	material.rim = RIM
	material.rim_tint = RIM_TINT


## The textures that finish() will have to read and copy.
static func unfinished_textures(material: Material) -> Array[Texture2D]:
	var textures: Array[Texture2D] = []
	if material is BaseMaterial3D and not material.has_meta(DONE):
		for parameter: BaseMaterial3D.TextureParam in TEXTURES:
			var texture: Texture2D = (material as BaseMaterial3D).get_texture(parameter)
			if texture != null and not texture.has_mipmaps() and not texture in textures:
				textures.append(texture)
	return textures


## Textures inside a .glb arrive without mipmaps and would sparkle as soon as the camera backs off.
static func _add_mipmaps(material: BaseMaterial3D) -> void:
	# One picture often serves several parameters (occlusion, roughness and metal in one).
	var finished: Dictionary[Texture2D, Texture2D] = {}
	for parameter: BaseMaterial3D.TextureParam in TEXTURES:
		var texture: Texture2D = material.get_texture(parameter)
		if texture == null:
			continue
		if not finished.has(texture):
			finished[texture] = _mipmapped(texture, TEXTURES[parameter])
		material.set_texture(parameter, finished[texture])
	material.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC


static func _mipmapped(texture: Texture2D, is_normal_map: bool) -> Texture2D:
	if texture.has_mipmaps():
		return texture
	var image: Image = ModelData.image(texture)
	if image == null or image.is_compressed() or image.has_mipmaps() or image.generate_mipmaps(is_normal_map) != OK:
		return texture
	return ImageTexture.create_from_image(image)
