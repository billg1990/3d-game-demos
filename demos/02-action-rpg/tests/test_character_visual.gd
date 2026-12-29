extends TestCase
## scene: res://scenes/character_lab.tscn
## Every character model through everything the game asks of CharacterVisual.

const TICK: float = 1.0 / 60.0
## The worst step of the clips at hand (the library's walk) drifts by 6.3 cm.
const MAX_SLIDE_CM: float = 8.0

var _lab: CharacterLab
var _visual: CharacterVisual
var _events: Array[String] = []
var _tick: int = 0


func _ready() -> void:
	_lab = DevTools.main() as CharacterLab
	_visual = _lab.visual
	_visual.attack_hit_started.connect(func(index: int) -> void: _events.append("start%d@%d" % [index, _tick]))
	_visual.attack_hit_ended.connect(func(index: int) -> void: _events.append("end%d@%d" % [index, _tick]))
	_visual.attack_finished.connect(func(index: int) -> void: _events.append("finished%d@%d" % [index, _tick]))
	_check_trail_shape()
	var names: PackedStringArray = []
	for i: int in _visual.get_character_count():
		names.append(_visual.get_character_name())
		await _check_model()
		_visual.cycle_character()
	await _check_cycling(names)
	done(", ".join(names))


## Runs after the visual in each tick, because it was added to the tree later.
func _physics_process(_delta: float) -> void:
	_tick += 1


func _check_model() -> void:
	await _stand()
	if not _is_complete():
		return
	_check_set_up()
	await _check_chain()
	_check_sweeps()
	_check_paces()
	await _check_locomotion()
	await _check_jump()
	await _check_long_jump_start()
	await _check_small_drops()
	await _check_attacks()
	await _check_attack_styles()
	await _check_overlaps()


## The game copes with a model that lacks a clip or the weapon bone, but such a model is not ready
## to ship, and most of the checks below make no sense on it.
func _is_complete() -> bool:
	var complete: bool = _visual.graph != null
	for clip: StringName in [&"idle", &"walk", &"run", &"jump_start", &"fall", &"land", &"attack_1"]:
		check(_visual.clips.has(clip), _who("has clip %s" % clip))
		complete = complete and _visual.clips.has(clip)
	check(_visual.rig != null and _visual.rig.has_upper_body(), _who("has weapon_r and an upper body"))
	return complete and _visual.rig.has_upper_body()


func _check_set_up() -> void:
	for clip: StringName in _visual.clips:
		check((_visual.clips[clip].loop_mode == Animation.LOOP_LINEAR) == (clip in CharacterModel.LOOPED), _who("loop flag of %s" % clip))
	check_between(_visual.get_height(), 1.4, 2.2, _who("height"))
	for node: Node in _visual.model.find_children("*", "MeshInstance3D", true, false):
		check((node as MeshInstance3D).layers == ModelLook.LAYERS, _who("%s is on the character's render layers" % node.name))
	var info: Dictionary = _visual.get_character_info()
	check(info.name == _visual.get_character_name() and info.file == _visual.entry.path and info.has("made_by"), _who("info %s" % info))
	check((info.file as String).get_file() == "stickman.glb" == info.stand_in, _who("stand-in or not"))
	check(_visual.get_natural_speed(&"no such clip") == 0.0, _who("speed of an unknown clip"))
	check(_visual.get_natural_speed(&"walk") < _visual.get_natural_speed(&"run"), _who("walk is slower than run"))
	check(is_instance_valid(_visual.get_weapon_base()) and _visual.get_weapon_base().is_inside_tree(), _who("weapon base"))
	var blade: float = _visual.get_weapon_base().global_position.distance_to(_visual.get_weapon_tip().global_position)
	check_between(blade, 0.4, 1.2, _who("blade length"))


