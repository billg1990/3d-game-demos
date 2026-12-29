class_name FakeVisual
extends CharacterVisual
## A test double: an invisible character with known speeds and attack timings, so that the tests of
## the player do not change with the animation clips.

var first_timing: Dictionary = {"duration": 0.9, "hit_start": 0.3, "hit_end": 0.45, "chain": 0.6, "recover": 0.6}
## Timing of the second attack, if it differs from the first.
var second_timing: Dictionary = {}
## Slowest and fastest ground speed the pretended legs can follow.
var speed_limits := Vector2(0.0, 100.0)
var speeds: Dictionary[StringName, float] = {&"walk": 1.4, &"run": 3.4, &"sprint": 5.0}
var height: float = 1.8
## Everything the player told it, for the tests.
var jumps: int = 0
var attacks: Array[int] = []
var cancels: int = 0
var on_floor: bool = true

var _time: float = -1.0
var _index: int = 0


# These two replace those of CharacterVisual completely: Godot runs only the most derived one.
func _ready() -> void:
	attack_count = 2


## The nodes that CharacterVisual makes for itself are not in the tree here, so free them by hand.
func _notification(what: int) -> void:
	if what != NOTIFICATION_PREDELETE:
		return
	for property: Dictionary in get_property_list():
		if property.usage & PROPERTY_USAGE_SCRIPT_VARIABLE and property.type == TYPE_OBJECT:
			var node := get(property.name) as Node
			if node != null and node.get_parent() == null:
				node.free()


func _physics_process(delta: float) -> void:
	if _time < 0.0:
		return
	var timing: Dictionary = get_attack_timing(_index)
	var before: float = _time
	_time += delta
	if before < timing.hit_start and _time >= timing.hit_start:
		attack_hit_started.emit(_index)
	if before < timing.hit_end and _time >= timing.hit_end:
		attack_hit_ended.emit(_index)
	if _time >= timing.duration:
		_time = -1.0
		attack_finished.emit(_index)


func update_motion(_horizontal_speed: float, _vertical_velocity: float, floor_contact: bool) -> void:
	on_floor = floor_contact


func play_jump() -> void:
	jumps += 1


func play_attack(index: int = 0) -> bool:
	if index < 0 or index >= attack_count:
		return false
	attacks.append(index)
	_index = index
	_time = 0.0
	return true


func cancel_attack() -> void:
	if _time >= 0.0:
		_time = -1.0
		cancels += 1
		attack_finished.emit(_index)


func is_attacking() -> bool:
	return _time >= 0.0


func get_attack_timing(attack: int) -> Dictionary:
	return second_timing if attack == 1 and not second_timing.is_empty() else first_timing


func get_natural_speed(clip: StringName) -> float:
	return speeds.get(clip, 0.0)


func get_speed_limits() -> Vector2:
	return speed_limits


func get_character_info() -> Dictionary:
	return {"name": get_character_name(), "file": "", "route": "", "made_by": "", "stand_in": true}


func get_anim_state() -> StringName:
	return &"locomotion" if on_floor else &"fall"


func get_height() -> float:
	return height


func cycle_character(_step: int = 1) -> void:
	character_changed.emit(get_character_name())


func get_character_name() -> String:
	return "Test double"


func get_character_count() -> int:
	return 1
