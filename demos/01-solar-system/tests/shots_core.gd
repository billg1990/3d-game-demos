extends Node
## Picture tour of everything the renderer does. Needs a real renderer (xvfb), not --headless.
##
##   xvfb-run -a -s "-screen 0 1280x720x24" godot --path . --audio-driver Dummy --fixed-fps 60 \
##     --resolution 1280x720 -- --run-script=res://tests/shots_core.gd --sim-date=2026-12-28 \
##     --out=/some/dir [--only=overview,earth] [--timing]
##
## `--readme` takes the pictures of docs/screenshots instead; use tools/make_screenshots.sh for that.
## The clock is paused, so equal arguments give equal pictures. `--timing` prints frame times.

const TIMING_FRAMES := 20
## Enough for the labels and panels to finish fading in.
const HUD_SECONDS := 0.9

var _system: SolarSystem
var _rig: CameraRig
var _hud: HUD
var _out: String
var _failures: int = 0


func _ready() -> void:
	_system = DevTools.main().get_node("SolarSystem") as SolarSystem
	_rig = DevTools.main().get_node("CameraRig") as CameraRig
	_out = DevTools.get_arg("out")
	if _out.is_empty():
		DevTools.finish(false, "shots_core needs --out=<dir>")
		return
	SimClock.paused = true
	_hud = DevTools.main().get_node("HUD") as HUD
	_hud.help_visible = false
	_hud.set_hud_visible(false)

	var shots: Dictionary[String, Callable] = (
		_readme_shots() if DevTools.has_arg("readme") else _tour_shots()
	)
	var only: PackedStringArray = DevTools.get_arg("only").split(",", false)
	for shot: String in shots:
		if only.is_empty() or only.has(shot):
			await _take(shot, shots[shot])
	DevTools.finish(_failures == 0, "shots written to " + _out)


func _tour_shots() -> Dictionary[String, Callable]:
	var shots: Dictionary[String, Callable] = {
		"overview": func() -> void: _rig.show_overview(true),
		"system_top": _fly.bind(Vector3(0.0, 330.0, 60.0), Vector3.ZERO),
		"sun_default": func() -> void: _rig.focus_on_id("sun", true),
		"sun_close": _orbit.bind("sun", 30.0, 10.0, 2.6),
		"sun_far": _orbit.bind("sun", 30.0, 6.0, 60.0),
		"earth_moon": _earth_and_moon,
		"moon_near_side": _moon_from_earth,
		"asteroid_belt": _in_the_belt.bind(Vector3(-4.0, 1.4, 0.0), 6.0),
		"belt_rock": _nearest_rock,
		"probe": _probe_close_up.bind(0.75),
		"probe_and_earth": _probe_close_up.bind(2.2),
		"earth_glint": _sun_side.bind("earth", -70.0, 5.0, 2.4),
		"earth_default": func() -> void: _rig.focus_on_id("earth", true),
		"saturn_lit": _sun_side.bind("saturn", 50.0, 22.0, 5.5),
		"saturn_shadow": _sun_side.bind("saturn", 125.0, 30.0, 6.0),
		"saturn_unlit": _sun_side.bind("saturn", 60.0, -14.0, 6.0),
		"saturn_rings": _sun_side.bind("saturn", 35.0, 38.0, 2.6),
		"saturn_edge": _sun_side.bind("saturn", 40.0, 3.0, 3.2),
		"earth_night": _sun_side.bind("earth", 140.0, 10.0, 3.5),
		"orbits_off": _overview_without_orbits,
		"sky": _fly.bind(Vector3(0.0, 400.0, 0.0), Vector3(300.0, 600.0, 200.0)),
		"sky_milky_way": _fly.bind(Vector3(0.0, 400.0, 0.0), Vector3(0.0, 400.0, 100.0)),
		# With the fixtures these three show the name of the axis they look along, readable.
		"sky_plus_x": _fly.bind(Vector3(0.0, 400.0, 0.0), Vector3(100.0, 400.0, 0.0)),
		"sky_minus_z": _fly.bind(Vector3(0.0, 400.0, 0.0), Vector3(0.0, 400.0, -100.0)),
		"sky_minus_x_seam": _fly.bind(Vector3(0.0, 400.0, 0.0), Vector3(-100.0, 400.0, 0.0)),
	}
	# Ground under a low Sun. Craters must have their shadow on the wall nearest the Sun and light on
	# the far one; the other way round they would look like domes. The Sun is on the left in the first
	# picture (red channel of the normal map) and at the bottom in the second one (green channel).
	for id: String in ["mercury", "earth", "mars", "moon"]:
		shots[id + "_relief"] = _sun_side.bind(id, 65.0, 0.0, 1.7)
		shots[id + "_relief_north"] = _sun_side.bind(id, 0.0, 66.0, 1.7)
	for body: CelestialBody in _system.bodies:
		if body.kind != "star":
			shots[body.id] = _sun_side.bind(body.id, 40.0, 12.0, 3.4)
	return shots


