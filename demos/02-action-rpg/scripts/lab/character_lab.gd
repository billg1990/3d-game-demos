class_name CharacterLab
extends Node3D
## A test stand for CharacterVisual: a grid floor that runs like a treadmill, the forest's light, a
## camera, and a body that moves as the Player's would. Nothing here is part of the game.
##
##   godot --path . res://scenes/character_lab.tscn
##   godot --headless --path . res://scenes/character_lab.tscn -- --metrics     prints the clip table and quits
##
## Keys: 1 stand, 2 walk, 3 between walk and run, 4 run, 5 sprint, J jump, K attack, C next
## character, T attack style, left / right arrow turn the camera.

const GRAVITY: float = 22.0  # m/s2, roughly the game's
const JUMP_SPEED: float = 7.0  # m/s

var visual: CharacterVisual
var camera: Camera3D
## Speed the body is told to have, in m/s; the floor runs under it at the same speed.
var speed: float = 0.0
## Vertical velocity in m/s and height of the feet above the floor in metres.
var velocity_y: float = 0.0
var height: float = 0.0
## False lets a test feed update_motion() itself.
var drives_motion: bool = true

var _floor_material: ShaderMaterial
var _travel: float = 0.0
var _orbit: float = 0.6


func _ready() -> void:
	visual = CharacterVisual.new()
	visual.name = "Visual"
	add_child(visual)
	if DevTools.has_arg("metrics"):
		print_metrics()
		get_tree().quit()
		return
	_build_stage()
	look_from(Vector3(2.2, 1.5, 3.2), Vector3(0.0, 0.95, 0.0))


func _physics_process(delta: float) -> void:
	if height > 0.0 or velocity_y > 0.0:
		velocity_y -= GRAVITY * delta
		height = maxf(height + velocity_y * delta, 0.0)
		if height == 0.0:
			velocity_y = 0.0
	visual.position.y = height
	if drives_motion:
		visual.update_motion(speed, velocity_y, height == 0.0)


func _process(delta: float) -> void:
	_travel += speed * delta
	if _floor_material != null:
		# The character faces +Z, so the ground runs towards -Z.
		_floor_material.set_shader_parameter("travel", Vector2(0.0, _travel))
	var turn: float = Input.get_axis("ui_left", "ui_right")
	if turn != 0.0:
		_orbit += turn * delta * 1.5
		look_from(Vector3(sin(_orbit) * 3.6, 1.5, cos(_orbit) * 3.6), Vector3(0.0, 0.95, 0.0))


func _unhandled_key_input(event: InputEvent) -> void:
	var key := event as InputEventKey
	if key == null or not key.pressed or key.echo:
		return
	var walk: float = visual.get_natural_speed(&"walk")
	var run: float = visual.get_natural_speed(&"run")
	match key.physical_keycode:
		KEY_1:
			speed = 0.0
		KEY_2:
			speed = walk
		KEY_3:
			speed = (walk + run) * 0.5
		KEY_4:
			speed = run
		KEY_5:
			speed = maxf(visual.get_natural_speed(&"sprint"), run * AnimationGraph.RATE_MAX)
		KEY_J:
			jump()
		KEY_K:
			visual.play_attack(randi() % visual.attack_count)
		KEY_C:
			visual.cycle_character()
			print(visual.get_character_name())
		KEY_T:
			visual.attack_style = (CharacterVisual.AttackStyle.COMMIT
					if visual.attack_style == CharacterVisual.AttackStyle.UPPER_BODY
					else CharacterVisual.AttackStyle.UPPER_BODY)


## Runs on every way out and keeps the engine from hanging at exit (see DevTools.quit_barrier).
func _exit_tree() -> void:
	DevTools.quit_barrier()


func jump() -> void:
	if height == 0.0:
		velocity_y = JUMP_SPEED
		visual.play_jump()


func look_from(from: Vector3, target: Vector3, fov_deg: float = 40.0) -> void:
	camera.position = from
	camera.fov = fov_deg
	camera.look_at(target)


## Two tables for every model: the loops and the attacks. For the people who make the clips.
func print_metrics() -> void:
	for i: int in visual.get_character_count():
		for line: String in describe_active():
			print(line)
		visual.cycle_character()