## The pose on screen must be the clip it is supposed to be, played at the right rate.
func _check_locomotion() -> void:
	var walk: float = _visual.get_natural_speed(&"walk")
	var run: float = _visual.get_natural_speed(&"run")
	for item: Array in [[&"idle", 0.0], [&"walk", walk], [&"run", run]]:
		_lab.speed = item[1]
		await DevTools.wait_physics_frames(90)
		check(_visual.graph.current_state() == &"locomotion", _who("%s is locomotion" % item[0]))
		check_between(_pose_error(item[0]), 0.0, 3.0, _who("pose of %s at %.1f m/s, degrees off" % item))
	# Between two gaits, and at the limits, in cycles per second.
	var map: GaitMap = _visual.gait_map
	for speed: float in [walk * 0.5, walk, lerpf(walk, run, 0.5), run]:
		_lab.speed = speed
		await DevTools.wait_physics_frames(90)
		var expected: float = map.cycle_s / map.natural_cycle(speed)
		check_near(_visual.graph.tree.get(AnimationGraph.CADENCE), expected, 0.03, _who("cadence at %.1f m/s" % speed))
	var top: float = map.top_speed()
	var natural: float = map.cycle_s / map.natural_cycle(top)
	_lab.speed = top * 1.2
	await DevTools.wait_physics_frames(90)
	check_near(_visual.graph.tree.get(AnimationGraph.CADENCE), natural * 1.2, 0.05, _who("faster than the fastest gait"))
	_lab.speed = top * 3.0
	await DevTools.wait_physics_frames(90)
	check_near(_visual.graph.tree.get(AnimationGraph.CADENCE), natural * AnimationGraph.RATE_MAX, 0.05, _who("rate limit"))
	# From standing to running, at a body's acceleration, no bone may turn much faster than the run
	# itself makes it turn.
	await _stand()
	var before: Array[Quaternion] = _pose()
	var worst: float = 0.0
	for i: int in 60:
		_lab.speed = minf(_lab.speed + 25.0 * TICK, run)
		await get_tree().process_frame
		var now: Array[Quaternion] = _pose()
		worst = maxf(worst, _largest_turn(before, now))
		before = now
	var own: float = 0.0
	for i: int in 60:
		await get_tree().process_frame
		var now: Array[Quaternion] = _pose()
		own = maxf(own, _largest_turn(before, now))
		before = now
	# On the way it passes through the walk, which may have a snap of its own (KayKit's knees).
	own = maxf(own, _visual.metrics.loop_error(_visual.clips[&"walk"]).step_deg)
	check(worst <= own * 1.3 + 4.0, _who("idle to run turns a bone by %.1f degrees in a frame, its gaits by %.1f" % [worst, own]))
	await _stand()


func _check_jump() -> void:
	for speed: float in [0.0, _visual.get_natural_speed(&"run")]:
		await _stand()
		_lab.speed = speed
		await DevTools.wait_physics_frames(30)
		var states: Array[StringName] = []
		var since: Dictionary[StringName, int] = {}
		_lab.jump()
		check(_visual.get_anim_state() == &"jump_start", _who("jump_start at once"))
		for i: int in 120:
			await get_tree().physics_frame
			var state: StringName = _visual.get_anim_state()
			if states.is_empty() or states[-1] != state:
				states.append(state)
				since[state] = i
			if i > 3 and _lab.height > 0.0:
				check(state != &"locomotion", _who("no walking in the air"))
		check(" ".join(states) == "jump_start fall land locomotion", _who("jump goes %s" % [states]))
		check_between(since[&"fall"] * TICK, 0.1, AirStates.JUMP_START_MAX_S + 0.05, _who("fall begins, seconds after the jump"))
		var landing: float = (since[&"locomotion"] - since[&"land"]) * TICK
		if speed > 0.0:
			check_between(landing, 0.0, 0.15, _who("a running landing frees the legs"))
		else:
			check_between(landing, 0.2, AirStates.LAND_MAX_S + 0.05, _who("a standing landing plays"))
		check(_visual.graph.current_state() == &"locomotion", _who("the graph is back in locomotion"))


