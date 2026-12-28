shader_type sky;
// Star background: the panorama if there is one, otherwise stars from a hash and a faint Milky Way.

#include "res://shaders/noise.gdshaderinc"

uniform sampler2D panorama : source_color, filter_linear, repeat_enable;
uniform bool has_panorama = false;
uniform float brightness = 1.0;

// One layer of stars on a cube wrapped around the viewer: at most one star per grid cell.
vec3 star_layer(vec3 dir, float cells, float chance, float pixel) {
	vec3 a = abs(dir);
	vec3 major = step(a.yzx, a.xyz) * step(a.zxy, a.xyz);
	float axis = dot(major, vec3(0.0, 1.0, 2.0));
	float depth = axis < 0.5 ? dir.x : (axis < 1.5 ? dir.y : dir.z);
	vec2 face = (axis < 0.5 ? dir.yz : (axis < 1.5 ? dir.zx : dir.xy)) / abs(depth);
	// atan spreads the cells evenly over the sphere instead of crowding them in the corners.
	vec2 grid = (atan(face) * 4.0 / PI * 0.5 + 0.5) * cells;
	vec3 key = vec3(floor(grid), axis * 2.0 + step(0.0, depth) + cells);
	if (hash13(key) > chance) {
		return vec3(0.0);
	}
	vec2 star = floor(grid) + 0.2 + 0.6 * vec2(hash13(key + 11.7), hash13(key + 23.1));
	float angle = length(grid - star) / cells * PI * 0.5;
	// Steep brightness spread: a few bright stars among many faint ones.
	float magnitude = pow(hash13(key + 37.9), 14.0);
	float size = pixel * (0.55 + 0.75 * magnitude);
	vec3 tint = mix(vec3(1.0, 0.78, 0.6), vec3(0.68, 0.8, 1.0), hash13(key + 51.3));
	return tint * (0.12 + 1.1 * magnitude) * exp(-angle * angle / (size * size));
}

void sky() {
	vec3 color;
	if (has_panorama) {
		// Not SKY_COORDS, which shows the map mirrored. The map stores ecliptic longitude like a globe,
		// growing to the right, and the scene has longitude 0 on +X and 90 on -Z. Seen from inside,
		// longitude therefore grows to the left. Lod 0 avoids a seam line where the map wraps.
		vec2 uv = vec2(
				atan(-EYEDIR.z, EYEDIR.x) / TAU + 0.5, acos(clamp(EYEDIR.y, -1.0, 1.0)) / PI);
		color = textureLod(panorama, uv, 0.0).rgb;
	} else {
		float pixel = max(length(fwidth(EYEDIR)) * 0.7, 0.0005);
		color = star_layer(EYEDIR, 50.0, 0.4, pixel) + 0.6 * star_layer(EYEDIR, 110.0, 0.35, pixel);
		// Milky Way: a hazy band around the sky's equator, broken up by dark dust.
		float cloud = fbm(EYEDIR * 4.0, 5);
		float band = exp(-pow(EYEDIR.y * 3.6 + (cloud - 0.5) * 0.8, 2.0));
		float dust = smoothstep(0.35, 0.62, fbm(EYEDIR * vec3(7.0, 14.0, 7.0) + 9.0, 5));
		color += vec3(0.034, 0.033, 0.043) * band * (0.25 + 1.1 * dust * cloud);
		color += 0.5 * star_layer(EYEDIR, 220.0, 0.55 * band, pixel);
	}
	COLOR = color * brightness;
}
