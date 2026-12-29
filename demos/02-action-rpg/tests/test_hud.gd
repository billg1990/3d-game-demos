extends PlayerCase
## The HUD's switches, texts and layout, and that the settings file is left alone by tests.
## scene: res://scenes/arena.tscn


func _ready() -> void:
	await take_over()
	await _test_keys()
	await _test_toasts()
	await _test_overlay()
	await _test_layout()
	_test_hidden()
	_test_settings()
	done()


func _press(code: Key, command := false) -> void:
	for pressed: bool in [true, false] as Array[bool]:
		var event := InputEventKey.new()
		event.keycode = code
		event.physical_keycode = code
		event.pressed = pressed
		# Cmd on macOS, Ctrl elsewhere.
		event.meta_pressed = command and OS.has_feature("macos")
		event.ctrl_pressed = command and not OS.has_feature("macos")
		Input.parse_input_event(event)
		await get_tree().process_frame


func _test_keys() -> void:
	check(hud._hint.visible, "the hint is there at the start")
	check(hud._click_to_play.visible, "click to play, while the pointer is free")
	await _press(KEY_H)
	check(not hud._hint.visible, "H hides the hint")
	await _press(KEY_H)
	check(hud._hint.visible, "H shows it again")
	rig.set_pointer_captured(true)
	check(not hud._click_to_play.visible, "no 'click to play' while playing")
	rig.set_pointer_captured(false)
	check(hud._click_to_play.visible, "back when the pointer is free")
	var row_keys: String = " ".join(ControlsHint.ROWS.keys())
	check(hud._hint.find_children("*", "Label", true, false).size() == 2 * ControlsHint.ROWS.size(), "rows")
	for key: String in ["W A S D", "Shift", "X", "Space", "F", "Esc", "[", "C", "T", "R", "G", "H", "I", "V"]:
		check(row_keys.contains(key), "the hint names " + key)


func _test_toasts() -> void:
	var visual: CharacterVisual = player.visual
	hud.show_toast("Some Knight")
	await _frames(2)
	check(hud._toast.visible and hud._toast_label.text == "Some Knight", "a short message")
	check(not hud._toast_note.visible, "no small print unless there is some")
	await seconds(HUD.TOAST_TIME - 0.2)
	check(hud._toast.visible and hud._toast.modulate.a > 0.99, "readable for 2 s")
	await seconds(HUD.TOAST_FADE + 0.4)
	check(not hud._toast.visible, "then gone")
	await _press(KEY_G)
	check(hud._toast_label.text.contains(world.get_quality_name()), "G names the quality")
	var style: CharacterVisual.AttackStyle = visual.attack_style
	await _press(KEY_T)
	check(visual.attack_style != style and hud._toast_label.text.contains("Attack style"), "T")
	await _press(KEY_T)
	check(visual.attack_style == style, "T again")
	await _press(KEY_BRACKETRIGHT)
	check(hud._toast_label.text.contains("%.2f" % rig.sensitivity), "] names the sensitivity")
	await _press(KEY_BRACKETLEFT)
	# C goes through the real models and names each; once round is back where it was.
	var first: String = visual.get_character_name()
	for i: int in visual.get_character_count():
		await _press(KEY_C)
		check(hud._toast_label.text == visual.get_character_name(), "C names the character")
		var made_by: String = visual.get_character_info().get("made_by", "")
		check(hud._toast_note.text.replace("\n", " ") == made_by and hud._toast_note.visible == not made_by.is_empty(), "and its maker")
	check(visual.get_character_name() == first, "C goes round")
	await _press(KEY_X)
	check(player.walking and hud._toast_label.text.contains("walk"), "X names the pace")
	await _press(KEY_X)
	check(not player.walking and hud._toast_label.text.contains("jog"), "X again")
	await _press(KEY_V)
	check(rig.over_shoulder and hud._toast_label.text.contains("shoulder"), "V names the view")
	await _press(KEY_V)
	check(not rig.over_shoulder and hud._toast_label.text.contains("centred"), "V again")
	# Cmd combinations belong to the system.
	var quality: int = world.quality
	await _press(KEY_G, true)
	check(world.quality == quality, "Cmd+G does nothing")
	player.global_position = Vector3(5.0, 0.0, -4.0)
	await _press(KEY_R)
	await ticks(1)
	check(player.global_position.length() < 0.1, "R goes back to the start")