## A jump_start clip that is much longer than the jump must not hold the fall back.
func _check_long_jump_start() -> void:
	var states := AirStates.new()
	states.jump_start_s = 1.33
	states.jump()
	var velocity: float = 7.0
	var ticks: int = 0
	while states.state == &"jump_start" and ticks < 100:
		velocity -= 22.0 * TICK
		states.update(TICK, 0.0, velocity, ticks < 1)
		ticks += 1
	check_near(ticks * TICK, AirStates.JUMP_START_MAX_S, 0.04, "a long jump_start is cut")
	# A jump that bumps into a ceiling at once and never leaves the floor.
	states.reset()
	states.jump()
	for i: int in 12:
		states.update(TICK, 0.0, 0.0, true)
	check(states.state == &"locomotion", "a jump without lift-off ends")


func _check_small_drops() -> void:
	await _stand()
	_lab.drives_motion = false
	for item: Array in [[0.05, ""], [0.3, "fall land"]]:
		var seen: Array[StringName] = []
		for i: int in 60:
			var in_air: bool = i > 5 and i <= 5 + int(float(item[0]) / TICK)
			_visual.update_motion(1.0, -1.0 if in_air else 0.0, not in_air)
			var state: StringName = _visual.get_anim_state()
			if state != &"locomotion" and state not in seen:
				seen.append(state)
			await get_tree().physics_frame
		check(" ".join(seen) == item[1], _who("%.2f s in the air shows %s" % [item[0], seen]))
	_lab.drives_motion = true


func _check_attacks() -> void:
	check(not _visual.play_attack(_visual.attack_count), _who("unknown attack is refused"))
	check(not _visual.play_attack(-1), _who("negative attack is refused"))
	for index: int in _visual.attack_count:
		await _stand()
		var timing: Dictionary = _visual.get_attack_timing(index)
		check(timing.hit_start < timing.hit_end and timing.hit_end <= timing.recover and timing.recover <= timing.duration,
				_who("timing order of attack %d" % index))
		check(timing.hit_end <= timing.chain and timing.chain <= timing.recover, _who("the next attack may start in between"))
		_events.clear()
		await get_tree().physics_frame
		var started: int = _tick
		check(_visual.play_attack(index) and _visual.is_attacking(), _who("attack %d starts" % index))
		var reach := AABB(_visual.get_weapon_tip().global_position, Vector3.ZERO)
		var hand := AABB(_visual.get_weapon_base().global_position, Vector3.ZERO)
		while _visual.is_attacking():
			await get_tree().physics_frame
			reach = reach.expand(_visual.get_weapon_tip().global_position)
			hand = hand.expand(_visual.get_weapon_base().global_position)
		var expected: Array[String] = []
		for item: Array in [["start", "hit_start"], ["end", "hit_end"], ["finished", "duration"]]:
			expected.append("%s%d@%d" % [item[0], index, started + ceili(float(timing[item[1]]) / TICK - 0.001)])
		check(_events == expected, _who("attack signals %s, expected %s" % [_events, expected]))
		check(reach.size.length() > 1.2, _who("the tip sweeps %.2f m" % reach.size.length()))
		check(hand.size.length() > 0.3, _who("the hand moves %.2f m" % hand.size.length()))
	await _stand()
	_events.clear()
	_visual.play_attack()
	await DevTools.wait_physics_frames(3)
	_visual.cancel_attack()
	check(not _visual.is_attacking() and _events.size() == 1 and _events[0].begins_with("finished0"), _who("cancel: %s" % [_events]))
	_visual.cancel_attack()
	check(_events.size() == 1, _who("cancelling twice says so once"))


