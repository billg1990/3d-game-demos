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
## ... and hang from a joint above this share of it. Helper bones for a foot's target lie on the
## ground too, but they hang from the root.
const LEG_HEIGHT_MIN: float = 0.3
## A bone nearer to the middle plane than this share of the height belongs to neither side.
const SIDE_MIN: float = 0.015
## A vertex this close to the lowest one of its foot belongs to the sole (metres).
const SOLE_THICKNESS_M: float = 0.015
## The outline of a sole is kept as its outermost points in this many directions.
const SOLE_DIRECTIONS: int = 8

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
## What each foot stands on: points under the sole of the mesh as [bone, point in the bone's space].
## Without a mesh it is the foot bone itself.
var sole_left: Array[Array] = []
var sole_right: Array[Array] = []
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
	if has_feet():
		_find_soles(model_root)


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
		if position.y >= maxf(left_y, right_y) or not _hangs_from_above(bone, top * LEG_HEIGHT_MIN):
			continue
		if position.x > top * SIDE_MIN and position.y < left_y:
			left_y = position.y
			foot_left = bone
		elif position.x < -top * SIDE_MIN and position.y < right_y:
			right_y = position.y
			foot_right = bone


func _hangs_from_above(bone: int, height: float) -> bool:
	while bone >= 0:
		if rest_positions[bone].y > height:
			return true
		bone = skeleton.get_bone_parent(bone)
	return false


## Collects, for each foot, the outline of the lowest vertices that move with the foot bone or with
## the ankle above it. Feet roll from heel to toe, so one bone alone never stands still for a whole step.
func _find_soles(model_root: Node3D) -> void:
	var clouds: Array[PackedVector3Array] = [[], []]
	var owners: Array[PackedInt32Array] = [[], []]
	var side_of: Dictionary[int, int] = {}
	for side: int in 2:
		for bone: int in _foot_bones([foot_left, foot_right][side]):
			side_of[bone] = side
	for node: Node in model_root.find_children("*", "MeshInstance3D", true, false):
		var instance := node as MeshInstance3D
		if instance.skin != null:
			_collect_vertices(instance, side_of, clouds, owners)
	sole_left = _outline(clouds[0], owners[0], foot_left)
	sole_right = _outline(clouds[1], owners[1], foot_right)


## The bones a foot consists of: the lowest one, the one above it if that is still near the ground
## (toe and ankle), and whatever hangs from them.
func _foot_bones(lowest: int) -> PackedInt32Array:
	var above: int = skeleton.get_bone_parent(lowest)
	var top: float = Array(rest_positions).map(func(p: Vector3) -> float: return p.y).max()
	var open: PackedInt32Array = [above if above >= 0 and rest_positions[above].y < top * FOOT_HEIGHT_MAX else lowest]
	var bones: PackedInt32Array = []
	while not open.is_empty():
		var bone: int = open[-1]
		open.remove_at(open.size() - 1)
		bones.append(bone)
		open.append_array(skeleton.get_bone_children(bone))
	return bones


func _collect_vertices(instance: MeshInstance3D, side_of: Dictionary[int, int], clouds: Array[PackedVector3Array],
		owners: Array[PackedInt32Array]) -> void:
	var bone_of_bind: PackedInt32Array = []
	for bind: int in instance.skin.get_bind_count():
		var bone: int = skeleton.find_bone(instance.skin.get_bind_name(bind))
		bone_of_bind.append(bone if bone >= 0 else instance.skin.get_bind_bone(bind))
	# In the rest pose a skinned vertex stands where its mesh has it, in the skeleton's space.
	for surface: int in instance.mesh.get_surface_count():
		var arrays: Array = instance.mesh.surface_get_arrays(surface)
		if arrays[Mesh.ARRAY_BONES] == null or arrays[Mesh.ARRAY_WEIGHTS] == null:
			continue
		var points: PackedVector3Array = to_model * (arrays[Mesh.ARRAY_VERTEX] as PackedVector3Array)
		var bones: PackedInt32Array = PackedInt32Array(arrays[Mesh.ARRAY_BONES])
		var weights: PackedFloat32Array = PackedFloat32Array(arrays[Mesh.ARRAY_WEIGHTS])
		var each: int = bones.size() / points.size()
		var highest: float = maxf(rest_positions[foot_left].y, rest_positions[foot_right].y) + 0.05
		for i: int in points.size():
			if points[i].y > highest:
				continue
			var strongest: int = i * each
			for k: int in range(i * each + 1, (i + 1) * each):
				if weights[k] > weights[strongest]:
					strongest = k
			var bone: int = bone_of_bind[bones[strongest]]
			if side_of.has(bone):
				clouds[side_of[bone]].append(points[i])
				owners[side_of[bone]].append(bone)


func _outline(cloud: PackedVector3Array, owner: PackedInt32Array, foot: int) -> Array[Array]:
	if cloud.size() < 4:
		return [[foot, Vector3.ZERO]]
	var lowest: float = INF
	for point: Vector3 in cloud:
		lowest = minf(lowest, point.y)
	var farthest: PackedFloat32Array = []
	var chosen: PackedInt32Array = []
	farthest.resize(SOLE_DIRECTIONS)
	farthest.fill(-INF)
	chosen.resize(SOLE_DIRECTIONS)
	for i: int in cloud.size():
		if cloud[i].y > lowest + SOLE_THICKNESS_M:
			continue
		for direction: int in SOLE_DIRECTIONS:
			var way := Vector2.from_angle(TAU * direction / SOLE_DIRECTIONS)
			var reach: float = way.x * cloud[i].x + way.y * cloud[i].z
			if reach > farthest[direction]:
				farthest[direction] = reach
				chosen[direction] = i
	var sole: Array[Array] = []
	var seen: Dictionary[int, bool] = {}
	for i: int in chosen:
		if not seen.has(i):
			seen[i] = true
			sole.append([owner[i], (to_model * skeleton.get_bone_global_rest(owner[i])).affine_inverse() * cloud[i]])
	return sole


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
