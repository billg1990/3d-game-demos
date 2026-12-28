class_name SpaceExtras
extends Node3D
## Background objects made from the 3D models: an asteroid belt and a space probe that circles a
## planet. They are described in the "extras" object of the data file and are no CelestialBody: they
## cannot be focused and have no label. A missing model is skipped without a message.

## The belt is cut into this many pieces, so that the engine can skip those out of view and draw the
## far ones with fewer triangles. One big MultiMesh would always use the detail of its nearest rock.
const BELT_SECTORS := 12
## The scene has no reflections, and a real metal without them is black.
const MAX_METALLIC := 0.35
const MIN_ROUGHNESS := 0.4
const DAYS_PER_YEAR := 365.25

## One node per asteroid model; empty when there is no belt.
var belt_groups: Array[Node3D] = []
## Null when there is no probe.
var probe: Node3D

var _belt_periods: Array[float] = []  # days per turn, one per group
var _probe_parent: CelestialBody
var _probe_scale: Vector3
var _probe_orbit: Basis  # its XZ plane is the orbit plane, one orbit radius long
var _probe_phase: float  # turns
var _probe_rate: float  # turns per simulated day
var _probe_cap: float  # turns per real second


## `extras` is the "extras" object of the data file.
func build(extras: Dictionary, system: SolarSystem) -> void:
	name = "Extras"
	if extras.has("asteroid_belt"):
		_build_belt(extras["asteroid_belt"])
	if extras.has("probe"):
		_build_probe(extras["probe"], system)


## Moves everything on by `sim_delta` simulated days that took `real_delta` seconds.
func advance(days: float, sim_delta: float, real_delta: float) -> void:
	_probe_phase += minf(_probe_rate * sim_delta, _probe_cap * real_delta)
	_place(days)


## Puts everything where it belongs on the given day, after a date jump.
func reset(days: float) -> void:
	_probe_phase = _probe_rate * days
	_place(days)


func _place(days: float) -> void:
	for i: int in belt_groups.size():
		# Counter-clockwise seen from the north, like the planets.
		belt_groups[i].rotation.y = fposmod(days / _belt_periods[i], 1.0) * TAU
	if probe != null:
		_probe_phase = fposmod(_probe_phase, 1.0)
		var angle: float = _probe_phase * TAU
		var centre: Vector3 = _probe_parent.position
		var offset: Vector3 = _probe_orbit * Vector3(cos(angle), 0.0, -sin(angle))
		# The dish looks along -Z, which is what looking_at() aims.
		probe.transform = Transform3D(
			Basis.looking_at(-offset, _probe_orbit.y).scaled(_probe_scale), centre + offset
		)


func _build_belt(belt: Dictionary) -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = int(belt["seed"])
	var models: Array = belt["models"]
	var periods: Array = belt["period_years"]
	for i: int in models.size():
		var scene: PackedScene = AssetLibrary.model(models[i])
		if scene == null:
			continue
		var group := Node3D.new()
		group.name = "Belt%d" % (belt_groups.size() + 1)
		add_child(group)
		var mesh: Mesh = _first_mesh(scene, belt["brightness"])
		@warning_ignore("integer_division")
		var per_sector: int = int(belt["count"]) / (models.size() * BELT_SECTORS)
		for sector: int in BELT_SECTORS:
			group.add_child(_belt_sector(mesh, belt, sector, per_sector, rng))
		belt_groups.append(group)
		_belt_periods.append(float(periods[i]) * DAYS_PER_YEAR)


func _belt_sector(
	mesh: Mesh, belt: Dictionary, sector: int, count: int, rng: RandomNumberGenerator
) -> MultiMeshInstance3D:
	var bounds: AABB = mesh.get_aabb()
	var rocks := MultiMesh.new()
	rocks.transform_format = MultiMesh.TRANSFORM_3D
	rocks.mesh = mesh
	rocks.instance_count = count
	for i: int in count:
		rocks.set_instance_transform(i, rock_transform(belt, sector, bounds, rng))
	var node := MultiMeshInstance3D.new()
	node.multimesh = rocks
	# The engine picks the detail for the size of the mesh and does not see that each rock is scaled
	# down, so without this it draws far too many triangles.
	node.lod_bias = float(belt["max_size"]) / bounds.get_longest_axis_size()
	node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return node


