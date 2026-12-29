extends TestCase
## Pictures of the level without the player, for people (and agents) to look at. Run through
## tools/run_checks.sh --shots <dir>. Extra arguments (SHOTS_ARGS):
##   --only=<text>,<text>   only the pictures whose name contains one of the texts
##   --quality=<0..2>       preset for the pictures (default: the game's own, Medium)
##   --timing[=<view>,...]  print frame time, draw calls and triangles for every preset, for all of
##                          the map's views or only those named
## scene: res://scenes/world_view.tscn

## Drawn frames before a picture: shadows, reflections and shader compilation have settled by then.
const SETTLE_FRAMES := 3
const TIMED_FRAMES := 3

var _view: Node3D
var _level: ForestLevel
var _out: String
var _only: PackedStringArray


func _ready() -> void:
	_view = DevTools.main()
	_level = _view.level
	_out = DevTools.get_arg("out", "user://shots_world")
	_only = DevTools.get_arg("only").split(",", false)
	if DevTools.is_headless():
		check(false, "pictures need a renderer (tools/run_checks.sh --shots <dir>)")
		done()
		return
	if DevTools.has_arg("quality"):
		_level.set_quality(DevTools.get_arg("quality").to_int())
	# Drawing is the slow part of a software-rendered run: only draw the frames before a picture.
	RenderingServer.render_loop_enabled = false
	await _views()
	await _orientation()
	await _sun()
	await _ground()
	await _river()
	await _plants()
	await _presets()
	RenderingServer.render_loop_enabled = true
	done()


func _wanted(shot: String) -> bool:
	for text: String in _only:
		if shot.contains(text):
			return true
	return _only.is_empty()


func _shot(shot: String, from: Vector3, target: Vector3, fov_deg := 65.0) -> void:
	if not _wanted(shot):
		return
	_view.look(from, target, fov_deg)
	await _draw(shot)


func _draw(shot: String) -> void:
	RenderingServer.render_loop_enabled = true
	await DevTools.wait_frames(SETTLE_FRAMES)
	check(await DevTools.capture(_out.path_join(shot + ".png")), "picture " + shot)
	RenderingServer.render_loop_enabled = false


## A point `height` above the ground at (x, z).
func _above(x: float, z: float, height: float) -> Vector3:
	return Vector3(x, _level.get_ground_height(x, z) + height, z)


func _landmark(type: String) -> Vector3:
	for landmark: Dictionary in _level.get_landmarks():
		if landmark.type == type:
			return landmark.position
	return _level.get_spawn_transform().origin


## The kit's own camera positions; its reference pictures are tools/forest-kit/previews/view_<name>.png.
func _views() -> void:
	for view: Dictionary in _level.get_views():
		# The overviews look from outside the level, through far more fog than a player ever sees.
		_level.environment.fog_enabled = view.position.y < 60.0
		await _shot("view_%s" % view.name, view.position, view.target, view.fov_deg)
	_level.environment.fog_enabled = true


## From straight above, north up: proves that the map is neither mirrored nor turned.
func _orientation() -> void:
	var size: float = _level.map.size_m
	var environment: Environment = _level.environment
	environment.fog_enabled = false
	await _shot("top_down", Vector3(0.0, size * 1.05, 0.0), Vector3.ZERO, 52.0)
	var spawn: Vector3 = _level.get_spawn_transform().origin
	await _shot("top_down_spawn", spawn + Vector3(0.0, 32.0, -6.0), spawn + Vector3(0.0, 0.0, -6.0), 60.0)
	environment.fog_enabled = true


## A 4 m pole at the spawn point: seen from above its shadow points away from the sun, and the sun
## stands where the map says.
func _sun() -> void:
	if not _wanted("sun_direction") and not _wanted("sun_shadow"):
		return
	var spawn: Vector3 = _level.get_spawn_transform().origin
	var pole := MeshInstance3D.new()
	var shape := CylinderMesh.new()
	shape.top_radius = 0.08
	shape.bottom_radius = 0.08
	shape.height = 4.0
	pole.mesh = shape
	pole.position = spawn + Vector3(0.0, 2.0, 0.0)
	_level.add_child(pole)
	await _shot("sun_shadow", spawn + Vector3(0.0, 14.0, 0.0), spawn, 50.0)
	var direction: Vector3 = SkyBuilder.sun_direction(_level.map)
	await _shot("sun_direction", spawn + Vector3(0.0, 1.7, 0.0), spawn + Vector3(0.0, 1.7, 0.0) + direction * 10.0, 75.0)
	pole.queue_free()


func _ground() -> void:
	var spawn: Vector3 = _level.get_spawn_transform().origin
	await _shot("ground_spawn", spawn + Vector3(0.0, 1.6, 0.0), spawn + Vector3(0.0, 0.0, -3.0), 60.0)
	# Where the bank meets the river bed: usually grass, sand and rock or dirt within a few metres.
	var bridge: Vector3 = _landmark("bridge")
	await _shot("ground_bank", _above(bridge.x + 5.0, bridge.z + 9.0, 2.2), _above(bridge.x + 3.0, bridge.z + 5.0, 0.0), 60.0)


