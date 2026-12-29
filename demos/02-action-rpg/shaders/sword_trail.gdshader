shader_type spatial;
// The sweep of light behind a fast blade (see scripts/player/visual/sword_trail.gd).
// UV.x: age, 0 at the blade and 1 where the sweep ends. UV.y: 0 at the guard, 1 at the tip.
// UV2.y is 1 in the band along the tip's path; its two edges (UV2.x below and above 0) lie on one line and
// are moved apart here, square to the path and to the view. NORMAL is the direction of the path.
// COLOR.a: brightness of the swing at that moment. COLOR.r: 0 at the start of a cut, 1 once the sweep is long.
render_mode unshaded, blend_mix, cull_disabled, depth_draw_never, shadows_disabled, fog_disabled;

// Light on polished steel in a warm sun. The rim around it is darker than a bright sky and the core
// brighter than a dark forest, so that one of the two always stands out.
uniform vec3 core_color : source_color = vec3(1.0, 0.97, 0.90);
uniform vec3 rim_color : source_color = vec3(0.38, 0.50, 0.66);
uniform float ribbon_opacity : hint_range(0.0, 1.0) = 0.7;
uniform float band_opacity : hint_range(0.0, 1.0) = 0.95;
// Width of the band in metres, new and old end.
uniform vec2 band_width = vec2(0.40, 0.16);
// Sine of the angle between path and view at which the band begins, and has its full width.
uniform vec2 turned = vec2(0.2, 0.7);

void vertex() {
	// The mesh is made of world positions; its node never moves.
	vec3 to_camera = CAMERA_POSITION_WORLD - VERTEX;
	vec3 side = cross(NORMAL, to_camera);
	// While the sweep is short, a piece that points at the camera is only a dot on the screen, and a
	// full-width band there stood on the sword like a small flag. SwordTrail.seen_width() repeats this.
	float across_view = mix(smoothstep(turned.x, turned.y, length(side) / max(length(to_camera), 0.0001)), 1.0, COLOR.r);
	VERTEX += side / max(length(side), 0.0001) * UV2.x * 0.5 * mix(band_width.x, band_width.y, UV.x) * across_view;
	COLOR.a *= mix(1.0, across_view, UV2.y);
}

void fragment() {
	// At the edge of a triangle antialiasing reads UVs a little outside 0 to 1, and pow() of a negative
	// number is not a number: one such pixel, spread by the glow, became a white blot.
	vec2 uv = clamp(UV, 0.0, 1.0);
	float fresh = 1.0 - uv.x;
	// Ribbon: nothing at the guard, bright near the tip, a soft outer edge instead of a cut line.
	float ribbon = smoothstep(0.1, 0.9, uv.y) * (1.0 - 0.7 * smoothstep(0.95, 1.0, uv.y));
	// Faint lines along the arc, as in the motion blur of a blade with a fuller.
	ribbon *= 0.82 + 0.18 * sin(uv.y * 46.0);
	// Band: a bright core that is off centre, like a crescent, in a wide soft rim.
	float across = uv.y * 2.0 - 1.0;
	float soft = 1.0 - across * across;
	float core = exp(-7.0 * across * across);
	ALBEDO = mix(rim_color, core_color, mix(ribbon * fresh, core * mix(0.35, 1.0, fresh), UV2.y));
	ALPHA = COLOR.a * pow(fresh, 1.1) * mix(ribbon_opacity * ribbon, band_opacity * pow(soft, 1.5), UV2.y);
}
