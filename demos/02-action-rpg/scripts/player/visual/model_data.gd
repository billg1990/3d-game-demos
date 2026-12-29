class_name ModelData
extends RefCounted
## Vertices and pictures of model files, fetched from the rendering server ahead of time.
##
## Only the main thread may fetch them. A worker thread that asks the rendering server has to wait for
## the main thread, and Godot's main thread itself waits for worker threads (to compile a shader, for
## example): with few processor cores both then wait for each other and the game hangs for good.

## What was fetched and not dropped yet. Written by the main thread, and never while a worker reads it.
static var _fetched: Dictionary[String, Variant] = {}


## Everything `scene`, a loaded model file, will be asked for: pass each to fetch().
static func needed(scene: PackedScene) -> Array[Array]:
	var items: Array[Array] = []
	var state: SceneState = scene.get_state()
	for node: int in state.get_node_count():
		for property: int in state.get_node_property_count(node):
			var value: Variant = state.get_node_property_value(node, property)
			if not value is Mesh:
				continue
			var mesh: Mesh = value
			for surface: int in mesh.get_surface_count():
				items.append([mesh, surface])
				for texture: Texture2D in ModelLook.unfinished_textures(mesh.surface_get_material(surface)):
					items.append([texture, -1])
	return items


## Main thread only. Takes up to a few milliseconds on a real graphics card.
static func fetch(item: Array) -> void:
	var key: String = _key(item[0], item[1])
	if not _fetched.has(key):
		_fetched[key] = _read(item)


## Call when no worker is running any more.
static func drop() -> void:
	_fetched.clear()


static func arrays(mesh: Mesh, surface: int) -> Array:
	return _look_up([mesh, surface])


static func image(texture: Texture2D) -> Image:
	return _look_up([texture, -1])


static func _look_up(item: Array) -> Variant:
	var key: String = _key(item[0], item[1])
	if _fetched.has(key):
		return _fetched[key]
	if OS.get_thread_caller_id() != OS.get_main_thread_id():
		push_error("ModelData: %s was not fetched before the worker needed it; this can hang the game" % key)
	return _read(item)


static func _read(item: Array) -> Variant:
	return (item[0] as Mesh).surface_get_arrays(item[1]) if item[0] is Mesh else (item[0] as Texture2D).get_image()


static func _key(resource: Resource, surface: int) -> String:
	return "%d/%d" % [resource.get_instance_id(), surface]
