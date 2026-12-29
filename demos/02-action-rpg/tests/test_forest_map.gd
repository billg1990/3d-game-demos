extends TestCase
## ForestMap reads the test kit correctly (known coordinates: tests/fixtures/forest/README.md) and
## refuses broken kits with a reason. No scene needed.
## args: --forest-root=res://tests/fixtures/forest/

const KIT := "res://tests/fixtures/forest/"
const BROKEN := "user://broken_kit/"

var _map: ForestMap


func _ready() -> void:
	_map = ForestMap.load_kit(KIT)
	check(_map.error.is_empty(), "the test kit loads: " + _map.error)
	if _map.error.is_empty():
		_heights()
		_places()
		_instances()
	_broken_kits()
	_fallback()
	done()


func _heights() -> void:
	var bytes: PackedByteArray = FileAccess.get_file_as_bytes(KIT + "terrain_height.bin")
	var low: float = _map.terrain.height_min_m
	var high: float = _map.terrain.height_max_m
	var worst_grid: float = 0.0
	var worst_between: float = 0.0
	var random := RandomNumberGenerator.new()
	random.seed = 1
	for k: int in 500:
		var i: int = random.randi_range(0, _map.samples - 2)
		var j: int = random.randi_range(0, _map.samples - 2)
		var corner: Array[float] = []
		for at: Vector2i in [Vector2i(i, j), Vector2i(i + 1, j), Vector2i(i, j + 1), Vector2i(i + 1, j + 1)]:
			corner.append(low + bytes.decode_u16(2 * (at.y * _map.samples + at.x)) / 65535.0 * (high - low))
		var x: float = -_map.size_m / 2.0 + i * _map.cell
		var z: float = -_map.size_m / 2.0 + j * _map.cell
		worst_grid = maxf(worst_grid, absf(_map.height_at(x, z) - corner[0]))
		var tx: float = random.randf()
		var tz: float = random.randf()
		var expected: float = ((corner[0] * (1.0 - tx) + corner[1] * tx) * (1.0 - tz)
				+ (corner[2] * (1.0 - tx) + corner[3] * tx) * tz)
		worst_between = maxf(worst_between, absf(_map.height_at(x + tx * _map.cell, z + tz * _map.cell) - expected))
	check(worst_grid < 0.001, "heights at grid points equal the file (worst %f)" % worst_grid)
	check(worst_between < 0.001, "heights between points are bilinear (worst %f)" % worst_between)
	check_near(_map.height_at(-500.0, -500.0), _map.height_at(-50.0, -50.0), 0.001, "outside the map the edge continues")
	check_near(_map.height_at(500.0, 500.0), _map.height_at(50.0, 50.0), 0.001, "outside the map the edge continues (south-east)")

	check_near(_slope_degrees(-28.0, 15.0), 20.0, 0.1, "long slope")
	check_near(_slope_degrees(31.0, 15.0), 50.0, 0.1, "short bank")
	check_near(_slope_degrees(0.0, 20.0), 0.0, 0.1, "the clearing is flat")
	check(_map.normal_at(-28.0, 15.0).x > 0.3, "the long slope faces east")
	check(_map.normal_at(31.0, 15.0).x < -0.7, "the short bank faces west")


func _slope_degrees(x: float, z: float) -> float:
	return rad_to_deg(_map.normal_at(x, z).angle_to(Vector3.UP))


func _places() -> void:
	check(_map.playable == Rect2(-40.0, -40.0, 80.0, 80.0), "playable area")
	check(_map.playable.has_point(Vector2(_map.spawn.origin.x, _map.spawn.origin.z)), "spawn lies in the playable area")
	check(_map.spawn.origin.is_equal_approx(Vector3(0.0, 1.0, 20.0)), "spawn position %s" % _map.spawn.origin)
	check(_map.spawn.basis.z.distance_to(Vector3.FORWARD) < 0.001, "spawn faces north: %s" % _map.spawn.basis.z)
	check_near(_map.water_depth_at(0.0, -10.0), 1.2, 0.01, "depth of the deep stretch")
	check_near(_map.water_depth_at(25.0, -10.0), 0.2, 0.01, "depth of the ford")
	check_near(_map.water_depth_at(0.0, 20.0), 0.0, 0.0, "no water at the spawn")
	check(_map.water_depth_at(25.0, -10.0) < _map.max_wade_depth and _map.water_depth_at(0.0, -10.0) > _map.max_wade_depth,
			"the ford can be waded, the deep stretch cannot")
	var types: PackedStringArray = []
	for landmark: Dictionary in _map.landmarks:
		types.append(landmark.type)
		check(landmark.position is Vector3 and landmark.radius_m > 0.0, "landmark %s is complete" % landmark.name)
	check(types == PackedStringArray(["clearing", "bridge", "ford"]), "landmarks %s" % types)
	check(_map.targets.size() == 2, "targets")
	for target: Dictionary in _map.targets:
		var at: Vector3 = target.position
		# The second target's height in the file is 3 m too high.
		check_near(at.y, _map.height_at(at.x, at.z), 0.002, "the target at %s stands on the ground" % at)
	check(_map.targets[1].position.x == 6.0 and _map.targets[1].yaw == 2.5, "target fields")
	check(_map.views.size() == 3 and _map.views[0].name == "spawn_eye", "views")
	check(_map.views[0].position is Vector3 and _map.views[0].fov_deg == 70.0, "view fields")


