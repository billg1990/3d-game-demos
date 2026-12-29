extends PlayerCase
## The picture tour: a fixed set of pictures with fixed names, 1280x720, in any level and for any
## character. It finds its places by asking the world (start point, GameWorld.get_landmarks()):
##   the game:   tools/run_checks.sh --only game --shots <dir>
##   the arena:  xvfb-run -a -s "-screen 0 1280x720x24" godot --path . --rendering-method forward_plus \
##                 --audio-driver Dummy --fixed-fps 60 --resolution 1280x720 res://scenes/arena.tscn \
##                 -- --run-script=res://tests/shots_game.gd --out=<dir>
## Options:
##   --only=start,attack      only the pictures whose names begin with one of these words
##   --shot-character=<name>  a file name, e.g. warrior_ranger.glb: switch to that character first
##                            (--character=<path>, which the game itself reads, works as well)
## The set:
##   start            the first view, with the HUD          wade       in the middle of the ford
##   jog, sprint      over the shoulder, on open ground     bridge     on the bridge
##   jump             the top of a running jump             forest     jogging among trees
##   attack           six moments of a swing, as played     riverbank  stopped at the deep water
##   attack_shoulder  the same, over the shoulder           overlay    debug overlay and controls list
##   chain            the second swing of a chain           banner     what key C shows
##   hit              a post being struck                   characters all characters in the same pose
## Only on request: fill_on and fill_off (the light for the character), wall (camera with its back to
## a wall), overlay_retina (2560x1440). A strip is read left to right, top to bottom.

const SIZE := Vector2i(1280, 720)
const TILE := Vector2i(640, 360)
const EXTRAS: PackedStringArray = ["fill_on", "fill_off", "wall", "overlay_retina"]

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
	_switch_to(DevTools.get_arg("shot-character"))
	_start = world.get_spawn_transform().origin
	hud.set_hud_visible(false)
	var shots: Dictionary[String, Callable] = {
		"start": _first_view, "jog": _run.bind(false), "sprint": _run.bind(true), "jump": _jump,
		"attack": _attack.bind(false), "attack_shoulder": _attack.bind(true), "chain": _chain, "hit": _hit,
		"wade": _wade, "bridge": _bridge, "forest": _forest, "riverbank": _riverbank, "overlay": _overlay,
		"overlay_retina": _overlay_retina, "fill_on": _fill.bind(true), "fill_off": _fill.bind(false),
		"wall": _wall, "banner": _banner, "characters": _characters,
	}
	for shot: String in shots:
		if _wants(shot):
			var begun: int = Time.get_ticks_msec()
			await shots[shot].call(shot)
			print("%s: %.0f s" % [shot, (Time.get_ticks_msec() - begun) / 1000.0])
			release_all()
	check(not _failed, "every picture was written")
	done(player.visual.get_character_name())


func _wants(shot: String) -> bool:
	if _only.is_empty():
		return shot not in EXTRAS
	return shot in _only


func _switch_to(file: String) -> void:
	if file.is_empty():
		return
	for i: int in player.visual.get_character_count():
		if _active_file() == file:
			return
		player.visual.cycle_character()
	check(_active_file() == file, "no character %s" % file)


func _active_file() -> String:
	return (player.visual.get_character_info().get("file", "") as String).get_file()


# --- Taking pictures ---


## Lets the game run without drawing: several times faster with a software renderer. Shader TIME and GPU
## particles stand still meanwhile, so the last few frames are drawn.
func _wait(n: int) -> void:
	RenderingServer.render_loop_enabled = false
	await ticks(maxi(n - 3, 0))
	RenderingServer.render_loop_enabled = true
	await ticks(3)


func _image() -> Image:
	# The first frame drawn after a pause shows moving bodies at an old place.
	RenderingServer.render_loop_enabled = true
	await RenderingServer.frame_post_draw
	await RenderingServer.frame_post_draw
	return get_viewport().get_texture().get_image()


func _shoot(shot: String) -> void:
	_save(await _image(), shot)


