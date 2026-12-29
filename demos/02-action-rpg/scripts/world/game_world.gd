class_name GameWorld
extends Node3D
## What the player, the camera and the HUD may ask of a level. ForestLevel implements it for the
## real map; tests implement it for small arenas. Nothing outside scripts/world/ should need to know
## more about a level than this.
##
## Conventions: +Y is up, metres. A "yaw" is an angle about +Y in radians for which the horizontal
## direction is Vector3(sin(yaw), 0, cos(yaw)): yaw 0 points along +Z (the way an unrotated character
## model faces), and it equals Node3D.rotation.y of such a model.

## Names of the quality presets, lowest first. set_quality() takes an index into it.
const QUALITY_NAMES: PackedStringArray = ["Low", "Medium", "High"]

## Emitted once when the level has finished building itself (colliders included).
signal built

## Index into QUALITY_NAMES. Change it with set_quality().
var quality: int = 1


## Where the player starts: origin on the ground, basis rotated about Y by the start yaw.
func get_spawn_transform() -> Transform3D:
	return Transform3D.IDENTITY


## The walkable area on the XZ plane (position = corner with the smallest x and z). The player is
## kept inside it; the level may extend beyond it for looks.
func get_bounds() -> Rect2:
	return Rect2(-50.0, -50.0, 100.0, 100.0)


## Height of the ground at (x, z), without trees, rocks or water.
func get_ground_height(_x: float, _z: float) -> float:
	return 0.0


## Unit normal of the ground at (x, z).
func get_ground_normal(_x: float, _z: float) -> Vector3:
	return Vector3.UP


## Height of the water surface, the same everywhere on the map.
func get_water_level() -> float:
	return -1000.0


## How deep the water is above the ground at (x, z): 0 on dry land.
func get_water_depth(x: float, z: float) -> float:
	return maxf(0.0, get_water_level() - get_ground_height(x, z))


## The deepest water the player may walk into from dry land (the river is crossed at fords and
## bridges). Someone who is already in deeper water, for example after a jump, may still walk out.
func get_max_wade_depth() -> float:
	return 0.4


## Named places: [{"name": String, "type": String, "position": Vector3, "radius_m": float}, ...],
## for example the types "bridge", "ford" and "clearing". Tests and picture tours go there.
func get_landmarks() -> Array[Dictionary]:
	return []


## Free spots the map offers for things to hit: [{"position": Vector3, "yaw": float}, ...], the
## position on the ground. Empty when the map names none.
func get_targets() -> Array[Dictionary]:
	return []


## Named camera shots for automated pictures:
## [{"name": String, "position": Vector3, "target": Vector3, "fov_deg": float}, ...].
func get_views() -> Array[Dictionary]:
	return []


## Tells the level where the player is (feet), every frame, so that grass can bend away and
## the level can keep its detail centred on the player.
func set_actor_position(_position: Vector3) -> void:
	pass


## A blade just swept through `origin` (world space) in `direction`, reaching `radius` metres.
## The level makes its plants react. Things with their own node react through hit() instead.
func apply_slash(_origin: Vector3, _direction: Vector3, _radius: float) -> void:
	pass


## Something dropped into the water at `position` (a foot, a landing). Optional ripple or splash.
func apply_splash(_position: Vector3, _strength: float) -> void:
	pass


## Switches the quality preset (shadows, ambient occlusion, plant density, render scale ...).
func set_quality(index: int) -> void:
	quality = clampi(index, 0, QUALITY_NAMES.size() - 1)


func get_quality_name() -> String:
	return QUALITY_NAMES[quality]


## Short facts for the debug overlay, for example {"trees": 412, "triangles": 310000}.
func get_stats() -> Dictionary:
	return {}
