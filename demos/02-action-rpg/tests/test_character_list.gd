extends TestCase
## scene: res://scenes/character_lab.tscn
## Which characters are found, and how facts are read from sidecars of any shape.


func _ready() -> void:
	var entries: Array[CharacterList.Entry] = CharacterList.find_all()
	check(entries.size() >= 1, "at least one character")
	check(entries[-1].path == CharacterList.STAND_IN, "the stand-in is the last one")
	check(entries[-1].display_name == "Wooden stand-in", "name from stickman.json: " + entries[-1].display_name)
	check_near(entries[-1].speeds[&"run"], 3.0, 0.001, "run speed from stickman.json")
	check_near(entries[-1].attacks[&"attack_1"].hit_start, 0.28, 0.001, "attack timing from stickman.json")
	if ResourceLoader.exists("res://assets/character/warrior.glb"):
		check(entries[0].path.ends_with("/warrior.glb"), "the warrior is the first one")
	var expected: PackedStringArray = []
	for file: String in ResourceLoader.list_directory("res://assets/character"):
		if file == "alternates/":
			for alternate: String in ResourceLoader.list_directory("res://assets/character/alternates"):
				if alternate.ends_with(".glb"):
					expected.append("res://assets/character/alternates/" + alternate)
	expected.sort()
	var found: PackedStringArray = []
	for entry: CharacterList.Entry in entries:
		if entry.path.contains("/alternates/"):
			found.append(entry.path)
	check(found == expected, "alternates: %s" % ", ".join(found))
	check(CharacterList.find_all("res://no/such/folder").size() == 1, "a missing folder leaves the stand-in")

	check(_named("res://x/warrior_codegen.glb") == "Warrior codegen", "name from the file name")
	check(_named("res://x/knight-b.glb") == "Knight b", "name from a file name with a dash")

	# The shapes a characters.json may have.
	var facts: Dictionary = {"display_name": " Sir Test ", "height_m": 1.9, "walk_speed_m_s": 1.5}
	var by_file: Dictionary = facts.merged({"file": "alternates/warrior_x.glb"})
	for shape: Variant in [
			[by_file], {"characters": [by_file]}, {"warrior_x": facts}, {"warrior_x.glb": facts},
			{"characters": {"warrior_x": facts}}, {"version": 1, "characters": [{"id": "other"}, {"id": "warrior_x"}.merged(facts)]}]:
		var entry: CharacterList.Entry = CharacterList.describe("res://x/warrior_x.glb", shape)
		check(entry.display_name == "Sir Test", "name in %s" % [shape])
		check_near(entry.height, 1.9, 0.001, "height in %s" % [shape])
		check_near(entry.speeds.get(&"walk", 0.0), 1.5, 0.001, "walk in %s" % [shape])
		check(not entry.speeds.has(&"run"), "no run speed in %s" % [shape])
	var nested: CharacterList.Entry = CharacterList.describe("res://x/a.glb", {"a": {"speeds": {"run": 4}}})
	check_near(nested.speeds.get(&"run", 0.0), 4.0, 0.001, "speeds in a group of their own")

	# Nonsense must read as "not known".
	for odd: Variant in [null, 3, "text", [], [1, "x", null], {"a": 5}, {"characters": "none"}, {"a": {
			"display_name": 7, "height_m": "tall", "walk_speed_m_s": -2, "run_speed_m_s": null, "speeds": [1],
			"attacks": {"attack_1": 3}}}]:
		var entry: CharacterList.Entry = CharacterList.describe("res://x/a.glb", odd)
		check(entry.display_name == "A" and entry.height == 0.0 and entry.speeds.is_empty(), "odd facts %s" % [odd])
	var backwards: CharacterList.Entry = CharacterList.describe("res://x/a.glb", {"a": {
			"attacks": [{"clip": "attack_1", "hit_start_s": 0.5, "hit_end_s": 0.2, "recover_s": 0.6}, {"no": "clip"}]}})
	check(backwards.attacks[&"attack_1"].keys() == ["recover"], "a window that ends before it starts is ignored")
	done("%d characters" % entries.size())


func _named(path: String) -> String:
	return CharacterList.describe(path).display_name
