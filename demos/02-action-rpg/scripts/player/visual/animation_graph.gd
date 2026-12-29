class_name AnimationGraph
extends RefCounted
## The AnimationTree of one character, built and driven in code.
##
##   output <- attack_b (OneShot) <- attack_a (OneShot) <- body (StateMachine)
##                  ^ clip_b              ^ clip_a           locomotion, jump_start, fall, land
##   locomotion: cadence (TimeScale) <- gaits (BlendSpace1D over ground speed: idle, walk, run ...)
##
## Two one-shots, because a OneShot that is fired again restarts its clip with a jump. A new attack
## always takes the slot that is not in use, and the old one fades out under or over it.

## Playback rate limits of the locomotion clips, relative to the rate at which the feet do not slide.
const RATE_MIN: float = GaitMap.SLOWEST_RATE
const RATE_MAX: float = 1.35
## Blend times in seconds.
const ATTACK_IN_S: float = 0.08
const ATTACK_OUT_S: float = 0.18
const FADE_INTO: Dictionary[StringName, float] = {&"locomotion": 0.18, &"jump_start": 0.08, &"fall": 0.2, &"land": 0.07}
## Attack slots.
const SLOTS: PackedStringArray = ["a", "b"]
const GRAPH: String = "parameters/"
const GAITS: String = "parameters/body/locomotion/gaits/blend_position"
const CADENCE: String = "parameters/body/locomotion/cadence/scale"
const STANCE: String = "parameters/body/locomotion/gaits/idle/stance/blend_amount"

var tree: AnimationTree
## True when the idle can be mixed with a combat stance (the model has a sword_idle clip).
var has_stance: bool = false
## Clip name of the contract -> clip that is played for it (itself, or a substitute).
var clips: Dictionary[StringName, StringName] = {}

var _gaits: GaitMap
var _shots: Dictionary[String, AnimationNodeOneShot] = {}
var _slot: String = SLOTS[1]
var _can_filter: bool = false


## `clips` must name existing clips for idle, jump_start, fall and land. `upper_body` holds track
## paths; empty means that an attack always takes the whole body.
func _init(model: Node3D, player: AnimationPlayer, gaits: GaitMap, p_clips: Dictionary[StringName, StringName],
		upper_body: Array[NodePath]) -> void:
	_gaits = gaits
	clips = p_clips
	has_stance = clips.has(&"sword_idle")
	_can_filter = not upper_body.is_empty()
	var root := AnimationNodeBlendTree.new()
	root.add_node(&"body", _build_body(), Vector2(0, 0))
	var below: StringName = &"body"
	for slot: String in SLOTS:
		var clip := AnimationNodeAnimation.new()
		clip.animation = clips.get(&"attack_1", clips[&"idle"])
		var shot := AnimationNodeOneShot.new()
		shot.fadein_time = ATTACK_IN_S
		shot.fadeout_time = ATTACK_OUT_S
		# Without this the state under a full-body attack stands still and jumps on when it ends.
		shot.sync = true
		for path: NodePath in upper_body:
			shot.set_filter_path(path, true)
		var name := StringName("attack_" + slot)
		root.add_node(StringName("clip_" + slot), clip, Vector2(200, 200))
		root.add_node(name, shot, Vector2(400, 0))
		root.connect_node(name, 0, below)
		root.connect_node(name, 1, StringName("clip_" + slot))
		_shots[slot] = shot
		below = name
	root.connect_node(&"output", 0, below)

	tree = AnimationTree.new()
	tree.name = "AnimationTree"
	tree.tree_root = root
	# CharacterVisual advances the tree itself, once per drawn frame (see its _process).
	tree.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
	model.add_child(tree)
	tree.anim_player = tree.get_path_to(player)
	tree.active = true
	set_speed(0.0, 0.0)


## Shows the gait mix for `blend_speed` and steps at the rate that suits `ground_speed`.
func set_speed(blend_speed: float, ground_speed: float) -> void:
	tree.set(GAITS, _gaits.blend_position(blend_speed) if not _gaits.gaits.is_empty() else 0.0)
	tree.set(CADENCE, cadence(blend_speed, ground_speed))


## Playback rate of the common cycle. With the blend at the ground speed the rate makes the feet
## stand still; it is bent up or down within limits while the two differ.
func cadence(blend_speed: float, ground_speed: float) -> float:
	if _gaits.gaits.is_empty() or blend_speed < 0.05:
		return 1.0
	var shown: float = minf(blend_speed, _gaits.top_speed())
	return _gaits.cycle_s / _gaits.natural_cycle(shown) * clampf(ground_speed / shown, RATE_MIN, RATE_MAX)


## 0 is the relaxed idle, 1 the combat stance.
func set_stance(amount: float) -> void:
	if has_stance:
		tree.set(STANCE, amount)


## Moves to a state of the body with a cross-fade. Returns false while an earlier cross-fade is
## still running and `wait` is set: the state machine can fade between two states only, and a third
## one makes the first vanish from one frame to the next.
func travel(state: StringName, wait: bool) -> bool:
	var playback: AnimationNodeStateMachinePlayback = _playback()
	if wait and not playback.get_fading_from_node().is_empty():
		return false
	playback.travel(state)
	return true


