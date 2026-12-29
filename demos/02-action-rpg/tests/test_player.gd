extends PlayerCase
## Running, facing, jumping, slopes, steps, water, bounds and rescue, in numbers.
## scene: res://scenes/arena.tscn

var _notes: PackedStringArray = []


func _ready() -> void:
	await take_over(true)
	await _test_paces()
	await _test_directions()
	await _test_turning()
	await _test_jumps()
	await _test_grace_times()
	await _test_slopes()
	await _test_steps()
	await _test_water()
	await _test_bounds_and_rescue()
	await _test_real_keys()
	done(" | ".join(_notes))


func _test_paces() -> void:
	var visual: CharacterVisual = player.visual
	check_near(player.walk_speed, visual.get_natural_speed(&"walk"), 0.001, "walk pace is the clip's")
	check_near(player.jog_speed, visual.get_natural_speed(&"run"), 0.001, "jog pace is the clip's")
	check(player.sprint_speed > player.jog_speed, "sprint is faster than jog")
	for pace: String in ["walk", "jog", "sprint"]:
		var expected: float = {
			"walk": player.walk_speed, "jog": player.jog_speed, "sprint": player.sprint_speed
		}[pace]
		await place(-25.0, -4.0, PI / 2.0)
		intent.walk = pace == "walk"
		intent.sprint = pace == "sprint"
		var start: Vector3 = player.global_position
		forward()
		var reached: int = 0
		while flat_speed() < 0.98 * expected and reached < 120:
			await ticks(1)
			reached += 1
		var run_up: float = player.global_position.distance_to(start)
		await seconds(1.0)
		check_near(flat_speed(), expected, 0.01, pace + " top speed")
		check_between(reached * DT, 0.05, 0.3, pace + " seconds to full pace")
		release_all()
		start = player.global_position
		var stopping: int = 0
		while flat_speed() > 0.01 and stopping < 120:
			await ticks(1)
			stopping += 1
		check_between(stopping * DT, 0.02, 0.3, pace + " seconds to stop")
		_notes.append("%s %.2f m/s in %.2f s (%.2f m), stop %.2f s (%.2f m)" % [
			pace, expected, reached * DT, run_up, stopping * DT, player.global_position.distance_to(start)
		])


## W goes where the camera looks, D to its right, whatever the camera's yaw.
func _test_directions() -> void:
	for step: int in 8:
		var yaw: float = step * TAU / 8.0 + 0.1
		for move: Vector2 in [Vector2(0, 1), Vector2(1, 0), Vector2(0, -1), Vector2(-1, 0)] as Array[Vector2]:
			await place(0.0, -4.0, yaw)
			intent.move = move
			await seconds(0.3)
			var went: Vector3 = (player.global_position - Vector3(0.0, 0.0, -4.0)).normalized()
			var camera_basis: Basis = rig.camera.global_basis
			var expected: Vector3 = camera_basis.x * move.x - camera_basis.z * move.y
			expected.y = 0.0
			check(went.dot(expected.normalized()) > 0.999, "yaw %.1f: %s went %s" % [yaw, move, went])


func _test_turning() -> void:
	await place(0.0, -4.0, 0.0)
	forward()
	await seconds(0.6)
	# Turn around at a jog: a skid, then the other way.
	intent.move = Vector2(0.0, -1.0)
	var fastest: float = 0.0
	var before: float = player.facing_yaw
	var turned_after: float = 0.0
	var skid_end: float = 0.0
	var slowest: float = INF
	for i: int in 60:
		await ticks(1)
		fastest = maxf(fastest, absf(angle_difference(before, player.facing_yaw)) / DT)
		before = player.facing_yaw
		slowest = minf(slowest, flat_speed())
		if skid_end == 0.0 and player.velocity.z < 0.0:
			skid_end = (i + 1) * DT
		if turned_after == 0.0 and absf(angle_difference(player.facing_yaw, PI)) < 0.05:
			turned_after = (i + 1) * DT
	check(rad_to_deg(fastest) <= player.turn_speed + 1.0, "turn rate %.0f deg/s" % rad_to_deg(fastest))
	check(rad_to_deg(fastest) > 400.0, "the turn is quick, %.0f deg/s" % rad_to_deg(fastest))
	check_between(turned_after, 0.2, 0.6, "seconds for a turn-around")
	check_near(flat_speed(), player.jog_speed, 0.01, "full pace after the turn-around")
	_notes.append("turn-around: skid %.2f s, facing after %.2f s, peak %.0f deg/s" % [
		skid_end, turned_after, rad_to_deg(fastest)
	])


