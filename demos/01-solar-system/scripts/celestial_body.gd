class_name CelestialBody
extends Node3D
## One star, planet or moon: its data, its motion and its visuals.
##
## Hierarchy: this node only moves, `Tilt` holds the spin axis (and the rings), `Spin` turns, and
## the surface mesh hangs off `Spin`. All meshes are unit spheres scaled to the radius, so shaders
## work in units of body radii.

const SURFACE_SHADER: Shader = preload("res://shaders/planet.gdshader")
const SUN_SHADER: Shader = preload("res://shaders/sun.gdshader")
const CORONA_SHADER: Shader = preload("res://shaders/corona.gdshader")
const ATMOSPHERE_SHADER: Shader = preload("res://shaders/atmosphere.gdshader")
const RINGS_SHADER: Shader = preload("res://shaders/rings.gdshader")
const FALLBACK_STYLES: Array[String] = ["rocky", "bands", "continents"]
const RING_SEGMENTS := 192

var id: String
var display_name: String
var kind: String
var radius: float
## The body this one orbits; null for the Sun.
var parent_body: CelestialBody
var hotkey: int
## The raw JSON entry, including the "info" facts.
var data: Dictionary
## Null for the Sun.
var orbit: KeplerOrbit
var orbit_path: OrbitPath

var _tilt: Node3D
var _spin: Node3D
var _surface: ShaderMaterial
var _spin_phase: float  # turns
var _spin_rate: float  # turns per simulated day
var _spin_phase_at_epoch: float
var _spin_cap: float  # turns per real second
var _tidally_locked: bool


func setup(entry: Dictionary, parent: CelestialBody, settings: Dictionary) -> void:
	data = entry
	id = entry["id"]
	display_name = entry["name"]
	kind = entry["kind"]
	hotkey = int(entry["hotkey"])
	parent_body = parent
	name = display_name
	var real: Dictionary = entry["real"]
	var scene: Dictionary = entry["scene"]
	radius = scene["radius"]

	if parent != null:
		orbit = KeplerOrbit.new(real, scene["orbit_radius"])
	_tidally_locked = real.get("tidally_locked", false)
	if not _tidally_locked:
		_spin_rate = 24.0 / float(real["rotation_hours"])
	_spin_phase_at_epoch = scene.get("rotation_at_epoch", 0.0)
	_spin_cap = settings["spin_cap_rev_per_second"]

	_tilt = Node3D.new()
	_tilt.name = "Tilt"
	_tilt.basis = _tilt_basis(real["obliquity_deg"], scene["axis_longitude_deg"])
	add_child(_tilt)
	_spin = Node3D.new()
	_spin.name = "Spin"
	_tilt.add_child(_spin)
	_build_visuals(entry["look"], settings)


func color() -> Color:
	var look: Dictionary = data["look"]
	return Color.html(look["color"])


## Moves the body to where it is on the given simulated day. The parent must be updated first.
func update_position(days: float) -> void:
	if orbit == null:
		return
	var e_anom: float = orbit.eccentric_anomaly_at(days)
	var offset: Vector3 = orbit.point_at(e_anom)
	position = parent_body.position + offset
	orbit_path.position = parent_body.position
	orbit_path.set_head(e_anom, offset)
	if _tidally_locked:
		# The texture's longitude 0 is on local -Z; aim it at the parent.
		var to_parent: Vector3 = _tilt.basis.inverse() * -offset
		_spin.rotation.y = atan2(-to_parent.x, -to_parent.z)


## Advances the spin by `sim_delta` simulated days, but never faster than the visual cap.
func advance_spin(sim_delta: float, real_delta: float) -> void:
	_spin_phase += minf(_spin_rate * sim_delta, _spin_cap * real_delta)
	_apply_spin()


## Sets the spin to its true phase on the given day, after a date jump.
func reset_spin(days: float) -> void:
	_spin_phase = _spin_phase_at_epoch + _spin_rate * days
	_apply_spin()


func _apply_spin() -> void:
	_spin_phase = fposmod(_spin_phase, 1.0)
	if not _tidally_locked:
		# The phase is measured from local +X, longitude 0 of the texture is on local -Z.
		_spin.rotation.y = _spin_phase * TAU - PI / 2.0


## Leans the orbit normal by the obliquity towards an ecliptic longitude.
func _tilt_basis(obliquity_deg: float, axis_longitude_deg: float) -> Basis:
	var normal: Vector3 = orbit.plane.y if orbit != null else Vector3.UP
	var longitude: float = deg_to_rad(axis_longitude_deg)
	var lean := Vector3(cos(longitude), 0.0, -sin(longitude))
	var hinge: Vector3 = normal.cross(lean).normalized()
	return Basis(hinge, deg_to_rad(obliquity_deg)) * Basis(Quaternion(Vector3.UP, normal))


