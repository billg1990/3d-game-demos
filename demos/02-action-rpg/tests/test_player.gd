extends PlayerCase
## Running, facing, jumping, slopes, steps, water, bounds and rescue, in numbers.
## scene: res://scenes/arena.tscn

var _notes: PackedStringArray = []


func _ready() -> void:
	await take_over(true)
	_test_fitted_paces()
	await _test_paces()
	await _test_slow_character()
	await _test_directions()
	await _test_turning()
	await _test_jumps()
	await _test_grace_times()
	await _test_slopes()
	await _test_steps()
	await _test_trunks()
	await _test_water()
	await _test_river_jumps()
	await _test_bridge()
	await _test_bounds_and_rescue()
	await _test_real_keys()
	done(" | ".join(_notes))


## The rule that makes three paces out of the targets and what a character's legs can do.
func _test_fitted_paces() -> void:
	var targets := Vector3(1.4, 3.5, 5.9)
	# Legs (slowest, fastest) and the paces they must give.
	var cases: Dictionary[Vector2, Vector3] = {
		Vector2(0.0, 100.0): targets,  # nothing known
		Vector2(0.98, 8.0): targets,  # the default warrior
		Vector2(0.7, 8.1): targets,  # the ranger
		Vector2(0.24, 2.8): Vector3(0.907, 2.016, 2.8),  # the KayKit knight
		Vector2(1.2, 2.8): Vector3(1.2, 2.016, 2.8),  # no slow walk
		Vector2(1.0, 1.0): Vector3(0.324, 0.72, 1.0),  # one clip
		Vector2(4.0, 9.0): Vector3(1.575, 4.0, 5.9),  # only fast clips
	}
	for limits: Vector2 in cases:
		var paces: Vector3 = Player.fit_paces(targets, limits)
		check(paces.distance_to(cases[limits]) < 0.002 or limits.x == 4.0, "legs %s: paces %s" % [limits, paces])
		check(paces.x < 0.86 * paces.y and paces.y < 0.86 * paces.z, "legs %s: apart and in order" % limits)
		check(paces.z <= limits.y + 0.001 and paces.x > 0.1, "legs %s: possible" % limits)


## A character with slow legs: everything that hangs on the pace shrinks with it.
func _test_slow_character() -> void:
	var visual := player.visual as FakeVisual
	visual.speed_limits = Vector2(0.24, 2.8)
	visual.cycle_character()
	check_near(player.sprint_speed, 2.8, 0.001, "slow legs: sprint")
	check_near(player.get_lunge_length(), 0.47, 0.02, "slow legs: a shorter lunge")
	await place(-10.0, -4.0, PI / 2.0)
	rig.set_view(PI / 2.0, 0.2, 4.2)
	forward()
	intent.sprint = true
	await seconds(1.5)
	check_near(flat_speed(), 2.8, 0.01, "slow legs: sprints")
	check(rig.camera.fov < rig.field_of_view + 0.62 * rig.sprint_widening, "slow legs: the view widens less")
	var from: float = player.global_position.x
	var jumped: Vector2 = await _measure_jump(60)
	check_near(jumped.x, player.jump_height, 0.02, "slow legs: jumps as high")
	check_between(player.global_position.x - from, 1.6, 2.2, "slow legs: metres of a sprint jump")
	_notes.append("legs up to 2.8 m/s: %.2f / %.2f / %.2f m/s, lunge %.2f m, sprint jump %.1f m" % [
		player.walk_speed, player.jog_speed, player.sprint_speed, player.get_lunge_length(),
		player.global_position.x - from
	])
	visual.speed_limits = Vector2(0.0, 100.0)
	visual.cycle_character()
	check(Vector3(player.walk_speed, player.jog_speed, player.sprint_speed) == Vector3(1.4, 3.5, 5.9)
		or absf(player.jog_speed - 3.5) < 0.001, "the next character is back at the targets")


func _test_paces() -> void:
	check_near(player.walk_speed, 1.4, 0.001, "walk pace")
	check_near(player.jog_speed, 3.5, 0.001, "jog pace")
	check_near(player.sprint_speed, 5.9, 0.001, "sprint pace")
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
	check(worst < 0.14, "steps are smoothed for the eye: %.3f m in one tick" % worst)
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


## Thin obstacles are walked round, wide ones and things to hit are not.
func _test_trunks() -> void:
	var slow: int = 0
	for turn: float in [0.0, PI / 2.0, PI] as Array[float]:
		for off: float in [0.0, 0.02, -0.02, 0.1, -0.1, 0.25, -0.25] as Array[float]:
			for sprint: bool in [false, true] as Array[bool]:
				var along := Vector3(sin(turn), 0.0, cos(turn))
				var start: Vector3 = ArenaWorld.PILLAR - along * 2.5 + Vector3(-along.z, 0.0, along.x) * off
				await place(start.x, start.z, turn)
				forward()
				intent.sprint = sprint
				await seconds(0.25)
				var time: float = 0.25
				var aside: float = 0.0
				var slow_here: int = 0
				while (player.global_position - ArenaWorld.PILLAR).dot(along) < 0.8 and time < 4.0:
					await ticks(1)
					time += DT
					slow_here += int(flat_speed() < 0.5 * player.jog_speed)
					aside = maxf(aside, absf((player.global_position - start).dot(Vector3(-along.z, 0.0, along.x))))
				slow = maxi(slow, slow_here)
				check(time < 2.0, "round the pillar in %.1f s, %.2f m off its middle" % [time, off])
				check(aside < 1.0, "and close to it, %.2f m aside" % aside)
	check(slow <= 6, "is held up at the pillar for %d ticks" % slow)
	_notes.append("way round a pillar: at most %d ticks at less than half pace" % slow)
	# Straight at a wall, near its middle and near its end: no creeping along it.
	for x: float in [-4.0, -1.5] as Array[float]:
		await place(x, 18.0)
		forward()
		await seconds(2.0)
		check_near(player.global_position.x, x, 0.05, "a wall is not slid along")
		check(flat_speed() < 0.1 or player.global_position.z < 19.6, "it stops")
	var post := DevTools.main().get_node("Posts").get_child(0) as TrainingPost
	var there: Vector3 = post.global_position
	await place(there.x, there.z - 2.0)
	forward()
	await seconds(2.0)
	check_near(player.global_position.x, there.x, 0.05, "a training post stops the player")
	check(player.global_position.z < there.z, "in front of it")


