extends PlayerCase
## Looking around, zooming, staying out of things, and following by itself.
## scene: res://scenes/arena.tscn
##
## With --curve=<file> the distance curve of the pillar pass is written there as CSV.

## Largest ball (metres) that must fit at the camera at any time. The near plane reaches 0.06.
const CLEAR_BALL := 0.15

var _notes: PackedStringArray = []
var _ball := PhysicsShapeQueryParameters3D.new()
var _auto_turn: float


func _ready() -> void:
	_auto_turn = (DevTools.main().get_node("CameraRig") as FollowCamera).auto_turn_speed
	await take_over(true)
	var sphere := SphereShape3D.new()
	sphere.radius = CLEAR_BALL
	_ball.shape = sphere
	_ball.collision_mask = 1
	await _test_pointer()
	await _test_zoom_and_pitch()
	await _test_jump_framing()
	await _test_shoulder()
	await _test_close_wall()
	await _test_clearance(false)
	await _test_clearance(true)
	await _test_trunk_pass()
	await _test_wall_pass()
	await _test_auto_follow()
	await _test_turn_rate()
	await _test_scripted_view()
	done(" | ".join(_notes))


func _frames(n: int) -> void:
	for i: int in n:
		await get_tree().process_frame


func _send(event: InputEvent) -> void:
	Input.parse_input_event(event)
	await _frames(1)


func _move_mouse(points: Vector2) -> void:
	var event := InputEventMouseMotion.new()
	event.relative = points
	event.screen_relative = points
	await _send(event)


func _button(index: MouseButton) -> void:
	for pressed: bool in [true, false] as Array[bool]:
		var event := InputEventMouseButton.new()
		event.button_index = index
		event.pressed = pressed
		await _send(event)


func _key(code: Key, pressed: bool) -> void:
	var event := InputEventKey.new()
	event.keycode = code
	event.physical_keycode = code
	event.pressed = pressed
	await _send(event)


func _test_pointer() -> void:
	await place(0.0, -4.0)
	check(not rig.pointer_captured, "starts with a free pointer")
	var before := Vector2(rig.yaw, rig.pitch)
	await _move_mouse(Vector2(80.0, 40.0))
	check(before == Vector2(rig.yaw, rig.pitch), "a free pointer does not turn the view")
	await _button(MOUSE_BUTTON_LEFT)
	check(rig.pointer_captured, "a click captures")
	await _move_mouse(Vector2(100.0, 40.0))
	await _frames(1)  # process_frame comes before _process
	var turned := Vector2(rig.yaw, rig.pitch) - before
	check_near(rad_to_deg(turned.x), -100.0 * rig.sensitivity, 0.01, "mouse right turns right")
	check_near(rad_to_deg(turned.y), 40.0 * rig.sensitivity, 0.01, "mouse down looks down")
	check_near(player.view_yaw, rig.yaw, 0.0001, "the player knows the view")
	await _move_mouse(Vector2(90000.0, 0.0))
	check(absf(angle_difference(before.x + turned.x, rig.yaw)) < deg_to_rad(40.0), "a bogus jump is cut")
	await _key(KEY_ESCAPE, true)
	await _key(KEY_ESCAPE, false)
	check(not rig.pointer_captured, "Esc frees")
	for what: int in [
		NOTIFICATION_APPLICATION_FOCUS_OUT, NOTIFICATION_WM_WINDOW_FOCUS_OUT
	] as Array[int]:
		await _button(MOUSE_BUTTON_LEFT)
		check(rig.pointer_captured, "captured again")
		get_tree().root.propagate_notification(what)
		check(not rig.pointer_captured, "losing the focus frees")
	# Arrow keys work with a free pointer.
	var yaw: float = rig.yaw
	await _key(KEY_RIGHT, true)
	await _frames(29)
	await _key(KEY_RIGHT, false)
	check_near(rad_to_deg(angle_difference(rig.yaw, yaw)), 60.0, 5.0, "half a second of arrow key")
	var sensitivity: float = rig.sensitivity
	await _key(KEY_BRACKETRIGHT, true)
	await _key(KEY_BRACKETRIGHT, false)
	check(rig.sensitivity > sensitivity, "] looks faster")
	await _key(KEY_BRACKETLEFT, true)
	await _key(KEY_BRACKETLEFT, false)
	check_near(rig.sensitivity, sensitivity, 0.0001, "[ takes it back")


