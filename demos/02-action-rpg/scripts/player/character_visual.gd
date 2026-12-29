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

const SWORD: String = "res://assets/character/sword.glb"
const LOOPED: Array[StringName] = [&"idle", &"walk", &"run", &"sprint", &"fall", &"sword_idle"]
const ATTACKS: Array[StringName] = [&"attack_1", &"attack_2"]
## What to play for a required clip that a model lacks, best first. (Without walk or run the graph
## just has one gait less.)
const SUBSTITUTES: Dictionary[StringName, Array] = {
	&"idle": [&"sword_idle", &"walk"],
	&"jump_start": [&"fall", &"idle"],
	&"fall": [&"jump_start", &"idle"],
	&"land": [&"idle"],
}
## Timing of an attack that has no clip or no measurable blade, in seconds.
const DEFAULT_ATTACK: Dictionary[String, float] = {"duration": 0.7, "hit_start": 0.22, "hit_end": 0.4, "recover": 0.55}
## Without a sidecar the player may act again after this share of the attack clip.
const RECOVER_SHARE: float = 0.8
## How fast the gait mix follows the real speed (per second), so that a key tap does not pop.
const SPEED_SMOOTHING: float = 12.0
## The combat stance stays this long after an attack (seconds), then eases back in STANCE_OUT_S.
const STANCE_HOLD_S: float = 2.0
const STANCE_IN_S: float = 0.1
const STANCE_OUT_S: float = 0.7
## The swing trail shows this long before and after the cut, in seconds.
const TRAIL_LEAD_S: float = 0.05
const TRAIL_TAIL_S: float = 0.06
const CAPSULE_HEIGHT_M: float = 1.8

var attack_style: AttackStyle = AttackStyle.COMMIT
## How many different attacks there are (1, or 2 when the model has attack_2).
var attack_count: int = 1
## True when the real warrior model is missing and a stand-in is shown.
var is_stand_in: bool = true

# For the lab and the tests; the game uses the functions below. Null while the capsule is shown.
var model: Node3D
var skeleton: Skeleton3D
var animation_player: AnimationPlayer
var graph: AnimationGraph
var rig: RigShape
var metrics: ClipMetrics
var gait_map: GaitMap
## Contract clip name -> Animation, for the clips the model really has.
var clips: Dictionary[StringName, Animation] = {}
var entry: CharacterList.Entry

var _entries: Array[CharacterList.Entry] = []
var _active: int = 0
var _air := AirStates.new()
var _shown_state: StringName = AirStates.LOCOMOTION
var _speed: float = 0.0
var _blend_speed: float = 0.0
var _grounded: bool = true
var _timings: Array[Dictionary] = []
var _attack: int = -1
var _attack_time: float = 0.0
var _attack_ticks: int = 0
var _stance: float = 0.0
var _stance_left: float = 0.0
var _height: float = CAPSULE_HEIGHT_M
# The same two nodes for every model, so whoever keeps a reference never holds a freed one.
var _weapon_base := Node3D.new()
var _weapon_tip := Node3D.new()
var _trail := SwordTrail.new()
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


## The attack clock runs on physics ticks, so its signals come at exact, repeatable moments.
func _physics_process(delta: float) -> void:
	if _attack < 0:
		return
	var timing: Dictionary = _timings[_attack]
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
	_update_trail()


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
	if graph != null and clips.has(ATTACKS[index]):
		# In the air there is nothing to step on: the legs stay in the jump.
		graph.fire(ATTACKS[index], attack_style == AttackStyle.UPPER_BODY or not _grounded)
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
## of the cutting part, and "recover", after which the player may move or attack again.
func get_attack_timing(index: int) -> Dictionary:
	return _timings[clampi(index, 0, _timings.size() - 1)].duplicate()


## Ground speed in m/s at which the feet of clip "walk", "run" or "sprint" do not slide.
## 0.0 for a clip the active model does not have.
func get_natural_speed(clip: StringName) -> float:
	if gait_map != null:
		return gait_map.speeds.get(clip, 0.0)
	return GaitMap.DEFAULT_SPEEDS[clip] if clip == &"walk" or clip == &"run" else 0.0


## What the animation graph is showing: "locomotion", "jump_start", "fall" or "land".
func get_anim_state() -> StringName:
	return _air.state


## Height of the character in metres, for the camera.
func get_height() -> float:
	return _height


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


## Puts the model with this path first in line; adds it when it is not one of the known ones.
func _choose(path: String) -> void:
	for i: int in _entries.size():
		if _entries[i].path == path:
			_active = i
			return
	if ResourceLoader.exists(path):
		_entries.push_front(CharacterList.describe(path))
	else:
		print("CharacterVisual: no model at %s, starting with the first one" % path)


