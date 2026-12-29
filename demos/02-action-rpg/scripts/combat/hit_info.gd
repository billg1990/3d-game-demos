class_name HitInfo
extends RefCounted
## One blow, as told to whatever it lands on. Anything on physics layer 3 (hittable) that wants to
## react implements `func take_hit(info: HitInfo) -> void`.

## Where the blade meets the target, world space.
var position: Vector3
## Unit vector the target is pushed along, world space.
var direction: Vector3
## 1 is a normal swing.
var strength: float


func _init(at: Vector3, along: Vector3, force := 1.0) -> void:
	position = at
	direction = along
	strength = force