func _test_zoom_and_pitch() -> void:
	await place(0.0, -4.0)
	var start: float = rig.get_distance()
	check_near(start, 4.2, 0.01, "default distance")
	await _button(MOUSE_BUTTON_WHEEL_UP)
	await _frames(60)
	check_near(rig.get_distance(), start * exp(-rig.wheel_zoom_strength), 0.02, "one notch in")
	# A pan or pinch event reaches the scene twice in Godot 4.8 and must still count once.
	rig.set_view(0.0, 0.2, 4.2)
	var pan := InputEventPanGesture.new()
	pan.delta = Vector2(0.0, 25.0)
	await _send(pan)
	await _frames(60)
	check_near(rig.get_distance(), 4.2 * exp(25.0 * rig.pan_zoom_strength), 0.02, "a scroll counts once")
	rig.set_view(0.0, 0.2, 4.2)
	var pinch := InputEventMagnifyGesture.new()
	pinch.factor = 1.05
	await _send(pinch)
	await _frames(60)
	check_near(rig.get_distance(), 4.2 * pow(1.05, -rig.pinch_zoom_strength), 0.02, "a pinch counts once")
	for i: int in 40:
		await _button(MOUSE_BUTTON_WHEEL_UP)
	await _frames(60)
	check_near(rig.get_distance(), rig.min_distance, 0.01, "nearest")
	for i: int in 40:
		await _button(MOUSE_BUTTON_WHEEL_DOWN)
	await _frames(90)
	check_near(rig.get_distance(), rig.max_distance, 0.02, "farthest")
	rig.set_pointer_captured(true)
	for direction: float in [1.0, -1.0] as Array[float]:
		for i: int in 12:
			await _move_mouse(Vector2(0.0, 200.0 * direction))
		var limit: float = rig.max_pitch if direction > 0.0 else rig.min_pitch
		check_near(rad_to_deg(rig.pitch), limit, 0.01, "pitch limit")
	rig.set_pointer_captured(false)


## A jump moves the frame less than the body.
func _test_jump_framing() -> void:
	await place(0.0, -4.0)
	var low: float = rig.get_pivot().y
	jump(true)
	var most: float = 0.0
	var fastest: float = 0.0
	var before: float = low
	for i: int in 60:
		await _frames(1)
		most = maxf(most, rig.get_pivot().y - low)
		fastest = maxf(fastest, absf(rig.get_pivot().y - before) / DT)
		before = rig.get_pivot().y
	check_between(most, 0.5, 1.05, "how much of a 1.2 m jump the camera takes on")
	_notes.append("jump: pivot rises %.2f m, at most %.1f m/s" % [most, fastest])


## Free height above ground and water, or -1 when something is within CLEAR_BALL of the camera.
func _clearance() -> float:
	var at: Vector3 = rig.camera.global_position
	_ball.transform = Transform3D(Basis.IDENTITY, at)
	if not world.get_world_3d().direct_space_state.intersect_shape(_ball, 1).is_empty():
		return -1.0
	var clear: float = at.y - world.get_ground_height(at.x, at.z)
	if world.get_water_depth(at.x, at.z) > 0.0:
		clear = minf(clear, at.y - world.get_water_level())
	return clear


