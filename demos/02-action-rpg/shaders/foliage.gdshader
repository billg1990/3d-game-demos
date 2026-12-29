shader_type spatial;
// Cut-out leaves, needles, bushes and grass: alpha test (never blending, so nothing has to be
// sorted), lit from both sides, moved by wind, the player and the sword.
render_mode cull_disabled, world_vertex_coords, alpha_to_coverage, diffuse_lambert_wrap, specular_schlick_ggx;

#include "foliage_motion.gdshaderinc"

uniform sampler2D albedo_map : source_color, filter_linear_mipmap_anisotropic, repeat_enable, hint_default_white;
uniform vec4 albedo_color : source_color = vec4(1.0);
uniform float alpha_cutoff = 0.5;
uniform float roughness = 0.8;
// Share of the light that shines through a leaf.
uniform float translucency = 0.35;
// Size of the brightness and hue differences between single plants.
uniform float variation = 0.12;

varying vec3 plant_tint;

void vertex() {
	vec3 origin = MODEL_MATRIX[3].xyz;
	VERTEX = move_plant(VERTEX, NORMAL, origin, UV2, MAIN_CAM_INV_VIEW_MATRIX[3].xyz);
	float pick = fract(sin(dot(origin.xz, vec2(41.3, 17.7))) * 24634.6345) * 2.0 - 1.0;
	plant_tint = vec3(1.0 + pick * variation, 1.0, 1.0 - pick * variation * 0.5) * (1.0 + 0.5 * variation * fract(pick * 37.0));
}

void fragment() {
	vec4 texel = texture(albedo_map, UV) * albedo_color;
	ALPHA = texel.a;
	ALPHA_SCISSOR_THRESHOLD = alpha_cutoff;
	ALPHA_ANTIALIASING_EDGE = 0.25;
	ALPHA_TEXTURE_COORDINATE = UV * vec2(textureSize(albedo_map, 0));
	ALBEDO = texel.rgb * COLOR.rgb * plant_tint;
	ROUGHNESS = roughness;
	SPECULAR = 0.25;
	BACKLIGHT = ALBEDO * translucency;
	// The kit's normals point out of the crown on both sides of a card. Godot turns them round on
	// back faces, which would leave half of the leaves black, so turn them back.
	NORMAL = FRONT_FACING ? NORMAL : -NORMAL;
}
