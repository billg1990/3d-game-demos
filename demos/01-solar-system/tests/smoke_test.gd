extends Node
## Headless logic test of the whole game. Run it through tools/run_checks.sh, or directly:
##   godot --headless --path . -- --run-script=res://tests/smoke_test.gd

const EXPECTED_IDS: Array[String] = [
	"sun", "mercury", "venus", "earth", "mars", "jupiter", "saturn", "uranus", "neptune", "moon",
]
const INFO_KEYS: Array[String] = [
	"type", "diameter", "distance", "period", "day", "moons", "description",
]
const ASSET_EXTENSIONS: Array[String] = ["png", "jpg", "webp", "svg", "glb", "gltf"]

var _checks: int = 0
var _failures: PackedStringArray = []
var _system: SolarSystem
var _rig: CameraRig
var _hud: HUD


func _ready() -> void:
	var main: Node = DevTools.main()
	_system = main.get_node("SolarSystem") as SolarSystem
	_rig = main.get_node("CameraRig") as CameraRig
	_hud = main.get_node("HUD") as HUD
	_check_contract()
	_check_bodies()
	_check_orbits()
	_check_tidal_lock()
	_check_clock()
	_check_picking()
	_check_belt()
	_check_probe()
	_check_camera()
	_check_keys()
	_check_start_window()
	_check_assets()
	await _check_running_and_paused()
	for failure: String in _failures:
		print("  failed: ", failure)
	DevTools.finish(_failures.is_empty(), "%d checks, %d failed" % [_checks, _failures.size()])


func _check(ok: bool, what: String) -> void:
	_checks += 1
	if not ok:
		_failures.append(what)


func _check_near(value: float, expected: float, tolerance: float, what: String) -> void:
	_check(absf(value - expected) <= tolerance, "%s: %f, expected %f" % [what, value, expected])


func _go_to_day(days: float) -> void:
	SimClock.sim_days = days
	_system.refresh()


## Every name other scripts may rely on.
func _check_contract() -> void:
	var members: Dictionary[Object, Array] = {
		SimClock: [
			"speed_changed", "sim_days", "paused", "speed_index", "SPEED_STEPS", "faster",
			"slower", "toggle_pause", "set_speed_index", "reset_to_now", "set_date",
			"get_days_per_second", "get_speed_label", "get_date_string",
		],
		_system: [
			"built", "bodies", "orbits_visible", "get_body", "set_orbits_visible", "pick_body",
		],
		_system.bodies[0]: [
			"id", "display_name", "kind", "radius", "parent_body", "hotkey", "data",
		],
		_rig: [
			"focus_changed", "mode_changed", "mode", "focus_body", "fly_speed", "camera", "setup",
			"focus_on", "focus_on_id", "set_orbit_view", "enter_fly_mode", "set_fly_pose",
			"is_transitioning",
		],
		_hud: ["labels_visible", "help_visible", "setup", "set_hud_visible"],
		DevTools: ["wait_frames", "capture", "finish", "main"],
	}
	for object: Object in members:
		var constants: Dictionary = (object.get_script() as Script).get_script_constant_map()
		for member: String in members[object]:
			var found: bool = (
				object.has_method(member) or object.has_signal(member) or member in object
				or constants.has(member)
			)
			_check(found, "%s has no '%s'" % [object, member])


