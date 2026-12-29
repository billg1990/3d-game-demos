extends PlayerCase
## A stress run by hand, not part of run_checks.sh: the player runs about the level for some minutes of
## game time, turning, jumping and swinging at random (same seed, same run), and the script counts
## what must never happen. It passes in any level:
##   godot --headless --path . --fixed-fps 60 [res://scenes/arena.tscn] -- --run-script=res://tests/arena/roam.gd

const MINUTES := 4.0

var _rescues: int = 0


func _ready() -> void:
	await take_over()
	rig.auto_turn_speed = 38.0
	player.teleported.connect(func() -> void: _rescues += 1)
	var ball := PhysicsShapeQueryParameters3D.new()
	var sphere := SphereShape3D.new()
	sphere.radius = 0.15
	ball.shape = sphere
	ball.collision_mask = 1
	var space: PhysicsDirectSpaceState3D = world.get_world_3d().direct_space_state
	var random := RandomNumberGenerator.new()
	random.seed = 7
	var ticks_total: int = roundi(MINUTES * 60.0 / DT)
	var blocked: int = 0
	var longest_blocked: int = 0
	var blips: int = 0
	var short_air: int = 0
	var inside: int = 0
	var low: int = 0
	var reversals: int = 0
	var last_step: float = 0.0
	var distance: float = rig.get_distance()
	var deepest: float = 0.0
	var travelled: float = 0.0
	var before: Vector3 = player.global_position
	var air: int = 0
	var jumped: bool = false
	# The controller and the camera are called from here instead of by the engine, to time them.
	player.set_physics_process(false)
	rig.set_process(false)
	var times: Array[PackedFloat64Array] = [PackedFloat64Array(), PackedFloat64Array()]
	for i: int in ticks_total:
		if i % 90 == 0:
			intent.move = Vector2.from_angle(random.randf() * TAU) if random.randf() < 0.5 else Vector2(0.0, 1.0)
			intent.sprint = random.randf() < 0.5
			if random.randf() < 0.4:
				rig._look(random.randf_range(-1.5, 1.5), random.randf_range(-0.3, 0.3))
			if random.randf() < 0.25:
				attack()
			if random.randf() < 0.25:
				jump(true)
		await ticks(1)
		var begun: int = Time.get_ticks_usec()
		player.call(&"_physics_process", DT)
		times[0].append((Time.get_ticks_usec() - begun) / 1000.0)
		begun = Time.get_ticks_usec()
		rig.call(&"_process", DT)
		times[1].append((Time.get_ticks_usec() - begun) / 1000.0)
		var step: float = Vector2(player.global_position.x - before.x, player.global_position.z - before.z).length()
		travelled += step
		before = player.global_position
		deepest = maxf(deepest, player.get_water_depth())
		var is_blocked: bool = step < 0.005 and player.rules.state == PlayerRules.State.GROUND
		blocked = blocked + 1 if is_blocked else 0
		longest_blocked = maxi(longest_blocked, blocked)
		if blocked == 90:
			var things: PackedStringArray = []
			for c: int in player.get_slide_collision_count():
				things.append((player.get_slide_collision(c).get_collider() as Node).name)
			print("1.5 s without moving: %s, wish %s, view %.1f, against %s, water %.2f m" % [
				before, intent.move, rig.yaw, things, player.get_water_depth()
			])
		if player.is_grounded():
			short_air += air
			blips += int(air > 0 and air < 8 and not jumped)
			air = 0
			jumped = false
		else:
			air += 1
			jumped = jumped or player.velocity.y > 1.0
		var at: Vector3 = rig.camera.global_position
		ball.transform = Transform3D(Basis.IDENTITY, at)
		if not space.intersect_shape(ball, 1).is_empty():
			inside += 1
			if inside < 6:
				print("camera inside something: camera %s, player %s, distance %.2f" % [at, before, rig.get_distance()])
		low += int(at.y < world.get_ground_height(at.x, at.z) + 0.1)
		var change: float = rig.get_distance() - distance
		distance = rig.get_distance()
		if absf(change) > 0.02:
			reversals += int(change * last_step < 0.0)
			last_step = change
	check(_rescues == 0, "%d falls through the ground" % _rescues)
	check(inside == 0, "camera inside something in %d ticks" % inside)
	check(low == 0, "camera below the ground in %d ticks" % low)
	done(
		"%.0f m travelled, longest time blocked %.1f s, deepest water %.2f m, " % [travelled, longest_blocked * DT, deepest]
		+ "%d short losses of the ground (%d air ticks in all), " % [blips, short_air]
		+ "camera distance changed direction %.1f times a minute, " % (reversals / MINUTES)
		+ "controller %s, camera %s" % [_describe(times[0]), _describe(times[1])]
	)


## The median, the slowest of a hundred and the slowest of all, in milliseconds.
func _describe(times: PackedFloat64Array) -> String:
	times.sort()
	return "%.2f / %.2f / %.1f ms" % [times[times.size() / 2], times[times.size() * 99 / 100], times[-1]]
