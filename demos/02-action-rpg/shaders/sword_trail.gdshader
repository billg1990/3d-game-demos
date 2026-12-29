shader_type spatial;
// The sweep of light behind a fast blade (see scripts/player/visual/sword_trail.gd).
// UV.x: age, 0 at the blade and 1 where the sweep ends. UV.y: 0 at the guard, 1 at the tip.
// UV2.y is 1 in the band along the tip's path; its two edges (UV2.x = -1 and 1) lie on one line and
// are moved apart here, square to the path and to the view. NORMAL is the direction of the path.
// COLOR.a: brightness of the swing at that moment.
render_mode unshaded, blend_mix, cull_disabled, depth_draw_never, shadows_disabled, fog_disabled;

// Light on polished steel in a warm sun. The rim around it is darker than a bright sky and the core
// brighter than a dark forest, so that one of the two always stands out.
uniform vec3 core_color : source_color = vec3(1.0, 0.97, 0.90);
uniform vec3 rim_color : source_color = vec3(0.46, 0.58, 0.72);
uniform float ribbon_opacity : hint_range(0.0, 1.0) = 0.6;
uniform float band_opacity : hint_range(0.0, 1.0) = 0.8;
// Width of the band in metres, new and old end.
uniform vec2 band_width = vec2(0.30, 0.10);

void vertex() {
	// The mesh is made of world positions; its node never moves.
	vec3 side = cross(NORMAL, CAMERA_POSITION_WORLD - VERTEX);
	VERTEX += side / max(length(side), 0.0001) * UV2.x * 0.5 * mix(band_width.x, band_width.y, UV.x);
}

void fragment() {
	float fresh = 1.0 - UV.x;
	// Ribbon: nothing at the guard, bright near the tip, a soft outer edge instead of a cut line.
	float ribbon = smoothstep(0.1, 0.9, UV.y) * (1.0 - 0.7 * smoothstep(0.95, 1.0, UV.y));
	// Faint lines along the arc, as in the motion blur of a blade with a fuller.
	ribbon *= 0.82 + 0.18 * sin(UV.y * 46.0);
	// Band: a bright core that is off centre, like a crescent, in a wide soft rim.
	float across = UV.y * 2.0 - 1.0;
	float soft = 1.0 - across * across;
	float core = exp(-9.0 * across * across);
	ALBEDO = mix(rim_color, core_color, mix(ribbon * fresh, core * mix(0.35, 1.0, fresh), UV2.y));
	ALPHA = COLOR.a * pow(fresh, 1.3) * mix(ribbon_opacity * ribbon, band_opacity * soft * soft, UV2.y);
}
