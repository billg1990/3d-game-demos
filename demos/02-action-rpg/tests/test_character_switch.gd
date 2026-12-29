extends TestCase
## scene: res://scenes/character_lab.tscn
## Key C must not stall the game: characters are prepared in the background, unseen, and a switch then
## costs next to nothing. The times are printed; the checks allow for a very busy machine.
## With a window the drawing itself takes its time, so the length of an ordinary frame is taken off.
## `--cold` measures switches that come before anything was prepared, for comparison.

## The Player calls update_motion() 60 times a second, so a switch should fit into one such frame.
const GOOD_MS: float = 30.0
const LIMIT_MS: float = 120.0

var _lab: CharacterLab
var _visual: CharacterVisual


func _ready() -> void:
	_lab = DevTools.main() as CharacterLab
	_visual = _lab.visual
	_lab.speed = 2.0
	if DevTools.has_arg("cold"):
		done("switches without preparation: " + await _switches(1, 0.0))
		return
	await DevTools.wait_frames(20)
	check(not _visual.is_everything_ready() or _visual.get_character_count() == 1, "nothing is prepared in the first moments")
	var quiet: PackedFloat32Array = await _frames(30)
	var busy: PackedFloat32Array = []
	var patience: int = Time.get_ticks_msec() + 120_000
	while not _visual.is_everything_ready() and Time.get_ticks_msec() < patience:
		busy.append_array(await _frames(5))
	check(_visual.is_everything_ready(), "all characters are prepared")
	quiet.sort()
	busy.sort()
	var note: String = "frames before / during the preparation: median %.1f / %.1f ms, longest %.1f / %.1f ms; " % [
			_middle(quiet), _middle(busy), quiet[-1], busy[-1]]
	for node: Node in _visual.get_children():
		check(node == _visual.model or not node is Node3D or node.find_children("*", "Skeleton3D", true, false).is_empty(),
				"only the active character is in the scene")
	var text: String = await _switches(3, _middle(quiet))
	done(note + "prepared switches: " + text)


## Goes round all characters; `ordinary` is the length of a frame without a switch. Returns the times of the whole frames in which they changed.
func _switches(rounds: int, ordinary: float) -> String:
	var times: PackedFloat32Array = []
	var calls: PackedFloat32Array = []
	for i: int in rounds * _visual.get_character_count():
		await DevTools.wait_frames(10)
		var began: int = Time.get_ticks_usec()
		_visual.cycle_character()
		calls.append((Time.get_ticks_usec() - began) / 1000.0)
		_check_pose()
		began = Time.get_ticks_usec() - int(calls[-1] * 1000.0)
		await get_tree().process_frame
		times.append((Time.get_ticks_usec() - began) / 1000.0)
	var each: PackedStringArray = []
	for time: float in calls.slice(0, _visual.get_character_count()):
		each.append("%.1f" % time)
	times.sort()
	calls.sort()
	if not DevTools.has_arg("cold"):
		var cost: float = _middle(times) - ordinary
		check(cost < LIMIT_MS, "a switch adds %.1f ms to a frame" % cost)
		if cost > GOOD_MS:
			print("note: a switch added %.1f ms, more than the %.0f ms aimed for" % [cost, GOOD_MS])
	return "whole frame median %.1f ms, worst %.1f ms; the call itself median %.2f, worst %.2f ms (first round: %s)" % [
			_middle(times), times[-1], _middle(calls), calls[-1], ", ".join(each)]


## In the very moment of the switch the new character already moves: no arms spread out in the rest pose.
func _check_pose() -> void:
	if _visual.graph == null:
		return
	var from_rest: float = 0.0
	for bone: int in _visual.skeleton.get_bone_count():
		from_rest = maxf(from_rest, _visual.skeleton.get_bone_pose_rotation(bone).angle_to(
				_visual.skeleton.get_bone_rest(bone).basis.get_rotation_quaternion()))
	check(rad_to_deg(from_rest) > 25.0, "%s: posed at once, %.0f degrees from the rest pose" % [_visual.get_character_name(), rad_to_deg(from_rest)])
	check(_visual.get_weapon_base().is_inside_tree(), "%s holds the weapon nodes" % _visual.get_character_name())


## Lengths in milliseconds of the next frames.
func _frames(count: int) -> PackedFloat32Array:
	var times: PackedFloat32Array = []
	for i: int in count:
		var began: int = Time.get_ticks_usec()
		await get_tree().process_frame
		times.append((Time.get_ticks_usec() - began) / 1000.0)
	return times


static func _middle(sorted: PackedFloat32Array) -> float:
	return sorted[sorted.size() / 2] if not sorted.is_empty() else 0.0
