class_name RenderQuality
extends RefCounted
## The quality presets in one table, and the code that applies the parts that belong to the engine
## (shadows, anti-aliasing, resolution). PlantBatches applies `cover_*`, `lod_reach`,
## `far_trees_m` and `small_shadows`, TerrainBuilder `ground_lod_m`.

## One row per entry of GameWorld.QUALITY_NAMES.
## shadow_m:      how far from the camera shadows reach
## splits:        cascades of the sun's shadow map (2 or 4)
## shadow_px:     width of the shadow map
## soft_filter:   RenderingServer.SHADOW_QUALITY_*
## bias, normal_bias: keep the ground from shadowing itself in stripes; coarser shadow maps need more
## ssao:          darkening in corners and under plants
## msaa:          Viewport.MSAA_*
## megapixels:    most pixels the 3D picture is computed in; a larger window is scaled up from that
## cover_share:   share of the grass, ferns and flowers that is drawn
## cover_reach:   factor on the map's distances at which they, bushes and small rocks disappear
## lod_reach:     factor on the map's distances at which trees switch from their detailed to their simple model
## far_trees_m:   distance at which trees switch to an even simpler model; not less than shadow_m, because
##                the simple model casts the shadows
## small_shadows: rocks below knee height cast shadows
## ground_lod_m:  distance at which chunks of the ground switch to half the resolution
const PRESETS: Array[Dictionary] = [
	{
		"shadow_m": 40.0, "splits": 2, "shadow_px": 2048, "soft_filter": RenderingServer.SHADOW_QUALITY_SOFT_LOW,
		"bias": 0.1, "normal_bias": 2.5,
		"ssao": false, "msaa": Viewport.MSAA_2X, "megapixels": 1.3, "cover_share": 0.45, "cover_reach": 0.7, "lod_reach": 0.75, "far_trees_m": 45.0,
		"small_shadows": false, "ground_lod_m": 35.0,
	},
	{
		"shadow_m": 65.0, "splits": 2, "shadow_px": 4096, "soft_filter": RenderingServer.SHADOW_QUALITY_SOFT_LOW,
		"bias": 0.04, "normal_bias": 1.2,
		"ssao": true, "msaa": Viewport.MSAA_4X, "megapixels": 2.6, "cover_share": 0.8, "cover_reach": 1.0, "lod_reach": 1.0, "far_trees_m": 75.0,
		"small_shadows": true, "ground_lod_m": 50.0,
	},
	{
		"shadow_m": 100.0, "splits": 4, "shadow_px": 8192, "soft_filter": RenderingServer.SHADOW_QUALITY_SOFT_MEDIUM,
		"bias": 0.04, "normal_bias": 1.2,
		"ssao": true, "msaa": Viewport.MSAA_4X, "megapixels": 6.0, "cover_share": 1.0, "cover_reach": 1.3, "lod_reach": 1.4, "far_trees_m": 110.0,
		"small_shadows": true, "ground_lod_m": 75.0,
	},
]
## The picture is never computed in less than this share of the window's width and height.
const MIN_RENDER_SCALE := 0.5


## Share of the window's width and height in which the 3D picture is computed.
static func render_scale(preset: Dictionary, window_pixels: Vector2i) -> float:
	var pixels: float = maxf(1.0, float(window_pixels.x) * window_pixels.y)
	return clampf(sqrt(float(preset.megapixels) * 1.0e6 / pixels), MIN_RENDER_SCALE, 1.0)


static func apply(preset: Dictionary, viewport: Viewport, sun: DirectionalLight3D, environment: Environment) -> void:
	sun.directional_shadow_max_distance = preset.shadow_m
	sun.shadow_bias = preset.bias
	sun.shadow_normal_bias = preset.normal_bias
	if int(preset.splits) == 4:
		sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS
		# The first cascade covers the character 3 to 6 m in front of the camera with the finest texels.
		sun.directional_shadow_split_1 = 8.0 / float(preset.shadow_m)
		sun.directional_shadow_split_2 = 20.0 / float(preset.shadow_m)
		sun.directional_shadow_split_3 = 0.5
	else:
		sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS
		sun.directional_shadow_split_1 = 12.0 / float(preset.shadow_m)
	environment.ssao_enabled = preset.ssao
	RenderingServer.directional_shadow_atlas_set_size(preset.shadow_px, true)
	RenderingServer.directional_soft_shadow_filter_set_quality(preset.soft_filter)
	viewport.msaa_3d = preset.msaa
	viewport.scaling_3d_scale = render_scale(preset, viewport.get_window().size)
