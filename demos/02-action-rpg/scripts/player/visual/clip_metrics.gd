class_name ClipMetrics
extends RefCounted
## Measures animation clips of a character it has never seen: how fast the ground must pass under a
## walk so that the feet do not slide, when a sword cuts, whether a loop closes. Pure arithmetic on
## the clip's tracks and the skeleton's rest pose (forward kinematics); nothing has to be in a scene
## tree or drawn.
##
## Several functions take a "mix": an Array of layers, each {"clip": Animation, "weight": float,
## "offset": float}, played in phase over one cycle (offset in cycles). One layer is a plain clip;
## two are what a blend space shows between two gaits.

## Samples per cycle.
const SAMPLES: int = 60
## A sole this close to the ground (metres, for a 1.8 m figure) counts as planted.
const PLANTED_HEIGHT_M: float = 0.03
## A planted foot's speed may be this far off the ground's (share of it) before the moment counts as
## landing or leaving and not as standing.
const STANDING_SHARE: float = 0.25
## Foot speeds within this factor of each other count as the same speed.
const SAME_SPEED: float = 1.25
## The blade cuts while its tip moves faster than this share of its top speed in the clip.
const CUT_SPEED_SHARE: float = 0.5
## The hit window is kept within these lengths, in seconds.
const HIT_WINDOW_MIN_S: float = 0.1
const HIT_WINDOW_MAX_S: float = 0.35

var rig: RigShape
var _planted_height: float
## Animation -> [rotation track per bone, position track per bone], -1 where there is none.
var _tracks: Dictionary[Animation, Array] = {}
## [clip, offset, last bone] -> [turns, places]: local poses of a chain of bones at every sample.
## Mixing the same two gaits at five shares would otherwise read the same keys five times.
var _sampled: Dictionary[Array, Array] = {}


func _init(p_rig: RigShape) -> void:
	rig = p_rig
	var top: float = 0.0
	for position: Vector3 in rig.rest_positions:
		top = maxf(top, position.y)
	_planted_height = PLANTED_HEIGHT_M * top / 1.7


static func single(clip: Animation) -> Array[Dictionary]:
	return [{"clip": clip, "weight": 1.0, "offset": 0.0}]


## Model-space transform of the last bone in `chain` (see RigShape.chain_to) at `cycle` (0 to 1).
func chain_transform(clip: Animation, cycle: float, chain: PackedInt32Array) -> Transform3D:
	var result: Transform3D = rig.to_model
	for bone: int in chain:
		result *= _bone_pose(clip, cycle * clip.length, bone)
	return result


## Ground speed in m/s at which the planted feet of a gait stand still, when one cycle takes
## `cycle_s` seconds. 0 = unknown. A planted foot goes back at one steady speed, a landing or a
## leaving one at any speed, so this is the mean of the most common speeds and not of all.
func ground_speed(mix: Array[Dictionary], cycle_s: float) -> float:
	var speeds: PackedFloat32Array = []
	for foot: PackedVector3Array in _sole_velocities(mix, cycle_s):
		for velocity: Vector3 in foot:
			if velocity.is_finite() and velocity.z < 0.0:
				speeds.append(-velocity.z)
	speeds.sort()
	var first: int = 0
	var best: PackedFloat32Array = []
	for last: int in speeds.size():
		while speeds[first] * SAME_SPEED < speeds[last]:
			first += 1
		if last - first + 1 > best.size():
			best = speeds.slice(first, last + 1)
	return _mean(best)


## How far planted feet slide over the ground when the body moves at `speed` m/s and one cycle takes
## `cycle_s`. "typical" is the median over all planted moments in m/s, "worst" the 90th percentile (feet
## that are just landing or leaving); "step_cm" is what the eye sees: how far the foot has drifted
## between setting down flat and leaving, for the worst step of the cycle. -1 when nothing is known.
func foot_slide(mix: Array[Dictionary], cycle_s: float, speed: float) -> Dictionary:
	var slides: PackedFloat32Array = []
	var step_m: float = -1.0
	for foot: PackedVector3Array in _sole_velocities(mix, cycle_s):
		for velocity: Vector3 in foot:
			if velocity.is_finite():
				slides.append(Vector2(velocity.x, velocity.z + speed).length())
		step_m = maxf(step_m, _worst_drift(foot, cycle_s / SAMPLES, speed))
	if slides.is_empty():
		return {"typical": -1.0, "worst": -1.0, "step_cm": -1.0}
	slides.sort()
	return {"typical": slides[slides.size() / 2], "worst": slides[slides.size() * 9 / 10], "step_cm": maxf(step_m * 100.0, -1.0)}


## The largest distance in metres by which a foot drifts during one stand. -1 when it never stands.
func _worst_drift(foot: PackedVector3Array, step_s: float, speed: float) -> float:
	var stands: PackedByteArray = []
	for velocity: Vector3 in foot:
		stands.append(int(velocity.is_finite() and absf(velocity.z + speed) < STANDING_SHARE * speed))
	var start: int = stands.find(0)
	if start < 0 or not 1 in stands:
		start = 0
	var worst: float = -1.0
	var drift := Vector2.ZERO
	var count: int = 0
	for i: int in range(start, start + foot.size() + 1):
		var at: int = i % foot.size()
		if stands[at] == 1 and i < start + foot.size():
			drift += Vector2(foot[at].x, foot[at].z + speed) * step_s
			count += 1
		else:
			if count > 1:
				worst = maxf(worst, drift.length())
			drift = Vector2.ZERO
			count = 0
	return worst


