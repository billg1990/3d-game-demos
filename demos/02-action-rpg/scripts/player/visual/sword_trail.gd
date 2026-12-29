class_name SwordTrail
extends MeshInstance3D
## The sweep of light a fast blade leaves behind, in one mesh of two parts:
## - the blade's ribbon, through the places where the blade was during the last LIFE_S seconds. It is
##   broad when the swing is seen from the side or from above;
## - a band along the path of the tip that the shader turns towards the camera. A flat cut seen from
##   behind shows its ribbon edge-on, and the band is what remains of the sweep.
## CharacterVisual adds one sample per drawn frame; the sweep bends between samples, so a swing that
## covers half a metre per frame still draws an arc.

## How long a piece of the ribbon stays visible, in seconds.
const LIFE_S: float = 0.16
## The ribbon gets one cross-section per this many degrees of blade turn or metres of tip travel.
const DEGREES_PER_SECTION: float = 4.0
const METRES_PER_SECTION: float = 0.08
const SECTIONS_MAX: int = 24
## Width of the band in metres, at the blade and at the old end, soft edges included.
const BAND_NEW_M: float = 0.40
const BAND_OLD_M: float = 0.16
## The band runs out to a point over this many metres at the blade and at the old end.
const POINT_NEW_M: float = 0.2
const POINT_OLD_M: float = 0.35
## Until the tip has travelled this many metres, pieces of the band whose path points at the camera stay
## narrow. A full-width band on such a short path looked like a small upright flag on the sword. A long
## sweep keeps its full width everywhere, or cuts made towards the camera would hardly show.
const GROWN_M: float = 0.9
## Sine of the angle between path and view at which a young band begins, and has its full width.
const TURNED: Vector2 = Vector2(0.2, 0.7)
## The middle of the band lies this far below the tip of the blade.
const BAND_INSET_M: float = 0.14
## The soft edges of the band take up this share of its width: what is left counts as visible.
const BAND_VISIBLE: float = 0.6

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
	extra_cull_margin = BAND_NEW_M  # the shader moves the band's edges
	var material := ShaderMaterial.new()
	material.shader = preload("res://shaders/sword_trail.gdshader")
	material.set_shader_parameter(&"band_width", Vector2(BAND_NEW_M, BAND_OLD_M))
	material.set_shader_parameter(&"turned", TURNED)
	material_override = material
	# An invisible sweep from the start lets the engine compile the shader now and not in the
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
	_mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, build_mesh(sections(samples, now)))


## One cross-section of the sweep.
class Section:
	var guard: Vector3
	var tip: Vector3
	## Direction in which the tip moves there, a unit vector.
	var way := Vector3.UP
	## 0 at the blade, 1 where the sweep has faded out.
	var age: float
	var strength: float
	## 0 at the two points in which the band ends, 1 where it has its full width.
	var taper: float = 1.0
	## 0 at the start of a cut, 1 once the sweep is GROWN_M long; the same for all sections.
	var growth: float = 1.0

	func band_middle() -> Vector3:
		return tip + (guard - tip).normalized() * BAND_INSET_M

	func band_width() -> float:
		return lerpf(BAND_NEW_M, BAND_OLD_M, age) * taper


## The cross-sections of the sweep, oldest first.
static func sections(samples: Array[Sample], now: float) -> Array[Section]:
	var result: Array[Section] = []
	for i: int in samples.size():
		var from: Sample = samples[i]
		var last: bool = i == samples.size() - 1
		var to: Sample = from if last else samples[i + 1]
		# The neighbours outside this piece give the bend at its two ends (Catmull-Rom).
		var before: Sample = samples[maxi(i - 1, 0)]
		var after: Sample = samples[mini(i + 2, samples.size() - 1)]
		var pieces: int = 1 if last else _sections(from, to)
		for piece: int in pieces:
			var share: float = float(piece) / pieces
			var section := Section.new()
			section.guard = from.guard.cubic_interpolate(to.guard, before.guard, after.guard, share)
			var blade: Vector3 = (from.tip - from.guard).cubic_interpolate(
					to.tip - to.guard, before.tip - before.guard, after.tip - after.guard, share)
			# The curve cuts the corner a little; the blade does not get shorter.
			var length: float = lerpf(from.guard.distance_to(from.tip), to.guard.distance_to(to.tip), share)
			section.tip = section.guard + blade.normalized() * length
			section.age = clampf((now - lerpf(from.time, to.time, share)) / LIFE_S, 0.0, 1.0)
			section.strength = lerpf(from.strength, to.strength, share)
			result.append(section)
	for i: int in result.size():
		var step: Vector3 = result[mini(i + 1, result.size() - 1)].band_middle() - result[maxi(i - 1, 0)].band_middle()
		if step.length() > 0.0001:
			result[i].way = step.normalized()
	_sharpen_ends(result)
	return result


