shader_type spatial;
// Leaves and needles of the trees near the camera (drawn as MultiMesh by NearTrees): alpha test,
// never blending, so nothing has to be sorted; lit from both sides; moved by the wind.
// foliage_merged.gdshader draws everything else that is cut out and must look the same.
// No alpha-to-coverage on purpose: writing ALPHA_ANTIALIASING_EDGE makes Godot draw a material in the
// transparent pass on top of the depth pass, sorted against the water, and compared with a picture of four
// times the pixels it was no closer than the plain cut (RMS error 6.4 against 6.0 of 255).
render_mode cull_disabled, world_vertex_coords, diffuse_lambert_wrap, specular_schlick_ggx;

#include "foliage_motion.gdshaderinc"

uniform sampler2D albedo_map : source_color, filter_linear_mipmap_anisotropic, repeat_disable, hint_default_white;
uniform vec4 albedo_color : source_color = vec4(1.0);
uniform float alpha_cutoff = 0.5;
uniform float roughness = 0.8;
// Share of the light that shines through a leaf.
uniform float translucency = 0.35;
// Size of the brightness and hue differences between single plants.
uniform float variation = 0.12;
uniform vec4 motion = vec4(0.25, 0.03, 0.0, 0.0);
// Distance at which the simple level has taken over.
uniform float lod_to_m = 32.0;

varying flat vec3 tint;
varying flat float gone;

void vertex() {
	vec3 origin = MODEL_MATRIX[3].xyz;
	vec3 camera = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	VERTEX = move_plant(VERTEX, NORMAL, origin, UV2, motion, camera);
	tint = plant_tint(origin, variation);
	gone = lod_change(distance(origin, camera), lod_to_m);
}

void fragment() {
	float threshold = screen_threshold(FRAGCOORD.xy);
	if (threshold < gone || threshold >= lens_share(length(VERTEX))) {
		discard;
	}
	vec4 texel = texture(albedo_map, UV) * albedo_color;
	ALPHA = texel.a;
	ALPHA_SCISSOR_THRESHOLD = alpha_cutoff;
	ALBEDO = texel.rgb * COLOR.rgb * tint;
	ROUGHNESS = roughness;
	SPECULAR = 0.3;
	BACKLIGHT = ALBEDO * translucency;
	// The kit's normals point out of the crown on both sides of a card. Godot turns them round on
	// back faces, which would leave half of the leaves black, so turn them back.
	NORMAL = FRONT_FACING ? NORMAL : -NORMAL;
}
