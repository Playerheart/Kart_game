extends Node

signal lap_completed(lap_number: int, lap_time: float, is_best: bool)
signal checkpoint_passed(checkpoint_index: int, lap_elapsed: float)
signal race_finished(best_lap: float)

@export var total_checkpoints: int = 3
@export var total_laps: int = 5

var current_lap_time: float = 0.0
var total_race_time: float = 0.0
var last_lap_time: float = 0.0
var best_lap_time: float = 0.0
var last_delta: float = 0.0
var has_delta_val: bool = false
var race_active: bool = false
var race_completed: bool = false
var paused: bool = false
var countdown_active: bool = false
var current_lap: int = 1
var last_checkpoint_index: int = -1
var lap_times: Array[float] = []

var _player_kart: Node = null


func _ready() -> void:
	_sync_total_laps_from_settings()


func _process(delta: float) -> void:
	if not race_active or delta <= 0.0 or _is_paused():
		return
	var dt: float = minf(delta, 0.25)
	current_lap_time += dt
	total_race_time += dt


func _sync_total_laps_from_settings() -> void:
	var sm: Node = get_node_or_null("/root/SettingsManager")
	if sm != null and sm.has_method("get_lap_count"):
		total_laps = maxi(1, int(sm.call("get_lap_count")))
	else:
		total_laps = maxi(1, total_laps)


func set_total_laps(value: int) -> void:
	total_laps = clampi(value, 1, 50)


func get_total_laps() -> int:
	return maxi(1, total_laps)


func set_countdown_active(value: bool) -> void:
	countdown_active = value


func _is_paused() -> bool:
	if paused or countdown_active or get_tree().paused:
		return true
	if not is_instance_valid(_player_kart):
		_player_kart = get_tree().get_first_node_in_group("player_kart")
	if is_instance_valid(_player_kart):
		var cp: Variant = _player_kart.get("controls_paused")
		if typeof(cp) == TYPE_BOOL and bool(cp):
			return true
	return false


func set_paused(value: bool) -> void:
	paused = value


func reset_session() -> void:
	_sync_total_laps_from_settings()
	current_lap_time = 0.0
	total_race_time = 0.0
	last_lap_time = 0.0
	best_lap_time = 0.0
	last_delta = 0.0
	has_delta_val = false
	current_lap = 1
	last_checkpoint_index = -1
	race_active = false
	race_completed = false
	paused = false
	countdown_active = false
	lap_times.clear()
	_player_kart = null


func start_race() -> void:
	_sync_total_laps_from_settings()
	current_lap_time = 0.0
	total_race_time = 0.0
	last_checkpoint_index = -1
	race_completed = false
	race_active = true


func pass_checkpoint(index: int) -> void:
	if not race_active or race_completed or _is_paused():
		return
	if index < 0 or index >= total_checkpoints:
		return
	if index == last_checkpoint_index + 1:
		last_checkpoint_index = index
		checkpoint_passed.emit(index, current_lap_time)


func cross_start_finish_line() -> void:
	if race_completed or _is_paused():
		return
	if not race_active:
		start_race()
		return
	if total_checkpoints > 0 and last_checkpoint_index < total_checkpoints - 1:
		return

	var completed: float = current_lap_time
	last_lap_time = completed
	lap_times.append(completed)

	var is_best: bool = false
	if best_lap_time <= 0.0:
		best_lap_time = completed
		has_delta_val = false
		is_best = true
	else:
		last_delta = completed - best_lap_time
		has_delta_val = true
		if completed < best_lap_time:
			best_lap_time = completed
			is_best = true

	lap_completed.emit(current_lap, completed, is_best)

	if current_lap >= maxi(1, total_laps):
		race_active = false
		race_completed = true
		race_finished.emit(best_lap_time)
	else:
		current_lap += 1
		current_lap_time = 0.0
		last_checkpoint_index = -1


func get_race_summary() -> Dictionary:
	return {
		"total_time": total_race_time,
		"best_lap": best_lap_time,
		"completed_laps": lap_times.size(),
		"total_laps": get_total_laps(),
		"finished": race_completed,
	}


@warning_ignore("integer_division")
func format_time(sec: float) -> String:
	var total_cs: int = maxi(0, roundi(maxf(0.0, sec) * 100.0))
	var mins: int = total_cs / 6000
	var rem_cs: int = total_cs % 6000
	var secs: int = rem_cs / 100
	var cs: int = rem_cs % 100
	return "%02d:%02d.%02d" % [mins, secs, cs]
