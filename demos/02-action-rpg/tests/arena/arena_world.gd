class_name ArenaWorld
extends GameWorld
## The test level: simple shapes at known places, so that a test can state what must happen.
## scenes/arena.tscn is the real game with this world in place of the forest.
##
##   x east, z south, y up, metres. The start is at the origin and looks along +z (yaw 0).
##   Floor: y = 0 from -40 to 40 in x and z. Bounds: -30 to 30. Free running lane: z = -4.
##   Trench: z -18 to -8, all along x. Banks of 26.6 degrees; water level -0.25.
##     deep part: bottom -1.5 (1.25 m of water)
##     cliff:     x 18 to 26 on the south side: 71.6 degrees, from dry ground to the bottom in 0.5 m
##     ford:      x -12 to -6, bottom -0.5 (0.25 m); from there to the deep part 2 m of 26.6 degrees
##   Bridge: deck x 4 to 7, z -19 to -7, top at 0.15 (a step up from the floor).
##   Ramp of 20 degrees: x 12 to 16, rises along +z from z 2 to 18, then a platform to z 24.
##   Ramp of 50 degrees: x 18 to 22, rises from z 2 to 6, then a platform to z 10.
##   Ledge: x 24 to 29, z 2 to 10, 1.2 high.
##   Low stairs:  x -16 to -12, six steps of 0.15 (0.35 deep) from z 2, then level to z 10.
##   High stairs: x -22 to -18, four steps of 0.3 (0.45 deep) from z 2, then level to z 10.
##   Wall: x -8 to 0, z 19.8 to 20.2, 4 high. Pillar: x 6, z 22, radius 0.3, 5 high.
##   Low roof: x -28 to -20, z 14 to 22, underside at 2.1.
## The training posts are set up by main.gd: three in front of the start, one at x 27, z -27.

const FLOOR_HALF := 40.0
const CELL := 0.5
const WATER_LEVEL := -0.25
const FORD_BOTTOM := -0.5
const DEEP_BOTTOM := -1.5
const RAMP_HEIGHT := 5.8235  # 16 m at 20 degrees
const CLIFF := Vector2(18.0, 26.0)
const STEEP_HEIGHT := 4.767  # 4 m at 50 degrees
const PILLAR := Vector3(6.0, 0.0, 22.0)
const BRIDGE_TOP := 0.15

## What the game told the world, for tests: [[origin, direction, radius], ...] and
## [[position, strength], ...].
var slashes: Array[Array] = []
var splashes: Array[Array] = []
var actor_position: Vector3

var _stone: StandardMaterial3D = _checker(Color("9a9a90"), Color("86867d"))
var _grass: StandardMaterial3D = _checker(Color("6d8a4c"), Color("5f7c42"))


func _ready() -> void:
	_build_light()
	_build_floor()
	_build_water()
	_build_ramp(Rect2(12.0, 2.0, 4.0, 16.0), RAMP_HEIGHT)
	_add_box(AABB(Vector3(12.0, 0.0, 18.0), Vector3(4.0, RAMP_HEIGHT, 6.0)))
	_build_ramp(Rect2(18.0, 2.0, 4.0, 4.0), STEEP_HEIGHT)
	_add_box(AABB(Vector3(18.0, 0.0, 6.0), Vector3(4.0, STEEP_HEIGHT, 4.0)))
	_add_box(AABB(Vector3(24.0, 0.0, 2.0), Vector3(5.0, 1.2, 8.0)))
	for i: int in 6:
		var z: float = 2.0 + 0.35 * i
		_add_box(AABB(Vector3(-16.0, 0.0, z), Vector3(4.0, 0.15 * (i + 1), 10.0 - z)))
	for i: int in 4:
		var z: float = 2.0 + 0.45 * i
		_add_box(AABB(Vector3(-22.0, 0.0, z), Vector3(4.0, 0.3 * (i + 1), 10.0 - z)))
	_add_box(AABB(Vector3(-8.0, 0.0, 19.8), Vector3(8.0, 4.0, 0.4)))
	_add_box(AABB(Vector3(4.0, BRIDGE_TOP - 0.2, -19.0), Vector3(3.0, 0.2, 12.0)))
	_add_box(AABB(Vector3(-28.0, 2.1, 14.0), Vector3(8.0, 0.2, 8.0)))
	_add_cylinder(PILLAR, 0.3, 5.0)
	built.emit()


# --- GameWorld ---


