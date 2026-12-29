shader_type spatial;
// Hewn wood and rope of the training post, drawn from noise in object space: no texture files.

uniform vec3 base_color : source_color = vec3(0.45, 0.33, 0.22);
uniform vec3 dark_color : source_color = vec3(0.24, 0.16, 0.10);
// Fibres per metre around the post and along it. Wood is stretched along the post.
uniform vec2 fibres = vec2(70.0, 3.0);
// 0 = straight wood grain, 1 = twisted rope strands.
uniform float twist : hint_range(0.0, 1.0) = 0.0;
uniform float roughness : hint_range(0.0, 1.0) = 0.85;

varying vec3 object_position;

float hash(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
			mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

void vertex() {
	object_position = VERTEX;
}

void fragment() {
	// Metres around the post; the seam is at the back.
	float around = atan(object_position.x, object_position.z) * 0.14;
	vec2 p = vec2(around, object_position.y);
	float grain = noise(p * fibres) * 0.6 + noise(p * fibres * vec2(2.7, 2.1)) * 0.4;
	float crack = smoothstep(0.62, 0.78, noise(p * vec2(26.0, 1.3) + 7.0)) * (1.0 - twist);
	float strand = 0.5 + 0.5 * sin((around * 170.0 + object_position.y * 260.0));
	float shade = mix(grain, strand * 0.75 + grain * 0.25, twist);
	ALBEDO = mix(dark_color, base_color, clamp(shade * 1.25 - crack * 0.8, 0.0, 1.0));
	// Rubbed-in earth near the ground.
	ALBEDO *= mix(0.6, 1.0, smoothstep(0.0, 0.35, object_position.y + 0.02) + twist);
	ROUGHNESS = roughness;
	SPECULAR = 0.3;
}