func _check_bodies() -> void:
	_check(_system.bodies.size() == EXPECTED_IDS.size(), "10 bodies")
	for i: int in _system.bodies.size():
		var body: CelestialBody = _system.bodies[i]
		_check(body.id == EXPECTED_IDS[i], "body %d is %s" % [i, EXPECTED_IDS[i]])
		_check(body.hotkey == i, "%s has hotkey %d" % [body.id, i])
		_check(body.radius > 0.0, body.id + " has a radius")
		_check(body.position.is_finite(), body.id + " has a finite position")
		_check(_system.get_body(body.id) == body, "get_body finds " + body.id)
		var info: Dictionary = body.data["info"]
		_check(info.has_all(INFO_KEYS), body.id + " has all HUD facts")
	_check(_system.get_body("nonsense") == null, "get_body returns null for an unknown id")
	var sun: CelestialBody = _system.get_body("sun")
	_check(sun.parent_body == null, "the Sun has no parent")
	_check(_system.get_body("mars").parent_body == sun, "Mars orbits the Sun")
	_check(_system.get_body("moon").parent_body.id == "earth", "the Moon orbits Earth")
	_system.set_orbits_visible(false)
	_check(not _system.orbits_visible and not _system.bodies[3].orbit_path.visible, "orbits off")
	_system.set_orbits_visible(true)
	_check(_system.orbits_visible and _system.bodies[3].orbit_path.visible, "orbits on")


func _check_orbits() -> void:
	_go_to_day(1000.0)
	var before: PackedVector3Array = _positions()
	_go_to_day(1037.0)
	var later: PackedVector3Array = _positions()
	for i: int in range(1, before.size()):
		_check(before[i].distance_to(later[i]) > 0.01, "%s moves" % EXPECTED_IDS[i])
	_go_to_day(1000.0)
	_check(_positions() == before, "equal dates give identical positions")

	# After one period a planet is back where it was.
	_go_to_day(1000.0 + 365.256)
	_check_near(before[3].distance_to(_system.get_body("earth").position), 0.0, 0.01, "Earth year")

	# Seen from the north, planets move counter-clockwise: a positive turn about +Y.
	_check(before[4].cross(later[4]).y > 0.0, "Mars moves counter-clockwise")

	# At the winter solstice Earth's north pole leans away from the Sun.
	SimClock.set_date(2026, 12, 21)
	var earth: CelestialBody = _system.get_body("earth")
	var north: Vector3 = earth.get_node("Tilt").global_basis.y.normalized()
	var sun_height: float = rad_to_deg(asin(north.dot(-earth.position.normalized())))
	_check_near(sun_height, -23.44, 0.2, "Sun height at Earth's north pole on 21 December")

	var mercury: CelestialBody = _system.get_body("mercury")
	var moon: CelestialBody = _system.get_body("moon")
	var mercury_range := Vector2(INF, 0.0)
	var moon_range := Vector2(INF, 0.0)
	for step: int in 400:
		_go_to_day(step * 0.25)
		var r: float = mercury.position.length()
		mercury_range = Vector2(minf(mercury_range.x, r), maxf(mercury_range.y, r))
		r = moon.position.distance_to(earth.position)
		moon_range = Vector2(minf(moon_range.x, r), maxf(moon_range.y, r))
	_check_near(mercury_range.x, 18.0 * (1.0 - 0.20564), 0.01, "Mercury's perihelion")
	_check_near(mercury_range.y, 18.0 * (1.0 + 0.20564), 0.01, "Mercury's aphelion")
	_check_near(moon_range.x, 4.2 * (1.0 - 0.0549), 0.01, "the Moon's perigee")
	_check_near(moon_range.y, 4.2 * (1.0 + 0.0549), 0.01, "the Moon's apogee")


func _check_tidal_lock() -> void:
	var earth: CelestialBody = _system.get_body("earth")
	var moon: CelestialBody = _system.get_body("moon")
	for day: float in [0.0, 5.5, 13.0, 21.0]:
		_go_to_day(day)
		var near_side: Vector3 = -moon.get_node("Tilt/Spin").global_basis.z.normalized()
		var to_earth: Vector3 = (earth.position - moon.position).normalized()
		_check(near_side.angle_to(to_earth) < deg_to_rad(7.0), "near side on day %.1f" % day)


