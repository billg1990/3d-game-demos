class_name SkyBuilder
extends RefCounted
## Sky, ambient light, sun, fog and tone map from the map's "environment" section.

## Light energies for the map's relative intensity 1.0, tuned by eye under the filmic tone map.
const SUN_ENERGY := 1.9
const AMBIENT_ENERGY := 2.7
const SKY_BRIGHTNESS := 1.0
## Brightness of the haze's colour. The map's fog density is used as it is (demo 03 draws the same
## map); at full brightness the haze looked stronger here than there, because our tone map and
## sky light leave less contrast in distant trees. 0.6 comes nearest to demo 03's picture of the same
## view, without becoming as clear; the rest of the difference is probably the tone map.
const FOG_BRIGHTNESS := 0.6
const TONE_MAPPERS: Dictionary = {
	"linear": Environment.TONE_MAPPER_LINEAR, "reinhard": Environment.TONE_MAPPER_REINHARDT,
	"filmic": Environment.TONE_MAPPER_FILMIC, "aces": Environment.TONE_MAPPER_ACES, "agx": Environment.TONE_MAPPER_AGX,
}


## Direction from the scene towards the sun, a unit vector.
static func sun_direction(map: ForestMap) -> Vector3:
	var section: Dictionary = map.environment.get("sun", {})
	return ForestMap.vector(section.get("direction"), Vector3(0.42, 0.67, 0.61)).normalized()


static func make_sun(map: ForestMap) -> DirectionalLight3D:
	var section: Dictionary = map.environment.get("sun", {})
	var sun := DirectionalLight3D.new()
	sun.name = "Sun"
	sun.basis = Basis.looking_at(-sun_direction(map))
	sun.light_color = ForestMap.color(section, "color", Color("#fff1d6"))
	sun.light_energy = SUN_ENERGY * float(section.get("intensity", 1.0))
	sun.shadow_enabled = true
	sun.directional_shadow_blend_splits = true
	sun.directional_shadow_fade_start = 0.85
	sun.shadow_blur = 1.3
	sun.sky_mode = DirectionalLight3D.SKY_MODE_LIGHT_ONLY
	return sun


static func make_environment(map: ForestMap) -> Environment:
	var environment := Environment.new()
	environment.background_mode = Environment.BG_SKY
	environment.sky = Sky.new()
	environment.sky.sky_material = _sky_material(map)
	environment.sky.radiance_size = Sky.RADIANCE_SIZE_256

	# The sky lights the shadows: blue from above, the ground colour from below.
	var ambient: Dictionary = map.environment.get("ambient", {})
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	environment.ambient_light_energy = AMBIENT_ENERGY * float(ambient.get("intensity", 0.5))
	environment.reflected_light_source = Environment.REFLECTION_SOURCE_SKY

	environment.tonemap_mode = TONE_MAPPERS.get(map.environment.get("tonemap", "filmic"), Environment.TONE_MAPPER_FILMIC)
	environment.tonemap_exposure = map.environment.get("exposure", 1.0)
	environment.tonemap_white = 6.0

	var fog: Dictionary = map.environment.get("fog", {})
	if not fog.is_empty():
		environment.fog_enabled = true
		environment.fog_light_color = ForestMap.color(fog, "color", Color("#b9cfdc"))
		if fog.has("density"):
			# 1 - exp(-density * distance): the formula of the kit's schema and of demo 03.
			environment.fog_mode = Environment.FOG_MODE_EXPONENTIAL
			environment.fog_density = fog.density
		else:
			environment.fog_mode = Environment.FOG_MODE_DEPTH
			environment.fog_depth_begin = fog.get("start_m", 30.0)
			environment.fog_depth_end = fog.get("end_m", 170.0)
			environment.fog_depth_curve = 1.0
			environment.fog_density = 1.0
		environment.fog_light_energy = FOG_BRIGHTNESS
		environment.fog_sky_affect = 0.0
		environment.fog_sun_scatter = 0.08

	environment.glow_enabled = true
	environment.glow_intensity = 0.35
	environment.glow_bloom = 0.0
	environment.glow_hdr_threshold = 1.1
	environment.glow_blend_mode = Environment.GLOW_BLEND_MODE_SOFTLIGHT

	environment.ssao_radius = 1.2
	environment.ssao_intensity = 1.6
	environment.ssao_power = 1.4
	environment.ssao_light_affect = 0.1
	return environment


static func _sky_material(map: ForestMap) -> ShaderMaterial:
	var section: Dictionary = map.environment.get("sky", {})
	var material := ShaderMaterial.new()
	material.shader = load("res://shaders/sky.gdshader")
	var ambient: Dictionary = map.environment.get("ambient", {})
	material.set_shader_parameter(&"zenith_color", ForestMap.color(section, "zenith_color", Color("#3f78c8")))
	material.set_shader_parameter(&"horizon_color", ForestMap.color(section, "horizon_color", Color("#bcd6ea")))
	material.set_shader_parameter(&"ground_color", ForestMap.color(ambient, "ground_color", Color("#4a5a3a")))
	material.set_shader_parameter(&"sun_color", ForestMap.color(map.environment.get("sun", {}), "color", Color("#fff1d6")))
	material.set_shader_parameter(&"sun_direction", sun_direction(map))
	material.set_shader_parameter(&"sun_disc_deg", section.get("sun_disc_deg", 1.2))
	material.set_shader_parameter(&"brightness", SKY_BRIGHTNESS)
	var panorama: Texture2D = KitFiles.texture(map, section.get("texture", ""))
	if panorama != null:
		material.set_shader_parameter(&"has_panorama", true)
		material.set_shader_parameter(&"panorama", panorama)
	else:
		material.set_shader_parameter(&"cloud_noise", ImageTexture.create_from_image(KitFiles.noise(256, 5, 0.012)))
	return material
