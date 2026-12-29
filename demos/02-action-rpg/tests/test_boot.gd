extends PlayerCase
## The real game starts, its four parts have the agreed types, and the player stands, runs, jumps and
## swings in the real level with the real character. Run it through tools/run_checks.sh.


func _ready() -> void:
	var main: Node = DevTools.main()
	check(main.get_node_or_null("World") is GameWorld, "World is a GameWorld")
	check(main.get_node_or_null("Player") is Player, "Player is a Player")
	check(main.get_node_or_null("CameraRig") is FollowCamera, "CameraRig is a FollowCamera")
	check(main.get_node_or_null("HUD") is HUD, "HUD is a HUD")
	await take_over()
	await ticks(30)
	var start: Vector3 = world.get_spawn_transform().origin
	check(player.is_grounded(), "stands on the ground")
	check(player.global_position.distance_to(start) < 0.3, "at the start point: %s" % player.global_position)
	check(main.get_node("Posts").get_child_count() > 0, "there is something to hit")
	# The view starts behind the player.
	var looks: Vector3 = -rig.camera.global_basis.z
	var faces: Vector3 = world.get_spawn_transform().basis.z
	check(looks.dot(faces) > 0.9, "the camera looks the way the player faces")
	# Every training post stands on dry ground.
	for post: Node3D in main.get_node("Posts").get_children() as Array[Node]:
		var at: Vector3 = post.global_position
		check(absf(at.y - world.get_ground_height(at.x, at.z)) < 0.01, "post on the ground: %s" % at)
		check(world.get_water_depth(at.x, at.z) <= 0.0, "post on dry land: %s" % at)
	# The character's own speeds and timings are usable.
	var visual: CharacterVisual = player.visual
	for speed: float in [player.walk_speed, player.jog_speed, player.sprint_speed] as Array[float]:
		check_between(speed, 0.5, 10.0, "pace")
	var legs: Vector2 = visual.get_speed_limits()
	check(player.sprint_speed <= legs.y + 0.01, "the legs keep up with the sprint: %s" % legs)
	check(player.walk_speed < player.jog_speed and player.jog_speed < player.sprint_speed, "paces in order")
	for index: int in visual.attack_count:
		var timing: Dictionary = visual.get_attack_timing(index)
		check(
			timing.hit_start > 0.0 and timing.hit_start < timing.hit_end
			and timing.hit_end <= timing.recover and timing.recover <= timing.duration,
			"attack %d timings in order: %s" % [index, timing]
		)
	# Back and forth at a jog, away from the posts.
	intent.move = Vector2(0.0, -1.0)
	var airborne: int = 0
	for i: int in 60:
		await ticks(1)
		airborne += int(not player.is_grounded())
	check(airborne == 0, "%d ticks in the air while running on the lawn" % airborne)
	check(player.global_position.distance_to(start) > 1.5, "ran")
	release_all()
	await seconds(0.5)
	jump(true)
	await ticks(5)
	check(player.rules.state == PlayerRules.State.AIR, "jumps")
	await seconds(1.5)
	check(player.is_grounded(), "lands")
	attack()
	var landed: Array[bool] = [false]
	visual.attack_hit_started.connect(func(_index: int) -> void: landed[0] = true)
	await ticks(2)
	check(visual.is_attacking(), "swings")
	await seconds(3.0)
	check(landed[0] and not visual.is_attacking(), "the blade cuts and the swing ends")
	check(player.rules.state == PlayerRules.State.GROUND, "and the player is free again")
	done("walk %.2f, jog %.2f, sprint %.2f m/s, %s, attack %s" % [
		player.walk_speed, player.jog_speed, player.sprint_speed, visual.get_character_name(),
		visual.get_attack_timing(0)
	])
