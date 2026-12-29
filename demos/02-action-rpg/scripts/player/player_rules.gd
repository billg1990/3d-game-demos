class_name PlayerRules
extends RefCounted
## When the player may jump and attack: the states, the grace times and the button memory. Knows
## nothing about bodies, input devices or animation, so a test can step it without a scene.
##
## Once per physics tick the Player calls begin_tick() with the facts of the last tick, then asks
## take_jump() and take_attack(), and at the end end_tick() with where the body ended up.

enum State { GROUND, AIR, ATTACK }

const NEVER := 1000.0
## A moment that falls exactly on a tick must not be missed because of rounding in a sum of ticks.
const HAIR := 0.0001

## Seconds after walking off a ledge in which a jump still works.
var coyote_time: float = 0.12
## Seconds a jump press is remembered before landing.
var jump_buffer: float = 0.12
## Seconds an attack press in the air is remembered before landing.
var attack_buffer: float = 0.15

var state: State = State.GROUND
## Seconds since the current attack began; only meaningful in State.ATTACK.
var attack_time: float = 0.0
## Which attack is running (0-based).
var attack_index: int = 0
## Another swing follows as soon as the current one lets the next link of the chain begin.
var attack_queued: bool = false

var _hit_start: float = 0.0
## From this moment a queued swing starts; the player is free to walk and jump only from _recover on.
var _chain: float = 0.0
var _recover: float = 0.0
var _since_floor: float = NEVER
var _since_jump_press: float = NEVER
var _since_attack_press: float = NEVER


## Forgets all presses and stands still on the ground.
func reset() -> void:
	state = State.GROUND
	attack_queued = false
	_since_floor = 0.0
	_since_jump_press = NEVER
	_since_attack_press = NEVER


## Advances the clocks and notes this tick's presses.
func begin_tick(delta: float, jump_pressed: bool, attack_pressed: bool) -> void:
	_since_jump_press = 0.0 if jump_pressed else _since_jump_press + delta
	_since_attack_press = 0.0 if attack_pressed else _since_attack_press + delta
	if state == State.ATTACK:
		attack_time += delta
		# A press before the blade cuts is the same nervous click that started the swing, one after the
		# swing has recovered begins a new series.
		if attack_pressed and attack_time >= _hit_start and attack_time < _recover:
			attack_queued = true


## True from the moment in which the running attack lets go of the player.
func has_recovered() -> bool:
	return state != State.ATTACK or attack_time >= _recover


## True when a jump starts in this tick. Uses up the press.
func take_jump() -> bool:
	var near_floor: bool = _since_floor <= coyote_time
	if _since_jump_press > jump_buffer or not near_floor or not has_recovered():
		return false
	_since_jump_press = NEVER
	_since_floor = NEVER
	attack_queued = false
	state = State.AIR
	return true


## The index of the attack that starts in this tick, or -1. Uses up the press.
func take_attack(attack_count: int) -> int:
	if state == State.AIR:
		return -1
	if state == State.ATTACK:
		if attack_queued and attack_time + HAIR >= _chain:
			return (attack_index + 1) % maxi(attack_count, 1)
		return 0 if _since_attack_press == 0.0 and has_recovered() else -1
	return 0 if _since_attack_press <= attack_buffer else -1


## The attack from take_attack() really started; `timing` is CharacterVisual.get_attack_timing().
func start_attack(index: int, timing: Dictionary) -> void:
	state = State.ATTACK
	attack_index = index
	attack_time = 0.0
	attack_queued = false
	_since_attack_press = NEVER
	var duration: float = timing.get("duration", 0.0)
	_hit_start = clampf(timing.get("hit_start", 0.0) as float, 0.0, duration)
	_recover = clampf(timing.get("recover", duration) as float, _hit_start, duration)
	_chain = clampf(timing.get("chain", _recover) as float, _hit_start, _recover)


## The clip is over, whatever its timings said: a queued swing may follow now.
func recover_now() -> void:
	_recover = 0.0
	_chain = 0.0


func end_attack() -> void:
	if state == State.ATTACK:
		state = State.GROUND
		attack_queued = false


## Where the body ended up in this tick. Off the floor an attack goes on for the coyote time, so a
## bump under the feet does not end it.
func end_tick(delta: float, on_floor: bool) -> void:
	if on_floor:
		_since_floor = 0.0
		if state == State.AIR:
			state = State.GROUND
		return
	_since_floor += delta
	if state == State.GROUND or (state == State.ATTACK and _since_floor > coyote_time):
		state = State.AIR
		attack_queued = false


func get_state_name() -> String:
	return (State.keys()[state] as String).capitalize()