func get_spawn_transform() -> Transform3D:
	return Transform3D.IDENTITY


func get_bounds() -> Rect2:
	return Rect2(-30.0, -30.0, 60.0, 60.0)


func get_ground_height(x: float, z: float) -> float:
	var height: float = _floor_height(x, z)
	if x >= 12.0 and x <= 16.0 and z >= 2.0 and z <= 24.0:
		return minf((z - 2.0) / 16.0, 1.0) * RAMP_HEIGHT
	if x >= 18.0 and x <= 22.0 and z >= 2.0 and z <= 10.0:
		return minf((z - 2.0) / 4.0, 1.0) * STEEP_HEIGHT
	if x >= 24.0 and x <= 29.0 and z >= 2.0 and z <= 10.0:
		return 1.2
	if x >= -16.0 and x <= -12.0 and z >= 2.0 and z <= 10.0:
		return minf(floorf((z - 2.0) / 0.35) + 1.0, 6.0) * 0.15
	if x >= -22.0 and x <= -18.0 and z >= 2.0 and z <= 10.0:
		return minf(floorf((z - 2.0) / 0.45) + 1.0, 4.0) * 0.3
	return height


func get_ground_normal(x: float, z: float) -> Vector3:
	const SPAN := 0.05
	return Vector3(
		get_ground_height(x - SPAN, z) - get_ground_height(x + SPAN, z), 2.0 * SPAN,
		get_ground_height(x, z - SPAN) - get_ground_height(x, z + SPAN)
	).normalized()


func get_water_level() -> float:
	return WATER_LEVEL


func get_max_wade_depth() -> float:
	return 0.4


func get_landmarks() -> Array[Dictionary]:
	return [
		{"name": "start", "type": "clearing", "position": Vector3.ZERO, "radius_m": 8.0},
		{"name": "ford", "type": "ford", "position": Vector3(-9.0, FORD_BOTTOM, -13.0), "radius_m": 3.0},
		{
			"name": "bridge", "type": "bridge", "position": Vector3(5.5, BRIDGE_TOP, -13.0),
			"radius_m": 6.0,
		},
		{"name": "wall", "type": "wall", "position": Vector3(-4.0, 0.0, 19.8), "radius_m": 4.0},
		{"name": "pillar", "type": "trunk", "position": PILLAR, "radius_m": 0.3},
	]


## One spot that is good, one on ground that is too steep and one in the river.
func get_targets() -> Array[Dictionary]:
	return [
		{"position": Vector3(27.0, 0.0, -27.0), "yaw": 1.0}, {"position": Vector3(20.0, 2.4, 4.0), "yaw": 0.0},
		{"position": Vector3(0.0, -1.5, -13.0), "yaw": 0.0},
	]


func set_actor_position(actor: Vector3) -> void:
	actor_position = actor


func apply_slash(origin: Vector3, direction: Vector3, radius: float) -> void:
	slashes.append([origin, direction, radius])


func apply_splash(at: Vector3, strength: float) -> void:
	splashes.append([at, strength])


func get_stats() -> Dictionary:
	var stats: Dictionary = {"level": "test arena", "splashes": splashes.size()}
	# As many lines as the forest reports, or the layout test would miss an overlay that is too long.
	for i: int in 10:
		stats["filler_%d" % i] = 123456
	return stats


# --- Building ---


## The floor with its trench: straight pieces that meet on grid points, except along the ford's edges.
static func _floor_height(x: float, z: float) -> float:
	var is_cliff: bool = x >= CLIFF.x and x <= CLIFF.y
	var bank: float = maxf(-minf((-8.0 - z) * (6.0 if is_cliff else 1.0), z + 18.0) * 0.5, DEEP_BOTTOM)
	var beside_ford: float = maxf(absf(x + 9.0) - 3.0, 0.0)
	return minf(maxf(bank, FORD_BOTTOM - beside_ford * 0.5), 0.0)


func _build_floor() -> void:
	var count: int = int(2.0 * FLOOR_HALF / CELL) + 1
	var heights := PackedFloat32Array()
	var tool := SurfaceTool.new()
	tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	for row: int in count:
		for column: int in count:
			var x: float = column * CELL - FLOOR_HALF
			var z: float = row * CELL - FLOOR_HALF
			heights.append(_floor_height(x, z))
			tool.add_vertex(Vector3(x, _floor_height(x, z), z))
	for row: int in count - 1:
		for column: int in count - 1:
			var i: int = row * count + column
			for index: int in [i, i + 1, i + count, i + 1, i + count + 1, i + count] as Array[int]:
				tool.add_index(index)
	tool.generate_normals()
	tool.set_material(_grass)
	var shape := HeightMapShape3D.new()
	shape.map_width = count
	shape.map_depth = count
	shape.map_data = heights
	var body: StaticBody3D = _add_body(shape, tool.commit(), Transform3D.IDENTITY)
	# A height map has one sample per unit; the collider node scales that to the grid.
	(body.get_child(0) as CollisionShape3D).scale = Vector3(CELL, 1.0, CELL)


