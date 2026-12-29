shader_type spatial;
// Floor of the character lab: a line every metre, a thin one every 25 cm, and one coloured stripe
// per metre so that the eye can follow the ground from picture to picture.

uniform vec3 ground : source_color = vec3(0.30, 0.34, 0.20);
uniform vec3 line : source_color = vec3(0.80, 0.80, 0.70);
uniform vec3 mark : source_color = vec3(0.62, 0.30, 0.16);
/** How far the ground has moved under the character, in metres (treadmill). */
uniform vec2 travel = vec2(0.0);

varying vec2 place;

void vertex() {
	place = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xz;
}

float grid(vec2 p, float spacing, float width) {
	vec2 away = abs(fract(p / spacing - 0.5) - 0.5) * spacing;
	vec2 blur = fwidth(p);
	vec2 on = 1.0 - smoothstep(vec2(width) - blur, vec2(width) + blur, away);
	return max(on.x, on.y);
}

void fragment() {
	vec2 p = place + travel;
	vec3 color = mix(ground, line, 0.35 * grid(p, 0.25, 0.004));
	float stripe = step(fract(p.y), 0.25) * step(abs(place.x), 0.5);
	color = mix(color, mark, 0.45 * stripe);
	ALBEDO = mix(color, line, 0.9 * grid(p, 1.0, 0.010));
	ROUGHNESS = 0.9;
}
