shader_type spatial;
// The streak behind a fast blade (see scripts/player/visual/sword_trail.gd).
// UV.x: age, 0 at the blade and 1 where the ribbon ends. UV.y: 0 at the guard, 1 at the tip.
// COLOR.a: brightness of the swing at that moment.
render_mode unshaded, blend_mix, cull_disabled, depth_draw_never, shadows_disabled, fog_disabled;

// Light on polished steel in a warm sun, fading to the blue of the sky.
uniform vec3 edge_color : source_color = vec3(1.0, 0.97, 0.90);
uniform vec3 tail_color : source_color = vec3(0.72, 0.82, 0.92);
uniform float opacity : hint_range(0.0, 1.0) = 0.75;

void fragment() {
	float fresh = 1.0 - UV.x;
	// Bright near the tip, nothing at the guard, and a soft outer edge instead of a cut line.
	float along = smoothstep(0.15, 0.92, UV.y) * (1.0 - smoothstep(0.96, 1.0, UV.y) * 0.7);
	// Faint lines along the arc, as a real motion blur of a blade with a fuller shows.
	float grain = 0.82 + 0.18 * sin(UV.y * 46.0);
	ALBEDO = mix(tail_color, edge_color, fresh * fresh);
	ALPHA = opacity * COLOR.a * pow(fresh, 1.6) * along * grain;
}