## Where in its cycle a gait is, in cycles (0 to 1): the phase of the main wave of "left foot ahead
## of right foot". Two gaits are in step when one is offset by the difference of their phases.
func stride_phase(clip: Animation) -> float:
	if not rig.has_feet():
		return 0.0
	var left: Array[Transform3D] = _foot_places(single(clip), rig.foot_left)
	var right: Array[Transform3D] = _foot_places(single(clip), rig.foot_right)
	var wave := Vector2.ZERO
	for i: int in SAMPLES:
		wave += Vector2.from_angle(TAU * i / SAMPLES) * (left[i].origin.z - right[i].origin.z)
	return fposmod(wave.angle() / TAU, 1.0)


## How well a loop closes. "wrap_deg": the largest turn of any bone between the last and the first
## pose (0 for a clip whose last key repeats the first). "step_deg": the largest turn of any bone in
## an ordinary frame (1/30 s). A wrap much larger than a step is a visible hitch.
func loop_error(clip: Animation) -> Dictionary:
	var frames: int = maxi(1, roundi(clip.length * 30.0))
	var step: float = 0.0
	var wrap: float = 0.0
	for bone: int in rig.skeleton.get_bone_count():
		var first: Quaternion = _bone_pose(clip, 0.0, bone).basis.get_rotation_quaternion()
		var before: Quaternion = first
		for frame: int in range(1, frames + 1):
			var now: Quaternion = _bone_pose(clip, clip.length * frame / frames, bone).basis.get_rotation_quaternion()
			step = maxf(step, before.angle_to(now))
			before = now
		wrap = maxf(wrap, before.angle_to(first))
	return {"wrap_deg": rad_to_deg(wrap), "step_deg": rad_to_deg(step)}


## Speed of a point on the weapon bone (`tip`, in the bone's space) through a clip: SAMPLES + 1
## values in m/s, evenly spaced over the clip. Empty when the rig has no weapon bone.
func tip_speeds(clip: Animation, tip: Vector3) -> PackedFloat32Array:
	var speeds: PackedFloat32Array = []
	if rig.weapon < 0:
		return speeds
	var chain: PackedInt32Array = rig.chain_to(rig.weapon)
	var places: PackedVector3Array = []
	for i: int in SAMPLES + 1:
		places.append(chain_transform(clip, float(i) / SAMPLES, chain) * tip)
	var step_s: float = clip.length / SAMPLES
	for i: int in SAMPLES + 1:
		var low: int = maxi(i - 1, 0)
		var high: int = mini(i + 1, SAMPLES)
		speeds.append(places[low].distance_to(places[high]) / (step_s * (high - low)))
	return speeds


## The part of an attack in which the blade cuts: the stretch around the tip's top speed. Returns
## {"hit_start", "hit_end"} in seconds and "top_speed" in m/s; empty when it cannot be measured.
func hit_window(clip: Animation, tip: Vector3) -> Dictionary:
	var speeds: PackedFloat32Array = tip_speeds(clip, tip)
	if speeds.is_empty():
		return {}
	var peak: int = 0
	for i: int in speeds.size():
		if speeds[i] > speeds[peak]:
			peak = i
	if speeds[peak] < 1.0:
		return {}
	var step_s: float = clip.length / SAMPLES
	var first: int = peak
	var last: int = peak
	while first > 0 and speeds[first - 1] >= speeds[peak] * CUT_SPEED_SHARE:
		first -= 1
	while last < SAMPLES and speeds[last + 1] >= speeds[peak] * CUT_SPEED_SHARE:
		last += 1
	var middle: float = (first + last) * 0.5 * step_s
	var half: float = clampf((last - first) * step_s, HIT_WINDOW_MIN_S, HIT_WINDOW_MAX_S) * 0.5
	return {
		"hit_start": maxf(middle - half, 0.0),
		"hit_end": minf(middle + half, clip.length),
		"top_speed": speeds[peak],
	}


## For each foot the velocity in m/s, in model space, of the point of the sole that carries it, at every
## sample; Vector3.INF while the foot is in the air. Empty when the rig has no feet.
func _sole_velocities(mix: Array[Dictionary], cycle_s: float) -> Array[PackedVector3Array]:
	var velocities: Array[PackedVector3Array] = []
	if not rig.has_feet() or mix.is_empty():
		return velocities
	velocities.append(_carrier_velocities(mix, cycle_s, rig.foot_left, rig.sole_left))
	velocities.append(_carrier_velocities(mix, cycle_s, rig.foot_right, rig.sole_right))
	return velocities


