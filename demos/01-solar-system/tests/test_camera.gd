extends Node
## Tests the camera with synthetic input. Headless for the logic:
##   godot --headless --path . -- --run-script=res://tests/test_camera.gd
## With --out=<dir> it renders picture sequences instead (needs xvfb and --fixed-fps 60, see
## shots_core.gd): two focus flights and one free flight.

const EPSILON := 0.001
## Times out a flight that never ends.
const MAX_WAIT := 5.0
## Runs the logic tests faster than real time; the waits below count game time.
const TIME_SCALE := 3.0


## The worst values seen on a set of flights.
class PathStats:
	var sun_gap: float = INF  # radii of the Sun, from its centre
	var roll: float = 0.0
	var turn: float = 0.0  # degrees per second
	var turn_path: String = ""
	var touches: Dictionary[String, bool] = {}

	func _to_string() -> String:
		return "nearest to the Sun %.2f radii, fastest turn %.0f deg/s (%s), %d touches" % [
			sun_gap, turn, turn_path, touches.size(),
		]


var _checks: int = 0
var _failures: PackedStringArray = []
var _system: SolarSystem
var _rig: CameraRig
var _focus_signals: Array[CelestialBody] = []
var _mode_signals: Array[CameraRig.Mode] = []


func _ready() -> void:
	_system = DevTools.main().get_node("SolarSystem") as SolarSystem
	_rig = DevTools.main().get_node("CameraRig") as CameraRig
	Engine.time_scale = 1.0 if DevTools.has_arg("out") else TIME_SCALE
	(DevTools.main().get_node("HUD") as HUD).set_hud_visible(false)
	SimClock.set_date(2026, 12, 28)
	if not DevTools.get_arg("out").is_empty():
		await _take_pictures(DevTools.get_arg("out"))
		return
	_rig.focus_changed.connect(func(body: CelestialBody) -> void: _focus_signals.append(body))
	_rig.mode_changed.connect(func(mode: CameraRig.Mode) -> void: _mode_signals.append(mode))
	SimClock.paused = true
	_check(_rig.focus_body.id == "sun" and not _rig.is_transitioning(), "starts at the Sun")
	await DevTools.wait_frames(2)

	_check_instant()
	await _check_number_keys()
	await _check_tab()
	await _check_overview()
	await _check_signals()
	await _check_following()
	await _check_sunlit_view()
	await _check_drag_and_click()
	await _check_arrow_orbit()
	await _check_zoom()
	await _check_input_during_flight()
	await _check_interrupted_flight()
	await _check_paths()
	await _check_enter_flight()
	await _check_flying()
	await _check_look()
	await _check_pointer()
	await _check_fly_speed()
	await _check_collisions()
	await _check_foreign_keys()
	for failure: String in _failures:
		print("  failed: ", failure)
	DevTools.finish(_failures.is_empty(), "%d checks, %d failed" % [_checks, _failures.size()])


# --- Focus mode ---


func _check_instant() -> void:
	var saturn: CelestialBody = _system.get_body("saturn")
	_rig.focus_on(saturn, true)
	_check(not _rig.is_transitioning(), "instant focus has no transition")
	_check_centred("instant focus")
	_rig.focus_on_id("mars")
	_check(_rig.is_transitioning(), "focus_on starts a transition")
	_rig.set_orbit_view(90.0, 0.0, 3.0)
	_check(not _rig.is_transitioning(), "set_orbit_view ends the transition")
	var mars: CelestialBody = _system.get_body("mars")
	var expected: Vector3 = mars.global_position + Vector3.RIGHT * 3.0 * mars.radius
	_check(_rig.camera.global_position.distance_to(expected) < EPSILON, "set_orbit_view position")
	_rig.focus_on_id("nonsense")
	_check(_rig.focus_body == mars, "an unknown id changes nothing")


func _check_number_keys() -> void:
	for body: CelestialBody in _system.bodies:
		await _tap((KEY_0 + body.hotkey) as Key)
		_check(_rig.focus_body == body, "key %d focuses %s" % [body.hotkey, body.id])
		await _arrive()
		_check_centred("arrival at " + body.id)
		var distance: float = _distance_in_radii()
		var limit: float = 7.0 if body.kind == "star" or body.id == "saturn" else 5.0
		_check(distance > 3.4 and distance < limit, "%s seen from %.1f radii" % [body.id, distance])
		if body.kind != "star":
			var to_sun: Vector3 = -body.global_position
			var to_camera: Vector3 = _rig.camera.global_position - body.global_position
			var angle: float = rad_to_deg(to_sun.angle_to(to_camera))
			_check(angle < 75.0, "%s is lit (%.0f deg from the Sun)" % [body.id, angle])
		_check(absf(_rig.camera.global_basis.x.y) < EPSILON, "no roll at " + body.id)


