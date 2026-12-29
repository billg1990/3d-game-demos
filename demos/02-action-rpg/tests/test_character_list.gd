extends TestCase
## scene: res://scenes/character_lab.tscn
## Which characters are found, and how facts are read from sidecars of any shape.

## characters.json as the Characters team announced it.
const ANNOUNCED: Dictionary = {
	"version": 1,
	"blade": {"guard_y_m": 0.07, "tip_y_m": 0.83},
	"characters": {
		"alternates/b_second.glb": {
			"display_name": "Second",
			"route": "c_library",
			"made_by": "mesh reused, sword by code",
			"height_m": 1.5,
			"ground_speed_mps": {"walk": 0.34, "run": 2.1},
			"sword_file": "sword.glb",
			"blade": {"guard_y_m": 0.1, "tip_y_m": 0.7},
			"clip_origins": {"walk": "library:Walking_A"},
		},
		"warrior.glb": {
			"display_name": "Knight",
			"route": "a_codegen",
			"made_by": "everything by code",
			"height_m": 1.95,
			"ground_speed_mps": {"walk": 1.4, "run": 3.5, "sprint": 5.9},
			"attacks": {
				"attack_1": {"windup_end_s": 0.2, "hit_start_s": 0.3, "hit_end_s": 0.45, "chain_s": 0.6, "recover_s": 0.8, "end_s": 1.0},
				"attack_2": {"hit_start_s": 0.25, "hit_end_s": 0.4, "recover_s": 0.75},
			},
			"sword_file": "no_such_sword.glb",
		},
		"alternates/a_third.glb": {"display_name": "Third"},
	},
}


func _ready() -> void:
	_check_folder()
	_check_announced()
	_check_shapes()
	_check_nonsense()
	done("%d characters" % CharacterList.find_all().size())


func _check_folder() -> void:
	var entries: Array[CharacterList.Entry] = CharacterList.find_all()
	check(entries.size() >= 1, "at least one character")
	check(entries[-1].path == CharacterList.STAND_IN, "the stand-in is the last one")
	check(entries[-1].display_name == "Wooden stand-in", "name from stickman.json: " + entries[-1].display_name)
	check_near(entries[-1].speeds[&"run"], 3.0, 0.001, "run speed from stickman.json")
	check_near(entries[-1].attacks[&"attack_1"].hit_start, 0.28, 0.001, "attack timing from stickman.json")
	if ResourceLoader.exists("res://assets/character/warrior.glb"):
		check(entries[0].path.ends_with("/warrior.glb"), "the warrior is the first one")
	# Every animated model of the folder and nothing else.
	var expected: PackedStringArray = []
	if "alternates/" in ResourceLoader.list_directory("res://assets/character"):
		for file: String in ResourceLoader.list_directory("res://assets/character/alternates"):
			if file.ends_with(".glb") and _moves("res://assets/character/alternates/" + file):
				expected.append("res://assets/character/alternates/" + file)
	var found: PackedStringArray = []
	for entry: CharacterList.Entry in entries:
		check(ResourceLoader.exists(entry.sword) or entry.sword == CharacterList.SWORD, "sword of %s" % entry.display_name)
		if entry.path.contains("/alternates/"):
			found.append(entry.path)
	found.sort()
	expected.sort()
	check(found == expected, "alternates: %s" % ", ".join(found))
	check(CharacterList.find_all("res://no/such/folder").size() == 1, "a missing folder leaves the stand-in")


func _moves(path: String) -> bool:
	var model: Node = (load(path) as PackedScene).instantiate()
	var found: bool = not model.find_children("*", "AnimationPlayer", true, false).is_empty()
	model.free()
	return found


