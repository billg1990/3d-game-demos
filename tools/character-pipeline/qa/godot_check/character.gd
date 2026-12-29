extends RefCounted
## The model under test: finds its parts by type, poses it and attaches the sword.
## Used by logic_check.gd and render_check.gd.

const WEAPON_BONE := "weapon_r"

var root: Node3D
var skeleton: Skeleton3D
var player: AnimationPlayer
var config: Dictionary
var weapon: BoneAttachment3D
var problem: String = ""
## Loop mode of every clip as the importer left it.
var imported_loops: Dictionary = {}


func _init() -> void:
	config = JSON.parse_string(FileAccess.get_file_as_string("res://config.json"))
	var scene: PackedScene = load("res://character.glb")
	if scene == null:
		problem = "character.glb did not import"
		return
	root = scene.instantiate()
	skeleton = first(root, "Skeleton3D") as Skeleton3D
	player = first(root, "AnimationPlayer") as AnimationPlayer
	if skeleton == null:
		problem = "the imported scene has no Skeleton3D"
	elif player == null:
		problem = "the imported scene has no AnimationPlayer"
	else:
		player.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
		for clip: String in player.get_animation_list():
			imported_loops[clip] = player.get_animation(clip).loop_mode
		# Godot does not loop clips named "idle" or "walk" by itself; the game sets this in code, so does the check.
		for clip: String in config.loops:
			if player.has_animation(clip):
				player.get_animation(clip).loop_mode = Animation.LOOP_LINEAR


## Puts the sword (or a stand-in blade when no file was given) on the weapon bone.
func attach_sword() -> bool:
	if skeleton.find_bone(WEAPON_BONE) < 0:
		return false
	weapon = BoneAttachment3D.new()
	weapon.name = "Weapon"
	skeleton.add_child(weapon)
	weapon.bone_name = WEAPON_BONE
	if ResourceLoader.exists("res://sword.glb"):
		weapon.add_child((load("res://sword.glb") as PackedScene).instantiate())
	else:
		var blade := MeshInstance3D.new()
		var box := BoxMesh.new()
		box.size = Vector3(0.04, 0.9, 0.012)
		var steel := StandardMaterial3D.new()
		steel.albedo_color = Color(0.7, 0.72, 0.75)
		steel.metallic = 1.0
		steel.roughness = 0.35
		box.material = steel
		blade.mesh = box
		blade.position.y = 0.35
		weapon.add_child(blade)
	return true


## Shows `clip` at `time`; the rest pose when `clip` is empty.
func pose(clip: String, time: float) -> void:
	player.stop()
	skeleton.reset_bone_poses()
	if clip != "":
		player.play(clip, 0.0)
		player.seek(time, true)


func positions() -> Array:
	var to_root: Transform3D = root.global_transform.affine_inverse() * skeleton.global_transform
	var out: Array = []
	for i: int in skeleton.get_bone_count():
		var p: Vector3 = to_root * skeleton.get_bone_global_pose(i).origin
		out.append([p.x, p.y, p.z])
	return out


## Highest point of the sword along the bone's +Y.
func blade_length() -> float:
	var top: float = 0.0
	for node: Node in weapon.find_children("*", "MeshInstance3D", true, false):
		var mesh := node as MeshInstance3D
		var box: AABB = weapon.global_transform.affine_inverse() * mesh.global_transform * mesh.get_aabb()
		top = maxf(top, box.end.y)
	return top


static func first(node: Node, type: String) -> Node:
	if node.is_class(type):
		return node
	for child: Node in node.get_children():
		var found: Node = first(child, type)
		if found != null:
			return found
	return null