## Height of a jump above where it started, and seconds in the air.
func _measure_jump(hold_ticks: int) -> Vector2:
	var start: float = player.global_position.y
	var highest: float = start
	jump(hold_ticks > 0)
	var air: int = 0
	for i: int in 120:
		if i == hold_ticks:
			intent.jump_held = false
		await ticks(1)
		highest = maxf(highest, player.global_position.y)
		if not player.is_grounded():
			air += 1
		elif i > 5:
			break
	return Vector2(highest - start, air * DT)


func _test_jumps() -> void:
	await place(0.0, -4.0)
	var held: Vector2 = await _measure_jump(60)
	check_near(held.x, player.jump_height, 0.02, "height of a held jump")
	await place(0.0, -4.0)
	var tapped: Vector2 = await _measure_jump(1)
	check_between(tapped.x / held.x, 0.4, 0.62, "a tapped jump is about half as high")
	await place(0.0, -4.0)
	var short_hold: Vector2 = await _measure_jump(8)
	check_between(short_hold.x, tapped.x + 0.05, held.x - 0.05, "in between when held in between")
	# Running: how far a jump goes.
	await place(-10.0, -4.0, PI / 2.0)
	forward()
	await seconds(0.5)
	var from: Vector3 = player.global_position
	await _measure_jump(60)
	var distance: float = player.global_position.distance_to(from)
	check_between(distance, 1.5, 4.0, "length of a running jump")
	# The head meets the low roof (underside at 2.1) and comes straight back.
	await place(-24.0, 18.0)
	var capped: Vector2 = await _measure_jump(60)
	check_between(capped.x, 0.1, 0.35, "jump under the roof")
	check(capped.y < 0.35, "no hanging under the roof, %.2f s" % capped.y)
	_notes.append("jump held %.2f m %.2f s, tapped %.2f m %.2f s, running %.1f m" % [
		held.x, held.y, tapped.x, tapped.y, distance
	])


## Walks off the ledge (z = 2) and presses jump `late` ticks after the feet left it.
func _jumps_after_ledge(late: int) -> bool:
	await place(26.0, 3.0, PI)
	forward()
	while player.is_grounded():
		await ticks(1)
	await ticks(late - 1)
	jump(true)
	await ticks(2)
	return player.velocity.y > 0.0


## Presses jump `early` ticks before the feet touch the floor.
func _jumps_on_landing(early: int) -> bool:
	# First find out how long the fall takes, then repeat it.
	var fall: int = 0
	await place(0.0, -4.0, 0.0, 1.0)
	while not player.is_grounded() or fall < 3:
		await ticks(1)
		fall += 1
	await place(0.0, -4.0, 0.0, 1.0)
	await ticks(fall - early)
	check(not player.is_grounded(), "still falling %d ticks before landing" % early)
	jump(true)
	await ticks(early + 3)
	return player.velocity.y > 0.0


func _test_grace_times() -> void:
	check(await _jumps_after_ledge(6), "jump 0.10 s after the ledge")
	check(not await _jumps_after_ledge(9), "no jump 0.15 s after the ledge")
	check(await _jumps_on_landing(6), "jump pressed 0.10 s before landing")
	check(not await _jumps_on_landing(9), "no jump when pressed 0.15 s before landing")
	# One press, one jump.
	await place(0.0, -4.0)
	jump(true)
	await seconds(1.5)
	check(player.is_grounded() and absf(player.global_position.y) < 0.01, "holding Space jumps once")


