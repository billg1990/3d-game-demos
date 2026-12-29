class_name AirStates
extends RefCounted
## Decides, once per physics tick, whether the character is on its legs, pushing off, falling or
## landing. Pure logic: the animation graph shows what this says, and the capsule stand-in, which
## has no animations, still answers get_anim_state() correctly.

const LOCOMOTION: StringName = &"locomotion"
const JUMP_START: StringName = &"jump_start"
const FALL: StringName = &"fall"
const LAND: StringName = &"land"

## Walking off a step shorter than this many seconds in the air does not leave locomotion.
const LEDGE_GRACE_S: float = 0.12
## jump_start gives way to fall after this long, however long its clip is.
const JUMP_START_MAX_S: float = 0.3
## The push-off is believed for this long while the body still reports the ground under its feet.
const LIFT_OFF_WAIT_S: float = 0.12
## A shorter time in the air than this ends without the land clip.
const LAND_MIN_AIR_S: float = 0.25
## The land clip gives way after this long when standing ...
const LAND_MAX_S: float = 0.6
## ... and after this long when the body moves faster than MOVING_M_S, so the legs do not freeze.
const LAND_MOVING_S: float = 0.09
const MOVING_M_S: float = 0.8

var state: StringName = LOCOMOTION
## Clip lengths in seconds; the visual sets them for each model.
var jump_start_s: float = JUMP_START_MAX_S
var land_s: float = LAND_MAX_S

var _in_state_s: float = 0.0
var _air_s: float = 0.0
var _left_ground: bool = false


func jump() -> void:
	_enter(JUMP_START)
	_air_s = 0.0
	_left_ground = false


func reset() -> void:
	_enter(LOCOMOTION)
	_air_s = 0.0


func update(delta: float, speed: float, vertical_velocity: float, on_floor: bool) -> void:
	_in_state_s += delta
	if on_floor:
		_on_floor(speed)
	else:
		_in_air(delta, vertical_velocity)


func _on_floor(speed: float) -> void:
	match state:
		JUMP_START:
			if _left_ground:
				_touch_down()
			elif _in_state_s > LIFT_OFF_WAIT_S:
				_enter(LOCOMOTION)
		FALL:
			_touch_down()
		LAND:
			var limit: float = LAND_MOVING_S if speed > MOVING_M_S else minf(land_s, LAND_MAX_S)
			if _in_state_s >= limit:
				_enter(LOCOMOTION)
	_air_s = 0.0


func _in_air(delta: float, vertical_velocity: float) -> void:
	_air_s += delta
	_left_ground = true
	match state:
		JUMP_START:
			if vertical_velocity <= 0.0 or _in_state_s >= minf(jump_start_s, JUMP_START_MAX_S):
				_enter(FALL)
		LOCOMOTION, LAND:
			if _air_s > LEDGE_GRACE_S:
				_enter(FALL)


func _touch_down() -> void:
	_enter(LAND if _air_s >= LAND_MIN_AIR_S else LOCOMOTION)


func _enter(next: StringName) -> void:
	state = next
	_in_state_s = 0.0
