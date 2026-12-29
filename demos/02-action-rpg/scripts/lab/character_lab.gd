class_name CharacterLab
extends Node3D
## A test stand for CharacterVisual: a grid floor that runs like a treadmill, the forest's light, a
## camera, and a body that moves as the Player's would. Nothing here is part of the game.
##
##   godot --path . res://scenes/character_lab.tscn
##   godot --headless --path . res://scenes/character_lab.tscn -- --metrics     prints the clip table and quits
##
## Both take --character=<file name, for example warrior_kaykit> to start with (or be limited to) one.
##
## Keys: 1 stand, 2 walk, 3 between walk and run, 4 run, 5 sprint, J jump, K attack, C next
## character, T attack style, V view of the game's camera / free view, B backdrop, left / right arrow
## turn the free view.

const GRAVITY: float = 22.0  # m/s2, roughly the game's
const JUMP_SPEED: float = 7.0  # m/s
## The paces the player aims for, in m/s (see player.gd): walk, jog, sprint.
const PACES: Array[float] = [1.4, 3.5, 5.9]
## The game's camera: distance in metres, degrees above the horizon, height it looks at as a share of
## the character's, field of view, and how far to the right the view over the shoulder is moved.
const GAME_VIEW: Dictionary[String, float] = {"distance": 4.2, "pitch": 12.0, "pivot": 0.82, "fov": 60.0, "shoulder": 0.35}
## Colours behind the character: forest out of focus, bright haze, deep shade. The last one is the ground's.
const BACKDROPS: Dictionary[StringName, Array] = {
	&"forest": ["22381a", "4f7a2e", "7fa04a", "4d5733"],
	&"bright": ["b4cbdc", "cfe0ea", "e8f1f5", "b9c3c0"],
	&"dark": ["0a1208", "15210f", "22301a", "161c10"],
}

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
var _backdrop_material: ShaderMaterial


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
	if Input.is_physical_key_pressed(KEY_V):
		look_from_game(false)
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
		KEY_B:
			set_backdrop(BACKDROPS.keys()[randi() % BACKDROPS.size()])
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
	camera.reset_physics_interpolation()


## The camera of the game, behind the character: centred, or over the right shoulder.
func look_from_game(shoulder: bool) -> void:
	var view: Transform3D = game_view(visual.get_height(), shoulder)
	camera.transform = view
	camera.fov = GAME_VIEW.fov
	camera.reset_physics_interpolation()


## Where the game's camera is for a character of this height who stands at the origin and faces +Z.
static func game_view(height_m: float, shoulder: bool) -> Transform3D:
	var pitch: float = deg_to_rad(GAME_VIEW.pitch)
	# Behind him, his right is -X, and the camera's right as well.
	var pivot := Vector3(-GAME_VIEW.shoulder if shoulder else 0.0, GAME_VIEW.pivot * height_m, 0.0)
	var back := Vector3(0.0, sin(pitch), -cos(pitch))
	return Transform3D(Basis.IDENTITY, pivot + back * GAME_VIEW.distance).looking_at(pivot)


func set_backdrop(which: StringName) -> void:
	var names: Array[StringName] = [&"shade", &"middle", &"light"]
	for i: int in names.size():
		_backdrop_material.set_shader_parameter(names[i], Color(BACKDROPS[which][i] as String))
	_floor_material.set_shader_parameter("ground", Color(BACKDROPS[which][3] as String))


## Two tables for every model: the loops and the attacks. For the people who make the clips.
func print_metrics() -> void:
	for i: int in 1 if DevTools.has_arg("character") else visual.get_character_count():
		for line: String in describe_active():
			print(line)
		visual.cycle_character()


