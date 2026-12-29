extends PlayerCase
## The picture tour. It finds its places by name (the start point and GameWorld.get_landmarks()), so it
## runs in any level:
##   the forest:  tools/run_checks.sh --only game --shots <dir>
##   the arena:   xvfb-run -a -s "-screen 0 1280x720x24" godot --path . --rendering-method forward_plus \
##                  --audio-driver Dummy --fixed-fps 60 --resolution 1280x720 res://scenes/arena.tscn \
##                  -- --run-script=res://tests/shots_game.gd --out=<dir>
## --only=start,attack takes only the pictures whose names begin with one of these words.
## A strip is one picture of six moments, read left to right, top to bottom.

const STRIP_SIZE := Vector2i(640, 360)
const SOLID_LAYER := 1

var _out: String
var _only: PackedStringArray
var _start: Vector3
var _failed: bool = false


func _ready() -> void:
	_out = DevTools.get_arg("out", "user://shots")
	_only = DevTools.get_arg("only").split(",", false)
	if DevTools.is_headless():
		check(false, "pictures need a renderer; run without --headless")
		done()
		return
	await take_over()
	_start = world.get_spawn_transform().origin
	if _wants("start"):
		await _wait(30)
		await _shoot("start")
	hud.set_hud_visible(false)
	if _wants("jog") or _wants("sprint"):
		await _run_strips()
	if _wants("jump"):
		await _jump_strip()
	if _wants("attack"):
		await _attack_strip()
	if _wants("ford"):
		await _ford()
	if _wants("bridge"):
		await _bridge()
	if _wants("wall") or _wants("trunk"):
		await _obstacles()
	if _wants("low"):
		await _low_camera()
	if _wants("overlay"):
		await _overlay()
	check(not _failed, "every picture was written")
	done()


func _wants(shot: String) -> bool:
	if _only.is_empty():
		return true
	for word: String in _only:
		if shot.begins_with(word):
			return true
	return false


# --- Taking pictures ---


## Lets the game run without drawing: several times faster with a software renderer. Shader TIME and GPU
## particles stand still meanwhile, so the last few frames are drawn.
func _wait(n: int) -> void:
	RenderingServer.render_loop_enabled = false
	await ticks(maxi(n - 4, 0))
	RenderingServer.render_loop_enabled = true
	await ticks(4)


func _shoot(shot: String) -> void:
	_failed = not await DevTools.capture(_out.path_join(shot + ".png")) or _failed


## Six pictures, `gap` frames apart (1, or at least 3), on one sheet. `each` is called before every picture.
func _strip(shot: String, gap: int, each := Callable()) -> void:
	var sheet := Image.create_empty(STRIP_SIZE.x * 3, STRIP_SIZE.y * 2, false, Image.FORMAT_RGB8)
	for i: int in 6:
		if each.is_valid():
			each.call()
		RenderingServer.render_loop_enabled = true
		if gap > 1:
			# The first frame drawn after a pause shows moving bodies at an old place.
			await RenderingServer.frame_post_draw
		await RenderingServer.frame_post_draw
		var image: Image = get_viewport().get_texture().get_image()
		image.convert(Image.FORMAT_RGB8)
		image.resize(STRIP_SIZE.x, STRIP_SIZE.y, Image.INTERPOLATE_LANCZOS)
		sheet.blit_rect(image, Rect2i(Vector2i.ZERO, STRIP_SIZE), STRIP_SIZE * Vector2i(i % 3, i / 3))
		RenderingServer.render_loop_enabled = gap <= 1
		await ticks(maxi(gap - 2, 0))
	RenderingServer.render_loop_enabled = true
	DirAccess.make_dir_recursive_absolute(_out)
	_failed = sheet.save_png(_out.path_join(shot + ".png")) != OK or _failed


# --- Finding places ---


func _landmark(type: String) -> Dictionary:
	for landmark: Dictionary in world.get_landmarks():
		if landmark.type == type:
			return landmark
	return {}


