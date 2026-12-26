extends Node
@export var lap_timer: Node
@export var kart: CharacterBody3D
@export var upgrades_node: Node
func _ready() -> void:
if upgrades_node != null and kart != null:
upgrades_node.call("apply_upgrades_to_kart", kart)
if lap_timer != null:
lap_timer.race_finished.connect(_on_race_finished)
func _on_race_finished(best_lap_time: float) -> void:
var cm = get_node_or_null("/root/CareerManager")
if cm == null:
return
# Начисляем награду за финиш (1 место в тестовом одиночном заезде, чистая гонка)
cm.call("add_race_reward", 1, best_lap_time, true)
