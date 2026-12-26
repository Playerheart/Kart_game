extends CanvasLayer
@export var kart: CharacterBody3D
@export var speed_label: Label
func _process(_delta: float) -> void:
if kart == null or speed_label == null:
return
var kmh: int = roundi(kart.call("get_speed_kmh"))
speed_label.text = "%02d KM/H" % kmh
func _on_throttle_down() -> void:
if kart != null:
kart.call("set_throttle", 1.0)
func _on_throttle_up() -> void:
if kart != null:
kart.call("set_throttle", 0.0)
func _on_brake_down() -> void:
if kart != null:
kart.call("set_brake", 1.0)
func _on_brake_up() -> void:
if kart != null:
kart.call("set_brake", 0.0)
