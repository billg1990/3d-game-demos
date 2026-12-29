extends SceneTree
## Headless part of the check: what the importer made of the file, and whether every clip plays.
## Writes logic.json; prints "CHECK FAIL <reason>" for each problem.

const Character := preload("res://character.gd")
const STEP := 1.0 / 60.0

var out: Dictionary = {"problems": []}
var it: Character


func _initialize() -> void:
	_run.call_deferred()


func _run() -> void:
	it = Character.new()
	if it.problem != "":
		_fail(it.problem)
		_finish()
		return
	root.add_child(it.root)
	out["tree"] = _tree(it.root, 0)
	print("\n".join(out["tree"]))
	out["skeleton_path"] = str(it.root.get_path_to(it.skeleton))
	out["player_path"] = str(it.root.get_path_to(it.player))
	var bones: Array = []
	for i: int in it.skeleton.get_bone_count():
		bones.append(it.skeleton.get_bone_name(i))
	out["bones"] = bones
	out["materials"] = _materials()
	out["clips"] = {}
	for clip: String in it.player.get_animation_list():
		out["clips"][clip] = _describe(it.player.get_animation(clip))
		out["clips"][clip]["imported_loop_mode"] = it.imported_loops[clip]
	for clip: String in it.config.clips:
		if it.player.has_animation(clip):
			_sample(clip)
			_play_through(clip)
		else:
			_fail("clip '%s' is not in the imported AnimationPlayer (%s)" % [clip, ", ".join(it.player.get_animation_list())])
	await _sword()
	_cross_fades()
	_animation_tree()
	_finish()


func _fail(text: String) -> void:
	out["problems"].append(text)
	print("CHECK FAIL ", text)


func _finish() -> void:
	var file := FileAccess.open("res://logic.json", FileAccess.WRITE)
	file.store_string(JSON.stringify(out, " "))
	file.close()
	print("logic check done, %d problems" % out["problems"].size())
	quit(1 if out["problems"].size() > 0 else 0)


func _tree(node: Node, depth: int) -> PackedStringArray:
	var line: String = "%s%s : %s" % ["  ".repeat(depth), node.name, node.get_class()]
	if node is MeshInstance3D:
		var mesh: Mesh = (node as MeshInstance3D).mesh
		line += "  (%d surfaces)" % mesh.get_surface_count()
	var lines := PackedStringArray([line])
	for child: Node in node.get_children():
		lines.append_array(_tree(child, depth + 1))
	return lines


func _materials() -> Array:
	var list: Array = []
	for node: Node in it.root.find_children("*", "MeshInstance3D", true, false):
		var mesh: Mesh = (node as MeshInstance3D).mesh
		for i: int in mesh.get_surface_count():
			var m := mesh.surface_get_material(i) as BaseMaterial3D
			if m == null:
				list.append({"mesh": str(node.name), "name": "NONE (Godot draws plain white)"})
				continue
			list.append({"mesh": str(node.name), "name": m.resource_name, "metallic": m.metallic, "roughness": m.roughness,
				"albedo_texture": m.albedo_texture != null, "normal_map": m.normal_enabled,
				"metallic_texture": m.metallic_texture != null, "transparency": m.transparency,
				"vertex_color_as_albedo": m.vertex_color_use_as_albedo, "cull_mode": m.cull_mode})
	return list


func _describe(animation: Animation) -> Dictionary:
	var count: Dictionary = {"position": 0, "rotation": 0, "scale": 0, "other": 0}
	for t: int in animation.get_track_count():
		match animation.track_get_type(t):
			Animation.TYPE_POSITION_3D: count["position"] += 1
			Animation.TYPE_ROTATION_3D: count["rotation"] += 1
			Animation.TYPE_SCALE_3D: count["scale"] += 1
			_: count["other"] += 1
	return {"length": animation.length, "loop_mode": animation.loop_mode, "tracks": count}


## Bone positions at nine times, to be compared with the numpy forward kinematics.
func _sample(clip: String) -> void:
	var animation: Animation = it.player.get_animation(clip)
	var loop: Animation.LoopMode = animation.loop_mode
	animation.loop_mode = Animation.LOOP_NONE  # otherwise the last sample wraps to the first pose
	var times: Array = []
	var samples: Array = []
	for i: int in 9:
		var time: float = animation.length * i / 8.0
		it.pose(clip, time)
		times.append(time)
		samples.append(it.positions())
	animation.loop_mode = loop
	out["clips"][clip]["times"] = times
	out["clips"][clip]["positions"] = samples
	var spread: float = 0.0
	for sample: Array in samples:
		for b: int in sample.size():
			var p := Vector3(sample[b][0], sample[b][1], sample[b][2])
			if not p.is_finite():
				_fail("clip '%s' gives a bone position that is not a number (%s)" % [clip, out["bones"][b]])
				return
			spread = maxf(spread, p.distance_to(Vector3(samples[0][b][0], samples[0][b][1], samples[0][b][2])))
	out["clips"][clip]["largest_move_m"] = spread
	if spread < 0.002:
		_fail("clip '%s' does not move any bone" % clip)


