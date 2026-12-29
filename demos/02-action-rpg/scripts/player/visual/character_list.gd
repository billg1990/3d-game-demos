class_name CharacterList
extends RefCounted
## Which character models exist, and the facts written down about them.
##
## Order: the warrior, the alternates as characters.json lists them, other alternates by file name, the
## wooden stand-in. Facts come from that optional characters.json in the character folder, or from a
## .json with the model's own base name beside it. Nothing in them is required: a missing or odd value
## means "measure it or use the default", and keys that are not known here are ignored.

const CHARACTER_DIR: String = "res://assets/character"
const STAND_IN: String = "res://assets/placeholder/stickman.glb"
## The sword everybody carries whose entry names no other one.
const SWORD: String = "res://assets/character/sword.glb"

## Other spellings a sidecar may use for the same fact (its shape is another team's decision).
const NAME_KEYS: PackedStringArray = ["display_name", "title", "label"]
const HEIGHT_KEYS: PackedStringArray = ["height_m", "height"]
const SPEED_GROUPS: PackedStringArray = ["ground_speed_mps", "ground_speeds_mps", "ground_speeds_m_s", "ground_speed_m_s",
		"ground_speeds", "speeds_mps", "speeds_m_s", "speeds"]
const FILE_KEYS: PackedStringArray = ["file", "glb", "model", "path", "id"]
const GAITS: Array[StringName] = [&"walk", &"run", &"sprint"]


## One character: where its model is and what is known about it. Zero means "not known".
class Entry:
	var path: String
	var display_name: String
	var height: float = 0.0
	## Clip name -> ground speed in m/s.
	var speeds: Dictionary[StringName, float] = {}
	## How the model was made, for people: a short label and one line. Empty when not known.
	var route: String = ""
	var made_by: String = ""
	## Clip name -> {"hit_start", "hit_end", "chain", "recover"} in seconds, whichever are given.
	var attacks: Dictionary[StringName, Dictionary] = {}
	## Where the blade begins (x) and ends (y) along the weapon's +Y, in metres.
	var blade := Vector2.ZERO
	## res:// path of the sword this character carries.
	var sword: String = SWORD

	func is_stand_in() -> bool:
		return path.is_empty() or path == STAND_IN


## Path -> does the model have clips. Asked once per run: the file has to be loaded for it.
static var _has_clips: Dictionary[String, bool] = {}


static func find_all(folder: String = CHARACTER_DIR) -> Array[Entry]:
	var shared_facts: Variant = _read_json(folder.path_join("characters.json"))
	var listed: PackedStringArray = []
	var swords: PackedStringArray = []
	for item: Array in _items(shared_facts):
		listed.append((item[0] as String).get_file().get_basename())
		if item[1].get("sword_file") is String:
			swords.append((item[1].sword_file as String).get_file())
	var entries: Array[Entry] = []
	for path: String in _model_paths(folder, listed, swords):
		if ResourceLoader.exists(path):
			entries.append(describe(path, shared_facts, folder))
	return entries


static func _model_paths(folder: String, listed: PackedStringArray, swords: PackedStringArray) -> PackedStringArray:
	var paths: PackedStringArray = [folder.path_join("warrior.glb")]
	# ResourceLoader.list_directory() and not DirAccess: in an exported game the folder holds only
	# "x.glb.import" files, and this call still answers with the names that load() understands.
	# It prints an error for a missing folder, so ask first.
	if "alternates/" in ResourceLoader.list_directory(folder):
		var alternates: String = folder.path_join("alternates")
		var known: PackedStringArray = []
		var others: PackedStringArray = []
		var names: PackedStringArray = ResourceLoader.list_directory(alternates)
		names.sort()
		for base: String in listed:
			if base + ".glb" in names and base + ".glb" not in swords and alternates.path_join(base + ".glb") not in known:
				known.append(alternates.path_join(base + ".glb"))
		for file: String in names:
			var path: String = alternates.path_join(file)
			# What characters.json lists is believed; a stray file may be a sword or a prop.
			if file.get_extension().to_lower() == "glb" and file not in swords and path not in known and _is_animated(path):
				others.append(path)
		paths.append_array(known)
		paths.append_array(others)
	paths.append(STAND_IN)
	return paths


static func _is_animated(path: String) -> bool:
	if not _has_clips.has(path):
		var scene: PackedScene = load(path) as PackedScene
		_has_clips[path] = scene == null  # a file that does not load is reported when it is its turn
		if scene != null:
			for node: int in scene.get_state().get_node_count():
				if scene.get_state().get_node_type(node) == &"AnimationPlayer":
					_has_clips[path] = true
		if not _has_clips[path]:
			print("CharacterList: %s has no clips and is not a character" % path)
	return _has_clips[path]