func _check_tab() -> void:
	_rig.focus_on_id("earth", true)
	await _tap(KEY_TAB)
	_check(_rig.focus_body.id == "mars", "Tab goes to the next body")
	await _tap(KEY_TAB, true)
	await _tap(KEY_TAB, true)
	_check(_rig.focus_body.id == "venus", "Shift+Tab goes back")
	_rig.focus_on_id("moon", true)
	await _tap(KEY_TAB)
	_check(_rig.focus_body.id == "sun", "Tab wraps around")
	await _tap(KEY_TAB, true)
	_check(_rig.focus_body.id == "moon", "Shift+Tab wraps around")


func _check_overview() -> void:
	await _tap(KEY_V)
	_check(_rig.focus_body.id == "sun", "V focuses the Sun")
	await _arrive()
	_check_centred("overview")
	var view := Rect2(Vector2.ZERO, get_viewport().get_visible_rect().size)
	for id: String in ["mercury", "venus", "earth", "mars", "jupiter"]:
		var point: Vector3 = _system.get_body(id).global_position
		_check(
			view.has_point(_rig.camera.unproject_position(point)), "%s is in the overview" % id
		)


func _check_signals() -> void:
	_rig.focus_on_id("earth", true)
	await _settle()
	_focus_signals.clear()
	_mode_signals.clear()
	await _tap(KEY_3)
	_check(_focus_signals.is_empty(), "no signal when the focus stays")
	await _tap(KEY_4)
	await _arrive()
	_check(_focus_signals == [_system.get_body("mars")], "one focus signal per change")
	_check(_mode_signals.is_empty(), "no mode signal between bodies")
	_focus_signals.clear()
	await _tap(KEY_F)
	await _wait(0.2)
	_check(_mode_signals == [CameraRig.Mode.FLY], "one mode signal into flight")
	_check(_focus_signals == [null] and _rig.focus_body == null, "one null focus signal")
	_rig.enter_fly_mode()
	_check(_mode_signals.size() == 1, "entering flight twice is silent")
	await _tap(KEY_F)
	await _arrive()
	_check(_mode_signals == [CameraRig.Mode.FLY, CameraRig.Mode.FOCUS], "one mode signal back")
	_check(_focus_signals.size() == 2 and _rig.focus_body.id == "mars", "F returns to Mars")


## The body has to stay in the centre at high time speeds, also right after a flight.
func _check_following() -> void:
	SimClock.set_speed_index(SimClock.SPEED_STEPS.find(100.0))
	SimClock.paused = false
	for id: String in ["mercury", "earth", "moon"]:
		await _tap((KEY_0 + _system.get_body(id).hotkey) as Key)
		await _arrive()
		var distance: float = _distance_in_radii()
		var worst: float = 0.0
		var start: Vector3 = _rig.focus_body.global_position
		for i: int in 40:
			await _frame()
			worst = maxf(worst, _off_centre())
		_check(_rig.focus_body.global_position.distance_to(start) > 0.01, id + " moved")
		_check(worst < 0.1, "%s stays centred at 100 days/s (%.3f deg off)" % [id, worst])
		_check_near(_distance_in_radii(), distance, 0.01, "distance to %s stays" % id)
	SimClock.paused = true


## The followed planet keeps the lighting the player framed while it moves along its orbit.
func _check_sunlit_view() -> void:
	SimClock.set_speed_index(SimClock.default_speed_index)
	SimClock.paused = true
	for id: String in ["mercury", "moon"]:
		_rig.focus_on_id(id, true)
		await _frame()
		var framed: float = _sun_angle()
		var start: Vector3 = _rig.focus_body.global_position
		SimClock.paused = false
		await _wait(88.0 / 3.0 / SimClock.get_days_per_second())
		SimClock.paused = true
		await _frame()
		var way: float = rad_to_deg(start.angle_to(_rig.focus_body.global_position))
		_check(way > (80.0 if id == "mercury" else 20.0), "%s moved on (%.0f deg)" % [id, way])
		_check_near(_sun_angle(), framed, 6.0, id + " keeps its lighting")
		_check_centred(id + " with a turning view")

	# A drag turns the view by the same angle as with the clock stopped, on top of the slow turn.
	_rig.focus_on_id("mercury", true)
	await _frame()
	var before: float = _yaw_from_sun()
	await _drag(_centre(), Vector2(100.0, 0.0))
	await _settle()
	var stopped: float = angle_difference(before, _yaw_from_sun())
	SimClock.paused = false
	before = _yaw_from_sun()
	await _drag(_centre(), Vector2(100.0, 0.0))
	await _settle()
	SimClock.paused = true
	var running: float = angle_difference(before, _yaw_from_sun())
	_check(stopped < deg_to_rad(-15.0), "the drag turned the view")
	_check_near(rad_to_deg(running), rad_to_deg(stopped), 1.0, "a drag with a turning view")

	# A date jump cuts to the same lighting at once and leaves nothing to pan afterwards.
	_rig.focus_on_id("mars", true)
	await _frame()
	var lighting: float = _sun_angle()
	SimClock.set_date(2027, 10, 1)
	await _frame()
	_check_near(_sun_angle(), lighting, 4.0, "a date jump keeps the lighting")
	var view: Basis = _rig.camera.global_basis
	await _wait(0.5)
	_check(_rig.camera.global_basis.is_equal_approx(view), "no pan after a date jump")
	_rig.focus_on_id("jupiter")
	await _wait(0.4)
	view = _rig.camera.global_basis
	SimClock.set_date(2031, 3, 1)
	await get_tree().process_frame
	var swerve: float = rad_to_deg(view.z.angle_to(_rig.camera.global_basis.z))
	_check(swerve < 60.0, "a date jump during a flight does not whip the view (%.0f deg)" % swerve)
	await _arrive()
	_check_centred("a flight across a date jump")

	# At 1 year/s Mercury goes round four times a second; the camera must not try to keep up.
	_rig.focus_on_id("mercury", true)
	SimClock.set_speed_index(SimClock.SPEED_STEPS.size() - 1)
	SimClock.paused = false
	var fastest: float = 0.0
	for i: int in 60:
		var yaw: float = _rig._yaw
		await get_tree().process_frame
		fastest = maxf(fastest, absf(_rig._yaw - yaw) / get_process_delta_time())
	_check(
		rad_to_deg(fastest) < _rig.max_sunlit_turn + 0.01,
		"the turn is capped (%.1f deg/s)" % rad_to_deg(fastest)
	)
	_check(rad_to_deg(fastest) > _rig.max_sunlit_turn * 0.9, "the cap is reached at 1 year/s")

	SimClock.set_speed_index(SimClock.default_speed_index)
	_rig.keep_sunlit_view = false
	_rig.focus_on_id("mercury", true)
	view = _rig.camera.global_basis
	await _wait(1.0)
	_check(_rig.camera.global_basis.is_equal_approx(view), "keep_sunlit_view = false holds still")
	_rig.keep_sunlit_view = true
	_rig.show_overview(true)
	view = _rig.camera.global_basis
	await _wait(1.0)
	_check(_rig.camera.global_basis.is_equal_approx(view), "the overview does not turn")
	SimClock.paused = true
	SimClock.set_date(2026, 12, 28)
	await _frame()