## The view over the right shoulder (key V).
func _test_shoulder() -> void:
	await place(0.0, -4.0, 0.7)
	check(not rig.over_shoulder and rig.get_shift() == 0.0, "starts centred")
	var turn: Basis = rig.camera.global_basis
	var centred: Vector3 = rig.camera.global_position
	var told: Array[bool] = []
	rig.shoulder_view_changed.connect(func(over: bool) -> void: told.append(over))
	await _key(KEY_V, true)
	await _key(KEY_V, false)
	var last: float = rig.get_shift()
	var largest: float = 0.0
	var frames: int = 0
	while absf(rig.get_shift() - rig.shoulder_shift) > 0.02 and frames < 60:
		await _frames(1)
		frames += 1
		largest = maxf(largest, rig.get_shift() - last)
		last = rig.get_shift()
	check(told == ([true] as Array[bool]), "V switches once")
	check(largest < 0.06, "eased: at most %.3f m in a frame" % largest)
	check(frames < 20, "there after %.2f s" % (frames * DT))
	await _frames(60)
	var moved: Vector3 = rig.camera.global_position - centred
	check(rig.camera.global_basis.is_equal_approx(turn), "the look direction stays")
	check_near(moved.dot(turn.x), rig.shoulder_shift, 0.01, "moved to the right")
	check(moved.length() < rig.shoulder_shift + 0.01, "and nowhere else")
	rig.set_view(0.7, 0.2, rig.min_distance)
	check_between(rig.get_shift(), 0.5 * rig.shoulder_shift, 0.8 * rig.shoulder_shift, "less when close")
	# A wall on the right side: the wall's face is at x = -8, the player runs along it.
	await place(-8.5, 20.0, 0.0)
	rig.set_view(PI, 0.1, 4.2)  # looking along -z: right is +x
	check(rig.get_shift() < 0.2 and _clearance() > 0.0, "a wall beside leaves %.2f m" % rig.get_shift())
	# Running past the pillar on the right hand side.
	await place(6.45, 18.0, 0.0)
	rig.set_view(0.0, 0.1, 4.2)
	forward()
	last = rig.get_shift()
	largest = 0.0
	var least: float = last
	for i: int in 120:
		await _frames(1)
		largest = maxf(largest, absf(rig.get_shift() - last))
		last = rig.get_shift()
		least = minf(least, last)
	check(least < 0.2, "gives way to a trunk: %.2f m left" % least)
	check(largest < 0.07, "without a jerk: %.3f m in a frame" % largest)
	_notes.append("shoulder view past a trunk: shift down to %.2f m, at most %.3f m in a frame" % [least, largest])
	release_all()
	await _key(KEY_V, true)
	await _key(KEY_V, false)
	await _frames(30)
	check(rig.get_shift() == 0.0 and not rig.over_shoulder, "V again: centred")


## With a wall close behind, the camera looks over the character, who fades but does not vanish.
func _test_close_wall() -> void:
	for gap: float in [0.45, 0.6, 0.9, 1.3] as Array[float]:
		await place(-4.0, 19.8 - gap, PI)
		rig.set_view(PI, 0.1, 4.2)
		await _frames(30)
		var at: Vector3 = rig.camera.global_position
		check(player.visual.visible, "%.2f m before a wall: visible" % gap)
		check(_clearance() > 0.0, "%.2f m before a wall: camera not in it" % gap)
		if gap < 1.0:
			check(at.y > player.global_position.y + 0.95 * player.visual.get_height(), "looks from above, %.2f m" % at.y)
	# Under a low roof with a wall-like limit there is no way up; nothing may be entered.
	await place(-24.0, 18.0, 0.0)
	rig.set_view(0.0, deg_to_rad(60.0), 4.2)
	await _frames(30)
	check(_clearance() > 0.0, "under the low roof")


## The camera orbits once at every place, high, level and looking up from below.
func _test_clearance(over_shoulder: bool) -> void:
	rig.over_shoulder = over_shoulder
	var places: Array[Vector3] = [
		Vector3(0.0, 0.0, 0.0), Vector3(-4.0, 0.0, 19.3), Vector3(-4.0, 0.0, 20.8), Vector3(0.6, 0.0, 20.0),
		Vector3(6.0, 0.0, 21.2), Vector3(7.5, 0.0, 22.0), Vector3(3.0, 0.0, 22.0), Vector3(-24.0, 0.0, 18.0),
		Vector3(-20.4, 0.0, 14.4), Vector3(14.0, NAN, 10.0), Vector3(11.6, 0.0, 12.0), Vector3(17.0, 0.0, 8.0),
		Vector3(23.5, 0.0, 6.0), Vector3(-9.0, NAN, -13.0), Vector3(-2.0, NAN, -8.6), Vector3(0.0, NAN, -13.0),
		Vector3(5.5, 0.15, -13.0), Vector3(-16.5, 0.0, 8.0), Vector3(0.0, 0.0, -29.6),
	]
	var worst: float = INF
	var worst_at: String = ""
	var inside: int = 0
	var looked: int = 0
	for spot: Vector3 in places:
		for tilt: float in [55.0, 12.0, -10.0, -35.0] as Array[float]:
			await place(spot.x, spot.z, 0.0, spot.y)
			rig.set_view(0.0, deg_to_rad(tilt), 4.2 if tilt > 0.0 else 6.0)
			for i: int in 120:
				rig._look(TAU / 120.0, 0.0)
				await _frames(1)
				looked += 1
				var clear: float = _clearance()
				inside += int(clear < 0.0)
				if clear < worst:
					worst = clear
					worst_at = "%s, pitch %.0f, yaw %.0f" % [spot, tilt, rad_to_deg(rig.yaw)]
	rig.over_shoulder = false
	check(inside == 0, "camera inside something in %d of %d frames, for example at %s" % [inside, looked, worst_at])
	check(worst > 0.1, "clearance %.2f at %s" % [worst, worst_at])
	_notes.append("worst clearance %s %.2f m in %d frames (%s)" % [
		"over the shoulder" if over_shoulder else "centred", worst, looked, worst_at
	])