## The entry for one model file, from `shared_facts` (the content of characters.json) or from the
## model's own sidecar.
static func describe(path: String, shared_facts: Variant = null, folder: String = CHARACTER_DIR) -> Entry:
	var entry := Entry.new()
	entry.path = path
	var facts: Dictionary = _facts_for(path, shared_facts)
	facts.merge(_as_dictionary(_read_json(path.get_basename() + ".json")))
	# One blade for all, for the sword they share; a character's own entry wins.
	if shared_facts is Dictionary and not facts.has("blade") and not facts.has("sword_file"):
		facts["blade"] = (shared_facts as Dictionary).get("blade")
	read_facts(entry, facts)
	if facts.get("sword_file") is String:
		_choose_sword(entry, facts.sword_file as String, folder)
	if entry.display_name.is_empty():
		entry.display_name = path.get_file().get_basename().replace("_", " ").replace("-", " ").strip_edges()
		entry.display_name = entry.display_name.left(1).to_upper() + entry.display_name.substr(1)
	return entry


static func read_facts(entry: Entry, facts: Dictionary) -> void:
	for key: String in NAME_KEYS:
		if entry.display_name.is_empty() and facts.get(key) is String:
			entry.display_name = (facts[key] as String).strip_edges()
	entry.height = _number(facts, HEIGHT_KEYS, 0.5, 4.0)
	if facts.get("route") is String:
		entry.route = facts.route
	if facts.get("made_by") is String:
		entry.made_by = facts.made_by
	var by_clip: Dictionary = _as_dictionary(facts.get("clips"))
	for clip: StringName in GAITS:
		var speed: float = _number(facts, ["%s_speed_mps" % clip, "%s_speed_m_s" % clip, "%s_speed" % clip], 0.1, 20.0)
		for group: String in SPEED_GROUPS:
			if speed == 0.0 and facts.get(group) is Dictionary:
				speed = _number(facts[group], [String(clip)], 0.1, 20.0)
		if speed == 0.0:
			speed = _number(_as_dictionary(by_clip.get(String(clip))), ["ground_speed_mps", "ground_speed_m_s", "speed_mps"], 0.1, 20.0)
		if speed > 0.0:
			entry.speeds[clip] = speed
	var attacks: Variant = facts.get("attacks")
	if attacks is Array:
		for item: Variant in attacks:
			var attack: Dictionary = _as_dictionary(item)
			if attack.get("clip") is String:
				_read_attack(entry, StringName(attack.clip as String), attack)
	else:
		# By clip name, in a group of their own or among the other facts about the clips.
		var groups: Dictionary = by_clip.merged(_as_dictionary(attacks), true)
		for clip: Variant in groups:
			if str(clip).begins_with("attack"):
				_read_attack(entry, StringName(str(clip)), _as_dictionary(groups[clip]))
	var blade: Dictionary = _as_dictionary(facts.get("blade"))
	var span := Vector2(_number(blade, ["guard_y_m", "guard_y"], 0.0, 1.0), _number(blade, ["tip_y_m", "tip_y"], 0.2, 3.0))
	if span.y > span.x + 0.1:
		entry.blade = span


## `file` is relative to the character folder; a bare name may also lie beside the model.
static func _choose_sword(entry: Entry, file: String, folder: String) -> void:
	for path: String in [folder.path_join(file), entry.path.get_base_dir().path_join(file.get_file())]:
		if ResourceLoader.exists(path):
			entry.sword = path
			return
	print("CharacterList: %s: no sword at %s, using the common one" % [entry.path.get_file(), folder.path_join(file)])
	entry.blade = Vector2.ZERO  # it described the missing sword


static func _read_attack(entry: Entry, clip: StringName, attack: Dictionary) -> void:
	var timing: Dictionary = {}
	for key: String in ["hit_start", "hit_end", "chain", "recover"]:
		var seconds: float = _number(attack, [key + "_s", key], 0.0, 10.0)
		if seconds > 0.0:
			timing[key] = seconds
	if float(timing.get("hit_end", INF)) <= float(timing.get("hit_start", 0.0)):
		timing.erase("hit_start")
		timing.erase("hit_end")
	entry.attacks[clip] = timing


static func _facts_for(path: String, shared_facts: Variant) -> Dictionary:
	for item: Array in _items(shared_facts):
		if (item[0] as String).get_file().get_basename() == path.get_file().get_basename():
			return (item[1] as Dictionary).duplicate()
	return {}


## The characters of characters.json as [file, facts], in the order of the file. It may be a list of
## characters, a dictionary of them, or either under "characters".
static func _items(shared_facts: Variant) -> Array[Array]:
	if shared_facts is Dictionary and (shared_facts as Dictionary).has("characters"):
		shared_facts = shared_facts["characters"]
	var items: Array[Array] = []
	if shared_facts is Dictionary:
		for key: Variant in shared_facts:
			if shared_facts[key] is Dictionary:
				items.append([_file_of(shared_facts[key], str(key)), shared_facts[key]])
	elif shared_facts is Array:
		for item: Variant in shared_facts:
			if item is Dictionary:
				items.append([_file_of(item, ""), item])
	return items


## The file an entry is about: a .glb it names itself, else the key it stands under, else its id.
static func _file_of(facts: Dictionary, key: String) -> String:
	var named: String = ""
	for name: String in FILE_KEYS:
		if named.is_empty() and facts.get(name) is String:
			named = facts[name]
	return named if key.is_empty() or named.get_extension() == "glb" else key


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
