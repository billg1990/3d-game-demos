class_name CharacterVisual
extends Node3D
## The warrior as the player sees it: model, skeleton, animation graph, weapon and swing trail.
##
## It has no input and no physics: the Player tells it what the body is doing and it picks the
## poses. This node's own +Z is the way the character faces; its origin is between the feet.
##
## Any model works that has a Skeleton3D and an AnimationPlayer with the agreed clip names. What the
## game needs to know about it (feet, upper body, ground speeds, when the blade cuts) is found by
## structure or measured; see scripts/player/visual/. What cannot be found switches itself off.
## The other characters are prepared in the background, so that switching to them takes no time.

## COMMIT: the whole body plays the attack. UPPER_BODY: the legs keep walking under it.
enum AttackStyle { COMMIT, UPPER_BODY }

## The blade starts to cut. `index` is the attack number, 0 for attack_1.
signal attack_hit_started(index: int)
## The blade has stopped cutting.
signal attack_hit_ended(index: int)
## The attack has played out or was cancelled.
signal attack_finished(index: int)
## Another character model became active (key C). `display_name` is what the HUD shows.
signal character_changed(display_name: String)

## How fast the gait mix follows the real speed (per second), so that a key tap does not pop.
const SPEED_SMOOTHING: float = 12.0
## The combat stance stays this long after an attack (seconds), then eases back in STANCE_OUT_S.
const STANCE_HOLD_S: float = 2.0
const STANCE_IN_S: float = 0.1
const STANCE_OUT_S: float = 0.7
## The sweep of light shows this long before and after the cut, in seconds.
const TRAIL_LEAD_S: float = 0.05
const TRAIL_TAIL_S: float = 0.06
## It is faint while the tip of the blade is slower than x and at full strength from y on, in m/s.
const TRAIL_SPEEDS := Vector2(5.0, 24.0)
const TRAIL_FAINT: float = 0.35
## The other characters are prepared from this long after the start on, in seconds.
const PREPARE_AFTER_S: float = 1.0

var attack_style: AttackStyle = AttackStyle.COMMIT
## How many different attacks there are (1, or 2 when the model has attack_2).
var attack_count: int = 1
## True when the real warrior model is missing and a stand-in is shown.
var is_stand_in: bool = true

# The character on show, for the lab and the tests; the game uses the functions below. What a model
# cannot have (the capsule has no skeleton, no clips) is null or empty.
var character: CharacterModel
var model: Node3D
var skeleton: Skeleton3D
var graph: AnimationGraph
var rig: RigShape
var metrics: ClipMetrics
var gait_map: GaitMap
var clips: Dictionary[StringName, Animation] = {}
var entry: CharacterList.Entry

var _store := CharacterStore.new()
var _preparing: bool = true
var _entries: Array[CharacterList.Entry] = []
var _active: int = 0
var _air := AirStates.new()
var _shown_state: StringName = AirStates.LOCOMOTION
var _speed: float = 0.0
var _blend_speed: float = 0.0
var _grounded: bool = true
var _attack: int = -1
var _attack_time: float = 0.0
var _attack_ticks: int = 0
var _stance: float = 0.0
var _stance_left: float = 0.0
# The same two nodes for every model, so whoever keeps a reference never holds a freed one.
var _weapon_base := Node3D.new()
var _weapon_tip := Node3D.new()
var _trail := SwordTrail.new()
var _last_tip := Vector3.INF
var _clock: float = 0.0


func _ready() -> void:
	_weapon_base.name = "WeaponBase"
	_weapon_tip.name = "WeaponTip"
	_weapon_base.add_child(_weapon_tip)
	add_child(_trail)
	_entries = CharacterList.find_all()
	var wanted: String = DevTools.get_arg("character")
	if wanted == "none":
		_entries.clear()
	elif not wanted.is_empty():
		_choose(wanted)
	_show_active()


func _exit_tree() -> void:
	_store.finish()


## The attack clock runs on physics ticks, so its signals come at exact, repeatable moments.
func _physics_process(delta: float) -> void:
	if _attack < 0:
		return
	var timing: Dictionary = character.timings[_attack]
	var index: int = _attack
	var before: float = _attack_time
	# Counted and not summed up, with a hair on top, so that a moment that falls on a tick is not
	# missed by a rounding error.
	_attack_time = _attack_ticks * delta + 0.0001
	_attack_ticks += 1
	if before < timing.hit_start and _attack_time >= timing.hit_start:
		attack_hit_started.emit(index)
	if _attack == index and before < timing.hit_end and _attack_time >= timing.hit_end:
		attack_hit_ended.emit(index)
	if _attack != index:  # a listener cancelled it or started another one
		return
	# Once the character may move again its legs must not wait for the end of the clip.
	var walks_off: bool = _attack_time >= timing.recover and _speed > AirStates.MOVING_M_S
	if walks_off and graph != null:
		graph.release()
	if walks_off or _attack_time >= timing.duration:
		_end_attack()


