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
