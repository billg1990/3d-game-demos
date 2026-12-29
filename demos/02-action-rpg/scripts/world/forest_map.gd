class_name ForestMap
extends RefCounted
## The forest kit's map.json and height grid as data: parsing and every question one can ask about
## the level, without any nodes, so it can be tested without a scene. The format is described in
## shared/forest-kit/map.schema.md (version 1).
##
## A kit that cannot be used does not log anything by itself: `error` says why, and the caller decides.

const VERSION := 1
const MAP_FILE := "map.json"
## Numbers per instance in an instance list: x, y, z, yaw, scale.
const INSTANCE_STRIDE := 5
## Water level of a map without water: far below any ground.
const NO_WATER := -1000.0
## A target's height in the file is used only if it is this close to the ground, in metres.
const TARGET_HEIGHT_TOLERANCE := 0.1

## Empty when the map can be used, else the reason why not.
var error: String = ""
## Folder of the kit, with a trailing slash. Empty for the built-in map.
var root: String = ""
var map_name: String = ""

var size_m: float = 0.0
var playable: Rect2
var chunk_size_m: float = 25.0

## The height grid is samples x samples values; row 0 is the north edge, column 0 the west edge.
var samples: int = 0
var cell: float = 0.0
var heights: PackedFloat32Array

var has_water: bool = false
var water_level: float = NO_WATER
var max_wade_depth: float = 0.4

## Origin on the ground, rotated about Y by the spawn yaw.
var spawn: Transform3D
## The kit's own entries, with positions as Vector3.
var landmarks: Array[Dictionary] = []
var views: Array[Dictionary] = []
## {"position": Vector3 on the ground, "yaw": float}.
var targets: Array[Dictionary] = []

## Sections used as they are by the builders that draw them.
var terrain: Dictionary = {}
var water: Dictionary = {}
var environment: Dictionary = {}
## Model id -> entry of the "models" section.
var models: Dictionary = {}
## Model id -> PackedFloat32Array with INSTANCE_STRIDE numbers per instance.
var instances: Dictionary = {}


## Reads the kit in `folder`. Check `error` before using the result.
static func load_kit(folder: String) -> ForestMap:
	var base: String = folder if folder.ends_with("/") else folder + "/"
	var path: String = base + MAP_FILE
	if not FileAccess.file_exists(path):
		return _failed("%s does not exist" % path)
	# Parsed by hand and not with load(), because load() logs a malformed file before we can.
	var json := JSON.new()
	if json.parse(FileAccess.get_file_as_string(path)) != OK:
		return _failed("%s, line %d: %s" % [path, json.get_error_line(), json.get_error_message()])
	if not json.data is Dictionary:
		return _failed("%s: the top level is not an object" % path)
	var data: Dictionary = json.data
	var section: Dictionary = data.get("terrain", {})
	var height_path: String = base + str(section.get("height_file", ""))
	if not FileAccess.file_exists(height_path):
		return _failed(("%s: height file %s is missing (it is a raw file: in an exported game the "
				+ "export preset needs include_filter=\"*.bin\")") % [path, height_path])
	var map: ForestMap = from_data(data, FileAccess.get_file_as_bytes(height_path))
	map.root = base
	if not map.error.is_empty():
		map.error = "%s: %s" % [path, map.error]
	return map


## Builds the map from the parsed JSON and the bytes of the height file.
static func from_data(data: Dictionary, height_bytes: PackedByteArray) -> ForestMap:
	var map := ForestMap.new()
	map.error = map._parse(data, height_bytes)
	return map