## Poses advance once per drawn frame and not per physics tick: Godot interpolates the movement of
## nodes between ticks but not bones, so on a 120 Hz display a tree on the physics clock would show
## legs at 60 steps per second on a body that glides at 120.
func _process(delta: float) -> void:
	_clock += delta
	if _preparing and _clock > PREPARE_AFTER_S:
		_preparing = _store.prepare(_entries.slice(_active) + _entries.slice(0, _active))
	if graph == null:
		return
	if _shown_state != _air.state:
		# A jump and a landing are shown at once, the rest waits for the end of a running cross-fade.
		var wait: bool = _air.state == AirStates.LOCOMOTION or _air.state == AirStates.FALL
		if graph.travel(_air.state, wait):
			_shown_state = _air.state
	_blend_speed = lerpf(_blend_speed, _speed, 1.0 - exp(-SPEED_SMOOTHING * delta))
	graph.set_speed(_blend_speed, _speed)
	_stance_left = maxf(_stance_left - delta, 0.0)
	var in_stance: bool = _attack >= 0 or _stance_left > 0.0
	_stance = move_toward(_stance, 1.0 if in_stance else 0.0, delta / (STANCE_IN_S if in_stance else STANCE_OUT_S))
	graph.set_stance(smoothstep(0.0, 1.0, _stance))
	graph.advance(delta)
	_update_trail(delta)


## Call once per physics tick: horizontal speed over the ground in m/s, vertical velocity in m/s
## (up is positive) and whether the feet are on the ground. The visual picks idle, walk or run and
## their playback rate from the speed, and goes through fall and land by itself when on_floor changes.
func update_motion(horizontal_speed: float, vertical_velocity: float, on_floor: bool) -> void:
	_speed = maxf(horizontal_speed, 0.0)
	_grounded = on_floor
	_air.update(get_physics_process_delta_time(), _speed, vertical_velocity, on_floor)


## The body has just pushed off the ground for a jump.
func play_jump() -> void:
	_air.jump()


## Starts attack number `index` (0-based), from the beginning even when one is running (that one
## ends with attack_finished first). False when it cannot start (unknown index).
func play_attack(index: int = 0) -> bool:
	if index < 0 or index >= attack_count:
		return false
	cancel_attack()
	_attack = index
	_attack_time = 0.0
	_attack_ticks = 0  # the tick in which it was started is time zero
	if graph != null and clips.has(CharacterModel.ATTACKS[index]):
		# In the air there is nothing to step on: the legs stay in the jump.
		graph.fire(CharacterModel.ATTACKS[index], attack_style == AttackStyle.UPPER_BODY or not _grounded)
	return true


## Stops a running attack at once (emits attack_finished).
func cancel_attack() -> void:
	if _attack < 0:
		return
	if graph != null:
		graph.release()
	_end_attack()


func is_attacking() -> bool:
	return _attack >= 0


## Seconds from the start of attack `index`: "duration" of the whole clip, "hit_start" and "hit_end"
## of the cutting part, "chain", from which a next attack asked for in time may start, and
## "recover", after which the player may move or attack again. hit_end <= chain <= recover.
func get_attack_timing(index: int) -> Dictionary:
	return character.timings[clampi(index, 0, character.timings.size() - 1)].duplicate()


## Ground speed in m/s at which the feet of clip "walk", "run" or "sprint" do not slide.
## 0.0 for a clip the active model does not have.
func get_natural_speed(clip: StringName) -> float:
	if gait_map != null:
		return gait_map.speeds.get(clip, 0.0)
	return GaitMap.DEFAULT_SPEEDS[clip] if clip == &"walk" or clip == &"run" else 0.0


## The ground speeds in m/s between which the legs keep up without sliding: x the slowest, y the
## fastest. The player clamps the paces it aims for into this range.
func get_speed_limits() -> Vector2:
	if gait_map == null or gait_map.gaits.is_empty():
		return Vector2(0.0, 100.0)
	return Vector2(gait_map.speeds[gait_map.gaits[0]] * AnimationGraph.RATE_MIN, gait_map.top_speed() * AnimationGraph.RATE_MAX)


## Facts about the active model for the HUD: "name", "file" (res:// path, empty for the capsule),
## "route" and "made_by" (from characters.json, empty when it does not say) and "stand_in".
func get_character_info() -> Dictionary:
	return {
		"name": get_character_name(), "file": entry.path, "route": entry.route, "made_by": entry.made_by,
		"stand_in": is_stand_in,
	}


## What the animation graph is showing: "locomotion", "jump_start", "fall" or "land".
func get_anim_state() -> StringName:
	return _air.state


## Height of the character in metres, for the camera.
func get_height() -> float:
	return character.height


## Switches to the next (step 1) or previous (step -1) character model: warrior.glb, whatever is
## in assets/character/alternates/, and the stand-in. Emits character_changed.
func cycle_character(step: int = 1) -> void:
	cancel_attack()
	if not _entries.is_empty():
		_active = posmod(_active + step, _entries.size())
		_show_active()
	character_changed.emit(get_character_name())


