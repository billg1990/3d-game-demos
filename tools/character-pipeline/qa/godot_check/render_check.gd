extends SceneTree
## Drawn part of the check: poses the character and saves the pictures listed in config.json.
## Needs a display (xvfb-run) and a Vulkan driver (lavapipe is enough).

const Character := preload("res://character.gd")

## Camera position and target, in the character's space (it faces +Z), and vertical field of view.
const CAMERAS: Dictionary = {
	"front": [Vector3(0, 1.1, 4.2), Vector3(0, 0.95, 0), 32.0],
	"back": [Vector3(0, 1.1, -4.2), Vector3(0, 0.95, 0), 32.0],
	"side": [Vector3(4.6, 1.1, 0), Vector3(0, 0.95, 0), 32.0],
	"three_quarter": [Vector3(2.7, 1.5, 3.3), Vector3(0, 0.92, 0), 32.0],
	"wide_front": [Vector3(1.8, 1.5, 4.6), Vector3(0, 1.0, 0), 38.0],
	"face": [Vector3(0.45, 1.65, 1.5), Vector3(0, 1.45, 0), 30.0],
	"game": [Vector3(0, 2.5, -4.0), Vector3(0, 1.2, 0), 60.0],
}

var it: Character
var viewport: SubViewport
var camera: Camera3D
var post: Node3D


func _initialize() -> void:
	_run.call_deferred()


func _run() -> void:
	it = Character.new()
	if it.problem != "":
		print("CHECK FAIL ", it.problem)
		quit(1)
		return
	_build_stage()
	viewport.add_child(it.root)
	it.attach_sword()
	var began: int = Time.get_ticks_msec()
	it.pose("", 0.0)
	# The first frames compile shaders and fill the sky's reflection map.
	for i: int in 3:
		await _draw()
	print("renderer: ", RenderingServer.get_current_rendering_method(), " on ", RenderingServer.get_video_adapter_name())
	print("first frames: %.1f s" % ((Time.get_ticks_msec() - began) / 1000.0))
	began = Time.get_ticks_msec()
	var shots: Array = it.config.shots
	for shot: Dictionary in shots:
		await _shoot(shot)
	print("pictures: %d in %.1f s" % [shots.size(), (Time.get_ticks_msec() - began) / 1000.0])
	quit(0)


func _shoot(shot: Dictionary) -> void:
	viewport.size = Vector2i(shot.width, shot.height)
	var view: Array = CAMERAS[shot.camera]
	var zoom: float = it.config.get("zoom", 1.0)
	camera.look_at_from_position(view[0] * zoom, view[1] * zoom)
	camera.fov = view[2]
	it.root.visible = not shot.get("empty", false)
	post.visible = shot.get("post", false)
	if it.root.visible:
		it.pose(shot.clip, shot.time)
	await _draw()
	viewport.get_texture().get_image().save_png("res://" + str(shot.file))


## Draws one frame. Bone attachments and skinning follow the pose within the same frame.
func _draw() -> void:
	viewport.render_target_update_mode = SubViewport.UPDATE_ONCE
	await process_frame
	await RenderingServer.frame_post_draw


func _build_stage() -> void:
	viewport = SubViewport.new()
	viewport.own_world_3d = true
	viewport.msaa_3d = Viewport.MSAA_4X
	# Drawing is the slow part under a software renderer, so a frame is drawn only when a picture is taken.
	viewport.render_target_update_mode = SubViewport.UPDATE_DISABLED
	viewport.size = Vector2i(640, 800)
	root.add_child(viewport)
	camera = Camera3D.new()
	viewport.add_child(camera)
	camera.make_current()

	var sun := DirectionalLight3D.new()
	# From the front left and above, so the front has form shadows and the back view is not flat either.
	sun.rotation_degrees = Vector3(-48, 35, 0)
	sun.light_color = Color(1.0, 0.95, 0.86)
	sun.light_energy = 1.4
	sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 14.0
	sun.directional_shadow_mode = DirectionalLight3D.SHADOW_ORTHOGONAL
	viewport.add_child(sun)

	# A weak light from behind keeps the back view, which players see most, readable.
	var fill := DirectionalLight3D.new()
	fill.rotation_degrees = Vector3(-35, 205, 0)
	fill.light_color = Color(0.92, 0.95, 1.0)
	fill.light_energy = 0.5
	viewport.add_child(fill)

	var sky_material := ProceduralSkyMaterial.new()
	sky_material.sky_top_color = Color(0.42, 0.52, 0.66)
	sky_material.sky_horizon_color = Color(0.78, 0.81, 0.83)
	sky_material.ground_horizon_color = Color(0.55, 0.58, 0.52)
	sky_material.ground_bottom_color = Color(0.22, 0.24, 0.18)
	var sky := Sky.new()
	sky.sky_material = sky_material
	sky.process_mode = Sky.PROCESS_MODE_REALTIME  # reflections are complete in the first frame
	sky.radiance_size = Sky.RADIANCE_SIZE_256
	var environment := Environment.new()
	environment.background_mode = Environment.BG_SKY
	environment.sky = sky
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	environment.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	environment.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	environment.tonemap_white = 4.0
	var world := WorldEnvironment.new()
	world.environment = environment
	viewport.add_child(world)

	var ground := MeshInstance3D.new()
	var plane := PlaneMesh.new()
	plane.size = Vector2(60, 60)
	var material := ShaderMaterial.new()
	material.shader = load("res://ground.gdshader")
	plane.material = material
	ground.mesh = plane
	viewport.add_child(ground)

	# A 1.8 m post next to the character with a mark every 0.3 m.
	post = Node3D.new()
	post.position = Vector3(-1.15, 0, 0)
	viewport.add_child(post)
	for i: int in 6:
		var part := MeshInstance3D.new()
		var box := BoxMesh.new()
		box.size = Vector3(0.06, 0.3, 0.06)
		var paint := StandardMaterial3D.new()
		paint.albedo_color = Color(0.85, 0.85, 0.82) if i % 2 == 0 else Color(0.75, 0.2, 0.15)
		box.material = paint
		part.mesh = box
		part.position.y = 0.15 + 0.3 * i
		post.add_child(part)