## A queued attack starts while the first one still runs. It must fade in, not cut in.
func _check_chain() -> void:
	await _stand()
	_visual.play_attack(0)
	await DevTools.wait_frames(int(float(_visual.get_attack_timing(0).chain) / TICK))
	var next: int = _visual.attack_count - 1
	var before: Array[Quaternion] = _pose()
	var clip: Animation = _visual.clips[CharacterModel.ATTACKS[next]]
	var cut: float = 0.0
	for bone: int in before.size():
		cut = maxf(cut, rad_to_deg(before[bone].angle_to(_visual.metrics._bone_pose(clip, 0.0, bone).basis.get_rotation_quaternion())))
	check(_visual.play_attack(next), _who("an attack may follow at the chain time"))
	var worst: float = 0.0
	for i: int in 8:
		await get_tree().process_frame
		var now: Array[Quaternion] = _pose()
		for bone: int in now.size():
			worst = maxf(worst, rad_to_deg(before[bone].angle_to(now[bone])))
		before = now
	check(worst < cut * 0.6, _who("chained attack: %.0f degrees in the largest frame, a cut would be %.0f" % [worst, cut]))
	_visual.cancel_attack()
	await _stand()
	await DevTools.wait_frames(30)


## UPPER_BODY keeps the legs in the run; COMMIT takes them along.
func _check_attack_styles() -> void:
	var run: float = _visual.get_natural_speed(&"run")
	var legs: Dictionary[int, float] = {}
	var arms: Dictionary[int, float] = {}
	for style: int in [CharacterVisual.AttackStyle.UPPER_BODY, CharacterVisual.AttackStyle.COMMIT]:
		_visual.attack_style = style as CharacterVisual.AttackStyle
		# The same run twice, from the same start: without and with an attack.
		var plain: Array = await _record(run, false)
		var attacking: Array = await _record(run, true)
		legs[style] = 0.0
		arms[style] = 0.0
		for i: int in plain.size():
			for bone: int in _visual.skeleton.get_bone_count():
				var off: float = rad_to_deg(plain[i][bone].angle_to(attacking[i][bone]))
				if bone in _visual.rig.upper_body:
					arms[style] = maxf(arms[style], off)
				else:
					legs[style] = maxf(legs[style], off)
	check_between(legs[1], 0.0, 0.2, _who("UPPER_BODY leaves the legs alone, degrees off"))
	check(arms[1] > 40.0, _who("UPPER_BODY moves the arms (%.0f degrees)" % arms[1]))
	check(legs[0] > 15.0, _who("COMMIT takes the legs (%.0f degrees)" % legs[0]))
	_visual.attack_style = CharacterVisual.AttackStyle.COMMIT


## Poses of a run from a fresh start, over the first part of an attack or without one.
func _record(speed: float, attack: bool) -> Array:
	await _stand()
	_visual.graph.jump_to(&"locomotion")
	_lab.speed = speed
	await DevTools.wait_frames(40)
	if attack:
		_visual.play_attack()
	var poses: Array = []
	var frames: int = int(float(_visual.get_attack_timing(0).recover) / TICK) - 2
	for i: int in frames:
		await get_tree().process_frame
		poses.append(_pose())
	_visual.cancel_attack()
	return poses


