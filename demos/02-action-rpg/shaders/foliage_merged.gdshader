shader_type spatial;
// All plants of a map cell in one mesh: grass and ferns, or bushes and the simple levels of the
// trees, which also cast the shadow of the detailed one. The mesh stands in world space. What differs from
// plant to plant is in CUSTOM0 (xyz = foot of the plant, w = kind + a number from 0 to 1 of its own),
// what differs from kind to kind in the tables below, filled by FoliageKinds.
render_mode cull_disabled, world_vertex_coords, diffuse_lambert_wrap, specular_schlick_ggx;

#include "foliage_motion.gdshaderinc"

const int MAX_KINDS = 32;

uniform sampler2DArray albedo_maps : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
// rgb = colour, a = roughness.
uniform vec4 kind_color[MAX_KINDS] : source_color;
// See move_plant().
uniform vec4 kind_motion[MAX_KINDS];
// x = layer of albedo_maps, y = alpha below which a pixel is cut out (0 = solid, texture repeats),
// z = share of the plants that is drawn.
uniform vec3 kind_look[MAX_KINDS];
// Level of detail: x = distance at which it has taken over from the level before (0 = there is none),
// y = distance at which the next one has taken over (0 = there is none).
uniform vec2 kind_range[MAX_KINDS];
uniform float translucency = 0.35;
uniform float variation = 0.12;

varying flat vec3 tint;
varying flat vec3 surface;    // x = layer, y = cut-off, z = roughness
varying flat vec2 pixels;     // the thresholds from x to y are shown, see screen_threshold()

void vertex() {
	vec3 origin = CUSTOM0.xyz;
	int kind = int(CUSTOM0.w);
	vec3 camera = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	vec2 range = kind_range[kind];
	pixels = vec2(0.0, 1.0);
	// Shadows always come from the simple level, whichever is seen: they never change shape.
	if (!IN_SHADOW_PASS) {
		float gap = distance(origin, camera);
		if (range.x > 0.0) {
			pixels.y = lod_change(gap, range.x);
		}
		if (range.y > 0.0) {
			pixels.x = lod_change(gap, range.y);
		}
	}
	if (pixels.x >= pixels.y || fract(CUSTOM0.w) > kind_look[kind].z) {
		VERTEX = origin;
	} else {
		VERTEX = move_plant(VERTEX, NORMAL, origin, UV2, kind_motion[kind], camera);
	}
	tint = plant_tint(origin, variation) * kind_color[kind].rgb;
	surface = vec3(kind_look[kind].xy, kind_color[kind].a);
}

void fragment() {
	if (!IN_SHADOW_PASS) {
		// Two levels of a tree share the pixels between them, so together they are never see-through.
		float threshold = screen_threshold(FRAGCOORD.xy);
		if (threshold < pixels.x || threshold >= min(pixels.y, lens_share(length(VERTEX)))) {
			discard;
		}
	}
	// By hand, because a border must neither wrap round on leaves nor blur where bark repeats.
	bool solid = surface.y <= 0.0;
	vec2 uv = solid ? fract(UV) : UV;
	vec4 texel = textureGrad(albedo_maps, vec3(uv, surface.x), dFdx(UV), dFdy(UV));
	ALPHA = solid ? 1.0 : texel.a;
	ALPHA_SCISSOR_THRESHOLD = solid ? 0.5 : surface.y;
	ALBEDO = texel.rgb * COLOR.rgb * tint;
	ROUGHNESS = surface.z;
	SPECULAR = 0.3;
	BACKLIGHT = solid ? vec3(0.0) : ALBEDO * translucency;
	// See foliage.gdshader: the kit's normals are meant for both sides of a card.
	NORMAL = FRONT_FACING ? NORMAL : -NORMAL;
}