func _save(image: Image, shot: String) -> void:
	image.convert(Image.FORMAT_RGB8)
	DirAccess.make_dir_recursive_absolute(_out)
	_failed = image.save_png(_out.path_join(shot + ".png")) != OK or _failed


## Six pictures on one sheet, taken when the attack clock shows the given seconds. The middle of each
## picture, where the character is, so that he can be seen at this size.
func _attack_strip(shot: String, moments: Array[float]) -> void:
	var sheet := Image.create_empty(SIZE.x, SIZE.y, false, Image.FORMAT_RGB8)
	var tile := Vector2i(SIZE.x / 3, SIZE.y / 2)
	RenderingServer.render_loop_enabled = false
	for i: int in moments.size():
		# Two frames pass until the picture is taken.
		while player.rules.attack_time + 2.0 * DT < moments[i] and visual_is_attacking():
			await ticks(1)
		var image: Image = await _image()
		RenderingServer.render_loop_enabled = false
		image.convert(Image.FORMAT_RGB8)
		var part := Vector2i(roundi(image.get_height() * 0.98 * tile.x / tile.y), roundi(image.get_height() * 0.98))
		image = image.get_region(Rect2i(Vector2i((image.get_width() - part.x) / 2, image.get_height() - part.y), part))
		image.resize(tile.x, tile.y, Image.INTERPOLATE_LANCZOS)
		sheet.blit_rect(image, Rect2i(Vector2i.ZERO, tile), tile * Vector2i(i % 3, i / 3))
	RenderingServer.render_loop_enabled = true
	_save(sheet, shot)


func visual_is_attacking() -> bool:
	return player.visual.is_attacking()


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
	var at: Vector3 = from
	var length: float = 0.0
	while length < most:
		var next: Vector3 = from + along * (length + 1.0)
		next.y = world.get_ground_height(next.x, next.z)
		var blocked: bool = false
		for side: float in [-0.5, -0.25, 0.0, 0.25, 0.5] as Array[float]:
			var beside: Vector3 = along.cross(Vector3.UP) * side + Vector3.UP * 0.8
			blocked = blocked or not _ray(at + beside, next + beside).is_empty()
		if blocked or world.get_water_depth(next.x, next.z) > 0.0:
			break
		if not world.get_bounds().has_point(Vector2(next.x, next.z)) or absf(next.y - at.y) > 0.6:
			break
		at = next
		length += 1.0
	return length


func _ray(from: Vector3, to: Vector3) -> Dictionary:
	var line := PhysicsRayQueryParameters3D.create(from, to, Player.LAYER_WORLD, [player.get_rid()])
	return world.get_world_3d().direct_space_state.intersect_ray(line)


## The direction nearest to `wish` (radians) with at least `length` metres of free way, or the one with
## the longest.
func _open_yaw(from: Vector3, wish: float, length: float) -> float:
	var best: float = wish
	var longest: float = -1.0
	for i: int in 24:
		var yaw: float = wish + ceilf(i / 2.0) * TAU / 24.0 * (1.0 if i % 2 == 0 else -1.0)
		var free: float = _free_length(from, yaw, length)
		if free > longest + 0.5:
			longest = free
			best = yaw
		if free >= length:
			break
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
			best = {"from": middle - along * (back + 1.0), "yaw": yaw}
	return best


func _to_dry_land(from: Vector3, along: Vector3) -> float:
	for step: int in 60:
		var at: Vector3 = from + along * step * 0.25
		if world.get_water_depth(at.x, at.z) <= 0.0:
			return step * 0.25
	return INF


func _spawn_yaw() -> float:
	return world.get_spawn_transform().basis.get_euler().y


# --- The pictures ---


func _first_view(shot: String) -> void:
	hud.set_hud_visible(true)
	player.respawn()
	await _wait(40)
	await _shoot(shot)
	hud.set_hud_visible(false)


## Running over open ground, seen from behind and a little from the side.
func _run(shot: String, sprint: bool) -> void:
	var yaw: float = _open_yaw(_start, _spawn_yaw() + 1.9, 14.0)
	await place(_start.x, _start.z, yaw)
	rig.set_view(yaw + 0.35, 0.16, 4.2)
	intent.move = Vector2(0.0, 1.0).rotated(0.35)
	intent.sprint = sprint
	await _wait(75)
	await _shoot(shot)