func _instances() -> void:
	var worst: float = 0.0
	var checked: int = 0
	for id: String in _map.instances:
		if (_map.models[id] as Dictionary).category == "prop":
			continue
		for transform: Transform3D in _map.instance_transforms(id):
			var at: Vector3 = transform.origin
			worst = maxf(worst, absf(at.y - _map.height_at(at.x, at.z)))
			checked += 1
	check(checked > 500 and worst < 0.02, "%d instances stand on the ground (worst %f m)" % [checked, worst])

	# The pure function against numbers worked out by hand: yaw 90 degrees turns +Z to +X.
	var transforms: Array[Transform3D] = ForestMap.decode_transforms(PackedFloat32Array([1, 2, 3, PI / 2.0, 2, 4, 5, 6, 0, 0.5]))
	check(transforms.size() == 2, "two instances from ten numbers")
	check(transforms[0].origin == Vector3(1, 2, 3) and transforms[1].origin == Vector3(4, 5, 6), "positions")
	check((transforms[0] * Vector3(0, 0, 1)).is_equal_approx(Vector3(3, 2, 3)), "yaw and scale: %s" % (transforms[0] * Vector3(0, 0, 1)))
	check(transforms[1].basis.is_equal_approx(Basis.from_scale(Vector3.ONE * 0.5)), "scale without yaw")
	var log_direction: Vector3 = _map.instance_transforms("log_x")[0].basis.z
	check(absf(log_direction.x) > 0.999, "the log lies along x: %s" % log_direction)

	check(_map.chunks_per_side() == 4, "chunks per side")
	check(_map.chunk_of(-50.0, -50.0) == Vector2i(0, 0) and _map.chunk_of(-25.1, -24.9) == Vector2i(0, 1), "chunk rule")
	check(_map.chunk_of(50.0, 50.0) == Vector2i(3, 3), "the far edge belongs to the last chunk")
	var cells: Dictionary = PlantBatches.group_by_cell(_map.instance_transforms("grass_x"), _map.size_m, 25.0)
	var grouped: int = 0
	for cell: Vector2i in cells:
		for transform: Transform3D in cells[cell]:
			grouped += 1
			if _map.chunk_of(transform.origin.x, transform.origin.z) != cell:
				check(false, "instance %s is in the wrong cell %s" % [transform.origin, cell])
				return
	check(grouped == _map.instance_count("grass_x"), "every instance is in a cell")


## Copies of the kit with one fault each. The loader has to say what is wrong, without logging errors
## itself (that is the level's decision), so a printed ERROR would fail this test in run_checks.sh.
func _broken_kits() -> void:
	DirAccess.make_dir_recursive_absolute(BROKEN)
	var good: String = FileAccess.get_file_as_string(KIT + "map.json")
	var heights: PackedByteArray = FileAccess.get_file_as_bytes(KIT + "terrain_height.bin")
	_expect_error("does not exist", "", heights)
	_expect_error("line", good.left(good.length() / 2), heights)
	_expect_error("not an object", "[1, 2]", heights)
	_expect_error("version 2", good.replace("\"version\":1", "\"version\":2"), heights)
	_expect_error("include_filter", good, PackedByteArray())
	_expect_error("bytes", good, heights.slice(0, heights.size() - 2))
	_expect_error("unknown model", good.replace("{\"model\":\"rock_x\"", "{\"model\":\"rock_y\""), heights)
	_expect_error("count is", good.replace("\"model\":\"rock_x\",\"count\":16", "\"model\":\"rock_x\",\"count\":17"), heights)
	_expect_error("gameplay", good.replace("\"gameplay\"", "\"game\""), heights)
	_expect_error("", good, heights)


func _expect_error(part: String, json: String, heights: PackedByteArray) -> void:
	for file: String in ["map.json", "terrain_height.bin"]:
		if FileAccess.file_exists(BROKEN + file):
			DirAccess.remove_absolute(BROKEN + file)
	if not json.is_empty():
		FileAccess.open(BROKEN + "map.json", FileAccess.WRITE).store_string(json)
	if not heights.is_empty():
		FileAccess.open(BROKEN + "terrain_height.bin", FileAccess.WRITE).store_buffer(heights)
	var error: String = ForestMap.load_kit(BROKEN).error
	if part.is_empty():
		check(error.is_empty(), "the unbroken copy loads: " + error)
	else:
		check(error.contains(part), "a broken kit says \"%s\": \"%s\"" % [part, error])


func _fallback() -> void:
	var lawn: ForestMap = ForestMap.make_fallback()
	check(lawn.error.is_empty(), "the built-in map is valid: " + lawn.error)
	check(lawn.height_at(12.3, -4.5) == 0.0 and lawn.water_depth_at(0.0, 0.0) == 0.0, "the built-in map is flat and dry")
	check(lawn.instances.is_empty() and lawn.views.size() == 1, "the built-in map is empty but has a view")
