shader_type spatial;
// Backdrop of the character lab: blotches of three colours, as busy as foliage out of focus.
render_mode unshaded, shadows_disabled, fog_disabled;

uniform sampler2D noise : repeat_enable, filter_linear_mipmap;
uniform vec3 shade : source_color;
uniform vec3 middle : source_color;
uniform vec3 light : source_color;

void fragment() {
	float n = texture(noise, UV * vec2(6.0, 1.0)).r;
	ALBEDO = n < 0.5 ? mix(shade, middle, n * 2.0) : mix(middle, light, n * 2.0 - 1.0);
}
