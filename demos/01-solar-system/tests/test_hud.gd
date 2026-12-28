extends Node
## Tests the HUD: panel contents, clock, keys, clicks, input hygiene and label placement. Run it
## through tools/run_checks.sh, or directly:
##   godot --headless --path . -- --run-script=res://tests/test_hud.gd
## With a real renderer (xvfb) and `--out=<dir>` it also takes pictures of every state.
## `--shots-only` skips the tests, for pictures at other window sizes.

const DATE: Array[int] = [2026, 12, 28]
const WAIT_LIMIT_MS := 20000


## Sits between the HUD and the camera in the tree and records what the HUD lets through.
class Spy:
	extends Node

	var events: Array[InputEvent] = []

	func _unhandled_input(event: InputEvent) -> void:
		events.append(event)

	func count(predicate: Callable) -> int:
		return events.filter(predicate).size()


var _checks: int = 0
var _failures: PackedStringArray = []
var _system: SolarSystem
var _rig: CameraRig
var _hud: HUD
var _spy: Spy


func _ready() -> void:
	var main: Node = DevTools.main()
	_system = main.get_node("SolarSystem") as SolarSystem
	_rig = main.get_node("CameraRig") as CameraRig
	_hud = main.get_node("HUD") as HUD
	_spy = Spy.new()
	main.add_child(_spy)
	main.move_child(_spy, _hud.get_index())
	SimClock.paused = true
	SimClock.set_date(DATE[0], DATE[1], DATE[2])
	if not DevTools.has_arg("shots-only"):
		await _check_intro()
		await _check_info_panel()
		await _check_clock()
		await _check_keys()
		await _check_chips()
		await _check_label_clicks()
		await _check_input_passes_through()
		await _check_label_visibility()
		await _check_label_overlaps()
		await _check_free_flight()
		_measure_cost()
	if DevTools.has_arg("out"):
		await _take_pictures(DevTools.get_arg("out"))
	for failure: String in _failures:
		print("  failed: ", failure)
	DevTools.finish(_failures.is_empty(), "%d checks, %d failed" % [_checks, _failures.size()])


# --- helpers ---


func _check(ok: bool, what: String) -> void:
	_checks += 1
	if not ok:
		_failures.append(what)


## Waits for something that takes real time, such as a fade; fails after WAIT_LIMIT_MS.
func _wait_until(condition: Callable, what: String) -> void:
	var limit: int = Time.get_ticks_msec() + WAIT_LIMIT_MS
	while not condition.call() and Time.get_ticks_msec() < limit:
		await get_tree().process_frame
	_check(condition.call(), what)


func _send(event: InputEvent) -> void:
	Input.parse_input_event(event)
	Input.flush_buffered_events()
	await DevTools.wait_frames(2)


func _press(key: Key) -> void:
	for pressed: bool in [true, false] as Array[bool]:
		var event := InputEventKey.new()
		event.keycode = key
		event.physical_keycode = key
		event.pressed = pressed
		await _send(event)


## HUD coordinates to window pixels, which is what real events carry.
func _to_window(point: Vector2) -> Vector2:
	return get_tree().root.get_final_transform() * point


func _move_mouse(point: Vector2, buttons: int = 0, relative := Vector2.ZERO) -> void:
	var event := InputEventMouseMotion.new()
	event.position = _to_window(point)
	event.global_position = event.position
	event.relative = relative
	event.button_mask = buttons
	await _send(event)


func _mouse_button(point: Vector2, button: MouseButton, pressed: bool) -> void:
	var event := InputEventMouseButton.new()
	event.position = _to_window(point)
	event.global_position = event.position
	event.button_index = button
	event.pressed = pressed
	await _send(event)


func _click(point: Vector2) -> void:
	await _move_mouse(point)
	await _mouse_button(point, MOUSE_BUTTON_LEFT, true)
	await _mouse_button(point, MOUSE_BUTTON_LEFT, false)


func _centre(control: Control) -> Vector2:
	return control.get_global_rect().get_center()


func _label(id: String) -> BodyLabel:
	return _hud.labels.get_label(_system.get_body(id))


