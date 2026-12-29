shader_type spatial;
// Ground of the forest map: up to four tiling layers blended by the kit's splat map.
// The mesh is built in world space, so VERTEX and NORMAL need no transform in the vertex stage.
// Layer 0 is the base layer (the remainder of the splat weights), layers 1 to 3 are the splat
// map's red, green and blue channel.

uniform sampler2D splat_map : filter_linear, repeat_disable, hint_default_black;
uniform sampler2D tint_map : source_color, filter_linear_mipmap, repeat_disable;
uniform bool has_tint = false;
uniform float world_size = 100.0;

uniform sampler2D layer_albedo[4] : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D layer_normal[4] : filter_linear_mipmap_anisotropic, repeat_enable;
// Texture arrays cannot have a default, so TerrainBuilder fills every slot.
// Flat colour of a layer whose texture is missing, else white. xyz = colour, w = roughness.
uniform vec4 layer_surface[4] : source_color;
uniform float layer_tile[4];

// How strongly the layers' own light and dark parts shape their borders (0 = plain cross-fade).
uniform float border_detail : hint_range(0.0, 1.0) = 0.7;
// Beyond this distance a second, larger tiling hides the repetition of the first.
uniform float far_tiling_start_m = 6.0;
uniform float far_tiling_end_m = 26.0;
const float FAR_TILING = 0.23;

// Ground under water loses light with depth, red first: the water surface itself can only blend.
uniform float water_level = -1000.0;
const vec3 WATER_ABSORPTION = vec3(2.4, 0.75, 0.65);    // per metre of depth
// The ground is darker and shinier up to this height above the water.
const float WET_BAND_M = 0.12;

varying vec3 world_position;
varying vec3 world_normal;

void vertex() {
	world_position = VERTEX;
	world_normal = NORMAL;
}

struct Layer {
	vec3 albedo;
	vec3 bump;   // world space on flat ground: x = east, y = up, z = south
};

// Steep faces (rock) are textured from the side, so the pattern does not smear down the slope.
vec2 layer_uv(float tile, vec3 up) {
	vec3 a = abs(up);
	if (a.y > 0.62) {
		return world_position.xz / tile;
	}
	return (a.x > a.z ? vec2(world_position.z, -world_position.y) : vec2(world_position.x, -world_position.y)) / tile;
}

Layer sample_layer(sampler2D albedo_map, sampler2D normal_map, float tile, vec4 surface, vec2 uv, vec4 uv_grad, float far) {
	Layer result;
	uv /= tile;
	uv_grad /= tile;
	result.albedo = textureGrad(albedo_map, uv, uv_grad.xy, uv_grad.zw).rgb;
	if (far > 0.0) {
		// Turned a little as well, so that the two patterns never line up.
		mat2 turn = mat2(vec2(0.8, 0.6), vec2(-0.6, 0.8)) * FAR_TILING;
		vec3 wide = textureGrad(albedo_map, turn * uv, turn * uv_grad.xy, turn * uv_grad.zw).rgb;
		result.albedo = mix(result.albedo, wide, far * 0.6);
	}
	result.albedo *= surface.rgb;
	vec2 slope = textureGrad(normal_map, uv, uv_grad.xy, uv_grad.zw).xy * 2.0 - 1.0;
	// Image-right is east and image-up is north (-Z): red = +X, green = -Z.
	result.bump = vec3(slope.x, sqrt(max(1.0 - dot(slope, slope), 0.0)), -slope.y);
	return result;
}

void fragment() {
	vec3 up = normalize(world_normal);
	vec2 map_uv = world_position.xz / world_size + 0.5;
	vec4 weight;
	weight.yzw = texture(splat_map, map_uv).rgb;
	weight.x = max(0.0, 1.0 - weight.y - weight.z - weight.w);

	vec2 uv = layer_uv(1.0, up);
	// Taken from the unswitched projection: a jump of `uv` between two pixels would blur a whole block.
	vec4 uv_grad = vec4(dFdx(world_position.xz), dFdy(world_position.xz));
	float view_distance = length(VERTEX);
	float far = smoothstep(far_tiling_start_m, far_tiling_end_m, view_distance);

	Layer layers[4];
	for (int k = 0; k < 4; k++) {
		layers[k].albedo = vec3(0.0);
		layers[k].bump = vec3(0.0, 1.0, 0.0);
	}
	if (weight.x > 0.004) {
		layers[0] = sample_layer(layer_albedo[0], layer_normal[0], layer_tile[0], layer_surface[0], uv, uv_grad, far);
	}
	if (weight.y > 0.004) {
		layers[1] = sample_layer(layer_albedo[1], layer_normal[1], layer_tile[1], layer_surface[1], uv, uv_grad, far);
	}
	if (weight.z > 0.004) {
		layers[2] = sample_layer(layer_albedo[2], layer_normal[2], layer_tile[2], layer_surface[2], uv, uv_grad, far);
	}
	if (weight.w > 0.004) {
		layers[3] = sample_layer(layer_albedo[3], layer_normal[3], layer_tile[3], layer_surface[3], uv, uv_grad, far);
	}

	// Bright spots of a texture are its high spots: let them win at the borders, so sand fills the
	// gaps between grass tufts instead of fading through them.
	for (int k = 0; k < 4; k++) {
		float bright = dot(layers[k].albedo, vec3(0.3, 0.6, 0.1));
		weight[k] *= mix(1.0, pow(0.15 + sqrt(bright), 3.0) * 6.0, border_detail * step(0.004, weight[k]) * (1.0 - weight[k]));
	}
	weight /= weight.x + weight.y + weight.z + weight.w;

	vec3 albedo = vec3(0.0);
	vec3 bump = vec3(0.0);
	float roughness = 0.0;
	for (int k = 0; k < 4; k++) {
		albedo += layers[k].albedo * weight[k];
		bump += layers[k].bump * weight[k];
		roughness += layer_surface[k].a * weight[k];
	}
	if (has_tint) {
		// The kit's mid-grey 128 (0.216 linear) means "no change".
		albedo *= texture(tint_map, map_uv).rgb / 0.2159;
	}
	float depth = water_level - world_position.y;
	float wet = smoothstep(-WET_BAND_M, 0.0, depth);
	ALBEDO = albedo * mix(1.0, 0.6, wet) * exp(-WATER_ABSORPTION * max(depth, 0.0));
	ROUGHNESS = mix(roughness, 0.55, wet);
	SPECULAR = 0.3;
	vec3 normal = normalize(vec3(up.x + bump.x, up.y * bump.y, up.z + bump.z));
	NORMAL = normalize((VIEW_MATRIX * vec4(normal, 0.0)).xyz);
}