func describe_active() -> PackedStringArray:
	var lines: PackedStringArray = ["", "%s (%s), height %.2f m" % [
			visual.get_character_name(), visual.entry.path, visual.get_height()]]
	var gaits: GaitMap = visual.gait_map
	if gaits == null:
		return lines
	var rig: RigShape = visual.rig
	lines.append("  feet %s / %s, hips %s, upper body from %s (%d bones), weapon bone %s" % [
			_bone(rig.foot_left), _bone(rig.foot_right), _bone(rig.hips),
			_bone(rig.upper_body[0] if rig.has_upper_body() else -1), rig.upper_body.size(), _bone(rig.weapon)])
	lines.append("  clip         length  wrap / step (deg)   natural speed")
	for clip: StringName in visual.clips:
		var animation: Animation = visual.clips[clip]
		var text: String = "  %-11s %6.3f s" % [clip, animation.length]
		if clip in CharacterVisual.LOOPED:
			var loop: Dictionary = visual.metrics.loop_error(animation)
			text += "  %6.2f / %5.2f" % [loop.wrap_deg, loop.step_deg]
		if gaits.speeds.has(clip):
			text += "      %.2f m/s (%s; measured %.2f)" % [gaits.speeds[clip], gaits.sources[clip],
					visual.metrics.ground_speed(ClipMetrics.single(animation), animation.length)]
		lines.append(text)
	lines.append("  speed     cycle     foot slide typical / worst   (typical, with averaged strides)")
	for at: float in _table_speeds(gaits):
		var mix: Array[Dictionary] = gaits.mix_at(at, visual.clips)
		var cycle: float = gaits.natural_cycle(at)
		var slide: Dictionary = visual.metrics.foot_slide(mix, cycle, at)
		var plain: Dictionary = visual.metrics.foot_slide(mix, _plain_cycle(gaits, at), at)
		lines.append("  %.2f m/s  %.3f s   %.2f / %.2f m/s             %.2f" % [at, cycle, slide.typical, slide.worst, plain.typical])
	for index: int in visual.attack_count:
		var attack: StringName = CharacterVisual.ATTACKS[index]
		var timing: Dictionary = visual.get_attack_timing(index)
		var text: String = "  %s: %.2f s, cuts %.2f to %.2f s, free again at %.2f s" % [
				attack, timing.duration, timing.hit_start, timing.hit_end, timing.recover]
		if visual.clips.has(attack):
			var tip: Vector3 = visual.get_weapon_base().position + visual.get_weapon_tip().position
			var window: Dictionary = visual.metrics.hit_window(visual.clips[attack], tip)
			if not window.is_empty():
				text += " (measured %.2f to %.2f s, tip up to %.1f m/s)" % [window.hit_start, window.hit_end, window.top_speed]
		lines.append(text)
	return lines


## Every gait's own speed and two in between each pair.
func _table_speeds(gaits: GaitMap) -> PackedFloat32Array:
	var speeds: PackedFloat32Array = []
	for i: int in gaits.gaits.size():
		var at: float = gaits.speeds[gaits.gaits[i]]
		speeds.append(at)
		if i + 1 < gaits.gaits.size():
			var next: float = gaits.speeds[gaits.gaits[i + 1]]
			speeds.append(lerpf(at, next, 0.33))
			speeds.append(lerpf(at, next, 0.67))
	return speeds


## The cycle length one gets by averaging the strides of the two gaits, to show what measuring buys.
func _plain_cycle(gaits: GaitMap, at: float) -> float:
	for i: int in gaits.gaits.size() - 1:
		var slow: StringName = gaits.gaits[i]
		var fast: StringName = gaits.gaits[i + 1]
		if at <= gaits.speeds[fast]:
			var share: float = inverse_lerp(gaits.speeds[slow], gaits.speeds[fast], at)
			return lerpf(gaits.speeds[slow] * visual.clips[slow].length, gaits.speeds[fast] * visual.clips[fast].length, share) / at
	return visual.clips[gaits.gaits[-1]].length


func _bone(index: int) -> String:
	return visual.skeleton.get_bone_name(index) if index >= 0 else "not found"


## Floor, backdrop, light and camera: the forest kit's style note, without the forest.
func _build_stage() -> void:
	var plane := PlaneMesh.new()
	plane.size = Vector2(40.0, 40.0)
	_floor_material = ShaderMaterial.new()
	_floor_material.shader = preload("res://shaders/character_lab_floor.gdshader")
	plane.material = _floor_material
	var ground := MeshInstance3D.new()
	ground.mesh = plane
	add_child(ground)

	var sun := DirectionalLight3D.new()
	sun.look_at_from_position(Vector3(0.42, 0.67, 0.61), Vector3.ZERO)
	sun.light_color = Color("fff1d6")
	sun.light_energy = 1.7
	sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 20.0
	add_child(sun)

	var environment := Environment.new()
	environment.background_mode = Environment.BG_COLOR
	environment.background_color = Color("9db8d6")
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	environment.ambient_light_color = Color("9db8d6")
	environment.ambient_light_energy = 0.7
	environment.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	var holder := WorldEnvironment.new()
	holder.environment = environment
	add_child(holder)

	add_child(_build_backdrop())
	camera = Camera3D.new()
	add_child(camera)


## A ring of blotchy greens, as busy as foliage out of focus.
func _build_backdrop() -> MeshInstance3D:
	var noise := FastNoiseLite.new()
	noise.frequency = 0.02
	var greens := Gradient.new()
	greens.set_color(0, Color("22381a"))
	greens.set_color(1, Color("7fa04a"))
	greens.add_point(0.5, Color("4f7a2e"))
	var texture := NoiseTexture2D.new()
	texture.noise = noise
	texture.color_ramp = greens
	texture.seamless = true
	texture.width = 512
	texture.height = 256
	var material := StandardMaterial3D.new()
	material.albedo_texture = texture
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	material.uv1_scale = Vector3(6.0, 1.0, 1.0)
	var ring := CylinderMesh.new()
	ring.top_radius = 15.0
	ring.bottom_radius = 15.0
	ring.height = 7.0
	ring.cap_top = false
	ring.cap_bottom = false
	ring.flip_faces = true
	ring.material = material
	var backdrop := MeshInstance3D.new()
	backdrop.mesh = ring
	backdrop.position.y = 3.4
	backdrop.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return backdrop
