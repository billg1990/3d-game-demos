class_name CharacterModel
extends RefCounted
## One character, loaded and measured: the model with its sword, its animation graph, and everything
## the game had to find out about it. CharacterVisual shows one of these at a time.
##
## create() touches nothing outside the new model, so CharacterStore can run it on a worker thread
## while the game goes on. What cannot be found switches its feature off with one printed note.

const LOOPED: Array[StringName] = [&"idle", &"walk", &"run", &"sprint", &"fall", &"sword_idle"]
const ATTACKS: Array[StringName] = [&"attack_1", &"attack_2"]
## What to play for a required clip that a model lacks, best first. (Without walk or run the graph
## just has one gait less.)
const SUBSTITUTES: Dictionary[StringName, Array] = {
	&"idle": [&"sword_idle", &"walk"],
	&"jump_start": [&"fall", &"idle"],
	&"fall": [&"jump_start", &"idle"],
	&"land": [&"idle"],
}
## Timing of an attack that has no clip or no measurable blade, in seconds.
const DEFAULT_ATTACK: Dictionary[String, float] = {"duration": 0.7, "hit_start": 0.22, "hit_end": 0.4, "chain": 0.55, "recover": 0.55}
## Without a sidecar the player may act again after this share of the attack clip.
const RECOVER_SHARE: float = 0.8
const CAPSULE_HEIGHT_M: float = 1.8

var entry: CharacterList.Entry
## The model's root node. It belongs to this object while it is not in the scene.
var root: Node3D
## Null when the model has none.
var skeleton: Skeleton3D
var player: AnimationPlayer
var rig: RigShape
var metrics: ClipMetrics
## Null when the model cannot move.
var graph: AnimationGraph
var gait_map: GaitMap
## Contract clip name -> Animation, for the clips the model really has.
var clips: Dictionary[StringName, Animation] = {}
## Clip name of the contract -> clip that is played for it.
var played: Dictionary[StringName, StringName] = {}
## Timings of the attacks, in seconds; see CharacterVisual.get_attack_timing().
var timings: Array[Dictionary] = []
var height: float = CAPSULE_HEIGHT_M
## Where the sword hangs, and where its blade begins (x) and ends (y) along +Y. Without a weapon
## bone the hand is null.
var hand: BoneAttachment3D
var blade := Vector2.ZERO


var _sword_scene: PackedScene


## `scene` is the loaded model file, `sword` the loaded sword or null.
static func create(p_entry: CharacterList.Entry, scene: PackedScene, sword: PackedScene) -> CharacterModel:
	var it := CharacterModel.new()
	it.entry = p_entry
	it._sword_scene = sword
	it.root = scene.instantiate() as Node3D
	it._set_up()
	return it


## What is shown when no model file loads: it answers every question and moves nothing.
static func create_capsule() -> CharacterModel:
	var it := CharacterModel.new()
	it.entry = CharacterList.Entry.new()
	it.entry.display_name = "Capsule"
	var capsule := CapsuleMesh.new()
	capsule.radius = 0.3
	capsule.height = it.height
	var body := MeshInstance3D.new()
	body.mesh = capsule
	body.position.y = it.height * 0.5
	it.root = Node3D.new()
	it.root.add_child(body)
	ModelLook.finish(it.root)
	it.timings = [DEFAULT_ATTACK.duplicate()]
	return it


func _notification(what: int) -> void:
	if what == NOTIFICATION_PREDELETE and is_instance_valid(root) and root.get_parent() == null:
		root.free()


func _set_up() -> void:
	ModelLook.finish(root)
	height = entry.height if entry.height > 0.0 else _measure_height()
	skeleton = _first_child("Skeleton3D") as Skeleton3D
	player = _first_child("AnimationPlayer") as AnimationPlayer
	if skeleton != null:
		rig = RigShape.new(skeleton, root)
		metrics = ClipMetrics.new(rig)
	_attach_sword()
	if skeleton != null and player != null and not player.get_animation_list().is_empty():
		_build_graph()
	else:
		note("has no skeleton or no clips and will not move")
	for attack: StringName in ATTACKS:
		if clips.has(attack):
			timings.append(_attack_timing(attack))
	if timings.is_empty():
		note("has no attack clip")
		timings.append(DEFAULT_ATTACK.duplicate())


func note(what: String) -> void:
	print("CharacterModel: %s %s" % [entry.display_name, what])


func _first_child(type: String) -> Node:
	var found: Array[Node] = root.find_children("*", type, true, false)
	return found[0] if not found.is_empty() else null


func _measure_height() -> float:
	var top: float = 0.0
	for node: Node in root.find_children("*", "MeshInstance3D", true, false):
		top = maxf(top, (node as MeshInstance3D).mesh.get_aabb().end.y)
	return top if top > 0.5 and top < 4.0 else CAPSULE_HEIGHT_M


