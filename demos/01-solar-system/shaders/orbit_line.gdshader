shader_type spatial;
// Orbit line with a constant width in pixels. Both edges of the ribbon lie on the curve; the
// vertex shader pushes them apart in screen space.
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

uniform vec3 color : source_color = vec3(1.0);
uniform float width_px = 1.5; // at a window height of 900 px; grows on denser screens
uniform float opacity = 0.5;
uniform float head = 0.0; // where the body is along the curve, 0..1
uniform vec3 body_offset = vec3(0.0); // the body, relative to this mesh
uniform float body_radius = 1.0;

varying float half_width;
varying float side;
varying vec3 local_position;

void vertex() {
	vec4 clip = PROJECTION_MATRIX * MODELVIEW_MATRIX * vec4(VERTEX, 1.0);
	vec4 step_clip = PROJECTION_MATRIX * MODELVIEW_MATRIX * vec4(NORMAL, 0.0); // curve direction
	// Direction of the curve on screen. This form of d(xy/w) has no division, so it stays correct
	// for points behind the camera and constant along a straight line; the clipper can cut a
	// segment anywhere without distorting it.
	vec2 along = (step_clip.xy * clip.w - clip.xy * step_clip.w) * VIEWPORT_SIZE;
	along /= max(length(along), 1e-6);
	half_width = 0.5 * width_px * max(1.0, VIEWPORT_SIZE.y / 900.0) + 0.75;
	side = UV.y;
	local_position = VERTEX;
	clip.xy += vec2(-along.y, along.x) * side * half_width * 2.0 / VIEWPORT_SIZE * clip.w;
	POSITION = clip;
}

void fragment() {
	// Soft edge over the outer 1.5 pixels.
	float coverage = clamp((1.0 - abs(side)) * half_width / 1.5, 0.0, 1.0);
	// Brightest just behind the body, fading along the way it came from.
	float behind = fract(head - UV.x);
	float trail = mix(0.22, 1.0, pow(1.0 - behind, 2.2));
	// Clear the space around the body so that close-ups are not crossed by a line.
	float clearing = smoothstep(1.3, 5.0, distance(local_position, body_offset) / body_radius);
	ALBEDO = mix(color, vec3(0.75, 0.85, 1.0), 0.25);
	ALPHA = opacity * coverage * trail * clearing;
}
