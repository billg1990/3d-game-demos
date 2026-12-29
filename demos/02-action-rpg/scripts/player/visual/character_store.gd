class_name CharacterStore
extends RefCounted
## Keeps every character that was ever shown, ready to be shown again, and prepares the others ahead
## of time: loading and measuring a model takes far longer than a frame, putting a finished one into
## the scene does not. One character at a time goes through three steps in the background: the engine's
## loader threads read its files, the main thread fetches its vertices and pictures, one per frame,
## and a worker thread builds and measures it.
##
## The price is memory: the textures of all characters stay loaded.

## Model path -> the finished character, or null for a file that does not load.
var _models: Dictionary[String, CharacterModel] = {}
## The character being prepared, the files that are still being read for it, and what is to be fetched.
var _next: CharacterList.Entry
var _reading: PackedStringArray = []
var _scenes: Dictionary[String, PackedScene] = {}
var _to_fetch: Array[Array] = []
var _task: int = -1
var _built: CharacterModel


## The character of `entry`; null when its file does not load. Quick once it is prepared.
func take(entry: CharacterList.Entry) -> CharacterModel:
	if _next != null and _next.path == entry.path:
		finish()
	if not _models.has(entry.path):
		var scene: PackedScene = load(entry.path) as PackedScene
		var sword: PackedScene = load(entry.sword) as PackedScene if ResourceLoader.exists(entry.sword) else null
		_models[entry.path] = CharacterModel.create(entry, scene, sword) if scene != null else null
	return _models[entry.path]


func is_ready(entry: CharacterList.Entry) -> bool:
	return _models.has(entry.path)


## Call once per frame: takes the preparation of `entries` one step further, without waiting for
## anything. False when there is nothing left to do.
func prepare(entries: Array[CharacterList.Entry]) -> bool:
	if _next == null:
		for entry: CharacterList.Entry in entries:
			if not is_ready(entry):
				_start(entry)
				return true
		return false
	if _task >= 0:
		if WorkerThreadPool.is_task_completed(_task):
			finish()
	elif not _reading.is_empty():
		if Array(_reading).all(func(path: String) -> bool:
				return ResourceLoader.load_threaded_get_status(path) != ResourceLoader.THREAD_LOAD_IN_PROGRESS):
			_take_files()
	elif not _to_fetch.is_empty():
		ModelData.fetch(_to_fetch.pop_back())
	else:
		_build()
	return true


## Brings the running preparation to its end. Must be called before the game ends.
func finish() -> void:
	if _next == null:
		return
	if _task < 0:
		_take_files()
		_build()
	WorkerThreadPool.wait_for_task_completion(_task)
	_models[_next.path] = _built
	_task = -1
	_next = null
	_built = null
	_scenes.clear()
	_to_fetch.clear()
	ModelData.drop()


func _start(entry: CharacterList.Entry) -> void:
	_next = entry
	for path: String in [entry.path, entry.sword]:
		if ResourceLoader.exists(path) and ResourceLoader.load_threaded_request(path) == OK:
			_reading.append(path)


## Waits for the files if they are not there yet. The worker does not load them itself, because Godot
## 4.8 leaks an object for every load() on a worker thread and warns about it at exit.
func _take_files() -> void:
	for path: String in _reading:
		_scenes[path] = ResourceLoader.load_threaded_get(path) as PackedScene
		if _scenes[path] != null:
			_to_fetch.append_array(ModelData.needed(_scenes[path]))
	_reading.clear()


## Hands everything to the worker.
func _build() -> void:
	while not _to_fetch.is_empty():
		ModelData.fetch(_to_fetch.pop_back())
	# Of high priority, although nobody is in a hurry: low priority tasks share very few threads (one,
	# on four cores) with the compilation of shaders, which would then have to wait for this one.
	_task = WorkerThreadPool.add_task(_create, true, "Prepare a character")


func _create() -> void:
	var scene: PackedScene = _scenes.get(_next.path)
	_built = CharacterModel.create(_next, scene, _scenes.get(_next.sword)) if scene != null else null