## The built-in level for a game without a kit: a flat lawn, 100 m wide, with a spawn point.
static func make_fallback() -> ForestMap:
	var size := 100.0
	var flat := PackedByteArray()
	flat.resize(101 * 101 * 2)
	var map: ForestMap = from_data({
		"version": VERSION,
		"name": "built-in lawn",
		"world": {
			"size_m": size, "playable_min": [-40.0, -40.0], "playable_max": [40.0, 40.0], "chunk_size_m": 25.0,
		},
		"terrain": {
			"samples": 101, "height_min_m": 0.0, "height_max_m": 1.0, "base_layer": "grass", "splat_channels": [],
			"layers": {"grass": {"tile_m": 4.0, "roughness": 0.95}},
		},
		"models": {},
		"instances": [],
		"gameplay": {
			"spawn": {"position": [0.0, 0.0, 0.0], "yaw": PI},
			"landmarks": [{"name": "lawn", "type": "clearing", "position": [0.0, 0.0, 0.0], "radius_m": 30.0}],
		},
		# Thick enough to hide the edge of the lawn.
		"environment": {"fog": {"color": "#bcd6ea", "start_m": 8.0, "end_m": 48.0}},
		"views": [{"name": "spawn_eye", "position": [0.0, 1.7, 4.0], "target": [0.0, 1.2, -10.0], "fov_deg": 70.0}],
	}, flat)
	assert(map.error.is_empty(), map.error)
	return map


## Height of the ground at (x, z): bilinear between the four surrounding samples. Outside the map the
## edge height continues.
func height_at(x: float, z: float) -> float:
	var fx: float = clampf((x + size_m * 0.5) / cell, 0.0, samples - 1)
	var fz: float = clampf((z + size_m * 0.5) / cell, 0.0, samples - 1)
	var i: int = mini(int(fx), samples - 2)
	var j: int = mini(int(fz), samples - 2)
	var at: int = j * samples + i
	var north: float = lerpf(heights[at], heights[at + 1], fx - i)
	var south: float = lerpf(heights[at + samples], heights[at + samples + 1], fx - i)
	return lerpf(north, south, fz - j)


## Unit normal of the ground at (x, z), from the slope over one cell in each direction.
func normal_at(x: float, z: float) -> Vector3:
	return Vector3(
		height_at(x - cell, z) - height_at(x + cell, z),
		2.0 * cell,
		height_at(x, z - cell) - height_at(x, z + cell)
	).normalized()


## How deep the water is at (x, z): 0 on dry land.
func water_depth_at(x: float, z: float) -> float:
	return maxf(0.0, water_level - height_at(x, z)) if has_water else 0.0


## Chunk that holds (x, z). Things exactly on the far edges belong to the last chunk.
func chunk_of(x: float, z: float) -> Vector2i:
	var last: int = chunks_per_side() - 1
	return Vector2i(
		clampi(floori((x + size_m * 0.5) / chunk_size_m), 0, last),
		clampi(floori((z + size_m * 0.5) / chunk_size_m), 0, last)
	)


func chunks_per_side() -> int:
	return maxi(1, ceili(size_m / chunk_size_m - 0.001))


func instance_count(model_id: String) -> int:
	return (instances.get(model_id, PackedFloat32Array()) as PackedFloat32Array).size() / INSTANCE_STRIDE


func instance_transforms(model_id: String) -> Array[Transform3D]:
	return decode_transforms(instances.get(model_id, PackedFloat32Array()) as PackedFloat32Array)


## Transforms of a flat list of x, y, z, yaw, scale. A pure function, because a headless run cannot
## read them back from a MultiMesh.
static func decode_transforms(data: PackedFloat32Array) -> Array[Transform3D]:
	var transforms: Array[Transform3D] = []
	transforms.resize(data.size() / INSTANCE_STRIDE)
	for k: int in transforms.size():
		var at: int = k * INSTANCE_STRIDE
		transforms[k] = Transform3D(
			Basis(Vector3.UP, data[at + 3]).scaled(Vector3.ONE * data[at + 4]),
			Vector3(data[at], data[at + 1], data[at + 2])
		)
	return transforms


## A [x, y, z] list of the map as a vector.
static func vector(value: Variant, default := Vector3.ZERO) -> Vector3:
	if value is Array and (value as Array).size() == 3:
		return Vector3(value[0], value[1], value[2])
	return default


## A "#rrggbb" string of the map as a colour (sRGB, as Godot's material colours expect it).
static func color(section: Dictionary, key: String, default: Color) -> Color:
	return Color.from_string(str(section.get(key, "")), default)


static func _failed(reason: String) -> ForestMap:
	var map := ForestMap.new()
	map.error = reason
	return map