## Orbits past the pillar, which stands between camera and player for part of the way or close to
## the camera's own path. Fine: the distance stays, or changes once. Bad: in, out, in, out.
func _test_trunk_pass() -> void:
	var curve: PackedStringArray = ["player_to_pillar_m,look_deg_per_s,frame,distance_m"]
	var worst_step: float = 0.0
	for gap: float in [1.0, 1.8, 2.6, 3.4, 4.2, 5.0] as Array[float]:
		var summary: String = "pillar at %.1f m:" % gap
		# A slow look around and a normal one, in degrees per frame.
		for speed: float in [1.0, 3.0] as Array[float]:
			await place(6.0, 22.0 - gap)
			# The camera is on the pillar's side when the view looks along -z.
			rig.set_view(PI - deg_to_rad(60.0), 0.1, 4.2)
			var moves: int = 0
			var direction: float = 0.0
			var before: float = rig.get_distance()
			var nearest: float = before
			for i: int in roundi(120.0 / speed) + 60:
				if i * speed < 120.0:
					rig._look(deg_to_rad(speed), 0.0)
				await _frames(1)
				var now: float = rig.get_distance()
				nearest = minf(nearest, now)
				curve.append("%.1f,%.0f,%d,%.3f" % [gap, speed * 60.0, i, now])
				if absf(now - before) > 0.005:
					if signf(now - before) != direction:
						direction = signf(now - before)
						moves += 1
					worst_step = maxf(worst_step, now - before)
				before = now
			check(moves <= 2, "%s at %.0f deg/s the distance changes direction %d times" % [
				summary, speed * 60.0, moves
			])
			if speed > 2.0 and gap < 3.5:
				check(moves == 0, "%s a quick look past it leaves the distance alone" % summary)
			summary += " %.0f deg/s nearest %.2f m in %d moves" % [speed * 60.0, nearest, moves]
		_notes.append(summary)
	check(worst_step < 0.25, "moves out gently, %.2f m in a frame" % worst_step)
	# Standing still with the trunk in between: the camera comes round it after a moment.
	await place(6.0, 20.0, PI)
	check(rig.get_distance() < 2.0, "a view set from outside starts in front of the trunk")
	if DevTools.has_arg("curve"):
		var file := FileAccess.open(DevTools.get_arg("curve"), FileAccess.WRITE)
		file.store_string("\n".join(curve))


## The wall pulls in at once and lets go gently.
func _test_wall_pass() -> void:
	await place(-4.0, 19.0, 0.0)
	rig.set_view(0.0, 0.1, 4.2)
	await _frames(5)
	var fastest_out: float = 0.0
	var before: float = rig.get_distance()
	for i: int in 180:
		rig._look(deg_to_rad(2.0), 0.0)
		await _frames(1)
		fastest_out = maxf(fastest_out, rig.get_distance() - before)
		before = rig.get_distance()
	check(fastest_out < 0.25, "moves out by at most %.2f m a frame" % fastest_out)
	rig.set_view(PI, 0.1, 4.2)
	check(rig.get_distance() < 1.0, "in front of the wall")
	check(rig.camera.global_position.z < 19.8 - CLEAR_BALL, "and not in it")


