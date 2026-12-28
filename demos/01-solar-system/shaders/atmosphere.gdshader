shader_type spatial;
// Thin glow of an atmosphere on a shell around the planet. Brightness comes from how closely the
// view ray passes the planet centre, so it is smooth at any distance.
render_mode unshaded, blend_add, depth_draw_never, cull_back;

uniform vec3 color : source_color = vec3(0.4, 0.7, 1.0);
uniform float strength = 0.5;
uniform float height = 0.05;

varying vec3 local_position;
varying vec3 local_camera;
varying vec3 local_sun;

void vertex() {
	local_position = VERTEX * (1.0 + height); // in planet radii
	mat4 to_local = inverse(MODEL_MATRIX);
	local_camera = (to_local * vec4(CAMERA_POSITION_WORLD, 1.0)).xyz * (1.0 + height);
	local_sun = (to_local * vec4(0.0, 0.0, 0.0, 1.0)).xyz * (1.0 + height);
}

void fragment() {
	vec3 ray = normalize(local_position - local_camera);
	vec3 closest = local_camera - ray * dot(local_camera, ray);
	float b = length(closest);
	float rim;
	vec3 lit_point = closest;
	if (b < 1.0) {
		rim = pow(b, 7.0) * 0.75;
		lit_point = closest - ray * sqrt(1.0 - b * b); // where the ray meets the surface
	} else {
		float up = clamp((b - 1.0) / height, 0.0, 1.0);
		rim = 0.75 * (1.0 - up) * (1.0 - up);
	}
	float sun = dot(normalize(lit_point), normalize(local_sun));
	ALBEDO = color * strength * rim * smoothstep(-0.25, 0.45, sun);
}