## Display name of the active model, for the HUD.
func get_character_name() -> String:
	return entry.display_name


## How many models cycle_character() goes through.
func get_character_count() -> int:
	return maxi(_entries.size(), 1)


## True once every character has been prepared, so that cycle_character() takes no time.
func is_everything_ready() -> bool:
	return _entries.all(func(one: CharacterList.Entry) -> bool: return _store.is_ready(one))


## A node at the sword's guard and one at its tip; both follow the hand. They stay the same nodes
## when the character changes.
func get_weapon_base() -> Node3D:
	return _weapon_base


func get_weapon_tip() -> Node3D:
	return _weapon_tip


func _end_attack() -> void:
	var index: int = _attack
	_attack = -1
	_stance_left = STANCE_HOLD_S
	attack_finished.emit(index)


## Starts with the model of this path or file name ("warrior_kaykit" is enough); a path that is not
## one of the known ones is added to the list.
func _choose(path: String) -> void:
	for i: int in _entries.size():
		if _entries[i].path == path or _entries[i].path.get_file().get_basename() == path.get_file().get_basename():
			_active = i
			return
	if ResourceLoader.exists(path):
		_entries.push_front(CharacterList.describe(path))
	else:
		print("CharacterVisual: no model at %s, starting with the first one" % path)


## Puts the active character into the scene; one that does not load is dropped from the list.
func _show_active() -> void:
	_remove_model()
	character = null
	while character == null and not _entries.is_empty():
		_active = _active % _entries.size()
		character = _store.take(_entries[_active])
		if character == null:
			print("CharacterVisual: cannot load %s" % _entries[_active].path)
			_entries.remove_at(_active)
	if character == null:
		character = CharacterModel.create_capsule()
	entry = character.entry
	model = character.root
	skeleton = character.skeleton
	graph = character.graph
	rig = character.rig
	metrics = character.metrics
	gait_map = character.gait_map
	clips = character.clips
	attack_count = character.timings.size()
	is_stand_in = entry.is_stand_in()
	add_child(model)
	_place_weapon()
	if graph != null:
		_air.jump_start_s = clips[character.played[&"jump_start"]].length
		_air.land_s = clips[character.played[&"land"]].length
		_shown_state = _air.state
		# Posed before anything is drawn, or the model would flash up in its rest pose.
		graph.restart(_shown_state, _blend_speed, _speed, smoothstep(0.0, 1.0, _stance))
	model.reset_physics_interpolation()


func _remove_model() -> void:
	if _weapon_base.get_parent() != null:
		_weapon_base.get_parent().remove_child(_weapon_base)
	if model != null:
		remove_child(model)
	_last_tip = Vector3.INF
	_trail.clear()


func _place_weapon() -> void:
	if character.hand != null:
		character.hand.add_child(_weapon_base)
		_weapon_base.position = Vector3(0.0, character.blade.x, 0.0)
		_weapon_tip.position = Vector3(0.0, character.blade.y - character.blade.x, 0.0)
	else:
		add_child(_weapon_base)
		_weapon_base.position = Vector3(0.0, character.height * 0.65, 0.35)
		_weapon_tip.position = Vector3(0.0, 0.0, 0.8)


func _update_trail(delta: float) -> void:
	if rig.weapon < 0:
		return
	# The bone attachment moves later in the frame, so ask the skeleton for this frame's pose.
	var hand: Transform3D = skeleton.get_bone_global_pose(rig.weapon)
	var guard: Vector3 = hand * _weapon_base.position
	var tip: Vector3 = hand * (_weapon_base.position + _weapon_tip.position)
	var speed: float = tip.distance_to(_last_tip) / delta if _last_tip.is_finite() and delta > 0.0 else 0.0
	_last_tip = tip
	var strength: float = 0.0
	if _attack >= 0:
		var timing: Dictionary = character.timings[_attack]
		strength = trail_window(timing, _attack_time) * trail_glow(speed)
	# The body is taken where it is drawn (between two physics ticks), not where it is simulated.
	var body: Transform3D = skeleton.get_global_transform_interpolated()
	_trail.add_sample(body * guard, body * tip, _clock, strength)


## 1 while the blade cuts, 0 outside of it, with soft ends.
static func trail_window(timing: Dictionary, time: float) -> float:
	return smoothstep(timing.hit_start - TRAIL_LEAD_S, timing.hit_start + TRAIL_LEAD_S * 0.5, time) \
			* (1.0 - smoothstep(timing.hit_end - TRAIL_TAIL_S * 0.5, timing.hit_end + TRAIL_TAIL_S, time))


## How bright the sweep is for a blade whose tip moves at `speed` m/s.
static func trail_glow(speed: float) -> float:
	return lerpf(TRAIL_FAINT, 1.0, smoothstep(TRAIL_SPEEDS.x, TRAIL_SPEEDS.y, speed))
