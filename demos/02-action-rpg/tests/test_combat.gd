extends PlayerCase
## When a swing starts, what it locks, how swings follow each other and what the blade hits.
## The visual is a test double with known timings (tests/arena/fake_visual.gd).
## scene: res://scenes/arena.tscn

const TIMINGS: Array[Dictionary] = [
	{"duration": 0.9, "hit_start": 0.3, "hit_end": 0.45, "chain": 0.5, "recover": 0.6},
	{"duration": 1.5, "hit_start": 0.7, "hit_end": 0.8, "chain": 0.8, "recover": 1.2},
	{"duration": 0.4, "hit_start": 0.05, "hit_end": 0.2, "chain": 0.4, "recover": 0.4},
]

var visual: FakeVisual
var arena: ArenaWorld
var posts: Array[TrainingPost] = []
var _landed: int = 0


func _ready() -> void:
	_test_rules_alone()
	await take_over(true)
	visual = player.visual as FakeVisual
	arena = world as ArenaWorld
	for post: Node in DevTools.main().get_node("Posts").get_children():
		posts.append(post as TrainingPost)
	check(posts.size() == 4, "three training posts by the start and one on the map's only good spot")
	check(posts[3].global_position.is_equal_approx(Vector3(27.0, 0.0, -27.0)), "at its place")
	check_near(posts[3].global_rotation.y, 1.0, 0.001, "facing the way the map says")
	# A taken spot is moved a little.
	var moved: Vector3 = DevTools.main().call(&"find_post_spot", ArenaWorld.PILLAR)
	check_between(moved.distance_to(ArenaWorld.PILLAR), 0.85, 1.1, "metres from the pillar")
	player.hit_landed.connect(func(_target: Node3D, _at: Vector3) -> void: _landed += 1)
	for timing: Dictionary in TIMINGS:
		visual.first_timing = timing
		await _test_commit(timing)
		await _test_queue(timing)
		await _test_cancel(timing)
	visual.first_timing = TIMINGS[0]
	await _test_chain()
	await _test_air()
	await _test_upper_body()
	await _test_sector()
	await _test_hit_stop()
	await _test_post()
	await _test_real_click()
	done()


## PlayerRules needs no scene.
func _test_rules_alone() -> void:
	var rules := PlayerRules.new()
	rules.reset()
	rules.begin_tick(DT, true, false)
	check(rules.take_jump(), "jump from the ground")
	check(not rules.take_jump(), "one press, one jump")
	rules.end_tick(DT, false)
	check(rules.state == PlayerRules.State.AIR and rules.get_state_name() == "Air", "in the air")
	rules.begin_tick(DT, true, true)
	check(not rules.take_jump() and rules.take_attack(2) == -1, "neither jump nor attack in the air")
	rules.end_tick(DT, true)
	rules.begin_tick(DT, false, false)
	check(rules.take_attack(2) == 0, "the press is remembered until landing")
	rules.start_attack(0, {})
	check(rules.has_recovered(), "an attack without timings locks nothing")


## Next to nothing, at the edge of the running lane.
func _start(yaw := 0.0) -> void:
	await place(0.0, -4.0, yaw)
	visual.attacks.clear()
	visual.jumps = 0
	visual.cancels = 0
	arena.slashes.clear()


func _test_commit(timing: Dictionary) -> void:
	var what: String = "timing %.1f: " % timing.duration
	await _start()
	var from: Vector3 = player.global_position
	attack()
	await ticks(2)
	check(player.rules.state == PlayerRules.State.ATTACK, what + "the swing starts")
	check(visual.attacks == ([0] as Array[int]), what + "attack 0 plays once")
	# Steering and jumping do nothing until the swing has recovered.
	intent.move = Vector2(1.0, 0.0)
	jump(true)
	await seconds((timing.recover as float) - 5.0 * DT)
	var moved: Vector3 = player.global_position - from
	check(visual.jumps == 0 and player.is_grounded(), what + "no jump before it has recovered")
	check(absf(moved.x) < 0.01, what + "no steering, sideways %.2f" % moved.x)
	check_near(moved.z, player.lunge_distance, 0.03, what + "the lunge")
	check(arena.slashes.size() == 1, what + "the world hears of the swing once")
	await ticks(8)
	check(player.rules.state == PlayerRules.State.GROUND, what + "movement takes over after that")
	check(visual.cancels == int(timing.recover < timing.duration), what + "and cuts the clip short")

	# From a sprint the body stops quickly; a held direction turns the swing.
	await _start(PI / 2.0)
	forward()
	intent.sprint = true
	await seconds(0.5)
	from = player.global_position
	intent.move = Vector2(1.0, 0.0)
	attack()
	await ticks(1)
	release_all()
	await seconds(timing.hit_start as float)
	check(absf(angle_difference(player.facing_yaw, 0.0)) < 0.15 or timing.hit_start < 0.1,
		what + "turns to the held side before the cut, yaw %.2f" % player.facing_yaw)
	await seconds(0.3)
	check(player.global_position.distance_to(from) < 1.4, what + "stops from a sprint")
	await seconds(timing.duration as float)
	check(player.rules.state == PlayerRules.State.GROUND, what + "ends by itself")


