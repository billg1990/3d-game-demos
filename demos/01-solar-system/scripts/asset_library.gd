class_name AssetLibrary
extends RefCounted
## Finds optional art by path. Art is made by another team and may be missing, so every caller
## must handle a null result.

const DEFAULT_ROOT := "res://assets/"

## Search root; the developer option --assets-root changes it before the scene is built.
static var root: String = DEFAULT_ROOT


## The texture `textures/<file_name>` under the root, or null when it does not exist.
static func texture(file_name: String) -> Texture2D:
	return _load_texture("textures/" + file_name)


## The panorama for the sky, or null when it does not exist.
static func skybox() -> Texture2D:
	return _load_texture("skybox/starfield.png")


## The 3D model `models/<file_name>`, or null when it does not exist.
static func model(file_name: String) -> PackedScene:
	var path: String = root.path_join("models/" + file_name)
	return load(path) as PackedScene if ResourceLoader.exists(path) else null


static func _load_texture(relative_path: String) -> Texture2D:
	var path: String = root.path_join(relative_path)
	return load(path) as Texture2D if ResourceLoader.exists(path) else null
