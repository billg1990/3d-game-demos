shader_type spatial;
// Pale ground with thin lines every metre and a stronger line through the origin.
render_mode cull_disabled;

varying vec3 world;

void vertex() {
	world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

float lines(vec2 p, float width) {
	vec2 d = abs(fract(p - 0.5) - 0.5);
	vec2 soft = fwidth(p);
	vec2 on = 1.0 - smoothstep(vec2(width) - soft * 0.5, vec2(width) + soft, d);
	return max(on.x, on.y) * clamp(0.6 / max(soft.x, soft.y) * 0.1, 0.0, 1.0);
}

void fragment() {
	vec3 base = vec3(0.30, 0.31, 0.27);
	base = mix(base, vec3(0.16, 0.17, 0.15), lines(world.xz, 0.008));
	ALBEDO = base;
	ROUGHNESS = 0.95;
	SPECULAR = 0.2;
}