func _test_queue(timing: Dictionary) -> void:
	var what: String = "timing %.1f: " % timing.duration
	await _start()
	attack()
	await seconds((timing.hit_start as float) * 0.5)
	attack()
	await seconds(timing.duration as float)
	check(visual.attacks.size() == 1, what + "a press before the cut is not a second swing")
	await seconds(0.2)

	await _start()
	attack()
	await seconds((timing.hit_start as float) + 0.05)
	attack()
	await seconds((timing.chain as float) - (timing.hit_start as float) - 0.1)
	check(visual.attacks.size() == 1, what + "the second swing waits for the first")
	await seconds(0.1)
	check(visual.attacks == ([0, 1] as Array[int]), what + "then it comes, and alternates")
	await seconds((timing.duration as float) + 0.05)
	attack()
	await ticks(2)
	check(visual.attacks[-1] == 0, what + "after a pause the first attack again")
	await seconds(timing.duration as float)
	check(arena.slashes.size() == visual.attacks.size(), what + "every swing reaches the world")


## Two attacks with different timings: each link starts at the "chain" moment of the one before.
func _test_chain() -> void:
	visual.second_timing = {"duration": 1.1, "hit_start": 0.35, "hit_end": 0.5, "chain": 0.7, "recover": 0.9}
	await _start()
	# The tick in which each swing starts, with a click soon after every cut.
	var starts: Array[int] = []
	attack()
	for i: int in 200:
		await ticks(1)
		if visual.attacks.size() > starts.size():
			starts.append(i)
		if starts.size() < 4 and i - starts[-1] == 24:
			attack()
	check(visual.attacks == ([0, 1, 0, 1] as Array[int]), "four clicks alternate: %s" % [visual.attacks])
	check(starts[1] - starts[0] == 30 and starts[2] - starts[1] == 42 and starts[3] - starts[2] == 30,
		"links after 0.5, 0.7 and 0.5 s: ticks %s" % [starts])
	check(arena.slashes.size() == 4, "and all four cut")
	# Between chain and recover a click follows on at once; after recover it starts a new series.
	await _start()
	attack()
	await seconds(0.54)
	attack()
	await ticks(2)
	check(visual.attacks == ([0, 1] as Array[int]), "a late click still joins")
	await seconds(0.93)
	attack()
	await ticks(2)
	check(visual.attacks == ([0, 1, 0] as Array[int]), "one after the recovery begins again")
	await seconds(1.2)
	# Each link turns to the held side.
	await _start()
	attack()
	await seconds(0.4)
	attack()
	intent.move = Vector2(1.0, 0.0)
	await seconds(0.3)
	release_all()
	check(player.rules.attack_index == 1, "the second link runs")
	check(absf(angle_difference(player.facing_yaw, -PI / 2.0)) < 0.1, "turned to the right: %.2f" % player.facing_yaw)
	await seconds(1.2)
	# A character with one attack repeats it.
	visual.attack_count = 1
	await _start()
	attack()
	await seconds(0.4)
	attack()
	await seconds(0.2)
	check(visual.attacks == ([0, 0] as Array[int]), "one attack follows itself")
	visual.attack_count = 2
	visual.second_timing = {}
	await seconds(1.2)


func _test_cancel(timing: Dictionary) -> void:
	await _start()
	attack()
	await seconds((timing.recover as float) + 0.03)
	jump(true)
	await ticks(3)
	check(visual.jumps == 1, "timing %.1f: a jump cancels the end of a swing" % timing.duration)
	check(not visual.is_attacking(), "and stops the clip")
	await seconds(1.0)


func _test_air() -> void:
	await _start()
	jump(true)
	await seconds(0.3)
	attack()
	await seconds(1.0)
	check(visual.attacks.is_empty(), "a press high in the air is forgotten")
	await _start()
	jump(true)
	await ticks(3)
	while player.global_position.y > 0.35 or player.velocity.y > 0.0:
		await ticks(1)
	attack()
	await ticks(1)
	check(visual.attacks.is_empty(), "no swing in the air")
	await seconds(0.2)
	check(visual.attacks.size() == 1, "a press just before landing swings on landing")
	await seconds(1.0)
	# Off a ledge during a swing: the swing ends.
	await place(26.0, 2.3, PI)
	attack()
	await seconds(0.6)
	check(player.rules.state != PlayerRules.State.ATTACK, "lunging off a ledge ends the swing")
	await seconds(1.0)


func _test_upper_body() -> void:
	visual.attack_style = CharacterVisual.AttackStyle.UPPER_BODY
	await _start()
	forward()
	await seconds(0.5)
	attack()
	await seconds(0.25)
	check(player.rules.state == PlayerRules.State.ATTACK, "swings while moving")
	check_near(flat_speed(), player.walk_speed, 0.01, "at walk pace")
	intent.move = Vector2(1.0, 0.0)
	await seconds(0.2)
	check(player.velocity.x < -1.0, "and still steers")
	await seconds(1.0)
	check_near(flat_speed(), player.jog_speed, 0.01, "then jogs on")
	visual.attack_style = CharacterVisual.AttackStyle.COMMIT


