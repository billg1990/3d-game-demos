extends Node3D
## Wires the scene together, sets up the training posts and handles the global keys. Works with any
## GameWorld under the node "World": the forest, or the arena of the tests.

## Where the training posts stand, seen from the start point: degrees to the side, metres away.
const POSTS: Array[Vector2] = [Vector2(-34.0, 5.4), Vector2(3.0, 4.6), Vector2(38.0, 5.8)]

@onready var _world: GameWorld = $World
@onready var _player: Player = $Player
@onready var _camera_rig: FollowCamera = $CameraRig
@onready var _hud: HUD = $HUD


func _ready() -> void:
	StartWindow.fit(get_window())
	# Never fires under --headless, so the line below really means that something was drawn.
	RenderingServer.frame_post_draw.connect(_report_first_frame, CONNECT_ONE_SHOT)
	# Children are ready before their parent, so the world has already built itself here.
	_world.set_quality(Settings.get_value(&"quality", _world.quality))
	_player.setup(_world)
	_camera_rig.setup(_player, _world)
	_hud.setup(_player, _camera_rig, _world)
	_place_posts()


## Runs on every way out and keeps the engine from hanging at exit (see DevTools.quit_barrier).
func _exit_tree() -> void:
	DevTools.quit_barrier()


## One line for the log: which graphics driver and window the player really got.
func _report_first_frame() -> void:
	var size: Vector2i = get_window().size
	print("Forest Warrior: first frame rendered - %s / %s / %s, window %dx%d, screen scale %.1f" % [
		RenderingServer.get_current_rendering_method(),
		RenderingServer.get_current_rendering_driver_name(),
		RenderingServer.get_video_adapter_name(), size.x, size.y,
		DisplayServer.screen_get_scale(get_window().current_screen),
	])


func _place_posts() -> void:
	var group := Node3D.new()
	group.name = "Posts"
	add_child(group)
	var start: Transform3D = _world.get_spawn_transform()
	var bounds: Rect2 = _world.get_bounds().grow(-1.0)
	for spot: Vector2 in POSTS:
		var side: float = deg_to_rad(spot.x)
		var at: Vector3 = start * (Vector3(sin(side), 0.0, cos(side)) * spot.y)
		if not bounds.has_point(Vector2(at.x, at.z)) or _world.get_water_depth(at.x, at.z) > 0.0:
			continue
		at.y = _world.get_ground_height(at.x, at.z)
		var post := TrainingPost.new()
		group.add_child(post)
		post.global_position = at
		# The cross arm faces the start point.
		post.global_rotation.y = atan2(start.origin.x - at.x, start.origin.z - at.z)


func _unhandled_key_input(event: InputEvent) -> void:
	var key := event as InputEventKey
	if key == null or not key.pressed or key.echo:
		return
	if _handle_window_key(key) or _handle_game_key(key):
		get_viewport().set_input_as_handled()


func _handle_window_key(key: InputEventKey) -> bool:
	var is_enter: bool = key.keycode == KEY_ENTER or key.keycode == KEY_KP_ENTER
	if key.keycode == KEY_F11 or (is_enter and key.alt_pressed):
		var window: Window = get_window()
		var is_full: bool = window.mode == Window.MODE_FULLSCREEN
		window.mode = Window.MODE_WINDOWED if is_full else Window.MODE_FULLSCREEN
		return true
	if key.keycode == KEY_Q and key.is_command_or_control_pressed():
		get_tree().quit()
		return true
	return false


func _handle_game_key(key: InputEventKey) -> bool:
	# Leave system shortcuts such as Cmd+C alone.
	if key.is_command_or_control_pressed() or key.alt_pressed:
		return false
	match key.physical_keycode:
		KEY_C:
			# The HUD shows the name when the visual reports the change.
			_player.visual.cycle_character()
		KEY_T:
			_toggle_attack_style()
		KEY_R:
			_player.respawn()
		KEY_G:
			_world.set_quality((_world.quality + 1) % GameWorld.QUALITY_NAMES.size())
			Settings.set_value(&"quality", _world.quality)
			_hud.show_toast("Graphics quality: %s" % _world.get_quality_name())
		_:
			return false
	return true


func _toggle_attack_style() -> void:
	var visual: CharacterVisual = _player.visual
	if visual.attack_style == CharacterVisual.AttackStyle.COMMIT:
		visual.attack_style = CharacterVisual.AttackStyle.UPPER_BODY
		_hud.show_toast("Attack style: keep moving (upper body)")
	else:
		visual.attack_style = CharacterVisual.AttackStyle.COMMIT
		_hud.show_toast("Attack style: commit (whole body)")