func _check_clock() -> void:
	SimClock.set_date(2000, 1, 1)
	_check_near(SimClock.sim_days, 0.0, 1e-9, "J2000.0 is day 0")
	_check(SimClock.get_date_string() == "2000-01-01 12:00 UTC", "date text at J2000.0")
	SimClock.set_date(1999, 12, 31)
	_check(SimClock.get_date_string() == "1999-12-31 12:00 UTC", "date text before J2000.0")

	SimClock.set_speed_index(-5)
	_check(SimClock.speed_index == 0, "speed stops at the slowest step")
	var labels: Dictionary[String, bool] = {}
	for i: int in SimClock.SPEED_STEPS.size():
		_check_near(SimClock.get_days_per_second(), SimClock.SPEED_STEPS[i], 1e-9, "speed %d" % i)
		labels[SimClock.get_speed_label()] = true
		SimClock.faster()
	_check(labels.size() == SimClock.SPEED_STEPS.size(), "every speed has its own label")
	_check(SimClock.speed_index == SimClock.SPEED_STEPS.size() - 1, "speed stops at the fastest")
	SimClock.slower()
	_check(SimClock.speed_index == SimClock.SPEED_STEPS.size() - 2, "slower")

	SimClock.paused = false
	SimClock.toggle_pause()
	_check(SimClock.get_days_per_second() == 0.0, "no speed when paused")
	_check(SimClock.get_speed_label() == "Paused", "label when paused")
	SimClock.reset_to_now()
	var today: String = Time.get_date_string_from_system(true)
	_check(SimClock.get_date_string().begins_with(today), "reset goes to today")
	_check(not SimClock.paused and SimClock.get_speed_label() == "5 days/s", "reset speed")


func _check_picking() -> void:
	for body: CelestialBody in _system.bodies:
		# Close enough that nothing else fits between the camera and the body.
		var origin: Vector3 = body.global_position + Vector3(0.3, 1.0, 0.2) * body.radius * 2.0
		var picked: CelestialBody = _system.pick_body(origin, body.global_position - origin)
		_check(picked == body, "picking " + body.id)
	var above := Vector3(0.0, 500.0, 0.0)
	_check(_system.pick_body(above, Vector3.UP) == null, "picking empty space")
	var neptune: Vector3 = _system.get_body("neptune").global_position
	var beside: Vector3 = neptune + neptune.normalized() * 5.0
	_check(_system.pick_body(above, beside - above).id == "neptune", "a near miss still picks")
	_check(_system.pick_body(above, beside - above, 0.1) == null, "a near miss with a tight limit")


## The number of rocks, that they stay in the gap between Mars and Jupiter, and that the belt depends
## on nothing but the date. Without the models there must be no trace of a belt.
func _check_belt() -> void:
	var extras: SpaceExtras = _system.extras
	var belt: Dictionary = _extras_data()["asteroid_belt"]
	var available: int = 0
	for model: String in belt["models"]:
		available += int(ResourceLoader.exists(AssetLibrary.root.path_join("models/" + model)))
	_check(extras.belt_groups.size() == available, "one belt group per asteroid model")
	if available == 0:
		return
	var rocks: int = 0
	for group: Node3D in extras.belt_groups:
		for sector: MultiMeshInstance3D in group.get_children():
			rocks += sector.multimesh.instance_count
	_check(rocks == int(belt["count"]) * available / 3.0, "%d rocks" % rocks)
	# Headless, a MultiMesh forgets its transforms, so the function that makes them is tested.
	var rng := RandomNumberGenerator.new()
	var inside: bool = true
	for i: int in 1000:
		var bounds := AABB(-Vector3.ONE, Vector3(2.0, 1.5, 1.8))
		var rock: Transform3D = SpaceExtras.rock_transform(
			belt, i % SpaceExtras.BELT_SECTORS, bounds, rng
		)
		var radius: float = Vector2(rock.origin.x, rock.origin.z).length()
		var size: float = rock.basis.get_scale().x * 2.0
		inside = inside and radius > 57.0 and radius < 69.0 and absf(rock.origin.y) < 5.0
		inside = inside and size > 0.0799 and size < 0.3501
	_check(inside, "all rocks are between Mars and Jupiter and have the right size")
	_go_to_day(1000.0)
	var before: Array[Transform3D] = _belt_transforms()
	_go_to_day(1200.0)
	var turn: Quaternion = (
		_belt_transforms()[0].basis * before[0].basis.inverse()
	).get_rotation_quaternion()
	_check(turn.get_axis().y > 0.99, "the belt moves counter-clockwise")
	_go_to_day(1000.0)
	_check(_belt_transforms() == before, "equal dates give an identical belt")


