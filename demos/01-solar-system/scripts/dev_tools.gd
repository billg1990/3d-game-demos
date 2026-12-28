extends Node
## Autoload "DevTools": command-line hooks for tests and screenshots. Does nothing in normal play.
##
## Arguments go after a lone `--` on the Godot command line:
##   --run-script=res://tests/x.gd   run a test script (extends Node) once the game is ready
##   --sim-date=YYYY-MM-DD           fixed start date (12:00 UTC), for repeatable pictures
##   --paused                        start paused
##   --no-hud                        start with the HUD hidden
##   --assets-root=res://some/dir/   look for art there instead of res://assets/


func _ready() -> void:
	# Autoloads are ready before the main scene, so these settings apply while it is built.
	AssetLibrary.root = get_arg("assets-root", AssetLibrary.DEFAULT_ROOT)
	var date: PackedStringArray = get_arg("sim-date").split("-")
	if date.size() == 3:
		SimClock.set_date(date[0].to_int(), date[1].to_int(), date[2].to_int())
	if has_arg("paused"):
		SimClock.paused = true
	if has_arg("no-hud") or has_arg("run-script"):
		_after_main_ready()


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


func wait_frames(n: int) -> void:
	for i: int in n:
		await get_tree().process_frame


## Saves the next rendered frame as a PNG. Returns false when there is nothing to capture, for
## example under --headless, where waiting for a drawn frame would hang forever.
func capture(path: String) -> bool:
	if DisplayServer.get_name() == "headless":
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


## The Main node, or null while the game is still starting.
func main() -> Node:
	return get_tree().current_scene


func _after_main_ready() -> void:
	while main() == null or not main().is_node_ready():
		await get_tree().process_frame
	if has_arg("no-hud"):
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