func describe_active() -> PackedStringArray:
	var info: Dictionary = visual.get_character_info()
	var lines: PackedStringArray = ["", "%s (%s), height %.2f m, route '%s', sword %s" % [
			info.name, info.file, visual.get_height(), info.route, visual.entry.sword.get_file()]]
	var gaits: GaitMap = visual.gait_map
	if gaits == null:
		return lines
	var rig: RigShape = visual.rig
	lines.append("  %d bones: feet %s / %s (%d / %d points under the soles), hips %s, upper body from %s (%d bones), weapon bone %s" % [
			visual.skeleton.get_bone_count(), _bone(rig.foot_left), _bone(rig.foot_right), rig.sole_left.size(), rig.sole_right.size(),
			_bone(rig.hips), _bone(rig.upper_body[0] if rig.has_upper_body() else -1), rig.upper_body.size(), _bone(rig.weapon)])
	lines.append("  clip         length  wrap / step (deg)   natural speed")
	for clip: StringName in visual.clips:
		var animation: Animation = visual.clips[clip]
		var text: String = "  %-11s %6.3f s" % [clip, animation.length]
		if clip in CharacterModel.LOOPED:
			var loop: Dictionary = visual.metrics.loop_error(animation)
			text += "  %6.2f / %5.2f" % [loop.wrap_deg, loop.step_deg]
		if gaits.speeds.has(clip):
			text += "      %.2f m/s (%s; measured %.2f)" % [gaits.speeds[clip], gaits.sources[clip],
					visual.metrics.ground_speed(ClipMetrics.single(animation), animation.length)]
		lines.append(text)
	var limits: Vector2 = visual.get_speed_limits()
	lines.append("  legs follow from %.2f to %.2f m/s" % [limits.x, limits.y])
	lines.append("  speed      gaits                  rate   steps/s  foot slide: cm per step  typical m/s")
	for at: float in table_speeds():
		var slide: Dictionary = slide_at(at)
		lines.append("  %.2f m/s  %-22s %.2f   %.2f     %4.1f                     %.2f" % [
				at, _mix_text(at), slide.rate, slide.steps_s, slide.step_cm, slide.typical])
	for index: int in visual.attack_count:
		lines.append(_describe_attack(index))
	return lines


func _describe_attack(index: int) -> String:
	var attack: StringName = CharacterModel.ATTACKS[index]
	var timing: Dictionary = visual.get_attack_timing(index)
	var text: String = "  %s: %.2f s, cuts %.2f to %.2f s, next from %.2f s, free again at %.2f s" % [
			attack, timing.duration, timing.hit_start, timing.hit_end, timing.chain, timing.recover]
	if not visual.clips.has(attack):
		return text
	var window: Dictionary = visual.metrics.hit_window(visual.clips[attack], Vector3(0.0, visual.character.blade.y, 0.0))
	if not window.is_empty():
		text += " (measured %.2f to %.2f s, tip up to %.1f m/s)" % [window.hit_start, window.hit_end, window.top_speed]
	for shoulder: bool in [false, true]:
		var seen: Dictionary = sweep_seen(index, shoulder)
		text += "\n    sweep %s: %.0f %% of its length is at least 1.5 %% of the picture high, median %.1f %%, spans %.0f %%" % [
				"over the shoulder" if shoulder else "centred", seen.broad * 100.0, seen.median * 100.0, seen.span * 100.0]
	return text


## Foot slide of what the graph shows at a ground speed (see ClipMetrics.foot_slide), with the playback
## rate relative to the slowest gait's clip and the steps per second.
func slide_at(at: float) -> Dictionary:
	var gaits: GaitMap = visual.gait_map
	var rate: float = visual.graph.cadence(at, at)
	var cycle: float = gaits.cycle_s / rate
	var result: Dictionary = visual.metrics.foot_slide(gaits.mix_at(at, visual.clips), cycle, at)
	result["rate"] = rate
	result["steps_s"] = 2.0 / cycle
	return result


