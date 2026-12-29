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
	vec3 normal;   // world space, not normalised
};

// A texture laid on the ground from above smears down a steep face, so steep faces are textured from the
// side. Between these two values of the normal's Y (52 and 38 degrees of slope) the two are mixed.
const float STEEP_NORMAL_Y = 0.62;
const float GENTLE_NORMAL_Y = 0.79;
// Shares below this are not worth sampling.
const float SHARE_MIN = 0.004;

// How much each projection counts: along X, from above, along Z. On gentle ground (0, 1, 0).
vec3 projection_shares(vec3 up) {
	vec3 a = abs(up);
	float above = smoothstep(STEEP_NORMAL_Y, GENTLE_NORMAL_Y, a.y);
	float along_x = smoothstep(-0.12, 0.12, a.x - a.z);
	return vec3((1.0 - above) * along_x, above, (1.0 - above) * (1.0 - along_x));
}

// Adds one projection of one layer. `right` and `top` say where the image's right and upper edge point.
void add_projection(inout Layer layer, sampler2D albedo_map, sampler2D normal_map, vec2 uv, vec4 uv_grad, float far,
		vec3 up, vec3 right, vec3 top, float share) {
	vec3 albedo = textureGrad(albedo_map, uv, uv_grad.xy, uv_grad.zw).rgb;
	if (far > 0.0) {
		// Turned a little as well, so that the two patterns never line up.
		mat2 turn = mat2(vec2(0.8, 0.6), vec2(-0.6, 0.8)) * FAR_TILING;
		vec3 wide = textureGrad(albedo_map, turn * uv, turn * uv_grad.xy, turn * uv_grad.zw).rgb;
		albedo = mix(albedo, wide, far * 0.6);
	}
	vec2 slope = textureGrad(normal_map, uv, uv_grad.xy, uv_grad.zw).xy * 2.0 - 1.0;
	layer.albedo += albedo * share;
	layer.normal += (up * sqrt(max(1.0 - dot(slope, slope), 0.0)) + right * slope.x + top * slope.y) * share;
}

Layer sample_layer(sampler2D albedo_map, sampler2D normal_map, float tile, vec4 surface, vec3 at, vec3 at_dx, vec3 at_dy,
		float far, vec3 up, vec3 shares) {
	Layer result = Layer(vec3(0.0), vec3(0.0));
	at /= tile;
	at_dx /= tile;
	at_dy /= tile;
	if (shares.y > SHARE_MIN) {
		// Image-right is east and image-up is north (-Z).
		add_projection(result, albedo_map, normal_map, at.xz, vec4(at_dx.xz, at_dy.xz), far,
				up, vec3(1.0, 0.0, 0.0), vec3(0.0, 0.0, -1.0), shares.y);
	}
	if (shares.x > SHARE_MIN) {
		add_projection(result, albedo_map, normal_map, vec2(at.z, -at.y), vec4(at_dx.z, -at_dx.y, at_dy.z, -at_dy.y), far,
				up, vec3(0.0, 0.0, 1.0), vec3(0.0, 1.0, 0.0), shares.x);
	}
	if (shares.z > SHARE_MIN) {
		add_projection(result, albedo_map, normal_map, vec2(at.x, -at.y), vec4(at_dx.x, -at_dx.y, at_dy.x, -at_dy.y), far,
				up, vec3(1.0, 0.0, 0.0), vec3(0.0, 1.0, 0.0), shares.z);
	}
	result.albedo *= surface.rgb;
	return result;
}

void fragment() {
	vec3 up = normalize(world_normal);
	vec2 map_uv = world_position.xz / world_size + 0.5;
	vec4 weight;
	weight.yzw = texture(splat_map, map_uv).rgb;
	weight.x = max(0.0, 1.0 - weight.y - weight.z - weight.w);

	vec3 shares = projection_shares(up);
	// Taken here once: texture coordinates that are only computed inside a branch have no neighbours to compare with.
	vec3 at_dx = dFdx(world_position);
	vec3 at_dy = dFdy(world_position);
	float view_distance = length(VERTEX);
	float far = smoothstep(far_tiling_start_m, far_tiling_end_m, view_distance);

	Layer layers[4];
	for (int k = 0; k < 4; k++) {
		layers[k].albedo = vec3(0.0);
		layers[k].normal = up;
	}
	if (weight.x > 0.004) {
		layers[0] = sample_layer(layer_albedo[0], layer_normal[0], layer_tile[0], layer_surface[0],
				world_position, at_dx, at_dy, far, up, shares);
	}
	if (weight.y > 0.004) {
		layers[1] = sample_layer(layer_albedo[1], layer_normal[1], layer_tile[1], layer_surface[1],
				world_position, at_dx, at_dy, far, up, shares);
	}
	if (weight.z > 0.004) {
		layers[2] = sample_layer(layer_albedo[2], layer_normal[2], layer_tile[2], layer_surface[2],
				world_position, at_dx, at_dy, far, up, shares);
	}
	if (weight.w > 0.004) {
		layers[3] = sample_layer(layer_albedo[3], layer_normal[3], layer_tile[3], layer_surface[3],
				world_position, at_dx, at_dy, far, up, shares);
	}

	// Bright spots of a texture are its high spots: let them win at the borders, so sand fills the
	// gaps between grass tufts instead of fading through them.
	for (int k = 0; k < 4; k++) {
		float bright = dot(layers[k].albedo, vec3(0.3, 0.6, 0.1));
		weight[k] *= mix(1.0, pow(0.15 + sqrt(bright), 3.0) * 6.0, border_detail * step(0.004, weight[k]) * (1.0 - weight[k]));
	}
	weight /= weight.x + weight.y + weight.z + weight.w;

	vec3 albedo = vec3(0.0);
	vec3 normal = vec3(0.0);
	float roughness = 0.0;
	for (int k = 0; k < 4; k++) {
		albedo += layers[k].albedo * weight[k];
		normal += layers[k].normal * weight[k];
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
	NORMAL = normalize((VIEW_MATRIX * vec4(normal, 0.0)).xyz);
}
