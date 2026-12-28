class_name StartWindow
extends RefCounted
## Sizes the window for the screen it opens on. macOS counts window sizes in physical pixels, so the
## fixed 1600x900 of project.godot would open at only 800x450 points on a Retina display.

## Share of the usable screen (without menu bar and Dock) that the window covers in each direction.
const SCREEN_SHARE := 0.8


## The window that covers SCREEN_SHARE of a usable screen area, centred in it.
static func rect_for(usable: Rect2i) -> Rect2i:
	var size := Vector2i((Vector2(usable.size) * SCREEN_SHARE).round())
	return Rect2i(usable.position + (usable.size - size) / 2, size)


## Applies it, unless someone asked for a certain window: tests, the movie writer, --resolution ...
static func fit(window: Window) -> void:
	if DisplayServer.get_name() == "headless" or window.mode != Window.MODE_WINDOWED:
		return
	if not OS.get_cmdline_user_args().is_empty() or not Engine.get_write_movie_path().is_empty():
		return
	# OS.get_cmdline_args() does not contain options that the engine handled itself, so --resolution
	# shows only in its effect: the window no longer has the size from project.godot.
	var project_size := Vector2i(
		ProjectSettings.get_setting("display/window/size/window_width_override"),
		ProjectSettings.get_setting("display/window/size/window_height_override")
	)
	if window.size != project_size:
		return
	var usable: Rect2i = DisplayServer.screen_get_usable_rect(window.current_screen)
	if usable.has_area():
		var rect: Rect2i = rect_for(usable)
		window.size = rect.size
		window.position = rect.position
