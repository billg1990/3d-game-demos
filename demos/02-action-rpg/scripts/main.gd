extends Node3D
## Wires the scene together, sets up the training posts and handles the global keys. Works with any
## GameWorld under the node "World": the forest, or the arena of the tests.

## Where the first training posts stand, seen from the start point: degrees to the left, metres away. None
## straight ahead, where the character would hide it in the first view.
## More stand on the spots that the map offers (GameWorld.get_targets()).
const POSTS: Array[Vector2] = [Vector2(-30.0, 5.6), Vector2(14.0, 5.0), Vector2(44.0, 6.0)]
## A post needs this much room around it (metres), and ground no steeper than this (degrees).
const POST_ROOM := 0.6
const POST_SLOPE := 25.0
## If a spot is taken, a post may stand this far away instead (metres).
const POST_NUDGES: Array[float] = [0.0, 0.5, 1.0]

@onready var _world: GameWorld = $World
@onready var _player: Player = $Player
@onready var _camera_rig: FollowCamera = $CameraRig
@onready var _hud: HUD = $HUD

var _posts := Node3D.new()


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


## The posts by the start, then those on the map's own spots.
func _place_posts() -> void:
	_posts.name = "Posts"
	add_child(_posts)
	var start: Transform3D = _world.get_spawn_transform()
	for spot: Vector2 in POSTS:
		var side: float = deg_to_rad(spot.x)
		var at: Vector3 = start * (Vector3(sin(side), 0.0, cos(side)) * spot.y)
		# The cross arm faces the start point.
		_place_post(at, atan2(start.origin.x - at.x, start.origin.z - at.z))
	for target: Dictionary in _world.get_targets():
		_place_post(target.position as Vector3, target.yaw as float)


func _place_post(wanted: Vector3, yaw: float) -> void:
	var at: Vector3 = find_post_spot(wanted)
	if at == Vector3.INF:
		print("Main: no room for a training post at (%.1f, %.1f)" % [wanted.x, wanted.z])
		return
	var post := TrainingPost.new()
	_posts.add_child(post)
	post.global_position = at
	post.global_rotation.y = yaw


## A place on the ground for a training post at `wanted` or close to it, or Vector3.INF.
func find_post_spot(wanted: Vector3) -> Vector3:
	for distance: float in POST_NUDGES:
		for i: int in 8 if distance > 0.0 else 1:
			var at: Vector3 = wanted + Vector3(0.0, 0.0, distance).rotated(Vector3.UP, i * TAU / 8.0)
			at.y = _world.get_ground_height(at.x, at.z)
			if _is_free(at):
				return at
	return Vector3.INF


func _is_free(at: Vector3) -> bool:
	if not _world.get_bounds().grow(-1.0).has_point(Vector2(at.x, at.z)):
		return false
	if _world.get_water_depth(at.x, at.z) > 0.0:
		return false
	if _world.get_ground_normal(at.x, at.z).angle_to(Vector3.UP) > deg_to_rad(POST_SLOPE):
		return false
	var space: PhysicsDirectSpaceState3D = get_world_3d().direct_space_state
	# Trunks and boulders, from above the highest ground that such a slope can bring under it.
	var room := CylinderShape3D.new()
	room.radius = POST_ROOM
	room.height = TrainingPost.HEIGHT
	var query := PhysicsShapeQueryParameters3D.new()
	query.shape = room
	query.collision_mask = Player.LAYER_WORLD
	query.transform.origin = at + Vector3.UP * (0.4 + room.height * 0.5)
	if not space.intersect_shape(query, 1).is_empty():
		return false
	# Lower things stand out from the ground.
	for i: int in 5:
		var foot := Vector3(0.0, 0.0, 0.3).rotated(Vector3.UP, i * TAU / 4.0) if i < 4 else Vector3.ZERO
		var from: Vector3 = at + foot + Vector3.UP
		var line := PhysicsRayQueryParameters3D.create(from, from + Vector3.DOWN * 2.0, Player.LAYER_WORLD)
		var hit: Dictionary = space.intersect_ray(line)
		if hit.is_empty() or hit.position.y > _world.get_ground_height(from.x, from.z) + 0.1:
			return false
	return true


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
