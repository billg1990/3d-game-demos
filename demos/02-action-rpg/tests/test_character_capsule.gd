extends TestCase
## scene: res://scenes/character_lab.tscn
## args: --character=none
## With no model at all the capsule answers everything CharacterVisual promises, without an error.

var _events: Array[String] = []


func _ready() -> void:
	var lab := DevTools.main() as CharacterLab
	var visual: CharacterVisual = lab.visual
	check(visual.is_stand_in and visual.graph == null, "the capsule is shown")
	check(visual.get_character_name() == "Capsule" and visual.get_character_count() == 1, "name and count")
	check_near(visual.get_height(), 1.8, 0.01, "height")
	check(visual.get_natural_speed(&"walk") > 0.5 and visual.get_natural_speed(&"run") > 2.0, "ground speeds")
	check(visual.get_natural_speed(&"sprint") == 0.0, "no sprint")
	var blade: float = visual.get_weapon_base().global_position.distance_to(visual.get_weapon_tip().global_position)
	check_between(blade, 0.4, 1.2, "weapon nodes")
	visual.attack_hit_started.connect(func(_index: int) -> void: _events.append("start"))
	visual.attack_hit_ended.connect(func(_index: int) -> void: _events.append("end"))
	visual.attack_finished.connect(func(_index: int) -> void: _events.append("finished"))
	for style: int in 2:
		visual.attack_style = style as CharacterVisual.AttackStyle
		_events.clear()
		check(visual.play_attack() and visual.is_attacking(), "attack starts")
		check(not visual.play_attack(1), "there is no second attack")
		await DevTools.wait_physics_frames(int(visual.get_attack_timing(0).duration * 60.0) + 3)
		check(" ".join(_events) == "start end finished", "attack signals %s" % [_events])
	lab.speed = 3.0
	lab.jump()
	check(visual.get_anim_state() == &"jump_start", "jump_start")
	await DevTools.wait_physics_frames(25)
	check(visual.get_anim_state() == &"fall", "fall")
	visual.play_attack()
	visual.cycle_character()
	check(not visual.is_attacking(), "cycling ends the attack")
	await DevTools.wait_physics_frames(60)
	check(visual.get_anim_state() == &"locomotion", "locomotion")
	done()