func _build_visuals(look: Dictionary, settings: Dictionary) -> void:
	if kind == "star":
		_build_star(settings)
		return
	_surface = _shader_material(SURFACE_SHADER)
	_surface.set_shader_parameter("base_color", color())
	_surface.set_shader_parameter("second_color", Color.html(look["color2"]))
	_surface.set_shader_parameter("fallback_style", FALLBACK_STYLES.find(look["fallback"]))
	_surface.set_shader_parameter("noise_seed", float(hotkey) * 7.31)
	_set_texture(_surface, "albedo", AssetLibrary.texture(id + "_albedo.png"))
	_set_texture(_surface, "normal", AssetLibrary.texture(id + "_normal.png"))
	_set_texture(_surface, "clouds", AssetLibrary.texture(id + "_clouds.png"))
	_surface.set_shader_parameter("cloud_opacity", float(look.get("cloud_opacity", 1.0)))
	_set_texture(_surface, "night", AssetLibrary.texture(id + "_night.png"))
	_set_texture(_surface, "spec", AssetLibrary.texture(id + "_spec.png"))
	_surface.set_shader_parameter("ocean_glint", float(look.get("ocean_glint", 0.0)))
	_add_sphere(_spin, "Surface", 1.0, _surface)
	if look.has("rings"):
		_build_rings(look["rings"])
	if look.has("atmosphere"):
		_build_atmosphere(look["atmosphere"])


func _build_star(settings: Dictionary) -> void:
	var material: ShaderMaterial = _shader_material(SUN_SHADER)
	material.set_shader_parameter("brightness", settings["sun_surface_brightness"])
	_set_texture(material, "albedo", AssetLibrary.texture(id + "_albedo.png"))
	_add_sphere(_spin, "Surface", 1.0, material)

	var size: float = settings["corona_size"]
	var corona: ShaderMaterial = _shader_material(CORONA_SHADER)
	corona.set_shader_parameter("strength", settings["corona_strength"])
	corona.set_shader_parameter("size", size)
	var quad := QuadMesh.new()
	quad.size = Vector2.ONE * 2.0
	var node: MeshInstance3D = _add_mesh(self, "Corona", quad, size, corona)
	# The shader turns the quad to the camera, so its flat bounds would be culled wrongly.
	node.custom_aabb = AABB(-Vector3.ONE, Vector3.ONE * 2.0)


func _build_atmosphere(settings: Dictionary) -> void:
	var height: float = settings["height"]
	var material: ShaderMaterial = _shader_material(ATMOSPHERE_SHADER)
	material.set_shader_parameter("color", Color.html(settings["color"]))
	material.set_shader_parameter("strength", settings["strength"])
	material.set_shader_parameter("height", height)
	_add_sphere(self, "Atmosphere", 1.0 + height, material)


func _build_rings(settings: Dictionary) -> void:
	var inner: float = settings["inner_radii"]
	var outer: float = settings["outer_radii"]
	var texture: Texture2D = AssetLibrary.texture(id + "_ring.png")
	var material: ShaderMaterial = _shader_material(RINGS_SHADER)
	material.render_priority = 1  # over the atmosphere shell, which shares the same centre
	for target: ShaderMaterial in [material, _surface]:
		target.set_shader_parameter("ring_inner", inner)
		target.set_shader_parameter("ring_outer", outer)
		_set_texture(target, "ring", texture)
	material.set_shader_parameter("base_color", Color.html(settings["color"]))
	_surface.set_shader_parameter("ring_shadow", settings["shadow_strength"])
	_add_mesh(_tilt, "Rings", _annulus(inner, outer), 1.0, material)


## A flat ring in the XZ plane, UV.x running from the inner (0) to the outer edge (1).
## The outer vertices sit slightly outside the circle so that the polygon covers it; the shader
## trims the edge to the exact radius.
func _annulus(inner: float, outer: float) -> ArrayMesh:
	var cover: float = 1.002 / cos(PI / RING_SEGMENTS)
	var vertices := PackedVector3Array()
	var normals := PackedVector3Array()
	var uvs := PackedVector2Array()
	var indices := PackedInt32Array()
	for i: int in RING_SEGMENTS + 1:
		var turn: float = float(i) / RING_SEGMENTS
		var direction := Vector3(sin(turn * TAU), 0.0, cos(turn * TAU))
		vertices.append_array([direction * inner * 0.998, direction * outer * cover])
		normals.append_array([Vector3.UP, Vector3.UP])
		uvs.append_array([Vector2(0.0, turn), Vector2(1.0, turn)])
		if i < RING_SEGMENTS:
			var v: int = i * 2
			indices.append_array([v, v + 1, v + 2, v + 2, v + 1, v + 3])
	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = vertices
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_TEX_UV] = uvs
	arrays[Mesh.ARRAY_INDEX] = indices
	var result := ArrayMesh.new()
	result.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return result


func _add_sphere(
	parent: Node3D, node_name: String, scale_in_radii: float, material: ShaderMaterial
) -> void:
	var sphere := SphereMesh.new()
	sphere.radius = 1.0
	sphere.height = 2.0
	sphere.radial_segments = 128
	sphere.rings = 64
	_add_mesh(parent, node_name, sphere, scale_in_radii, material)


func _add_mesh(
	parent: Node3D, node_name: String, shape: Mesh, scale_in_radii: float, material: ShaderMaterial
) -> MeshInstance3D:
	var node := MeshInstance3D.new()
	node.name = node_name
	node.mesh = shape
	node.material_override = material
	node.scale = Vector3.ONE * radius * scale_in_radii
	node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(node)
	return node


func _shader_material(shader: Shader) -> ShaderMaterial:
	var material := ShaderMaterial.new()
	material.shader = shader
	return material


## Fills the uniform pair `<slot>_texture` / `has_<slot>`.
func _set_texture(material: ShaderMaterial, slot: String, texture: Texture2D) -> void:
	material.set_shader_parameter("has_" + slot, texture != null)
	if texture != null:
		material.set_shader_parameter(slot + "_texture", texture)