func _check_overlaps() -> void:
	# An attack in the air, a jump in the middle of an attack, an attack in the middle of an attack.
	await _stand()
	_lab.jump()
	await DevTools.wait_physics_frames(8)
	_events.clear()
	check(_visual.play_attack(), _who("attack in the air"))
	await DevTools.wait_physics_frames(8)
	check(_visual.get_anim_state() != &"locomotion" and _visual.is_attacking(), _who("still jumping and attacking"))
	await DevTools.wait_physics_frames(100)
	check(_events.size() == 3 and _visual.get_anim_state() == &"locomotion", _who("both end: %s" % [_events]))
	_visual.play_attack()
	await DevTools.wait_physics_frames(6)
	_lab.jump()
	await DevTools.wait_physics_frames(2)
	check(_visual.get_anim_state() == &"jump_start" and _visual.is_attacking(), _who("jump during an attack"))
	await DevTools.wait_physics_frames(120)
	check(_visual.graph.current_state() == &"locomotion" and not _visual.is_attacking(), _who("back to normal"))
	_events.clear()
	_visual.play_attack()
	await DevTools.wait_physics_frames(6)
	_visual.play_attack(_visual.attack_count - 1)
	check(_events.size() == 1 and _events[0].begins_with("finished0"), _who("a second attack ends the first: %s" % [_events]))
	await DevTools.wait_physics_frames(150)
	check(_events.size() == 4, _who("the second one plays out: %s" % [_events]))
	# Walking off after the blow ends the attack early.
	_visual.play_attack()
	_lab.speed = _visual.get_natural_speed(&"run")
	var ticks: int = 0
	while _visual.is_attacking():
		await get_tree().physics_frame
		ticks += 1
	check_near(ticks * TICK, _visual.get_attack_timing(0).recover, 0.05, _who("moving on after the blow"))
	await _stand()


func _check_cycling(names: PackedStringArray) -> void:
	var said: Array[String] = []
	_visual.character_changed.connect(func(who: String) -> void: said.append(who))
	var base: Node3D = _visual.get_weapon_base()
	_lab.speed = 2.0
	var expected: Array[String] = []
	for direction: int in [1, -1]:
		for i: int in names.size():
			_lab.jump()
			await DevTools.wait_physics_frames(10)
			_events.clear()
			_visual.play_attack()
			await DevTools.wait_physics_frames(10)
			var state: StringName = _visual.get_anim_state()
			_visual.cycle_character(direction)
			expected.append(names[posmod(direction * (i + 1), names.size())])
			check(not _visual.is_attacking() and _events[-1].begins_with("finished"), "changing models ends the attack")
			check(_visual.get_anim_state() == state and _visual.graph.current_state() in [state, &""], "the jump goes on")
			check(_visual.get_weapon_base() == base and base.is_inside_tree(), "the weapon nodes survive")
			await DevTools.wait_physics_frames(80)
			check(_visual.graph.current_state() == &"locomotion", "%s runs on" % _visual.get_character_name())
	check(said == expected, "names %s, expected %s" % [said, expected])


## The sweep of a blade that turns by 90 degrees between two samples must still be an arc.
func _check_trail_shape() -> void:
	var samples: Array[SwordTrail.Sample] = []
	for i: int in 4:
		var way: Vector3 = Vector3.FORWARD.rotated(Vector3.UP, PI * 0.5 * i)
		samples.append(SwordTrail.Sample.new(way * 0.5, way * 1.5, i * 0.02, 1.0))
	var arc: Array[SwordTrail.Section] = SwordTrail.sections(samples, 0.06)
	check(arc.size() > 50, "fine enough: %d sections" % arc.size())
	var sharpest: float = 0.0
	# From behind and level with it, the ribbon has no width at all and the band has.
	var camera := Transform3D(Basis.IDENTITY, Vector3(0.0, 0.0, 5.0))
	for i: int in arc.size():
		check_near(arc[i].guard.distance_to(arc[i].tip), 1.0, 0.01, "blade length in the ribbon")
		check(arc[i].tip.length() > 1.25, "the arc keeps its radius (%.2f)" % arc[i].tip.length())
		if i > 0:
			sharpest = maxf(sharpest, rad_to_deg((arc[i].tip - arc[i].guard).angle_to(arc[i - 1].tip - arc[i - 1].guard)))
		check(arc[i].taper < 0.5 or SwordTrail.seen_width(arc[i], camera, 60.0) > 0.008, "a level cut seen from its own height is not a line")
	check(arc[0].taper < 0.01 and arc[-1].taper < 0.01 and arc[arc.size() / 2].taper > 0.99, "pointed at both ends only")
	check(sharpest < 9.0, "no corner sharper than %.1f degrees" % sharpest)
	check_near(arc[-1].age, 0.0, 0.001, "the blade end is new")
	check_near(arc[0].age, 0.06 / SwordTrail.LIFE_S, 0.001, "the far end is old")
	check(SwordTrail.sections([], 0.0).is_empty(), "no samples, no sweep")
	var arrays: Array = SwordTrail.build_mesh(arc)
	var corners: int = (arrays[Mesh.ARRAY_VERTEX] as PackedVector3Array).size()
	check(corners == arc.size() * 4, "four corners per section")
	for channel: int in [Mesh.ARRAY_NORMAL, Mesh.ARRAY_TEX_UV, Mesh.ARRAY_TEX_UV2, Mesh.ARRAY_COLOR]:
		check(arrays[channel].size() == corners, "channel %d has as many" % channel)
	check(Array(arrays[Mesh.ARRAY_INDEX] as PackedInt32Array).max() == corners - 1, "the triangles use them all")


