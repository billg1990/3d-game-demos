class_name CharacterList
extends RefCounted
## Which character models exist, and the facts written down about them.
##
## Order: the warrior, the alternates by file name, the wooden stand-in. Facts come from an optional
## characters.json in the character folder, or from a .json with the model's own base name beside
## it. Nothing in them is required: a missing or odd value means "measure it or use the default".

const CHARACTER_DIR: String = "res://assets/character"
const STAND_IN: String = "res://assets/placeholder/stickman.glb"

## Other spellings a sidecar may use for the same fact (its shape is another team's decision).
const NAME_KEYS: PackedStringArray = ["display_name", "title", "label"]
const HEIGHT_KEYS: PackedStringArray = ["height_m", "height"]
const SPEED_GROUPS: PackedStringArray = ["ground_speeds_m_s", "ground_speed_m_s", "ground_speeds", "speeds_m_s", "speeds"]
const FILE_KEYS: PackedStringArray = ["file", "glb", "model", "path", "id"]


## One character: where its model is and what is known about it. Zero means "not known".
class Entry:
	var path: String
	var display_name: String
	var height: float = 0.0
	## Clip name -> ground speed in m/s.
	var speeds: Dictionary[StringName, float] = {}
	## Clip name -> {"hit_start", "hit_end", "recover"} in seconds, whichever are given.
	var attacks: Dictionary[StringName, Dictionary] = {}

	func is_stand_in() -> bool:
		return path.is_empty() or path == STAND_IN


static func find_all(folder: String = CHARACTER_DIR) -> Array[Entry]:
	var entries: Array[Entry] = []
	var paths: PackedStringArray = [folder.path_join("warrior.glb")]
	var alternates: String = folder.path_join("alternates")
	# ResourceLoader.list_directory() and not DirAccess: in an exported game the folder holds only
	# "x.glb.import" files, and this call still answers with the names that load() understands.
	# It prints an error for a missing folder, so ask first.
	if "alternates/" in ResourceLoader.list_directory(folder):
		var names: PackedStringArray = ResourceLoader.list_directory(alternates)
		names.sort()
		for file: String in names:
			if file.get_extension().to_lower() == "glb":
				paths.append(alternates.path_join(file))
	paths.append(STAND_IN)
	var shared_facts: Variant = _read_json(folder.path_join("characters.json"))
	for path: String in paths:
		if ResourceLoader.exists(path):
			entries.append(describe(path, shared_facts))
	return entries


## The entry for one model file, from `shared_facts` (the content of characters.json) or from the
## model's own sidecar.
static func describe(path: String, shared_facts: Variant = null) -> Entry:
	var entry := Entry.new()
	entry.path = path
	var facts: Dictionary = _facts_for(path, shared_facts)
	facts.merge(_as_dictionary(_read_json(path.get_basename() + ".json")))
	read_facts(entry, facts)
	if entry.display_name.is_empty():
		entry.display_name = path.get_file().get_basename().replace("_", " ").replace("-", " ").strip_edges()
		entry.display_name = entry.display_name.left(1).to_upper() + entry.display_name.substr(1)
	return entry


static func read_facts(entry: Entry, facts: Dictionary) -> void:
	for key: String in NAME_KEYS:
		if entry.display_name.is_empty() and facts.get(key) is String:
			entry.display_name = (facts[key] as String).strip_edges()
	entry.height = _number(facts, HEIGHT_KEYS, 0.5, 4.0)
	for clip: StringName in [&"walk", &"run", &"sprint"]:
		var speed: float = _number(facts, ["%s_speed_m_s" % clip, "%s_speed" % clip], 0.1, 20.0)
		for group: String in SPEED_GROUPS:
			if speed == 0.0 and facts.get(group) is Dictionary:
				speed = _number(facts[group], [String(clip)], 0.1, 20.0)
		if speed > 0.0:
			entry.speeds[clip] = speed
	var attacks: Variant = facts.get("attacks")
	if attacks is Array:
		for item: Variant in attacks:
			var attack: Dictionary = _as_dictionary(item)
			if attack.get("clip") is String:
				_read_attack(entry, StringName(attack.clip as String), attack)
	elif attacks is Dictionary:
		for clip: Variant in attacks:
			_read_attack(entry, StringName(str(clip)), _as_dictionary(attacks[clip]))


static func _read_attack(entry: Entry, clip: StringName, attack: Dictionary) -> void:
	var timing: Dictionary = {}
	for key: String in ["hit_start", "hit_end", "recover"]:
		var seconds: float = _number(attack, [key + "_s", key], 0.0, 10.0)
		if seconds > 0.0:
			timing[key] = seconds
	if float(timing.get("hit_end", INF)) <= float(timing.get("hit_start", 0.0)):
		timing.erase("hit_start")
		timing.erase("hit_end")
	entry.attacks[clip] = timing


## characters.json may be a list of characters, a dictionary of them, or either under "characters".
static func _facts_for(path: String, shared_facts: Variant) -> Dictionary:
	if shared_facts is Dictionary and (shared_facts as Dictionary).has("characters"):
		shared_facts = shared_facts["characters"]
	var base: String = path.get_file().get_basename()
	if shared_facts is Dictionary:
		for key: Variant in shared_facts:
			if str(key).get_file().get_basename() == base:
				return _as_dictionary(shared_facts[key]).duplicate()
		shared_facts = (shared_facts as Dictionary).values()
	if shared_facts is Array:
		for item: Variant in shared_facts:
			var facts: Dictionary = _as_dictionary(item)
			for key: String in FILE_KEYS:
				if facts.get(key) is String and (facts[key] as String).get_file().get_basename() == base:
					return facts.duplicate()
	return {}


static func _read_json(path: String) -> Variant:
	if not ResourceLoader.exists(path):
		return null
	var json: JSON = load(path) as JSON
	return json.data if json != null else null


static func _as_dictionary(value: Variant) -> Dictionary:
	return value if value is Dictionary else {}


## The first usable number under one of `keys`; 0 when there is none within the limits.
static func _number(facts: Dictionary, keys: PackedStringArray, low: float, high: float) -> float:
	for key: String in keys:
		var value: Variant = facts.get(key)
		if (value is float or value is int) and float(value) >= low and float(value) <= high:
			return float(value)
	return 0.0
