class_name SolarSystem
extends Node3D
## Builds every body from data/solar_system.json and moves them with SimClock.

signal built

const DATA_PATH := "res://data/solar_system.json"

## In data order: sun, mercury ... neptune, moon. Parents always come before their children.
var bodies: Array[CelestialBody] = []
var orbits_visible: bool = true
## The "settings" object of the data file.
var settings: Dictionary = {}
## Asteroid belt and space probe.
var extras := SpaceExtras.new()


func _ready() -> void:
	var root: Dictionary = (load(DATA_PATH) as JSON).data
	settings = root["settings"]
	SimClock.default_speed_index = int(settings["default_speed_index"])
	SimClock.set_speed_index(SimClock.default_speed_index)
	var entries: Array = root["bodies"]
	for entry: Dictionary in entries:
		_add_body(entry)
	_add_sun_light()
	extras.build(root["extras"], self)
	add_child(extras)
	SimClock.date_jumped.connect(refresh)
	refresh()
	built.emit()


func _process(delta: float) -> void:
	_update_positions()
	var sim_delta: float = SimClock.get_days_per_second() * delta
	for body: CelestialBody in bodies:
		body.advance_spin(sim_delta, delta)
	extras.advance(SimClock.sim_days, sim_delta, delta)


## Puts every body where it belongs on the current date right now, without waiting for a frame.
func refresh() -> void:
	_update_positions()
	for body: CelestialBody in bodies:
		body.reset_spin(SimClock.sim_days)
	extras.reset(SimClock.sim_days)


func get_body(id: String) -> CelestialBody:
	for body: CelestialBody in bodies:
		if body.id == id:
			return body
	return null


func set_orbits_visible(v: bool) -> void:
	orbits_visible = v
	for body: CelestialBody in bodies:
		if body.orbit_path != null:
			body.orbit_path.visible = v


## The body under a ray, or null. A direct hit on a visible disc always wins (the nearest one if
## several overlap). Otherwise bodies count as at least `min_angular_radius_deg` large, so that
## distant dots stay clickable, and the one closest to the ray is taken.
func pick_body(
	ray_origin: Vector3, ray_dir: Vector3, min_angular_radius_deg := 1.2
) -> CelestialBody:
	var direction: Vector3 = ray_dir.normalized()
	var hit: CelestialBody = null
	var hit_distance: float = INF
	var near_miss: CelestialBody = null
	var miss_angle: float = deg_to_rad(min_angular_radius_deg)
	for body: CelestialBody in bodies:
		var to_body: Vector3 = body.global_position - ray_origin
		var along: float = to_body.dot(direction)
		if along <= 0.0:
			continue
		var offset: float = (to_body - direction * along).length()
		if offset <= body.radius:
			var entry: float = along - sqrt(body.radius * body.radius - offset * offset)
			if entry < hit_distance:
				hit_distance = entry
				hit = body
		elif atan2(offset, along) < miss_angle:
			miss_angle = atan2(offset, along)
			near_miss = body
	return hit if hit != null else near_miss


func _update_positions() -> void:
	for body: CelestialBody in bodies:
		body.update_position(SimClock.sim_days)


func _add_body(entry: Dictionary) -> void:
	var parent: CelestialBody = null
	if entry["parent"] != null:
		parent = get_body(entry["parent"])
	var body := CelestialBody.new()
	body.setup(entry, parent, settings)
	if parent != null:
		var path := OrbitPath.new()
		path.name = body.display_name + "Orbit"
		path.build(body.orbit, body.radius, body.color(), settings)
		body.orbit_path = path
		add_child(path)
	add_child(body)
	bodies.append(body)


func _add_sun_light() -> void:
	var light := OmniLight3D.new()
	light.name = "SunLight"
	light.light_color = Color.html(settings["sun_light_color"])
	light.light_energy = settings["sun_light_energy"]
	# No falloff: real sunlight at Neptune is 900 times weaker than at Earth, which would leave the
	# outer planets black. The range is far beyond Neptune so that the cutoff never shows either.
	light.omni_attenuation = 0.0
	light.omni_range = 2000.0
	light.shadow_enabled = false
	get_body("sun").add_child(light)
