extends Node3D
## The level alone, without player and HUD, for pictures of the world (tests/shots_world.gd).

@onready var level: ForestLevel = $World
@onready var camera: Camera3D = $Camera


func _ready() -> void:
	# It jumps from place to place; interpolation would show the way there.
	camera.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	var view: Dictionary = level.get_views()[0]
	look(view.position, view.target, view.fov_deg)


func look(from: Vector3, target: Vector3, fov_deg: float) -> void:
	camera.fov = fov_deg
	# Straight down there is no "up" to hold on to: put north at the top of the picture.
	var up: Vector3 = Vector3.FORWARD if absf((target - from).normalized().y) > 0.99 else Vector3.UP
	camera.look_at_from_position(from, target, up)


func _exit_tree() -> void:
	DevTools.quit_barrier()