func _test_auto_follow() -> void:
	await place(-20.0, -4.0, PI / 2.0)
	rig.auto_turn_speed = _auto_turn
	# Run with the view 60 degrees to the side of the way.
	rig.set_view(PI / 2.0 + deg_to_rad(60.0), 0.2, 4.2)
	intent.move = Vector2(0.0, 1.0).rotated(deg_to_rad(60.0))
	var start: float = rig.yaw
	await seconds(rig.auto_delay - 0.1)
	check_near(rig.yaw, start, 0.0001, "nothing happens at first")
	var last: float = rig.yaw
	var fastest: float = 0.0
	for i: int in 120:
		await _frames(1)
		fastest = maxf(fastest, absf(angle_difference(last, rig.yaw)) / DT)
		last = rig.yaw
	check(absf(angle_difference(start, rig.yaw)) > deg_to_rad(10.0), "then the view drifts")
	check(rad_to_deg(fastest) <= _auto_turn + 0.5, "gently: %.0f deg/s" % rad_to_deg(fastest))
	# Any look input stops it at once.
	rig._look(0.001, 0.0)
	last = rig.yaw
	await _frames(30)
	check_near(rig.yaw, last, 0.0001, "looking around stops it")
	# Towards the camera: never.
	await place(0.0, -4.0, 0.0)
	rig.auto_turn_speed = _auto_turn
	intent.move = Vector2(0.05, -1.0)
	start = rig.yaw
	await seconds(4.0)
	check_near(rig.yaw, start, 0.0001, "no drift when running towards the camera")
	# Uphill the camera looks up a little, downhill down; looking around does not make it jump.
	await place(14.0, 2.0)
	forward()
	await seconds(4.0)
	var flat: float = deg_to_rad(12.0)
	rig.set_view(0.0, flat, 4.2)
	await place(14.0, 3.0)
	forward()
	await seconds(3.8)
	var tilt: float = -asin(rig.camera.global_basis.z.y * -1.0)
	check(rig._lean < -deg_to_rad(2.0), "leans with the slope: %.1f" % rad_to_deg(rig._lean))
	rig._look(0.0, 0.0)
	await _frames(1)
	check_near(-asin(-rig.camera.global_basis.z.y), tilt, 0.02, "no jump when the player takes over")


## Runs with sharp turns, hands off: the view must stay calm.
func _test_turn_rate() -> void:
	var worst: float = 0.0
	var worst_step: float = 0.0
	for turn: float in [45.0, 90.0, 120.0, 150.0, 180.0] as Array[float]:
		await place(-22.0, -4.0, PI / 2.0)
		rig.auto_turn_speed = _auto_turn
		forward()
		intent.sprint = true
		await seconds(2.0)
		intent.move = Vector2(0.0, 1.0).rotated(deg_to_rad(turn))
		var yaw: float = rig.yaw
		var step: float = 0.0
		for i: int in 180:
			await _frames(1)
			worst = maxf(worst, absf(angle_difference(yaw, rig.yaw)) / DT)
			worst_step = maxf(worst_step, absf(angle_difference(yaw, rig.yaw) / DT - step))
			step = angle_difference(yaw, rig.yaw) / DT
			yaw = rig.yaw
	check(rad_to_deg(worst) < 45.0, "peak turn rate %.0f deg/s" % rad_to_deg(worst))
	check(rad_to_deg(worst_step) < 25.0, "largest jump of the rate %.0f deg/s in a frame" % rad_to_deg(worst_step))
	_notes.append("hands-off peak turn rate %.0f deg/s, largest change per frame %.1f deg/s" % [
		rad_to_deg(worst), rad_to_deg(worst_step)
	])


func _test_scripted_view() -> void:
	await place(0.0, -4.0)
	rig.set_view(1.0, 0.3, 3.0)
	await _frames(1)
	var looks: Vector3 = -rig.camera.global_basis.z
	check_near(atan2(looks.x, looks.z), 1.0, 0.001, "set_view: yaw")
	check_near(-asin(looks.y), 0.3, 0.001, "set_view: pitch")
	# Not closer than 3 m here: a camera at less than 1.6 m rises above the line to the pivot.
	check_near(rig.camera.global_position.distance_to(rig.get_pivot()), 3.0, 0.001, "set_view: distance")
	rig.set_view(-1.0, 0.0, 5.0, false)
	await _frames(1)
	check(absf(angle_difference(rig.yaw, 1.0)) < 0.5, "a glide does not jump")
	await _frames(120)
	check_near(rig.yaw, -1.0, 0.01, "but arrives")
	# Hit feedback: moves the picture a little, dies away, and leaves the angles alone.
	rig.set_view(0.0, 0.2, 4.2)
	await _frames(1)
	var rest: Transform3D = rig.camera.global_transform
	rig.add_shake(1.0)
	var most: float = 0.0
	for i: int in 20:
		await _frames(1)
		most = maxf(most, rest.origin.distance_to(rig.camera.global_position))
	check_between(most, 0.01, 0.1, "metres of shake")
	await _frames(90)
	check(rest.is_equal_approx(rig.camera.global_transform), "the shake is over after 2 s")
