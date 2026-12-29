class_name DebugOverlay
extends PanelContainer
## Facts about the running game (key I), arranged so that a screenshot of it answers the first
## questions about speed and about a wrong position or state.

## Seconds between updates: fast enough for speeds, slow enough to read.
const INTERVAL := 0.2

var _player: Player
var _camera_rig: FollowCamera
var _world: GameWorld
var _label: Label = UiStyle.label()
var _since_update: float = INTERVAL
# Frame times are averaged over the interval; the slowest one shows hitches.
var _frames: int = 0
var _slowest: float = 0.0
var _frame_line: String = "FPS -"


func _init() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_label)


func setup(player: Player, camera_rig: FollowCamera, world: GameWorld) -> void:
	_player = player
	_camera_rig = camera_rig
	_world = world


func get_text() -> String:
	return _label.text


## Rewrites the text at once.
func refresh() -> void:
	var window: Window = get_window()
	var screen_scale: float = DisplayServer.screen_get_scale(window.current_screen)
	var at: Vector3 = _player.global_position
	var visual: CharacterVisual = _player.visual
	var legs: Vector2 = visual.get_speed_limits()
	var lines: PackedStringArray = [
		_frame_line,
		"Renderer %s / %s" % [
			RenderingServer.get_current_rendering_method(),
			RenderingServer.get_current_rendering_driver_name(),
		],
		"Adapter %s" % RenderingServer.get_video_adapter_name(),
		"Window %d x %d, screen scale %.1f" % [window.size.x, window.size.y, screen_scale],
		"Quality %s" % _world.get_quality_name(),
		"",
		"State %s, animation %s" % [_player.get_state_name(), visual.get_anim_state()],
		"Speed %.2f m/s, vertical %.2f m/s" % [_player.get_horizontal_speed(), _player.velocity.y],
		"Paces %.2f / %.2f / %.2f m/s, legs %.2f to %.2f" % [
			_player.walk_speed, _player.jog_speed, _player.sprint_speed, legs.x, legs.y,
		],
		"Position %.1f, %.2f, %.1f" % [at.x, at.y, at.z],
		"On floor %s, water depth %.2f m" % [
			"yes" if _player.is_grounded() else "no", _player.get_water_depth(),
		],
		"Camera %.2f m, pitch %.0f deg, sensitivity %.2f" % [
			_camera_rig.get_distance(), rad_to_deg(_camera_rig.pitch), _camera_rig.sensitivity,
		],
		"View %s, shifted %.2f m" % [
			"over the shoulder" if _camera_rig.over_shoulder else "centred", _camera_rig.get_shift(),
		],
		"Character %s" % visual.get_character_name(),
		"Attack style %s" % CharacterVisual.AttackStyle.find_key(visual.attack_style).capitalize(),
	]
	var stats: Dictionary = _world.get_stats()
	if not stats.is_empty():
		lines.append("")
	for key: Variant in stats:
		lines.append("%s: %s" % [str(key).capitalize(), stats[key]])
	_label.text = "\n".join(lines)


func _process(delta: float) -> void:
	_frames += 1
	_slowest = maxf(_slowest, delta)
	_since_update += delta
	if _since_update < INTERVAL or not is_visible_in_tree():
		return
	var average: float = _since_update / _frames
	_frame_line = "FPS %.0f, frame %.1f ms, slowest %.1f ms" % [
		1.0 / average, average * 1000.0, _slowest * 1000.0
	]
	_since_update = 0.0
	_frames = 0
	_slowest = 0.0
	refresh()