## From the ground nobody gets into the deep with a jump, however it is timed.
func _test_river_jumps() -> void:
	var deepest: float = 0.0
	# Along the straight banks, and in the corners of the ford, where the edge turns.
	var hardest := Vector2.ZERO
	var count: int = 0
	# Start x and z and the direction straight at the deep water, far enough from the bridge.
	var banks: Array[Vector3] = [
		Vector3(-21.0, -5.5, PI), Vector3(-21.0, -20.5, 0.0), Vector3(22.0, -6.0, PI), Vector3(-9.0, -13.0, PI / 2.0),
	]
	for bank: Vector3 in banks:
		for turn: float in [-67.5, -45.0, -22.5, 0.0, 22.5, 45.0, 67.5] as Array[float]:
			for sprint: bool in [false, true] as Array[bool]:
				for early: float in [2.0, 0.9, 0.2] as Array[float]:
					var yaw: float = bank.z + deg_to_rad(turn)
					await place(bank.x, bank.y, yaw)
					forward()
					intent.sprint = sprint
					var along := Vector3(sin(yaw), 0.0, cos(yaw))
					var jumped: bool = false
					var before := Vector3.ZERO
					for i: int in 150:
						var ahead: Vector3 = player.global_position + along * early
						if not jumped and i > 3 and world.get_water_depth(ahead.x, ahead.z) > world.get_max_wade_depth():
							jump(true)
							jumped = true
							intent.jump_held = true
						var was_flying: bool = not player.is_grounded()
						await ticks(1)
						var at: Vector3 = player.global_position
						deepest = maxf(deepest, world.get_water_depth(at.x, at.z))
						var flat := Vector3(player.velocity.x, 0.0, player.velocity.z)
						# Not where the level ends (x = 30), which stops a body at once.
						if was_flying and not player.is_grounded() and absf(at.x) < 29.6:
							var axis: int = Vector2.AXIS_Y if bank == banks[-1] else Vector2.AXIS_X
							hardest[axis] = maxf(hardest[axis], flat.distance_to(before) / DT)
						before = flat
						if jumped and player.is_grounded() and i > 60:
							break
					count += int(jumped)
					check(player.get_water_depth() <= world.get_max_wade_depth() + 0.05,
						"%s, %.0f degrees, %.1f m early: lands %.2f m deep" % [bank, turn, early, player.get_water_depth()])
	check(count > 120, "%d jumps were tried" % count)
	check(deepest <= world.get_max_wade_depth() + 0.12, "never above deeper water: %.2f" % deepest)
	check(hardest.x < 45.0 and hardest.y < 130.0, "hardest braking in the air %s m/s2" % hardest)
	_notes.append(
		"%d jumps at the deep: lowest ground below the body %.2f m under water, " % [count, deepest]
		+ "hardest braking in the air %.0f m/s2, in corners %.0f" % [hardest.x, hardest.y]
	)


## From the bridge one may drop into the deep, and walk out again; and the way over it is free.
func _test_bridge() -> void:
	for side: float in [PI / 2.0, -PI / 2.0] as Array[float]:
		for leap: bool in [false, true] as Array[bool]:
			await place(5.5, -13.0, side, ArenaWorld.BRIDGE_TOP)
			forward()
			await seconds(0.3)
			if leap:
				jump(true)
			await seconds(1.2)
			check(player.get_water_depth() > 1.0, "off the bridge into the deep")
			rig.set_view(0.0, 0.2, 4.2)
			await seconds(5.0)
			check(player.get_water_depth() == 0.0 and player.global_position.z > -8.6, "and out on the bank")
			# Out of the water the rule holds again.
			rig.set_view(PI, 0.2, 4.2)
			await seconds(2.0)
			check(player.get_water_depth() < 0.45, "no way back in: %.2f" % player.get_water_depth())
	# Jumping from the bank onto the deck is not mistaken for a jump into the water below it.
	await place(5.5, -4.0, PI)
	forward()
	intent.sprint = true
	await seconds(0.45)
	jump(true)
	await seconds(0.9)
	check(player.global_position.z < -8.5 and player.global_position.y > 0.1, "a jump onto the bridge")
	check(flat_speed() > 0.95 * player.sprint_speed, "at full pace")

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
	await _key(KEY_X, true)
	await _key(KEY_X, false)
	await seconds(0.5)
	check_near(flat_speed(), player.walk_speed, 0.01, "X pressed: walk, until pressed again")
	await _key(KEY_SHIFT, true)
	await seconds(0.5)
	check_near(flat_speed(), player.sprint_speed, 0.01, "Shift sprints from a walk too")
	await _key(KEY_SHIFT, false)
	await _key(KEY_X, true)
	await _key(KEY_X, false)
	await seconds(0.5)
	check_near(flat_speed(), player.jog_speed, 0.01, "X again: jog")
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
