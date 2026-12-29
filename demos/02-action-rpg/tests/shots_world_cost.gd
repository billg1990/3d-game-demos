extends TestCase
## What the level costs to draw, counted by the engine: draw calls and triangles of the visible pass
## and of the shadow pass, for every preset at some of the map's views, and which kind of thing they
## belong to. Counts do not depend on the computer; frame times of a software renderer say nothing
## and are not printed. Writes <out>/cost.md. Extra arguments (SHOTS_ARGS):
##   --views=<name>,...     other views than VIEWS
##   --presets=<0..2>,...   only these presets
##   --pictures             also saves a picture of every row of the table
##   --no-breakdown         leaves out the table by kind
##   --max-calls=<n>,<n>,<n>, --max-triangles=<n>,<n>,<n>   fail above these numbers per preset
## scene: res://scenes/world_view.tscn

const VIEWS: PackedStringArray = [
	"spawn_third_person", "spawn_eye", "forest_interior", "outcrop_view", "bridge_eye", "ford_eye",
]
## The engine reports the numbers of the frame before, and the first frame after a change of preset
## still builds things.
const FRAMES := 3
const BREAKDOWN_PRESET := 1

var _view: Node3D
var _level: ForestLevel
var _out: String
var _lines: PackedStringArray = []


func _ready() -> void:
	_view = DevTools.main()
	_level = _view.level
	_out = DevTools.get_arg("out", "user://shots_world_cost")
	if DevTools.is_headless():
		check(false, "counting needs a renderer (tools/run_checks.sh --shots <dir>)")
		done()
		return
	RenderingServer.render_loop_enabled = false
	var worst: Dictionary = await _presets()
	if not DevTools.has_arg("no-breakdown"):
		await _breakdown(worst)
	RenderingServer.render_loop_enabled = true
	DirAccess.make_dir_recursive_absolute(_out)
	var file := FileAccess.open(_out.path_join("cost.md"), FileAccess.WRITE)
	check(file != null, "can write cost.md")
	if file != null:
		file.store_string("\n".join(_lines) + "\n")
	done()


func _say(line: String) -> void:
	_lines.append(line)
	print("  ", line)


func _wanted_views() -> Array[Dictionary]:
	var names: PackedStringArray = DevTools.get_arg("views", ",".join(VIEWS)).split(",", false)
	var found: Array[Dictionary] = []
	for view: Dictionary in _level.get_views():
		if names.has(view.name):
			found.append(view)
	if found.is_empty():
		found.append(_level.get_views()[0])
	return found


## The table of all presets. Returns the view with the most draw calls at BREAKDOWN_PRESET.
func _presets() -> Dictionary:
	var worst_view: Dictionary = _wanted_views()[0]
	var worst_calls: int = -1
	var call_limits: PackedStringArray = DevTools.get_arg("max-calls").split(",", false)
	var triangle_limits: PackedStringArray = DevTools.get_arg("max-triangles").split(",", false)
	_say("| preset | view | visible calls | shadow calls | calls | visible triangles | shadow triangles | triangles |")
	_say("|---|---|---|---|---|---|---|---|")
	for index: int in GameWorld.QUALITY_NAMES.size():
		if DevTools.has_arg("presets") and not DevTools.get_arg("presets").split(",").has(str(index)):
			continue
		_level.set_quality(index)
		var most_calls: int = 0
		var most_triangles: int = 0
		for view: Dictionary in _wanted_views():
			_view.look(view.position, view.target, view.fov_deg)
			var cost: Dictionary = await _measure()
			_say("| %s | %s | %d | %d | %d | %d | %d | %d |" % [_level.get_quality_name(), view.name, cost.visible_calls,
				cost.shadow_calls, cost.calls, cost.visible_triangles, cost.shadow_triangles, cost.triangles])
			most_calls = maxi(most_calls, cost.calls)
			most_triangles = maxi(most_triangles, cost.triangles)
			if index == BREAKDOWN_PRESET and cost.calls > worst_calls:
				worst_calls = cost.calls
				worst_view = view
			if DevTools.has_arg("pictures"):
				RenderingServer.render_loop_enabled = true
				await DevTools.capture(_out.path_join("%d_%s.png" % [index, view.name]))
				RenderingServer.render_loop_enabled = false
		_say("| **%s** | **worst** | | | **%d** | | | **%d** |" % [_level.get_quality_name(), most_calls, most_triangles])
		if index < call_limits.size():
			check(most_calls <= call_limits[index].to_int(), "%s: %d draw calls" % [_level.get_quality_name(), most_calls])
		if index < triangle_limits.size():
			check(most_triangles <= triangle_limits[index].to_int(), "%s: %d triangles" % [_level.get_quality_name(), most_triangles])
	return worst_view


