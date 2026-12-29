extends SceneTree
# In-engine look at knight_a.glb with real clips. Copy it, the GLB and the UAL .gltf/.bin into a scratch Godot 4.8 project,
# run `godot --headless --import`, then:
#   xvfb-run -a godot --path <project> --resolution 640x640 --fixed-fps 30 -s godot_view.gd -- <outdir> SHOT [SHOT ...]
# SHOT = name,clip,seconds,azimuth(0 front, 180 back),distance,camera height above target,target (metres or bone name),fov

func find(n, cls):
	if n.get_class() == cls: return n
	for c in n.get_children():
		var r = find(c, cls)
		if r: return r
	return null

func _initialize():
	await process_frame
	RenderingServer.render_loop_enabled = false # only draw the frames that are saved (needs --fixed-fps)
	var args = OS.get_cmdline_user_args()
	var w = Node3D.new(); root.add_child(w)
	var env = Environment.new()
	var sky = Sky.new(); var sm = ProceduralSkyMaterial.new()
	sm.sky_top_color = Color(0.25, 0.45, 0.80); sm.sky_horizon_color = Color(0.72, 0.80, 0.84)
	sm.ground_horizon_color = Color(0.30, 0.36, 0.22); sm.ground_bottom_color = Color(0.12, 0.13, 0.07)
	sky.sky_material = sm
	env.background_mode = Environment.BG_SKY; env.sky = sky
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	var we = WorldEnvironment.new(); we.environment = env; w.add_child(we)
	var sun = DirectionalLight3D.new(); sun.light_energy = 1.3; sun.light_color = Color(1, 0.95, 0.86); sun.shadow_enabled = true
	w.add_child(sun)
	var g = MeshInstance3D.new(); var pm = PlaneMesh.new(); pm.size = Vector2(40, 40); g.mesh = pm
	var gm = StandardMaterial3D.new(); gm.albedo_color = Color(0.30, 0.36, 0.20); gm.roughness = 1; g.material_override = gm; w.add_child(g)
	var k = load("res://knight_a.glb").instantiate(); w.add_child(k)
	var u = load("res://AnimationLibrary_Godot_Standard.gltf").instantiate()
	var ap: AnimationPlayer = find(u, "AnimationPlayer"); u.remove_child(ap); k.add_child(ap); ap.root_node = ap.get_path_to(k)
	var sk: Skeleton3D = find(k, "Skeleton3D")
	var cam = Camera3D.new(); w.add_child(cam); cam.current = true
	for i in range(1, args.size()):
		var s = args[i].split(",")
		ap.play(s[1]); ap.seek(float(s[2]), true); ap.pause()
		await process_frame
		var hips = sk.get_bone_global_pose(sk.find_bone("DEF-hips")).origin
		var t = Vector3(hips.x, float(s[6]), hips.z)
		if not s[6].is_valid_float(): t = sk.get_bone_global_pose(sk.find_bone(s[6])).origin
		var a = deg_to_rad(float(s[3])); var d = float(s[4])
		cam.fov = float(s[7])
		cam.look_at_from_position(t + Vector3(sin(a) * d, float(s[5]), cos(a) * d), t)
		sun.rotation_degrees = Vector3(-48, float(s[3]) + 35.0, 0)
		RenderingServer.render_loop_enabled = true
		for j in 4: await process_frame
		await RenderingServer.frame_post_draw
		root.get_texture().get_image().save_png(args[0] + "/" + s[0] + ".png")
		RenderingServer.render_loop_enabled = false
		print("shot ", s[0])
	quit()