func _build_ramp(area: Rect2, height: float) -> void:
	var low: float = area.position.y
	var high: float = area.end.y
	var left: float = area.position.x
	var right: float = area.end.x
	var points := PackedVector3Array([
		Vector3(left, 0.0, low), Vector3(right, 0.0, low), Vector3(left, 0.0, high),
		Vector3(right, 0.0, high), Vector3(left, height, high), Vector3(right, height, high),
	])
	var shape := ConvexPolygonShape3D.new()
	shape.points = points
	var tool := SurfaceTool.new()
	tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	# The slope, then the two sides.
	for index: int in [0, 5, 4, 0, 1, 5, 0, 4, 2, 1, 3, 5] as Array[int]:
		tool.add_vertex(points[index])
	tool.generate_normals()
	tool.set_material(_stone)
	_add_body(shape, tool.commit(), Transform3D.IDENTITY)


func _add_box(box: AABB) -> void:
	var shape := BoxShape3D.new()
	shape.size = box.size
	var mesh := BoxMesh.new()
	mesh.size = box.size
	mesh.material = _stone
	_add_body(shape, mesh, Transform3D(Basis.IDENTITY, box.get_center()))


func _add_cylinder(foot: Vector3, radius: float, height: float) -> void:
	var shape := CylinderShape3D.new()
	shape.radius = radius
	shape.height = height
	var mesh := CylinderMesh.new()
	mesh.top_radius = radius
	mesh.bottom_radius = radius
	mesh.height = height
	mesh.material = _stone
	_add_body(shape, mesh, Transform3D(Basis.IDENTITY, foot + Vector3.UP * height * 0.5))


func _add_body(shape: Shape3D, mesh: Mesh, at: Transform3D) -> StaticBody3D:
	var body := StaticBody3D.new()
	var collider := CollisionShape3D.new()
	collider.shape = shape
	body.add_child(collider)
	var picture := MeshInstance3D.new()
	picture.mesh = mesh
	body.add_child(picture)
	body.transform = at
	add_child(body)
	return body


func _build_water() -> void:
	var plane := PlaneMesh.new()
	plane.size = Vector2(2.0 * FLOOR_HALF, 10.0)
	var material := StandardMaterial3D.new()
	material.albedo_color = Color(0.2, 0.42, 0.48, 0.6)
	material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	material.roughness = 0.1
	plane.material = material
	var water := MeshInstance3D.new()
	water.mesh = plane
	water.position = Vector3(0.0, WATER_LEVEL, -13.0)
	add_child(water)


## Roughly the light of the forest (shared/forest-kit).
func _build_light() -> void:
	var environment := Environment.new()
	environment.background_mode = Environment.BG_SKY
	environment.sky = Sky.new()
	environment.sky.sky_material = ProceduralSkyMaterial.new()
	environment.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	var world_environment := WorldEnvironment.new()
	world_environment.environment = environment
	add_child(world_environment)
	var sun := DirectionalLight3D.new()
	sun.light_color = Color("fff1d6")
	sun.shadow_enabled = true
	add_child(sun)
	sun.look_at_from_position(Vector3(0.42, 0.67, 0.61), Vector3.ZERO)


## Squares of one metre, so that distances can be read in pictures.
static func _checker(light: Color, dark: Color) -> StandardMaterial3D:
	var image := Image.create_empty(64, 64, true, Image.FORMAT_RGB8)
	image.fill(light)
	image.fill_rect(Rect2i(0, 0, 32, 32), dark)
	image.fill_rect(Rect2i(32, 32, 32, 32), dark)
	image.generate_mipmaps()
	var material := StandardMaterial3D.new()
	material.albedo_texture = ImageTexture.create_from_image(image)
	material.uv1_triplanar = true
	material.uv1_world_triplanar = true
	material.uv1_scale = Vector3.ONE * 0.5
	material.roughness = 0.9
	return material