func _check_drag_and_click() -> void:
	_rig.focus_on_id("earth", true)
	_rig.set_orbit_view(0.0, 10.0, 5.0)
	await _frame()
	var centre: Vector2 = _centre()
	await _drag(centre, Vector2(100.0, 40.0))
	await _settle()
	_check(_view_angles().distance_to(Vector2(0.0, 10.0)) > 10.0, "a drag orbits")
	_check(_view_angles().x < -10.0, "dragging right turns the globe right")
	_check(_view_angles().y > 15.0, "dragging down looks from higher up")
	_check_centred("after a drag")
	for i: int in 6:
		await _drag(centre, Vector2(0.0, 300.0))
	await _settle()
	_check(_view_angles().y > 80.0 and _view_angles().y < 86.0, "the pitch stops before the pole")

	_rig.set_orbit_view(0.0, 10.0, 5.0)
	await _frame()
	await _drag(centre, Vector2(3.0, 2.0))
	await _settle()
	_check(_view_angles().distance_to(Vector2(0.0, 10.0)) < 0.01, "a wobbly click does not orbit")
	_check(_rig.focus_body.id == "earth" and not _rig.is_transitioning(), "click on the focus")

	await _drag(Vector2(30.0, 30.0), Vector2.ZERO)
	_check(_rig.focus_body.id == "earth", "a click on empty space does nothing")
	# From the overview a click on a distant planet goes there.
	_rig.show_overview(true)
	await _frame()
	var jupiter: Vector3 = _system.get_body("jupiter").global_position
	await _drag(_rig.camera.unproject_position(jupiter), Vector2.ZERO)
	_check(_rig.focus_body.id == "jupiter", "a click on Jupiter focuses it")
	await _arrive()
	_check_centred("after a click")

	# A drag whose release was swallowed by something else must not stick to the pointer.
	_rig.set_orbit_view(0.0, 10.0, 5.0)
	_send_button(MOUSE_BUTTON_LEFT, true, centre)
	_send_motion(centre, Vector2(20.0, 0.0), 0)
	_send_motion(centre, Vector2(200.0, 0.0), 0)
	await _settle()
	_check(_view_angles().distance_to(Vector2(0.0, 10.0)) < 0.01, "a lost release ends the drag")
	_send_button(MOUSE_BUTTON_LEFT, false, centre)
	await _frame()


func _check_arrow_orbit() -> void:
	_rig.focus_on_id("earth", true)
	_rig.set_orbit_view(0.0, 0.0, 5.0)
	await _hold([KEY_RIGHT], 0.5)
	await _settle()
	_check_near(_view_angles().x, 30.0, 8.0, "right arrow orbits at a steady rate")
	await _hold([KEY_UP], 0.5)
	await _settle()
	_check_near(_view_angles().y, 30.0, 8.0, "up arrow orbits up")
	_check(_rig.mode == CameraRig.Mode.FOCUS, "arrows keep the focus mode")


