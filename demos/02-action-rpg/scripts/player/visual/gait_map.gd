class_name GaitMap
extends RefCounted
## Turns a ground speed into legs that do not slide: which gaits to mix and how fast to step.
##
## The gaits (walk, run, sprint) sit on the speed axis at the speed at which their planted feet
## stand still. Between two of them the animation graph mixes their poses in step; how far such a
## mixed step carries the body is measured, because it is not simply the average of the two.

## The slowest gait is played slower, down to this share of its own speed, before the graph mixes in the
## idle: a slow step keeps the feet planted, a step mixed with standing drags them.
const SLOWEST_RATE: float = 0.7
## Used when neither a sidecar nor the clip says how fast a gait is, in m/s.
const DEFAULT_SPEEDS: Dictionary[StringName, float] = {&"walk": 1.3, &"run": 3.3, &"sprint": 5.5}
## Measured mixes between two neighbouring gaits, ends included.
const STEPS: int = 5

## The gaits the model has, slowest first.
var gaits: Array[StringName] = []
## Gait -> natural ground speed in m/s.
var speeds: Dictionary[StringName, float] = {}
## Gait -> offset in cycles that brings it in step with the slowest gait.
var offsets: Dictionary[StringName, float] = {}
## Length in seconds of the common cycle all gaits are stretched to: that of the slowest gait.
var cycle_s: float = 1.0
## Gait -> "sidecar", "measured" or "default", for the metrics table.
var sources: Dictionary[StringName, String] = {}

## Speeds and, for each, the distance one cycle covers in metres.
var _knots: PackedFloat32Array = []
var _strides: PackedFloat32Array = []


## `clips`: gait -> Animation, for the gaits the model has. `known`: speeds from a sidecar.
func _init(metrics: ClipMetrics, clips: Dictionary[StringName, Animation], known: Dictionary[StringName, float]) -> void:
	for gait: StringName in [&"walk", &"run", &"sprint"]:
		if clips.has(gait):
			var measured: float = 0.0
			if not known.has(gait):
				measured = metrics.ground_speed(ClipMetrics.single(clips[gait]), clips[gait].length)
			sources[gait] = "sidecar" if known.has(gait) else ("measured" if measured > 0.3 else "default")
			match sources[gait]:
				"sidecar":
					speeds[gait] = known[gait]
				"measured":
					speeds[gait] = measured
				"default":
					speeds[gait] = DEFAULT_SPEEDS[gait]
			# A run that is slower than the walk would turn the axis round: leave it out.
			if gaits.is_empty() or speeds[gait] > speeds[gaits[-1]] + 0.2:
				gaits.append(gait)
	if gaits.is_empty():
		return
	cycle_s = clips[gaits[0]].length
	var first_phase: float = metrics.stride_phase(clips[gaits[0]])
	for gait: StringName in gaits:
		offsets[gait] = fposmod(metrics.stride_phase(clips[gait]) - first_phase, 1.0)
	_knots.append(speeds[gaits[0]])
	_strides.append(speeds[gaits[0]] * cycle_s)
	for i: int in gaits.size() - 1:
		_measure_between(metrics, clips, gaits[i], gaits[i + 1])


## The layers a blend position shows, for ClipMetrics.
func mix_at(speed: float, clips: Dictionary[StringName, Animation]) -> Array[Dictionary]:
	var last: int = gaits.size() - 1
	var share: float = blend_position(speed) / speeds[gaits[0]]
	if share < 1.0 and clips.has(&"idle"):
		var mix: Array[Dictionary] = ClipMetrics.single(clips[gaits[0]])
		mix[0].weight = share
		mix.append({"clip": clips[&"idle"], "weight": 1.0 - share, "offset": 0.0})
		return mix
	if speed <= speeds[gaits[0]] or last == 0:
		return ClipMetrics.single(clips[gaits[0]])
	for i: int in last:
		if speed < speeds[gaits[i + 1]]:
			return _mix(clips, gaits[i], gaits[i + 1], inverse_lerp(speeds[gaits[i]], speeds[gaits[i + 1]], speed))
	return ClipMetrics.single(clips[gaits[last]])


## Where on the speed axis of the blend space (idle at 0, each gait at its own speed) to look for the
## legs that suit a ground speed.
func blend_position(speed: float) -> float:
	var slowest: float = speeds[gaits[0]]
	return speed if speed >= slowest else minf(speed / SLOWEST_RATE, slowest)


## Seconds one cycle takes when the feet of the mix at `speed` do not slide.
func natural_cycle(speed: float) -> float:
	if speed < _knots[0]:
		return _strides[0] / maxf(speed, _knots[0] * SLOWEST_RATE)
	var at: float = minf(speed, _knots[-1])
	for i: int in _knots.size() - 1:
		if at <= _knots[i + 1]:
			var share: float = inverse_lerp(_knots[i], _knots[i + 1], at)
			return lerpf(_strides[i], _strides[i + 1], share) / at
	return _strides[-1] / at


func top_speed() -> float:
	return speeds[gaits[-1]] if not gaits.is_empty() else DEFAULT_SPEEDS[&"run"]


func _measure_between(metrics: ClipMetrics, clips: Dictionary[StringName, Animation], slow: StringName, fast: StringName) -> void:
	# What the ends should cover, against what is measured there: a sidecar may know better.
	var slow_stride: float = speeds[slow] * clips[slow].length
	var fast_stride: float = speeds[fast] * clips[fast].length
	var slow_measured: float = metrics.ground_speed(_mix(clips, slow, fast, 0.0), 1.0)
	var fast_measured: float = metrics.ground_speed(_mix(clips, slow, fast, 1.0), 1.0)
	for step: int in range(1, STEPS):
		var share: float = float(step) / (STEPS - 1)
		var stride: float = lerpf(slow_stride, fast_stride, share)
		if slow_measured > 0.0 and fast_measured > 0.0:
			# With a cycle of one second, metres per second are metres per cycle.
			var measured: float = metrics.ground_speed(_mix(clips, slow, fast, share), 1.0)
			stride = measured * lerpf(slow_stride / slow_measured, fast_stride / fast_measured, share)
		_knots.append(lerpf(speeds[slow], speeds[fast], share))
		_strides.append(stride)


func _mix(clips: Dictionary[StringName, Animation], slow: StringName, fast: StringName, share: float) -> Array[Dictionary]:
	return [
		{"clip": clips[slow], "weight": 1.0 - share, "offset": offsets[slow]},
		{"clip": clips[fast], "weight": share, "offset": offsets[fast]},
	]