func _readme_shots() -> Dictionary[String, Callable]:
	return {
		"overview": _with_hud.bind(_rig.show_overview.bind(true)),
		"help": _with_hud.bind(_rig.show_overview.bind(true), true),
		"sun": _orbit.bind("sun", 30.0, 10.0, 3.0),
		"earth": _with_hud.bind(_rig.focus_on_id.bind("earth", true)),
		"moon": _sun_side.bind("moon", 58.0, 10.0, 2.7),
		"probe": _probe_close_up.bind(0.75),
		"asteroid_belt": _in_the_belt.bind(Vector3(-4.0, 1.4, 0.0), 6.0),
		"jupiter": _sun_side.bind("jupiter", 40.0, 8.0, 2.7),
		"saturn": _sun_side.bind("saturn", 45.0, 24.0, 4.0),
		"free_flight": _with_hud.bind(_fly.bind(Vector3(60.0, 25.0, 90.0), Vector3(20.0, 0.0, 0.0))),
	}


func _take(shot: String, arrange: Callable) -> void:
	_system.set_orbits_visible(true)
	_hud.set_hud_visible(false)
	await arrange.call()
	await DevTools.wait_frames(2)
	if DevTools.has_arg("timing"):
		var start: int = Time.get_ticks_usec()
		await DevTools.wait_frames(TIMING_FRAMES)
		var elapsed_ms: float = (Time.get_ticks_usec() - start) / 1000.0
		print("TIMING %s %.0f ms/frame" % [shot, elapsed_ms / TIMING_FRAMES])
	if not await DevTools.capture(_out.path_join(shot + ".png")):
		_failures += 1


func _with_hud(arrange: Callable, help := false) -> void:
	arrange.call()
	_hud.help_visible = help
	_hud.set_hud_visible(true)
	await get_tree().create_timer(HUD_SECONDS).timeout


func _orbit(id: String, yaw_deg: float, pitch_deg: float, radii: float) -> void:
	_rig.focus_on_id(id, true)
	_rig.set_orbit_view(yaw_deg, pitch_deg, radii)


## Like _orbit, with the yaw counted from the direction of the Sun: 0 = fully lit, 180 = night.
func _sun_side(id: String, yaw_deg: float, pitch_deg: float, radii: float) -> void:
	var to_sun: Vector3 = -_system.get_body(id).global_position
	_orbit(id, rad_to_deg(atan2(to_sun.x, to_sun.z)) + yaw_deg, pitch_deg, radii)


func _fly(pos: Vector3, target: Vector3) -> void:
	_rig.set_fly_pose(pos, target)


func _earth_and_moon() -> void:
	var earth: Vector3 = _system.get_body("earth").global_position
	var moon: Vector3 = _system.get_body("moon").global_position
	var middle: Vector3 = (earth + moon) / 2.0
	# Look across the line between the two, from whichever side the Sun is on.
	var across: Vector3 = (moon - earth).cross(Vector3.UP).normalized()
	if across.dot(-earth) < 0.0:
		across = -across
	_fly(middle + across * 5.5 + Vector3.UP * 1.5, middle)


## The face that must always look at Earth, seen along the line from Earth.
func _moon_from_earth() -> void:
	var earth: Vector3 = _system.get_body("earth").global_position
	var moon: CelestialBody = _system.get_body("moon")
	var to_earth: Vector3 = (earth - moon.global_position).normalized()
	_fly(moon.global_position + to_earth * moon.radius * 3.4, moon.global_position)


## Among the rocks, looking along the belt with the Sun on the left.
func _in_the_belt(offset: Vector3, ahead_deg: float) -> void:
	var at := Vector3(63.0, 0.0, 0.0) + offset
	_fly(at, Vector3(66.0, 0.0, 0.0).rotated(Vector3.UP, deg_to_rad(ahead_deg)))


## The first rock of the first model, from its sunlit side.
func _nearest_rock() -> void:
	if _system.extras.belt_groups.is_empty():
		return
	var sector := _system.extras.belt_groups[0].get_child(0) as MultiMeshInstance3D
	var rock: Vector3 = (sector.global_transform * sector.multimesh.get_instance_transform(0)).origin
	var side: Vector3 = (-rock).normalized().rotated(Vector3.UP, 0.7)
	_fly(rock + side * 0.8 + Vector3.UP * 0.2, rock)


## The probe with Earth behind it, from the sunlit side.
func _probe_close_up(distance: float) -> void:
	if _system.extras.probe == null:
		return
	var earth: Vector3 = _system.get_body("earth").global_position
	var probe: Vector3 = _system.extras.probe.global_position
	var away: Vector3 = (probe - earth).normalized()
	_fly(probe + (away - earth.normalized() * 0.6 + Vector3.UP * 0.35).normalized() * distance, probe)


func _overview_without_orbits() -> void:
	_rig.show_overview(true)
	_system.set_orbits_visible(false)