## How far (metres, at most `most`) a body can run from `from` along `yaw`: nothing solid within half a
## metre of the way, no water, no steep ground, inside the bounds.
func _free_length(from: Vector3, yaw: float, most: float) -> float:
	var along := Vector3(sin(yaw), 0.0, cos(yaw))
	var space: PhysicsDirectSpaceState3D = world.get_world_3d().direct_space_state
	var at: Vector3 = from
	var length: float = 0.0
	while length < most:
		var next: Vector3 = from + along * (length + 1.0)
		next.y = world.get_ground_height(next.x, next.z)
		var blocked: bool = false
		for side: float in [-0.5, -0.25, 0.0, 0.25, 0.5] as Array[float]:
			var beside: Vector3 = along.cross(Vector3.UP) * side + Vector3.UP * 0.8
			var line := PhysicsRayQueryParameters3D.create(
				at + beside, next + beside, SOLID_LAYER, [player.get_rid()]
			)
			blocked = blocked or not space.intersect_ray(line).is_empty()
		if blocked or world.get_water_depth(next.x, next.z) > 0.0:
			break
		if not world.get_bounds().has_point(Vector2(next.x, next.z)) or absf(next.y - at.y) > 0.6:
			break
		at = next
		length += 1.0
	return length


## The direction with the longest free run from here.
func _best_yaw(from: Vector3) -> float:
	var best: float = 0.0
	var longest: float = -1.0
	for i: int in 24:
		var yaw: float = i * TAU / 24.0
		var length: float = _free_length(from, yaw, 14.0)
		if length > longest:
			longest = length
			best = yaw
	return best


## Across the water at a crossing: the direction in which dry land is nearest on both sides together.
## Returns the start on the near bank and the yaw, or an empty dictionary.
func _crossing(landmark: Dictionary) -> Dictionary:
	var middle: Vector3 = landmark.position
	var best: Dictionary = {}
	var shortest: float = INF
	for i: int in 24:
		var yaw: float = i * TAU / 24.0
		var along := Vector3(sin(yaw), 0.0, cos(yaw))
		var back: float = _to_dry_land(middle, -along)
		var ahead: float = _to_dry_land(middle, along)
		if back + ahead < shortest:
			shortest = back + ahead
			best = {"from": middle - along * (back + 1.0), "yaw": yaw, "half": back}
	return best


func _to_dry_land(from: Vector3, along: Vector3) -> float:
	for step: int in 60:
		var at: Vector3 = from + along * step * 0.25
		if world.get_water_depth(at.x, at.z) <= 0.0:
			return step * 0.25
	return INF


# --- The pictures ---


func _run_strips() -> void:
	var yaw: float = _best_yaw(_start)
	for pace: String in ["jog", "sprint"]:
		if not _wants(pace):
			continue
		await place(_start.x, _start.z, yaw)
		forward()
		intent.sprint = pace == "sprint"
		await _wait(45)
		await _strip(pace, 1)
		release_all()


func _jump_strip() -> void:
	var yaw: float = _best_yaw(_start)
	await place(_start.x, _start.z, yaw)
	# From the side, so that the height shows.
	rig.set_view(yaw + 1.2, 0.12, 4.6)
	intent.move = Vector2(0.0, 1.0).rotated(1.2)
	await _wait(20)
	jump(true)
	await ticks(1)
	await _strip("jump", 9)
	release_all()


func _attack_strip() -> void:
	var posts: Array[Node] = DevTools.main().get_node("Posts").get_children()
	if posts.is_empty():
		return
	var post := posts[posts.size() / 2] as TrainingPost
	var from: Vector3 = post.global_position - (post.global_position - _start).normalized() * 1.9
	var yaw: float = atan2(post.global_position.x - from.x, post.global_position.z - from.z)
	await place(from.x, from.z, yaw)
	rig.set_view(yaw + 0.9, 0.15, 3.6)
	await _wait(40)
	var hit: float = player.visual.get_attack_timing(0).hit_start
	attack()
	await _wait(maxi(roundi(hit / DT) - 10, 5))
	await _strip("attack", 5)
	check(post.hits > 0, "the blade met the post")
	await _wait(60)