## Plays a clip in 60 Hz steps (looping ones for two rounds) and records the largest step of any bone.
func _play_through(clip: String) -> void:
	var animation: Animation = it.player.get_animation(clip)
	var rounds: float = 2.0 if animation.loop_mode != Animation.LOOP_NONE else 1.0
	it.pose(clip, 0.0)
	var steps := _advance(ceili(animation.length * rounds / STEP) - 1)
	out["clips"][clip]["largest_step"] = steps


## Largest distance any bone travels in one step over `count` steps, with where and when it happens.
func _advance(count: int, mixer: AnimationMixer = it.player) -> Dictionary:
	var before: Array = it.positions()
	var worst: Dictionary = {"cm": 0.0, "bone": "", "time": 0.0}
	for i: int in count:
		mixer.advance(STEP)
		var now: Array = it.positions()
		for b: int in now.size():
			var d: float = 100.0 * Vector3(now[b][0], now[b][1], now[b][2]).distance_to(Vector3(before[b][0], before[b][1], before[b][2]))
			if not is_finite(d):
				return {"cm": INF, "bone": out["bones"][b], "time": (i + 1) * STEP}
			if d > worst["cm"]:
				worst = {"cm": d, "bone": out["bones"][b], "time": (i + 1) * STEP}
		before = now
	return worst


## Hangs the sword on the weapon bone and records the path of the blade tip through the attack.
func _sword() -> void:
	if not it.attach_sword():
		out["sword"] = {"attached": false}
		return
	await process_frame
	var length: float = it.blade_length()
	var info: Dictionary = {"attached": true, "blade_top_m": length, "stand_in": not ResourceLoader.exists("res://sword.glb")}
	var clip: String = it.config.attack
	if it.player.has_animation(clip):
		var animation: Animation = it.player.get_animation(clip)
		var bone: int = it.skeleton.find_bone(it.WEAPON_BONE)
		var path: Array = []
		var time: float = 0.0
		while time <= animation.length:
			it.pose(clip, time)
			var tip: Vector3 = it.skeleton.global_transform * it.skeleton.get_bone_global_pose(bone) * Vector3(0, length, 0)
			path.append([time, tip.x, tip.y, tip.z])
			time += 1.0 / 120.0
		info["tip_path"] = path
		# The attachment node must follow the bone (it updates once per frame).
		it.pose(clip, animation.length * 0.4)
		await process_frame
		await process_frame
		var follow: Vector3 = it.weapon.global_transform.origin
		var expected: Vector3 = (it.skeleton.global_transform * it.skeleton.get_bone_global_pose(bone)).origin
		info["attachment_error_m"] = follow.distance_to(expected)
		if follow.distance_to(expected) > 0.001:
			_fail("the BoneAttachment3D is %.3f m away from its bone" % follow.distance_to(expected))
	out["sword"] = info


## idle -> run -> attack_1 -> idle with AnimationPlayer cross-fades.
func _cross_fades() -> void:
	var results: Dictionary = {}
	var chain: Array = it.config.chain
	for i: int in chain.size():
		if not it.player.has_animation(chain[i]):
			return
	it.pose(chain[0], 0.0)
	_advance(20)
	for i: int in range(1, chain.size()):
		it.player.play(chain[i], 0.15)
		results["%s to %s" % [chain[i - 1], chain[i]]] = _advance(12)
		if it.player.current_animation != chain[i]:
			_fail("after play('%s') the player runs '%s'" % [chain[i], it.player.current_animation])
		_advance(_rest_of(chain[i]))
	out["cross_fades"] = results


## Steps until a one-shot is nearly over (the game blends out of an attack at its end), or a short while in a loop.
func _rest_of(clip: String) -> int:
	var animation: Animation = it.player.get_animation(clip)
	return 12 if animation.loop_mode != Animation.LOOP_NONE else maxi(0, int((animation.length - 0.15) / STEP) - 12)


## The same chain through an AnimationTree state machine, built in code like the game does.
func _animation_tree() -> void:
	var chain: Array = it.config.chain
	for clip: String in chain:
		if not it.player.has_animation(clip):
			return
	var machine := AnimationNodeStateMachine.new()
	for i: int in chain.size() - 1:
		var node := AnimationNodeAnimation.new()
		node.animation = chain[i]
		machine.add_node(chain[i], node)
	for i: int in range(1, chain.size()):
		var transition := AnimationNodeStateMachineTransition.new()
		transition.xfade_time = 0.15
		machine.add_transition(chain[i - 1], chain[i], transition)
	it.player.stop()
	it.skeleton.reset_bone_poses()
	var tree := AnimationTree.new()
	tree.tree_root = machine
	tree.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
	it.root.add_child(tree)
	tree.anim_player = tree.get_path_to(it.player)
	tree.active = true
	var playback: AnimationNodeStateMachinePlayback = tree.get("parameters/playback")
	playback.start(chain[0])
	tree.advance(0.0)
	_advance(20, tree)
	var results: Dictionary = {}
	for i: int in range(1, chain.size()):
		playback.travel(chain[i])
		results["%s to %s" % [chain[i - 1], chain[i]]] = _advance(12, tree)
		if playback.get_current_node() != chain[i]:
			_fail("the AnimationTree is in state '%s' instead of '%s'" % [playback.get_current_node(), chain[i]])
		_advance(_rest_of(chain[i]), tree)
	out["animation_tree"] = results
	tree.queue_free()
