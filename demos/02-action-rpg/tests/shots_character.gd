extends TestCase
## scene: res://scenes/character_lab.tscn
## Pictures of every character model, as single PNGs in <out>/<model>/<sheet>_<nn>.png;
## tools/make_contact_sheets.sh joins them. `--models=1,2` and `--sheets=clip_,attack` limit the run.
## Every sheet is a row of moments: phases of a clip, or frames of real play on the treadmill.

const PICTURE := Vector2i(400, 500)
const PHASES: int = 8

var _lab: CharacterLab
var _visual: CharacterVisual
var _folder: String
var _taken: int = 0


func _ready() -> void:
	_lab = DevTools.main() as CharacterLab
	_visual = _lab.visual
	get_window().size = PICTURE
	var models: String = DevTools.get_arg("models")
	for i: int in _visual.get_character_count():
		if models.is_empty() or str(i + 1) in models.split(","):
			_folder = DevTools.get_arg("out").path_join("%d_%s" % [i + 1, _visual.get_character_name().to_snake_case().replace(" ", "_")])
			await _shoot_model()
		_visual.cycle_character()
	check(_taken > 0, "at least one picture")
	done("%d pictures" % _taken)


func _shoot_model() -> void:
	print("shooting ", _visual.get_character_name())
	await _rest()
	await _clips()
	await _turnaround()
	await _treadmill()
	await _jump()
	await _attacks()
	await _blends()


## Each clip by itself, without the graph. A loop's last picture shows its last frame, which should
## look like the first one.
func _clips() -> void:
	_visual.set_process(false)
	_visual.graph.tree.active = false
	_front_view()
	for clip: StringName in _visual.clips:
		if not _wants("clip_" + clip):
			continue
		_visual.animation_player.play(clip)
		for i: int in PHASES:
			_visual.animation_player.seek(_visual.clips[clip].length * i / (PHASES - 1) * 0.9999, true)
			await _take("clip_" + clip, i)
	_visual.animation_player.stop()
	_visual.graph.tree.active = true
	_visual.set_process(true)


func _turnaround() -> void:
	if not _wants("turnaround"):
		return
	for i: int in PHASES:
		var angle: float = TAU * i / PHASES
		_lab.look_from(Vector3(sin(angle) * 3.4, 1.25, cos(angle) * 3.4), Vector3(0.0, 0.92, 0.0), 36.0)
		await _take("turnaround", i)
	_lab.look_from(Vector3(0.7, 1.5, 1.3), Vector3(0.0, 1.25, 0.0), 40.0)
	await _take("closeup", 0)
	_lab.look_from(Vector3(-0.5, 1.7, -4.0), Vector3(-0.2, 1.1, 0.0), 40.0)
	await _take("closeup", 1)
	ModelLook.set_rim(_visual.model, false)
	await _take("closeup", 2)
	_lab.look_from(Vector3(1.2, 1.5, 2.6), Vector3(0.0, 1.1, 0.0), 40.0)
	await _take("closeup", 3)
	ModelLook.set_rim(_visual.model, true)
	await _take("closeup", 4)


## From the side and low, every third frame: a planted foot must keep its place on the grid.
func _treadmill() -> void:
	var walk: float = _visual.get_natural_speed(&"walk")
	var run: float = _visual.get_natural_speed(&"run")
	for item: Array in [["treadmill_walk", walk], ["treadmill_between", (walk + run) * 0.5], ["treadmill_run", run]]:
		if not _wants(item[0]):
			continue
		_lab.speed = item[1]
		_lab.look_from(Vector3(3.6, 0.9, 0.0), Vector3(0.0, 0.85, 0.0), 36.0)
		await _pass(90)
		await _strip(item[0], PHASES, 3)
	await _rest()


func _jump() -> void:
	if not _wants("jump"):
		return
	for item: Array in [["jump_standing", 0.0], ["jump_running", _visual.get_natural_speed(&"run")]]:
		_lab.speed = item[1]
		_lab.look_from(Vector3(4.4, 1.3, 1.2), Vector3(0.0, 1.3, 0.0), 42.0)
		await _pass(90)
		await _strip(item[0], 1, 1)
		_lab.jump()
		await _strip(item[0], 15, 3, 1)
	await _rest()


func _attacks() -> void:
	for index: int in _visual.attack_count:
		var timing: Dictionary = _visual.get_attack_timing(index)
		for item: Array in [["side", Vector3(-3.4, 1.4, 1.6)], ["game", Vector3(0.0, 2.4, -4.0)]]:
			var sheet: String = "attack_%d_%s" % [index + 1, item[0]]
			if not _wants(sheet):
				continue
			_lab.look_from(item[1], Vector3(0.0, 1.05, 0.0), 48.0)
			await _pass(150)
			_visual.play_attack(index)
			await _pass(maxi(int(timing.hit_start * 60.0) - 6, 1))
			await _strip(sheet, 16, 1)
	await _rest()


func _blends() -> void:
	var run: float = _visual.get_natural_speed(&"run")
	_front_view()
	if _wants("blend_idle_run"):
		await _pass(60)
		_lab.speed = run
		await _strip("blend_idle_run", 12, 2)
	if _wants("blend_run_idle"):
		_lab.speed = run
		await _pass(60)
		_lab.speed = 0.0
		await _strip("blend_run_idle", 12, 2)
	if _wants("blend_run_attack"):
		_lab.speed = run
		await _pass(60)
		_visual.play_attack()
		await _strip("blend_run_attack", 12, 3)
	if _wants("blend_run_land"):
		_lab.speed = run
		await _pass(60)
		_lab.jump()
		while _lab.height > 0.25 or _lab.velocity_y >= 0.0:
			await _pass(1)
		await _strip("blend_run_land", 12, 3)
	await _rest()


func _wants(sheet: String) -> bool:
	var only: String = DevTools.get_arg("sheets")
	if only.is_empty():
		return true
	for part: String in only.split(","):
		if sheet.contains(part):
			return true
	return false


func _front_view() -> void:
	_lab.look_from(Vector3(1.9, 1.35, 3.1), Vector3(0.0, 0.95, 0.0), 40.0)


func _rest() -> void:
	_visual.cancel_attack()
	_lab.speed = 0.0
	await _pass(90)


## Lets the game run on. Nothing is drawn meanwhile, which makes the run several times faster;
## logic and poses do not notice.
func _pass(frames: int) -> void:
	RenderingServer.render_loop_enabled = false
	await DevTools.wait_frames(frames)
	RenderingServer.render_loop_enabled = true


func _strip(sheet: String, count: int, every: int, first: int = 0) -> void:
	for i: int in count:
		await _take(sheet, first + i)
		if every > 1:
			await _pass(every)


func _take(sheet: String, number: int) -> void:
	if await DevTools.capture(_folder.path_join("%s_%02d.png" % [sheet, number])):
		_taken += 1