## Loads the active model; one that does not load is dropped from the list.
func _show_active() -> void:
	_remove_model()
	while not _entries.is_empty():
		_active = _active % _entries.size()
		var scene: PackedScene = load(_entries[_active].path) as PackedScene
		if scene != null:
			entry = _entries[_active]
			model = scene.instantiate() as Node3D
			break
		print("CharacterVisual: cannot load %s" % _entries[_active].path)
		_entries.remove_at(_active)
	if model == null:
		_build_capsule()
	else:
		add_child(model)
		_set_up_model()
	is_stand_in = entry.is_stand_in()


func _remove_model() -> void:
	if _weapon_base.get_parent() != null:
		_weapon_base.get_parent().remove_child(_weapon_base)
	if model != null:
		model.queue_free()
		remove_child(model)
	model = null
	skeleton = null
	animation_player = null
	graph = null
	rig = null
	metrics = null
	gait_map = null
	clips.clear()
	_trail.clear()


func _build_capsule() -> void:
	entry = CharacterList.Entry.new()
	entry.display_name = "Capsule"
	_height = CAPSULE_HEIGHT_M
	var capsule := CapsuleMesh.new()
	capsule.radius = 0.3
	capsule.height = _height
	var body := MeshInstance3D.new()
	body.mesh = capsule
	body.position.y = _height * 0.5
	model = body
	add_child(model)
	attack_count = 1
	_timings = [DEFAULT_ATTACK.duplicate()]
	_place_weapon_at_chest()


func _set_up_model() -> void:
	ModelLook.finish(model)
	_height = entry.height if entry.height > 0.0 else _measure_height()
	skeleton = _first_child("Skeleton3D") as Skeleton3D
	animation_player = _first_child("AnimationPlayer") as AnimationPlayer
	if skeleton != null:
		rig = RigShape.new(skeleton, model)
		metrics = ClipMetrics.new(rig)
	_attach_weapon()
	if skeleton != null and animation_player != null and not animation_player.get_animation_list().is_empty():
		_build_graph()
	else:
		_note("has no skeleton or no clips and will not move")
	_read_attacks()


func _first_child(type: String) -> Node:
	var found: Array[Node] = model.find_children("*", type, true, false)
	return found[0] if not found.is_empty() else null


func _build_graph() -> void:
	for clip: StringName in animation_player.get_animation_list():
		clips[clip] = animation_player.get_animation(clip)
		if clip in LOOPED:
			# Godot imports every clip as played once unless its name ends in "loop".
			clips[clip].loop_mode = Animation.LOOP_LINEAR
	var played: Dictionary[StringName, StringName] = {}
	for clip: StringName in clips:
		played[clip] = clip
	for clip: StringName in SUBSTITUTES:
		if not played.has(clip):
			played[clip] = clips.keys()[0]
			for other: StringName in SUBSTITUTES[clip]:
				if played.has(other):
					played[clip] = other
					break
			_note("has no clip '%s', playing '%s'" % [clip, played[clip]])
	for gait: StringName in [&"walk", &"run"]:
		if not clips.has(gait):
			_note("has no clip '%s'" % gait)
	if not rig.has_feet():
		_note("has no foot bones that can be told by their place: ground speeds are defaults")
	if not rig.has_upper_body():
		_note("has no upper body that can be told from the legs: attacks always take the whole body")
	gait_map = GaitMap.new(metrics, clips, entry.speeds)
	graph = AnimationGraph.new(model, animation_player, gait_map, played, _upper_body_tracks())
	_air.jump_start_s = clips[played[&"jump_start"]].length
	_air.land_s = clips[played[&"land"]].length
	_shown_state = _air.state
	graph.jump_to(_shown_state)
	graph.set_speed(_blend_speed, _speed)
	graph.advance(0.0)


## The tracks that move the upper body, for the one-shot's filter.
func _upper_body_tracks() -> Array[NodePath]:
	var paths: Array[NodePath] = []
	for clip: StringName in clips:
		for track: int in clips[clip].get_track_count():
			var path: NodePath = clips[clip].track_get_path(track)
			if path not in paths and skeleton.find_bone(path.get_concatenated_subnames()) in rig.upper_body:
				paths.append(path)
	return paths


func _read_attacks() -> void:
	_timings.clear()
	for attack: StringName in ATTACKS:
		if clips.has(attack):
			_timings.append(_attack_timing(attack))
	if _timings.is_empty():
		_note("has no attack clip")
		_timings.append(DEFAULT_ATTACK.duplicate())
	attack_count = _timings.size()