func _check_probe() -> void:
	var probe: Node3D = _system.extras.probe
	var data: Dictionary = _extras_data()["probe"]
	var path: String = AssetLibrary.root.path_join("models/" + str(data["model"]))
	_check((probe != null) == ResourceLoader.exists(path), "a probe if there is a model")
	if probe == null:
		return
	var earth: CelestialBody = _system.get_body("earth")
	var moon: CelestialBody = _system.get_body("moon")
	var nearest_to_moon: float = INF
	for step: int in 200:
		_go_to_day(3000.0 + step * 0.37)
		var to_earth: Vector3 = earth.global_position - probe.global_position
		_check_near(to_earth.length(), data["orbit_radius"], 0.001, "distance of the probe")
		_check((-probe.global_basis.z).angle_to(to_earth) < 0.001, "the dish points at Earth")
		nearest_to_moon = minf(
			nearest_to_moon, probe.global_position.distance_to(moon.global_position) - moon.radius
		)
	_check(nearest_to_moon > 0.3, "the probe keeps clear of the Moon (%.2f)" % nearest_to_moon)

	# One second at 1 year/s: the probe must not whirl, and it must stand still in a pause.
	var before: Vector3 = probe.global_position - earth.global_position
	_system.extras.advance(SimClock.sim_days, 365.25, 1.0)
	var way: float = before.angle_to(probe.global_position - earth.global_position)
	_check_near(way, TAU / float(data["min_seconds_per_orbit"]), 0.001, "fastest probe")
	var still: Transform3D = probe.global_transform
	_system.extras.advance(SimClock.sim_days, 0.0, 1.0)
	_check(probe.global_transform.is_equal_approx(still), "a pause stops the probe")


func _extras_data() -> Dictionary:
	return ((load(SolarSystem.DATA_PATH) as JSON).data as Dictionary)["extras"]


func _belt_transforms() -> Array[Transform3D]:
	var result: Array[Transform3D] = []
	for group: Node3D in _system.extras.belt_groups:
		result.append(group.global_transform)
	return result


func _check_camera() -> void:
	for body: CelestialBody in _system.bodies:
		_rig.focus_on(body, true)
		_rig.set_orbit_view(30.0, 20.0, 4.0)
		var camera: Camera3D = _rig.camera
		_check(_rig.focus_body == body, "focus on " + body.id)
		_check_near(
			camera.global_position.distance_to(body.global_position) / body.radius, 4.0, 0.01,
			"camera distance from " + body.id
		)
		var picked: CelestialBody = _system.pick_body(
			camera.global_position, -camera.global_basis.z
		)
		_check(picked == body, "the camera looks at " + body.id)
	_rig.set_fly_pose(Vector3(10.0, 20.0, 60.0), Vector3.ZERO)
	_check(_rig.mode == CameraRig.Mode.FLY, "fly mode")
	_check(_rig.camera.global_position.is_equal_approx(Vector3(10.0, 20.0, 60.0)), "fly pose")
	_rig.focus_on_id("sun", true)
	_check(_rig.mode == CameraRig.Mode.FOCUS, "back in focus mode")


## The global keys of main.gd, sent the way the window would send them.
func _check_keys() -> void:
	SimClock.reset_to_now()
	_press(KEY_SPACE)
	_check(SimClock.paused, "Space pauses")
	_press(KEY_SPACE)
	_check(not SimClock.paused, "Space resumes")
	for keys: Array in [[KEY_PERIOD, KEY_COMMA], [KEY_EQUAL, KEY_MINUS]]:
		var index: int = SimClock.speed_index
		_press(keys[0])
		_check(SimClock.speed_index == index + 1, "%s is faster" % OS.get_keycode_string(keys[0]))
		_press(keys[1])
		_check(SimClock.speed_index == index, "%s is slower" % OS.get_keycode_string(keys[1]))
	_press(KEY_O)
	_check(not _system.orbits_visible, "O hides the orbit lines")
	_press(KEY_O)
	_check(_system.orbits_visible, "O shows the orbit lines")
	SimClock.set_date(1990, 1, 1)
	_press(KEY_R)
	_check(SimClock.sim_days > 9000.0, "R goes back to today")
	_press(KEY_6)
	_check(_rig.focus_body.id == "saturn", "6 focuses Saturn")