func _overview() -> void:
	_rig.focus_on_id("sun", true)
	_rig.set_orbit_view(20.0, 32.0, 17.0)
	await DevTools.wait_frames(3)


func _is_button(event: InputEvent, button: MouseButton) -> bool:
	return event is InputEventMouseButton and (event as InputEventMouseButton).button_index == button


# --- tests ---


func _check_intro() -> void:
	_check(_hud.help_visible and _hud.help.visible, "help shows at the start")
	await _press(KEY_SHIFT)
	_check(not _hud.help_visible, "the first input ends the intro")
	await _wait_until(func() -> bool: return not _hud.help.visible, "help fades out")


func _check_info_panel() -> void:
	for id: String in ["earth", "sun", "saturn", "moon"] as Array[String]:
		var body: CelestialBody = _system.get_body(id)
		_rig.focus_on(body, true)
		await _wait_until(
			func() -> bool: return _hud.info.shown_body == body, "panel switches to " + id
		)
		var text: String = _hud.info.get_text()
		_check(text.begins_with(body.display_name), "panel shows the name of " + id)
		var facts: Dictionary = body.data["info"]
		for key: String in facts:
			if facts[key] != "":
				_check(text.contains(facts[key]), "panel shows '%s' of %s" % [key, id])
		_check(_hud.hint.get_text().contains(body.display_name), "hint names " + id)
		_check(_hud.bar.is_highlighted(body), "chip of %s is highlighted" % id)
	_rig.focus_on_id("sun", true)
	await _wait_until(
		func() -> bool: return _hud.info.shown_body == _system.get_body("sun"), "back to the Sun"
	)
	_check(not _hud.info.get_text().contains("Orbit:"), "empty facts have no row")
	_check(not _hud.bar.is_highlighted(_system.get_body("moon")), "only one chip is highlighted")
	_rig.set_orbit_view(20.0, 30.0, 6.0)
	await DevTools.wait_frames(3)
	_check(_hud.info.get_text().contains("6.0 radii"), "live camera distance")
	# Several changes within one fade must end on the last one.
	for id: String in ["mars", "venus", "jupiter"] as Array[String]:
		_rig.focus_on_id(id, true)
		await DevTools.wait_frames(1)
	await _wait_until(
		func() -> bool: return _hud.info.get_text().begins_with("Jupiter"), "quick changes settle"
	)
	await _wait_until(func() -> bool: return _hud.info.modulate.a > 0.99, "panel fades back in")


func _check_clock() -> void:
	var clock: ClockPanel = _hud.clock
	SimClock.paused = false
	SimClock.set_speed_index(5)
	await DevTools.wait_frames(2)
	_check(clock.get_text().contains("5 days/s"), "clock shows the speed")
	_check(not clock.get_text().contains("Paused"), "clock is not paused")
	await _click(_centre(clock.faster_button))
	_check(SimClock.speed_index == 6 and clock.get_text().contains("30 days/s"), "faster button")
	await _click(_centre(clock.slower_button))
	_check(SimClock.speed_index == 5, "slower button")
	await _click(_centre(clock.pause_button))
	_check(SimClock.paused and clock.get_text().contains("Paused"), "pause button")
	# Space must reach the game and not press the button that was clicked last.
	await _press(KEY_SPACE)
	_check(not SimClock.paused, "Space toggles once after a button click")
	SimClock.set_speed_index(0)
	_check(clock.slower_button.disabled and not clock.faster_button.disabled, "slowest speed")
	SimClock.set_speed_index(SimClock.SPEED_STEPS.size() - 1)
	_check(clock.faster_button.disabled and not clock.slower_button.disabled, "fastest speed")
	SimClock.set_speed_index(5)
	SimClock.paused = true
	SimClock.set_date(DATE[0], DATE[1], DATE[2])
	await DevTools.wait_frames(2)
	_check(clock.get_text().begins_with(SimClock.get_date_string()), "clock shows the date")


