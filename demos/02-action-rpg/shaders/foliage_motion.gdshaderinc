// Movement and thinning of plants, shared by the foliage shaders: wind (weights in UV2, see section
// 6.3 of the forest kit's schema), bending away from the player, and sword swings.
// The global parameters are declared in project.godot and written by ForestLevel. Wind runs on
// `world_time` and not on TIME, because TIME only advances on drawn frames and pictures would not repeat.

global uniform float world_time;
global uniform vec4 world_wind;       // xyz = direction the wind blows towards, w = strength
global uniform vec4 world_actor;      // xyz = the player's feet, w = radius in which plants make room
// The last swings: xyz = origin, w = start in world_time; then xy = direction (x, z), z = radius, w = strength.
global uniform vec4 world_slash_a;
global uniform vec4 world_slash_a_dir;
global uniform vec4 world_slash_b;
global uniform vec4 world_slash_b_dir;

// A tree's two levels of detail replace each other pixel by pixel over this many metres.
const float LOD_BAND_M = 4.0;
// Leaves nearer to the camera than the second number begin to dissolve; at the first they are gone.
const vec2 LENS_CLEAR_M = vec2(0.45, 1.2);

vec2 slash_push(vec3 position, float bend, vec4 slash, vec4 slash_dir) {
	float age = world_time - slash.w;
	if (age < 0.0 || age > 1.2) {
		return vec2(0.0);
	}
	float reach = 1.0 - smoothstep(slash_dir.z * 0.7, slash_dir.z, distance(position, slash.xyz));
	// A hard push along the swing, then a shake that dies out.
	float shake = exp(-4.0 * age) * cos(24.0 * age);
	return slash_dir.xy * (slash_dir.w * reach * shake * bend);
}

// World position of a plant vertex. `origin` is the foot of the plant, `weights` = UV2 (bend, flutter).
// `motion`: x = sway and y = flutter in metres at weight 1, z = how far the plant may be pushed by the
// player and the sword (0 = not at all), w = distance from the camera at which it has shrunk to
// nothing (0 = never).
vec3 move_plant(vec3 position, vec3 normal, vec3 origin, vec2 weights, vec4 motion, vec3 camera) {
	if (motion.w > 0.0) {
		position = mix(position, origin, smoothstep(0.75 * motion.w, motion.w, distance(origin, camera)));
	}
	float bend = weights.x;
	float seed = fract(sin(dot(origin.xz, vec2(12.9898, 78.233))) * 43758.5453) * 6.283;
	float phase = dot(origin.xz, vec2(0.13, 0.17)) + seed;
	float sway = sin(world_time * 1.1 + phase) * 0.6 + sin(world_time * 2.3 + phase * 1.7) * 0.4;
	// Gusts roll over the map with the wind.
	float gust = 0.75 + 0.25 * sin(world_time * 0.6 - dot(origin.xz, world_wind.xz) * 0.12);
	float flutter = sin(world_time * 7.0 + dot(position, vec3(3.1, 2.3, 2.7)));
	position.xz += world_wind.xz * (sway * gust * bend * bend * motion.x * world_wind.w);
	position += normal * (flutter * weights.y * motion.y * world_wind.w);

	if (motion.z > 0.0) {
		vec2 push = slash_push(position, bend, world_slash_a, world_slash_a_dir)
				+ slash_push(position, bend, world_slash_b, world_slash_b_dir);
		// The whole plant leans one way: pushed apart around the player, a flower's petals would be stretched.
		vec2 away = origin.xz - world_actor.xz;
		float gap = distance(position.xz, world_actor.xz);
		float room = (1.0 - smoothstep(0.25 * world_actor.w, world_actor.w, gap))
				* (1.0 - smoothstep(0.8, 1.6, abs(origin.y - world_actor.y)));
		push += away / max(length(away), 0.05) * room * bend;
		push *= motion.z;
		position.xz += push;
		// The tip swings on an arc: what goes sideways also goes down.
		position.y -= dot(push, push) / max(position.y - origin.y + length(push), 0.05) * 0.6;
	}
	return position;
}

// Small differences in brightness and hue between single plants.
vec3 plant_tint(vec3 origin, float variation) {
	float pick = fract(sin(dot(origin.xz, vec2(41.3, 17.7))) * 24634.6345) * 2.0 - 1.0;
	return vec3(1.0 + pick * variation, 1.0, 1.0 - pick * variation * 0.5) * (1.0 + 0.5 * variation * fract(pick * 37.0));
}

// How far a tree at this distance has changed from its detailed (0) to its simple level (1).
float lod_change(float distance_m, float lod_from_m) {
	return smoothstep(lod_from_m - LOD_BAND_M, lod_from_m, distance_m);
}

// An even, stable pattern of thresholds between 0 and 1 over the pixels of the screen, for hiding a
// share of a surface without blending (interleaved gradient noise).
float screen_threshold(vec2 pixel) {
	return fract(52.9829189 * fract(dot(pixel, vec2(0.06711056, 0.00583715))));
}

// Share of a leaf that is left at this distance from the camera, so that a camera inside a crown can
// see. The caller must leave this out in the shadow pass, or the camera would make holes in shadows.
float lens_share(float distance_m) {
	return smoothstep(LENS_CLEAR_M.x, LENS_CLEAR_M.y, distance_m);
}
