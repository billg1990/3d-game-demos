class_name TrainingPost
extends StaticBody3D
## A post to practise on. A blow rocks it like a damped spring, knocks off a few chips and is counted.
## Its collider does not move: the post tilts by a few degrees only.

const HEIGHT := 1.72
const RADIUS := 0.13
## Swings per second of the rocking, and how fast it dies down (per second).
const ROCK_FREQUENCY := 3.4
const ROCK_DAMPING := 5.0
## Tilt of the first swing after a normal blow, degrees.
const ROCK_ANGLE := 9.0
const MAX_ANGLE := 14.0
const SETTLED := 0.0005

const WOOD := preload("res://shaders/post_wood.gdshader")

var hits: int = 0

# Everything that rocks, turning about the point where the post enters the ground.
var _rocker := Node3D.new()
var _chips := CPUParticles3D.new()
## Tilt about the x and z axes in radians, and its speed.
var _tilt: Vector2 = Vector2.ZERO
var _tilt_speed: Vector2 = Vector2.ZERO


func _ready() -> void:
	collision_layer = Player.LAYER_WORLD | Player.LAYER_HITTABLE
	collision_mask = 0
	var cylinder := CylinderShape3D.new()
	cylinder.radius = RADIUS + 0.03
	cylinder.height = HEIGHT
	var shape := CollisionShape3D.new()
	shape.shape = cylinder
	shape.position.y = HEIGHT * 0.5
	add_child(shape)
	add_child(_rocker)
	_build_post()
	_build_chips()
	set_physics_process(false)


func take_hit(info: HitInfo) -> void:
	hits += 1
	# A push along its own +x turns the post about -z, one along +z about +x. The speed is what a spring
	# needs at rest to swing out to ROCK_ANGLE.
	var push: float = deg_to_rad(ROCK_ANGLE) * TAU * ROCK_FREQUENCY * 1.25 * info.strength
	var along: Vector3 = global_basis.inverse() * info.direction
	_tilt_speed += Vector2(along.z, -along.x) * push
	_chips.global_position = info.position
	_chips.direction = to_local(global_position - info.direction + Vector3.UP * 0.7)
	_chips.seed = hits  # repeatable pictures
	_chips.restart(true)
	set_physics_process(true)


## Current tilt in degrees.
func get_tilt() -> float:
	return rad_to_deg(_tilt.length())


func _physics_process(delta: float) -> void:
	var stiffness: float = pow(TAU * ROCK_FREQUENCY, 2.0)
	_tilt_speed += (-stiffness * _tilt - 2.0 * ROCK_DAMPING * _tilt_speed) * delta
	_tilt = (_tilt + _tilt_speed * delta).limit_length(deg_to_rad(MAX_ANGLE))
	if _tilt.length() < SETTLED and _tilt_speed.length() < SETTLED * 20.0:
		_tilt = Vector2.ZERO
		_tilt_speed = Vector2.ZERO
		set_physics_process(false)
	_rocker.rotation = Vector3(_tilt.x, 0.0, _tilt.y)


func _build_post() -> void:
	var wood: ShaderMaterial = _material(Color("a5845f"), Color("5c4430"), 0.0)
	var rope: ShaderMaterial = _material(Color("c9b083"), Color("7d6540"), 1.0)
	_add_cylinder(RADIUS * 1.08, RADIUS * 0.94, HEIGHT + 0.1, HEIGHT * 0.5 - 0.05, wood)
	# A pointed, hewn top.
	_add_cylinder(RADIUS * 0.94, RADIUS * 0.45, 0.07, HEIGHT + 0.035, wood)
	# The cross arm that turns a post into an opponent.
	var arm: MeshInstance3D = _add_cylinder(0.05, 0.04, 0.8, 0.0, wood)
	arm.rotation_degrees = Vector3(0.0, 0.0, 90.0)
	arm.position = Vector3(0.0, 1.34, 0.0)
	# Rope: a padded band at chest height and a short one above the arm.
	for i: int in 9:
		_add_coil(RADIUS + 0.018, 0.92 + 0.036 * i, rope)
	for i: int in 3:
		_add_coil(RADIUS + 0.012, 1.47 + 0.034 * i, rope)
	# Trodden wedges at the foot.
	for i: int in 5:
		var wedge := MeshInstance3D.new()
		var mesh := BoxMesh.new()
		mesh.size = Vector3(0.09, 0.2, 0.06)
		mesh.material = wood
		wedge.mesh = mesh
		var angle: float = TAU * i / 5.0 + 0.3
		wedge.position = Vector3(sin(angle), 0.0, cos(angle)) * (RADIUS + 0.035) + Vector3.UP * 0.02
		wedge.rotation = Vector3(-0.35, angle, 0.0)
		add_child(wedge)


func _build_chips() -> void:
	var chip := BoxMesh.new()
	chip.size = Vector3(0.045, 0.012, 0.02)
	var material := StandardMaterial3D.new()
	material.albedo_color = Color("b48a5a")
	material.roughness = 0.9
	chip.material = material
	_chips.mesh = chip
	_chips.emitting = false
	_chips.one_shot = true
	_chips.explosiveness = 0.95
	_chips.amount = 14
	_chips.lifetime = 0.9
	_chips.local_coords = false
	_chips.use_fixed_seed = true
	_chips.emission_shape = CPUParticles3D.EMISSION_SHAPE_SPHERE
	_chips.emission_sphere_radius = 0.06
	_chips.spread = 50.0
	_chips.initial_velocity_min = 1.4
	_chips.initial_velocity_max = 3.4
	_chips.angular_velocity_min = -720.0
	_chips.angular_velocity_max = 720.0
	_chips.angle_max = 360.0
	_chips.particle_flag_rotate_y = true
	_chips.scale_amount_min = 0.5
	_chips.scale_amount_max = 1.3
	_chips.gravity = Vector3(0.0, -9.8, 0.0)
	add_child(_chips)


func _material(light: Color, dark: Color, twist: float) -> ShaderMaterial:
	var material := ShaderMaterial.new()
	material.shader = WOOD
	material.set_shader_parameter(&"base_color", light)
	material.set_shader_parameter(&"dark_color", dark)
	material.set_shader_parameter(&"twist", twist)
	return material


func _add_cylinder(
	bottom: float, top: float, height: float, middle: float, material: Material
) -> MeshInstance3D:
	var mesh := CylinderMesh.new()
	mesh.bottom_radius = bottom
	mesh.top_radius = top
	mesh.height = height
	mesh.radial_segments = 14
	mesh.rings = 1
	mesh.material = material
	var instance := MeshInstance3D.new()
	instance.mesh = mesh
	instance.position.y = middle
	_rocker.add_child(instance)
	return instance


func _add_coil(radius: float, height: float, material: Material) -> void:
	var mesh := TorusMesh.new()
	mesh.inner_radius = radius - 0.02
	mesh.outer_radius = radius + 0.02
	mesh.rings = 24
	mesh.ring_segments = 8
	mesh.material = material
	var instance := MeshInstance3D.new()
	instance.mesh = mesh
	instance.position.y = height
	# No coil lies quite level.
	instance.rotation = Vector3(0.05 * sin(height * 90.0), height * 40.0, 0.05 * cos(height * 70.0))
	_rocker.add_child(instance)