func _jump(shot: String) -> void:
	var yaw: float = _open_yaw(_start, _spawn_yaw() + 1.9, 12.0)
	await place(_start.x, _start.z, yaw)
	# From the side and from low down, so that the height shows.
	rig.set_view(yaw + 0.9, 0.03, 4.6)
	intent.move = Vector2(0.0, 1.0).rotated(0.9)
	RenderingServer.render_loop_enabled = false
	await ticks(45)
	jump(true)
	await ticks(roundi(player.rise_time / DT) - 2)
	await _shoot(shot)


## In front of the post in the middle, as a player stands there.
func _stand_at_post(distance: float) -> TrainingPost:
	var posts: Array[Node] = DevTools.main().get_node("Posts").get_children()
	if posts.is_empty():
		check(false, "no training post")
		return null
	var post := posts[mini(1, posts.size() - 1)] as TrainingPost
	var from: Vector3 = post.global_position + (_start - post.global_position).normalized() * distance
	var yaw: float = atan2(post.global_position.x - from.x, post.global_position.z - from.z)
	await place(from.x, from.z, yaw)
	rig.set_view(yaw, deg_to_rad(rig.default_pitch), 3.4)
	return post


## Six moments of a swing: wind-up, start, middle and end of the cut, follow-through, recovered.
func _attack(shot: String, shoulder: bool) -> void:
	rig.over_shoulder = shoulder
	await _stand_at_post(4.0)
	await _wait(20)
	attack()
	await ticks(2)
	var timing: Dictionary = player.visual.get_attack_timing(0)
	var cut: float = timing.hit_end - timing.hit_start
	await _attack_strip(shot, [
		timing.hit_start * 0.55, timing.hit_start, timing.hit_start + cut * 0.5, timing.hit_end,
		(timing.hit_end + timing.recover) * 0.5, timing.recover,
	] as Array[float])
	rig.over_shoulder = false
	await ticks(60)


## The middle of the second cut.
func _chain(shot: String) -> void:
	rig.over_shoulder = true
	await _stand_at_post(3.2)
	await _wait(20)
	RenderingServer.render_loop_enabled = false
	attack()
	await ticks(2)
	while player.rules.attack_time < player.visual.get_attack_timing(0).hit_start + 0.03:
		await ticks(1)
	attack()
	var second: int = mini(1, player.visual.attack_count - 1)
	var swings: Array[int] = [0]
	player.visual.attack_hit_started.connect(func(_index: int) -> void: swings[0] += 1, CONNECT_ONE_SHOT)
	for i: int in 180:
		await ticks(1)
		if swings[0] == 1 and player.rules.attack_time > player.visual.get_attack_timing(second).hit_start:
			break
	check(player.rules.attack_index == second, "the second swing of the chain")
	await _shoot(shot)
	rig.over_shoulder = false
	await ticks(60)


## A moment after the blade met a post: chips fly, the post leans.
func _hit(shot: String) -> void:
	rig.over_shoulder = true
	var post: TrainingPost = await _stand_at_post(2.0)
	if post == null:
		return
	var before: int = post.hits
	await _wait(20)
	RenderingServer.render_loop_enabled = false
	attack()
	for i: int in 120:
		await ticks(1)
		if post.hits > before:
			break
	check(post.hits > before, "the blade met the post")
	await ticks(3)
	await _shoot(shot)
	rig.over_shoulder = false
	await ticks(60)


func _wade(shot: String) -> void:
	var ford: Dictionary = _landmark("ford")
	var crossing: Dictionary = _crossing(ford) if not ford.is_empty() else {}
	if crossing.is_empty():
		check(false, "no ford to wade through")
		return
	var from: Vector3 = crossing.from
	await place(from.x, from.z, crossing.yaw as float)
	rig.set_view((crossing.yaw as float) + 0.5, 0.22, 4.2)
	intent.move = Vector2(0.0, 1.0).rotated(0.5)
	RenderingServer.render_loop_enabled = false
	for i: int in 400:
		if Vector2(player.global_position.x - ford.position.x, player.global_position.z - ford.position.z).length() < 0.8:
			break
		await ticks(1)
	check(player.get_water_depth() > 0.0, "stands in the ford")
	await _wait(5)
	await _shoot(shot)