## For a character that enters the scene (again): forgets what it was doing and takes the pose of
## `state` at once.
func restart(state: StringName, blend_speed: float, ground_speed: float, stance: float) -> void:
	for slot: String in SLOTS:
		tree.set(GRAPH + "attack_%s/request" % slot, AnimationNodeOneShot.ONE_SHOT_REQUEST_ABORT)
	jump_to(state)
	set_speed(blend_speed, ground_speed)
	set_stance(stance)
	advance(0.0)


## Shows a state at once, without a cross-fade.
func jump_to(state: StringName) -> void:
	_playback().start(state)


func current_state() -> StringName:
	return _playback().get_current_node()


## Plays an attack clip once over everything, or over the upper body only.
func fire(clip: StringName, upper_only: bool) -> void:
	release()
	_slot = SLOTS[1] if _slot == SLOTS[0] else SLOTS[0]
	var root := tree.tree_root as AnimationNodeBlendTree
	(root.get_node(StringName("clip_" + _slot)) as AnimationNodeAnimation).animation = clip
	_shots[_slot].filter_enabled = upper_only and _can_filter
	tree.set(GRAPH + "attack_%s/request" % _slot, AnimationNodeOneShot.ONE_SHOT_REQUEST_FIRE)


## Fades the running attack out.
func release() -> void:
	if tree.get(GRAPH + "attack_%s/active" % _slot):
		tree.set(GRAPH + "attack_%s/request" % _slot, AnimationNodeOneShot.ONE_SHOT_REQUEST_FADE_OUT)


func advance(delta: float) -> void:
	tree.advance(delta)


func _playback() -> AnimationNodeStateMachinePlayback:
	return tree.get(GRAPH + "body/playback")


func _build_body() -> AnimationNodeStateMachine:
	var body := AnimationNodeStateMachine.new()
	body.add_node(&"locomotion", _build_locomotion(), Vector2(200, 0))
	var column: int = 1
	for state: StringName in [&"jump_start", &"fall", &"land"]:
		body.add_node(state, _clip(clips[state]), Vector2(200 + 200 * column, 150))
		column += 1
	_add_transition(body, &"Start", &"locomotion", 0.0, AnimationNodeStateMachineTransition.ADVANCE_MODE_AUTO)
	# Every state has a direct edge to every other one, so travel() never passes through a third.
	for from: StringName in FADE_INTO:
		for to: StringName in FADE_INTO:
			if from != to:
				_add_transition(body, from, to, FADE_INTO[to], AnimationNodeStateMachineTransition.ADVANCE_MODE_ENABLED)
	return body


static func _add_transition(body: AnimationNodeStateMachine, from: StringName, to: StringName, fade_s: float,
		mode: AnimationNodeStateMachineTransition.AdvanceMode) -> void:
	var transition := AnimationNodeStateMachineTransition.new()
	transition.xfade_time = fade_s
	transition.advance_mode = mode
	body.add_transition(from, to, transition)


func _build_locomotion() -> AnimationNodeBlendTree:
	var space := AnimationNodeBlendSpace1D.new()
	space.min_space = 0.0
	space.max_space = _gaits.top_speed()
	space.snap = 0.01
	# The gaits are stretched to one common length below, so running all of them all the time keeps
	# them in step. (4.8 has a "cyclic" sync mode for this, but it only accepts plain clips as
	# points and has no phase offset; the idle here can be a small tree of its own.)
	space.sync_mode = AnimationNodeBlendSpace1D.SYNC_MODE_INDEPENDENT
	space.add_blend_point(_build_idle(), 0.0, -1, &"idle")
	for gait: StringName in _gaits.gaits:
		var clip: AnimationNodeAnimation = _clip(clips[gait])
		clip.use_custom_timeline = true
		clip.stretch_time_scale = true
		clip.timeline_length = _gaits.cycle_s
		clip.loop_mode = Animation.LOOP_LINEAR
		clip.start_offset = _gaits.offsets[gait] * _gaits.cycle_s
		space.add_blend_point(clip, _gaits.speeds[gait], -1, gait)
	var locomotion := AnimationNodeBlendTree.new()
	locomotion.add_node(&"gaits", space, Vector2(0, 0))
	locomotion.add_node(&"cadence", AnimationNodeTimeScale.new(), Vector2(250, 0))
	locomotion.connect_node(&"cadence", 0, &"gaits")
	locomotion.connect_node(&"output", 0, &"cadence")
	return locomotion


func _build_idle() -> AnimationRootNode:
	if not has_stance:
		return _clip(clips[&"idle"])
	var stance := AnimationNodeBlend2.new()
	stance.sync = true
	var idle := AnimationNodeBlendTree.new()
	idle.add_node(&"relaxed", _clip(clips[&"idle"]), Vector2(0, 0))
	idle.add_node(&"ready", _clip(clips[&"sword_idle"]), Vector2(0, 150))
	idle.add_node(&"stance", stance, Vector2(250, 0))
	idle.connect_node(&"stance", 0, &"relaxed")
	idle.connect_node(&"stance", 1, &"ready")
	idle.connect_node(&"output", 0, &"stance")
	return idle


static func _clip(name: StringName) -> AnimationNodeAnimation:
	var node := AnimationNodeAnimation.new()
	node.animation = name
	return node
