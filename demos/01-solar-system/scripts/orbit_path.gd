class_name OrbitPath
extends MeshInstance3D
## Draws one orbit as a thin glowing trail. The mesh is a ribbon with both edges on the same
## curve; shaders/orbit_line.gdshader pushes the edges apart in screen space, which keeps the
## width constant in pixels at any distance.

const SEGMENTS := 512
const SHADER: Shader = preload("res://shaders/orbit_line.gdshader")

var _material: ShaderMaterial


func build(orbit: KeplerOrbit, body_radius: float, color: Color, settings: Dictionary) -> void:
	var vertices := PackedVector3Array()
	var tangents := PackedVector3Array()
	var uvs := PackedVector2Array()
	var indices := PackedInt32Array()
	for i: int in SEGMENTS + 1:
		var t: float = float(i) / SEGMENTS
		var point: Vector3 = orbit.point_at(t * TAU)
		var tangent: Vector3 = orbit.tangent_at(t * TAU)
		for side: float in [-1.0, 1.0]:
			vertices.append(point)
			tangents.append(tangent)
			uvs.append(Vector2(t, side))
		if i < SEGMENTS:
			var v: int = i * 2
			indices.append_array([v, v + 1, v + 2, v + 2, v + 1, v + 3])
	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = vertices
	# The normal slot carries the curve direction; the line is unshaded and needs no normal.
	arrays[Mesh.ARRAY_NORMAL] = tangents
	arrays[Mesh.ARRAY_TEX_UV] = uvs
	arrays[Mesh.ARRAY_INDEX] = indices
	var ribbon := ArrayMesh.new()
	ribbon.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	mesh = ribbon

	_material = ShaderMaterial.new()
	_material.shader = SHADER
	_material.render_priority = -1  # behind atmospheres and rings
	_material.set_shader_parameter("color", color)
	_material.set_shader_parameter("width_px", settings["orbit_line_width_px"])
	_material.set_shader_parameter("opacity", settings["orbit_line_opacity"])
	_material.set_shader_parameter("body_radius", body_radius)
	material_override = _material
	cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF


## Moves the bright head of the trail to the body.
func set_head(e_anom: float, body_offset: Vector3) -> void:
	_material.set_shader_parameter("head", e_anom / TAU)
	_material.set_shader_parameter("body_offset", body_offset)
