shader_type spatial;
// Planetary rings, lit by hand: ice grains scatter light in all directions, so the usual surface
// lighting (which goes black at grazing angles and on the far side) does not fit.
render_mode unshaded, cull_disabled, depth_draw_never, blend_mix;

#include "res://shaders/noise.gdshaderinc"

uniform sampler2D ring_texture : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform bool has_ring = false;
uniform float ring_inner = 1.2;
uniform float ring_outer = 2.3;
uniform vec3 base_color : source_color = vec3(1.0);
uniform float brightness = 1.05;

#include "res://shaders/ring_profile.gdshaderinc"

varying vec3 local_position;
varying vec3 local_sun;
varying vec3 local_camera;

void vertex() {
	local_position = VERTEX;
	mat4 to_local = inverse(MODEL_MATRIX);
	local_sun = (to_local * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	local_camera = (to_local * vec4(CAMERA_POSITION_WORLD, 1.0)).xyz;
}

void fragment() {
	float r = length(local_position.xz);
	float pixel = max(fwidth(r), 1e-5);
	vec4 ring = ring_profile(r);
	if (has_ring) {
		// Mipmapped lookup here, so that the fine grooves do not shimmer from afar.
		float u = (r - ring_inner) / (ring_outer - ring_inner);
		ring = texture(ring_texture, vec2(u, 0.5));
	} else {
		ring.rgb *= base_color;
	}
	ring.a *= smoothstep(-pixel, pixel, r - ring_inner) * smoothstep(-pixel, pixel, ring_outer - r);

	vec3 to_sun = normalize(local_sun - local_position);
	bool sunlit_side = to_sun.y * (local_camera.y - local_position.y) > 0.0;
	// On the far side only light that filters through the gaps arrives, so dense parts are darkest.
	float light = sunlit_side ? 1.0 : mix(0.5, 0.16, ring.a);
	light *= mix(0.55, 1.0, sqrt(clamp(abs(to_sun.y) * 2.0, 0.0, 1.0)));

	// Shadow of the planet (a unit sphere at the origin): distance from the centre to the ray
	// that leads to the Sun, counted only when the planet is between here and the Sun.
	float along = dot(-local_position, to_sun);
	float miss = length(-local_position - to_sun * along);
	float softness = max(fwidth(miss), 0.012);
	float shadow = along > 0.0 ? 1.0 - smoothstep(1.0 - softness, 1.0 + softness, miss) : 0.0;

	ALBEDO = ring.rgb * brightness * light * mix(1.0, 0.035, shadow);
	ALPHA = ring.a;
}
