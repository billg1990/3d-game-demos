shader_type spatial;
// Opaque parts of plants that move in the wind (bark, stems): the look of the imported material,
// with the same movement as foliage.gdshader so that crown and trunk stay joined.
render_mode world_vertex_coords;

#include "foliage_motion.gdshaderinc"

uniform sampler2D albedo_map : source_color, filter_linear_mipmap_anisotropic, repeat_enable, hint_default_white;
uniform sampler2D normal_map : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform vec4 albedo_color : source_color = vec4(1.0);
uniform float roughness = 0.9;
uniform float normal_strength = 1.0;

void vertex() {
	VERTEX = move_plant(VERTEX, NORMAL, MODEL_MATRIX[3].xyz, UV2, MAIN_CAM_INV_VIEW_MATRIX[3].xyz);
}

void fragment() {
	ALBEDO = texture(albedo_map, UV).rgb * albedo_color.rgb * COLOR.rgb;
	NORMAL_MAP = texture(normal_map, UV).rgb;
	NORMAL_MAP_DEPTH = normal_strength;
	ROUGHNESS = roughness;
	SPECULAR = 0.3;
}
