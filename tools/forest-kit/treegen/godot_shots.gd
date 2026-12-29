extends SceneTree
# Renders a JSON list of shots with GLBs loaded at run time and stock materials (see godot_check.py).
#   godot --path <any project> --rendering-driver vulkan --script godot_shots.gd -- shots.json

func _initialize() -> void:
	var shots: Array = JSON.parse_string(FileAccess.get_file_as_string(OS.get_cmdline_user_args()[0]))
	var cache := {}
	root.msaa_3d = Viewport.MSAA_4X
	for shot in shots:
		var size := Vector2i(shot.size[0], shot.size[1])
		root.size = size
		DisplayServer.window_set_size(size)
		var world := Node3D.new()
		root.add_child(world)
		var env := Environment.new()
		env.background_mode = Environment.BG_COLOR
		env.background_color = Color("#a9c4dc")
		env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
		env.ambient_light_color = Color("#9db8d6")
		env.ambient_light_energy = 0.7
		env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
		env.tonemap_white = 4.0
		var holder := WorldEnvironment.new()
		holder.environment = env
		world.add_child(holder)
		var sun := DirectionalLight3D.new()
		world.add_child(sun)
		sun.look_at_from_position(Vector3(0.42, 0.67, 0.61), Vector3.ZERO)
		sun.light_color = Color("#fff1d6")
		sun.light_energy = 1.6
		sun.shadow_enabled = true
		sun.directional_shadow_max_distance = shot.get("shadow", 60.0)
		var ground := MeshInstance3D.new()
		var plane := PlaneMesh.new()
		plane.size = Vector2(400, 400)
		ground.mesh = plane
		var soil := StandardMaterial3D.new()
		soil.albedo_color = Color("#5d6b38")
		ground.material_override = soil
		world.add_child(ground)
		for p in shot.get("people", []):
			var capsule := MeshInstance3D.new()
			var shape := CapsuleMesh.new()
			shape.radius = 0.28
			shape.height = 1.8
			capsule.mesh = shape
			capsule.position = Vector3(p[0], 0.9, p[1])
			world.add_child(capsule)
		for t in shot.trees:  # [file, node, x, z, yaw, scale]
			if not cache.has(t[0]):
				var state := GLTFState.new()
				var doc := GLTFDocument.new()
				doc.append_from_file(t[0], state)
				cache[t[0]] = doc.generate_scene(state)
			var tree: Node3D = cache[t[0]].find_child(t[1], true, false).duplicate()
			tree.position = Vector3(t[2], 0, t[3])
			tree.rotation.y = t[4]
			tree.scale = Vector3.ONE * t[5]
			world.add_child(tree)
		var cam := Camera3D.new()
		world.add_child(cam)
		cam.fov = shot.fov
		cam.far = 500.0
		cam.look_at_from_position(Vector3(shot.eye[0], shot.eye[1], shot.eye[2]), Vector3(shot.target[0], shot.target[1], shot.target[2]))
		cam.current = true
		for i in 3:
			await process_frame
		await RenderingServer.frame_post_draw
		root.get_texture().get_image().save_png(shot.out)
		world.free()
	quit()