func _check_start_window() -> void:
	# A 14-inch MacBook Pro without the menu bar, a Full HD screen with a taskbar on the left, a small
	# laptop, and a second screen that does not start at 0, 0.
	for usable: Rect2i in [
		Rect2i(0, 74, 3024, 1890), Rect2i(60, 0, 1860, 1080), Rect2i(0, 0, 1366, 728),
		Rect2i(-1920, 200, 1920, 1080),
	] as Array[Rect2i]:
		var rect: Rect2i = StartWindow.rect_for(usable)
		_check(usable.encloses(rect), "%s fits into %s" % [rect, usable])
		var share: Vector2 = Vector2(rect.size) / Vector2(usable.size)
		_check(share.distance_to(Vector2(0.8, 0.8)) < 0.002, "window share %s" % share)
		var off_centre: Vector2i = usable.get_center() - rect.get_center()
		_check(maxi(absi(off_centre.x), absi(off_centre.y)) <= 1, "window centred in %s" % usable)
	var full_hd := Rect2i(0, 0, 1920, 1080)
	_check(StartWindow.rect_for(full_hd) == Rect2i(192, 108, 1536, 864), "window on Full HD")


func _press(key: Key) -> void:
	var event := InputEventKey.new()
	event.keycode = key
	event.physical_keycode = key
	event.pressed = true
	get_viewport().push_input(event)


## `godot --import` exits with code 0 even when files fail, so really load every one of them.
func _check_assets() -> void:
	for path: String in _asset_files(AssetLibrary.root):
		var resource: Resource = load(path) if ResourceLoader.exists(path) else null
		_check(resource != null, "asset loads: " + path)
		if resource is Texture2D:
			_check((resource as Texture2D).get_width() > 0, "asset has pixels: " + path)
		elif resource is PackedScene:
			var model: Node = (resource as PackedScene).instantiate()
			var meshes: Array[Node] = model.find_children("*", "MeshInstance3D", true, false)
			_check(not meshes.is_empty(), "model has a mesh: " + path)
			model.free()


func _asset_files(folder: String) -> PackedStringArray:
	var found := PackedStringArray()
	if not DirAccess.dir_exists_absolute(folder):
		return found
	if FileAccess.file_exists(folder.path_join(".gdignore")):
		return found
	for file: String in DirAccess.get_files_at(folder):
		if file.get_extension().to_lower() in ASSET_EXTENSIONS:
			found.append(folder.path_join(file))
	for child: String in DirAccess.get_directories_at(folder):
		found.append_array(_asset_files(folder.path_join(child)))
	return found


func _check_running_and_paused() -> void:
	SimClock.set_date(2026, 1, 1)
	SimClock.set_speed_index(5)
	SimClock.paused = false
	await DevTools.wait_frames(2)
	var start: PackedVector3Array = _positions()
	await DevTools.wait_frames(10)
	_check(_positions() != start, "bodies move by themselves")
	SimClock.paused = true
	await DevTools.wait_frames(2)
	start = _positions()
	var spin: Basis = _system.get_body("earth").get_node("Tilt/Spin").global_basis
	await DevTools.wait_frames(10)
	_check(_positions() == start, "pause freezes positions")
	_check(
		_system.get_body("earth").get_node("Tilt/Spin").global_basis == spin, "pause freezes spin"
	)


func _positions() -> PackedVector3Array:
	var result := PackedVector3Array()
	for body: CelestialBody in _system.bodies:
		result.append(body.position)
	return result