## Swings from a place `distance` in front of the middle post, looking `off` degrees past it. Returns
## how many hits that made on the post. No lunge, so that the distance is exact.
func _swing_at_post(distance: float, off: float) -> int:
	var post: TrainingPost = posts[1]
	var towards: float = 0.0
	await place(post.global_position.x, post.global_position.z - distance, towards + deg_to_rad(off))
	var before: int = post.hits
	attack()
	await seconds(1.1)
	return post.hits - before


func _test_sector() -> void:
	player.lunge_distance = 0.0
	for off: float in [0.0, 40.0, -40.0, 65.0, -65.0] as Array[float]:
		check((await _swing_at_post(1.4, off)) == 1, "hit once at %.0f degrees" % off)
	for off: float in [80.0, -80.0, 180.0] as Array[float]:
		check((await _swing_at_post(1.4, off)) == 0, "no hit at %.0f degrees" % off)
	check((await _swing_at_post(1.95, 0.0)) == 1, "hit at the end of the reach")
	check((await _swing_at_post(2.3, 0.0)) == 0, "no hit beyond it")
	player.lunge_distance = 0.6
	check((await _swing_at_post(2.4, 0.0)) == 1, "the lunge carries the blade to the post")
	# Two targets in one swing, and one behind a wall.
	var extra := TrainingPost.new()
	DevTools.main().add_child(extra)
	extra.global_position = posts[1].global_position + Vector3(0.8, 0.0, 0.0)
	var landed: int = _landed
	check((await _swing_at_post(1.4, 10.0)) == 1 and extra.hits == 1, "two posts in one swing")
	check(_landed == landed + 2, "both are reported")
	extra.global_position = Vector3(-4.0, 0.0, 20.7)
	extra.hits = 0
	await place(-4.0, 19.4)
	attack()
	await seconds(1.0)
	check(extra.hits == 0, "not through a wall")
	extra.queue_free()
	await ticks(2)


## The blow stops body and clip for exactly the asked number of ticks, and equal runs stay equal.
func _test_hit_stop() -> void:
	var lengths: Array[int] = []
	for stop: int in [0, 3, 3] as Array[int]:
		player.hit_stop_ticks = stop
		var post: TrainingPost = posts[1]
		await place(post.global_position.x, post.global_position.z - 1.4)
		attack()
		var count: int = 0
		await ticks(1)
		while player.rules.state == PlayerRules.State.ATTACK or count < 5:
			await ticks(1)
			count += 1
		lengths.append(count)
	check(lengths[1] - lengths[0] == 3 and lengths[2] == lengths[1], "hit-stop lengths %s" % [lengths])


func _test_post() -> void:
	var post: TrainingPost = posts[1]
	await seconds(3.0)
	check(post.get_tilt() == 0.0, "the post is at rest")
	post.take_hit(HitInfo.new(post.global_position + Vector3.UP, Vector3(0.0, 0.0, 1.0)))
	var most: float = 0.0
	var away: float = 0.0
	for i: int in 240:
		await ticks(1)
		most = maxf(most, post.get_tilt())
		if i == 3:
			# Up for a node that leans away from the blow points along the blow.
			away = (post.get_child(1) as Node3D).global_basis.y.z
	check(away > 0.05, "leans away from the blow, %.3f" % away)
	check_between(most, 6.0, 12.0, "degrees of the first swing")
	check(post.get_tilt() == 0.0, "settled after 4 s")


func _test_real_click() -> void:
	await _start()
	player.scripted_intent = null
	await _click()
	check(rig.pointer_captured, "the first click captures the pointer")
	await seconds(0.3)
	check(visual.attacks.is_empty(), "and does not swing")
	await _click()
	await ticks(2)
	check(visual.attacks.size() == 1, "the second click swings")
	await seconds(1.2)
	await _press(KEY_F)
	await ticks(2)
	check(visual.attacks.size() == 2, "so does F")
	await seconds(1.2)
	# macOS reports Ctrl+click as a right click with Ctrl held.
	await _click(MOUSE_BUTTON_RIGHT, true)
	await ticks(2)
	check(visual.attacks.size() == 3, "and a click while walking (Ctrl)")
	await seconds(1.2)
	await _click(MOUSE_BUTTON_RIGHT)
	await ticks(2)
	check(visual.attacks.size() == 3, "a plain right click does not")
	player.scripted_intent = intent


func _click(button := MOUSE_BUTTON_LEFT, ctrl := false) -> void:
	for pressed: bool in [true, false] as Array[bool]:
		var event := InputEventMouseButton.new()
		event.button_index = button
		event.pressed = pressed
		event.ctrl_pressed = ctrl
		Input.parse_input_event(event)
		await get_tree().process_frame


func _press(code: Key) -> void:
	for pressed: bool in [true, false] as Array[bool]:
		var event := InputEventKey.new()
		event.keycode = code
		event.physical_keycode = code
		event.pressed = pressed
		Input.parse_input_event(event)
		await get_tree().process_frame
