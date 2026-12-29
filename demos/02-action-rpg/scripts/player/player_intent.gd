class_name PlayerIntent
extends RefCounted
## What the player wants in one physics tick. Normally read from the keyboard and mouse; a test sets
## Player.scripted_intent and drives the body exactly.

## In camera space: x to the right, y away from the camera. At most 1 long.
var move: Vector2 = Vector2.ZERO
var walk: bool = false
var sprint: bool = false
## True only in the tick in which the key went down.
var jump_pressed: bool = false
var jump_held: bool = false
## True only in the tick in which the button went down.
var attack_pressed: bool = false


## The held keys. Presses are events and are added by the Player, which also remembers whether `walking`
## is switched on.
static func from_keyboard(walking: bool) -> PlayerIntent:
	var intent := PlayerIntent.new()
	# Cmd belongs to system shortcuts (Cmd+W, Cmd+S). Ctrl is not used at all: on macOS, Ctrl with an arrow
	# key or Space belongs to the system too.
	if Input.is_key_pressed(KEY_META):
		return intent
	intent.move = Vector2(_axis(KEY_A, KEY_D), _axis(KEY_S, KEY_W)).limit_length(1.0)
	intent.sprint = Input.is_key_pressed(KEY_SHIFT)
	intent.walk = walking and not intent.sprint
	intent.jump_held = Input.is_physical_key_pressed(KEY_SPACE)
	return intent


## Held keys are polled: Godot forgets them when the window loses focus, so none can get stuck.
static func _axis(negative: Key, positive: Key) -> float:
	return (
		float(Input.is_physical_key_pressed(positive))
		- float(Input.is_physical_key_pressed(negative))
	)
