class_name PlayerCase
extends TestCase
## Shared by the tests that drive the player: scripted controls and small measuring helpers.

const DT := 1.0 / 60.0

var player: Player
var world: GameWorld
var rig: FollowCamera
var hud: HUD
var intent := PlayerIntent.new()


## Finds the parts of the running scene and takes over the controls.
func take_over(fake_visual := false) -> void:
	var main: Node = DevTools.main()
	player = main.get_node("Player") as Player
	world = main.get_node("World") as GameWorld
	rig = main.get_node("CameraRig") as FollowCamera
	hud = main.get_node("HUD") as HUD
	if fake_visual:
		player.set_visual(FakeVisual.new())
	player.scripted_intent = intent
	# The camera would turn while the player runs, and with it the meaning of "forward".
	rig.auto_turn_speed = 0.0
	await ticks(2)


func ticks(n: int) -> void:
	for i: int in n:
		await get_tree().physics_frame


func seconds(time: float) -> void:
	await ticks(roundi(time / DT))


func release_all() -> void:
	intent.move = Vector2.ZERO
	intent.walk = false
	intent.sprint = false
	intent.jump_held = false


## Puts the player somewhere, standing still, the camera looking along `yaw` (radians).
func place(x: float, z: float, yaw := 0.0, y := NAN) -> void:
	release_all()
	player.facing_yaw = yaw
	player.teleport(Vector3(x, world.get_ground_height(x, z) if is_nan(y) else y, z))
	rig.set_view(yaw, 0.2, 4.2)
	await ticks(3)


## The way over a bridge: {"from": Vector3, "to": Vector3}, both on the ground `margin` metres beyond the ends
## of the deck. The level names only the middle of the bridge, so this looks for the direction in which
## there is a deck above the ground for longest.
func bridge_way(middle: Vector3, margin := 2.0) -> Dictionary:
	const STEPS := 90
	var lengths: Array[float] = []
	for i: int in STEPS:
		var probe := Vector3(sin(i * PI / STEPS), 0.0, cos(i * PI / STEPS))
		lengths.append(_deck_length(middle, probe) + _deck_length(middle, -probe))
	# The two diagonals of the deck are its longest lines; its axis lies in the middle between them.
	var longest: float = lengths.max()
	var first: int = lengths.find(longest)
	var sum: float = 0.0
	var count: int = 0
	for offset: int in range(-STEPS / 4, STEPS / 4):
		if lengths[posmod(first + offset, STEPS)] >= longest - 0.8:
			sum += offset
			count += 1
	var yaw: float = (first + sum / count) * PI / STEPS
	var along := Vector3(sin(yaw), 0.0, cos(yaw))
	return {
		"from": middle - along * (_deck_length(middle, -along) + margin),
		"to": middle + along * (_deck_length(middle, along) + margin),
	}


func _deck_length(middle: Vector3, along: Vector3) -> float:
	var length: float = 0.0
	while length < 30.0:
		var at: Vector3 = middle + along * (length + 0.25)
		var ground: float = world.get_ground_height(at.x, at.z)
		var line := PhysicsRayQueryParameters3D.create(
			Vector3(at.x, middle.y + 0.7, at.z), Vector3(at.x, minf(ground, middle.y) - 0.2, at.z),
			Player.LAYER_WORLD, [player.get_rid()]
		)
		var hit: Dictionary = world.get_world_3d().direct_space_state.intersect_ray(line)
		if hit.is_empty() or hit.position.y < ground + 0.12:
			break
		length += 0.25
	return length


func forward() -> void:
	intent.move = Vector2(0.0, 1.0)


func flat_speed() -> float:
	return player.get_horizontal_speed()


## Presses Space once and keeps it down if `hold`.
func jump(hold: bool) -> void:
	intent.jump_pressed = true
	intent.jump_held = hold


func attack() -> void:
	intent.attack_pressed = true