## Fills in the fields; returns the first problem found, or "".
func _parse(data: Dictionary, height_bytes: PackedByteArray) -> String:
	if data.get("version") != float(VERSION):
		return "version %s is not supported (this loader reads version %d)" % [data.get("version"), VERSION]
	for key: String in ["world", "terrain", "models", "gameplay"]:
		if not data.get(key) is Dictionary:
			return "section \"%s\" is missing" % key
	map_name = data.get("name", "")
	terrain = data.terrain
	water = data.get("water", {})
	environment = data.get("environment", {})
	models = data.models

	var world: Dictionary = data.world
	size_m = world.get("size_m", 0.0)
	chunk_size_m = world.get("chunk_size_m", 25.0)
	var low: Array = world.get("playable_min", [])
	var high: Array = world.get("playable_max", [])
	if size_m <= 0.0 or chunk_size_m <= 0.0 or low.size() != 2 or high.size() != 2:
		return "section \"world\" is incomplete"
	playable = Rect2(low[0], low[1], high[0] - low[0], high[1] - low[1])

	var problem: String = _read_heights(height_bytes)
	if problem.is_empty():
		problem = _read_instances(data.get("instances", []))
	if problem.is_empty():
		problem = _read_gameplay(data.gameplay)
	if not problem.is_empty():
		return problem
	if water.has("level_m"):
		has_water = true
		water_level = water.level_m
	for view: Dictionary in data.get("views", []):
		views.append({
			"name": str(view.get("name", "")),
			"position": vector(view.get("position")),
			"target": vector(view.get("target")),
			"fov_deg": float(view.get("fov_deg", 70.0)),
		})
	return ""


func _read_heights(bytes: PackedByteArray) -> String:
	samples = int(terrain.get("samples", 0))
	if samples < 2:
		return "terrain.samples is missing"
	if bytes.size() != samples * samples * 2:
		return "the height file has %d bytes, expected %d (%d x %d uint16)" % [
			bytes.size(), samples * samples * 2, samples, samples]
	cell = size_m / (samples - 1)
	var low: float = terrain.get("height_min_m", 0.0)
	var step: float = (float(terrain.get("height_max_m", 0.0)) - low) / 65535.0
	heights.resize(samples * samples)
	for k: int in heights.size():
		heights[k] = low + bytes.decode_u16(k * 2) * step
	return ""


func _read_instances(entries: Array) -> String:
	for entry: Dictionary in entries:
		var id: String = entry.get("model", "")
		if not models.has(id):
			return "instances of an unknown model \"%s\"" % id
		var numbers := PackedFloat32Array(entry.get("data", []))
		if numbers.size() != int(entry.get("count", -1)) * INSTANCE_STRIDE:
			return "instances of \"%s\": count is %s, but there are %d numbers" % [id, entry.get("count"), numbers.size()]
		if instances.has(id):
			numbers = (instances[id] as PackedFloat32Array) + numbers
		instances[id] = numbers
	return ""


func _read_gameplay(gameplay: Dictionary) -> String:
	if not gameplay.get("spawn") is Dictionary:
		return "gameplay.spawn is missing"
	var start: Dictionary = gameplay.spawn
	spawn = Transform3D(Basis(Vector3.UP, float(start.get("yaw", 0.0))), vector(start.get("position")))
	max_wade_depth = gameplay.get("max_wade_depth_m", max_wade_depth)
	for entry: Dictionary in gameplay.get("landmarks", []):
		landmarks.append({
			"name": str(entry.get("name", "")),
			"type": str(entry.get("type", "")),
			"position": vector(entry.get("position")),
			"radius_m": float(entry.get("radius_m", 0.0)),
		})
	for entry: Dictionary in gameplay.get("targets", []):
		var at: Vector3 = vector(entry.get("position"))
		var ground: float = height_at(at.x, at.z)
		if absf(at.y - ground) > TARGET_HEIGHT_TOLERANCE:
			at.y = ground
		targets.append({"position": at, "yaw": float(entry.get("yaw", 0.0))})
	return ""
