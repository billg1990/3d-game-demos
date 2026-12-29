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
## A foot this close to its lowest point (metres, for a 1.8 m figure) counts as planted.
const PLANTED_HEIGHT_M: float = 0.02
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


func _init(p_rig: RigShape) -> void:
	rig = p_rig
	var top: float = 0.0
	for position: Vector3 in rig.rest_positions:
		top = maxf(top, position.y)
	_planted_height = PLANTED_HEIGHT_M * top / 1.7


static func single(clip: Animation) -> Array[Dictionary]:
	return [{"clip": clip, "weight": 1.0, "offset": 0.0}]


## Model-space transform of the last bone in `chain` (see RigShape.chain_to) at `cycle` (0 to 1).
func chain_transform(mix: Array[Dictionary], cycle: float, chain: PackedInt32Array) -> Transform3D:
	var result: Transform3D = rig.to_model
	for bone: int in chain:
		var turn := Quaternion.IDENTITY
		var place := Vector3.ZERO
		var total: float = 0.0
		for layer: Dictionary in mix:
			var clip: Animation = layer.clip
			var weight: float = layer.weight
			if weight <= 0.0:
				continue
			# A mix is a set of loops, so its phase wraps; a plain clip may be read at its very end.
			var phase: float = cycle if mix.size() == 1 else fposmod(cycle + float(layer.offset), 1.0)
			var pose: Transform3D = _bone_pose(clip, phase * clip.length, bone)
			total += weight
			turn = pose.basis.get_rotation_quaternion() if total == weight \
					else turn.slerp(pose.basis.get_rotation_quaternion(), weight / total)
			place += pose.origin * weight
		result *= Transform3D(Basis(turn), place / maxf(total, 0.0001))
	return result


## Ground speed in m/s at which the planted feet of a gait stand still, when one cycle takes
## `cycle_s` seconds. 0 = unknown. A planted foot goes back at one steady speed, a landing or a
## leaving one at any speed, so this is the mean of the most common speeds and not of all.
func ground_speed(mix: Array[Dictionary], cycle_s: float) -> float:
	var speeds: PackedFloat32Array = []
	for velocity: Vector3 in _planted_velocities(mix, cycle_s):
		if velocity.z < 0.0:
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


## How fast planted feet slide over the ground, in m/s, when the body moves at `speed` m/s and one
## cycle takes `cycle_s`. "typical" is the median over all planted moments, "worst" the 90th
## percentile (feet that are just landing or leaving); both -1 when the rig has no feet.
func foot_slide(mix: Array[Dictionary], cycle_s: float, speed: float) -> Dictionary:
	var slides: PackedFloat32Array = []
	for velocity: Vector3 in _planted_velocities(mix, cycle_s):
		slides.append(Vector2(velocity.x, velocity.z + speed).length())
	if slides.is_empty():
		return {"typical": -1.0, "worst": -1.0}
	slides.sort()
	return {"typical": slides[slides.size() / 2], "worst": slides[slides.size() * 9 / 10]}


## Where in its cycle a gait is, in cycles (0 to 1): the phase of the main wave of "left foot ahead
## of right foot". Two gaits are in step when one is offset by the difference of their phases.
func stride_phase(clip: Animation) -> float:
	if not rig.has_feet():
		return 0.0
	var left: PackedInt32Array = rig.chain_to(rig.foot_left)
	var right: PackedInt32Array = rig.chain_to(rig.foot_right)
	var wave := Vector2.ZERO
	for i: int in SAMPLES:
		var cycle: float = float(i) / SAMPLES
		var lead: float = chain_transform(single(clip), cycle, left).origin.z \
				- chain_transform(single(clip), cycle, right).origin.z
		wave += Vector2.from_angle(TAU * cycle) * lead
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
		places.append(chain_transform(single(clip), float(i) / SAMPLES, chain) * tip)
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


## Velocities in m/s, in model space, of both feet at every sample in which they are planted.
func _planted_velocities(mix: Array[Dictionary], cycle_s: float) -> PackedVector3Array:
	var velocities: PackedVector3Array = []
	if not rig.has_feet() or mix.is_empty():
		return velocities
	for foot: int in [rig.foot_left, rig.foot_right]:
		var chain: PackedInt32Array = rig.chain_to(foot)
		var places: PackedVector3Array = []
		var lowest: float = INF
		for i: int in SAMPLES + 1:
			var place: Vector3 = chain_transform(mix, float(i) / SAMPLES, chain).origin
			places.append(place)
			lowest = minf(lowest, place.y)
		for i: int in SAMPLES:
			var next: Vector3 = places[i + 1]
			if maxf(places[i].y, next.y) <= lowest + _planted_height:
				velocities.append((next - places[i]) * SAMPLES / cycle_s)
	return velocities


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
