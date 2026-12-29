shader_type spatial;
// The river: colour and opacity from the water depth (taken from the height grid, not from the depth
// buffer), ripples that flow downstream, foam at the shore, sun glint and a sky reflection.
render_mode cull_disabled, depth_draw_never, specular_schlick_ggx;

global uniform float world_time;

uniform sampler2D depth_map : filter_linear, repeat_disable;     // red = water depth in metres, below 0 on land
uniform sampler2D ripple_map : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float world_size = 100.0;
uniform float map_samples = 201.0;

uniform vec3 shallow_color : source_color;
uniform vec3 deep_color : source_color;
uniform vec3 foam_color : source_color;
uniform float depth_fade_m = 1.0;
uniform float opacity_shallow = 0.35;
uniform float opacity_deep = 0.9;
uniform float roughness = 0.08;
uniform float foam_width_m = 0.35;
uniform float ripple_tile_m = 3.0;
uniform float ripple_strength = 0.14;
uniform float flow_speed = 0.6;
// true: the mesh is a ribbon whose UV runs across (x) and along the river (y, 4 m per unit).
// false: a plain plane; everything flows along flow_direction.
uniform bool is_ribbon = false;
uniform float ribbon_width_m = 9.0;
uniform vec2 flow_direction = vec2(1.0, 0.0);
// Rings from splashes: x, z, start in world_time, strength.
uniform vec4 splashes[4];

// The kit's colours are meant as seen; lit by a full sun they would glow like a swimming pool.
const float BODY_BRIGHTNESS = 0.55;

varying vec3 world_position;

void vertex() {
	world_position = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

float water_depth(vec2 position) {
	// Grid values sit on the vertices: the first and last texel centre are on the map's edges.
	vec2 uv = (position / world_size + 0.5) * (map_samples - 1.0) / map_samples + 0.5 / map_samples;
	return textureLod(depth_map, uv, 0.0).r;
}

void fragment() {
	vec2 position = world_position.xz;
	float cell = world_size / (map_samples - 1.0);
	float depth = water_depth(position);
	vec2 slope = vec2(
		water_depth(position + vec2(cell, 0.0)) - water_depth(position - vec2(cell, 0.0)),
		water_depth(position + vec2(0.0, cell)) - water_depth(position - vec2(0.0, cell))) / (2.0 * cell);
	float shore = depth / max(length(slope), 0.12);    // metres to the water's edge, roughly

	// Flow frame: `along` points downstream, `across` to the right bank.
	vec2 along = flow_direction;
	vec2 flow_uv = vec2(dot(position, vec2(-along.y, along.x)), dot(position, along));
	if (is_ribbon) {
		// Direction in which UV.y grows on the ground, from the screen derivatives of both.
		vec2 px = dFdx(position);
		vec2 py = dFdy(position);
		vec2 v = vec2(dFdx(UV.y), dFdy(UV.y));
		vec2 downstream = vec2(v.x * py.y - v.y * px.y, v.y * px.x - v.x * py.x) * sign(px.x * py.y - px.y * py.x);
		along = length(downstream) > 1e-9 ? normalize(downstream) : along;
		flow_uv = vec2(UV.x * ribbon_width_m, UV.y * 4.0);
	}
	vec2 across = vec2(-along.y, along.x);

	// Two copies of the ripple map at different sizes and speeds.
	float drift = world_time * flow_speed;
	vec2 r = (texture(ripple_map, (flow_uv - vec2(0.0, drift)) / ripple_tile_m).xy * 2.0 - 1.0)
			+ (texture(ripple_map, (flow_uv.yx * vec2(-1.0, 1.0) + vec2(drift * 0.55, world_time * 0.07)) / (ripple_tile_m * 1.73)).xy * 2.0 - 1.0).yx;
	float calm = smoothstep(0.0, 0.35, depth);
	vec2 tilt = (across * r.x - along * r.y) * ripple_strength * mix(0.55, 1.0, calm);

	float ring_foam = 0.0;
	for (int k = 0; k < 4; k++) {
		float age = world_time - splashes[k].z;
		if (splashes[k].w > 0.0 && age >= 0.0 && age < 1.6) {
			vec2 from = position - splashes[k].xy;
			float gap = length(from);
			float wave = (gap - age * 1.5) * 9.0;
			float ring = exp(-wave * wave * 0.25) * (1.0 - age / 1.6) * splashes[k].w;
			tilt += from / max(gap, 0.05) * ring * cos(wave * 1.5) * 0.7;
			ring_foam += ring * 0.35;
		}
	}
	vec3 normal = normalize(vec3(tilt.x, 1.0, tilt.y));

	// Foam: a ragged line at the edge that breathes a little.
	float ragged = texture(ripple_map, (flow_uv - vec2(0.0, drift * 0.5)) / 1.3).x;
	float breath = 0.75 + 0.25 * sin(world_time * 1.3 + position.x * 0.9 + position.y * 0.7);
	float foam = (1.0 - smoothstep(0.35, 1.0, shore / (foam_width_m * breath) + (ragged - 0.5) * 3.2)) * 0.5 + ring_foam;
	foam = clamp(foam, 0.0, 1.0);

	float fade = 1.0 - exp(-2.3 * max(depth, 0.0) / depth_fade_m);
	vec3 up = normalize((VIEW_MATRIX * vec4(normal, 0.0)).xyz);
	float fresnel = 0.02 + 0.98 * pow(1.0 - clamp(dot(up, VIEW), 0.0, 1.0), 5.0);

	ALBEDO = mix(mix(shallow_color, deep_color, fade) * BODY_BRIGHTNESS, foam_color, foam);
	NORMAL = up;
	ROUGHNESS = mix(roughness, 0.8, foam);
	SPECULAR = 0.5;
	// Squared, because the ground shader already tints the river bed by its depth: the surface may
	// stay clear in the shallows without the water looking like glass.
	float body = mix(opacity_shallow * 0.4, opacity_deep, fade * fade);
	// What reflects the sky cannot be looked through. The last centimetres fade out, so the
	// surface does not end in a hard line.
	ALPHA = max(max(body, fresnel), foam) * smoothstep(0.0, 0.03, depth);
}
