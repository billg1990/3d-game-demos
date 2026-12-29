extends TestCase
## scene: res://scenes/character_lab.tscn
## Pictures of every character model, as single PNGs in <out>/<model file>/<sheet>_<nn>.png;
## tools/make_contact_sheets.sh joins them, and also runs this for one named character.
## `--character=<file name>` limits the run to one character, `--sheets=clip_,attack` to some sheets.
## Every sheet is a row of moments: phases of a clip, or frames of real play on the treadmill.

## The model from close by, and what the player sees (16:9, as in the game).
const PORTRAIT := Vector2i(320, 400)
const GAME := Vector2i(640, 360)
const PHASES: int = 6

var _lab: CharacterLab
var _visual: CharacterVisual
var _folder: String
var _taken: int = 0


func _ready() -> void:
	_lab = DevTools.main() as CharacterLab
	_visual = _lab.visual
	for i: int in 1 if DevTools.has_arg("character") else _visual.get_character_count():
		_folder = DevTools.get_arg("out").path_join((_visual.get_character_info().file as String).get_file().get_basename())
		await _shoot_model()
		_visual.cycle_character()
	check(_taken > 0, "at least one picture")
	done("%d pictures" % _taken)


func _shoot_model() -> void:
	print("shooting ", _visual.get_character_name())
	await _rest()
	await _look()
	await _clips()
	await _treadmill()
	await _from_behind()
	await _attacks()
	await _jump()
	await _blends()
	await _switch()


## Around the figure, then close: what our finish does to the materials (first with it, then without).
func _look() -> void:
	await _resize(PORTRAIT)
	if _wants("turnaround"):
		for i: int in PHASES:
			var angle: float = TAU * i / PHASES
			_lab.look_from(Vector3(sin(angle) * 3.4, 1.25, cos(angle) * 3.4), Vector3(0.0, 0.92, 0.0), 36.0)
			await _take("turnaround", i)
	if _wants("closeup"):
		var number: int = 0
		for from: Vector3 in [Vector3(1.2, 1.5, 2.2), Vector3(-0.5, 1.7, -2.6)]:
			_lab.look_from(from, Vector3(0.0, 1.1, 0.0), 40.0)
			for rim: bool in [true, false]:
				ModelLook.set_rim(_visual.model, rim)
				await _take("closeup", number)
				number += 1
		ModelLook.set_rim(_visual.model, true)


## Each clip by itself, without the graph. A loop's last picture shows its last frame, which should
## look like the first one.
func _clips() -> void:
	await _resize(PORTRAIT)
	_visual.set_process(false)
	_visual.graph.tree.active = false
	_front_view()
	var player: AnimationPlayer = _visual.character.player
	for clip: StringName in _visual.clips:
		if not _wants("clip_" + clip):
			continue
		player.play(clip)
		for i: int in PHASES:
			player.seek(_visual.clips[clip].length * i / (PHASES - 1) * 0.9999, true)
			await _take("clip_" + clip, i)
	player.stop()
	_visual.graph.tree.active = true
	_visual.set_process(true)


## From the side and low, every third frame: a planted foot must keep its place on the grid.
func _treadmill() -> void:
	await _resize(PORTRAIT)
	var limits: Vector2 = _visual.get_speed_limits()
	for item: Array in [["treadmill_walk", 1.4], ["treadmill_jog", 3.5], ["treadmill_sprint", 5.9]]:
		if not _wants(item[0]):
			continue
		_lab.speed = clampf(item[1], limits.x, limits.y)
		_lab.look_from(Vector3(3.6, 0.9, 0.0), Vector3(0.0, 0.85, 0.0), 36.0)
		await _pass(90)
		await _strip(item[0], PHASES, 3)
	await _rest()


## What the player sees nearly all the time, for the sword above all.
func _from_behind() -> void:
	if not _wants("behind"):
		return
	await _resize(GAME)
	var limits: Vector2 = _visual.get_speed_limits()
	var number: int = 0
	for speed: float in [0.0, 1.4, 3.5, 5.9]:
		_lab.speed = clampf(speed, limits.x, limits.y) if speed > 0.0 else 0.0
		await _pass(90)
		_lab.look_from_game(false)
		await _take("behind", number)
		await _pass(9)
		_lab.look_from_game(true)
		await _take("behind", number + 1)
		number += 2
	await _rest()


## Six moments of each cut from the game's camera, and from the side.
func _attacks() -> void:
	for index: int in _visual.attack_count:
		for view: String in ["centred", "shoulder", "bright", "dark", "side"]:
			var sheet: String = "attack_%d_%s" % [index + 1, view]
			if not _wants(sheet):
				continue
			await _resize(PORTRAIT if view == "side" else GAME)
			_lab.set_backdrop(view if view in ["bright", "dark"] else &"forest")
			_lab.look_from_game(view == "shoulder")
			if view == "side":
				_lab.look_from(Vector3(-3.4, 1.4, 1.6), Vector3(0.0, 1.05, 0.0), 48.0)
			await _pass(150)
			var timing: Dictionary = _visual.get_attack_timing(index)
			_visual.play_attack(index)
			await _pass(maxi(roundi(timing.hit_start * 60.0) - 1, 1))
			await _strip(sheet, 6, maxi(roundi((timing.hit_end - timing.hit_start) * 60.0 / 4.0), 1))
	_lab.set_backdrop(&"forest")
	await _rest()


func _jump() -> void:
	if not _wants("jump"):
		return
	await _resize(PORTRAIT)
	_lab.speed = _visual.get_natural_speed(&"run")
	_lab.look_from(Vector3(4.4, 1.3, 1.2), Vector3(0.0, 1.3, 0.0), 42.0)
	await _pass(90)
	_lab.jump()
	await _strip("jump_running", 9, 5)
	await _rest()


func _blends() -> void:
	await _resize(PORTRAIT)
	var run: float = _visual.get_natural_speed(&"run")
	_front_view()
	if _wants("blend_idle_run"):
		_lab.speed = run
		await _strip("blend_idle_run", PHASES, 3)
	if _wants("blend_run_attack"):
		_lab.speed = run
		await _pass(60)
		_visual.play_attack()
		await _strip("blend_run_attack", PHASES, 5)
	await _rest()


## The last frame of one character and the first two of the next: no rest pose, no jump of the stride.
func _switch() -> void:
	if not _wants("switch"):
		return
	await _resize(GAME)
	_lab.speed = 3.0
	_lab.look_from_game(false)
	await _pass(90)
	await _take("switch", 0)
	_visual.cycle_character()
	await _take("switch", 1)
	await _take("switch", 2)
	for i: int in _visual.get_character_count() - 1:
		_visual.cycle_character()
	await _take("switch", 3)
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


## The first picture after a change of size still shows the old one, so a few are thrown away.
func _resize(size: Vector2i) -> void:
	if get_window().size != size:
		get_window().size = size
		await DevTools.wait_frames(3)


func _strip(sheet: String, count: int, every: int) -> void:
	for i: int in count:
		await _take(sheet, i)
		if every > 1:
			await _pass(every)


func _take(sheet: String, number: int) -> void:
	if await DevTools.capture(_folder.path_join("%s_%02d.png" % [sheet, number])):
		_taken += 1
