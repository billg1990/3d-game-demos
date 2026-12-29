extends Node
## Autoload "DevTools": command-line hooks for tests and screenshots. Does nothing in normal play.
##
## Arguments go after a lone `--` on the Godot command line:
##   --run-script=res://tests/x.gd   run a test script (extends Node) once the current scene is ready
##   --no-hud                        start with the HUD hidden (main scene only)
## Other parts of the game read their own arguments through get_arg()/has_arg(), for example
## --forest-root=res://tests/fixtures/forest/ (ForestLevel) and --character=res://x.glb (CharacterVisual).
## The scene to run can be changed with Godot's own positional argument:
##   godot --path . res://scenes/character_lab.tscn -- --run-script=res://tests/x.gd


func _ready() -> void:
	if has_arg("no-hud") or has_arg("run-script"):
		_after_scene_ready()


## True for `--name` and `--name=value`.
func has_arg(arg_name: String) -> bool:
	for arg: String in OS.get_cmdline_user_args():
		if arg.get_slice("=", 0) == "--" + arg_name:
			return true
	return false


## The value of `--name=value`, or `default`.
func get_arg(arg_name: String, default := "") -> String:
	var prefix: String = "--%s=" % arg_name
	for arg: String in OS.get_cmdline_user_args():
		if arg.begins_with(prefix):
			return arg.trim_prefix(prefix)
	return default


## True when nothing is drawn (--headless): no pictures, no shaders.
func is_headless() -> bool:
	return DisplayServer.get_name() == "headless"


func wait_frames(n: int) -> void:
	for i: int in n:
		await get_tree().process_frame


func wait_physics_frames(n: int) -> void:
	for i: int in n:
		await get_tree().physics_frame


## Saves the next rendered frame as a PNG. Returns false when there is nothing to capture, for
## example under --headless, where waiting for a drawn frame would hang forever.
func capture(path: String) -> bool:
	if is_headless():
		push_error("DevTools.capture: no image under --headless (%s)" % path)
		return false
	await RenderingServer.frame_post_draw
	var image: Image = get_viewport().get_texture().get_image()
	if image == null or image.is_empty():
		push_error("DevTools.capture: the viewport gave no image (%s)" % path)
		return false
	DirAccess.make_dir_recursive_absolute(path.get_base_dir())
	var error: Error = image.save_png(path)
	if error != OK:
		push_error("DevTools.capture: cannot write %s (%s)" % [path, error_string(error)])
	return error == OK


## Ends a test run with exit code 0 or 1.
func finish(ok: bool, message := "") -> void:
	print(("TEST OK " if ok else "TEST FAILED: ") + message)
	get_tree().quit(0 if ok else 1)


## The root node of the running scene (Main in the game), or null while it is still starting.
func main() -> Node:
	return get_tree().current_scene


## Call from the running scene's _exit_tree(). Keeps Godot 4.8 from hanging at exit: the engine
## waits until every worker thread reports "idle", but a thread that looks while background shader
## compilation is still queued is never asked again (seen in 3 of 14 picture runs of demo 01).
## Queuing one empty background task behind that work and waiting for it empties the queue first.
func quit_barrier() -> void:
	var barrier: int = WorkerThreadPool.add_task(_do_nothing, false, "Quit barrier")
	WorkerThreadPool.wait_for_task_completion(barrier)


static func _do_nothing() -> void:
	pass


func _after_scene_ready() -> void:
	while main() == null or not main().is_node_ready():
		await get_tree().process_frame
	if has_arg("no-hud") and main().has_node("HUD"):
		(main().get_node("HUD") as HUD).set_hud_visible(false)
	if has_arg("run-script"):
		_run_script(get_arg("run-script"))


func _run_script(path: String) -> void:
	var script: GDScript = load(path) as GDScript if ResourceLoader.exists(path) else null
	if script == null or not script.can_instantiate():
		finish(false, "cannot load " + path)
		return
	var node := script.new() as Node
	if node == null:
		finish(false, path + " does not extend Node")
		return
	node.name = "Test"
	get_tree().root.add_child(node)
