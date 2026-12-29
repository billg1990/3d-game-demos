shader_type sky;
// Sky of the forest map: the kit's panorama, or a gradient of its three colours with soft clouds;
// plus a sun disc where the map says the sun is. The part below the horizon only matters for the
// light it throws on things from below.

uniform vec3 zenith_color : source_color = vec3(0.25, 0.47, 0.78);
uniform vec3 horizon_color : source_color = vec3(0.74, 0.84, 0.92);
uniform vec3 ground_color : source_color = vec3(0.24, 0.29, 0.2);
uniform vec3 sun_color : source_color = vec3(1.0, 0.95, 0.84);
uniform vec3 sun_direction = vec3(0.42, 0.67, 0.61);     // towards the sun
uniform float sun_disc_deg = 1.2;
uniform float sun_energy = 12.0;
uniform float brightness = 1.0;
uniform bool has_panorama = false;
uniform sampler2D panorama : source_color, filter_linear, repeat_enable;
uniform sampler2D cloud_noise : filter_linear_mipmap, repeat_enable, hint_default_black;
uniform float cloud_cover : hint_range(0.0, 1.0) = 0.45;

void sky() {
	vec3 dir = EYEDIR;
	vec3 color;
	if (has_panorama) {
		// The kit's convention (schema section 9): image centre = north (-Z), east at 3/4, top = up.
		vec2 uv = vec2(0.5 + atan(dir.x, -dir.z) / TAU, 0.5 - asin(clamp(dir.y, -1.0, 1.0)) / PI);
		color = textureLod(panorama, uv, 0.0).rgb;
	} else {
		color = mix(horizon_color, zenith_color, pow(clamp(dir.y, 0.0, 1.0), 0.55));
		if (dir.y > 0.02) {
			vec2 uv = dir.xz / (dir.y + 0.25) * 0.16;
			float n = textureLod(cloud_noise, uv, 0.0).r * 0.7 + textureLod(cloud_noise, uv * 2.7 + 0.31, 0.0).r * 0.3;
			float cloud = smoothstep(1.0 - cloud_cover, 1.25 - cloud_cover, n) * smoothstep(0.02, 0.25, dir.y);
			color = mix(color, vec3(0.93, 0.94, 0.96), cloud * 0.8);
		}
		color = mix(color, ground_color, smoothstep(0.0, -0.12, dir.y));
	}
	color *= brightness;
	// The disc and its halo would light the scene a second time through the reflections.
	if (!AT_CUBEMAP_PASS) {
		float angle = degrees(acos(clamp(dot(dir, sun_direction), -1.0, 1.0)));
		color += sun_color * sun_energy * (1.0 - smoothstep(sun_disc_deg * 0.42, sun_disc_deg * 0.58, angle));
		color += sun_color * (0.35 * exp(-angle * 0.22) + 0.1 * exp(-angle * 0.045));
	}
	COLOR = color;
}