func _check_zoom() -> void:
	var zooms: Dictionary[String, Callable] = {
		"wheel": func(direction: float) -> void: _wheel(direction),
		"pan": func(direction: float) -> void: _pan(direction * 30.0),
		"pinch": func(direction: float) -> void: _pinch(exp(-direction * 0.1)),
	}
	for input: String in zooms:
		_rig.focus_on_id("earth", true)
		_rig.set_orbit_view(0.0, 10.0, 10.0)
		zooms[input].call(-1.0)
		await _settle()
		var closer: float = _distance_in_radii()
		# Tight enough to notice if Godot stops delivering gestures twice (GESTURE_DELIVERIES).
		_check(closer < 9.2 and closer > 8.5, "%s zooms in gently (%.2f)" % [input, closer])
		zooms[input].call(1.0)
		await _settle()
		_check_near(_distance_in_radii(), 10.0, 0.25, input + " zooms back out")
		for i: int in 80:
			zooms[input].call(-1.0)
			if i % 4 == 0:
				await _wait(0.1)
		await _settle()
		_check_near(_distance_in_radii(), 1.2, 0.01, input + " stops above the surface")
		for i: int in 160:
			zooms[input].call(1.0)
			if i % 4 == 0:
				await _wait(0.1)
		await _settle()
		_check_near(
			_distance_in_radii() * _rig.focus_body.radius, CameraRig.MAX_ORBIT_DISTANCE, 1.0,
			input + " stops at the largest distance"
		)

	_rig.set_orbit_view(0.0, 10.0, 10.0)
	_pan(100000.0)
	await _frame()
	_check(_distance_in_radii() < 11.8, "a huge pan does not teleport")
	await _settle()
	_check(_distance_in_radii() < 11.8, "a huge pan is one small step")
	_rig.set_orbit_view(0.0, 10.0, 10.0)
	for i: int in 50:
		_pan(100000.0)
	await _settle()
	_check(_distance_in_radii() < 31.0, "a burst of huge pans stays within a factor of 3")

	_rig.focus_on_id("saturn", true)
	for i: int in 80:
		_wheel(-1.0)
		if i % 4 == 0:
			await _wait(0.1)
	await _settle()
	_check(_distance_in_radii() > 2.34, "the camera stays outside Saturn's rings")


func _check_input_during_flight() -> void:
	_rig.focus_on_id("earth", true)
	_rig.focus_on_id("jupiter")
	await _wait(0.3)
	var distance: float = CameraRig.PLANET_DISTANCE
	_wheel(1.0)
	_wheel(1.0)
	await _drag(_centre(), Vector2(0.0, 120.0))
	_check(_rig.is_transitioning(), "input does not break off the flight")
	await _arrive()
	await _settle()
	_check(_distance_in_radii() > distance * 1.15, "a zoom during the flight counts")
	_check(_view_angles().y > CameraRig.ARRIVAL_PITCH + 10.0, "a drag during the flight counts")
	_check_centred("after input during the flight")


## Tab, Tab, Tab: the camera has to keep moving smoothly from wherever it is.
func _check_interrupted_flight() -> void:
	_rig.focus_on_id("mercury", true)
	await _settle()
	_rig.focus_on_id("neptune")
	await _wait(0.6)
	var before: Vector3 = _rig.camera.global_position
	await _frame()
	var speed: float = _rig.camera.global_position.distance_to(before) / get_process_delta_time()
	before = _rig.camera.global_position
	_rig.focus_on_id("uranus")
	_check(_rig.camera.global_position == before, "a new target does not move the camera")
	await _frame()
	var next: float = _rig.camera.global_position.distance_to(before) / get_process_delta_time()
	# Generous, because the speed changes within the few long frames of a slow machine.
	_check_near(next / speed, 1.0, 0.5, "speed carries over to the next flight")
	await _arrive()
	_check_centred("after an interrupted flight")


## Flies between all pairs of bodies on two dates, with the clock stopped and running fast.
func _check_paths() -> void:
	for days_per_second: float in [0.0, 5.0, 100.0]:
		var worst := PathStats.new()
		for year: int in [2026, 2031]:
			for from: CelestialBody in _system.bodies:
				for to: CelestialBody in _system.bodies:
					# At 100 days/s the Moon circles Earth four times a second. Nothing that starts
					# at one of them and looks at the other can be calm.
					var dizzy: bool = days_per_second > 5.0 and (
						from.parent_body == to or to.parent_body == from
					) and from.kind != "star" and to.kind != "star"
					if from != to and not dizzy:
						SimClock.set_date(year, 5, 17)
						_fly_path(from, to, days_per_second, worst)
		var speed: String = " at %.0f days/s" % days_per_second
		print("paths%s: %s" % [speed, worst])
		_check(worst.touches.is_empty(), "scraped a body%s: %s" % [speed, worst.touches])
		_check(worst.roll < EPSILON, "the horizon stays level" + speed)
		_check(worst.sun_gap > 1.3, "flights keep away from the Sun" + speed)
		# At 100 days/s the view has to turn quickly, because the planets do.
		_check(worst.turn < (360.0 if days_per_second < 100.0 else 720.0), "calm turns" + speed)
	_rig.show_overview(true)
	SimClock.set_date(2026, 12, 28)
	await _frame()