## A random place, attitude and size for one rock with the given mesh bounds.
static func rock_transform(
	belt: Dictionary, sector: int, bounds: AABB, rng: RandomNumberGenerator
) -> Transform3D:
	var angle: float = (sector + rng.randf()) / BELT_SECTORS * TAU
	# The mean of two random numbers is most often near the middle of the range.
	var share: float = (rng.randf() + rng.randf()) / 2.0
	var radius: float = lerpf(belt["inner_radius"], belt["outer_radius"], share)
	var height: float = rng.randfn(0.0, belt["height"])
	# Not evenly spread: small rocks outnumber the big ones.
	var size: float = lerpf(belt["min_size"], belt["max_size"], pow(rng.randf(), 1.5))
	var turn := Quaternion(
		Vector3(rng.randfn(), rng.randfn(), rng.randfn()).normalized(), rng.randf() * TAU
	)
	var basis := Basis(turn).scaled(Vector3.ONE * size / bounds.get_longest_axis_size())
	var place := Vector3(cos(angle) * radius, height, -sin(angle) * radius)
	return Transform3D(basis, place - basis * bounds.get_center())


func _build_probe(data: Dictionary, system: SolarSystem) -> void:
	var scene: PackedScene = AssetLibrary.model(data["model"])
	if scene == null:
		return
	probe = scene.instantiate() as Node3D
	probe.name = "Probe"
	add_child(probe)
	var length: float = 0.0
	for node: MeshInstance3D in probe.find_children("*", "MeshInstance3D", true, false):
		length = maxf(length, node.get_aabb().get_longest_axis_size())
		node.mesh = _prepared(node.mesh)
		node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_probe_scale = Vector3.ONE * float(data["length"]) / length
	_probe_parent = system.get_body(data["parent"])
	var tilt := Basis(Vector3.RIGHT, deg_to_rad(data["inclination_deg"]))
	_probe_orbit = Basis(Vector3.UP, deg_to_rad(data["node_deg"])) * tilt
	_probe_orbit *= float(data["orbit_radius"])
	_probe_rate = 1.0 / float(data["period_days"])
	_probe_cap = 1.0 / float(data["min_seconds_per_orbit"])


func _first_mesh(scene: PackedScene, brightness: float) -> Mesh:
	var model: Node = scene.instantiate()
	var nodes: Array[Node] = model.find_children("*", "MeshInstance3D", true, false)
	var mesh: Mesh = _prepared((nodes[0] as MeshInstance3D).mesh, brightness)
	model.free()
	return mesh


## A copy of an imported mesh whose materials suit this scene.
func _prepared(source: Mesh, brightness := 1.0) -> Mesh:
	var mesh := source.duplicate() as Mesh
	for i: int in mesh.get_surface_count():
		var material := mesh.surface_get_material(i).duplicate() as BaseMaterial3D
		material.albedo_color *= brightness
		material.metallic = minf(material.metallic, MAX_METALLIC)
		material.roughness = maxf(material.roughness, MIN_ROUGHNESS)
		material.albedo_texture = _with_mipmaps(material.albedo_texture)
		material.normal_texture = _with_mipmaps(material.normal_texture)
		material.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
		mesh.surface_set_material(i, material)
	return mesh


## Textures that stay embedded in a .glb are imported without mipmaps, and then they glitter on a
## rock that is a few pixels large.
func _with_mipmaps(texture: Texture2D) -> Texture2D:
	if texture == null:
		return null
	var image: Image = texture.get_image()
	if image.has_mipmaps():
		return texture
	image.generate_mipmaps()
	return ImageTexture.create_from_image(image)