func _check_announced() -> void:
	var knight: CharacterList.Entry = CharacterList.describe("res://assets/character/warrior.glb", ANNOUNCED)
	check(knight.display_name == "Knight" and knight.route == "a_codegen" and knight.made_by == "everything by code", "the texts")
	check_near(knight.height, 1.95, 0.001, "height")
	check(knight.speeds == ({&"walk": 1.4, &"run": 3.5, &"sprint": 5.9} as Dictionary[StringName, float]), "speeds %s" % knight.speeds)
	check(knight.attacks[&"attack_1"] == {"hit_start": 0.3, "hit_end": 0.45, "chain": 0.6, "recover": 0.8}, "attack %s" % knight.attacks)
	check(not knight.attacks[&"attack_2"].has("chain"), "no chain time where none is given")
	check(knight.sword == CharacterList.SWORD and knight.blade == Vector2.ZERO, "a missing sword means the common one, measured")
	var second: CharacterList.Entry = CharacterList.describe("res://assets/character/alternates/b_second.glb", ANNOUNCED)
	check(second.sword == "res://assets/character/sword.glb", "sword_file is relative to the character folder: " + second.sword)
	check(second.blade.is_equal_approx(Vector2(0.1, 0.7)), "a blade of its own %s" % second.blade)
	check(not second.speeds.has(&"sprint"), "no sprint")
	var third: CharacterList.Entry = CharacterList.describe("res://assets/character/alternates/a_third.glb", ANNOUNCED)
	check(third.blade.is_equal_approx(Vector2(0.07, 0.83)), "the common blade %s" % third.blade)
	# The order of the list: as announced, then by name; swords and props are no characters.
	var items: PackedStringArray = []
	for item: Array in CharacterList._items(ANNOUNCED):
		items.append(item[0])
	check(items == PackedStringArray(["alternates/b_second.glb", "warrior.glb", "alternates/a_third.glb"]), "files in order: %s" % items)
	if not ResourceLoader.exists("res://assets/character/alternates/warrior_kaykit.glb"):
		return
	var folder: String = "res://assets/character"
	var paths: PackedStringArray = CharacterList._model_paths(folder, ["warrior", "warrior_ranger", "sword_kaykit", "gone", "warrior_kaykit"], ["sword_kaykit.glb"])
	check(paths[0].ends_with("/warrior.glb") and paths[1].ends_with("/warrior_ranger.glb") and paths[2].ends_with("/warrior_kaykit.glb"),
			"order of characters.json: %s" % ", ".join(paths))
	check(paths.count(folder + "/alternates/sword_kaykit.glb") == 0 and paths[-1] == CharacterList.STAND_IN, "swords left out")


## The shapes a characters.json may have.
func _check_shapes() -> void:
	check(_named("res://x/warrior_codegen.glb") == "Warrior codegen", "name from the file name")
	check(_named("res://x/knight-b.glb") == "Knight b", "name from a file name with a dash")
	var facts: Dictionary = {"display_name": " Sir Test ", "height_m": 1.9, "walk_speed_m_s": 1.5}
	var by_file: Dictionary = facts.merged({"file": "alternates/warrior_x.glb"})
	for shape: Variant in [
			[by_file], {"characters": [by_file]}, {"warrior_x": facts}, {"warrior_x.glb": facts}, {"sir_test": by_file},
			{"characters": {"warrior_x": facts}}, {"version": 1, "characters": [{"id": "other"}, {"id": "warrior_x"}.merged(facts)]}]:
		var entry: CharacterList.Entry = CharacterList.describe("res://x/warrior_x.glb", shape)
		check(entry.display_name == "Sir Test", "name in %s" % [shape])
		check_near(entry.height, 1.9, 0.001, "height in %s" % [shape])
		check_near(entry.speeds.get(&"walk", 0.0), 1.5, 0.001, "walk in %s" % [shape])
		check(not entry.speeds.has(&"run"), "no run speed in %s" % [shape])
	for speeds: Dictionary in [{"speeds": {"run": 4}}, {"ground_speed_mps": {"run": 4.0}}, {"ground_speeds_m_s": {"run": 4.0}},
			{"run_speed_mps": 4.0}, {"clips": {"run": {"length_s": 0.7, "ground_speed_mps": 4.0}}}]:
		var entry: CharacterList.Entry = CharacterList.describe("res://x/a.glb", {"a": speeds})
		check_near(entry.speeds.get(&"run", 0.0), 4.0, 0.001, "run speed in %s" % speeds)
	var in_clips: CharacterList.Entry = CharacterList.describe("res://x/a.glb", {"a": {"clips": {"attack_1": {"hit_start_s": 0.2, "hit_end_s": 0.3}}}})
	check(in_clips.attacks[&"attack_1"] == {"hit_start": 0.2, "hit_end": 0.3}, "attack markers among the clips")


## Nonsense must read as "not known".
func _check_nonsense() -> void:
	for odd: Variant in [null, 3, "text", [], [1, "x", null], {"a": 5}, {"characters": "none"}, {"a": {
			"display_name": 7, "height_m": "tall", "walk_speed_m_s": -2, "run_speed_m_s": null, "speeds": [1],
			"attacks": {"attack_1": 3}, "blade": [1], "sword_file": 3, "clips": "x"}}, {"a": {"blade": {"guard_y_m": 0.9, "tip_y_m": 0.5}}}]:
		var entry: CharacterList.Entry = CharacterList.describe("res://x/a.glb", odd)
		check(entry.display_name == "A" and entry.height == 0.0 and entry.speeds.is_empty() and entry.blade == Vector2.ZERO
				and entry.sword == CharacterList.SWORD, "odd facts %s" % [odd])
	var backwards: CharacterList.Entry = CharacterList.describe("res://x/a.glb", {"a": {
			"attacks": [{"clip": "attack_1", "hit_start_s": 0.5, "hit_end_s": 0.2, "recover_s": 0.6}, {"no": "clip"}]}})
	check(backwards.attacks[&"attack_1"].keys() == ["recover"], "a window that ends before it starts is ignored")


func _named(path: String) -> String:
	return CharacterList.describe(path).display_name
