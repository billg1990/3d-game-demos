class_name ForestLevel
extends GameWorld
## The forest: builds the whole level at run time from a forest kit (a folder with map.json, see
## shared/forest-kit/map.schema.md): ground, water, plants, sky, sun and colliders.
##
## The kit is taken from the first of these places that has one:
##   1. --forest-root=<res:// folder>   (game argument)
##   2. res://assets/forest/
##   3. res://tests/fixtures/forest/    (a small test kit; not part of an exported game)
##   4. a flat lawn made in code
## Files other than resources that are read from a kit: map.json and the raw height file (*.bin).

const KIT_FOLDERS: PackedStringArray = ["res://assets/forest/", "res://tests/fixtures/forest/"]
## Metres around the player's feet in which grass makes room.
const ACTOR_RADIUS := 1.1
## Strength of a swing against a plant; 1 would push like the player standing in it.
const SLASH_STRENGTH := 1.6
## Most splash rings on the water at the same time (size of the array in water.gdshader).
const SPLASHES := 4

var map: ForestMap
var sun: DirectionalLight3D
var environment: Environment
var plants: PlantBatches
var water: MeshInstance3D

## Seconds since the level was built. Everything that moves in the shaders runs on this clock.
var world_time: float = 0.0

var _next_slash_is_b: bool = false
var _splashes: PackedVector4Array = []
var _next_splash: int = 0


func _ready() -> void:
	var started: int = Time.get_ticks_msec()
	map = _load_map()
	add_child(TerrainBuilder.build(map))
	water = WaterBuilder.build(map)
	if water != null:
		add_child(water)
	plants = PlantBatches.new()
	plants.name = "Plants"
	add_child(plants)
	plants.build(map)
	sun = SkyBuilder.make_sun(map)
	add_child(sun)
	environment = SkyBuilder.make_environment(map)
	var world_environment := WorldEnvironment.new()
	world_environment.environment = environment
	add_child(world_environment)
	_reset_shader_globals()
	set_quality(quality)
	get_window().size_changed.connect(_on_window_resized)
	print("Forest: %s, %d plants and props in %d batches, %d model files missing, built in %d ms" % [
		"kit " + map.root if not map.root.is_empty() else "the built-in lawn (no usable kit)",
		_total_instances(), plants.batch_count, plants.missing_files.size(), Time.get_ticks_msec() - started])
	built.emit()


func _process(delta: float) -> void:
	world_time += delta
	RenderingServer.global_shader_parameter_set(&"world_time", world_time)


## Folder of the kit to use, or "" when there is none.
static func find_kit() -> String:
	if DevTools.has_arg("forest-root"):
		var asked: String = DevTools.get_arg("forest-root")
		return asked if FileAccess.file_exists(asked.path_join(ForestMap.MAP_FILE)) else ""
	for folder: String in KIT_FOLDERS:
		if FileAccess.file_exists(folder + ForestMap.MAP_FILE):
			return folder
	return ""


func get_spawn_transform() -> Transform3D:
	return map.spawn


func get_bounds() -> Rect2:
	return map.playable


func get_ground_height(x: float, z: float) -> float:
	return map.height_at(x, z)


func get_ground_normal(x: float, z: float) -> Vector3:
	return map.normal_at(x, z)


func get_water_level() -> float:
	return map.water_level


func get_water_depth(x: float, z: float) -> float:
	return map.water_depth_at(x, z)


func get_max_wade_depth() -> float:
	return map.max_wade_depth


func get_landmarks() -> Array[Dictionary]:
	return map.landmarks


func get_targets() -> Array[Dictionary]:
	return map.targets


func get_views() -> Array[Dictionary]:
	return map.views


func set_actor_position(actor_position: Vector3) -> void:
	RenderingServer.global_shader_parameter_set(&"world_actor",
			Vector4(actor_position.x, actor_position.y, actor_position.z, ACTOR_RADIUS))


## The last two swings are remembered, so that a combo does not cut off the first one's shake.
func apply_slash(origin: Vector3, direction: Vector3, radius: float) -> void:
	var suffix: String = "b" if _next_slash_is_b else "a"
	_next_slash_is_b = not _next_slash_is_b
	var push: Vector2 = Vector2(direction.x, direction.z).normalized()
	RenderingServer.global_shader_parameter_set(StringName("world_slash_" + suffix),
			Vector4(origin.x, origin.y, origin.z, world_time))
	RenderingServer.global_shader_parameter_set(StringName("world_slash_%s_dir" % suffix),
			Vector4(push.x, push.y, radius, SLASH_STRENGTH))