## Drives one flight by hand with a fixed step: exact, and much faster than real time.
func _fly_path(
	from: CelestialBody, to: CelestialBody, days_per_second: float, worst: PathStats
) -> void:
	const STEP := 1.0 / 60.0
	var sun: CelestialBody = _system.get_body("sun")
	_rig.focus_on(from, true)
	_rig.focus_on(to)
	var flight: CameraTransition = _rig._transition
	var before: Transform3D = _rig.camera.global_transform
	while not flight.finished:
		SimClock.sim_days += days_per_second * STEP
		_system.refresh()
		var pose: Transform3D = flight.advance(STEP, _rig._orbit_position(), to)
		worst.sun_gap = minf(
			worst.sun_gap, pose.origin.distance_to(sun.global_position) / sun.radius
		)
		for body: CelestialBody in _system.bodies:
			var limit: float = BodyCollider.safe_radius(body) * 1.001
			if pose.origin.distance_to(body.global_position) < limit:
				worst.touches["%s-%s at %s" % [from.id, to.id, body.id]] = true
		worst.roll = maxf(worst.roll, absf(pose.basis.x.y))
		var turn: float = rad_to_deg(before.basis.z.angle_to(pose.basis.z)) / STEP
		if turn > worst.turn:
			worst.turn = turn
			worst.turn_path = "%s-%s" % [from.id, to.id]
		before = pose


# --- Free flight ---


func _check_enter_flight() -> void:
	for key: Key in [KEY_F, KEY_W, KEY_A, KEY_S, KEY_D, KEY_E, KEY_Q] as Array[Key]:
		_rig.focus_on_id("earth", true)
		_rig.set_orbit_view(200.0, 25.0, 6.0)
		await _frame()
		var before: Transform3D = _rig.camera.global_transform
		_send_key(key, true)
		Input.flush_buffered_events()
		_check(_rig.mode == CameraRig.Mode.FLY, OS.get_keycode_string(key) + " starts flight")
		await _frame()
		var after: Transform3D = _rig.camera.global_transform
		_check(before.origin.distance_to(after.origin) < 0.5, "no jump into flight")
		_check(before.basis.z.angle_to(after.basis.z) < 0.01, "no turn into flight")
		_check(_rig.pointer_captured, "flight captures the pointer")
		_send_key(key, false)
		await _frame()
	await _tap(KEY_F)
	_check(_rig.focus_body != null and _rig.focus_body.id == "earth", "F returns to Earth")
	_check(_rig.is_transitioning() and not _rig.pointer_captured, "F returns smoothly")
	await _arrive()
	_check_centred("back from flight")
	await _tap(KEY_F)
	await _tap(KEY_7)
	_check(_rig.mode == CameraRig.Mode.FOCUS and _rig.focus_body.id == "uranus", "7 ends flight")
	await _arrive()


func _check_flying() -> void:
	var start := Vector3(0.0, 300.0, 300.0)
	var moves: Dictionary[Key, Vector3] = {
		KEY_W: Vector3(0.0, 0.0, -1.0), KEY_S: Vector3(0.0, 0.0, 1.0),
		KEY_A: Vector3(-1.0, 0.0, 0.0), KEY_D: Vector3(1.0, 0.0, 0.0),
		KEY_E: Vector3(0.0, 1.0, 0.0), KEY_Q: Vector3(0.0, -1.0, 0.0),
	}
	_rig.fly_speed = 20.0
	for key: Key in moves:
		_rig.set_fly_pose(start, start + Vector3.FORWARD)
		await _hold([key], 0.6)
		await _wait(1.5)
		var way: Vector3 = _rig.camera.global_position - start
		_check(way.length() > 6.0 and way.length() < 18.0, "%s moves" % OS.get_keycode_string(key))
		_check(way.angle_to(moves[key]) < 0.02, OS.get_keycode_string(key) + " direction")
		_check(_rig._velocity.length() < 0.05, "the camera comes to rest")

	_rig.set_fly_pose(start, start + Vector3.FORWARD)
	_send_key(KEY_W, true)
	await _wait(0.03)
	var early: float = _rig._velocity.length()
	await _wait(1.5)
	var cruise: float = _rig._velocity.length()
	_send_key(KEY_SHIFT, true)
	await _wait(1.5)
	var boosted: float = _rig._velocity.length()
	_send_key(KEY_SHIFT, false)
	_send_key(KEY_W, false)
	await _wait(1.0)
	_check(early < cruise * 0.6, "no instant start")
	_check_near(cruise, 20.0, 0.2, "cruise speed")
	_check_near(boosted, 100.0, 1.0, "boost speed")

	_rig.set_fly_pose(Vector3(990.0, 0.0, 0.0), Vector3(2000.0, 0.0, 0.0))
	_rig.fly_speed = 500.0
	await _hold([KEY_W], 1.0)
	_check(_rig.camera.global_position.length() < 1000.1, "nobody gets lost in the void")
	_rig.fly_speed = 20.0