static func _sharpen_ends(all: Array[Section]) -> void:
	var travel: PackedFloat32Array = [0.0]
	for i: int in range(1, all.size()):
		travel.append(travel[-1] + all[i].tip.distance_to(all[i - 1].tip))
	for i: int in all.size():
		all[i].growth = smoothstep(0.0, GROWN_M, travel[-1])
		all[i].taper = minf(smoothstep(0.0, POINT_OLD_M, travel[i]), smoothstep(0.0, POINT_NEW_M, travel[-1] - travel[i]))


## Mesh arrays with four vertices per section: guard, tip, and the band's two edges, which both lie on
## its middle line until the shader parts them. UV.x: age. UV.y: 0 at the guard, 1 at the tip; in the
## band 0 and 1 are its edges. UV2: (which way the edge goes and how far, or 0 in the ribbon; 1 in the band).
static func build_mesh(all: Array[Section]) -> Array:
	var vertices: PackedVector3Array = []
	var normals: PackedVector3Array = []
	var uvs: PackedVector2Array = []
	var parts: PackedVector2Array = []
	var colors: PackedColorArray = []
	var indices: PackedInt32Array = []
	for i: int in all.size():
		var section: Section = all[i]
		vertices.append_array([section.guard, section.tip, section.band_middle(), section.band_middle()])
		uvs.append_array([Vector2(section.age, 0.0), Vector2(section.age, 1.0), Vector2(section.age, 0.0), Vector2(section.age, 1.0)])
		var spread: float = section.taper
		parts.append_array([Vector2.ZERO, Vector2.ZERO, Vector2(-spread, 1.0), Vector2(spread, 1.0)])
		for corner: int in 4:
			normals.append(section.way)
			colors.append(Color(section.growth, 1.0, 1.0, section.strength))
		if i > 0:
			for first: int in [i * 4 - 4, i * 4 - 2]:
				indices.append_array([first, first + 1, first + 4, first + 1, first + 5, first + 4])
	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = vertices
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_TEX_UV] = uvs
	arrays[Mesh.ARRAY_TEX_UV2] = parts
	arrays[Mesh.ARRAY_COLOR] = colors
	arrays[Mesh.ARRAY_INDEX] = indices
	return arrays


## How broad the sweep looks at a section, as a share of the picture's height, for a camera with a
## vertical field of view of `fov_deg`: across its path on the screen, soft edges not counted. For
## tests; it repeats what the shader does with the band.
static func seen_width(section: Section, camera: Transform3D, fov_deg: float) -> float:
	var middle: Vector3 = section.band_middle()
	var side: Vector3 = section.way.cross((camera.origin - middle).normalized())
	side = side.normalized() * lerpf(smoothstep(TURNED.x, TURNED.y, side.length()), 1.0, section.growth) * section.band_width() * 0.5 * BAND_VISIBLE
	var across: Vector2 = _on_screen(middle + side, camera, fov_deg) - _on_screen(middle - side, camera, fov_deg)
	var band: float = across.length()
	if band < 0.00001:
		return 0.0
	across /= band
	var ribbon: float = absf((_on_screen(section.tip, camera, fov_deg) - _on_screen(section.guard, camera, fov_deg)).dot(across))
	return maxf(band, ribbon * 0.7)  # the ribbon has faded out towards the guard


## Where a point is on the screen, in units of the picture's height.
static func _on_screen(point: Vector3, camera: Transform3D, fov_deg: float) -> Vector2:
	var local: Vector3 = camera.affine_inverse() * point
	return Vector2(local.x, local.y) / (-local.z * 2.0 * tan(deg_to_rad(fov_deg) * 0.5))


static func _sections(from: Sample, to: Sample) -> int:
	var turn: float = rad_to_deg((from.tip - from.guard).angle_to(to.tip - to.guard))
	var travel: float = from.tip.distance_to(to.tip)
	return clampi(ceili(maxf(turn / DEGREES_PER_SECTION, travel / METRES_PER_SECTION)), 1, SECTIONS_MAX)