func _bridge(shot: String) -> void:
	var bridge: Dictionary = _landmark("bridge")
	var crossing: Dictionary = _crossing(bridge) if not bridge.is_empty() else {}
	if crossing.is_empty():
		check(false, "no bridge to cross")
		return
	var middle: Vector3 = bridge.position
	# The deck lies above the ground that the level reports, so look for it from above.
	var deck: Dictionary = _ray(middle + Vector3.UP * 4.0, middle + Vector3.DOWN * 4.0)
	var yaw: float = crossing.yaw
	await place(middle.x, middle.z, yaw, (deck.get("position", middle) as Vector3).y + 0.02)
	rig.set_view(yaw + 0.7, 0.2, 5.0)
	await _wait(20)
	check(player.is_grounded() and player.get_water_depth() == 0.0, "stands on the bridge, dry")
	await _shoot(shot)


## Jogging among trees: a place with many trunks around and a free way of some metres.
func _forest(shot: String) -> void:
	var best := Vector3.ZERO
	var most: int = -1
	var bounds: Rect2 = world.get_bounds().grow(-8.0)
	for ix: int in 13:
		for iz: int in 13:
			var at := Vector3(
				lerpf(bounds.position.x, bounds.end.x, ix / 12.0), 0.0, lerpf(bounds.position.y, bounds.end.y, iz / 12.0)
			)
			at.y = world.get_ground_height(at.x, at.z)
			if world.get_water_depth(at.x, at.z) > 0.0 or world.get_ground_normal(at.x, at.z).y < 0.94:
				continue
			var trunks: int = 0
			for i: int in 48:
				var along := Vector3(sin(i * TAU / 48.0), 0.0, cos(i * TAU / 48.0))
				trunks += int(not _ray(at + Vector3.UP * 1.3 + along * 3.0, at + Vector3.UP * 1.9 + along * 16.0).is_empty())
			if trunks > most and _free_length(at, _open_yaw(at, _spawn_yaw(), 9.0), 9.0) >= 8.0:
				most = trunks
				best = at
	if most < 0:
		check(false, "no place among trees")
		return
	print("forest: %d of 48 sight lines end at a trunk at %s" % [most, best])
	var yaw: float = _open_yaw(best, _spawn_yaw(), 9.0)
	await place(best.x, best.z, yaw)
	forward()
	await _wait(75)
	await _shoot(shot)


## Runs at the deep water beside the bridge and is stopped at its edge.
func _riverbank(shot: String) -> void:
	var bridge: Dictionary = _landmark("bridge")
	var crossing: Dictionary = _crossing(bridge) if not bridge.is_empty() else {}
	if crossing.is_empty():
		check(false, "no river")
		return
	var yaw: float = crossing.yaw
	var across := Vector3(sin(yaw), 0.0, cos(yaw))
	# Some metres beside the bridge, on the side of the start, where there is a way to the water.
	var home: float = -1.0 if (_start - (bridge.position as Vector3)).dot(across) < 0.0 else 1.0
	for beside: float in [9.0, -9.0, 12.0, -12.0, 15.0, -15.0] as Array[float]:
		var from: Vector3 = (bridge.position as Vector3) + across.cross(Vector3.UP) * beside + across * home * 9.0
		var towards: float = yaw if home < 0.0 else yaw + PI
		await place(from.x, from.z, towards)
		forward()
		RenderingServer.render_loop_enabled = false
		await seconds(4.0)
		if player.get_water_depth() > 0.1:
			release_all()
			rig.set_view(towards - 0.45, 0.2, 5.0)
			await _wait(30)
			check(player.get_water_depth() <= world.get_max_wade_depth() + 0.1, "stopped at the edge of the deep")
			await _shoot(shot)
			return
	check(false, "no bank by the bridge that leads to the water")


