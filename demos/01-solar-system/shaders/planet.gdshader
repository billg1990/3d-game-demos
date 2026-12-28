shader_type spatial;
// Planet and moon surface on a unit sphere: maps if present, procedural pattern if not, plus the
// shadow of the rings. Matte on purpose: planets seen from space have no plastic highlight.
render_mode diffuse_lambert, specular_disabled;

#include "res://shaders/noise.gdshaderinc"
#include "res://shaders/sphere_map.gdshaderinc"

uniform sampler2D albedo_texture : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform bool has_albedo = false;
uniform sampler2D normal_texture : filter_linear_mipmap_anisotropic, repeat_enable;
uniform bool has_normal = false;
uniform sampler2D clouds_texture : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform bool has_clouds = false;
uniform float cloud_opacity = 1.0;
uniform sampler2D night_texture : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform bool has_night = false;
// Bright where there is open water, which mirrors the Sun.
uniform sampler2D spec_texture : filter_linear_mipmap_anisotropic, repeat_enable;
uniform bool has_spec = false;
uniform float ocean_glint = 0.0;
uniform vec3 glint_color : source_color = vec3(1.0, 0.9, 0.75);
uniform float normal_strength = 1.0;
uniform float night_brightness = 0.9;

uniform vec3 base_color : source_color = vec3(0.5);
uniform vec3 second_color : source_color = vec3(0.3);
uniform int fallback_style = 0; // 0 rocky, 1 bands, 2 continents
uniform float noise_seed = 0.0;

uniform sampler2D ring_texture : source_color, filter_linear_mipmap, repeat_disable;
uniform bool has_ring = false;
uniform float ring_inner = 0.0; // 0 = no rings
uniform float ring_outer = 0.0;
uniform float ring_shadow = 0.0;

#include "res://shaders/ring_profile.gdshaderinc"

varying vec3 local_position;
varying vec3 local_sun;
varying vec3 local_camera;

void vertex() {
	local_position = VERTEX;
	// The Sun is always at the world origin.
	mat4 to_local = inverse(MODEL_MATRIX);
	local_sun = (to_local * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	local_camera = (to_local * vec4(CAMERA_POSITION_WORLD, 1.0)).xyz;
}

vec3 fallback_albedo(vec3 n) {
	vec3 p = n * 2.2 + noise_seed;
	if (fallback_style == 1) {
		float swirl = fbm(p * vec3(1.5, 4.0, 1.5), 4) - 0.5;
		float band = fbm(vec3(noise_seed, (n.y + swirl * 0.07) * 9.0, 3.0), 3);
		return mix(second_color, base_color, smoothstep(0.3, 0.65, band)) * (0.92 + 0.3 * swirl);
	}
	float height = fbm(p, 6);
	if (fallback_style == 2) {
		vec3 land = second_color * (0.7 + 0.6 * fbm(p * 4.0, 3));
		vec3 surface = mix(base_color * 0.45, land, smoothstep(0.52, 0.55, height));
		return mix(surface, vec3(0.85), smoothstep(0.86, 0.92, abs(n.y) + (height - 0.5) * 0.2));
	}
	float detail = fbm(p * 5.0, 4);
	return mix(second_color, base_color, smoothstep(0.35, 0.62, height)) * (0.7 + 0.6 * detail);
}

// How much direct sunlight the rings let through to this point.
float ring_light(vec3 n) {
	if (ring_outer <= 0.0) {
		return 1.0;
	}
	vec3 to_sun = local_sun - n;
	float t = -n.y / (abs(to_sun.y) < 1e-5 ? 1e-5 : to_sun.y);
	if (t <= 0.0) {
		return 1.0;
	}
	float r = length(n.xz + to_sun.xz * t);
	// The night side gets no sunlight that could be blocked.
	float daylight = smoothstep(0.0, 0.15, dot(n, normalize(to_sun)));
	return 1.0 - ring_shadow * daylight * ring_profile(r).a;
}

// The Sun mirrored in the sea: a small bright core in a wide faint shine, because waves scatter it.
float sun_glint(vec3 n) {
	vec3 to_sun = normalize(local_sun - n);
	float mirror = max(dot(n, normalize(to_sun + normalize(local_camera - n))), 0.0);
	return (0.7 * pow(mirror, 220.0) + 0.3 * pow(mirror, 30.0)) * smoothstep(0.0, 0.2, dot(n, to_sun));
}

void fragment() {
	vec3 n = normalize(local_position);
	vec2 uv = sphere_uv(n);
	vec2 dx = unwrap(dFdx(uv));
	vec2 dy = unwrap(dFdy(uv));

	vec3 color = has_albedo ? sample_sphere(albedo_texture, uv, dx, dy).rgb : fallback_albedo(n);
	vec3 normal = n;
	vec3 glow = vec3(0.0);
	float water = has_spec ? sample_sphere(spec_texture, uv, dx, dy).r : 0.0;
	if (has_normal) {
		vec3 east = normalize(cross(vec3(0.0, 1.0, 0.0), n) + vec3(1e-6, 0.0, 0.0));
		vec3 north = cross(n, east);
		vec2 slope = sample_sphere(normal_texture, uv, dx, dy).xy * 2.0 - 1.0;
		slope *= normal_strength;
		normal = normalize(east * slope.x + north * slope.y
				+ n * sqrt(max(1.0 - dot(slope, slope), 0.05)));
	}
	if (has_clouds) {
		vec4 clouds = sample_sphere(clouds_texture, uv, dx, dy);
		clouds.a *= cloud_opacity;
		color = mix(color, clouds.rgb, clouds.a);
		normal = normalize(mix(normal, n, clouds.a));
		water *= 1.0 - clouds.a;
	}
	ALBEDO = color * ring_light(n);
	NORMAL = normalize((VIEW_MATRIX * MODEL_MATRIX * vec4(normal, 0.0)).xyz);

	if (has_night) {
		float sun_height = dot(n, normalize(local_sun - n));
		vec3 lights = sample_sphere(night_texture, uv, dx, dy).rgb;
		glow += lights * night_brightness * (1.0 - smoothstep(-0.12, 0.05, sun_height));
	}
	if (has_spec) {
		glow += glint_color * ocean_glint * water * sun_glint(n);
	}
	EMISSION = glow;
}
