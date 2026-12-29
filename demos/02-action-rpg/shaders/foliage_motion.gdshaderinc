// Movement of plants, shared by foliage.gdshader and foliage_solid.gdshader: wind (weights in UV2,
// see section 6.3 of the forest kit's schema), bending away from the player, and sword swings.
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

// 0.25 m for trees, 0.08 m for plants (metres at bend weight 1).
uniform float sway_amount = 0.08;
uniform float flutter_amount = 0.03;
// 1 for plants that react to the player and the sword (metres they may be pushed), 0 for trees.
uniform float reaction = 0.0;
// Distance from the camera at which the plant has shrunk to nothing; 0 = never.
uniform float fade_out_m = 0.0;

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

// World position of a plant vertex. `origin` is the foot of the plant, weights = UV2 (bend, flutter).
vec3 move_plant(vec3 position, vec3 normal, vec3 origin, vec2 weights, vec3 camera) {
	if (fade_out_m > 0.0) {
		position = mix(position, origin, smoothstep(0.75 * fade_out_m, fade_out_m, distance(origin, camera)));
	}
	float bend = weights.x;
	float seed = fract(sin(dot(origin.xz, vec2(12.9898, 78.233))) * 43758.5453) * 6.283;
	float phase = dot(origin.xz, vec2(0.13, 0.17)) + seed;
	float sway = sin(world_time * 1.1 + phase) * 0.6 + sin(world_time * 2.3 + phase * 1.7) * 0.4;
	// Gusts roll over the map with the wind.
	float gust = 0.75 + 0.25 * sin(world_time * 0.6 - dot(origin.xz, world_wind.xz) * 0.12);
	float flutter = sin(world_time * 7.0 + dot(position, vec3(3.1, 2.3, 2.7)));
	position.xz += world_wind.xz * (sway * gust * bend * bend * sway_amount * world_wind.w);
	position += normal * (flutter * weights.y * flutter_amount * world_wind.w);

	if (reaction > 0.0) {
		vec2 push = slash_push(position, bend, world_slash_a, world_slash_a_dir)
				+ slash_push(position, bend, world_slash_b, world_slash_b_dir);
		vec2 away = position.xz - world_actor.xz;
		float gap = length(away);
		float room = (1.0 - smoothstep(0.25 * world_actor.w, world_actor.w, gap))
				* (1.0 - smoothstep(0.8, 1.6, abs(origin.y - world_actor.y)));
		push += away / max(gap, 0.05) * room * bend;
		push *= reaction;
		position.xz += push;
		// The tip swings on an arc: what goes sideways also goes down.
		position.y -= dot(push, push) / max(position.y - origin.y + length(push), 0.05) * 0.6;
	}
	return position;
}