func _check_keys() -> void:
	await _press(KEY_H)
	_check(_hud.help_visible and _hud.help.is_visible_in_tree(), "H shows the help")
	_check(not _hud.info.is_visible_in_tree(), "the help replaces the info panel")
	await _press(KEY_H)
	_check(not _hud.help_visible, "H hides the help")
	_check(_hud.info.is_visible_in_tree(), "the info panel comes back")
	await _wait_until(func() -> bool: return not _hud.help.visible, "help is gone")
	await _press(KEY_L)
	_check(not _hud.labels_visible and not _hud.labels.is_visible_in_tree(), "L hides labels")
	_check(_hud.info.is_visible_in_tree(), "L leaves the panels")
	await _press(KEY_L)
	_check(_hud.labels_visible and _hud.labels.is_visible_in_tree(), "L shows labels")
	await _press(KEY_U)
	for part: Control in [_hud.info, _hud.clock, _hud.bar, _hud.hint, _hud.labels] as Array[Control]:
		_check(not part.is_visible_in_tree(), "U hides the %s" % part.get_script().get_global_name())
	await _press(KEY_U)
	_check(_hud.info.is_visible_in_tree() and _hud.labels.is_visible_in_tree(), "U shows the HUD")
	_hud.help_visible = true
	_hud.set_hud_visible(false)
	_check(not _hud.help.is_visible_in_tree(), "set_hud_visible(false) hides the help too")
	_hud.help_visible = false
	await _press(KEY_H)
	_check(_hud.visible and _hud.help.is_visible_in_tree(), "H brings a hidden HUD back")
	_hud.help_visible = false
	await _wait_until(func() -> bool: return not _hud.help.visible, "help is gone again")


func _check_chips() -> void:
	for body: CelestialBody in _system.bodies:
		var chip: Button = _hud.bar.get_chip(body)
		_check(chip.text == "%d %s" % [body.hotkey, body.display_name], "chip text " + body.id)
		await _click(_centre(chip))
		_check(_rig.focus_body == body, "chip focuses " + body.id)
	_check(get_viewport().gui_get_focus_owner() == null, "no control has keyboard focus")


func _check_label_clicks() -> void:
	for id: String in ["mars", "uranus"] as Array[String]:
		await _overview()
		var label: BodyLabel = _label(id)
		_check(label.is_shown() and label.text_shown, id + " is labelled in the overview")
		_spy.events.clear()
		await _click(label.text_rect().get_center())
		_check(_rig.focus_body == label.body, "clicking its name focuses " + id)
		var leaks: int = _spy.count(_is_button.bind(MOUSE_BUTTON_LEFT))
		_check(leaks == 0, "a click on a name does not reach the camera")
	await _overview()
	var venus: BodyLabel = _label("venus")
	await _mouse_button(venus.anchor, MOUSE_BUTTON_LEFT, true)
	await _mouse_button(venus.anchor + Vector2(0.0, 150.0), MOUSE_BUTTON_LEFT, false)
	_check(_rig.focus_body.id == "sun", "releasing elsewhere cancels a click on a name")
	await _move_mouse(venus.anchor)
	_check(venus.hovered, "a name reacts to the pointer")
	_hud.set_hud_visible(false)
	_check(not venus.hovered, "hiding the HUD ends the hover")
	_hud.set_hud_visible(true)


