extends Node
## Autoload "SimClock": the simulated date and how fast it runs.
##
## Every position in the game is a pure function of [member sim_days], so pausing is exact and
## jumping to any date is safe.

signal speed_changed
## Emitted when the date jumps instead of flowing, so that visuals can re-synchronise.
signal date_jumped

## Simulated days per real second.
const SPEED_STEPS: Array[float] = [
	1.0 / 86400.0, 1.0 / 1440.0, 1.0 / 24.0, 0.25, 1.0, 5.0, 30.0, 100.0, 365.25,
]
const SPEED_LABELS: Array[String] = [
	"Real time", "1 min/s", "1 hour/s", "6 hours/s", "1 day/s", "5 days/s", "30 days/s",
	"100 days/s", "1 year/s",
]
const SECONDS_PER_DAY := 86400.0
## Unix time of the J2000.0 epoch, 2000-01-01 12:00 UTC.
const J2000_UNIX := 946728000.0

## Simulated days since J2000.0.
var sim_days: float = 0.0
var paused: bool = false:
	set(value):
		if value != paused:
			paused = value
			speed_changed.emit()
var speed_index: int = 5
## The speed used by [method reset_to_now]; the solar system overwrites it from its data file.
var default_speed_index: int = 5


func _init() -> void:
	reset_to_now()


func _process(delta: float) -> void:
	sim_days += get_days_per_second() * delta


func faster() -> void:
	set_speed_index(speed_index + 1)


func slower() -> void:
	set_speed_index(speed_index - 1)


func toggle_pause() -> void:
	paused = not paused


func set_speed_index(i: int) -> void:
	var clamped: int = clampi(i, 0, SPEED_STEPS.size() - 1)
	if clamped != speed_index:
		speed_index = clamped
		speed_changed.emit()


## Goes back to the system date at the default speed, unpaused.
func reset_to_now() -> void:
	sim_days = (Time.get_unix_time_from_system() - J2000_UNIX) / SECONDS_PER_DAY
	set_speed_index(default_speed_index)
	paused = false
	date_jumped.emit()


## Jumps to 12:00 UTC on the given date (noon, because the J2000.0 epoch itself is a noon).
func set_date(year: int, month: int, day: int) -> void:
	var noon: Dictionary = {
		"year": year, "month": month, "day": day, "hour": 12, "minute": 0, "second": 0,
	}
	sim_days = (float(Time.get_unix_time_from_datetime_dict(noon)) - J2000_UNIX) / SECONDS_PER_DAY
	date_jumped.emit()


## Simulated days per real second right now; 0.0 when paused.
func get_days_per_second() -> float:
	return 0.0 if paused else SPEED_STEPS[speed_index]


func get_speed_label() -> String:
	return "Paused" if paused else SPEED_LABELS[speed_index]


func get_date_string() -> String:
	var unix: int = floori(sim_days * SECONDS_PER_DAY + J2000_UNIX)
	var d: Dictionary = Time.get_datetime_dict_from_unix_time(unix)
	return "%04d-%02d-%02d %02d:%02d UTC" % [d.year, d.month, d.day, d.hour, d.minute]