## How an attack's sweep of light looks from the game's camera, computed without drawing. For every
## tick of the cut and every piece of the sweep that is still bright: "broad", the share of pieces that
## look at least 1.5 % of the picture's height wide, "median" of those widths, and "span", the largest
## extent of the sweep on the screen, all as shares of the picture's height.
func sweep_seen(index: int, shoulder: bool) -> Dictionary:
	var clip: Animation = visual.clips[CharacterModel.ATTACKS[index]]
	var timing: Dictionary = visual.get_attack_timing(index)
	var view: Transform3D = game_view(visual.get_height(), shoulder)
	var chain: PackedInt32Array = visual.rig.chain_to(visual.rig.weapon)
	var samples: Array[SwordTrail.Sample] = []
	var widths: PackedFloat32Array = []
	var span: float = 0.0
	var tick: int = maxi(int((timing.hit_start - CharacterVisual.TRAIL_LEAD_S) * 60.0), 0)
	while tick / 60.0 <= timing.hit_end:
		var now: float = tick / 60.0
		var hand: Transform3D = visual.metrics.chain_transform(clip, now / clip.length, chain)
		samples.append(SwordTrail.Sample.new(hand * Vector3(0.0, visual.character.blade.x, 0.0),
				hand * Vector3(0.0, visual.character.blade.y, 0.0), now, CharacterVisual.trail_window(timing, now)))
		tick += 1
		var box := Rect2()
		for section: SwordTrail.Section in SwordTrail.sections(samples, now):
			if now < timing.hit_start or section.age > 0.6 or section.strength < 0.3:
				continue
			widths.append(SwordTrail.seen_width(section, view, GAME_VIEW.fov))
			var at: Vector2 = SwordTrail._on_screen(section.band_middle(), view, GAME_VIEW.fov)
			box = box.expand(at) if box.position != Vector2.ZERO else Rect2(at, Vector2.ZERO)
		span = maxf(span, box.size.length())
	widths.sort()
	if widths.is_empty():
		return {"broad": 0.0, "median": 0.0, "span": 0.0}
	return {"broad": 1.0 - float(widths.bsearch(0.015)) / widths.size(), "median": widths[widths.size() / 2], "span": span}


## The player's paces, within what the legs can follow, the middles between them, and both limits.
func table_speeds() -> PackedFloat32Array:
	var limits: Vector2 = visual.get_speed_limits()
	var speeds: PackedFloat32Array = [limits.x, limits.y]
	for i: int in PACES.size():
		speeds.append(clampf(PACES[i], limits.x, limits.y))
		if i > 0:
			speeds.append(clampf((PACES[i - 1] + PACES[i]) * 0.5, limits.x, limits.y))
	speeds.sort()
	var different: PackedFloat32Array = []
	for at: float in speeds:
		if different.is_empty() or at > different[-1] + 0.05:
			different.append(at)
	return different


func _mix_text(at: float) -> String:
	var parts: PackedStringArray = []
	for layer: Dictionary in visual.gait_map.mix_at(at, visual.clips):
		if layer.weight > 0.005:
			parts.append("%s %.0f%%" % [visual.clips.find_key(layer.clip), layer.weight * 100.0])
	return " + ".join(parts)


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

	add_child(SkyBuilder.make_sun(ForestMap.new()))
	# The very sky, ambient light and tone map of the forest, so that steel looks the same here.
	var environment: Environment = SkyBuilder.make_environment(ForestMap.new())
	var holder := WorldEnvironment.new()
	holder.environment = environment
	add_child(holder)

	add_child(_build_backdrop())
	camera = Camera3D.new()
	add_child(camera)


## A ring around the stage.
func _build_backdrop() -> MeshInstance3D:
	var noise := FastNoiseLite.new()
	noise.frequency = 0.02
	var texture := NoiseTexture2D.new()
	texture.noise = noise
	texture.seamless = true
	texture.width = 512
	texture.height = 256
	_backdrop_material = ShaderMaterial.new()
	_backdrop_material.shader = preload("res://shaders/character_lab_backdrop.gdshader")
	_backdrop_material.set_shader_parameter("noise", texture)
	set_backdrop(&"forest")
	var ring := CylinderMesh.new()
	ring.top_radius = 15.0
	ring.bottom_radius = 15.0
	ring.height = 7.0
	ring.cap_top = false
	ring.cap_bottom = false
	ring.flip_faces = true
	ring.material = _backdrop_material
	var backdrop := MeshInstance3D.new()
	backdrop.mesh = ring
	backdrop.position.y = 3.4
	backdrop.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return backdrop