## Runs for `time` seconds, or until z falls below `stop_z`, and returns the ticks without floor contact.
func _count_airborne(time: float, sprint := false, stop_z := -INF) -> int:
	forward()
	intent.sprint = sprint
	var airborne: int = 0
	for i: int in roundi(time / DT):
		if player.global_position.z < stop_z:
			break
		await ticks(1)
		airborne += int(not player.is_grounded() or player.rules.state == PlayerRules.State.AIR)
	return airborne


func _test_slopes() -> void:
	for sprint: bool in [false, true] as Array[bool]:
		var name_of: String = "sprinting" if sprint else "jogging"
		await place(14.0, 1.0)
		check((await _count_airborne(1.5, sprint)) == 0, name_of + " up 20 degrees")
		check(player.global_position.y > 1.0, name_of + " gets up the ramp")
		var pace: float = player.sprint_speed if sprint else player.jog_speed
		check_near(player.get_real_velocity().length(), pace, 0.1, name_of + " speed along the ramp")
		await place(14.0, 20.0, PI)
		check((await _count_airborne(7.0, sprint, 0.0)) == 0, name_of + " over the edge and down 20 degrees")
		check_near(player.global_position.y, 0.0, 0.05, name_of + " is back down")
	# Standing on the ramp: no creeping.
	await place(14.0, 10.0)
	var stood: Vector3 = player.global_position
	await seconds(2.0)
	check(player.global_position.distance_to(stood) < 0.01, "stands still on a slope")
	# 50 degrees are too steep, walking and jumping.
	await place(20.0, 1.0)
	await _count_airborne(2.0)
	check(player.global_position.y < 0.15, "50 degrees not climbed: %.2f" % player.global_position.y)
	await place(20.0, 1.0)
	forward()
	for i: int in 6:
		jump(true)
		await seconds(0.8)
	await seconds(1.0)
	check(player.global_position.y < 0.5, "50 degrees not climbed by jumping: %.2f" % player.global_position.y)
	await place(20.0, 5.0)
	await seconds(2.0)
	check(player.global_position.y < 0.2, "slides off 50 degrees: %.2f" % player.global_position.y)


func _test_steps() -> void:
	var worst: float = 0.0
	for stairs: float in [-14.0, -20.0] as Array[float]:
		for sprint: bool in [false, true] as Array[bool]:
			var what: String = "%s stairs%s" % ["low" if stairs > -17.0 else "high", ", sprinting" if sprint else ""]
			var top: float = world.get_ground_height(stairs, 8.0)
			await place(stairs, 0.0)
			forward()
			intent.sprint = sprint
			var airborne: int = 0
			var drawn: float = player.visual.global_position.y
			while player.global_position.z < 6.0 and airborne < 100:
				await ticks(1)
				airborne += int(not player.is_grounded())
				worst = maxf(worst, absf(player.visual.global_position.y - drawn))
				drawn = player.visual.global_position.y
				if flat_speed() < 0.5 and player.global_position.z > 1.0:
					break
			check(airborne == 0, "%s up: %d ticks in the air" % [what, airborne])
			check_near(player.global_position.y, top, 0.02, what + " climbed")
			await place(stairs, 8.0, PI)
			check((await _count_airborne(2.6, sprint)) == 0, what + " down without leaving the floor")
			check_near(player.global_position.y, 0.0, 0.02, what + " down")
	check(worst < 0.12, "steps are smoothed for the eye: %.3f m in one tick" % worst)
	_notes.append("largest drawn step per tick on stairs %.3f m" % worst)
	# At other paces and at an angle: sliding along a step must not keep the body from climbing it.
	var jog: float = player.jog_speed
	for stairs: float in [-14.0, -20.0] as Array[float]:
		for pace: float in [1.0, 2.6, 8.8] as Array[float]:
			for turn: float in [-0.3, 0.15, 0.3] as Array[float]:
				player.jog_speed = pace
				await place(stairs - 3.0 * turn, 1.1, turn)
				forward()
				for i: int in roundi(60.0 * (3.0 + 6.0 / pace)):
					await ticks(1)
					if player.global_position.z > 5.0:
						break
				check(player.global_position.y > 0.85, "climbs at %.1f m/s, %.2f rad off" % [pace, turn])
	player.jog_speed = jog
	# The ledge is no step.
	await place(26.0, 0.0)
	await _count_airborne(1.0)
	check(player.global_position.y < 0.01, "a 1.2 m ledge is not climbed")