func _check_look() -> void:
	_rig.set_fly_pose(Vector3(0.0, 300.0, 300.0), Vector3(0.0, 300.0, 0.0))
	_rig.enter_fly_mode()
	_rig._capture_pointer(true)
	_send_motion(_centre(), Vector2(100.0, 0.0), 0)
	await _settle()
	var forward: Vector3 = -_rig.camera.global_basis.z
	_check(forward.x > 0.1 and absf(forward.y) < EPSILON, "mouse right looks right")
	_send_motion(_centre(), Vector2(0.0, -100.0), 0)
	await _settle()
	_check(-_rig.camera.global_basis.z.y > 0.1, "mouse up looks up")
	for i: int in 30:
		# One per frame: Godot merges all motion within a frame into a single event.
		_send_motion(_centre(), Vector2(0.0, -100.0), 0)
		await get_tree().process_frame
	await _settle()
	var pitch: float = rad_to_deg(asin(-_rig.camera.global_basis.z.y))
	_check_near(pitch, 89.0, 0.1, "looking up stops before the zenith")
	_check(absf(_rig.camera.global_basis.x.y) < EPSILON, "no roll in flight")
	_rig.set_fly_pose(Vector3(0.0, 300.0, 300.0), Vector3(0.0, 300.0, 0.0))
	await _hold([KEY_RIGHT], 0.5)
	await _settle()
	_check(-_rig.camera.global_basis.z.x > 0.3, "right arrow looks right")
	await _hold([KEY_DOWN], 0.5)
	await _settle()
	_check(-_rig.camera.global_basis.z.y < -0.3, "down arrow looks down")


func _check_pointer() -> void:
	_rig._capture_pointer(true)
	if DisplayServer.get_name() != "headless":
		_check(Input.mouse_mode == Input.MOUSE_MODE_CAPTURED, "the real pointer is captured")
	await _tap(KEY_ESCAPE)
	_check(not _rig.pointer_captured, "Esc releases the pointer")
	_check(Input.mouse_mode == Input.MOUSE_MODE_VISIBLE, "the real pointer is free")
	_check(_rig.mode == CameraRig.Mode.FLY, "Esc stays in flight")
	var before: Basis = _rig.camera.global_basis
	_send_motion(_centre(), Vector2(100.0, 0.0), 0)
	await _settle()
	_check(_rig.camera.global_basis.is_equal_approx(before), "a free pointer does not steer")

	_rig.set_fly_pose(Vector3(0.0, 400.0, 0.0), Vector3(0.0, 800.0, 100.0))
	await _frame()
	await _drag(_centre(), Vector2.ZERO)
	_check(_rig.pointer_captured, "a click on empty space captures again")
	_rig.notification(NOTIFICATION_WM_WINDOW_FOCUS_OUT)
	_check(not _rig.pointer_captured, "losing the window releases the pointer")

	var neptune: CelestialBody = _system.get_body("neptune")
	_rig.set_fly_pose(neptune.global_position + Vector3(0.0, 40.0, 40.0), neptune.global_position)
	await _frame()
	await _drag(_centre(), Vector2.ZERO)
	_check(_rig.focus_body == neptune, "a click on a body ends flight and focuses it")
	await _arrive()

	# Looking around with the button held down is not a click.
	_rig.set_fly_pose(neptune.global_position + Vector3(0.0, 40.0, 40.0), neptune.global_position)
	_rig._capture_pointer(true)
	await _drag(_centre(), Vector2(10.0, 0.0))
	_check(_rig.mode == CameraRig.Mode.FLY, "a held button while looking is not a click")


func _check_fly_speed() -> void:
	_rig.set_fly_pose(Vector3(0.0, 300.0, 300.0), Vector3.ZERO)
	_rig.fly_speed = 20.0
	_wheel(-1.0)
	await _frame()
	_check(_rig.fly_speed > 21.0 and _rig.fly_speed < 26.0, "wheel up flies faster")
	_wheel(1.0)
	_pan(-20.0)
	await _frame()
	_check(_rig.fly_speed > 20.5 and _rig.fly_speed < 26.0, "scrolling up flies faster")
	_pinch(1.1)
	await _frame()
	_check(_rig.fly_speed > 22.0, "pinching out flies faster")
	for i: int in 100:
		_wheel(-1.0)
	await _frame()
	_check_near(_rig.fly_speed, 500.0, 0.01, "largest fly speed")
	for i: int in 100:
		_wheel(1.0)
	await _frame()
	_check_near(_rig.fly_speed, 0.5, 0.0001, "smallest fly speed")
	_rig.fly_speed = 20.0


