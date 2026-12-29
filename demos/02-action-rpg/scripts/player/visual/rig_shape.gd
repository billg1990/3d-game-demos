class_name RigShape
extends RefCounted
## Finds the parts of a skeleton the game needs (feet, hips, upper body) by their shape in the rest
## pose, because every character may name its bones differently. The one name it knows is weapon_r.
##
## What it expects of a character: it stands upright along +Y with the feet at y = 0, faces +Z, and
## its left and right legs are separate chains of bones that both hang from the hips.

const WEAPON_BONE: StringName = &"weapon_r"
## A foot bone must sit below this share of the character's height, or the rig has no foot bones.
const FOOT_HEIGHT_MAX: float = 0.12
## A bone nearer to the middle plane than this share of the height belongs to neither side.
const SIDE_MIN: float = 0.015

var skeleton: Skeleton3D
## Skeleton space to model space (the model's root node).
var to_model: Transform3D
## Rest position of every bone in model space.
var rest_positions: PackedVector3Array = []
## Bone index of weapon_r, or -1.
var weapon: int = -1
## The lowest bone on the left (+X) and on the right (-X), or -1.
var foot_left: int = -1
var foot_right: int = -1
## The bone both legs and the spine hang from, or -1.
var hips: int = -1
## Every bone from the first spine bone upwards (arms, head and weapon included). Empty if not found.
var upper_body: PackedInt32Array = []


func _init(p_skeleton: Skeleton3D, model_root: Node3D) -> void:
	skeleton = p_skeleton
	to_model = _transform_below(model_root, skeleton)
	for bone: int in skeleton.get_bone_count():
		rest_positions.append(to_model * skeleton.get_bone_global_rest(bone).origin)
	weapon = skeleton.find_bone(WEAPON_BONE)
	_find_feet()
	_find_upper_body()


func has_feet() -> bool:
	return foot_left >= 0 and foot_right >= 0


func has_upper_body() -> bool:
	return not upper_body.is_empty()


## The bone and its ancestors, from the root down.
func chain_to(bone: int) -> PackedInt32Array:
	var chain: PackedInt32Array = []
	while bone >= 0:
		chain.append(bone)
		bone = skeleton.get_bone_parent(bone)
	chain.reverse()
	return chain


func _find_feet() -> void:
	var top: float = 0.0
	for position: Vector3 in rest_positions:
		top = maxf(top, position.y)
	var left_y: float = top * FOOT_HEIGHT_MAX
	var right_y: float = left_y
	for bone: int in rest_positions.size():
		var position: Vector3 = rest_positions[bone]
		if position.x > top * SIDE_MIN and position.y < left_y:
			left_y = position.y
			foot_left = bone
		elif position.x < -top * SIDE_MIN and position.y < right_y:
			right_y = position.y
			foot_right = bone


## The hips are the deepest bone that both feet and the weapon hang from. The upper body is the
## hips' child that carries the weapon, with everything below it.
func _find_upper_body() -> void:
	if weapon < 0 or not has_feet():
		return
	var to_left: PackedInt32Array = chain_to(foot_left)
	var to_right: PackedInt32Array = chain_to(foot_right)
	var to_weapon: PackedInt32Array = chain_to(weapon)
	var spine: int = -1
	for depth: int in to_weapon.size():
		var bone: int = to_weapon[depth]
		if bone in to_left and bone in to_right:
			hips = bone
			spine = to_weapon[depth + 1] if depth + 1 < to_weapon.size() else -1
	# A foot under the spine bone would mean the legs hang from the chest: not a figure we know.
	if hips < 0 or spine < 0 or spine in to_left or spine in to_right:
		return
	var open: PackedInt32Array = [spine]
	while not open.is_empty():
		var bone: int = open[-1]
		open.remove_at(open.size() - 1)
		upper_body.append(bone)
		open.append_array(skeleton.get_bone_children(bone))


static func _transform_below(root: Node3D, node: Node3D) -> Transform3D:
	var result := Transform3D.IDENTITY
	var current: Node = node
	while current != null and current != root:
		if current is Node3D:
			result = (current as Node3D).transform * result
		current = current.get_parent()
	return result