## Only clicks on chips, buttons and names may stop at the HUD.
func _check_input_passes_through() -> void:
	await _overview()
	for part: Control in [_hud.info, _hud.clock, _hud.hint] as Array[Control]:
		var start: Vector2 = part.get_global_rect().position + Vector2(8.0, 8.0)
		_spy.events.clear()
		await _mouse_button(start, MOUSE_BUTTON_LEFT, true)
		await _move_mouse(start + Vector2(30.0, 10.0), MOUSE_BUTTON_MASK_LEFT, Vector2(30.0, 10.0))
		await _mouse_button(start + Vector2(30.0, 10.0), MOUSE_BUTTON_LEFT, false)
		var part_name: String = (part.get_script() as Script).get_global_name()
		var buttons: int = _spy.count(_is_button.bind(MOUSE_BUTTON_LEFT))
		_check(buttons == 2, "press and release pass through " + part_name)
		var moves: int = _spy.count(func(e: InputEvent) -> bool: return e is InputEventMouseMotion)
		_check(moves >= 1, "dragging passes through " + part_name)

	# After clicking a chip the pointer rests on it, and scrolling must still zoom.
	var chip: Vector2 = _centre(_hud.bar.get_chip(_system.get_body("mars")))
	var on_name: Vector2 = _label("jupiter").text_rect().get_center()
	for place: Vector2 in [chip, on_name] as Array[Vector2]:
		await _move_mouse(place)
		_spy.events.clear()
		await _mouse_button(place, MOUSE_BUTTON_WHEEL_UP, true)
		await _mouse_button(place, MOUSE_BUTTON_WHEEL_UP, false)
		var pan := InputEventPanGesture.new()
		pan.position = _to_window(place)
		pan.delta = Vector2(0.0, 0.5)
		await _send(pan)
		var pinch := InputEventMagnifyGesture.new()
		pinch.position = _to_window(place)
		pinch.factor = 1.05
		await _send(pinch)
		var where: String = "a chip" if place == chip else "a name"
		_check(_spy.count(_is_button.bind(MOUSE_BUTTON_WHEEL_UP)) > 0, "wheel over " + where)
		_check(
			_spy.count(func(e: InputEvent) -> bool: return e is InputEventPanGesture) > 0,
			"two-finger scroll over " + where
		)
		_check(
			_spy.count(func(e: InputEvent) -> bool: return e is InputEventMagnifyGesture) > 0,
			"pinch over " + where
		)


func _check_label_visibility() -> void:
	var sun: CelestialBody = _system.get_body("sun")
	var mars: Vector3 = _system.get_body("mars").global_position
	_rig.set_fly_pose(mars * 1.4 + Vector3.UP * 2.0, mars * 3.0)
	await DevTools.wait_frames(3)
	_check(_rig.camera.is_position_behind(mars), "test pose has Mars behind the camera")
	_check(not _label("mars").is_shown(), "no label behind the camera")
	_check(not _label("sun").is_shown(), "no Sun label behind the camera")

	# Mars exactly behind the Sun, then the same distance with a free line of sight.
	_rig.set_fly_pose(-mars.normalized() * 100.0, Vector3.ZERO)
	await DevTools.wait_frames(3)
	_check(not _label("mars").is_shown(), "no label behind the Sun")
	_check(_label("sun").is_shown(), "the Sun itself is labelled")
	_rig.set_fly_pose(-mars.normalized() * 100.0 + Vector3.UP * 60.0, Vector3.ZERO)
	await DevTools.wait_frames(3)
	_check(_label("mars").is_shown(), "Mars is labelled when it is not hidden")

	_rig.focus_on(sun, true)
	_rig.set_orbit_view(20.0, 20.0, 3.0)
	await DevTools.wait_frames(3)
	_check(not _label("sun").is_shown(), "no label on a body that fills the view")
	_rig.set_orbit_view(20.0, 20.0, 40.0)
	await DevTools.wait_frames(3)
	_check(not _label("moon").is_shown(), "no Moon label from afar")
	_check(_label("earth").is_shown(), "but one for Earth")


## Looks at the system from many places; names must never touch each other or run off the screen.
func _check_label_overlaps() -> void:
	var screen: Rect2 = _hud.labels.get_rect()
	# The names must really be drawn where the layout wants them.
	await _overview()
	await get_tree().create_timer(1.0).timeout
	for id: String in ["mercury", "jupiter", "saturn"] as Array[String]:
		var error: Vector2 = _label(id).drawn_text_rect().position - _label(id).text_rect().position
		_check(error.length() < 0.5, "%s is drawn %s away from its place" % [id, error])

	var named: int = 0
	var shown: int = 0
	for distance: float in [6.0, 12.0, 17.0, 30.0, 60.0] as Array[float]:
		for yaw: int in range(0, 360, 60):
			_rig.focus_on_id("sun", true)
			_rig.set_orbit_view(yaw, 25.0, distance)
			await DevTools.wait_frames(2)
			var rects: Array[Rect2] = []
			for body: CelestialBody in _system.bodies:
				var label: BodyLabel = _hud.labels.get_label(body)
				if not label.is_shown():
					continue
				shown += 1
				if not label.text_shown:
					continue
				named += 1
				var rect: Rect2 = label.text_rect()
				var view: String = "%s at yaw %d, distance %.0f" % [body.id, yaw, distance]
				_check(screen.encloses(rect), "name on screen: " + view)
				for other: Rect2 in rects:
					_check(not rect.intersects(other), "name overlaps another: " + view)
				rects.append(rect)
	_check(named > shown * 0.85, "most markers have a name: %d of %d" % [named, shown])
	print("names shown for %d of %d markers" % [named, shown])


