extends "res://render_check.gd"
## Draws several characters side by side in their idle pose, from the front and from behind (final_previews.py).
## lineup.json: {"characters": [{"glb": "0.glb", "sword": "s0.glb"}, ...]}, left to right in both pictures.

const SPACING: float = 1.25


func _run() -> void:
	var listed: Array = JSON.parse_string(FileAccess.get_file_as_string("res://lineup.json")).characters
	_build_stage()
	var people: Array[Node3D] = []
	for entry: Dictionary in listed:
		var person: Node3D = (load("res://" + str(entry.glb)) as PackedScene).instantiate()
		viewport.add_child(person)
		people.append(person)
		var hand := BoneAttachment3D.new()
		(Character.first(person, "Skeleton3D") as Skeleton3D).add_child(hand)
		hand.bone_name = Character.WEAPON_BONE
		hand.add_child((load("res://" + str(entry.sword)) as PackedScene).instantiate())
		var player := Character.first(person, "AnimationPlayer") as AnimationPlayer
		player.play("idle")
		player.seek(0.0, true)
		player.pause()
	viewport.size = Vector2i(1800, 640)
	camera.fov = 25.0
	post.visible = true
	for view: Array in [["front", 1.0], ["back", -1.0]]:
		var side: float = view[1]
		for i: int in people.size():
			people[i].position.x = side * SPACING * (i - (people.size() - 1) * 0.5)
		post.position.x = side * SPACING * (people.size() * 0.5 - 0.1)
		camera.look_at_from_position(Vector3(0, 1.5, 5.4 * side), Vector3(0, 0.98, 0))
		for i: int in 3:
			await _draw()
		viewport.get_texture().get_image().save_png("res://lineup_%s.png" % view[0])
	quit(0)
