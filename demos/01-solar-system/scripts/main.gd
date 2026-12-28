extends Node3D
## Wires the scene together and handles the global keys (time, orbit lines, window).

@onready var _system: SolarSystem = $SolarSystem
@onready var _camera_rig: CameraRig = $CameraRig
@onready var _hud: HUD = $HUD
@onready var _world: WorldEnvironment = $WorldEnvironment


func _ready() -> void:
	StartWindow.fit(get_window())
	# Never fires under --headless, so the line below really means that something was drawn.
	RenderingServer.frame_post_draw.connect(_report_first_frame, CONNECT_ONE_SHOT)
	# Children are ready before their parent, so SolarSystem has already built itself here.
	_world.environment = SpaceEnvironment.build(_system.settings)
	_camera_rig.setup(_system)
	_hud.setup(_system, _camera_rig)


## Runs on every way out (quit key, closing the window, --quit-after) and keeps the engine from
## hanging while it shuts down. Godot 4.8 waits at exit until every worker thread reports "idle", but
## a thread that looks while background shader compilation is still queued is never asked again, so
## the wait never ends (seen in 3 of 14 test runs here). Queuing one empty background task behind that
## work and waiting for it means the queue is empty before the engine looks.
func _exit_tree() -> void:
	var barrier: int = WorkerThreadPool.add_task(_do_nothing, false, "Quit barrier")
	WorkerThreadPool.wait_for_task_completion(barrier)


static func _do_nothing() -> void:
	pass


## One line for the log: which graphics driver and window the player really got.
func _report_first_frame() -> void:
	var size: Vector2i = get_window().size
	print("Solar System: first frame rendered - %s / %s / %s, window %dx%d, screen scale %.1f" % [
		RenderingServer.get_current_rendering_method(),
		RenderingServer.get_current_rendering_driver_name(),
		RenderingServer.get_video_adapter_name(), size.x, size.y,
		DisplayServer.screen_get_scale(get_window().current_screen),
	])


func _unhandled_key_input(event: InputEvent) -> void:
	var key := event as InputEventKey
	if key == null or not key.pressed or key.echo:
		return
	if _handle_window_key(key) or _handle_game_key(key):
		get_viewport().set_input_as_handled()


func _handle_window_key(key: InputEventKey) -> bool:
	var is_enter: bool = key.keycode == KEY_ENTER or key.keycode == KEY_KP_ENTER
	if key.keycode == KEY_F11 or (is_enter and key.alt_pressed):
		_toggle_fullscreen()
		return true
	if key.keycode == KEY_Q and key.is_command_or_control_pressed():
		get_tree().quit()
		return true
	return false


func _handle_game_key(key: InputEventKey) -> bool:
	# Leave system shortcuts such as Cmd+R alone.
	if key.is_command_or_control_pressed() or key.alt_pressed:
		return false
	# Symbols are matched by what is printed on the key, letters by position, so that both work on
	# non-US keyboards.
	match key.keycode:
		KEY_SPACE:
			SimClock.toggle_pause()
			return true
		KEY_PERIOD, KEY_EQUAL, KEY_PLUS, KEY_GREATER:
			SimClock.faster()
			return true
		KEY_COMMA, KEY_MINUS, KEY_LESS:
			SimClock.slower()
			return true
	match key.physical_keycode:
		KEY_R:
			SimClock.reset_to_now()
			return true
		KEY_O:
			_system.set_orbits_visible(not _system.orbits_visible)
			return true
	return false


func _toggle_fullscreen() -> void:
	var window: Window = get_window()
	window.mode = (
		Window.MODE_WINDOWED if window.mode == Window.MODE_FULLSCREEN else Window.MODE_FULLSCREEN
	)