func _carrier_velocities(mix: Array[Dictionary], cycle_s: float, foot: int, sole: Array[Array]) -> PackedVector3Array:
	var ends: Dictionary[int, Array] = {}
	for point: Array in sole:
		if not ends.has(point[0]):
			ends[point[0]] = _foot_places(mix, point[0])
	var tracks: Array[PackedVector3Array] = []
	var heights: PackedFloat32Array = []
	heights.resize(SAMPLES + 1)
	heights.fill(INF)
	for point: Array in sole:
		var track: PackedVector3Array = []
		for i: int in SAMPLES + 1:
			var place: Vector3 = (ends[point[0]][i] as Transform3D) * (point[1] as Vector3)
			track.append(place)
			heights[i] = minf(heights[i], place.y)
		tracks.append(track)
	# The ground is y = 0, or higher when the whole clip floats. (Heels that sink a little must not
	# make the flat foot count as lifted.) A bare bone has its own height above the ground.
	var sorted: PackedFloat32Array = heights.duplicate()
	sorted.sort()
	var ground: float = maxf(0.0, sorted[SAMPLES / 20]) if sole.size() > 1 else sorted[0]
	var velocities: PackedVector3Array = []
	for i: int in SAMPLES:
		if maxf(heights[i], heights[i + 1]) > ground + _planted_height:
			velocities.append(Vector3.INF)
			continue
		var carrier: PackedVector3Array = tracks[0]
		for track: PackedVector3Array in tracks:
			if track[i].y + track[i + 1].y < carrier[i].y + carrier[i + 1].y:
				carrier = track
		velocities.append((carrier[i + 1] - carrier[i]) * SAMPLES / cycle_s)
	return velocities


## Model-space transforms of a bone at every sample of a mix (SAMPLES + 1 of them).
func _foot_places(mix: Array[Dictionary], bone: int) -> Array[Transform3D]:
	var chain: PackedInt32Array = rig.chain_to(bone)
	var layers: Array[Array] = []
	var total: float = 0.0
	for layer: Dictionary in mix:
		if layer.weight > 0.0:
			layers.append([_sample_chain(layer.clip, layer.offset, chain), layer.weight])
			total += layer.weight
	var places: Array[Transform3D] = []
	for i: int in SAMPLES + 1:
		var result: Transform3D = rig.to_model
		for link: int in range(i * chain.size(), (i + 1) * chain.size()):
			var turn: Quaternion = layers[0][0][0][link]
			var place: Vector3 = layers[0][0][1][link] * (layers[0][1] / total)
			var so_far: float = layers[0][1]
			for k: int in range(1, layers.size()):
				so_far += layers[k][1]
				turn = turn.slerp(layers[k][0][0][link], layers[k][1] / so_far)
				place += layers[k][0][1][link] * (layers[k][1] / total)
			result *= Transform3D(Basis(turn), place)
		places.append(result)
	return places


## Local poses of `chain` at every sample of a clip that runs `offset` cycles ahead.
func _sample_chain(clip: Animation, offset: float, chain: PackedInt32Array) -> Array:
	var key: Array = [clip, offset, chain[-1]]
	if not _sampled.has(key):
		var turns: Array[Quaternion] = []
		var places: PackedVector3Array = []
		for i: int in SAMPLES + 1:
			# A shifted clip is a loop, so its phase wraps; a plain one is read to its very end.
			var phase: float = float(i) / SAMPLES if offset == 0.0 else fposmod(float(i) / SAMPLES + offset, 1.0)
			for bone: int in chain:
				var pose: Transform3D = _bone_pose(clip, phase * clip.length, bone)
				turns.append(pose.basis.get_rotation_quaternion())
				places.append(pose.origin)
		_sampled[key] = [turns, places]
	return _sampled[key]


## Local pose of a bone: what the clip says, or the rest pose where it has no track.
func _bone_pose(clip: Animation, time: float, bone: int) -> Transform3D:
	if not _tracks.has(clip):
		_tracks[clip] = _find_tracks(clip)
	var turns: PackedInt32Array = _tracks[clip][0]
	var places: PackedInt32Array = _tracks[clip][1]
	var pose: Transform3D = rig.skeleton.get_bone_rest(bone)
	if turns[bone] >= 0:
		pose.basis = Basis(clip.rotation_track_interpolate(turns[bone], time))
	if places[bone] >= 0:
		pose.origin = clip.position_track_interpolate(places[bone], time)
	return pose


func _find_tracks(clip: Animation) -> Array:
	var turns: PackedInt32Array = []
	var places: PackedInt32Array = []
	turns.resize(rig.skeleton.get_bone_count())
	turns.fill(-1)
	places = turns.duplicate()
	for track: int in clip.get_track_count():
		var bone: int = rig.skeleton.find_bone(clip.track_get_path(track).get_concatenated_subnames())
		if bone < 0:
			continue
		match clip.track_get_type(track):
			Animation.TYPE_ROTATION_3D:
				turns[bone] = track
			Animation.TYPE_POSITION_3D:
				places[bone] = track
	return [turns, places]


static func _mean(values: PackedFloat32Array) -> float:
	if values.is_empty():
		return 0.0
	var sum: float = 0.0
	for value: float in values:
		sum += value
	return sum / values.size()
