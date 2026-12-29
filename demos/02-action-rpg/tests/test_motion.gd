extends PlayerCase
## Two frames are drawn per physics tick (as on the owner's 120 Hz display with physics at 60): the
## drawn body and the camera must advance by nearly the same step in every frame. If a position is
## taken from the physics body instead of the interpolated one, the steps read 0, 2x, 0, 2x.
## The harness runs at 60 frames a second, so the test halves the physics rate instead.
## scene: res://scenes/arena.tscn


func _ready() -> void:
	await take_over(true)
	Engine.physics_ticks_per_second = 30
	var notes: PackedStringArray = []
	for sprint: bool in [false, true] as Array[bool]:
		await place(-26.0, -4.0, PI / 2.0)
		forward()
		intent.sprint = sprint
		await get_tree().create_timer(1.0, true).timeout
		var step: float = (player.sprint_speed if sprint else player.jog_speed) / 60.0
		var visual: Vector2 = Vector2(INF, 0.0)
		var pivot: Vector2 = Vector2(INF, 0.0)
		var camera: Vector2 = Vector2(INF, 0.0)
		var body: Vector2 = Vector2(INF, 0.0)
		var before: Array[float] = []
		for i: int in 90:
			# After all _process calls, just before drawing.
			await get_tree().process_frame
			await get_tree().create_timer(0.0).timeout
			var now: Array[float] = [
				player.visual.get_global_transform_interpolated().origin.x, rig.get_pivot().x,
				rig.camera.global_position.x, player.global_position.x,
			]
			if not before.is_empty():
				visual = _range(visual, now[0] - before[0])
				pivot = _range(pivot, now[1] - before[1])
				camera = _range(camera, now[2] - before[2])
				body = _range(body, now[3] - before[3])
			before = now
		for part: Array in [["body as drawn", visual], ["camera pivot", pivot], ["camera", camera]]:
			var steps: Vector2 = part[1]
			check(steps.x > 0.9 * step and steps.y < 1.1 * step, "%s steps %.4f to %.4f m, expected %.4f" % [
				part[0], steps.x, steps.y, step
			])
		# The test itself works only if the raw body does stutter.
		check(body.x < 0.1 * step and body.y > 1.9 * step, "raw body steps %.4f to %.4f m" % [body.x, body.y])
		notes.append("%.2f m/s: drawn body %.4f..%.4f, camera %.4f..%.4f, raw body %.4f..%.4f m per frame" % [
			step * 60.0, visual.x, visual.y, camera.x, camera.y, body.x, body.y
		])
	done(" | ".join(notes))


static func _range(so_far: Vector2, value: float) -> Vector2:
	return Vector2(minf(so_far.x, value), maxf(so_far.y, value))