## A ring that spreads on the river.
func apply_splash(splash_position: Vector3, strength: float) -> void:
	if water == null:
		return
	_splashes[_next_splash] = Vector4(splash_position.x, splash_position.z, world_time, strength)
	_next_splash = (_next_splash + 1) % SPLASHES
	(water.material_override as ShaderMaterial).set_shader_parameter(&"splashes", _splashes)


func set_quality(index: int) -> void:
	super(index)
	var preset: Dictionary = RenderQuality.PRESETS[quality]
	RenderQuality.apply(preset, get_viewport(), sun, environment)
	plants.apply_preset(preset)
	TerrainBuilder.apply_preset(get_node("Terrain"), preset)


## Facts for the debug overlay. `draw_calls` and `triangles_drawn` are what the engine counted for the
## last frame, shadow passes and the character included (0 while nothing is drawn); `triangles_built` is
## everything in the level's meshes, seen or not.
func get_stats() -> Dictionary:
	var preset: Dictionary = RenderQuality.PRESETS[quality]
	var cover: int = plants.counts.get(PlantBatches.COVER, 0)
	return {
		"kit": map.root if not map.root.is_empty() else "built-in",
		"trees": plants.counts.get("tree", 0),
		"trees_in_detail": plants.near_trees.shown_count(),
		"rocks": plants.counts.get("rock", 0),
		"bushes": plants.counts.get("bush", 0),
		"props": plants.counts.get("prop", 0),
		"ground_cover": roundi(cover * float(preset.cover_share)),
		"draw_calls": _drawn(RenderingServer.VIEWPORT_RENDER_INFO_DRAW_CALLS_IN_FRAME),
		"triangles_drawn": _drawn(RenderingServer.VIEWPORT_RENDER_INFO_PRIMITIVES_IN_FRAME),
		"triangles_built": TerrainBuilder.triangle_count(map) + plants.triangle_count,
		"batches": plants.batch_count,
		"missing_files": plants.missing_files.size(),
		"quality": get_quality_name(),
		"render_scale": snappedf(get_viewport().scaling_3d_scale, 0.01),
	}


## The nodes that draw the level, by kind of thing (tests/shots_world_cost.gd hides one kind at a time).
func get_nodes_by_kind() -> Dictionary:
	var nodes: Dictionary = {"ground": get_node("Terrain").find_children("*", "MeshInstance3D", false, false)}
	nodes.merge(plants.get_nodes_by_kind())
	if water != null:
		nodes["water"] = [water]
	return nodes


## Visible pass and shadow passes of the last frame together.
func _drawn(what: RenderingServer.ViewportRenderInfo) -> int:
	var viewport: RID = get_viewport().get_viewport_rid()
	return (RenderingServer.viewport_get_render_info(viewport, RenderingServer.VIEWPORT_RENDER_INFO_TYPE_VISIBLE, what)
			+ RenderingServer.viewport_get_render_info(viewport, RenderingServer.VIEWPORT_RENDER_INFO_TYPE_SHADOW, what))


static func _load_map() -> ForestMap:
	var folder: String = find_kit()
	if folder.is_empty():
		return ForestMap.make_fallback()
	var loaded: ForestMap = ForestMap.load_kit(folder)
	if loaded.error.is_empty():
		return loaded
	push_error("Forest kit cannot be used, starting with the built-in lawn. " + loaded.error)
	return ForestMap.make_fallback()


## Shader globals outlive a scene, so they are set back whenever a level starts.
func _reset_shader_globals() -> void:
	var wind: Dictionary = map.environment.get("wind", {})
	var direction: Vector3 = ForestMap.vector(wind.get("direction"), Vector3(0.8, 0.0, 0.6))
	RenderingServer.global_shader_parameter_set(&"world_time", 0.0)
	RenderingServer.global_shader_parameter_set(&"world_wind",
			Vector4(direction.x, direction.y, direction.z, float(wind.get("strength", 1.0))))
	RenderingServer.global_shader_parameter_set(&"world_actor", Vector4(0.0, -1000.0, 0.0, ACTOR_RADIUS))
	for suffix: String in ["a", "b"]:
		RenderingServer.global_shader_parameter_set(StringName("world_slash_" + suffix), Vector4(0.0, 0.0, 0.0, -100.0))
	_splashes.resize(SPLASHES)


func _total_instances() -> int:
	var total: int = 0
	for count: int in plants.counts.values():
		total += count
	return total


## A larger window has more pixels: keep the number that is computed within the preset's limit.
func _on_window_resized() -> void:
	get_viewport().scaling_3d_scale = RenderQuality.render_scale(RenderQuality.PRESETS[quality], get_window().size)