func _test_overlay() -> void:
	check(not hud._overlay.visible, "no overlay at the start")
	await _press(KEY_I)
	check(hud._overlay.visible, "I shows it")
	forward()
	await seconds(0.8)
	release_all()
	var text: String = hud._overlay.get_text()
	for part: String in [
		"FPS", "ms", "Renderer", "Adapter", "Window", "screen scale", "Quality " + world.get_quality_name(),
		"State Ground", "animation", "Speed", "Paces %.2f" % player.walk_speed, "legs", "View centred", "Position", "On floor yes", "water depth", "Camera",
		"Character " + player.visual.get_character_name(), "Attack style", "Level: test arena",
	]:
		check(text.contains(part), "the overlay tells '%s'" % part)
	check(not text.contains("Speed 0.00"), "the speed is live")


func _frames(n: int) -> void:
	for i: int in n:
		await get_tree().process_frame


func _test_layout() -> void:
	# The longest text there is: the banner of a character with a long story.
	hud.show_toast(
		"Man-at-arms (MakeHuman body, coded armour)",
		"Mesh and textures built by agents' code on a CC0 body from MakeHuman; rig after the CC0 Universal"
		+ " Animation Library by Quaternius; walk, jog and sword strokes keyed by code, the rest from the library.",
		60.0
	)
	await _frames(3)
	check(hud._toast_note.get_line_count() >= 3, "the small print wraps")
	for size: Vector2i in [
		Vector2i(1280, 720), Vector2i(2560, 1440), Vector2i(1728, 1117), Vector2i(1024, 768)
	] as Array[Vector2i]:
		get_window().size = size
		await _frames(3)
		var screen: Rect2 = get_viewport().get_visible_rect()
		var parts: Array[Control] = [hud._hint, hud._overlay, hud._click_to_play, hud._toast]
		for part: Control in parts:
			var rect: Rect2 = part.get_global_rect()
			check(rect.has_area() and screen.encloses(rect), "%s: %s inside %s" % [size, rect, screen])
			for other: Control in parts:
				check(other == part or not rect.intersects(other.get_global_rect()),
					"%s: %s and %s apart" % [size, rect, other.get_global_rect()])
		# The character stands in the middle and must stay visible.
		var middle := Rect2(screen.size * 0.5 - Vector2(110.0, 180.0), Vector2(220.0, 360.0))
		for part: Control in parts:
			check(not middle.intersects(part.get_global_rect()), "%s: middle free" % size)


func _test_hidden() -> void:
	hud.set_hud_visible(false)
	for part: Control in [hud._hint, hud._overlay, hud._click_to_play, hud._toast] as Array[Control]:
		check(not part.is_visible_in_tree() or not hud.visible, "hidden")
	hud.set_hud_visible(true)


func _test_settings() -> void:
	check(not Settings.enabled, "runs with arguments leave the settings alone")
	check(not FileAccess.file_exists(Settings.path) or not Settings.enabled, "no file written")
	Settings.path = "user://test_settings.cfg"
	Settings.enabled = true
	Settings.set_value(&"look_sensitivity", 0.2)
	Settings.set_value(&"quality", 2)
	check(Settings.get_value(&"look_sensitivity", 0.1) == 0.2, "a setting is remembered")
	check(Settings.get_value(&"quality", 0) == 2, "and a second one")
	check(Settings.get_value(&"quality", "text") == "text", "a value of the wrong type is ignored")
	check(Settings.get_value(&"unknown", 7) == 7, "the default for an unknown one")
	DirAccess.remove_absolute(Settings.path)
	check(Settings.get_value(&"quality", 1) == 1, "the default without a file")
	Settings.enabled = false