func _check_collisions() -> void:
	# Straight into every body at the highest speed there is.
	_rig.fly_speed = 500.0
	for body: CelestialBody in _system.bodies:
		var side: Vector3 = Vector3(0.2, 1.0, 0.1).normalized()
		_rig.set_fly_pose(
			body.global_position + side * body.radius * 6.0, body.global_position
		)
		_send_key(KEY_W, true)
		_send_key(KEY_SHIFT, true)
		var nearest: float = INF
		for i: int in 60:
			await _frame()
			nearest = minf(nearest, _rig.camera.global_position.distance_to(body.global_position))
		_send_key(KEY_W, false)
		_send_key(KEY_SHIFT, false)
		await _frame()
		var limit: float = BodyCollider.safe_radius(body)
		_check(nearest > limit * 0.998, "%s keeps the camera out (%.3f)" % [body.id, nearest])
		_check(nearest < body.radius * 5.0, "the camera did approach " + body.id)

	# One step across a whole planet, as a slow frame would produce.
	var jupiter: CelestialBody = _system.get_body("jupiter")
	var collider := BodyCollider.new(_system.bodies)
	var from: Vector3 = jupiter.global_position + Vector3.UP * 20.0
	var stopped: Vector3 = collider.move(from, jupiter.global_position + Vector3.DOWN * 20.0)
	_check(stopped.y > 0.0, "a long step does not tunnel through a planet")

	# A planet that comes along pushes a resting camera out of its way.
	SimClock.set_speed_index(SimClock.SPEED_STEPS.find(30.0))
	SimClock.paused = false
	var earth: CelestialBody = _system.get_body("earth")
	var today: float = SimClock.sim_days
	var ahead: Vector3 = earth.parent_body.position + earth.orbit.point_at(
		earth.orbit.eccentric_anomaly_at(today + 20.0)
	)
	_rig.set_fly_pose(ahead, Vector3.ZERO)
	var deepest: float = INF
	var met: bool = false
	for i: int in 2000:
		await _frame()
		var distance: float = _rig.camera.global_position.distance_to(earth.global_position)
		deepest = minf(deepest, distance)
		met = met or distance < BodyCollider.safe_radius(earth) * 1.01
		if SimClock.sim_days > today + 45.0:
			break
	SimClock.paused = true
	_check(met, "Earth met the camera")
	_check(deepest > BodyCollider.safe_radius(earth) * 0.998, "Earth pushed the camera away")
	_rig.fly_speed = 20.0


## Keys of main.gd and hud.gd must pass through.
func _check_foreign_keys() -> void:
	_rig.focus_on_id("earth", true)
	var pose: Transform3D = _rig.camera.global_transform
	for key: Key in [KEY_H, KEY_L, KEY_U, KEY_ESCAPE] as Array[Key]:
		await _tap(key)
	_check(_rig.camera.global_transform.is_equal_approx(pose), "HUD keys leave the camera alone")
	var paused: bool = SimClock.paused
	await _tap(KEY_SPACE)
	_check(SimClock.paused != paused, "Space still reaches main.gd")
	SimClock.paused = true
	var shortcut := InputEventKey.new()
	shortcut.keycode = KEY_W
	shortcut.physical_keycode = KEY_W
	shortcut.ctrl_pressed = true
	shortcut.meta_pressed = true
	shortcut.pressed = true
	Input.parse_input_event(shortcut)
	await _frame()
	_check(_rig.mode == CameraRig.Mode.FOCUS, "Cmd+W does not start flight")
	shortcut = shortcut.duplicate()
	shortcut.pressed = false
	Input.parse_input_event(shortcut)
	await _frame()


# --- Pictures ---


func _take_pictures(out: String) -> void:
	SimClock.set_speed_index(4)
	SimClock.paused = false
	var routes: Array[Array] = [["earth", "saturn"], ["mercury", "jupiter"], ["earth", "moon"]]
	var ok: bool = true
	for route: Array in routes:
		_rig.focus_on_id(route[0], true)
		await _frame()
		_rig.focus_on_id(route[1])
		var frame: int = 0
		while frame <= 100:
			if frame % 9 == 0:
				var file: String = "%s_%s_%03d.png" % [route[0], route[1], frame]
				ok = await DevTools.capture(out.path_join(file)) and ok
				print(file, " ", _rig.camera.global_position, " off centre ", _off_centre())
			await get_tree().process_frame
			frame += 1
	_rig.focus_on_id("earth", true)
	await _frame()
	_send_key(KEY_W, true)
	_send_key(KEY_E, true)
	for frame: int in 91:
		if frame % 9 == 0:
			ok = await DevTools.capture(out.path_join("fly_%03d.png" % frame)) and ok
			print("fly ", frame, " ", _rig.camera.global_position)
		if frame > 45:
			_send_motion(_centre(), Vector2(6.0, 0.0), 0)
		await get_tree().process_frame
	_send_key(KEY_W, false)
	_send_key(KEY_E, false)
	DevTools.finish(ok, "pictures written to " + out)


# --- Helpers ---


func _check(ok: bool, what: String) -> void:
	_checks += 1
	if not ok:
		_failures.append(what)


func _check_near(value: float, expected: float, tolerance: float, what: String) -> void:
	_check(absf(value - expected) <= tolerance, "%s: %f, expected %f" % [what, value, expected])


