shader_type spatial;
// Bark of the trees near the camera (drawn as MultiMesh by NearTrees): the look of the imported
// material, with the same movement as foliage.gdshader so that crown and trunk stay joined.
render_mode world_vertex_coords;

#include "foliage_motion.gdshaderinc"

uniform sampler2D albedo_map : source_color, filter_linear_mipmap_anisotropic, repeat_enable, hint_default_white;
uniform sampler2D normal_map : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform vec4 albedo_color : source_color = vec4(1.0);
uniform float roughness = 0.9;
uniform float normal_strength = 1.0;
uniform vec4 motion = vec4(0.25, 0.03, 0.0, 0.0);
// Distance at which the simple level has taken over.
uniform float lod_to_m = 32.0;

void vertex() {
	vec3 origin = MODEL_MATRIX[3].xyz;
	vec3 camera = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	VERTEX = move_plant(VERTEX, NORMAL, origin, UV2, motion, camera);
	// The simple level's trunk stands in the same place: no need to dissolve, only to go in the end.
	if (distance(origin, camera) > lod_to_m) {
		VERTEX = origin;
	}
}

void fragment() {
	ALBEDO = texture(albedo_map, UV).rgb * albedo_color.rgb * COLOR.rgb;
	NORMAL_MAP = texture(normal_map, UV).rgb;
	NORMAL_MAP_DEPTH = normal_strength;
	ROUGHNESS = roughness;
	SPECULAR = 0.3;
}