func _check_free_flight() -> void:
	_rig.set_fly_pose(Vector3(0.0, 60.0, 130.0), Vector3.ZERO)
	_rig.fly_speed = 42.0
	await _wait_until(
		func() -> bool: return _hud.info.shown_body == null, "panel switches to free flight"
	)
	await DevTools.wait_frames(2)
	_check(_hud.info.get_text().begins_with("Free flight"), "free flight title")
	_check(_hud.info.get_text().contains("42.0 units"), "fly speed")
	_check(_hud.hint.get_text().contains("WASD"), "free flight hint")
	for body: CelestialBody in _system.bodies:
		_check(not _hud.bar.is_highlighted(body), "no chip highlighted in free flight")
	# Headless has no pointer to capture, so this part needs a real window.
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	if Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		await DevTools.wait_frames(2)
		_check(_hud.hint.get_text().contains("Esc"), "hint for a captured pointer")
		var chip: Button = _hud.bar.get_chip(_system.get_body("venus"))
		await _click(_centre(chip))
		_check(_rig.focus_body == null or _rig.focus_body.id != "venus", "captured clicks miss chips")
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
		await DevTools.wait_frames(2)
		_check(not _hud.hint.get_text().contains("Esc"), "hint for a free pointer")
		_check(_hud.hint.get_text().contains("click empty space"), "hint how to steer again")


## Script time only; reported, not checked, because the machine may be busy.
func _measure_cost() -> void:
	const ROUNDS := 500
	var start: int = Time.get_ticks_usec()
	for i: int in ROUNDS:
		_hud.labels._process(0.016)
	print("label update: %d us per frame" % ((Time.get_ticks_usec() - start) / float(ROUNDS)))


# --- pictures ---


func _take_pictures(folder: String) -> void:
	_hud.help_visible = false
	var only: PackedStringArray = DevTools.get_arg("only").split(",", false)
	var shots: Dictionary[String, Callable] = {
		"overview": _view.bind("sun", 20.0, 32.0, 17.0),
		"far": _view.bind("sun", 20.0, 35.0, 45.0),
		"low": _view.bind("sun", 200.0, 6.0, 22.0),
		"sun_close": _view.bind("sun", 20.0, 10.0, 2.2),
		"earth": _view.bind("earth", 0.0, 12.0, 5.0),
		"earth_moon": _view.bind("earth", 60.0, 25.0, 14.0),
		"saturn": _view.bind("saturn", 0.0, 20.0, 7.0),
		"flight": func() -> void: _rig.set_fly_pose(Vector3(60.0, 25.0, 90.0), Vector3(20.0, 0.0, 0.0)),
		"running": _running,
		"help": _help,
	}
	for shot: String in shots:
		if not only.is_empty() and not only.has(shot):
			continue
		SimClock.paused = true
		await shots[shot].call()
		# Let the fades finish. With --fixed-fps 10 this takes 9 frames, however slow the renderer.
		await get_tree().create_timer(0.9).timeout
		_check(await DevTools.capture(folder.path_join(shot + ".png")), "picture " + shot)


func _view(id: String, yaw_from_sun: float, pitch: float, radii: float) -> void:
	_rig.focus_on_id(id, true)
	var to_sun: Vector3 = -_system.get_body(id).global_position
	var base: float = 0.0 if id == "sun" else rad_to_deg(atan2(to_sun.x, to_sun.z)) + 40.0
	_rig.set_orbit_view(base + yaw_from_sun, pitch, radii)


func _running() -> void:
	await _view("sun", 20.0, 32.0, 17.0)
	SimClock.set_speed_index(4)
	SimClock.paused = false


func _help() -> void:
	await _view("sun", 20.0, 32.0, 17.0)
	_hud.help_visible = true