func _ford() -> void:
	var ford: Dictionary = _landmark("ford")
	var crossing: Dictionary = _crossing(ford) if not ford.is_empty() else {}
	if crossing.is_empty():
		check(false, "no ford to wade through")
		return
	var from: Vector3 = crossing.from
	await place(from.x, from.z, crossing.yaw as float)
	rig.set_view((crossing.yaw as float) + 0.5, 0.25, 4.2)
	intent.move = Vector2(0.0, 1.0).rotated(0.5)
	RenderingServer.render_loop_enabled = false
	for i: int in 300:
		if player.global_position.distance_to(ford.position as Vector3) < 0.6:
			break
		await ticks(1)
	check(player.get_water_depth() > 0.0, "stands in the ford")
	await _wait(5)
	await _shoot("ford")
	release_all()


func _bridge() -> void:
	var bridge: Dictionary = _landmark("bridge")
	var crossing: Dictionary = _crossing(bridge) if not bridge.is_empty() else {}
	if crossing.is_empty():
		check(false, "no bridge to cross")
		return
	var middle: Vector3 = bridge.position
	# The deck lies above the ground that the level reports, so look for it from above.
	var line := PhysicsRayQueryParameters3D.create(
		middle + Vector3.UP * 4.0, middle + Vector3.DOWN * 4.0, SOLID_LAYER, [player.get_rid()]
	)
	var deck: Dictionary = world.get_world_3d().direct_space_state.intersect_ray(line)
	var yaw: float = crossing.yaw
	await place(middle.x, middle.z, yaw, (deck.get("position", middle) as Vector3).y + 0.02)
	rig.set_view(yaw + 0.7, 0.2, 5.0)
	await _wait(20)
	check(player.is_grounded() and player.get_water_depth() == 0.0, "stands on the bridge, dry")
	await _shoot("bridge")


## The camera with its back to a wall, and a trunk between camera and player. Levels without such a
## landmark offer the nearest solid thing around the start.
func _obstacles() -> void:
	for type: String in ["wall", "trunk"]:
		if not _wants(type):
			continue
		var thing: Dictionary = _landmark(type)
		var at: Vector3 = thing.position if not thing.is_empty() else _nearest_solid()
		var towards: Vector3 = _start - at
		towards.y = 0.0
		towards = towards.normalized()
		var spot: Vector3 = at + towards * (0.9 if type == "wall" else 1.8)
		var yaw: float = atan2(towards.x, towards.z)
		await place(spot.x, spot.z, yaw)
		rig.set_view(yaw, 0.15, 4.2)
		await _wait(10)
		await _shoot(type)
		if type == "trunk":
			# Round it at the pace of a hand on the trackpad.
			rig.set_view(yaw - 0.6, 0.1, 4.2)
			await _wait(5)
			await _strip("trunk_pass", 5, func() -> void: rig._look(0.24, 0.0))


func _nearest_solid() -> Vector3:
	var best: Vector3 = _start + Vector3(0.0, 0.0, 6.0)
	var nearest: float = INF
	var space: PhysicsDirectSpaceState3D = world.get_world_3d().direct_space_state
	for i: int in 180:
		var angle: float = i * TAU / 180.0
		var from: Vector3 = _start + Vector3.UP * 1.2
		var line := PhysicsRayQueryParameters3D.create(
			from, from + Vector3(sin(angle), 0.1, cos(angle)) * 40.0, SOLID_LAYER, [player.get_rid()]
		)
		var hit: Dictionary = space.intersect_ray(line)
		if hit.is_empty() or hit.collider is TrainingPost:
			continue
		var distance: float = _start.distance_to(hit.position as Vector3)
		if distance < nearest:
			nearest = distance
			best = hit.position
	return best


func _low_camera() -> void:
	await place(_start.x, _start.z, _best_yaw(_start))
	rig.set_view(player.facing_yaw + 0.5, deg_to_rad(-30.0), 4.2)
	await _wait(10)
	await _shoot("low")


func _overlay() -> void:
	hud.set_hud_visible(true)
	hud.set_overlay_visible(true)
	await place(_start.x, _start.z, _best_yaw(_start))
	forward()
	await _wait(50)
	hud.show_toast("Graphics quality: %s" % world.get_quality_name())
	await _wait(6)
	await _shoot("overlay")
	# Twice the pixels, as on a Retina screen.
	get_window().size = Vector2i(2560, 1440)
	await _wait(10)
	await _shoot("overlay_2560x1440")