## From the game's camera, centred or over the shoulder, no attack may shrink to a line.
func _check_sweeps() -> void:
	for index: int in _visual.attack_count:
		for shoulder: bool in [false, true]:
			var seen: Dictionary = _lab.sweep_seen(index, shoulder)
			var what: String = _who("sweep %d %s" % [index, "over the shoulder" if shoulder else "centred"])
			check(seen.broad > 0.85, what + ": %.0f %% of its length is broad" % (seen.broad * 100.0))
			check(seen.span > 0.1, what + ": spans %.0f %% of the picture" % (seen.span * 100.0))


## Whatever pace the player ends up with, within the limits the legs give, the feet must keep up.
func _check_paces() -> void:
	var limits: Vector2 = _visual.get_speed_limits()
	check(limits.x > 0.1 and limits.y > limits.x * 2.0, _who("speed limits %s" % limits))
	for speed: float in _lab.table_speeds():
		var slide: Dictionary = _lab.slide_at(speed)
		check_between(slide.step_cm, 0.0, MAX_SLIDE_CM, _who("cm of foot slide per step at %.1f m/s" % speed))
		check_between(slide.steps_s, 0.5, 6.5, _who("steps per second at %.1f m/s" % speed))


func _stand() -> void:
	_visual.cancel_attack()
	_lab.speed = 0.0
	while _lab.height > 0.0 or _visual.get_anim_state() != &"locomotion":
		await get_tree().physics_frame
	await DevTools.wait_physics_frames(40)


## Largest angle in degrees between the leg and spine bones on screen and those of a clip at the
## nearest moment of it (arms are left out: the relaxed idle may be easing in).
func _pose_error(clip: StringName) -> float:
	var shown: Array[Quaternion] = _pose()
	var animation: Animation = _visual.clips[clip]
	var best: float = INF
	for i: int in 200:
		var worst: float = 0.0
		for bone: int in shown.size():
			if bone in _visual.rig.upper_body:
				continue
			var pose: Transform3D = _visual.metrics._bone_pose(animation, animation.length * i / 200.0, bone)
			worst = maxf(worst, shown[bone].angle_to(pose.basis.get_rotation_quaternion()))
			if worst > best:
				break
		best = minf(best, worst)
	return rad_to_deg(best)


func _pose() -> Array[Quaternion]:
	var pose: Array[Quaternion] = []
	for bone: int in _visual.skeleton.get_bone_count():
		pose.append(_visual.skeleton.get_bone_pose_rotation(bone))
	return pose


static func _largest_turn(a: Array[Quaternion], b: Array[Quaternion]) -> float:
	var worst: float = 0.0
	for i: int in a.size():
		worst = maxf(worst, a[i].angle_to(b[i]))
	return rad_to_deg(worst)


func _who(what: String) -> String:
	return "%s: %s" % [_visual.get_character_name(), what]
