class_name TestCase
extends Node
## Base class for the scripts in tests/ (its file name must not start with "test_", or
## run_checks.sh would run it as a test): counts checks and ends the run with DevTools.finish().
##
##   extends TestCase
##   func _ready() -> void:
##       check(1 + 1 == 2, "arithmetic")
##       await DevTools.wait_physics_frames(10)
##       done()

var _checks: int = 0
var _failures: PackedStringArray = []


func check(ok: bool, what: String) -> void:
	_checks += 1
	if not ok:
		_failures.append(what)


func check_near(value: float, expected: float, tolerance: float, what: String) -> void:
	check(absf(value - expected) <= tolerance, "%s: %f, expected %f +- %f" % [what, value, expected, tolerance])


func check_between(value: float, low: float, high: float, what: String) -> void:
	check(value >= low and value <= high, "%s: %f, expected %f to %f" % [what, value, low, high])


## Prints the failed checks and ends the run. `note` is added to the TEST OK line, for numbers
## worth seeing in the log of tools/run_checks.sh.
func done(note := "") -> void:
	for failure: String in _failures:
		print("  failed: ", failure)
	var summary: String = "%d checks, %d failed" % [_checks, _failures.size()]
	DevTools.finish(_failures.is_empty(), summary if note.is_empty() else summary + "; " + note)
