class_name Settings
extends RefCounted
## The few choices the game remembers between runs: look sensitivity, the view over
## the shoulder, quality preset, controls hint.
## Any run with game arguments (tests, picture tours) neither reads nor writes the player's file.

const SECTION := "game"

static var path: String = "user://settings.cfg"
static var enabled: bool = OS.get_cmdline_user_args().is_empty()


## The stored value, or `default` if there is none or it has another type.
static func get_value(key: StringName, default: Variant) -> Variant:
	var file := ConfigFile.new()
	if not enabled or file.load(path) != OK:
		return default
	var value: Variant = file.get_value(SECTION, key, default)
	return value if typeof(value) == typeof(default) else default


static func set_value(key: StringName, value: Variant) -> void:
	if not enabled:
		return
	var file := ConfigFile.new()
	file.load(path)  # A missing file is fine: this creates it.
	file.set_value(SECTION, key, value)
	file.save(path)