func _build_graph() -> void:
	for clip: StringName in player.get_animation_list():
		clips[clip] = player.get_animation(clip)
		played[clip] = clip
		if clip in LOOPED:
			# Godot imports every clip as played once unless its name ends in "loop".
			clips[clip].loop_mode = Animation.LOOP_LINEAR
	for clip: StringName in SUBSTITUTES:
		if not played.has(clip):
			played[clip] = clips.keys()[0]
			for other: StringName in SUBSTITUTES[clip]:
				if played.has(other):
					played[clip] = other
					break
			note("has no clip '%s', playing '%s'" % [clip, played[clip]])
	for gait: StringName in [&"walk", &"run"]:
		if not clips.has(gait):
			note("has no clip '%s'" % gait)
	if not rig.has_feet():
		note("has no foot bones that can be told by their place: ground speeds are defaults")
	if not rig.has_upper_body():
		note("has no upper body that can be told from the legs: attacks always take the whole body")
	gait_map = GaitMap.new(metrics, clips, entry.speeds)
	graph = AnimationGraph.new(root, player, gait_map, played, _upper_body_tracks())


## The tracks that move the upper body, for the one-shots' filter.
func _upper_body_tracks() -> Array[NodePath]:
	var paths: Dictionary[NodePath, bool] = {}
	for clip: StringName in clips:
		for track: int in clips[clip].get_track_count():
			var path: NodePath = clips[clip].track_get_path(track)
			if not paths.has(path):
				paths[path] = skeleton.find_bone(path.get_concatenated_subnames()) in rig.upper_body
	var upper: Array[NodePath] = []
	for path: NodePath in paths:
		if paths[path]:
			upper.append(path)
	return upper


## From the sidecar where it says so, else measured on the clip, else shares of its length.
func _attack_timing(attack: StringName) -> Dictionary:
	var length: float = clips[attack].length
	var known: Dictionary = entry.attacks.get(attack, {})
	for key: String in known:
		if float(known[key]) > length:
			note("%s: %s at %.2f s lies beyond the clip's end (%.2f s), ignoring what the sidecar says" % [attack, key, known[key], length])
			known = {}
			break
	var scale_to_clip: float = length / DEFAULT_ATTACK["duration"]
	var timing: Dictionary = {
		"duration": length,
		"hit_start": DEFAULT_ATTACK["hit_start"] * scale_to_clip,
		"hit_end": DEFAULT_ATTACK["hit_end"] * scale_to_clip,
		"recover": length * RECOVER_SHARE,
	}
	if not (known.has("hit_start") and known.has("hit_end")):
		timing.merge(metrics.hit_window(clips[attack], Vector3(0.0, blade.y, 0.0)), true)
		timing.erase("top_speed")
	timing.merge(known, true)
	timing.recover = clampf(timing.recover, timing.hit_end, length)
	timing.chain = clampf(float(timing.get("chain", timing.recover)), timing.hit_end, timing.recover)
	return timing


func _attach_sword() -> void:
	if rig == null or rig.weapon < 0:
		note("has no bone '%s': the sword is hidden" % RigShape.WEAPON_BONE)
		return
	hand = BoneAttachment3D.new()
	hand.name = "WeaponHand"
	skeleton.add_child(hand)
	hand.bone_name = RigShape.WEAPON_BONE
	var sword: Node3D = _load_sword()
	ModelLook.finish(sword)
	hand.add_child(sword)
	blade = entry.blade if entry.blade != Vector2.ZERO else _blade_span(sword)


func _load_sword() -> Node3D:
	if _sword_scene != null:
		return _sword_scene.instantiate() as Node3D
	note("finds no sword at %s and carries a plain blade" % entry.sword)
	var box := BoxMesh.new()
	box.size = Vector3(0.05, 0.9, 0.012)
	var plain := MeshInstance3D.new()
	plain.mesh = box
	plain.position.y = 0.35
	var holder := Node3D.new()
	holder.add_child(plain)
	return holder


## Heights along the weapon's +Y at which the blade begins (just above the widest part, the
## crossguard) and ends, from the vertices of its meshes.
static func _blade_span(sword: Node3D) -> Vector2:
	var widest: float = 0.0
	var points: PackedVector3Array = []
	for node: Node in [sword] + sword.find_children("*", "MeshInstance3D", true, false):
		if not node is MeshInstance3D:
			continue
		var instance := node as MeshInstance3D
		var place: Transform3D = instance.transform if instance != sword else Transform3D.IDENTITY
		for surface: int in instance.mesh.get_surface_count():
			for point: Vector3 in instance.mesh.surface_get_arrays(surface)[Mesh.ARRAY_VERTEX]:
				points.append(place * point)
				widest = maxf(widest, absf(points[-1].x))
	var guard: float = 0.0
	var tip: float = 0.0
	for point: Vector3 in points:
		tip = maxf(tip, point.y)
		if absf(point.x) > widest * 0.9:
			guard = maxf(guard, point.y)
	# A weapon without a crossguard (the plain box) is as wide at the tip as anywhere.
	return Vector2(guard if guard < tip * 0.5 else 0.0, tip)
