class_name KeplerOrbit
extends RefCounted
## A Kepler ellipse in scene space: real shape, orientation and timing, artistic size.
##
## Ecliptic coordinates map to the scene as x -> +X, y -> -Z, north -> +Y, so planets move
## counter-clockwise when seen from above, as in reality.

## Orientation of the orbit plane: +Y of this basis is the orbit normal.
var plane: Basis
var eccentricity: float
var semi_major: float

var _mean_anomaly_at_epoch: float
var _mean_motion: float  # radians per day
var _axis_p: Vector3  # from the focus towards the periapsis, semi-major axis long
var _axis_q: Vector3  # 90 degrees ahead of it, semi-minor axis long


func _init(real: Dictionary, scene_semi_major: float) -> void:
	semi_major = scene_semi_major
	eccentricity = real["eccentricity"]
	var node: float = deg_to_rad(real["ascending_node_deg"])
	var periapsis: float = deg_to_rad(real["perihelion_longitude_deg"])
	_mean_anomaly_at_epoch = deg_to_rad(real["mean_longitude_deg"]) - periapsis
	_mean_motion = TAU / float(real["period_days"])
	# With north on +Y, a positive turn about +Y is a positive turn in ecliptic longitude, and the
	# inclination is a positive turn about the line of nodes (+X once the node angle is applied).
	plane = Basis(Vector3.UP, node) * Basis(Vector3.RIGHT, deg_to_rad(real["inclination_deg"]))
	var in_plane: Basis = plane * Basis(Vector3.UP, periapsis - node)
	_axis_p = in_plane * Vector3.RIGHT * semi_major
	_axis_q = in_plane * Vector3.FORWARD * semi_major * sqrt(1.0 - eccentricity * eccentricity)


func position_at(days: float) -> Vector3:
	return point_at(eccentric_anomaly_at(days))


## Solves Kepler's equation M = E - e sin E, returning E in [0, TAU).
func eccentric_anomaly_at(days: float) -> float:
	var mean: float = fposmod(_mean_anomaly_at_epoch + _mean_motion * days, TAU)
	var e_anom: float = mean + eccentricity * sin(mean)
	for i: int in 6:
		e_anom -= (
			(e_anom - eccentricity * sin(e_anom) - mean) / (1.0 - eccentricity * cos(e_anom))
		)
	return fposmod(e_anom, TAU)


## Position relative to the parent for an eccentric anomaly.
func point_at(e_anom: float) -> Vector3:
	return _axis_p * (cos(e_anom) - eccentricity) + _axis_q * sin(e_anom)


## Unit direction of travel for an eccentric anomaly.
func tangent_at(e_anom: float) -> Vector3:
	return (_axis_q * cos(e_anom) - _axis_p * sin(e_anom)).normalized()