func _check_centred(what: String) -> void:
	_check(_off_centre() < 0.1, "%s: the body is centred (%.3f deg off)" % [what, _off_centre()])


## Angle in degrees between the view axis and the focused body.
func _off_centre() -> float:
	var to_body: Vector3 = _rig.focus_body.global_position - _rig.camera.global_position
	return rad_to_deg((-_rig.camera.global_basis.z).angle_to(to_body))


func _distance_in_radii() -> float:
	var body: CelestialBody = _rig.focus_body
	return _rig.camera.global_position.distance_to(body.global_position) / body.radius


## Orbit yaw and pitch in degrees, measured from the real camera position.
func _view_angles() -> Vector2:
	var d: Vector3 = _rig.camera.global_position - _rig.focus_body.global_position
	return Vector2(rad_to_deg(atan2(d.x, d.z)), rad_to_deg(asin(d.normalized().y)))


## Angle in degrees between the camera and the Sun, seen from the followed body: 0 = fully lit.
func _sun_angle() -> float:
	var centre: Vector3 = _rig.focus_body.global_position
	return rad_to_deg((_rig.camera.global_position - centre).angle_to(-centre))


## The same around the vertical axis only, in radians and with a sign.
func _yaw_from_sun() -> float:
	var to_sun: Vector3 = -_rig.focus_body.global_position
	return angle_difference(atan2(to_sun.x, to_sun.z), deg_to_rad(_view_angles().x))


func _centre() -> Vector2:
	return get_viewport().get_visible_rect().size / 2.0


## One frame, observed after everything has moved.
func _frame() -> void:
	await get_tree().process_frame
	await get_tree().process_frame


## Waits in game time, which works at any frame rate.
func _wait(seconds: float) -> void:
	var waited: float = 0.0
	while waited < seconds:
		await get_tree().process_frame
		waited += get_process_delta_time()


## Until smoothing has nothing left to do.
func _settle() -> void:
	await _wait(1.2)


func _arrive() -> void:
	var waited: float = 0.0
	while _rig.is_transitioning() and waited < MAX_WAIT:
		await get_tree().process_frame
		waited += get_process_delta_time()
	_check(not _rig.is_transitioning(), "the flight ends")
	await get_tree().process_frame


func _send_key(key: Key, pressed: bool, shift := false) -> void:
	var event := InputEventKey.new()
	event.keycode = key
	event.physical_keycode = key
	event.pressed = pressed
	event.shift_pressed = shift
	Input.parse_input_event(event)


func _tap(key: Key, shift := false) -> void:
	_send_key(key, true, shift)
	_send_key(key, false, shift)
	await _frame()


func _hold(keys: Array[Key], seconds: float) -> void:
	for key: Key in keys:
		_send_key(key, true)
	await _wait(seconds)
	for key: Key in keys:
		_send_key(key, false)
	await _frame()


## `parse_input_event` takes window coordinates, the game sees canvas coordinates.
func _to_window(canvas_position: Vector2) -> Vector2:
	return get_viewport().get_screen_transform() * canvas_position


func _send_button(index: MouseButton, pressed: bool, at: Vector2) -> void:
	var event := InputEventMouseButton.new()
	event.button_index = index
	event.pressed = pressed
	event.position = _to_window(at)
	event.global_position = event.position
	if pressed and index == MOUSE_BUTTON_LEFT:
		event.button_mask = MOUSE_BUTTON_MASK_LEFT
	Input.parse_input_event(event)


func _send_motion(at: Vector2, relative: Vector2, mask: int) -> void:
	var event := InputEventMouseMotion.new()
	event.position = _to_window(at)
	event.global_position = event.position
	event.relative = get_viewport().get_screen_transform().basis_xform(relative)
	event.screen_relative = relative
	event.button_mask = mask
	Input.parse_input_event(event)


## Press, move in small steps, release. Without movement it is a click.
func _drag(from: Vector2, movement: Vector2) -> void:
	_send_button(MOUSE_BUTTON_LEFT, true, from)
	await _frame()
	var steps: int = ceili(movement.length() / 10.0)
	for i: int in steps:
		var at: Vector2 = from + movement * float(i + 1) / steps
		_send_motion(at, movement / steps, MOUSE_BUTTON_MASK_LEFT)
		await get_tree().process_frame
	_send_button(MOUSE_BUTTON_LEFT, false, from + movement)
	await _frame()


## Positive directions scroll down.
func _wheel(direction: float) -> void:
	var index: MouseButton = MOUSE_BUTTON_WHEEL_UP if direction < 0.0 else MOUSE_BUTTON_WHEEL_DOWN
	_send_button(index, true, _centre())
	_send_button(index, false, _centre())


func _pan(delta_y: float) -> void:
	var event := InputEventPanGesture.new()
	event.position = _to_window(_centre())
	event.delta = Vector2(0.0, delta_y)
	Input.parse_input_event(event)


func _pinch(factor: float) -> void:
	var event := InputEventMagnifyGesture.new()
	event.position = _to_window(_centre())
	event.factor = factor
	Input.parse_input_event(event)