func _test_water() -> void:
	# Through the ford: slower, but across.
	await place(-9.0, -7.0, PI)
	forward()
	intent.sprint = true
	await seconds(2.5)
	check_between(player.get_water_depth(), 0.2, 0.3, "stands in the ford")
	check(flat_speed() < 0.95 * player.jog_speed, "wading is slower than a jog: %.2f" % flat_speed())
	_notes.append("wading 0.25 m deep at %.2f m/s" % flat_speed())
	await seconds(3.0)
	check(player.global_position.z < -18.0, "crossed the ford, z %.1f" % player.global_position.z)
	check(not (world as ArenaWorld).splashes.is_empty(), "wading splashes")

	# From both banks and from the ford the deep part is closed, at several angles.
	var deepest: float = 0.0
	for bank: float in [-7.0, -19.0] as Array[float]:
		for turn: float in [-60.0, -30.0, 0.0, 30.0, 60.0] as Array[float]:
			await place(0.0, bank, (PI if bank > -13.0 else 0.0) + deg_to_rad(turn))
			forward()
			intent.sprint = true
			for i: int in 180:
				await ticks(1)
				deepest = maxf(deepest, player.get_water_depth())
			check(signf(player.global_position.z + 13.0) == signf(bank + 13.0), "stays on its bank")
			if absf(turn) > 45.0:
				check(absf(player.global_position.x) > 2.0, "slides along the edge")
	await place(-9.0, -13.0, PI / 2.0)
	forward()
	await seconds(4.0)
	deepest = maxf(deepest, player.get_water_depth())
	check(player.global_position.x < -5.0, "the ford's edge holds, x %.1f" % player.global_position.x)
	check(deepest <= world.get_max_wade_depth() + 0.05, "never waded deeper than allowed: %.2f" % deepest)
	_notes.append("deepest wade %.3f m of %.2f" % [deepest, world.get_max_wade_depth()])

	# A little past the limit, on the bank: pushing in any direction must lead somewhere, or at least
	# back up. (On the forest's uneven banks an earlier barrier held the player fast here.)
	for turn: int in 16:
		var yaw: float = turn * TAU / 16.0
		await place(0.0, -9.5, yaw)  # 0.5 m deep
		var held: Vector3 = player.global_position
		forward()
		await seconds(1.5)
		check(player.get_water_depth() <= world.get_max_wade_depth() + 0.03, "led back up, yaw %d/16" % turn)
		# Straight across the river the edge is a wall; everywhere else there is a way.
		var way: float = 0.1 if turn == 8 else 0.5
		check(player.global_position.distance_to(held) > way, "gets away, yaw %d/16" % turn)

	# Out of the deep, from every spot, towards either bank.
	var longest: float = 0.0
	var stuck: int = 0
	for x: float in [-29.0, -20.0, -3.0, 0.0, 3.0, 8.0, 15.0, 29.0] as Array[float]:
		for z: float in [-15.0, -14.0, -13.0, -12.0, -11.0] as Array[float]:
			for yaw: float in [0.0, PI] as Array[float]:
				await place(x, z, yaw)
				check(player.get_water_depth() > 1.0, "starts deep")
				forward()
				var time: float = 0.0
				while player.get_water_depth() > 0.0 and time < 10.0:
					await ticks(1)
					time += DT
				longest = maxf(longest, time)
				stuck += int(time >= 10.0)
	check(stuck == 0, "%d of 80 walks out of the deep got stuck" % stuck)
	check(longest < 8.0, "out of the deep within %.1f s" % longest)
	_notes.append("out of the deep in at most %.1f s" % longest)

	# Jumping out of deep water works too, and jumping in from the bridge makes a splash.
	await place(5.5, -13.0, PI / 2.0, ArenaWorld.BRIDGE_TOP)
	(world as ArenaWorld).splashes.clear()
	forward()
	await seconds(2.0)
	check(player.get_water_depth() > 1.0, "walked off the bridge into the deep")
	check((world as ArenaWorld).splashes.size() > 0, "a splash")

	# Over the bridge: dry, and at full pace.
	await place(5.5, -6.0, PI)
	forward()
	var slowest: float = INF
	var wet: float = 0.0
	await seconds(0.6)
	while player.global_position.z > -18.0 and slowest > 0.1:
		await ticks(1)
		slowest = minf(slowest, flat_speed())
		wet = maxf(wet, player.get_water_depth())
	check(slowest > 0.95 * player.jog_speed, "full pace over the bridge: %.2f" % slowest)
	check(wet == 0.0, "the bridge is dry")


