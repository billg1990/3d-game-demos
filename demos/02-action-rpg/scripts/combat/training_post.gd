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

## The meshes of all posts, made by the first one.
static var _shared_rocker: ArrayMesh
static var _shared_wedges: ArrayMesh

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
	if _shared_rocker == null:
		_make_shared_meshes()
	var rocking := MeshInstance3D.new()
	rocking.name = "Post"
	rocking.mesh = _shared_rocker
	_rocker.add_child(rocking)
	var wedges := MeshInstance3D.new()
	wedges.name = "Wedges"
	wedges.mesh = _shared_wedges
	add_child(wedges)


## Builds the two meshes that every post shares: what rocks (post, top, cross arm, rope) and the
## wedges that stay in the ground. Each is one surface with one material, so a post costs two draw
## calls per pass; as twenty small meshes it cost twenty, and ten posts were more than half of the
## game's draw calls at the start.
static func _make_shared_meshes() -> void:
	var material := ShaderMaterial.new()
	material.shader = WOOD
	material.set_shader_parameter(&"base_color", Color("a5845f"))
	material.set_shader_parameter(&"dark_color", Color("5c4430"))
	material.set_shader_parameter(&"rope_base_color", Color("c9b083"))
	material.set_shader_parameter(&"rope_dark_color", Color("7d6540"))

	var rocking := MergedParts.new()
	rocking.add(_cylinder(RADIUS * 1.08, RADIUS * 0.94, HEIGHT + 0.1), Transform3D(Basis.IDENTITY, Vector3(0.0, HEIGHT * 0.5 - 0.05, 0.0)), 0.0)
	# A pointed, hewn top.
	rocking.add(_cylinder(RADIUS * 0.94, RADIUS * 0.45, 0.07), Transform3D(Basis.IDENTITY, Vector3(0.0, HEIGHT + 0.035, 0.0)), 0.0)
	# The cross arm that turns a post into an opponent.
	rocking.add(_cylinder(0.05, 0.04, 0.8), Transform3D(Basis.from_euler(Vector3(0.0, 0.0, deg_to_rad(90.0))), Vector3(0.0, 1.34, 0.0)), 0.0)
	# Rope: a padded band at chest height and a short one above the arm.
	for i: int in 9:
		rocking.add(_coil(RADIUS + 0.018), _coil_place(0.92 + 0.036 * i), 1.0)
	for i: int in 3:
		rocking.add(_coil(RADIUS + 0.012), _coil_place(1.47 + 0.034 * i), 1.0)
	_shared_rocker = rocking.commit(material)

	# Trodden wedges at the foot.
	var wedges := MergedParts.new()
	var wedge := BoxMesh.new()
	wedge.size = Vector3(0.09, 0.2, 0.06)
	for i: int in 5:
		var angle: float = TAU * i / 5.0 + 0.3
		wedges.add(wedge, Transform3D(
			Basis.from_euler(Vector3(-0.35, angle, 0.0)),
			Vector3(sin(angle), 0.0, cos(angle)) * (RADIUS + 0.035) + Vector3.UP * 0.02
		), 0.0)
	_shared_wedges = wedges.commit(material)


static func _cylinder(bottom: float, top: float, height: float) -> CylinderMesh:
	var mesh := CylinderMesh.new()
	mesh.bottom_radius = bottom
	mesh.top_radius = top
	mesh.height = height
	mesh.radial_segments = 14
	mesh.rings = 1
	return mesh


static func _coil(radius: float) -> TorusMesh:
	var mesh := TorusMesh.new()
	mesh.inner_radius = radius - 0.02
	mesh.outer_radius = radius + 0.02
	mesh.rings = 24
	mesh.ring_segments = 8
	return mesh


## No coil lies quite level.
static func _coil_place(height: float) -> Transform3D:
	var turn := Basis.from_euler(Vector3(0.05 * sin(height * 90.0), height * 40.0, 0.05 * cos(height * 70.0)))
	return Transform3D(turn, Vector3(0.0, height, 0.0))


## Several simple meshes joined into one surface. Each vertex keeps the position it had in its own
## part (and whether the part is rope) in the custom channel, because the wood shader draws its
## grain from that position.
class MergedParts:
	var _vertices := PackedVector3Array()
	var _normals := PackedVector3Array()
	var _custom := PackedFloat32Array()
	var _indices := PackedInt32Array()

	func add(part: PrimitiveMesh, place: Transform3D, rope: float) -> void:
		var arrays: Array = part.get_mesh_arrays()
		var own: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
		var first: int = _vertices.size()
		_vertices.append_array(place * own)
		_normals.append_array(Transform3D(place.basis, Vector3.ZERO) * (arrays[Mesh.ARRAY_NORMAL] as PackedVector3Array))
		for vertex: Vector3 in own:
			_custom.append_array(PackedFloat32Array([vertex.x, vertex.y, vertex.z, rope]))
		for index: int in arrays[Mesh.ARRAY_INDEX] as PackedInt32Array:
			_indices.append(first + index)

	func commit(material: Material) -> ArrayMesh:
		var arrays: Array = []
		arrays.resize(Mesh.ARRAY_MAX)
		arrays[Mesh.ARRAY_VERTEX] = _vertices
		arrays[Mesh.ARRAY_NORMAL] = _normals
		arrays[Mesh.ARRAY_CUSTOM0] = _custom
		arrays[Mesh.ARRAY_INDEX] = _indices
		var mesh := ArrayMesh.new()
		mesh.add_surface_from_arrays(
			Mesh.PRIMITIVE_TRIANGLES, arrays, [], {}, Mesh.ARRAY_CUSTOM_RGBA_FLOAT << Mesh.ARRAY_FORMAT_CUSTOM0_SHIFT
		)
		mesh.surface_set_material(0, material)
		return mesh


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
