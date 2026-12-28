shader_type spatial;
// Soft halo around the Sun on a quad that always faces the camera. Brightness depends on how
// closely the view ray passes the Sun, so it starts exactly at the visible edge from any distance.
render_mode unshaded, blend_add, depth_draw_never, cull_disabled;

#include "res://shaders/noise.gdshaderinc"

uniform vec3 inner_color : source_color = vec3(1.0, 0.72, 0.36);
uniform vec3 outer_color : source_color = vec3(1.0, 0.36, 0.1);
uniform float strength = 1.0;
uniform float size = 4.0; // quad half-width in Sun radii

varying vec3 view_position;
varying vec3 view_center;
varying float sun_radius;

void vertex() {
	float scale = length(MODEL_MATRIX[0].xyz);
	sun_radius = scale / size;
	view_center = (VIEW_MATRIX * vec4(MODEL_MATRIX[3].xyz, 1.0)).xyz;
	view_position = view_center + vec3(VERTEX.xy * scale, 0.0);
	POSITION = PROJECTION_MATRIX * vec4(view_position, 1.0);
}

void fragment() {
	vec3 ray = normalize(view_position);
	vec3 offset = ray * dot(view_center, ray) - view_center; // from the Sun to the ray
	float b = length(offset) / sun_radius;
	vec3 direction = (INV_VIEW_MATRIX * vec4(offset, 0.0)).xyz / (b * sun_radius);
	float rays = fbm(direction * 3.0 + vec3(0.0, TIME * 0.03, 0.0), 4);

	float fade = clamp((size - b) / (size - 1.0), 0.0, 1.0);
	float halo = exp(-(b - 1.0) * 5.0) * 0.9 + exp(-(b - 1.0) * 1.6) * 0.3 * (0.4 + 1.2 * rays);
	ALBEDO = mix(outer_color, inner_color, exp(-(b - 1.0) * 3.0)) * halo * fade * fade * strength;
	ALBEDO *= smoothstep(0.96, 1.0, b);
}