func _overlay(shot: String) -> void:
	hud.set_hud_visible(true)
	hud.set_overlay_visible(true)
	await place(_start.x, _start.z, _open_yaw(_start, _spawn_yaw() + 1.9, 10.0))
	forward()
	await _wait(50)
	await _shoot(shot)
	hud.set_overlay_visible(false)
	hud.set_hud_visible(false)


## Twice the pixels, as on a Retina screen.
func _overlay_retina(shot: String) -> void:
	get_window().size = SIZE * 2
	await _overlay(shot)
	get_window().size = SIZE
	await _wait(4)


## The character with and without the light that belongs to him, in the sun and under trees.
func _fill(shot: String, on: bool) -> void:
	rig.fill_light.visible = on
	player.respawn()
	await _wait(30)
	var pair := Image.create_empty(SIZE.x, SIZE.y / 2, false, Image.FORMAT_RGB8)
	for i: int in 2:
		if i == 1:
			# Looking towards the sun: the back that the player sees is in shadow.
			rig.set_view(_spawn_yaw() + PI, 0.1, 3.4)
			player.facing_yaw = _spawn_yaw() + PI
			await _wait(20)
		var image: Image = await _image()
		image.convert(Image.FORMAT_RGB8)
		image.resize(TILE.x, TILE.y, Image.INTERPOLATE_LANCZOS)
		pair.blit_rect(image, Rect2i(Vector2i.ZERO, TILE), Vector2i(TILE.x * i, 0))
	_save(pair, shot)
	rig.fill_light.visible = true


## The camera with its back to a wall, or to whatever solid thing is nearest.
func _wall(shot: String) -> void:
	var wall: Dictionary = _landmark("wall")
	var at: Vector3 = wall.position if not wall.is_empty() else _nearest_solid()
	var towards: Vector3 = Vector3(_start.x - at.x, 0.0, _start.z - at.z).normalized()
	var spot: Vector3 = at + towards * 0.6
	var yaw: float = atan2(towards.x, towards.z)
	await place(spot.x, spot.z, yaw)
	rig.set_view(yaw, 0.15, 4.2)
	await _wait(30)
	await _shoot(shot)


func _nearest_solid() -> Vector3:
	var best: Vector3 = _start + Vector3(0.0, 0.0, 6.0)
	var nearest: float = INF
	for i: int in 180:
		var angle: float = i * TAU / 180.0
		var from: Vector3 = _start + Vector3.UP * 1.2
		var hit: Dictionary = _ray(from, from + Vector3(sin(angle), 0.1, cos(angle)) * 40.0)
		if hit.is_empty() or hit.collider is TrainingPost:
			continue
		var distance: float = _start.distance_to(hit.position as Vector3)
		if distance < nearest:
			nearest = distance
			best = hit.position
	return best


## What the player sees on pressing C: the next character with his name and maker.
func _banner(shot: String) -> void:
	hud.set_hud_visible(true)
	player.respawn()
	await _wait(10)
	player.visual.cycle_character()
	await _wait(30)
	await _shoot(shot)
	player.visual.cycle_character(-1)
	hud.set_hud_visible(false)


## Every character in the same place and pose (jogging), side by side.
func _characters(shot: String) -> void:
	var count: int = player.visual.get_character_count()
	if count < 2:
		return
	var tile := Vector2i(SIZE.x / count, SIZE.y)
	var sheet := Image.create_empty(tile.x * count, tile.y, false, Image.FORMAT_RGB8)
	var yaw: float = _open_yaw(_start, _spawn_yaw() + 1.9, 10.0)
	for i: int in count:
		await place(_start.x, _start.z, yaw)
		rig.set_view(yaw + 0.5, 0.14, 3.2)
		intent.move = Vector2(0.0, 1.0).rotated(0.5)
		await _wait(50)
		var image: Image = await _image()
		image.convert(Image.FORMAT_RGB8)
		var left: int = (image.get_width() - tile.x) / 2
		sheet.blit_rect(image, Rect2i(left, 0, tile.x, image.get_height()), Vector2i(tile.x * i, 0))
		print("characters: %d is %s" % [i + 1, player.visual.get_character_name()])
		release_all()
		player.visual.cycle_character()
	_save(sheet, shot)
