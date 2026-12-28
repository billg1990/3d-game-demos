class_name SpaceEnvironment
extends RefCounted
## Builds the Environment resource: star sky, flat ambient light, glow and tone mapping.

const SKY_SHADER: Shader = preload("res://shaders/star_sky.gdshader")
const TONEMAPPERS: Dictionary[String, Environment.ToneMapper] = {
	"filmic": Environment.TONE_MAPPER_FILMIC,
	"aces": Environment.TONE_MAPPER_ACES,
	"agx": Environment.TONE_MAPPER_AGX,
}


static func build(settings: Dictionary) -> Environment:
	var env := Environment.new()

	var panorama: Texture2D = AssetLibrary.skybox()
	var sky_material := ShaderMaterial.new()
	sky_material.shader = SKY_SHADER
	sky_material.set_shader_parameter("has_panorama", panorama != null)
	if panorama != null:
		sky_material.set_shader_parameter("panorama", panorama)
	sky_material.set_shader_parameter("brightness", settings["sky_brightness"])
	var sky := Sky.new()
	sky.sky_material = sky_material
	sky.radiance_size = Sky.RADIANCE_SIZE_32  # unused, the sky does not light the scene
	env.background_mode = Environment.BG_SKY
	env.sky = sky
	var turn: Array = settings["sky_rotation_deg" if panorama != null else "fallback_sky_rotation_deg"]
	env.sky_rotation = Vector3(deg_to_rad(turn[0]), deg_to_rad(turn[1]), deg_to_rad(turn[2]))

	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color.html(settings["ambient_color"])
	env.ambient_light_energy = settings["ambient_energy"]
	env.reflected_light_source = Environment.REFLECTION_SOURCE_DISABLED

	env.tonemap_mode = TONEMAPPERS[settings["tonemapper"]]
	env.tonemap_exposure = settings["exposure"]
	env.tonemap_white = settings["tonemap_white"]

	env.glow_enabled = true
	env.glow_blend_mode = Environment.GLOW_BLEND_MODE_SCREEN
	env.glow_intensity = settings["glow_intensity"]
	env.glow_hdr_threshold = settings["glow_threshold"]
	env.glow_bloom = 0.0
	return env
