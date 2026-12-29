extends TestCase
## scene: res://scenes/character_lab.tscn
## ClipMetrics, RigShape and GaitMap against the stand-in, whose numbers are known because
## tools/make_stickman.py computes its steps from them, and sane ranges on every other model.

const TIP := Vector3(0.0, 0.83, 0.0)


func _ready() -> void:
	var visual: CharacterVisual = (DevTools.main() as CharacterLab).visual
	for i: int in visual.get_character_count():
		if visual.is_stand_in:
			_check_stickman(visual)
		else:
			_check_model(visual)
		visual.cycle_character()
	_check_hand_made_clip()
	done()


func _check_stickman(visual: CharacterVisual) -> void:
	var rig: RigShape = visual.rig
	var bones: Skeleton3D = visual.skeleton
	check(bones.get_bone_name(rig.foot_left) == "ankle_l", "left foot found")
	check(bones.get_bone_name(rig.foot_right) == "ankle_r", "right foot found")
	check(bones.get_bone_name(rig.hips) == "pelvis", "hips found")
	var upper: PackedStringArray = []
	for bone: int in rig.upper_body:
		upper.append(bones.get_bone_name(bone))
	upper.sort()
	check(",".join(upper) == "arm_l,arm_r,chest,forearm_l,forearm_r,skull,weapon_r", "upper body: %s" % ",".join(upper))

	# The generator moves a planted foot at exactly these speeds.
	for item: Array in [[&"walk", 1.2], [&"run", 3.0], [&"sprint", 5.0]]:
		var clip: Animation = visual.clips[item[0]]
		var speed: float = item[1]
		check_near(visual.metrics.ground_speed(ClipMetrics.single(clip), clip.length), speed, speed * 0.03, "%s speed" % item[0])
		var slide: Dictionary = visual.metrics.foot_slide(ClipMetrics.single(clip), clip.length, speed)
		check_between(slide.typical, 0.0, speed * 0.04, "%s slide at its own speed" % item[0])
		var wrong: Dictionary = visual.metrics.foot_slide(ClipMetrics.single(clip), clip.length, speed * 1.5)
		check_near(wrong.typical, speed * 0.5, speed * 0.05, "%s slide at 1.5 times its speed" % item[0])
		var loop: Dictionary = visual.metrics.loop_error(clip)
		check_between(loop.wrap_deg, 0.0, 0.1, "%s closes" % item[0])
		check(loop.step_deg > 5.0, "%s moves" % item[0])
		# All gaits begin with the left foot coming down in front.
		check_between(absf(wrapf(visual.metrics.stride_phase(clip), -0.5, 0.5)), 0.0, 0.12, "%s phase" % item[0])
	# In step, half way between two gaits, the feet still stand (that is what GaitMap is for).
	for speed: float in [1.6, 2.1, 2.6, 3.5, 4.5]:
		var gaits: GaitMap = visual.gait_map
		var slide: Dictionary = visual.metrics.foot_slide(gaits.mix_at(speed, visual.clips), gaits.natural_cycle(speed), speed)
		check_between(slide.typical, 0.0, 0.12, "slide of the mix at %.1f m/s" % speed)
	# attack_1 is keyed to cut between 0.27 and 0.43 s.
	var window: Dictionary = visual.metrics.hit_window(visual.clips[&"attack_1"], TIP)
	check_near(window.hit_start, 0.28, 0.04, "cut begins")
	check_near(window.hit_end, 0.41, 0.04, "cut ends")
	check(visual.metrics.hit_window(visual.clips[&"idle"], TIP).is_empty(), "nothing cuts in idle")


func _check_model(visual: CharacterVisual) -> void:
	var who: String = visual.get_character_name() + ": "
	check(visual.rig.has_feet(), who + "feet found")
	check(visual.rig.has_upper_body(), who + "upper body found")
	check_between(visual.get_height(), 1.5, 2.2, who + "height")
	check_between(visual.get_natural_speed(&"walk"), 0.7, 2.2, who + "walk speed")
	check_between(visual.get_natural_speed(&"run"), 2.0, 7.0, who + "run speed")
	for clip: StringName in [&"idle", &"walk", &"run", &"fall"]:
		var loop: Dictionary = visual.metrics.loop_error(visual.clips[clip])
		check(loop.wrap_deg <= maxf(loop.step_deg, 1.0), who + "%s has a hitch of %.1f degrees" % [clip, loop.wrap_deg])
	var gaits: GaitMap = visual.gait_map
	for share: float in [0.0, 0.25, 0.5, 0.75, 1.0]:
		var speed: float = lerpf(gaits.speeds[&"walk"], gaits.speeds[&"run"], share)
		var slide: Dictionary = visual.metrics.foot_slide(gaits.mix_at(speed, visual.clips), gaits.natural_cycle(speed), speed)
		check_between(slide.typical, 0.0, maxf(0.12, speed * 0.08), who + "slide at %.1f m/s" % speed)
	var timing: Dictionary = visual.get_attack_timing(0)
	check(timing.hit_start > 0.0 and timing.hit_start < timing.hit_end, who + "attack window")
	check(timing.hit_end <= timing.recover and timing.recover <= timing.duration, who + "attack order")


## A clip made here, on a rig made here: a straight arm turning at constant speed.
func _check_hand_made_clip() -> void:
	var root := Node3D.new()
	var bones := Skeleton3D.new()
	bones.name = "Bones"
	root.add_child(bones)
	bones.add_bone("a")
	bones.add_bone("weapon_r")
	bones.set_bone_parent(1, 0)
	bones.set_bone_rest(0, Transform3D(Basis.IDENTITY, Vector3(0.0, 1.0, 0.0)))
	bones.set_bone_rest(1, Transform3D(Basis.IDENTITY, Vector3(0.0, 0.5, 0.0)))
	var clip := Animation.new()
	clip.length = 1.0
	var track: int = clip.add_track(Animation.TYPE_ROTATION_3D)
	clip.track_set_path(track, ^"Bones:a")
	for i: int in 5:
		clip.rotation_track_insert_key(track, i * 0.25, Quaternion(Vector3.RIGHT, PI * 0.25 * i))
	var metrics := ClipMetrics.new(RigShape.new(bones, root))
	check(not metrics.rig.has_feet() and not metrics.rig.has_upper_body(), "no feet, no upper body on two bones")
	check(metrics.ground_speed(ClipMetrics.single(clip), 1.0) == 0.0, "no feet: speed unknown")
	check(metrics.foot_slide(ClipMetrics.single(clip), 1.0, 1.0).typical == -1.0, "no feet: slide unknown")
	# Half a turn per second at 0.5 + 0.5 m from the pivot: pi m/s.
	for speed: float in metrics.tip_speeds(clip, Vector3(0.0, 0.5, 0.0)):
		check_near(speed, PI, 0.03, "tip speed of a turning arm")
	root.free()