## Draws one more time without each kind; the difference is what that kind costs.
func _breakdown(view: Dictionary) -> void:
	_level.set_quality(BREAKDOWN_PRESET)
	_view.look(view.position, view.target, view.fov_deg)
	# Once without counting: distant ground changes its resolution a little late (hysteresis).
	await _measure()
	var all: Dictionary = await _measure()
	_say("")
	_say("By kind, %s, %s (what disappears when only that kind is hidden):" % [_level.get_quality_name(), view.name])
	_say("")
	_say("| kind | nodes | visible calls | shadow calls | visible triangles | shadow triangles |")
	_say("|---|---|---|---|---|---|")
	var kinds: Dictionary = _level.get_nodes_by_kind()
	for kind: String in kinds:
		var nodes: Array = kinds[kind]
		for node: Node3D in nodes:
			node.visible = false
		var rest: Dictionary = await _measure()
		for node: Node3D in nodes:
			node.visible = true
		_say("| %s | %d | %d | %d | %d | %d |" % [kind, nodes.size(), all.visible_calls - rest.visible_calls,
			all.shadow_calls - rest.shadow_calls, all.visible_triangles - rest.visible_triangles,
			all.shadow_triangles - rest.shadow_triangles])
	_say("| everything | | %d | %d | %d | %d |" % [all.visible_calls, all.shadow_calls, all.visible_triangles, all.shadow_triangles])


func _measure() -> Dictionary:
	RenderingServer.render_loop_enabled = true
	await DevTools.wait_frames(FRAMES)
	await RenderingServer.frame_post_draw
	RenderingServer.render_loop_enabled = false
	var cost: Dictionary = {
		"visible_calls": _info(RenderingServer.VIEWPORT_RENDER_INFO_TYPE_VISIBLE, RenderingServer.VIEWPORT_RENDER_INFO_DRAW_CALLS_IN_FRAME),
		"shadow_calls": _info(RenderingServer.VIEWPORT_RENDER_INFO_TYPE_SHADOW, RenderingServer.VIEWPORT_RENDER_INFO_DRAW_CALLS_IN_FRAME),
		"visible_triangles": _info(RenderingServer.VIEWPORT_RENDER_INFO_TYPE_VISIBLE, RenderingServer.VIEWPORT_RENDER_INFO_PRIMITIVES_IN_FRAME),
		"shadow_triangles": _info(RenderingServer.VIEWPORT_RENDER_INFO_TYPE_SHADOW, RenderingServer.VIEWPORT_RENDER_INFO_PRIMITIVES_IN_FRAME),
	}
	cost["calls"] = cost.visible_calls + cost.shadow_calls
	cost["triangles"] = cost.visible_triangles + cost.shadow_triangles
	var total: int = RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)
	check(total >= cost.calls, "the engine's total (%d draw calls) covers both passes (%d)" % [total, cost.calls])
	return cost


func _info(type: RenderingServer.ViewportRenderInfoType, what: RenderingServer.ViewportRenderInfo) -> int:
	return RenderingServer.viewport_get_render_info(get_viewport().get_viewport_rid(), type, what)
