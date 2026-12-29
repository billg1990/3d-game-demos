class_name SwordTrail
extends MeshInstance3D
## The streak of light a fast blade leaves behind: a ribbon through the places where the blade was
## during the last LIFE_S seconds. CharacterVisual adds one sample per drawn frame; the ribbon bends
## between samples, so a swing that covers half a metre per frame still draws an arc.

## How long a piece of the ribbon stays visible, in seconds.
const LIFE_S: float = 0.16
## The ribbon gets one cross-section per this many degrees of blade turn or metres of tip travel.
const DEGREES_PER_SECTION: float = 4.0
const METRES_PER_SECTION: float = 0.08
const SECTIONS_MAX: int = 24

## One sample of the blade: where its guard and tip were, when, and how bright the streak is (0-1).
class Sample:
	var guard: Vector3
	var tip: Vector3
	var time: float
	var strength: float

	func _init(p_guard: Vector3, p_tip: Vector3, p_time: float, p_strength: float) -> void:
		guard = p_guard
		tip = p_tip
		time = p_time
		strength = p_strength


var _samples: Array[Sample] = []
var _mesh := ArrayMesh.new()


func _init() -> void:
	name = "SwordTrail"
	mesh = _mesh
	# The ribbon is made of world positions and changes every drawn frame.
	top_level = true
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	gi_mode = GeometryInstance3D.GI_MODE_DISABLED
	var material := ShaderMaterial.new()
	material.shader = preload("res://shaders/sword_trail.gdshader")
	material_override = material
	# An invisible ribbon from the start lets the engine compile the shader now and not in the
	# middle of the first swing.
	_draw([Sample.new(Vector3.ZERO, Vector3.UP, 0.0, 0.0), Sample.new(Vector3.RIGHT, Vector3.UP, 0.0, 0.0)], 0.0)


## Call once per drawn frame, with the blade's drawn position in world space.
func add_sample(guard: Vector3, tip: Vector3, time: float, strength: float) -> void:
	if strength <= 0.0 and _samples.is_empty():
		return
	_samples.append(Sample.new(guard, tip, time, strength))
	while not _samples.is_empty() and time - _samples[0].time > LIFE_S:
		_samples.remove_at(0)
	if _samples.all(func(sample: Sample) -> bool: return sample.strength <= 0.0):
		_samples.clear()
	_draw(_samples, time)


func clear() -> void:
	_samples.clear()
	_mesh.clear_surfaces()


func _draw(samples: Array[Sample], now: float) -> void:
	_mesh.clear_surfaces()
	if samples.size() < 2:
		return
	var strip: Dictionary = build_strip(samples, now)
	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = strip.vertices
	arrays[Mesh.ARRAY_TEX_UV] = strip.uvs
	arrays[Mesh.ARRAY_COLOR] = strip.colors
	_mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLE_STRIP, arrays)


## The ribbon as a triangle strip: two vertices (guard, tip) per cross-section, oldest first.
## uv.x is the age (0 new, 1 gone), uv.y runs from the guard (0) to the tip (1), and the colour's
## alpha is the brightness.
static func build_strip(samples: Array[Sample], now: float) -> Dictionary:
	var vertices: PackedVector3Array = []
	var uvs: PackedVector2Array = []
	var colors: PackedColorArray = []
	for i: int in samples.size():
		var from: Sample = samples[i]
		var last: bool = i == samples.size() - 1
		var to: Sample = from if last else samples[i + 1]
		# The neighbours outside this piece give the bend at its two ends (Catmull-Rom).
		var before: Sample = samples[maxi(i - 1, 0)]
		var after: Sample = samples[mini(i + 2, samples.size() - 1)]
		var sections: int = 1 if last else _sections(from, to)
		for section: int in sections:
			var share: float = float(section) / sections
			var guard: Vector3 = from.guard.cubic_interpolate(to.guard, before.guard, after.guard, share)
			var blade: Vector3 = (from.tip - from.guard).cubic_interpolate(
					to.tip - to.guard, before.tip - before.guard, after.tip - after.guard, share)
			# The curve cuts the corner a little; the blade does not get shorter.
			var length: float = lerpf(from.guard.distance_to(from.tip), to.guard.distance_to(to.tip), share)
			vertices.append(guard)
			vertices.append(guard + blade.normalized() * length)
			var age: float = clampf((now - lerpf(from.time, to.time, share)) / LIFE_S, 0.0, 1.0)
			uvs.append(Vector2(age, 0.0))
			uvs.append(Vector2(age, 1.0))
			var color := Color(1.0, 1.0, 1.0, lerpf(from.strength, to.strength, share))
			colors.append(color)
			colors.append(color)
	return {"vertices": vertices, "uvs": uvs, "colors": colors}


static func _sections(from: Sample, to: Sample) -> int:
	var turn: float = rad_to_deg((from.tip - from.guard).angle_to(to.tip - to.guard))
	var travel: float = from.tip.distance_to(to.tip)
	return clampi(ceili(maxf(turn / DEGREES_PER_SECTION, travel / METRES_PER_SECTION)), 1, SECTIONS_MAX)