## From the sidecar where it says so, else measured on the clip, else shares of its length.
func _attack_timing(attack: StringName) -> Dictionary:
	var length: float = clips[attack].length
	var scale_to_clip: float = length / DEFAULT_ATTACK["duration"]
	var timing: Dictionary = {
		"duration": length,
		"hit_start": DEFAULT_ATTACK["hit_start"] * scale_to_clip,
		"hit_end": DEFAULT_ATTACK["hit_end"] * scale_to_clip,
		"recover": length * RECOVER_SHARE,
	}
	timing.merge(metrics.hit_window(clips[attack], _weapon_base.position + _weapon_tip.position), true)
	timing.erase("top_speed")
	var known: Dictionary = entry.attacks.get(attack, {})
	if float(known.get("hit_end", 0.0)) <= length and float(known.get("recover", 0.0)) <= length:
		timing.merge(known, true)
	timing.recover = clampf(timing.recover, timing.hit_end, length)
	return timing


func _measure_height() -> float:
	var top: float = 0.0
	for node: Node in model.find_children("*", "MeshInstance3D", true, false):
		top = maxf(top, (node as MeshInstance3D).mesh.get_aabb().end.y)
	return top if top > 0.5 and top < 4.0 else CAPSULE_HEIGHT_M


func _attach_weapon() -> void:
	if rig == null or rig.weapon < 0:
		_note("has no bone '%s': the sword is hidden" % RigShape.WEAPON_BONE)
		_place_weapon_at_chest()
		return
	var attachment := BoneAttachment3D.new()
	attachment.name = "WeaponHand"
	skeleton.add_child(attachment)
	attachment.bone_name = RigShape.WEAPON_BONE
	var sword: Node3D = _load_sword()
	ModelLook.finish(sword)
	attachment.add_child(sword)
	attachment.add_child(_weapon_base)
	var blade: Vector2 = _blade_span(sword)
	_weapon_base.position = Vector3(0.0, blade.x, 0.0)
	_weapon_tip.position = Vector3(0.0, blade.y - blade.x, 0.0)


func _place_weapon_at_chest() -> void:
	add_child(_weapon_base)
	_weapon_base.position = Vector3(0.0, _height * 0.65, 0.35)
	_weapon_tip.position = Vector3(0.0, 0.0, 0.8)


func _load_sword() -> Node3D:
	var scene: PackedScene = load(SWORD) as PackedScene if ResourceLoader.exists(SWORD) else null
	if scene != null:
		return scene.instantiate() as Node3D
	print("CharacterVisual: no %s, using a plain blade" % SWORD)
	var box := BoxMesh.new()
	box.size = Vector3(0.05, 0.9, 0.012)
	var blade := MeshInstance3D.new()
	blade.mesh = box
	blade.position.y = 0.35
	var root := Node3D.new()
	root.add_child(blade)
	return root


## Heights along the weapon's +Y at which the blade begins (just above the widest part, the
## crossguard) and ends, from the vertices of its meshes.
func _blade_span(sword: Node3D) -> Vector2:
	var widest: float = 0.0
	var points: PackedVector3Array = []
	for node: Node in [sword] + sword.find_children("*", "MeshInstance3D", true, false):
		if not node is MeshInstance3D:
			continue
		var instance := node as MeshInstance3D
		var place: Transform3D = instance.transform if instance != sword else Transform3D.IDENTITY
		for surface: int in instance.mesh.get_surface_count():
			for point: Vector3 in instance.mesh.surface_get_arrays(surface)[Mesh.ARRAY_VERTEX]:
				points.append(place * point)
				widest = maxf(widest, absf(points[-1].x))
	var guard: float = 0.0
	var tip: float = 0.0
	for point: Vector3 in points:
		tip = maxf(tip, point.y)
		if absf(point.x) > widest * 0.9:
			guard = maxf(guard, point.y)
	# A weapon without a crossguard (the plain box) is as wide at the tip as anywhere.
	return Vector2(guard if guard < tip * 0.5 else 0.0, tip)


func _update_trail() -> void:
	var strength: float = 0.0
	if _attack >= 0 and rig.weapon >= 0:
		var timing: Dictionary = _timings[_attack]
		strength = smoothstep(timing.hit_start - TRAIL_LEAD_S, timing.hit_start + TRAIL_LEAD_S, _attack_time) \
				* (1.0 - smoothstep(timing.hit_end - TRAIL_TAIL_S, timing.hit_end + TRAIL_TAIL_S, _attack_time))
	# The bone attachment moves later in the frame, so ask the skeleton for this frame's pose, and
	# take the body where it is drawn (between two physics ticks), not where it is simulated.
	if rig.weapon >= 0:
		var hand: Transform3D = skeleton.get_global_transform_interpolated() * skeleton.get_bone_global_pose(rig.weapon)
		_trail.add_sample(hand * _weapon_base.position, hand * (_weapon_base.position + _weapon_tip.position), _clock, strength)


func _note(what: String) -> void:
	print("CharacterVisual: %s %s" % [entry.display_name, what])
