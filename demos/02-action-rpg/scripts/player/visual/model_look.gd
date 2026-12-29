class_name ModelLook
extends RefCounted
## Finishes the materials of a loaded character or weapon. The model's own glTF materials stay; this
## adds what the import leaves out.

## Rim light: a thin sheen where a surface turns away from the camera. It is lit by the scene's own
## lights (StandardMaterial3D's built-in rim), so it is sun-coloured on the sunny side.
const RIM: float = 0.35
const RIM_TINT: float = 0.4

const TEXTURES: Dictionary[BaseMaterial3D.TextureParam, bool] = {  # value: is it a normal map
	BaseMaterial3D.TEXTURE_ALBEDO: false,
	BaseMaterial3D.TEXTURE_METALLIC: false,
	BaseMaterial3D.TEXTURE_ROUGHNESS: false,
	BaseMaterial3D.TEXTURE_AMBIENT_OCCLUSION: false,
	BaseMaterial3D.TEXTURE_EMISSION: false,
	BaseMaterial3D.TEXTURE_NORMAL: true,
}

## Texture as imported -> the same with mipmaps, kept for the run: models come and go with key C.
static var _with_mipmaps: Dictionary[Texture2D, Texture2D] = {}


static func finish(model: Node3D) -> void:
	set_rim(model, true)
	for node: Node in model.find_children("*", "MeshInstance3D", true, false):
		var instance := node as MeshInstance3D
		instance.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
		for surface: int in instance.mesh.get_surface_count():
			var material := instance.mesh.surface_get_material(surface) as BaseMaterial3D
			if material != null:
				_add_mipmaps(material)


## finish() switches it on; off is for comparison pictures.
static func set_rim(model: Node3D, enabled: bool) -> void:
	for node: Node in model.find_children("*", "MeshInstance3D", true, false):
		var mesh: Mesh = (node as MeshInstance3D).mesh
		for surface: int in mesh.get_surface_count():
			var material := mesh.surface_get_material(surface) as BaseMaterial3D
			if material != null:
				material.rim_enabled = enabled
				material.rim = RIM
				material.rim_tint = RIM_TINT


## Textures inside a .glb arrive without mipmaps and would sparkle as soon as the camera backs off.
static func _add_mipmaps(material: BaseMaterial3D) -> void:
	for parameter: BaseMaterial3D.TextureParam in TEXTURES:
		var texture: Texture2D = material.get_texture(parameter)
		if texture == null:
			continue
		if not _with_mipmaps.has(texture):
			_with_mipmaps[texture] = _mipmapped(texture, TEXTURES[parameter])
		material.set_texture(parameter, _with_mipmaps[texture])
	material.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC


static func _mipmapped(texture: Texture2D, is_normal_map: bool) -> Texture2D:
	var image: Image = texture.get_image()
	if image == null or image.is_compressed() or image.has_mipmaps() or image.generate_mipmaps(is_normal_map) != OK:
		return texture
	return ImageTexture.create_from_image(image)