func _river() -> void:
	var bridge: Vector3 = _landmark("bridge")
	var ford: Vector3 = _landmark("ford")
	await _shot("river_from_bridge", bridge + Vector3(0.6, 1.7, 0.0), bridge + Vector3(8.0, -1.2, -1.0), 65.0)
	await _shot("river_from_bank", _above(bridge.x - 7.0, bridge.z + 7.0, 1.7), bridge + Vector3(0.0, -0.8, 0.0), 65.0)
	await _shot("river_from_above", bridge + Vector3(6.0, 15.0, 10.0), bridge + Vector3(4.0, 0.0, 0.0), 60.0)
	await _shot("river_ford", _above(ford.x + 1.0, ford.z + 6.5, 1.7), ford, 65.0)
	if _wanted("river_splash"):
		_level.apply_splash(ford + Vector3(-1.0, 0.0, 0.0), 1.0)
		await DevTools.wait_frames(24)
		_level.apply_splash(ford + Vector3(1.5, 0.0, 0.5), 1.0)
		await DevTools.wait_frames(20)
		await _shot("river_splash", _above(ford.x + 1.0, ford.z + 5.5, 2.2), ford, 60.0)


func _plants() -> void:
	# Under the tree nearest to the spawn point, looking up along its trunk.
	var spawn: Vector3 = _level.get_spawn_transform().origin
	var tree: Vector3 = _nearest("tree", spawn)
	var beside: Vector3 = (spawn - tree).normalized() * 2.2
	await _shot("tree_look_up", _above(tree.x + beside.x, tree.z + beside.z, 1.5), tree + Vector3(0.0, 6.5, 0.0), 75.0)
	await _shot("tree_side", _above(tree.x + beside.x * 5.0, tree.z + beside.z * 5.0, 1.7), tree + Vector3(0.0, 3.5, 0.0), 65.0)
	var meadow: Vector3 = _densest_cover(spawn)
	var from: Vector3 = _above(meadow.x, meadow.z + 2.6, 1.3)
	await _shot("meadow_1_still", from, meadow, 55.0)
	if _wanted("meadow"):
		_level.set_actor_position(meadow)
		await _shot("meadow_2_actor", from, meadow, 55.0)
		_level.set_actor_position(Vector3(0.0, -1000.0, 0.0))
		_level.apply_slash(meadow + Vector3(0.0, 0.4, 0.0), Vector3.RIGHT, 1.6)
		await _shot("meadow_3_slash", from, meadow, 55.0)
		await DevTools.wait_frames(90)
		await _shot("meadow_4_after", from, meadow, 55.0)


func _nearest(category: String, to: Vector3) -> Vector3:
	var best: Vector3 = to + Vector3(5.0, 0.0, 0.0)
	var best_distance: float = INF
	for id: String in _level.map.instances:
		if (_level.map.models[id] as Dictionary).category == category:
			for transform: Transform3D in _level.map.instance_transforms(id):
				if transform.origin.distance_to(to) < best_distance:
					best_distance = transform.origin.distance_to(to)
					best = transform.origin
	return best


## The ground cover plant near `to` with the most others within 1.5 m.
func _densest_cover(to: Vector3) -> Vector3:
	var near: PackedVector3Array = []
	for id: String in _level.map.instances:
		if (_level.map.models[id] as Dictionary).category == PlantBatches.COVER:
			for transform: Transform3D in _level.map.instance_transforms(id):
				if transform.origin.distance_to(to) < 18.0:
					near.append(transform.origin)
	var best: Vector3 = to
	var most: int = -1
	for candidate: Vector3 in near:
		var count: int = 0
		for other: Vector3 in near:
			if other.distance_squared_to(candidate) < 2.25:
				count += 1
		if count > most:
			most = count
			best = candidate
	return best


## The kit's view called "spawn...", else its first one.
func _spawn_view() -> Dictionary:
	for view: Dictionary in _level.get_views():
		if (view.name as String).begins_with("spawn"):
			return view
	return _level.get_views()[0]


func _presets() -> void:
	var view: Dictionary = _spawn_view()
	var before: int = _level.quality
	for index: int in GameWorld.QUALITY_NAMES.size():
		_level.set_quality(index)
		await _shot("preset_%d_%s" % [index, _level.get_quality_name().to_lower()], view.position, view.target, view.fov_deg)
		if DevTools.has_arg("timing"):
			var names: PackedStringArray = DevTools.get_arg("timing").split(",", false)
			for timed: Dictionary in _level.get_views():
				if names.is_empty() or names.has(timed.name):
					await _time(timed)
	_level.set_quality(before)


func _time(view: Dictionary) -> void:
	_view.look(view.position, view.target, view.fov_deg)
	RenderingServer.render_loop_enabled = true
	await DevTools.wait_frames(SETTLE_FRAMES)
	var started: int = Time.get_ticks_msec()
	await DevTools.wait_frames(TIMED_FRAMES)
	var stats: Dictionary = _level.get_stats()
	print("  timing %-8s %-16s %4d ms/frame, %4d draw calls, %8d triangles drawn, %d estimated in range, scale %.2f" % [
		_level.get_quality_name(), view.name, (Time.get_ticks_msec() - started) / TIMED_FRAMES,
		RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME),
		RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_PRIMITIVES_IN_FRAME),
		stats.triangles, stats.render_scale])
	RenderingServer.render_loop_enabled = false
