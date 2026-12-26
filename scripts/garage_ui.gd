extends CanvasLayer
@export var upgrades_node: Node
@export var kart: CharacterBody3D
@export var credits_label: Label
@export var league_label: Label
@export var engine_btn: Button
@export var tires_btn: Button
@export var brakes_btn: Button
func _ready() -> void:
visible = false
layer = 10
if has_node("/root/CareerManager"):
get_node("/root/CareerManager").progress_changed.connect(_refresh_ui)
_refresh_ui()
func toggle_garage() -> void:
visible = not visible
if visible:
_refresh_ui()
func _refresh_ui() -> void:
var cm = get_node_or_null("/root/CareerManager")
if cm == null or upgrades_node == null:
return
if credits_label != null:
credits_label.text = "Кредиты: %d" % cm.credits
if league_label != null:
var league_names: Array[String] = ["Прокат", "Клубный", "Профи"]
var idx: int = clampi(cm.current_league - 1, 0, league_names.size() - 1)
league_label.text = "Лига: %s (Реп: %d)" % [league_names[idx], cm.reputation]
_update_btn(engine_btn, "Двигатель", cm.engine_level, upgrades_node.call("get_next_cost", cm.engine_level))
_update_btn(tires_btn, "Шины", cm.tires_level, upgrades_node.call("get_next_cost", cm.tires_level))
_update_btn(brakes_btn, "Тормоза", cm.brakes_level, upgrades_node.call("get_next_cost", cm.brakes_level))
func _update_btn(btn: Button, title: String, level: int, cost: int) -> void:
if btn == null:
return
if cost < 0:
btn.text = "%s [Ур. %d/3] МАКС" % [title, level]
btn.disabled = true
else:
btn.text = "%s [Ур. %d/3] - %d кр." % [title, level, cost]
btn.disabled = false
func _on_engine_pressed() -> void:
if upgrades_node != null and upgrades_node.call("upgrade_engine"):
upgrades_node.call("apply_upgrades_to_kart", kart)
_refresh_ui()
func _on_tires_pressed() -> void:
if upgrades_node != null and upgrades_node.call("upgrade_tires"):
upgrades_node.call("apply_upgrades_to_kart", kart)
_refresh_ui()
func _on_brakes_pressed() -> void:
if upgrades_node != null and upgrades_node.call("upgrade_brakes"):
upgrades_node.call("apply_upgrades_to_kart", kart)
_refresh_ui()
func _on_close_pressed() -> void:
visible = false