func _test_bounds_and_rescue() -> void:
	var limit: float = 30.0 - Player.RADIUS
	for turn: float in [0.0, 90.0, 180.0, 270.0] as Array[float]:
		var yaw: float = deg_to_rad(turn)
		await place(sin(yaw) * 28.0, cos(yaw) * 28.0, yaw + 0.6)
		var from: Vector3 = player.global_position
		forward()
		intent.sprint = true
		await seconds(2.0)
		var at: Vector3 = player.global_position
		check(absf(at.x) <= limit + 0.001 and absf(at.z) <= limit + 0.001, "inside the bounds")
		check(at.distance_to(from) > 3.0, "slides along the bounds")
	# Below the world: back to where it was last safe.
	await place(3.0, -4.0)
	await seconds(0.5)
	var safe: Vector3 = player.global_position
	player.global_position = Vector3(3.0, -6.0, -4.0)
	await ticks(3)
	check(player.global_position.distance_to(safe) < 0.05, "rescued to safe ground")
	await ticks(5)
	# Again at once: the safe ground was none, so back to the start.
	player.global_position = Vector3(3.0, -6.0, -4.0)
	await ticks(3)
	check(player.global_position.distance_to(world.get_spawn_transform().origin) < 0.05, "then to the start")
	await place(10.0, -4.0, 1.0)
	forward()
	await seconds(0.3)
	release_all()
	player.respawn()
	await ticks(1)
	check(player.global_position.distance_to(world.get_spawn_transform().origin) < 0.01, "respawn")
	check(flat_speed() < 0.001, "respawn stands still")


## The same through the keyboard: hold W, sprint, jump.
func _test_real_keys() -> void:
	await place(0.0, -4.0, PI / 2.0)
	player.scripted_intent = null
	await _key(KEY_W, true)
	await seconds(0.5)
	check_near(flat_speed(), player.jog_speed, 0.01, "W held: jog")
	check(player.velocity.x > 0.0, "W goes where the camera looks")
	await _key(KEY_SHIFT, true)
	await seconds(0.5)
	check_near(flat_speed(), player.sprint_speed, 0.01, "Shift held: sprint")
	await _key(KEY_SHIFT, false)
	await _key(KEY_CTRL, true)
	await seconds(0.5)
	check_near(flat_speed(), player.walk_speed, 0.01, "Ctrl held: walk")
	await _key(KEY_CTRL, false)
	await _key(KEY_SPACE, true)
	await ticks(3)
	check(not player.is_grounded(), "Space jumps")
	await _key(KEY_SPACE, false)
	await _key(KEY_W, false)
	await seconds(1.5)
	check(flat_speed() < 0.001 and player.is_grounded(), "stands still again")
	player.scripted_intent = intent


func _key(code: Key, pressed: bool) -> void:
	var event := InputEventKey.new()
	event.keycode = code
	event.physical_keycode = code
	event.pressed = pressed
	Input.parse_input_event(event)
	await get_tree().process_frame
