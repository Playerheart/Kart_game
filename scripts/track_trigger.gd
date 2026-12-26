extends Area3D
@export var lap_timer: Node
@export var is_start_finish: bool = false
@export var checkpoint_index: int = 0
func _ready() -> void:
body_entered.connect(_on_body_entered)
func _on_body_entered(body: Node3D) -> void:
if lap_timer == null or not body.is_in_group("player_kart"):
return
if is_start_finish:
lap_timer.call("cross_start_finish_line")
else:
lap_timer.call("pass_checkpoint", checkpoint_index)
