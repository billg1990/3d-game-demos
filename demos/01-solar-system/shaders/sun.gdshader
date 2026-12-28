shader_type spatial;
// The Sun's surface. Output goes above 1.0 so that the glow picks up the Sun and nothing else.
render_mode unshaded;

#include "res://shaders/noise.gdshaderinc"
#include "res://shaders/sphere_map.gdshaderinc"

uniform sampler2D albedo_texture : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform bool has_albedo = false;
uniform float brightness = 2.0;

varying vec3 local_position;

vec3 granulation(vec3 n) {
	float cells = fbm(n * 9.0 + vec3(0.0, TIME * 0.05, 0.0), 5);
	float fine = fbm(n * 34.0 - vec3(TIME * 0.09, 0.0, 0.0), 3);
	float heat = smoothstep(0.25, 0.75, cells * 0.7 + fine * 0.3);
	float spots = smoothstep(0.72, 0.78, fbm(n * 6.0 + 4.0, 4))
			* (1.0 - smoothstep(0.35, 0.6, abs(n.y)));
	vec3 plasma = mix(vec3(0.6, 0.1, 0.01), vec3(1.0, 0.5, 0.12), heat);
	return mix(plasma, vec3(0.16, 0.025, 0.004), 0.85 * spots);
}

void fragment() {
	vec3 n = normalize(local_position);
	vec2 uv = sphere_uv(n);
	vec3 color = has_albedo
			? sample_sphere(albedo_texture, uv, unwrap(dFdx(uv)), unwrap(dFdy(uv))).rgb
			: granulation(n);
	// Slow shimmer, so that the surface looks alive even without a moving texture.
	color *= 0.85 + 0.3 * fbm(n * 14.0 + TIME * 0.12, 2);
	float facing = clamp(dot(normalize(NORMAL), VIEW), 0.0, 1.0);
	// Limb darkening: the edge is dimmer and redder.
	vec3 limb = mix(vec3(0.4, 0.17, 0.07), vec3(1.0), pow(facing, 0.6));
	ALBEDO = color * limb * brightness;
}

void vertex() {
	local_position = VERTEX;
}
